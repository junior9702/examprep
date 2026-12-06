import csv
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        uid = int(decode_access_token(credentials.credentials)["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, uid)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    return user


def school_admin(request_school_id: int, db: Session, user: models.User):
    if user.role == "administrator":
        return
    if user.role != "school_admin" or not db.scalar(select(models.SchoolAdminMembership).where(
        models.SchoolAdminMembership.school_id == request_school_id,
        models.SchoolAdminMembership.user_id == user.id,
        models.SchoolAdminMembership.is_active.is_(True)
    )):
        raise HTTPException(403, "Insufficient permissions for this school")


def balance(invoice, db):
    paid = db.scalar(select(models.StudentFeePayment.amount_kes).where(
        models.StudentFeePayment.invoice_id == invoice.id
    ))
    # Sum in SQL so partial payments are included.
    from sqlalchemy import func
    paid = db.scalar(select(func.coalesce(func.sum(models.StudentFeePayment.amount_kes), 0)).where(
        models.StudentFeePayment.invoice_id == invoice.id
    )) or 0
    return max(0, invoice.amount_kes - int(paid))


def invoice_from_reference(reference: str, school_id: int, db: Session):
    match = re.search(r"(?i)(?:EXAMPREP[- ]?)?EPF[- ](\d+)[- ](\d+)", reference or "")
    if not match or int(match.group(1)) != school_id:
        return None
    return db.scalar(select(models.StudentFeeInvoice).where(
        models.StudentFeeInvoice.id == int(match.group(2)),
        models.StudentFeeInvoice.school_id == school_id
    ))


def transaction_view(row):
    return {
        "id": row.id, "import_id": row.import_id,
        "transaction_reference": row.transaction_reference,
        "transaction_date": row.transaction_date,
        "description": row.description, "narration": row.narration,
        "amount_kes": row.amount_kes, "status": row.status,
        "matched_invoice_id": row.matched_invoice_id,
        "student_payment_id": row.student_payment_id,
        "review_note": row.review_note, "created_at": row.created_at
    }


class ReconcileRequest(BaseModel):
    invoice_id: int = Field(gt=0)


@router.post("/api/admin/schools/{school_id}/bank-accounts/{account_id}/statement-imports", status_code=201)
async def import_bank_statement(school_id: int, account_id: int,
                                file: UploadFile = File(...),
                                db: Session = Depends(get_db),
                                user: models.User = Depends(current_user)):
    school_admin(school_id, db, user)
    account = db.scalar(select(models.SchoolBankAccount).where(
        models.SchoolBankAccount.id == account_id,
        models.SchoolBankAccount.school_id == school_id,
        models.SchoolBankAccount.is_active.is_(True)
    ))
    if not account:
        raise HTTPException(404, "Active school bank account not found")
    if Path(file.filename or "").suffix.lower() != ".csv":
        raise HTTPException(415, "Upload a CSV bank statement. Excel and PDF imports are not enabled yet.")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Bank statement must be 5 MB or smaller")
    try:
        decoded = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames:
            raise ValueError("Missing CSV header")
        normalized = {re.sub(r"[^a-z0-9]", "", h.lower()): h for h in reader.fieldnames if h}
        def column(*aliases):
            return next((normalized[a] for a in aliases if a in normalized), None)
        ref_col = column("transactionid", "transactionreference", "reference", "ref", "receipt", "documentnumber")
        amount_col = column("amount", "credit", "creditamount", "deposit", "depositamount")
        date_col = column("date", "transactiondate", "valuedate", "bookingdate")
        desc_col = column("description", "details", "narration", "particulars")
        narration_col = column("narration", "reference", "paymentdetails", "description", "details")
        if not ref_col or not amount_col:
            raise ValueError("CSV needs transaction reference/ID and amount (or credit/deposit) columns")
        parsed = []
        for index, row in enumerate(reader, start=1):
            if index > MAX_ROWS:
                raise HTTPException(413, f"Statement exceeds {MAX_ROWS} rows")
            ref = str(row.get(ref_col) or "").strip()[:120]
            raw_amount = str(row.get(amount_col) or "").strip().replace(",", "").replace("KES", "").replace("KSh", "").strip()
            if not ref or not raw_amount:
                continue
            try:
                amount_decimal = Decimal(raw_amount)
                if amount_decimal != amount_decimal.to_integral_value() or amount_decimal <= 0:
                    raise ValueError()
                amount = int(amount_decimal)
            except (InvalidOperation, ValueError):
                raise ValueError(f"Invalid positive whole-shilling amount on CSV row {index + 1}")
            date_value = str(row.get(date_col) or "").strip()[:40] if date_col else ""
            desc = str(row.get(desc_col) or "").strip()[:500] if desc_col else ""
            narration = str(row.get(narration_col) or "").strip()[:500] if narration_col else ""
            parsed.append((ref, amount, date_value, desc, narration))
    except HTTPException:
        raise
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(422, str(exc) or "Could not read this CSV statement")
    if not parsed:
        raise HTTPException(422, "No valid credit transactions were found in the CSV")
    batch = models.BankStatementImport(
        school_id=school_id, bank_account_id=account_id,
        uploaded_by=user.id, filename=Path(file.filename or "statement.csv").name[:255],
        total_rows=len(parsed))
    db.add(batch)
    db.flush()
    seen = set()
    matched = review = duplicate = 0
    for ref, amount, date_value, desc, narration in parsed:
        status, invoice_id, payment_id, note = "unmatched", None, None, "No exact ExamPrep invoice reference found"
        already_imported = (ref in seen or db.scalar(select(models.BankStatementTransaction.id).where(
            models.BankStatementTransaction.bank_account_id == account_id,
            models.BankStatementTransaction.transaction_reference == ref
        )) or db.scalar(select(models.StudentFeePayment.id).where(
            models.StudentFeePayment.school_id == school_id,
            models.StudentFeePayment.transaction_reference == ref
        )))
        if already_imported:
            duplicate += 1
            continue
        seen.add(ref)
        reference_text = " ".join((ref, desc, narration))
            invoice = invoice_from_reference(reference_text, school_id, db)
            if invoice:
                invoice_id = invoice.id
                remaining = balance(invoice, db)
                if amount <= remaining and remaining > 0:
                    payment = models.StudentFeePayment(
                        school_id=school_id, invoice_id=invoice.id,
                        receipt_number=f"BANK-{account_id}-{re.sub(r'[^A-Za-z0-9]', '', ref)[:42]}",
                        amount_kes=amount, payment_method="bank",
                        transaction_reference=ref,
                        payer_name="", notes=f"Imported from {account.bank_name} statement",
                        received_by=user.id)
                    db.add(payment)
                    db.flush()
                    payment_id = payment.id
                    status, note = "matched", "Automatically matched using the exact ExamPrep invoice reference"
                    matched += 1
                else:
                    status, note = "review", "Deposit exceeds the outstanding balance or invoice is already paid"
                    review += 1
            else:
                review += 1
                status, note = "unmatched", "No exact ExamPrep invoice reference found; administrator review required"
        db.add(models.BankStatementTransaction(
            import_id=batch.id, school_id=school_id, bank_account_id=account_id,
            transaction_reference=ref, transaction_date=date_value,
            description=desc, narration=narration, amount_kes=amount,
            status=status, matched_invoice_id=invoice_id,
            student_payment_id=payment_id, review_note=note))
    batch.matched_rows, batch.review_rows, batch.duplicate_rows = matched, review, duplicate
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A bank transaction was imported concurrently. Refresh and retry the statement.")
    return {"import_id": batch.id, "total_rows": len(parsed), "matched": matched,
            "needs_review": review, "duplicates": duplicate,
            "message": "Only exact invoice-reference matches were credited automatically."}


@router.get("/api/admin/schools/{school_id}/bank-reconciliation")
def list_bank_reconciliation(school_id: int, status: str | None = None,
                             db: Session = Depends(get_db),
                             user: models.User = Depends(current_user)):
    school_admin(school_id, db, user)
    query = select(models.BankStatementTransaction).where(
        models.BankStatementTransaction.school_id == school_id
    ).order_by(models.BankStatementTransaction.created_at.desc()).limit(500)
    if status in {"matched", "unmatched", "review", "duplicate"}:
        query = query.where(models.BankStatementTransaction.status == status)
    return {"transactions": [transaction_view(x) for x in db.scalars(query).all()]}


@router.post("/api/admin/schools/{school_id}/bank-reconciliation/{transaction_id}/match")
def manually_match_bank_transaction(school_id: int, transaction_id: int,
                                    data: ReconcileRequest,
                                    db: Session = Depends(get_db),
                                    user: models.User = Depends(current_user)):
    school_admin(school_id, db, user)
    row = db.scalar(select(models.BankStatementTransaction).where(
        models.BankStatementTransaction.id == transaction_id,
        models.BankStatementTransaction.school_id == school_id
    ).with_for_update())
    if not row:
        raise HTTPException(404, "Bank transaction not found")
    if row.status == "matched":
        return {"transaction": transaction_view(row), "duplicate": True}
    if row.status == "duplicate":
        raise HTTPException(409, "Duplicate bank transaction cannot be matched")
    invoice = db.scalar(select(models.StudentFeeInvoice).where(
        models.StudentFeeInvoice.id == data.invoice_id,
        models.StudentFeeInvoice.school_id == school_id
    ).with_for_update())
    if not invoice:
        raise HTTPException(404, "Invoice not found in this school")
    if row.amount_kes > balance(invoice, db) or balance(invoice, db) <= 0:
        raise HTTPException(409, "Deposit is greater than the outstanding invoice balance")
    payment = models.StudentFeePayment(
        school_id=school_id, invoice_id=invoice.id,
        receipt_number=f"BANK-{row.bank_account_id}-{re.sub(r'[^A-Za-z0-9]', '', row.transaction_reference)[:42]}",
        amount_kes=row.amount_kes, payment_method="bank",
        transaction_reference=row.transaction_reference,
        notes="Manually reconciled from imported bank statement",
        received_by=user.id)
    db.add(payment)
    db.flush()
    row.status, row.matched_invoice_id, row.student_payment_id = "matched", invoice.id, payment.id
    row.review_note = "Matched by school administrator"
    db.commit()
    db.refresh(row)
    return {"transaction": transaction_view(row), "receipt_number": payment.receipt_number}
