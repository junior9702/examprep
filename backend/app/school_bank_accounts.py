from fastapi import APIRouter, Depends, HTTPException, Request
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


def require_school_admin(request: Request, db: Session = Depends(get_db),
                         user: models.User = Depends(current_user)):
    if user.role == "administrator":
        return user
    if user.role == "school_admin":
        try:
            school_id = int(request.path_params.get("school_id"))
        except (TypeError, ValueError):
            school_id = None
        if school_id is not None:
            membership = db.scalar(select(models.SchoolAdminMembership).where(
                models.SchoolAdminMembership.school_id == school_id,
                models.SchoolAdminMembership.user_id == user.id,
                models.SchoolAdminMembership.is_active.is_(True)))
            if membership:
                return user
    raise HTTPException(403, "Insufficient permissions")


class BankAccountCreate(BaseModel):
    bank_name: str = Field(min_length=2, max_length=100)
    account_name: str = Field(min_length=2, max_length=160)
    account_number: str = Field(min_length=2, max_length=80)
    branch_name: str = Field(default="", max_length=100)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    payment_instructions: str = Field(default="", max_length=500)


class BankAccountStatus(BaseModel):
    is_active: bool


def account_data(row):
    return {
        "id": row.id, "school_id": row.school_id, "bank_name": row.bank_name,
        "account_name": row.account_name, "account_number": row.account_number,
        "branch_name": row.branch_name, "currency": row.currency,
        "payment_instructions": row.payment_instructions,
        "is_active": row.is_active, "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


@router.get("/api/admin/schools/{school_id}/bank-accounts")
def list_bank_accounts(school_id: int, db: Session = Depends(get_db),
                       admin: models.User = Depends(require_school_admin)):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    rows = db.scalars(select(models.SchoolBankAccount).where(
        models.SchoolBankAccount.school_id == school_id
    ).order_by(models.SchoolBankAccount.bank_name, models.SchoolBankAccount.id)).all()
    return {"school_id": school_id, "accounts": [account_data(row) for row in rows]}


@router.post("/api/admin/schools/{school_id}/bank-accounts", status_code=201)
def create_bank_account(school_id: int, data: BankAccountCreate,
                        db: Session = Depends(get_db),
                        admin: models.User = Depends(require_school_admin)):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    currency = data.currency.strip().upper()
    if currency != "KES":
        raise HTTPException(422, "School fee bank accounts currently support KES only")
    row = models.SchoolBankAccount(
        school_id=school_id, bank_name=data.bank_name.strip(),
        account_name=data.account_name.strip(),
        account_number=data.account_number.strip(),
        branch_name=data.branch_name.strip(), currency=currency,
        payment_instructions=data.payment_instructions.strip(),
        created_by=admin.id, is_active=True)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This bank account is already registered for the school")
    db.refresh(row)
    return {"account": account_data(row)}


@router.patch("/api/admin/schools/{school_id}/bank-accounts/{account_id}")
def update_bank_account_status(school_id: int, account_id: int,
                               data: BankAccountStatus,
                               db: Session = Depends(get_db),
                               admin: models.User = Depends(require_school_admin)):
    row = db.scalar(select(models.SchoolBankAccount).where(
        models.SchoolBankAccount.id == account_id,
        models.SchoolBankAccount.school_id == school_id))
    if not row:
        raise HTTPException(404, "Bank account not found")
    row.is_active = data.is_active
    db.commit()
    db.refresh(row)
    return {"account": account_data(row)}
