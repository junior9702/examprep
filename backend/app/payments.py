"""PayHero M-Pesa subscriptions. Provider credentials remain server-side."""
from __future__ import annotations

import json
import secrets
from decimal import Decimal, InvalidOperation
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from . import models
from .management import current_user, require_roles

router = APIRouter(tags=["payments"])


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_ke_phone(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]
    if digits.startswith("254") and len(digits) == 12:
        return digits
    if digits.startswith("7") and len(digits) == 9:
        return "254" + digits
    if digits.startswith("1") and len(digits) == 9:
        return "254" + digits
    raise HTTPException(400, "Enter a valid Kenyan M-Pesa number, for example 0712345678")


def _authorization() -> str:
    token = settings.payhero_basic_token.strip()
    if not token:
        raise HTTPException(503, "PayHero is not configured on the server")
    return token if token.lower().startswith("basic ") else f"Basic {token}"


def _payhero_request(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    url = settings.payhero_api_base_url.rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", _authorization())
    request.add_header("Accept", "application/json")
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise HTTPException(502, f"PayHero request failed ({exc.code}): {detail}")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(502, f"Could not complete PayHero request: {exc}")


def _plan_json(plan: models.SubscriptionPlan) -> dict:
    return {
        "id": plan.id,
        "code": plan.code,
        "name": plan.name,
        "duration_days": plan.duration_days,
        "price_kes": plan.price_kes,
        "is_active": plan.is_active,
    }


def _payment_json(payment: models.PaymentTransaction) -> dict:
    return {
        "id": payment.id,
        "plan_id": payment.plan_id,
        "amount_kes": payment.amount_kes,
        "phone_number": payment.phone_number,
        "external_reference": payment.external_reference,
        "status": payment.status,
        "mpesa_receipt_number": payment.mpesa_receipt_number,
        "created_at": payment.created_at,
    }


def _activate_subscription(db: Session, payment: models.PaymentTransaction) -> None:
    if payment.status == "SUCCESS":
        return
    plan = db.get(models.SubscriptionPlan, payment.plan_id)
    if not plan:
        raise HTTPException(409, "The subscription plan no longer exists")
    now = utcnow()
    existing = db.scalar(
        select(models.Subscription)
        .where(models.Subscription.user_id == payment.user_id, models.Subscription.status == "ACTIVE")
        .order_by(models.Subscription.ends_at.desc())
    )
    start = now
    if existing:
        end = existing.ends_at
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if end > now:
            start = end
    payment.status = "SUCCESS"
    db.add(models.Subscription(
        user_id=payment.user_id,
        plan_id=payment.plan_id,
        payment_id=payment.id,
        status="ACTIVE",
        starts_at=start,
        ends_at=start + timedelta(days=plan.duration_days),
    ))
    db.commit()


def _refresh_status(db: Session, payment: models.PaymentTransaction) -> models.PaymentTransaction:
    if payment.status != "PENDING" or not payment.payhero_reference:
        return payment
    result = _payhero_request(
        "/api/v2/transaction-status?" + urllib.parse.urlencode({"reference": payment.payhero_reference})
    )
    status = str(result.get("status", "")).upper()
    if status == "SUCCESS":
        provider_receipt = result.get("provider_reference") or result.get("third_party_reference")
        if provider_receipt:
            payment.mpesa_receipt_number = str(provider_receipt)[:40]
        _activate_subscription(db, payment)
    elif status == "FAILED":
        payment.status = "FAILED"
        db.commit()
    return payment


class StkPushRequest(BaseModel):
    plan_id: int
    phone_number: str = Field(min_length=9, max_length=20)


class PlanPriceUpdate(BaseModel):
    price_kes: int = Field(ge=1, le=1_000_000)
    is_active: bool = True


@router.get("/api/subscription-plans")
def public_plans(db: Session = Depends(get_db)):
    plans = db.scalars(
        select(models.SubscriptionPlan).where(models.SubscriptionPlan.is_active.is_(True)).order_by(models.SubscriptionPlan.duration_days)
    ).all()
    return [_plan_json(plan) for plan in plans]


@router.get("/api/admin/subscription-plans")
def admin_plans(
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator")),
):
    plans = db.scalars(select(models.SubscriptionPlan).order_by(models.SubscriptionPlan.duration_days)).all()
    return [_plan_json(plan) for plan in plans]


@router.patch("/api/admin/subscription-plans/{plan_id}")
def update_plan(
    plan_id: int,
    data: PlanPriceUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator")),
):
    plan = db.get(models.SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Subscription plan not found")
    plan.price_kes = data.price_kes
    plan.is_active = data.is_active
    db.commit()
    db.refresh(plan)
    return _plan_json(plan)


@router.post("/api/payments/stk-push", status_code=202)
def initiate_stk_push(
    data: StkPushRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("student")),
):
    if not settings.payhero_public_base_url.strip() or not settings.payhero_callback_token.strip():
        raise HTTPException(503, "PayHero callback URL is not configured on the server")
    if settings.payhero_channel_id <= 0:
        raise HTTPException(503, "PayHero payment channel is not configured on the server")
    plan = db.get(models.SubscriptionPlan, data.plan_id)
    if not plan or not plan.is_active or plan.price_kes <= 0:
        raise HTTPException(400, "This subscription plan is not currently available")
    phone = normalize_ke_phone(data.phone_number)
    external_reference = "EXAMPREP-" + uuid.uuid4().hex[:20].upper()
    payment = models.PaymentTransaction(
        user_id=user.id,
        plan_id=plan.id,
        amount_kes=plan.price_kes,
        phone_number=phone,
        external_reference=external_reference,
        status="PENDING",
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)
    callback_url = (
        settings.payhero_public_base_url.rstrip("/")
        + "/api/payments/payhero/callback/"
        + settings.payhero_callback_token
    )
    try:
        result = _payhero_request("/api/v2/payments", "POST", {
            "amount": payment.amount_kes,
            "phone_number": phone,
            "channel_id": settings.payhero_channel_id,
            "provider": "m-pesa",
            "external_reference": external_reference,
            "customer_name": user.full_name,
            "callback_url": callback_url,
        })
    except Exception:
        payment.status = "FAILED"
        db.commit()
        raise
    if not result.get("success"):
        payment.status = "FAILED"
        payment.callback_payload = json.dumps(result)[:10000]
        db.commit()
        raise HTTPException(502, "PayHero did not accept the STK Push request")
    payment.payhero_reference = result.get("reference")
    payment.checkout_request_id = result.get("CheckoutRequestID")
    payment.callback_payload = json.dumps(result)[:10000]
    if not payment.payhero_reference:
        payment.status = "FAILED"
        db.commit()
        raise HTTPException(502, "PayHero accepted the request but returned no transaction reference")
    db.commit()
    return {
        "payment": _payment_json(payment),
        "provider_status": result.get("status", "QUEUED"),
        "message": "STK Push requested. Complete the prompt on your phone; subscription activates only after payment confirmation.",
    }


@router.get("/api/payments/{payment_id}")
def payment_status(
    payment_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    payment = db.get(models.PaymentTransaction, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    if user.role != "administrator" and payment.user_id != user.id:
        raise HTTPException(404, "Payment not found")
    payment = _refresh_status(db, payment)
    return _payment_json(payment)


@router.get("/api/subscriptions/me")
def my_subscription(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("student")),
):
    now = utcnow()
    rows = db.scalars(
        select(models.Subscription)
        .where(models.Subscription.user_id == user.id, models.Subscription.status == "ACTIVE")
        .order_by(models.Subscription.ends_at.desc())
    ).all()
    active = []
    for row in rows:
        end = row.ends_at if row.ends_at.tzinfo else row.ends_at.replace(tzinfo=timezone.utc)
        if end > now:
            plan = db.get(models.SubscriptionPlan, row.plan_id)
            active.append({"id": row.id, "plan": plan.name if plan else "Subscription", "starts_at": row.starts_at, "ends_at": row.ends_at, "status": row.status})
        else:
            row.status = "EXPIRED"
    db.commit()
    return {"active": bool(active), "subscription": active[0] if active else None}


@router.post("/api/payments/payhero/callback/{callback_token}")
async def payhero_callback(
    callback_token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    expected = settings.payhero_callback_token
    if not expected or not secrets.compare_digest(callback_token, expected):
        raise HTTPException(404, "Not found")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback payload")
    response = payload.get("response") if isinstance(payload, dict) else None
    if not isinstance(response, dict):
        raise HTTPException(400, "Invalid callback response")
    external_reference = str(response.get("ExternalReference", ""))
    payment = db.scalar(select(models.PaymentTransaction).where(models.PaymentTransaction.external_reference == external_reference))
    if not payment:
        raise HTTPException(404, "Payment reference not found")
    payment.callback_payload = json.dumps(payload)[:10000]
    callback_amount = response.get("Amount")
    try:
        if Decimal(str(callback_amount)) != Decimal(payment.amount_kes):
            payment.status = "FAILED"
            db.commit()
            raise HTTPException(400, "Payment amount does not match the expected amount")
    except (TypeError, ValueError, InvalidOperation):
        raise HTTPException(400, "Callback amount is missing or invalid")
    checkout_id = response.get("CheckoutRequestID")
    if payment.checkout_request_id and checkout_id and str(checkout_id) != payment.checkout_request_id:
        raise HTTPException(400, "Checkout request does not match")
    if payment.status == "SUCCESS":
        return {"received": True, "status": "SUCCESS"}
    if str(response.get("Status", "")).lower() == "success" or str(response.get("ResultCode", "")) == "0":
        # Verify independently against PayHero before granting access.
        if not payment.payhero_reference:
            db.commit()
            return {"received": True, "status": "PENDING_PROVIDER_REFERENCE"}
        provider_result = _payhero_request(
            "/api/v2/transaction-status?" + urllib.parse.urlencode({"reference": payment.payhero_reference})
        )
        if str(provider_result.get("status", "")).upper() != "SUCCESS":
            db.commit()
            return {"received": True, "status": "PENDING_VERIFICATION"}
        receipt = response.get("MpesaReceiptNumber") or provider_result.get("provider_reference") or provider_result.get("third_party_reference")
        if receipt:
            payment.mpesa_receipt_number = str(receipt)[:40]
        _activate_subscription(db, payment)
    else:
        payment.status = "FAILED"
        db.commit()
    return {"received": True, "status": payment.status}
