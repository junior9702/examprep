from datetime import date, datetime, time, timedelta, timezone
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


class StudyTaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    subject: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=3000)
    target_date: date
    estimated_minutes: int = Field(default=30, ge=5, le=480)
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")


class StudyTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    subject: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=3000)
    target_date: date | None = None
    estimated_minutes: int | None = Field(default=None, ge=5, le=480)
    priority: str | None = Field(default=None, pattern="^(low|normal|high)$")
    status: str | None = Field(default=None, pattern="^(pending|completed)$")


class StudyGoalUpdate(BaseModel):
    weekly_target_minutes: int = Field(ge=30, le=3000)


def task_data(task):
    return {
        "id": task.id, "title": task.title, "subject": task.subject,
        "description": task.description, "target_date": task.target_date,
        "estimated_minutes": task.estimated_minutes, "priority": task.priority,
        "status": task.status, "completed_at": task.completed_at,
        "created_at": task.created_at, "updated_at": task.updated_at
    }


def study_summary(student_id: int, db: Session):
    tasks = db.scalars(select(models.StudyPlanTask).where(
        models.StudyPlanTask.student_id == student_id
    ).order_by(models.StudyPlanTask.target_date.asc(), models.StudyPlanTask.created_at.asc())).all()
    goal = db.scalar(select(models.StudentStudyGoal).where(models.StudentStudyGoal.student_id == student_id))
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    completed_this_week = [t for t in tasks if t.status == "completed" and t.completed_at and monday <= t.completed_at.date() <= sunday]
    planned_minutes = sum(t.estimated_minutes for t in tasks if monday <= t.target_date <= sunday)
    completed_minutes = sum(t.estimated_minutes for t in completed_this_week)
    target = goal.weekly_target_minutes if goal else 300
    return {
        "weekly_target_minutes": target,
        "planned_minutes_this_week": planned_minutes,
        "completed_minutes_this_week": completed_minutes,
        "weekly_progress_percentage": min(100, round(completed_minutes / target * 100)) if target else 0,
        "completed_tasks": sum(1 for t in tasks if t.status == "completed"),
        "pending_tasks": sum(1 for t in tasks if t.status == "pending"),
        "overdue_tasks": sum(1 for t in tasks if t.status == "pending" and t.target_date < today),
        "tasks": [task_data(t) for t in tasks]
    }


@router.get("/api/student/study-plan")
def get_study_plan(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student access required")
    return study_summary(user.id, db)


@router.post("/api/student/study-plan/tasks", status_code=201)
def create_study_task(data: StudyTaskCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student access required")
    if data.target_date < date.today() - timedelta(days=1) or data.target_date > date.today() + timedelta(days=365):
        raise HTTPException(422, "Choose a study date within the next year")
    task = models.StudyPlanTask(student_id=user.id, **data.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task_data(task)


@router.patch("/api/student/study-plan/tasks/{task_id}")
def update_study_task(task_id: int, data: StudyTaskUpdate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student access required")
    task = db.get(models.StudyPlanTask, task_id)
    if not task or task.student_id != user.id:
        raise HTTPException(404, "Study task not found")
    updates = data.model_dump(exclude_unset=True)
    if "target_date" in updates and updates["target_date"] and updates["target_date"] > date.today() + timedelta(days=365):
        raise HTTPException(422, "Choose a study date within the next year")
    for key, value in updates.items():
        setattr(task, key, value)
    if updates.get("status") == "completed":
        task.completed_at = datetime.now(timezone.utc)
    elif updates.get("status") == "pending":
        task.completed_at = None
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task_data(task)


@router.delete("/api/student/study-plan/tasks/{task_id}")
def delete_study_task(task_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student access required")
    task = db.get(models.StudyPlanTask, task_id)
    if not task or task.student_id != user.id:
        raise HTTPException(404, "Study task not found")
    db.delete(task)
    db.commit()
    return {"deleted": True, "task_id": task_id}


@router.put("/api/student/study-plan/goal")
def update_study_goal(data: StudyGoalUpdate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student access required")
    goal = db.scalar(select(models.StudentStudyGoal).where(models.StudentStudyGoal.student_id == user.id))
    if not goal:
        goal = models.StudentStudyGoal(student_id=user.id, weekly_target_minutes=data.weekly_target_minutes)
        db.add(goal)
    else:
        goal.weekly_target_minutes = data.weekly_target_minutes
        goal.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"weekly_target_minutes": goal.weekly_target_minutes}


@router.get("/api/parent/students/{student_id}/study-plan")
def parent_study_plan(student_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if user.role != "parent":
        raise HTTPException(403, "Parent access required")
    linked = db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == user.id,
        models.ParentStudentLink.student_id == student_id
    ))
    if not linked:
        raise HTTPException(404, "Learner not found")
    student = db.get(models.User, student_id)
    if not student or student.role != "student":
        raise HTTPException(404, "Learner not found")
    result = study_summary(student_id, db)
    result["student_name"] = student.full_name
    return result
