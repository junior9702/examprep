import hmac
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        user_id = int(decode_access_token(credentials.credentials)["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    return user


class StkPushRequest(BaseModel):
    phone_number: str = Field(min_length=9, max_length=16)


def _phone(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    elif digits.startswith("254") and len(digits) == 12:
        pass
    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise HTTPException(422, "Enter a valid Kenyan M-Pesa number, for example 0712345678")
    return digits


def _invoice_balance(invoice, db):
    payments = db.scalars(select(models.StudentFeePayment).where(
        models.StudentFeePayment.invoice_id == invoice.id)).all()
    return max(0, invoice.amount_kes - sum(p.amount_kes for p in payments))


def _invoice_access(invoice_id: int, user, db):
    invoice = db.get(models.StudentFeeInvoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "Fee invoice not found")
    if user.role == "student" and invoice.student_id == user.id:
        return invoice
    if user.role == "parent":
        link = db.scalar(select(models.ParentStudentLink).where(
            models.ParentStudentLink.parent_id == user.id,
            models.ParentStudentLink.student_id == invoice.student_id))
        if link:
            return invoice
    raise HTTPException(404, "Fee invoice not found")


def _attempt_view(attempt, db):
    return {
        "id": attempt.id,
        "invoice_id": attempt.invoice_id,
        "external_reference": attempt.external_reference,
        "status": attempt.status.lower(),
        "amount_kes": attempt.amount_kes,
        "phone_number": attempt.phone_number,
        "mpesa_receipt_number": attempt.mpesa_receipt_number or "",
        "message": attempt.result_description or "",
        "created_at": attempt.created_at,
        "updated_at": attempt.updated_at,
        "receipt": next((p.receipt_number for p in db.scalars(
            select(models.StudentFeePayment).where(
                models.StudentFeePayment.transaction_reference == (attempt.mpesa_receipt_number or "__none__")
            )).all()), "")
    }


@router.post("/api/fee-invoices/{invoice_id}/mpesa/stk-push", status_code=202)
def initiate_school_fee_stk_push(invoice_id: int, data: StkPushRequest,
                                 db: Session = Depends(get_db),
                                 user: models.User = Depends(current_user)):
    if user.role not in {"student", "parent"}:
        raise HTTPException(403, "Only a learner or linked parent can initiate fee payment")
    invoice = _invoice_access(invoice_id, user, db)
    balance = _invoice_balance(invoice, db)
    if balance <= 0:
        raise HTTPException(409, "This invoice has no outstanding balance")
    channel = db.scalar(select(models.SchoolPaymentChannel).where(
        models.SchoolPaymentChannel.school_id == invoice.school_id,
        models.SchoolPaymentChannel.is_active.is_(True)))
    if not channel:
        raise HTTPException(409, "This school has not enabled online M-Pesa payments")
    auth = os.getenv(f"PAYHERO_{channel.credential_key}_AUTH", "").strip()
    callback_token = os.getenv("PAYHERO_CALLBACK_TOKEN", "").strip()
    callback_base = os.getenv("PAYHERO_SCHOOL_CALLBACK_URL", "").strip().rstrip("/")
    if not auth:
        raise HTTPException(503, "The school's PayHero credentials are not installed")
    if not callback_token or len(callback_token) < 32 or not callback_base.startswith("https://"):
        raise HTTPException(503, "The secure PayHero callback URL is not configured")
    phone = _phone(data.phone_number)
    external_reference = f"EPF-{invoice.school_id}-{invoice.id}-{uuid.uuid4().hex[:12].upper()}"
    attempt = models.SchoolFeePaymentAttempt(
        school_id=invoice.school_id, invoice_id=invoice.id,
        external_reference=external_reference, amount_kes=balance,
        phone_number=phone, status="PENDING"
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    callback_url = f"{callback_base}/api/payments/payhero/school-callback/{callback_token}"
    payload = {
        "amount": balance,
        "phone_number": phone,
        "channel_id": channel.channel_id,
        "provider": "m-pesa",
        "external_reference": external_reference,
        "customer_name": user.full_name,
        "callback_url": callback_url
    }
    try:
        response = httpx.post(
            "https://backend.payhero.co.ke/api/v2/payments",
            json=payload,
            headers={"Authorization": auth, "Content-Type": "application/json"},
            timeout=20.0
        )
        response.raise_for_status()
        result = response.json()
        if result.get("success") is not True or not result.get("CheckoutRequestID"):
            raise ValueError("PayHero did not return a valid checkout request")
        attempt.payhero_reference = str(result.get("reference") or "")[:120]
        attempt.checkout_request_id = str(result["CheckoutRequestID"])[:160]
        attempt.status = "QUEUED"
        attempt.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        failed = db.get(models.SchoolFeePaymentAttempt, attempt.id)
        if failed and failed.status == "PENDING":
            failed.status = "INITIATION_FAILED"
            failed.result_description = "PayHero could not accept the payment request. Try again or contact the school."
            db.commit()
        raise HTTPException(502, "Could not initiate M-Pesa payment. No payment has been recorded.")
    return {
        "attempt_id": attempt.id, "status": "queued",
        "message": "M-Pesa prompt requested. Complete the prompt on your phone; this is not yet a confirmed payment."
    }


@router.get("/api/fee-payment-attempts/{attempt_id}")
def get_school_fee_payment_attempt(attempt_id: int, db: Session = Depends(get_db),
                                   user: models.User = Depends(current_user)):
    attempt = db.get(models.SchoolFeePaymentAttempt, attempt_id)
    if not attempt:
        raise HTTPException(404, "Payment attempt not found")
    invoice = _invoice_access(attempt.invoice_id, user, db)
    return _attempt_view(attempt, db)


@router.post("/api/payments/payhero/school-callback/{callback_token}")
async def payhero_school_fee_callback(callback_token: str, request: Request,
                                      db: Session = Depends(get_db)):
    expected = os.getenv("PAYHERO_CALLBACK_TOKEN", "").strip()
    if not expected or not hmac.compare_digest(callback_token, expected):
        raise HTTPException(404, "Not found")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid callback JSON")
    if not isinstance(payload, dict) or payload.get("status") is not True:
        raise HTTPException(422, "PayHero callback was not marked successful")
    result = payload.get("response")
    if not isinstance(result, dict):
        raise HTTPException(400, "Invalid PayHero callback payload")
    external_reference = str(result.get("ExternalReference") or "").strip()
    checkout_id = str(result.get("CheckoutRequestID") or "").strip()
    if not external_reference or not checkout_id:
        raise HTTPException(400, "Missing payment reference")
    attempt = db.scalar(select(models.SchoolFeePaymentAttempt).where(
        models.SchoolFeePaymentAttempt.external_reference == external_reference).with_for_update())
    if not attempt:
        raise HTTPException(404, "Payment attempt not found")
    if attempt.checkout_request_id and not secrets.compare_digest(
        attempt.checkout_request_id, checkout_id
    ):
        raise HTTPException(409, "Checkout request does not match")
    # Repeated callbacks are acknowledged without creating another receipt.
    if attempt.status == "SUCCESS":
        return {"received": True, "duplicate": True}
    amount = result.get("Amount")
    try:
        amount_text = str(amount).strip()
        amount = int(amount_text)
        result_code = int(result.get("ResultCode"))
        if str(amount) != amount_text:
            raise ValueError("M-Pesa amount must be a whole number")
    except (TypeError, ValueError):
        raise HTTPException(422, "Invalid payment result")
    if result_code != 0 or str(result.get("Status") or "").lower() != "success":
        attempt.status = "FAILED"
        attempt.result_description = str(result.get("ResultDesc") or "Payment was not completed")[:500]
        attempt.callback_payload = json.dumps(payload, ensure_ascii=False)[:12000]
        attempt.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"received": True, "status": "failed"}
    if amount != attempt.amount_kes:
        attempt.status = "REVIEW"
        attempt.result_description = "Callback amount did not match the requested amount"
        attempt.callback_payload = json.dumps(payload, ensure_ascii=False)[:12000]
        attempt.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"received": True, "status": "review"}
    receipt = str(result.get("MpesaReceiptNumber") or "").strip().upper()
    if not receipt or len(receipt) > 40:
        raise HTTPException(422, "Missing M-Pesa receipt number")
    if db.scalar(select(models.SchoolFeePaymentAttempt).where(
        models.SchoolFeePaymentAttempt.mpesa_receipt_number == receipt,
        models.SchoolFeePaymentAttempt.id != attempt.id)):
        raise HTTPException(409, "M-Pesa receipt already processed")
    if db.scalar(select(models.StudentFeePayment).where(
        models.StudentFeePayment.school_id == attempt.school_id,
        models.StudentFeePayment.transaction_reference == receipt)):
        raise HTTPException(409, "M-Pesa receipt already recorded")
    invoice = db.scalar(select(models.StudentFeeInvoice).where(
        models.StudentFeeInvoice.id == attempt.invoice_id).with_for_update())
    if not invoice or invoice.school_id != attempt.school_id:
        raise HTTPException(409, "Invoice and school do not match")
    remaining = _invoice_balance(invoice, db)
    if amount > remaining:
        attempt.status = "REVIEW"
        attempt.result_description = "Payment exceeds the current invoice balance; manual reconciliation is required"
        attempt.mpesa_receipt_number = receipt
        attempt.callback_payload = json.dumps(payload, ensure_ascii=False)[:12000]
        attempt.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"received": True, "status": "review"}
    payment = models.StudentFeePayment(
        school_id=invoice.school_id, invoice_id=invoice.id,
        receipt_number=f"MPESA-{receipt}", amount_kes=amount,
        payment_method="mpesa", transaction_reference=receipt,
        payer_name=str(result.get("Phone") or "")[:160],
        notes="Automatically reconciled from PayHero callback",
        received_by=invoice.created_by
    )
    db.add(payment)
    attempt.status = "SUCCESS"
    attempt.mpesa_receipt_number = receipt
    attempt.result_description = str(result.get("ResultDesc") or "Payment confirmed")[:500]
    attempt.callback_payload = json.dumps(payload, ensure_ascii=False)[:12000]
    attempt.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"received": True, "status": "success"}


@router.get("/api/admin/fee-invoices/{invoice_id}/mpesa-attempts")
def list_school_fee_payment_attempts(invoice_id: int, db: Session = Depends(get_db),
                                     credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        uid = int(decode_access_token(credentials.credentials)["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, uid)
    if not user or not user.is_active or user.role not in {"administrator", "school_admin"}:
        raise HTTPException(403, "Insufficient permissions")
    invoice = db.get(models.StudentFeeInvoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "Fee invoice not found")
    if user.role == "school_admin":
        membership = db.scalar(select(models.SchoolAdminMembership).where(
            models.SchoolAdminMembership.school_id == invoice.school_id,
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True)))
        if not membership:
            raise HTTPException(403, "Insufficient permissions")
    attempts = db.scalars(select(models.SchoolFeePaymentAttempt).where(
        models.SchoolFeePaymentAttempt.invoice_id == invoice_id
    ).order_by(models.SchoolFeePaymentAttempt.created_at.desc())).all()
    return [{"id": x.id, "status": x.status.lower(), "amount_kes": x.amount_kes,
             "phone_number": x.phone_number, "created_at": x.created_at,
             "message": x.result_description or ""} for x in attempts]
