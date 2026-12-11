from contextlib import asynccontextmanager
import json
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, func, inspect, text
from sqlalchemy.orm import Session
from .config import settings
from .database import Base, engine, get_db, SessionLocal
from . import models, schemas
from .catalog import CATALOG
from .security import hash_password, verify_password, create_access_token, decode_access_token

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Multiple serverless instances can start at the same time. PostgreSQL
    # CREATE TABLE also creates a composite row type, so concurrent
    # create_all() calls can collide on pg_type_typname_nsp_index.
    # Serialize schema initialization with a transaction-scoped advisory lock.
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(72623859790382856)"))
        Base.metadata.create_all(bind=connection)

        # Lightweight forward migration for existing deployments;
        # create_all() does not add columns to existing tables.
        if "school_id" not in {column["name"] for column in inspect(connection).get_columns("file_assets")}:
            connection.execute(text("ALTER TABLE file_assets ADD COLUMN school_id INTEGER"))
        user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
        if "must_change_password" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE"))
        school_columns = {column["name"] for column in inspect(connection).get_columns("schools")}
        if "logo_url" not in school_columns:
            connection.execute(text("ALTER TABLE schools ADD COLUMN logo_url VARCHAR(1000)"))
        if "cover_image_url" not in school_columns:
            connection.execute(text("ALTER TABLE schools ADD COLUMN cover_image_url VARCHAR(1000)"))

    from .database import SessionLocal
    with SessionLocal() as db:
        defaults = [
            ("monthly", "Monthly", 30),
            ("quarterly", "Quarterly", 90),
            ("annual", "Annual", 365),
        ]
        for code, name, days in defaults:
            if not db.scalar(select(models.SubscriptionPlan).where(models.SubscriptionPlan.code == code)):
                db.add(models.SubscriptionPlan(code=code, name=name, duration_days=days, price_kes=0, is_active=False))
        db.commit()
    yield

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

@app.middleware("http")
async def enforce_initial_password_change(request: Request, call_next):
    if request.url.path not in {"/api/auth/login", "/api/auth/change-password", "/health"}:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            try:
                payload = decode_access_token(authorization.split(" ", 1)[1])
                user_id = int(payload["sub"])
                with SessionLocal() as session:
                    account = session.get(models.User, user_id)
                    if account and account.is_active and account.must_change_password:
                        return JSONResponse(status_code=403, content={
                            "detail": "Change your temporary password before using ExamPrep."
                        })
            except Exception:
                pass
    return await call_next(request)
# Trust configured production/local origins plus only this account's ExamPrep Vercel previews.
# This prevents each new preview URL from breaking browser CORS preflight.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=r"^https://examprep-[a-z0-9-]+-juniorfelix9702-9731\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
bearer = HTTPBearer(auto_error=False)

@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not credentials: raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
        uid = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")
    user = db.get(models.User, uid)
    if not user or not user.is_active: raise HTTPException(status_code=401, detail="Account unavailable")
    return user

def require_roles(*roles):
    def guard(request: Request, user: models.User = Depends(current_user)):
        if user.role == "administrator":
            raise HTTPException(status_code=403, detail="Platform administrators can only manage registered school access")
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return guard

@app.post("/api/auth/register", response_model=schemas.TokenOut, status_code=201)
def register(data: schemas.UserCreate, db: Session = Depends(get_db)):
    # Public self-registration is restricted to student/parent. Staff roles are assigned by administrators.
    role = data.role.lower()
    if role not in {"student", "parent"}: raise HTTPException(400, "Choose student or parent; staff accounts are created by an administrator")
    email = data.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)): raise HTTPException(409, "Email already registered")
    user = models.User(full_name=data.full_name.strip(), email=email, phone=data.phone, password_hash=hash_password(data.password), role=role)
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_access_token(user.id), "user": user}

@app.post("/api/auth/guest", response_model=schemas.TokenOut, status_code=201)
def create_guest_session(db: Session = Depends(get_db)):
    # Guest accounts are server-created, randomised and cannot enumerate other users' private files.
    import secrets
    guest_key = secrets.token_hex(12)
    user = models.User(
        full_name="Guest Learner",
        email=f"guest-{guest_key}@example.com",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role="guest",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user.id), "user": user}


@app.post("/api/auth/student-login", response_model=schemas.TokenOut)
def school_student_login(data: schemas.SchoolStudentLoginRequest, db: Session = Depends(get_db)):
    school_name = data.school_name.strip()
    admission_number = data.admission_number.strip()
    matches = db.execute(
        select(models.StudentAdmissionRecord, models.User)
        .join(models.School, models.School.id == models.StudentAdmissionRecord.school_id)
        .join(models.User, models.User.id == models.StudentAdmissionRecord.student_id)
        .where(
            func.lower(models.School.name) == school_name.lower(),
            func.lower(models.StudentAdmissionRecord.admission_number) == admission_number.lower(),
            models.StudentAdmissionRecord.status == "active",
            models.School.is_active.is_(True),
            models.User.role == "student",
            models.User.is_active.is_(True),
        )
    ).all()
    # Refuse ambiguous school-name/admission-number matches rather than selecting
    # a learner from the wrong school.
    if len(matches) != 1:
        raise HTTPException(401, "School name or admission number is incorrect, or the admission is inactive")
    _, student = matches[0]
    if not verify_password(admission_number, student.password_hash):
        raise HTTPException(401, "School name or admission number is incorrect, or the admission is inactive")
    return {"access_token": create_access_token(student.id), "user": student}


@app.post("/api/auth/login", response_model=schemas.TokenOut)
def login(data: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(models.User).where(models.User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash): raise HTTPException(401, "Incorrect email or password")
    if not user.is_active: raise HTTPException(403, "Account disabled")
    return {"access_token": create_access_token(user.id), "user": user}

@app.post("/api/auth/change-password")
def change_password(data: schemas.PasswordChangeRequest, db: Session = Depends(get_db),
                    user: models.User = Depends(current_user)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(400, "Choose a new password different from the temporary password")
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    db.commit()
    db.refresh(user)
    return {"updated": True, "message": "Password changed successfully"}

@app.get("/api/auth/me", response_model=schemas.UserOut)
def me(user: models.User = Depends(current_user)): return user

@app.get("/api/catalog")
def catalog(): return [{"category": k, "subjects": v} for k, v in CATALOG.items()]

@app.get("/api/courses", response_model=list[schemas.CourseOut])
def list_courses(category: str | None = None, subject: str | None = None, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    q = select(models.Course).where(models.Course.is_published.is_(True))
    if category: q = q.where(models.Course.category == category)
    if subject: q = q.where(models.Course.subject == subject)
    return db.scalars(q.order_by(models.Course.category, models.Course.subject, models.Course.title)).all()

@app.post("/api/admin/courses", response_model=schemas.CourseOut, status_code=201)
def create_course(data: schemas.CourseCreate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator"))):
    if data.category not in CATALOG or data.subject not in CATALOG[data.category]: raise HTTPException(400, "Unknown category or subject")
    course = models.Course(**data.model_dump(), created_by=user.id)
    db.add(course); db.commit(); db.refresh(course); return course

@app.patch("/api/admin/courses/{course_id}/publish")
def publish_course(course_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator"))):
    course = db.get(models.Course, course_id)
    if not course: raise HTTPException(404, "Course not found")
    course.is_published = True; db.commit(); return {"published": True}

@app.post("/api/admin/courses/{course_id}/lessons", response_model=schemas.LessonOut, status_code=201)
def create_lesson(course_id: int, data: schemas.LessonCreate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator", "teacher"))):
    course = db.get(models.Course, course_id)
    if not course: raise HTTPException(404, "Course not found")
    if data.lesson_type not in {"notes", "video", "document"}: raise HTTPException(400, "lesson_type must be notes, video or document")
    lesson = models.Lesson(course_id=course_id, **data.model_dump())
    db.add(lesson); db.commit(); db.refresh(lesson); return lesson

@app.get("/api/courses/{course_id}/lessons", response_model=list[schemas.LessonOut])
def list_lessons(course_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    course = db.get(models.Course, course_id)
    if not course or not course.is_published: raise HTTPException(404, "Course not found")
    return db.scalars(select(models.Lesson).where(models.Lesson.course_id == course_id, models.Lesson.is_published.is_(True)).order_by(models.Lesson.position)).all()

@app.post("/api/admin/courses/{course_id}/questions", status_code=201)
def create_question(course_id: int, data: schemas.QuestionCreate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator", "teacher"))):
    if not db.get(models.Course, course_id): raise HTTPException(404, "Course not found")
    q = models.Question(course_id=course_id, **data.model_dump()); db.add(q); db.commit(); db.refresh(q); return {"id": q.id}

@app.get("/api/courses/{course_id}/questions")
def list_questions(course_id: int, limit: int = 30, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    course = db.get(models.Course, course_id)
    if not course or not course.is_published: raise HTTPException(404, "Course not found")
    rows = db.scalars(select(models.Question).where(models.Question.course_id == course_id, models.Question.is_published.is_(True)).limit(min(max(limit, 1), 100))).all()
    return [{"id": q.id, "prompt": q.prompt, "options": {"A": q.option_a, "B": q.option_b, "C": q.option_c, "D": q.option_d}, "difficulty": q.difficulty} for q in rows]

@app.patch("/api/admin/questions/{question_id}/publish")
def publish_question(question_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator"))):
    question = db.get(models.Question, question_id)
    if not question:
        raise HTTPException(404, "Question not found")
    course = db.get(models.Course, question.course_id)
    if not course or not course.is_published:
        raise HTTPException(400, "Publish the course before publishing its questions")
    question.is_published = True
    db.commit()
    return {"question_id": question.id, "published": True}


@app.post("/api/quizzes/submit")
def submit_quiz(data: schemas.QuizSubmit, db: Session = Depends(get_db), user: models.User = Depends(require_roles("student"))):
    if not data.answers:
        raise HTTPException(400, "Submit at least one answer")

    ids = [a.question_id for a in data.answers]

    if len(ids) != len(set(ids)):
        raise HTTPException(400, "Duplicate question answers are not allowed")

    course = db.get(models.Course, data.course_id)
    if not course or not course.is_published:
        raise HTTPException(404, "Published course not found")

    questions = db.scalars(
        select(models.Question).where(
            models.Question.id.in_(ids),
            models.Question.course_id == data.course_id,
            models.Question.is_published.is_(True)
        )
    ).all()

    by_id = {q.id: q for q in questions}

    if len(by_id) != len(ids):
        raise HTTPException(400, "One or more questions are invalid or unpublished")

    score = sum(
        1 for answer in data.answers
        if by_id[answer.question_id].answer == answer.answer
    )

    total = len(ids)

    attempt = models.QuizAttempt(
        student_id=user.id,
        course_id=data.course_id,
        score=score,
        total=total,
        answers_json=json.dumps([a.model_dump() for a in data.answers])
    )

    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "score": score,
        "total": total,
        "percentage": round(score * 100 / total, 1)
    }

@app.get("/api/student/courses/{course_id}/progress")
def student_course_progress(course_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles("student"))):
    course = db.get(models.Course, course_id)
    if not course or not course.is_published:
        raise HTTPException(404, "Course not found")
    lesson_ids = db.scalars(
        select(models.LessonProgress.lesson_id)
        .join(models.Lesson, models.Lesson.id == models.LessonProgress.lesson_id)
        .where(
            models.LessonProgress.student_id == user.id,
            models.LessonProgress.completed.is_(True),
            models.Lesson.course_id == course_id,
            models.Lesson.is_published.is_(True),
        )
    ).all()
    return {"completed_lesson_ids": lesson_ids}

@app.patch("/api/admin/lessons/{lesson_id}/publish")
def publish_lesson(lesson_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator"))):
    lesson = db.get(models.Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    course = db.get(models.Course, lesson.course_id)
    if not course or not course.is_published:
        raise HTTPException(400, "Publish the course before publishing its lessons")
    lesson.is_published = True
    db.commit()
    return {"lesson_id": lesson.id, "published": True}

@app.put("/api/progress/lessons/{lesson_id}")
def update_progress(lesson_id: int, data: schemas.ProgressUpdate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("student"))):
    lesson = db.get(models.Lesson, lesson_id)
    if not lesson or not lesson.is_published:
        raise HTTPException(404, "Lesson not found")
    course = db.get(models.Course, lesson.course_id)
    if not course or not course.is_published:
        raise HTTPException(404, "Lesson not found")
    row = db.scalar(select(models.LessonProgress).where(models.LessonProgress.student_id == user.id, models.LessonProgress.lesson_id == lesson_id))
    if row: row.completed = data.completed
    else: db.add(models.LessonProgress(student_id=user.id, lesson_id=lesson_id, completed=data.completed))
    db.commit(); return {"lesson_id": lesson_id, "completed": data.completed}

@app.get("/api/student/dashboard")
def student_dashboard(db: Session = Depends(get_db), user: models.User = Depends(require_roles("student"))):
    attempts = db.scalars(select(models.QuizAttempt).where(models.QuizAttempt.student_id == user.id)).all()
    completed = db.scalar(select(func.count()).select_from(models.LessonProgress).where(models.LessonProgress.student_id == user.id, models.LessonProgress.completed.is_(True))) or 0
    total = sum(a.total for a in attempts); score = sum(a.score for a in attempts)
    return {"completed_lessons": completed, "quiz_attempts": len(attempts), "average_percentage": round(score * 100 / total, 1) if total else 0}

@app.post("/api/teacher/assignments", status_code=201)
def create_assignment(data: schemas.AssignmentCreate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))):
    class_ids = sorted(set(data.class_ids))
    if user.role == "school_admin":
        school_ids = set(db.scalars(select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))).all())
        allowed = set(db.scalars(select(models.SchoolClass.id).where(
            models.SchoolClass.school_id.in_(school_ids))).all())
        if not class_ids:
            class_ids = sorted(allowed)
        if not class_ids or not set(class_ids).issubset(allowed):
            raise HTTPException(403, "You can only assign work to classes in your school")
    if class_ids:
        classes = db.scalars(select(models.SchoolClass).where(models.SchoolClass.id.in_(class_ids))).all()
        if len(classes) != len(class_ids):
            raise HTTPException(404, "One or more target classes were not found")
        if user.role == "teacher":
            assigned = set(db.scalars(select(models.TeacherClassAssignment.class_id).where(
                models.TeacherClassAssignment.teacher_id == user.id,
                models.TeacherClassAssignment.class_id.in_(class_ids)
            )).all())
            if assigned != set(class_ids):
                raise HTTPException(403, "You can only assign work to classes you teach")
    if data.rubric and sum(item.points for item in data.rubric) != 100:
        raise HTTPException(400, "Rubric criteria must total exactly 100 points")
    item = models.Assignment(teacher_id=user.id, title=data.title, instructions=data.instructions, due_at=data.due_at)
    db.add(item); db.flush()
    for class_id in class_ids:
        db.add(models.AssignmentTarget(assignment_id=item.id, class_id=class_id))
    for position, criterion in enumerate(data.rubric):
        db.add(models.AssignmentRubricCriterion(assignment_id=item.id, title=criterion.title,
            description=criterion.description, points=criterion.points, position=position))
    db.commit(); db.refresh(item)
    return {"id": item.id, "title": item.title, "class_ids": class_ids, "rubric_total": sum(x.points for x in data.rubric)}

@app.post("/api/assignments/{assignment_id}/submit", status_code=201)
def submit_assignment(assignment_id: int, data: schemas.SubmissionCreate, db: Session = Depends(get_db), user: models.User = Depends(require_roles("student"))):
    assignment = db.get(models.Assignment, assignment_id)
    if not assignment: raise HTTPException(404, "Assignment not found")
    target_ids = set(db.scalars(select(models.AssignmentTarget.class_id).where(models.AssignmentTarget.assignment_id == assignment_id)).all())
    if target_ids:
        enrolled = set(db.scalars(select(models.SchoolEnrollment.class_id).where(
            models.SchoolEnrollment.student_id == user.id,
            models.SchoolEnrollment.class_id.in_(target_ids)
        )).all())
        if not enrolled:
            raise HTTPException(403, "This assignment is not assigned to your class")
    existing = db.scalar(select(models.AssignmentSubmission).where(models.AssignmentSubmission.assignment_id == assignment_id, models.AssignmentSubmission.student_id == user.id))
    if existing: raise HTTPException(409, "Assignment already submitted")
    item = models.AssignmentSubmission(assignment_id=assignment_id, student_id=user.id, response=data.response); db.add(item); db.commit(); db.refresh(item)
    now = datetime.now(timezone.utc)
    late = bool(assignment.due_at and assignment.due_at.replace(tzinfo=timezone.utc) < now)
    return {"submission_id": item.id, "submitted_late": late}

@app.post("/api/admin/users/{user_id}/role")
def set_user_role(user_id: int, role: str, db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    if role not in {"student", "teacher", "parent", "administrator"}: raise HTTPException(400, "Invalid role")
    user = db.get(models.User, user_id)
    if not user: raise HTTPException(404, "User not found")
    user.role = role; db.commit(); return {"user_id": user.id, "role": user.role}

@app.post("/api/admin/parents/{parent_id}/students/{student_id}")
def link_parent_student(parent_id: int, student_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    parent = db.get(models.User, parent_id); student = db.get(models.User, student_id)
    if not parent or parent.role != "parent" or not student or student.role != "student": raise HTTPException(400, "Valid parent and student accounts are required")
    existing = db.scalar(select(models.ParentStudentLink).where(models.ParentStudentLink.parent_id == parent_id, models.ParentStudentLink.student_id == student_id))
    if not existing: db.add(models.ParentStudentLink(parent_id=parent_id, student_id=student_id)); db.commit()
    return {"linked": True}

@app.get("/api/parent/students")
def parent_students(db: Session = Depends(get_db), user: models.User = Depends(require_roles("parent"))):
    links = db.scalars(select(models.ParentStudentLink).where(models.ParentStudentLink.parent_id == user.id)).all()
    return [schemas.UserOut.model_validate(db.get(models.User, x.student_id)).model_dump() for x in links]

@app.get("/api/admin/overview")
def admin_overview(db: Session = Depends(get_db), user: models.User = Depends(require_roles("administrator"))):
    return {"users": db.scalar(select(func.count()).select_from(models.User)) or 0, "courses": db.scalar(select(func.count()).select_from(models.Course)) or 0, "lessons": db.scalar(select(func.count()).select_from(models.Lesson)) or 0, "questions": db.scalar(select(func.count()).select_from(models.Question)) or 0}


from .management import router as management_router
app.include_router(management_router)

from .payments import router as payments_router
app.include_router(payments_router)


from .storage import router as storage_router
app.include_router(storage_router)


from .communication import router as communication_router
app.include_router(communication_router)


from .wellbeing import router as wellbeing_router
app.include_router(wellbeing_router)

from .study_planner import router as study_planner_router
app.include_router(study_planner_router)


from .school_payments import router as school_payments_router
app.include_router(school_payments_router)

from .school_fee_payments import router as school_fee_payments_router
app.include_router(school_fee_payments_router)

from .school_bank_accounts import router as school_bank_accounts_router
app.include_router(school_bank_accounts_router)

from .bank_reconciliation import router as bank_reconciliation_router
app.include_router(bank_reconciliation_router)


from .bank_webhooks import router as bank_webhooks_router
app.include_router(bank_webhooks_router)


from .school_hr import router as school_hr_router
app.include_router(school_hr_router)


from .school_payroll import router as school_payroll_router
app.include_router(school_payroll_router)

from .school_employment import router as school_employment_router
app.include_router(school_employment_router)

from .school_onboarding import router as school_onboarding_router
app.include_router(school_onboarding_router)


from .school_operations import router as school_operations_router
app.include_router(school_operations_router)


from .school_finance_operations import router as school_finance_operations_router
app.include_router(school_finance_operations_router)
