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

class ThreadCreate(BaseModel):
    class_id: int = Field(gt=0)
    student_id: int = Field(gt=0)
    teacher_id: int = Field(gt=0)
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=1, max_length=10000)
class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=10000)

def allowed(thread, user, db):
    if user.role == "administrator": return True
    if user.role == "parent":
        return thread.parent_id == user.id and db.scalar(select(models.ParentStudentLink).where(models.ParentStudentLink.parent_id == user.id, models.ParentStudentLink.student_id == thread.student_id)) is not None
    if user.role == "teacher":
        return thread.teacher_id == user.id and db.scalar(select(models.TeacherClassAssignment).where(models.TeacherClassAssignment.class_id == thread.class_id, models.TeacherClassAssignment.teacher_id == user.id)) is not None
    if user.role == "school_admin":
        school_class = db.get(models.SchoolClass, thread.class_id)
        if not school_class: return False
        return db.scalar(select(models.SchoolAdminMembership.id).where(
            models.SchoolAdminMembership.school_id == school_class.school_id,
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))) is not None
    return False

def message_json(row, db):
    sender = db.get(models.User, row.sender_id)
    return {"id": row.id, "sender_id": row.sender_id, "sender_name": sender.full_name if sender else "User", "sender_role": sender.role if sender else "", "body": row.body, "sent_at": row.sent_at, "read_at": row.read_at}

def thread_json(row, db, user):
    parent, teacher, student = db.get(models.User, row.parent_id), db.get(models.User, row.teacher_id), db.get(models.User, row.student_id)
    last = db.scalar(select(models.CommunicationMessage).where(models.CommunicationMessage.thread_id == row.id).order_by(models.CommunicationMessage.sent_at.desc()).limit(1))
    unread = db.scalar(select(models.CommunicationMessage.id).where(models.CommunicationMessage.thread_id == row.id, models.CommunicationMessage.sender_id != user.id, models.CommunicationMessage.read_at.is_(None)).limit(1))
    return {"id": row.id, "class_id": row.class_id, "student_id": row.student_id, "student_name": student.full_name if student else "", "parent_id": row.parent_id, "parent_name": parent.full_name if parent else "", "teacher_id": row.teacher_id, "teacher_name": teacher.full_name if teacher else "", "subject": row.subject, "status": row.status, "created_at": row.created_at, "last_message": last.body[:180] if last else "", "last_message_at": last.sent_at if last else None, "unread": unread is not None}

@router.get("/api/communication/threads")
def list_threads(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role not in ("administrator", "teacher", "parent", "school_admin"): raise HTTPException(403, "Messaging is available to school staff, teachers and parents")
    q = select(models.CommunicationThread).order_by(models.CommunicationThread.updated_at.desc()).limit(300)
    if user.role == "teacher": q = q.where(models.CommunicationThread.teacher_id == user.id)
    elif user.role == "parent": q = q.where(models.CommunicationThread.parent_id == user.id)
    elif user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        q = q.join(models.SchoolClass, models.SchoolClass.id == models.CommunicationThread.class_id).where(models.CommunicationThread.class_id.in_(class_ids))
    return [thread_json(row, db, user) for row in db.scalars(q).all() if allowed(row, user, db)]

@router.post("/api/communication/threads")
def create_thread(data: ThreadCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role not in ("administrator", "teacher", "parent", "school_admin"): raise HTTPException(403, "Messaging is not available to this role")
    cls, student, teacher = db.get(models.SchoolClass, data.class_id), db.get(models.User, data.student_id), db.get(models.User, data.teacher_id)
    if not cls or not student or student.role != "student" or not student.is_active or not teacher or teacher.role != "teacher" or not teacher.is_active: raise HTTPException(404, "Class, learner or teacher not found")
    enrolled = db.scalar(select(models.SchoolEnrollment).where(models.SchoolEnrollment.class_id == data.class_id, models.SchoolEnrollment.student_id == data.student_id))
    assigned = db.scalar(select(models.TeacherClassAssignment).where(models.TeacherClassAssignment.class_id == data.class_id, models.TeacherClassAssignment.teacher_id == data.teacher_id))
    if not enrolled or not assigned: raise HTTPException(422, "Learner must be enrolled and teacher assigned to this class")
    link = db.scalar(select(models.ParentStudentLink).where(models.ParentStudentLink.parent_id == user.id, models.ParentStudentLink.student_id == data.student_id)) if user.role == "parent" else None
    if user.role == "parent" and not link: raise HTTPException(403, "You can only message teachers about your linked learner")
    if user.role == "teacher" and data.teacher_id != user.id: raise HTTPException(403, "Teachers can only start conversations as themselves")
    parent_link = link or db.scalar(select(models.ParentStudentLink).where(models.ParentStudentLink.student_id == data.student_id))
    if not parent_link: raise HTTPException(422, "No parent account is linked to this learner yet")
    if user.role == "administrator" and data.teacher_id != teacher.id: raise HTTPException(422, "Invalid teacher")
    row = models.CommunicationThread(class_id=data.class_id, student_id=data.student_id, parent_id=parent_link.parent_id, teacher_id=data.teacher_id, subject=data.subject.strip(), created_by=user.id)
    db.add(row); db.flush(); db.add(models.CommunicationMessage(thread_id=row.id, sender_id=user.id, body=data.message.strip())); db.commit(); db.refresh(row)
    return thread_json(row, db, user)

@router.get("/api/communication/threads/{thread_id}/messages")
def get_messages(thread_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.CommunicationThread, thread_id)
    if not row or not allowed(row, user, db): raise HTTPException(404, "Conversation not found")
    messages = db.scalars(select(models.CommunicationMessage).where(models.CommunicationMessage.thread_id == thread_id).order_by(models.CommunicationMessage.sent_at.asc()).limit(500)).all()
    now = datetime.now(timezone.utc)
    for item in messages:
        if item.sender_id != user.id and item.read_at is None: item.read_at = now
    db.commit()
    return [message_json(item, db) for item in messages]

@router.post("/api/communication/threads/{thread_id}/messages")
def send_message(thread_id: int, data: MessageCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.get(models.CommunicationThread, thread_id)
    if not row or not allowed(row, user, db): raise HTTPException(404, "Conversation not found")
    if row.status != "open": raise HTTPException(409, "This conversation is closed")
    body = data.body.strip()
    if not body: raise HTTPException(422, "Message cannot be blank")
    item = models.CommunicationMessage(thread_id=row.id, sender_id=user.id, body=body); row.updated_at = datetime.now(timezone.utc)
    db.add(item); db.commit(); db.refresh(item)
    return message_json(item, db)

@router.patch("/api/admin/communication/threads/{thread_id}/status")
def set_thread_status(thread_id: int, status: str, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "administrator": raise HTTPException(403, "Administrator access required")
    if status not in ("open", "closed"): raise HTTPException(422, "Status must be open or closed")
    row = db.get(models.CommunicationThread, thread_id)
    if not row: raise HTTPException(404, "Conversation not found")
    row.status = status; row.updated_at = datetime.now(timezone.utc); db.commit()
    return {"id": row.id, "status": row.status}

@router.get("/api/parent/communication-options")
def parent_communication_options(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "parent": raise HTTPException(403, "Parent access required")
    links = db.scalars(select(models.ParentStudentLink).where(models.ParentStudentLink.parent_id == user.id)).all()
    result = []
    for link in links:
        student = db.get(models.User, link.student_id)
        enrollments = db.scalars(select(models.SchoolEnrollment).where(models.SchoolEnrollment.student_id == link.student_id)).all()
        for enrollment in enrollments:
            cls = db.get(models.SchoolClass, enrollment.class_id)
            if not cls: continue
            school = db.get(models.School, cls.school_id)
            assignments = db.scalars(select(models.TeacherClassAssignment).where(models.TeacherClassAssignment.class_id == cls.id)).all()
            for assignment in assignments:
                teacher = db.get(models.User, assignment.teacher_id)
                if teacher and teacher.is_active:
                    result.append({"student_id": student.id, "student_name": student.full_name, "class_id": cls.id,
                        "class_name": cls.name + ((" " + cls.stream) if cls.stream else ""), "school_name": school.name if school else "",
                        "teacher_id": teacher.id, "teacher_name": teacher.full_name, "subject": assignment.subject})
    return result
