from datetime import date, datetime, timezone
import secrets
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .database import get_db
from . import models
from .security import decode_access_token, hash_password

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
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


def school_access(school_id: int, user: models.User, db: Session, manage: bool = False):
    school = db.get(models.School, school_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    if user.role == "administrator":
        return school
    if user.role == "school_admin":
        membership = db.scalar(select(models.SchoolAdminMembership).where(
            models.SchoolAdminMembership.school_id == school_id,
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True)))
        if membership:
            return school
    raise HTTPException(403, "You do not have access to this school's staff workspace")


def staff_profile_for_user(db: Session, user: models.User):
    profiles = db.scalars(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.user_id == user.id,
        models.SchoolStaffProfile.is_active.is_(True))).all()
    if not profiles:
        raise HTTPException(404, "No active staff profile is linked to your account")
    if len(profiles) > 1:
        raise HTTPException(409, "Your account is linked to more than one school; use the school-specific staff workspace")
    return profiles[0]


def audit(db: Session, school_id: int, actor_id: int, entity_type: str, entity_id: int, action: str, details: str = ""):
    db.add(models.StaffHRAuditEvent(school_id=school_id, actor_id=actor_id,
        entity_type=entity_type, entity_id=entity_id, action=action, details=details[:1500]))


def profile_json(row, db):
    user = db.get(models.User, row.user_id)
    return {"id": row.id, "school_id": row.school_id, "user_id": row.user_id,
        "full_name": user.full_name if user else "", "email": user.email if user else "",
        "phone": user.phone if user else "", "staff_number": row.staff_number,
        "job_title": row.job_title, "department": row.department,
        "employment_type": row.employment_type, "start_date": row.start_date,
        "is_active": row.is_active, "notes": row.notes, "created_at": row.created_at}


def leave_json(row, db):
    profile = db.get(models.SchoolStaffProfile, row.staff_profile_id)
    user = db.get(models.User, profile.user_id) if profile else None
    reviewer = db.get(models.User, row.reviewed_by) if row.reviewed_by else None
    return {"id": row.id, "school_id": row.school_id, "staff_profile_id": row.staff_profile_id,
        "staff_name": user.full_name if user else "", "leave_type": row.leave_type,
        "start_date": row.start_date, "end_date": row.end_date, "days_requested": row.days_requested,
        "reason": row.reason, "status": row.status, "decision_note": row.decision_note,
        "reviewed_by_name": reviewer.full_name if reviewer else None,
        "reviewed_at": row.reviewed_at, "created_at": row.created_at}


class TeacherProvisionCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(default="", max_length=32)
    class_id: int
    subject: str = Field(min_length=2, max_length=120)
    staff_number: str = Field(default="", max_length=40)
    job_title: str = Field(default="Teacher", max_length=120)
    department: str = Field(default="Teaching", max_length=100)


@router.post("/api/admin/schools/{school_id}/teachers", status_code=201)
def provision_teacher(school_id: int, data: TeacherProvisionCreate,
                      db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db, manage=True)
    school_class = db.get(models.SchoolClass, data.class_id)
    if not school_class or school_class.school_id != school_id:
        raise HTTPException(422, "Choose a class belonging to this school")
    email = data.email.strip().lower()
    teacher = db.scalar(select(models.User).where(func.lower(models.User.email) == email))
    created = False
    temporary_password = None
    if teacher:
        if teacher.role != "teacher" or not teacher.is_active:
            raise HTTPException(409, "This email already belongs to a non-teacher or inactive ExamPrep account.")
        existing_assignment = db.scalar(select(models.TeacherClassAssignment.id).where(
            models.TeacherClassAssignment.class_id == school_class.id,
            models.TeacherClassAssignment.teacher_id == teacher.id,
            models.TeacherClassAssignment.subject == data.subject.strip()))
        if existing_assignment:
            raise HTTPException(409, "This teacher is already assigned to this class and subject.")
    else:
        temporary_password = secrets.token_urlsafe(12)
        teacher = models.User(full_name=data.full_name.strip(), email=email,
            phone=data.phone.strip() or None, password_hash=hash_password(temporary_password),
            role="teacher", is_active=True, must_change_password=True)
        db.add(teacher)
        db.flush()
        created = True
    db.add(models.TeacherClassAssignment(class_id=school_class.id,
        teacher_id=teacher.id, subject=data.subject.strip()))
    existing_profile = db.scalar(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id,
        models.SchoolStaffProfile.user_id == teacher.id))
    if not existing_profile:
        profile = models.SchoolStaffProfile(school_id=school_id, user_id=teacher.id,
            staff_number=data.staff_number.strip(), job_title=data.job_title.strip() or "Teacher",
            department=data.department.strip() or "Teaching", created_by=user.id)
        db.add(profile)
    audit(db, school_id, user.id, "teacher_account", teacher.id,
        "created" if created else "linked",
        f"{'Created' if created else 'Linked existing'} teacher and assigned class {school_class.id} ({data.subject.strip()})")
    db.commit()
    db.refresh(teacher)
    result = {"user_id": teacher.id, "full_name": teacher.full_name, "email": teacher.email,
        "role": teacher.role, "school_id": school_id, "class_id": school_class.id,
        "subject": data.subject.strip(), "account_created": created}
    if created:
        result["temporary_password"] = temporary_password
        result["password_delivery"] = "Display once to the school administrator; share privately with the teacher."
    return result


@router.get("/api/teacher/my-classes")
def teacher_my_classes(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Return only the active classes and subjects explicitly assigned to this teacher."""
    if user.role != "teacher":
        raise HTTPException(403, "Teacher access required")
    rows = db.execute(
        select(models.TeacherClassAssignment, models.SchoolClass, models.School)
        .join(models.SchoolClass, models.SchoolClass.id == models.TeacherClassAssignment.class_id)
        .join(models.School, models.School.id == models.SchoolClass.school_id)
        .where(
            models.TeacherClassAssignment.teacher_id == user.id,
            models.School.is_active.is_(True),
        )
        .order_by(models.School.name, models.SchoolClass.name, models.TeacherClassAssignment.subject)
    ).all()
    classes = {}
    for assignment, school_class, school in rows:
        key = (school.id, school_class.id)
        if key not in classes:
            profile = db.scalar(select(models.SchoolStaffProfile).where(
                models.SchoolStaffProfile.school_id == school.id,
                models.SchoolStaffProfile.user_id == user.id,
                models.SchoolStaffProfile.is_active.is_(True),
            ))
            student_count = db.scalar(select(func.count()).select_from(models.SchoolEnrollment).where(
                models.SchoolEnrollment.class_id == school_class.id
            )) or 0
            classes[key] = {
                "school_id": school.id,
                "school_name": school.name,
                "class_id": school_class.id,
                "class_name": school_class.name,
                "level": school_class.level,
                "stream": school_class.stream,
                "academic_year": school_class.academic_year,
                "student_count": student_count,
                "staff_profile_id": profile.id if profile else None,
                "subjects": [],
            }
        if assignment.subject not in classes[key]["subjects"]:
            classes[key]["subjects"].append(assignment.subject)
    return {"teacher_id": user.id, "classes": list(classes.values()),
            "total_classes": len(classes),
            "total_students": sum(item["student_count"] for item in classes.values())}

class StaffCreate(BaseModel):
    user_id: int
    staff_number: str = Field(default="", max_length=40)
    job_title: str = Field(min_length=2, max_length=120)
    department: str = Field(default="", max_length=100)
    employment_type: str = Field(default="permanent", pattern="^(permanent|contract|part_time|intern|volunteer)$")
    start_date: date | None = None
    notes: str = Field(default="", max_length=1000)


class StaffUpdate(BaseModel):
    staff_number: str = Field(default="", max_length=40)
    job_title: str = Field(min_length=2, max_length=120)
    department: str = Field(default="", max_length=100)
    employment_type: str = Field(default="permanent", pattern="^(permanent|contract|part_time|intern|volunteer)$")
    start_date: date | None = None
    is_active: bool = True
    notes: str = Field(default="", max_length=1000)


class LeaveCreate(BaseModel):
    leave_type: str = Field(default="annual", pattern="^(annual|sick|maternity|paternity|compassionate|study|unpaid|other)$")
    start_date: date
    end_date: date
    reason: str = Field(default="", max_length=1500)

    @model_validator(mode="after")
    def valid_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Leave end date must be on or after the start date")
        if (self.end_date - self.start_date).days > 365:
            raise ValueError("Leave request cannot exceed 366 calendar days")
        return self


class LeaveDecision(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")
    decision_note: str = Field(default="", max_length=1000)


class StaffAttendanceItem(BaseModel):
    staff_profile_id: int
    status: str = Field(pattern="^(present|absent|late|on_leave|off_duty)$")
    note: str = Field(default="", max_length=500)


class StaffAttendanceBatch(BaseModel):
    attendance_date: date
    records: list[StaffAttendanceItem] = Field(min_length=1, max_length=500)


@router.get("/api/admin/schools/{school_id}/staff")
def list_staff(school_id: int, search: str | None = None, db: Session = Depends(get_db),
               user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    q = select(models.SchoolStaffProfile).where(models.SchoolStaffProfile.school_id == school_id)
    if search:
        term = f"%{search.strip()}%"
        user_ids = select(models.User.id).where(
            models.User.full_name.ilike(term) | models.User.email.ilike(term))
        q = q.where(models.SchoolStaffProfile.user_id.in_(user_ids))
    rows = db.scalars(q.order_by(models.SchoolStaffProfile.is_active.desc(), models.SchoolStaffProfile.created_at.desc()).limit(500)).all()
    return {"staff": [profile_json(row, db) for row in rows],
        "total": len(rows),
        "active": sum(1 for row in rows if row.is_active)}


@router.get("/api/admin/schools/{school_id}/staff-candidates")
def staff_candidates(school_id: int, db: Session = Depends(get_db),
                     user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    assigned_ids = select(models.TeacherClassAssignment.teacher_id).join(
        models.SchoolClass, models.SchoolClass.id == models.TeacherClassAssignment.class_id
    ).where(models.SchoolClass.school_id == school_id)
    rows = db.scalars(select(models.User).where(
        models.User.role == "teacher", models.User.is_active.is_(True),
        models.User.id.in_(assigned_ids)
    ).order_by(models.User.full_name)).all()
    linked = set(db.scalars(select(models.SchoolStaffProfile.user_id).where(
        models.SchoolStaffProfile.school_id == school_id)).all())
    return [{"id": row.id, "full_name": row.full_name, "email": row.email,
             "already_linked": row.id in linked} for row in rows]


@router.post("/api/admin/schools/{school_id}/staff", status_code=201)
def create_staff(school_id: int, data: StaffCreate, db: Session = Depends(get_db),
                 user: models.User = Depends(current_user)):
    school_access(school_id, user, db, manage=True)
    account = db.get(models.User, data.user_id)
    if not account or not account.is_active or account.role != "teacher":
        raise HTTPException(422, "Choose an active teacher account. Create or assign the staff account first.")
    existing = db.scalar(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id,
        models.SchoolStaffProfile.user_id == data.user_id))
    if existing:
        raise HTTPException(409, "This teacher already has a staff profile at this school")
    row = models.SchoolStaffProfile(school_id=school_id, user_id=data.user_id,
        staff_number=data.staff_number.strip(), job_title=data.job_title.strip(),
        department=data.department.strip(), employment_type=data.employment_type,
        start_date=data.start_date, notes=data.notes.strip(), created_by=user.id)
    db.add(row); db.flush()
    audit(db, school_id, user.id, "staff_profile", row.id, "created", f"Created staff profile for user {account.id}")
    db.commit(); db.refresh(row)
    return profile_json(row, db)


@router.put("/api/admin/schools/{school_id}/staff/{profile_id}")
def update_staff(school_id: int, profile_id: int, data: StaffUpdate,
                 db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db, manage=True)
    row = db.scalar(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.id == profile_id,
        models.SchoolStaffProfile.school_id == school_id))
    if not row:
        raise HTTPException(404, "Staff profile not found")
    row.staff_number = data.staff_number.strip()
    row.job_title = data.job_title.strip()
    row.department = data.department.strip()
    row.employment_type = data.employment_type
    row.start_date = data.start_date
    row.is_active = data.is_active
    row.notes = data.notes.strip()
    audit(db, school_id, user.id, "staff_profile", row.id, "updated", "Staff profile details updated")
    db.commit(); db.refresh(row)
    return profile_json(row, db)


@router.get("/api/staff/me")
def my_staff_profile(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = staff_profile_for_user(db, user)
    return profile_json(row, db)


@router.post("/api/staff/me/leave-requests", status_code=201)
def apply_leave(data: LeaveCreate, db: Session = Depends(get_db),
                user: models.User = Depends(current_user)):
    profile = staff_profile_for_user(db, user)
    if not profile.is_active:
        raise HTTPException(403, "Your staff profile is inactive")
    overlap = db.scalar(select(models.StaffLeaveRequest.id).where(
        models.StaffLeaveRequest.staff_profile_id == profile.id,
        models.StaffLeaveRequest.status.in_(("pending", "approved")),
        models.StaffLeaveRequest.start_date <= data.end_date,
        models.StaffLeaveRequest.end_date >= data.start_date).limit(1))
    if overlap:
        raise HTTPException(409, "This request overlaps an existing pending or approved leave request")
    days = (data.end_date - data.start_date).days + 1
    row = models.StaffLeaveRequest(school_id=profile.school_id, staff_profile_id=profile.id,
        leave_type=data.leave_type, start_date=data.start_date, end_date=data.end_date,
        days_requested=days, reason=data.reason.strip())
    db.add(row); db.flush()
    audit(db, profile.school_id, user.id, "leave_request", row.id, "submitted", f"{days} calendar days")
    db.commit(); db.refresh(row)
    return leave_json(row, db)


@router.get("/api/staff/me/leave-requests")
def my_leave_requests(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    profile = staff_profile_for_user(db, user)
    rows = db.scalars(select(models.StaffLeaveRequest).where(
        models.StaffLeaveRequest.staff_profile_id == profile.id
    ).order_by(models.StaffLeaveRequest.created_at.desc()).limit(200)).all()
    return [leave_json(row, db) for row in rows]


@router.get("/api/admin/schools/{school_id}/leave-requests")
def list_leave_requests(school_id: int, status: str | None = None, db: Session = Depends(get_db),
                        user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    q = select(models.StaffLeaveRequest).where(models.StaffLeaveRequest.school_id == school_id)
    if status:
        if status not in ("pending", "approved", "rejected", "cancelled"):
            raise HTTPException(422, "Invalid leave status filter")
        q = q.where(models.StaffLeaveRequest.status == status)
    rows = db.scalars(q.order_by(models.StaffLeaveRequest.created_at.desc()).limit(500)).all()
    return [leave_json(row, db) for row in rows]


@router.patch("/api/admin/schools/{school_id}/leave-requests/{request_id}")
def decide_leave(school_id: int, request_id: int, data: LeaveDecision,
                 db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db, manage=True)
    row = db.scalar(select(models.StaffLeaveRequest).where(
        models.StaffLeaveRequest.id == request_id,
        models.StaffLeaveRequest.school_id == school_id))
    if not row:
        raise HTTPException(404, "Leave request not found")
    if row.status != "pending":
        raise HTTPException(409, "Only pending leave requests can be reviewed")
    if data.status == "approved":
        conflict = db.scalar(select(models.StaffLeaveRequest.id).where(
            models.StaffLeaveRequest.staff_profile_id == row.staff_profile_id,
            models.StaffLeaveRequest.id != row.id,
            models.StaffLeaveRequest.status == "approved",
            models.StaffLeaveRequest.start_date <= row.end_date,
            models.StaffLeaveRequest.end_date >= row.start_date).limit(1))
        if conflict:
            raise HTTPException(409, "An approved leave request already overlaps these dates")
    row.status = data.status
    row.decision_note = data.decision_note.strip()
    row.reviewed_by = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    audit(db, school_id, user.id, "leave_request", row.id, data.status, row.decision_note)
    db.commit(); db.refresh(row)
    return leave_json(row, db)


@router.post("/api/admin/schools/{school_id}/staff-attendance")
def record_staff_attendance(school_id: int, data: StaffAttendanceBatch,
                             db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db, manage=True)
    profile_ids = [item.staff_profile_id for item in data.records]
    if len(profile_ids) != len(set(profile_ids)):
        raise HTTPException(422, "Each staff member may appear only once per attendance date")
    profiles = db.scalars(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id,
        models.SchoolStaffProfile.id.in_(profile_ids),
        models.SchoolStaffProfile.is_active.is_(True))).all()
    if len(profiles) != len(profile_ids):
        raise HTTPException(422, "One or more staff profiles are invalid or inactive")
    for item in data.records:
        row = db.scalar(select(models.StaffAttendanceRecord).where(
            models.StaffAttendanceRecord.staff_profile_id == item.staff_profile_id,
            models.StaffAttendanceRecord.attendance_date == data.attendance_date))
        if row:
            row.status = item.status; row.note = item.note.strip(); row.recorded_by = user.id
        else:
            db.add(models.StaffAttendanceRecord(school_id=school_id,
                staff_profile_id=item.staff_profile_id, attendance_date=data.attendance_date,
                status=item.status, note=item.note.strip(), recorded_by=user.id))
    audit(db, school_id, user.id, "staff_attendance", 0, "recorded",
        f"{len(data.records)} staff records for {data.attendance_date.isoformat()}")
    db.commit()
    return {"saved": len(data.records), "attendance_date": data.attendance_date}


@router.get("/api/admin/schools/{school_id}/staff-attendance")
def get_staff_attendance(school_id: int, attendance_date: date, db: Session = Depends(get_db),
                         user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    rows = db.scalars(select(models.StaffAttendanceRecord).where(
        models.StaffAttendanceRecord.school_id == school_id,
        models.StaffAttendanceRecord.attendance_date == attendance_date)).all()
    result = []
    for row in rows:
        profile = db.get(models.SchoolStaffProfile, row.staff_profile_id)
        account = db.get(models.User, profile.user_id) if profile else None
        result.append({"id": row.id, "staff_profile_id": row.staff_profile_id,
            "staff_name": account.full_name if account else "", "job_title": profile.job_title if profile else "",
            "status": row.status, "note": row.note, "attendance_date": row.attendance_date})
    return result


@router.get("/api/admin/schools/{school_id}/hr-summary")
def hr_summary(school_id: int, db: Session = Depends(get_db),
               user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    active = db.scalar(select(func.count()).select_from(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id,
        models.SchoolStaffProfile.is_active.is_(True))) or 0
    pending = db.scalar(select(func.count()).select_from(models.StaffLeaveRequest).where(
        models.StaffLeaveRequest.school_id == school_id,
        models.StaffLeaveRequest.status == "pending")) or 0
    today = date.today()
    on_leave = db.scalar(select(func.count()).select_from(models.StaffLeaveRequest).where(
        models.StaffLeaveRequest.school_id == school_id,
        models.StaffLeaveRequest.status == "approved",
        models.StaffLeaveRequest.start_date <= today,
        models.StaffLeaveRequest.end_date >= today)) or 0
    return {"active_staff": active, "pending_leave_requests": pending, "staff_on_leave_today": on_leave}


@router.get("/api/admin/schools/{school_id}/hr-audit")
def hr_audit(school_id: int, limit: int = 100, db: Session = Depends(get_db),
             user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    limit = max(1, min(limit, 300))
    rows = db.scalars(select(models.StaffHRAuditEvent).where(
        models.StaffHRAuditEvent.school_id == school_id
    ).order_by(models.StaffHRAuditEvent.created_at.desc()).limit(limit)).all()
    return [{"id": row.id, "actor_name": (db.get(models.User, row.actor_id).full_name if db.get(models.User, row.actor_id) else ""),
        "entity_type": row.entity_type, "entity_id": row.entity_id, "action": row.action,
        "details": row.details, "created_at": row.created_at} for row in rows]
