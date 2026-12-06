import hashlib
import re
import secrets
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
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


def require_school_access(school_id: int, db: Session, user: models.User):
    if user.role == "administrator":
        return
    if user.role == "school_admin" and db.scalar(select(models.SchoolAdminMembership.id).where(
        models.SchoolAdminMembership.school_id == school_id,
        models.SchoolAdminMembership.user_id == user.id,
        models.SchoolAdminMembership.is_active.is_(True)
    )):
        return
    raise HTTPException(403, "Insufficient permissions for this school")


def outstanding_balance(invoice: models.StudentFeeInvoice, db: Session) -> int:
    paid = db.scalar(select(func.coalesce(func.sum(models.StudentFeePayment.amount_kes), 0)).where(
        models.StudentFeePayment.invoice_id == invoice.id
    )) or 0
    return max(0, invoice.amount_kes - int(paid))


def find_invoice(reference: str, school_id: int, db: Session):
    match = re.search(r"(?i)(?:EXAMPREP[- ]?)?EPF[- ](\\d+)[- ](\\d+)", reference or "")
    if not match or int(match.group(1)) != school_id:
        return None
    return db.scalar(select(models.StudentFeeInvoice).where(
        models.StudentFeeInvoice.id == int(match.group(2)),
        models.StudentFeeInvoice.school_id == school_id
    ).with_for_update())


class BankWebhookPayload(BaseModel):
    transaction_id: str = Field(min_length=3, max_length=120)
    amount_kes: int = Field(gt=0, le=100_000_000)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    transaction_date: str = Field(default="", max_length=40)
    reference: str = Field(default="", max_length=160)
    narration: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=500)


def endpoint_view(row):
    return {
        "id": row.id,
        "school_id": row.school_id,
        "bank_account_id": row.bank_account_id,
        "is_active": row.is_active,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "webhook_path": f"/api/bank-webhooks/{row.id}",
    }


def event_view(row):
    return {
        "id": row.id,
        "bank_account_id": row.bank_account_id,
        "provider_transaction_id": row.provider_transaction_id,
        "amount_kes": row.amount_kes,
        "currency": row.currency,
        "transaction_date": row.transaction_date,
        "reference": row.reference,
        "narration": row.narration,
        "description": row.description,
        "status": row.status,
        "matched_invoice_id": row.matched_invoice_id,
        "student_payment_id": row.student_payment_id,
        "review_note": row.review_note,
        "received_at": row.received_at,
    }


@router.post("/api/admin/schools/{school_id}/bank-accounts/{account_id}/webhook-endpoint")
def create_or_rotate_webhook_endpoint(school_id: int, account_id: int,
                                      db: Session = Depends(get_db),
                                      user: models.User = Depends(current_user)):
    require_school_access(school_id, db, user)
    account = db.scalar(select(models.SchoolBankAccount).where(
        models.SchoolBankAccount.id == account_id,
        models.SchoolBankAccount.school_id == school_id,
        models.SchoolBankAccount.is_active.is_(True)
    ))
    if not account:
        raise HTTPException(404, "Active school bank account not found")
    token = secrets.token_urlsafe(40)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    endpoint = db.scalar(select(models.BankWebhookEndpoint).where(
        models.BankWebhookEndpoint.bank_account_id == account_id
    ).with_for_update())
    if endpoint:
        endpoint.token_hash = token_hash
        endpoint.is_active = True
    else:
        endpoint = models.BankWebhookEndpoint(
            school_id=school_id, bank_account_id=account_id,
            token_hash=token_hash, is_active=True, created_by=user.id)
        db.add(endpoint)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Webhook endpoint changed concurrently. Refresh and retry.")
    db.refresh(endpoint)
    return {
        "endpoint": endpoint_view(endpoint),
        "bearer_token": token,
        "warning": "Copy this token now. It is shown once and cannot be retrieved later.",
        "integration_status": "awaiting_bank_adapter",
    }


@router.get("/api/admin/schools/{school_id}/bank-webhook-endpoints")
def list_webhook_endpoints(school_id: int, db: Session = Depends(get_db),
                           user: models.User = Depends(current_user)):
    require_school_access(school_id, db, user)
    rows = db.scalars(select(models.BankWebhookEndpoint).where(
        models.BankWebhookEndpoint.school_id == school_id
    ).order_by(models.BankWebhookEndpoint.id)).all()
    return {"endpoints": [endpoint_view(row) for row in rows]}


@router.delete("/api/admin/schools/{school_id}/bank-webhook-endpoints/{endpoint_id}")
def disable_webhook_endpoint(school_id: int, endpoint_id: int,
                             db: Session = Depends(get_db),
                             user: models.User = Depends(current_user)):
    require_school_access(school_id, db, user)
    row = db.scalar(select(models.BankWebhookEndpoint).where(
        models.BankWebhookEndpoint.id == endpoint_id,
        models.BankWebhookEndpoint.school_id == school_id
    ))
    if not row:
        raise HTTPException(404, "Webhook endpoint not found")
    row.is_active = False
    db.commit()
    return {"disabled": True, "endpoint_id": row.id}


@router.post("/api/bank-webhooks/{endpoint_id}", status_code=202)
def receive_bank_webhook(endpoint_id: int, payload: BankWebhookPayload,
                          authorization: str | None = Header(default=None),
                          db: Session = Depends(get_db)):
    # A bank-specific adapter must authenticate the bank's original callback,
    # normalize it to this contract, then forward it with this one-time token.
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Webhook bearer token required")
    supplied_token = authorization[7:].strip()
    if not supplied_token or len(supplied_token) > 200:
        raise HTTPException(401, "Invalid webhook token")
    endpoint = db.scalar(select(models.BankWebhookEndpoint).where(
        models.BankWebhookEndpoint.id == endpoint_id,
        models.BankWebhookEndpoint.is_active.is_(True)
    ))
    if not endpoint:
        raise HTTPException(404, "Active webhook endpoint not found")
    supplied_hash = hashlib.sha256(supplied_token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(supplied_hash, endpoint.token_hash):
        raise HTTPException(401, "Invalid webhook token")
    if payload.currency.strip().upper() != "KES":
        raise HTTPException(422, "Only KES bank credits can be reconciled")
    transaction_id = payload.transaction_id.strip()
    if not transaction_id:
        raise HTTPException(422, "Bank transaction ID is required")
    existing = db.scalar(select(models.BankWebhookEvent).where(
        models.BankWebhookEvent.bank_account_id == endpoint.bank_account_id,
        models.BankWebhookEvent.provider_transaction_id == transaction_id
    ))
    if existing:
        return {"accepted": True, "duplicate": True, "event": event_view(existing)}

    reference_text = " ".join((payload.reference, payload.narration, payload.description))
    invoice = find_invoice(reference_text, endpoint.school_id, db)
    status, invoice_id, payment_id = "unmatched", None, None
    note = "No exact ExamPrep invoice reference found; administrator review required"
    if invoice:
        invoice_id = invoice.id
        remaining = outstanding_balance(invoice, db)
        duplicate_payment = db.scalar(select(models.StudentFeePayment.id).where(
            models.StudentFeePayment.school_id == endpoint.school_id,
            models.StudentFeePayment.transaction_reference == transaction_id
        ))
        if duplicate_payment:
            status, note = "review", "A payment already uses this bank transaction ID"
        elif remaining > 0 and payload.amount_kes <= remaining:
            safe_id = re.sub(r"[^A-Za-z0-9]", "", transaction_id)[:36] or "TXN"
            payment = models.StudentFeePayment(
                school_id=endpoint.school_id, invoice_id=invoice.id,
                receipt_number=f"BK-LIVE-{endpoint.bank_account_id}-{safe_id}"[:60],
                amount_kes=payload.amount_kes, payment_method="bank",
                transaction_reference=transaction_id,
                notes=f"Automatically reconciled from {db.get(models.SchoolBankAccount, endpoint.bank_account_id).bank_name} bank notification",
                received_by=endpoint.created_by)
            db.add(payment)
            db.flush()
            payment_id = payment.id
            status, note = "matched", "Automatically matched using the exact ExamPrep invoice reference"
        else:
            status, note = "review", "Deposit exceeds the outstanding invoice balance or invoice is already paid"

    event = models.BankWebhookEvent(
        school_id=endpoint.school_id, bank_account_id=endpoint.bank_account_id,
        endpoint_id=endpoint.id, provider_transaction_id=transaction_id,
        amount_kes=payload.amount_kes, currency="KES",
        transaction_date=payload.transaction_date.strip(),
        reference=payload.reference.strip(), narration=payload.narration.strip(),
        description=payload.description.strip(), status=status,
        matched_invoice_id=invoice_id, student_payment_id=payment_id,
        review_note=note)
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(models.BankWebhookEvent).where(
            models.BankWebhookEvent.bank_account_id == endpoint.bank_account_id,
            models.BankWebhookEvent.provider_transaction_id == transaction_id
        ))
        if existing:
            return {"accepted": True, "duplicate": True, "event": event_view(existing)}
        raise HTTPException(409, "Bank notification could not be saved; retry safely")
    db.refresh(event)
    return {"accepted": True, "duplicate": False, "event": event_view(event)}


@router.get("/api/admin/schools/{school_id}/bank-webhook-events")
def list_bank_webhook_events(school_id: int, status: str | None = None,
                             db: Session = Depends(get_db),
                             user: models.User = Depends(current_user)):
    require_school_access(school_id, db, user)
    query = select(models.BankWebhookEvent).where(
        models.BankWebhookEvent.school_id == school_id
    ).order_by(models.BankWebhookEvent.received_at.desc()).limit(500)
    if status in {"matched", "unmatched", "review"}:
        query = query.where(models.BankWebhookEvent.status == status)
    rows = db.scalars(query).all()
    return {"events": [event_view(row) for row in rows]}
