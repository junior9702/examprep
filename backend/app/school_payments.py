import os
import re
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


def require_admin(request: Request, db: Session = Depends(get_db),
                  user: models.User = Depends(current_user)):
    if user.role == "administrator":
        return user
    if user.role == "school_admin":
        school_id = request.path_params.get("school_id")
        try:
            school_id = int(school_id)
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


class SchoolPaymentChannelUpdate(BaseModel):
    provider: str = "payhero"
    account_type: str
    account_number: str = Field(min_length=2, max_length=40)
    account_reference: str = Field(default="", max_length=80)
    channel_id: int = Field(gt=0)
    credential_key: str = Field(min_length=2, max_length=48, pattern=r"^[A-Z][A-Z0-9_]*$")
    is_active: bool = False


def _credential_env_name(key: str) -> str:
    return f"PAYHERO_{key}_AUTH"


def _channel_data(channel, db):
    secret_name = _credential_env_name(channel.credential_key)
    credential_configured = bool(os.getenv(secret_name, "").strip())
    return {
        "id": channel.id,
        "school_id": channel.school_id,
        "provider": channel.provider,
        "account_type": channel.account_type,
        "account_number": channel.account_number,
        "account_reference": channel.account_reference,
        "channel_id": channel.channel_id,
        "credential_key": channel.credential_key,
        "credential_configured": credential_configured,
        "is_active": channel.is_active,
        "ready": bool(channel.is_active and credential_configured),
        "updated_at": channel.updated_at,
    }


@router.get("/api/admin/schools/{school_id}/payment-channel")
def get_school_payment_channel(school_id: int, db: Session = Depends(get_db),
                               admin: models.User = Depends(require_admin)):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    channel = db.scalar(select(models.SchoolPaymentChannel).where(
        models.SchoolPaymentChannel.school_id == school_id))
    if not channel:
        return {"school_id": school_id, "configured": False, "channel": None}
    return {"school_id": school_id, "configured": True, "channel": _channel_data(channel, db)}


@router.put("/api/admin/schools/{school_id}/payment-channel")
def save_school_payment_channel(school_id: int, data: SchoolPaymentChannelUpdate,
                                db: Session = Depends(get_db),
                                admin: models.User = Depends(require_admin)):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    if data.provider != "payhero":
        raise HTTPException(422, "Only PayHero is currently supported")
    if data.account_type not in {"paybill", "till"}:
        raise HTTPException(422, "Account type must be paybill or till")
    key = data.credential_key.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,47}", key):
        raise HTTPException(422, "Credential key must use uppercase letters, numbers and underscores")
    secret_name = _credential_env_name(key)
    if data.is_active and not os.getenv(secret_name, "").strip():
        raise HTTPException(409, f"PayHero credentials are not installed for this school yet ({secret_name})")
    duplicate = db.scalar(select(models.SchoolPaymentChannel).where(
        models.SchoolPaymentChannel.credential_key == key,
        models.SchoolPaymentChannel.channel_id == data.channel_id,
        models.SchoolPaymentChannel.school_id != school_id))
    if duplicate:
        raise HTTPException(409, "This PayHero channel is already assigned to another school")
    channel = db.scalar(select(models.SchoolPaymentChannel).where(
        models.SchoolPaymentChannel.school_id == school_id))
    values = {
        "provider": "payhero",
        "account_type": data.account_type,
        "account_number": data.account_number.strip(),
        "account_reference": data.account_reference.strip(),
        "channel_id": data.channel_id,
        "credential_key": key,
        "is_active": data.is_active,
        "configured_by": admin.id,
    }
    if channel:
        for field, value in values.items():
            setattr(channel, field, value)
    else:
        channel = models.SchoolPaymentChannel(school_id=school_id, **values)
        db.add(channel)
    db.commit()
    db.refresh(channel)
    return {"school_id": school_id, "configured": True, "channel": _channel_data(channel, db)}
