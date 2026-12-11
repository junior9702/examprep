from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not credentials: raise HTTPException(401, "Authentication required")
    try: uid = int(decode_access_token(credentials.credentials)["sub"])
    except Exception: raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, uid)
    if not user or not user.is_active: raise HTTPException(401, "Account unavailable")
    return user

class ReportCreate(BaseModel):
    student_id: int | None = Field(default=None, gt=0)
    class_id: int | None = Field(default=None, gt=0)
    category: str = Field(min_length=3, max_length=40)
    urgency: str = Field(default="normal", pattern="^(normal|urgent|immediate)$")
    description: str = Field(min_length=10, max_length=12000)
class CaseUpdate(BaseModel):
    status: str = Field(pattern="^(open|reviewing|referred|resolved)$")
    assigned_to: int | None = Field(default=None, gt=0)
class NoteCreate(BaseModel):
    note: str = Field(min_length=3, max_length=5000)
class ReferralCreate(BaseModel):
    referral_type: str = Field(pattern="^(school_counsellor|health_provider|child_protection|emergency_services|other)$")
    destination: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=5, max_length=5000)

def event(db, case_id, actor_id, event_type, details=""):
    db.add(models.SafeguardingCaseEvent(case_id=case_id, actor_id=actor_id, event_type=event_type, details=details[:500]))

def case_summary(row, db):
    student, school = db.get(models.User, row.student_id), db.get(models.School, row.school_id)
    reporter = db.get(models.User, row.reporter_id)
    assignee = db.get(models.User, row.assigned_to) if row.assigned_to else None
    return {"id": row.id, "school_id": row.school_id, "school_name": school.name if school else "", "class_id": row.class_id,
        "student_id": row.student_id, "student_name": student.full_name if student else "", "reporter_id": row.reporter_id,
        "reporter_name": reporter.full_name if reporter else "", "assigned_to": row.assigned_to, "assignee_name": assignee.full_name if assignee else "",
        "category": row.category, "urgency": row.urgency, "description": row.description, "status": row.status,
        "created_at": row.created_at, "updated_at": row.updated_at}

def can_manage(row, user, db):
    if user.role == "administrator": return True
    if user.role == "school_admin":
        return db.scalar(select(models.SchoolAdminMembership.id).where(
            models.SchoolAdminMembership.school_id == row.school_id,
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))) is not None
    if user.role == "teacher" and row.assigned_to == user.id:
        return db.scalar(select(models.TeacherClassAssignment.id).where(models.TeacherClassAssignment.class_id == row.class_id, models.TeacherClassAssignment.teacher_id == user.id)) is not None
    return False

@router.post("/api/wellbeing/reports", status_code=201)
def create_report(data: ReportCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role not in ("student", "parent", "teacher", "administrator"): raise HTTPException(403, "Reporting is not available to this account")
    if data.category not in ("bullying", "safety", "mental_wellbeing", "health_concern", "neglect", "harassment", "other"): raise HTTPException(422, "Choose a valid report category")
    student_id = user.id if user.role == "student" else data.student_id
    if not student_id: raise HTTPException(422, "Select the learner this report concerns")
    student = db.get(models.User, student_id)
    if not student or student.role != "student" or not student.is_active: raise HTTPException(404, "Learner not found")
    if user.role == "student" and data.student_id not in (None, user.id): raise HTTPException(403, "Students can only report a concern about themselves")
    if user.role == "parent" and not db.scalar(select(models.ParentStudentLink.id).where(models.ParentStudentLink.parent_id == user.id, models.ParentStudentLink.student_id == student_id)): raise HTTPException(403, "You can only report for a linked learner")
    enrollment_query = select(models.SchoolEnrollment).where(models.SchoolEnrollment.student_id == student_id)
    if data.class_id: enrollment_query = enrollment_query.where(models.SchoolEnrollment.class_id == data.class_id)
    enrollment = db.scalars(enrollment_query).first()
    if not enrollment: raise HTTPException(422, "Learner must be enrolled in the selected class")
    cls = db.get(models.SchoolClass, enrollment.class_id)
    if not cls: raise HTTPException(422, "Class is unavailable")
    if user.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment.id).where(models.TeacherClassAssignment.class_id == cls.id, models.TeacherClassAssignment.teacher_id == user.id)): raise HTTPException(403, "Teachers can only report concerns for their assigned classes")
    row = models.SafeguardingCase(school_id=cls.school_id, class_id=cls.id, student_id=student_id, reporter_id=user.id, category=data.category, urgency=data.urgency, description=data.description.strip())
    db.add(row); db.flush(); event(db, row.id, user.id, "reported", "New confidential wellbeing report submitted"); db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status, "category": row.category, "urgency": row.urgency, "created_at": row.created_at, "message": "Your report has been submitted confidentially."}

@router.get("/api/wellbeing/my-reports")
def my_reports(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = db.scalars(select(models.SafeguardingCase).where(models.SafeguardingCase.reporter_id == user.id).order_by(models.SafeguardingCase.created_at.desc()).limit(100)).all()
    return [{"id": r.id, "category": r.category, "urgency": r.urgency, "status": r.status, "created_at": r.created_at, "updated_at": r.updated_at} for r in rows]

@router.get("/api/admin/wellbeing/cases")
def admin_cases(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    query = select(models.SafeguardingCase)
    if user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        query = query.where(models.SafeguardingCase.school_id.in_(school_ids))
    elif user.role != "administrator":
        raise HTTPException(403, "School administrator access required")
    rows = db.scalars(query.order_by(models.SafeguardingCase.urgency.desc(), models.SafeguardingCase.updated_at.desc()).limit(500)).all()
    return [case_summary(r, db) for r in rows]

@router.get("/api/teacher/wellbeing/cases")
def teacher_cases(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "teacher": raise HTTPException(403, "Teacher access required")
    rows = db.scalars(select(models.SafeguardingCase).where(models.SafeguardingCase.assigned_to == user.id).order_by(models.SafeguardingCase.updated_at.desc()).limit(200)).all()
    return [case_summary(r, db) for r in rows if can_manage(r, user, db)]

@router.get("/api/wellbeing/cases/{case_id}")
def case_detail(case_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.SafeguardingCase, case_id)
    if not row: raise HTTPException(404, "Case not found")
    if user.id == row.reporter_id:
        return {"id": row.id, "category": row.category, "urgency": row.urgency, "description": row.description, "status": row.status, "created_at": row.created_at, "updated_at": row.updated_at}
    if not can_manage(row, user, db): raise HTTPException(404, "Case not found")
    result = case_summary(row, db)
    notes = db.scalars(select(models.SafeguardingCaseNote).where(models.SafeguardingCaseNote.case_id == row.id).order_by(models.SafeguardingCaseNote.created_at.asc())).all()
    result["internal_notes"] = [{"id": n.id, "author": db.get(models.User, n.author_id).full_name, "note": n.note, "created_at": n.created_at} for n in notes]
    referrals = db.scalars(select(models.SafeguardingReferral).where(models.SafeguardingReferral.case_id == row.id).order_by(models.SafeguardingReferral.created_at.asc())).all()
    result["referrals"] = [{"id": x.id, "referral_type": x.referral_type, "destination": x.destination, "reason": x.reason, "created_by": db.get(models.User, x.created_by).full_name, "created_at": x.created_at} for x in referrals]
    return result

@router.patch("/api/admin/wellbeing/cases/{case_id}")
def update_case(case_id: int, data: CaseUpdate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.SafeguardingCase, case_id)
    if not row: raise HTTPException(404, "Case not found")
    if not can_manage(row, user, db): raise HTTPException(403, "You do not manage this school's safeguarding cases")
    if data.assigned_to is not None:
        teacher = db.get(models.User, data.assigned_to)
        if not teacher or teacher.role != "teacher" or not teacher.is_active: raise HTTPException(422, "Select an active teacher")
        if not row.class_id or not db.scalar(select(models.TeacherClassAssignment.id).where(models.TeacherClassAssignment.class_id == row.class_id, models.TeacherClassAssignment.teacher_id == teacher.id)): raise HTTPException(422, "Assignee must teach the learner's class")
    old_status, old_assignee = row.status, row.assigned_to
    row.status, row.assigned_to, row.updated_at = data.status, data.assigned_to, datetime.now(timezone.utc)
    if old_status != row.status: event(db, row.id, user.id, "status_changed", old_status + " → " + row.status)
    if old_assignee != row.assigned_to: event(db, row.id, user.id, "assigned", "Assigned to teacher ID " + str(row.assigned_to) if row.assigned_to else "Assignment cleared")
    db.commit(); db.refresh(row)
    return case_summary(row, db)

@router.post("/api/wellbeing/cases/{case_id}/notes", status_code=201)
def add_note(case_id: int, data: NoteCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.SafeguardingCase, case_id)
    if not row or not can_manage(row, user, db): raise HTTPException(404, "Case not found")
    note = models.SafeguardingCaseNote(case_id=row.id, author_id=user.id, note=data.note.strip())
    db.add(note); event(db, row.id, user.id, "follow_up_note", "A restricted internal follow-up note was added"); row.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(note)
    return {"id": note.id, "created_at": note.created_at}

@router.get("/api/wellbeing/cases/{case_id}/history")
def case_history(case_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.SafeguardingCase, case_id)
    if not row or not can_manage(row, user, db): raise HTTPException(404, "Case not found")
    rows = db.scalars(select(models.SafeguardingCaseEvent).where(models.SafeguardingCaseEvent.case_id == row.id).order_by(models.SafeguardingCaseEvent.created_at.asc())).all()
    return [{"id": x.id, "event_type": x.event_type, "details": x.details, "actor": db.get(models.User, x.actor_id).full_name, "created_at": x.created_at} for x in rows]

 
@router.post("/api/wellbeing/cases/{case_id}/referrals", status_code=201)
def create_referral(case_id: int, data: ReferralCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.SafeguardingCase, case_id)
    if not row or not can_manage(row, user, db): raise HTTPException(404, "Case not found")
    referral = models.SafeguardingReferral(case_id=row.id, created_by=user.id,
        referral_type=data.referral_type, destination=data.destination.strip(), reason=data.reason.strip())
    db.add(referral)
    if row.status in ("open", "reviewing"): row.status = "referred"
    row.updated_at = datetime.now(timezone.utc)
    event(db, row.id, user.id, "referral_created", data.referral_type + " referral to " + data.destination.strip())
    db.commit(); db.refresh(referral)
    return {"id": referral.id, "status": row.status, "created_at": referral.created_at}
