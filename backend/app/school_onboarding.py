from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
import re

from .database import get_db
from . import models
from .security import hash_password, decode_access_token
from .notifications import notify_school_contact

router = APIRouter()
bearer = HTTPBearer(auto_error=False)

class SchoolApplicationIn(BaseModel):
    school_name: str = Field(min_length=2, max_length=200)
    school_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    county: str = Field(min_length=2, max_length=100)
    school_type: str = Field(min_length=2, max_length=80)
    full_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(min_length=7, max_length=32)
    password: str = Field(min_length=8, max_length=128)

def platform_admin(credentials: HTTPAuthorizationCredentials | None, db: Session):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        user_id = int(decode_access_token(credentials.credentials)["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    if user.role != "administrator":
        raise HTTPException(403, "Platform administrator access required")
    return user

@router.post("/api/school-onboarding/applications", status_code=201)
def submit_school_application(data: SchoolApplicationIn, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address")
    code = data.school_code.strip().upper()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "This email already has an ExamPrep account. Sign in or use another authorised email.")
    if db.scalar(select(models.School).where(models.School.code == code)):
        raise HTTPException(409, "This school code is already in use. Choose a unique code.")
    applicant = models.User(full_name=data.full_name.strip(), email=email, phone=data.phone.strip(),
        password_hash=hash_password(data.password), role="school_admin", is_active=False)
    db.add(applicant)
    db.flush()
    school = models.School(name=data.school_name.strip(), code=code, county=data.county.strip(),
        is_active=False, created_by=applicant.id)
    db.add(school)
    db.flush()
    db.add(models.SchoolAdminMembership(school_id=school.id, user_id=applicant.id,
        is_active=False, previous_role="teacher", assigned_by=applicant.id))
    db.add(models.SchoolOnboardingApplication(school_id=school.id, applicant_id=applicant.id,
        school_type=data.school_type.strip(), status="pending"))
    db.commit()
    reference = f"EP-SCH-{school.id:06d}"
    notifications = notify_school_contact(db, "application_received", applicant, school, reference)
    return {"application_reference": reference,
        "message": "Your application has been submitted for review. Your principal account will be activated after verification.",
        "notifications": notifications}

@router.get("/api/admin/school-onboarding/applications")
def list_school_applications(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db)):
    platform_admin(credentials, db)
    schools = db.scalars(select(models.School).where(models.School.is_active.is_(False)).order_by(models.School.created_at.desc())).all()
    result = []
    for school in schools:
        applicant = db.get(models.User, school.created_by)
        application = db.scalar(select(models.SchoolOnboardingApplication).where(models.SchoolOnboardingApplication.school_id == school.id))
        result.append({"id": school.id, "name": school.name, "code": school.code,
            "county": school.county, "school_type": application.school_type if application else "",
            "applicant": applicant.full_name if applicant else "", "email": applicant.email if applicant else "",
            "status": application.status if application else "pending"})
    return result

@router.post("/api/admin/school-onboarding/applications/{school_id}/approve")
def approve_school_application(school_id: int,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db)):
    admin = platform_admin(credentials, db)
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School application not found")
    if school.is_active:
        raise HTTPException(409, "School is already active")
    applicant = db.get(models.User, school.created_by)
    if not applicant:
        raise HTTPException(409, "Applicant account is missing")
    membership = db.scalar(select(models.SchoolAdminMembership).where(
        models.SchoolAdminMembership.school_id == school.id,
        models.SchoolAdminMembership.user_id == applicant.id))
    if not membership:
        membership = models.SchoolAdminMembership(school_id=school.id, user_id=applicant.id,
            previous_role="teacher", assigned_by=admin.id)
        db.add(membership)
    membership.is_active = True
    membership.assigned_by = admin.id
    application = db.scalar(select(models.SchoolOnboardingApplication).where(models.SchoolOnboardingApplication.school_id == school.id))
    if application:
        from datetime import datetime, timezone
        application.status = "approved"
        application.reviewed_by = admin.id
        application.reviewed_at = datetime.now(timezone.utc)
    applicant.role = "school_admin"
    applicant.is_active = True
    school.is_active = True
    db.commit()
    reference = f"EP-SCH-{school.id:06d}"
    notifications = notify_school_contact(db, "application_approved", applicant, school, reference)
    return {"approved": True, "school_id": school.id, "principal_email": applicant.email,
        "notifications": notifications}


@router.post("/api/admin/school-onboarding/applications/{school_id}/notifications/retry")
def retry_school_notifications(school_id: int, event: str = "application_received",
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db)):
    platform_admin(credentials, db)
    if event not in {"application_received", "application_approved"}:
        raise HTTPException(400, "Unsupported notification event")
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School application not found")
    application = db.scalar(select(models.SchoolOnboardingApplication).where(
        models.SchoolOnboardingApplication.school_id == school.id))
    if event == "application_approved" and (not school.is_active or not application or application.status != "approved"):
        raise HTTPException(409, "Approval notifications can only be sent after the school is approved")
    principal = db.get(models.User, school.created_by)
    if not principal:
        raise HTTPException(409, "Principal account is missing")
    reference = f"EP-SCH-{school.id:06d}"
    return {"school_id": school.id, "event": event,
        "notifications": notify_school_contact(db, event, principal, school, reference)}
