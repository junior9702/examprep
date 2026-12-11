
from datetime import date, datetime, timezone
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db)
):
    if not credentials:
        raise HTTPException(401, "Authentication required")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")

    user = db.get(models.User, user_id)

    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")

    return user


def require_roles(*roles):
    def guard(request: Request, db: Session = Depends(get_db),
              user: models.User = Depends(current_user)):
        # The platform administrator is intentionally limited to the school registry.
        # School-level operations are performed by school_admin accounts.
        if user.role == "administrator":
            if "administrator" in roles and request.url.path == "/api/admin/schools" and request.method in {"GET", "POST"}:
                return user
            raise HTTPException(403, "Platform administrators can only manage registered school access")
        if user.role in roles:
            return user
        if "administrator" in roles and user.role == "school_admin":
            # Resolve the school from the resource being accessed. This permits
            # school administrators to manage their own classes/admissions while
            # keeping platform-wide registry and user-management routes closed.
            school_id = request.path_params.get("school_id")
            if school_id is None:
                class_id = request.path_params.get("class_id")
                if class_id is not None:
                    school_class = db.get(models.SchoolClass, int(class_id))
                    school_id = school_class.school_id if school_class else None
            if school_id is None:
                event_id = request.path_params.get("event_id")
                if event_id is not None:
                    calendar_event = db.get(models.SchoolCalendarEvent, int(event_id))
                    school_id = calendar_event.school_id if calendar_event else None
            if school_id is None:
                entry_id = request.path_params.get("entry_id")
                if entry_id is not None:
                    timetable_entry = db.get(models.TimetableEntry, int(entry_id))
                    timetable_class = db.get(models.SchoolClass, timetable_entry.class_id) if timetable_entry else None
                    school_id = timetable_class.school_id if timetable_class else None
            if school_id is None:
                record_id = request.path_params.get("record_id")
                if record_id is not None:
                    if "/api/admin/term-report-cards/" in request.url.path:
                        report = db.get(models.TermReportCardRecord, int(record_id))
                        term = db.get(models.AcademicTerm, report.term_id) if report else None
                        school_id = term.school_id if term else None
                    else:
                        admission = db.get(models.StudentAdmissionRecord, int(record_id))
                        school_id = admission.school_id if admission else None
            if school_id is None:
                report_card_id = request.path_params.get("report_card_id")
                if report_card_id is not None:
                    report = db.get(models.ReportCardRecord, int(report_card_id))
                    school_class = db.get(models.SchoolClass, report.class_id) if report else None
                    school_id = school_class.school_id if school_class else None
            if school_id is None:
                exam_id = request.path_params.get("exam_id")
                if exam_id is not None:
                    exam = db.get(models.SchoolExam, int(exam_id))
                    school_class = db.get(models.SchoolClass, exam.class_id) if exam else None
                    school_id = school_class.school_id if school_class else None
            if school_id is None:
                paper_id = request.path_params.get("paper_id")
                if paper_id is not None:
                    paper = db.get(models.ExamPaper, int(paper_id))
                    exam = db.get(models.SchoolExam, paper.exam_id) if paper else None
                    school_class = db.get(models.SchoolClass, exam.class_id) if exam else None
                    school_id = school_class.school_id if school_class else None
            if school_id is None:
                plan_id = request.path_params.get("plan_id")
                if plan_id is not None:
                    plan = db.get(models.LearnerInterventionPlan, int(plan_id))
                    school_id = plan.school_id if plan else None
            if school_id is None:
                term_id = request.path_params.get("term_id")
                if term_id is not None:
                    term = db.get(models.AcademicTerm, int(term_id))
                    school_id = term.school_id if term else None
            if school_id is None:
                invoice_id = request.path_params.get("invoice_id")
                charge_id = request.path_params.get("charge_id")
                invoice = db.get(models.StudentFeeInvoice, invoice_id) if invoice_id else None
                charge = db.get(models.SchoolFeeCharge, charge_id) if charge_id else None
                school_id = invoice.school_id if invoice else (charge.school_id if charge else None)
            try:
                school_id = int(school_id)
            except (TypeError, ValueError):
                school_id = None
            scoped_route = (
                request.url.path.startswith("/api/admin/schools/")
                or request.url.path.startswith("/api/admin/classes/")
                or request.url.path.startswith("/api/admin/admissions/")
                or request.url.path.startswith("/api/admin/timetable/")
                or request.url.path.startswith("/api/admin/calendar/events/")
                or request.url.path.startswith("/api/admin/term-report-cards/")
                or request.url.path.startswith("/api/admin/report-cards/")
                or request.url.path.startswith("/api/admin/exams/")
                or request.url.path.startswith("/api/admin/exam-papers/")
                or request.url.path.startswith("/api/admin/intervention-plans/")
                or request.url.path.startswith("/api/classes/")
                or request.url.path.startswith("/api/admin/fee-invoices/")
                or request.url.path.startswith("/api/admin/fee-charges/")
            )
            if (school_id is not None and scoped_route
                    and "/administrators" not in request.url.path):
                membership = db.scalar(select(models.SchoolAdminMembership).where(
                    models.SchoolAdminMembership.school_id == school_id,
                    models.SchoolAdminMembership.user_id == user.id,
                    models.SchoolAdminMembership.is_active.is_(True)))
                if membership:
                    return user
        raise HTTPException(403, "Insufficient permissions")
    return guard


class ActiveUpdate(BaseModel):
    is_active: bool


class GradeUpdate(BaseModel):
    score: int = Field(ge=0, le=100)
    feedback: str = Field(default="", max_length=10000)


def user_data(user):
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at
    }


@router.get("/api/admin/users")
def admin_users(
    role: str | None = None,
    search: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    query = select(models.User)

    if role:
        if role not in {"student", "teacher", "parent", "administrator"}:
            raise HTTPException(400, "Invalid role filter")
        query = query.where(models.User.role == role)

    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            models.User.full_name.ilike(term) |
            models.User.email.ilike(term)
        )

    total = db.scalar(
        select(func.count()).select_from(query.subquery())
    ) or 0

    users = db.scalars(
        query.order_by(models.User.created_at.desc())
        .offset(offset).limit(limit)
    ).all()

    return {
        "total": total,
        "users": [user_data(user) for user in users]
    }


@router.patch("/api/admin/users/{user_id}/active")
def set_user_active(
    user_id: int,
    data: ActiveUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    user = db.get(models.User, user_id)

    if not user:
        raise HTTPException(404, "User not found")

    if user.id == admin.id and not data.is_active:
        raise HTTPException(400, "You cannot deactivate your own account")

    user.is_active = data.is_active
    db.commit()

    return {
        "user_id": user.id,
        "is_active": user.is_active
    }


@router.get("/api/admin/courses")
def admin_courses(
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    courses = db.scalars(
        select(models.Course).order_by(
            models.Course.category,
            models.Course.subject,
            models.Course.title
        )
    ).all()

    return [
        {
            "id": c.id,
            "category": c.category,
            "subject": c.subject,
            "title": c.title,
            "description": c.description,
            "level": c.level,
            "is_published": c.is_published,
            "lessons": len(c.lessons)
        }
        for c in courses
    ]


@router.get("/api/admin/courses/{course_id}/review")
def course_content_review(
    course_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    course = db.get(models.Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")

    lessons = db.scalars(
        select(models.Lesson).where(
            models.Lesson.course_id == course_id,
            models.Lesson.is_published.is_(False)
        ).order_by(models.Lesson.position, models.Lesson.id)
    ).all()

    questions = db.scalars(
        select(models.Question).where(
            models.Question.course_id == course_id,
            models.Question.is_published.is_(False)
        ).order_by(models.Question.id.desc())
    ).all()

    return {
        "course_id": course.id,
        "lessons": [
            {"id": item.id, "title": item.title, "lesson_type": item.lesson_type, "position": item.position}
            for item in lessons
        ],
        "questions": [
            {"id": item.id, "prompt": item.prompt, "difficulty": item.difficulty}
            for item in questions
        ]
    }


@router.patch("/api/admin/lessons/{lesson_id}/publish")
def publish_lesson(
    lesson_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    lesson = db.get(models.Lesson, lesson_id)

    if not lesson:
        raise HTTPException(404, "Lesson not found")

    if not lesson.course.is_published:
        raise HTTPException(400, "Publish the course before publishing its lessons")

    lesson.is_published = True
    db.commit()

    return {"lesson_id": lesson.id, "published": True}


@router.patch("/api/admin/questions/{question_id}/publish")
def publish_question(
    question_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    question = db.get(models.Question, question_id)

    if not question:
        raise HTTPException(404, "Question not found")

    if not db.get(models.Course, question.course_id).is_published:
        raise HTTPException(400, "Publish the course before publishing its questions")

    question.is_published = True
    db.commit()

    return {"question_id": question.id, "published": True}


@router.get("/api/student/assignments")
def student_assignments(
    db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))
):
    assignments = db.scalars(
        select(models.Assignment).order_by(models.Assignment.created_at.desc())
    ).all()
    enrolled_class_ids = set(db.scalars(select(models.SchoolEnrollment.class_id).where(
        models.SchoolEnrollment.student_id == student.id
    )).all())

    result = []

    for assignment in assignments:
        target_ids = set(db.scalars(select(models.AssignmentTarget.class_id).where(
            models.AssignmentTarget.assignment_id == assignment.id
        )).all())
        if target_ids and not (target_ids & enrolled_class_ids):
            continue
        rubric = db.scalars(select(models.AssignmentRubricCriterion).where(
            models.AssignmentRubricCriterion.assignment_id == assignment.id
        ).order_by(models.AssignmentRubricCriterion.position)).all()
        submission = db.scalar(
            select(models.AssignmentSubmission).where(
                models.AssignmentSubmission.assignment_id == assignment.id,
                models.AssignmentSubmission.student_id == student.id
            )
        )

        teacher = db.get(models.User, assignment.teacher_id)

        result.append({
            "id": assignment.id,
            "title": assignment.title,
            "instructions": assignment.instructions,
            "due_at": assignment.due_at,
            "created_at": assignment.created_at,
            "teacher": teacher.full_name if teacher else "Teacher",
            "submitted": submission is not None,
            "score": submission.score if submission else None,
            "feedback": submission.feedback if submission else "",
            "submitted_at": submission.submitted_at if submission else None,
            "submitted_late": bool(submission and assignment.due_at and submission.submitted_at.replace(tzinfo=timezone.utc) > assignment.due_at.replace(tzinfo=timezone.utc)),
            "rubric": [{"title": item.title, "description": item.description, "points": item.points} for item in rubric]
        })

    return result


@router.get("/api/teacher/dashboard")
def teacher_dashboard(
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))
):
    assignment_query = select(models.Assignment)

    if teacher.role == "teacher":
        assignment_query = assignment_query.where(
            models.Assignment.teacher_id == teacher.id
        )

    assignments = db.scalars(assignment_query).all()
    assignment_ids = [item.id for item in assignments]

    if assignment_ids:
        submission_count = db.scalar(
            select(func.count()).select_from(
                models.AssignmentSubmission
            ).where(
                models.AssignmentSubmission.assignment_id.in_(assignment_ids)
            )
        ) or 0
        graded_count = db.scalar(
            select(func.count()).select_from(
                models.AssignmentSubmission
            ).where(
                models.AssignmentSubmission.assignment_id.in_(assignment_ids),
                models.AssignmentSubmission.score.is_not(None)
            )
        ) or 0
    else:
        submission_count = 0
        graded_count = 0

    return {
        "assignments": len(assignments),
        "submissions": submission_count,
        "graded_submissions": graded_count,
        "pending_grading": submission_count - graded_count
    }


class AssignmentRubricInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    points: int = Field(ge=1, le=100)
    description: str = Field(default="", max_length=1000)

class AssignmentCreateInput(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    instructions: str = Field(default="", max_length=12000)
    due_at: datetime | None = None
    class_ids: list[int] = Field(default_factory=list, max_length=100)
    rubric: list[AssignmentRubricInput] = Field(default_factory=list, max_length=30)


@router.post("/api/teacher/assignments", status_code=201)
def create_assignment(data: AssignmentCreateInput, db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "school_admin"))):
    if data.rubric and sum(item.points for item in data.rubric) != 100:
        raise HTTPException(422, "Rubric criteria must total exactly 100 points")
    if teacher.role == "school_admin":
        school_ids = set(db.scalars(select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == teacher.id,
            models.SchoolAdminMembership.is_active.is_(True))).all())
        allowed_classes = db.scalars(select(models.SchoolClass).where(models.SchoolClass.school_id.in_(school_ids))).all()
    else:
        assigned_ids = db.scalars(select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == teacher.id)).all()
        allowed_classes = db.scalars(select(models.SchoolClass).where(models.SchoolClass.id.in_(assigned_ids))).all()
    allowed_ids = {item.id for item in allowed_classes}
    target_ids = list(dict.fromkeys(data.class_ids)) if data.class_ids else [item.id for item in allowed_classes]
    if not target_ids:
        raise HTTPException(422, "Assign this task to at least one class")
    if any(class_id not in allowed_ids for class_id in target_ids):
        raise HTTPException(403, "One or more selected classes are outside your school or teaching assignments")
    assignment = models.Assignment(teacher_id=teacher.id, title=data.title.strip(),
        instructions=data.instructions.strip(), due_at=data.due_at)
    db.add(assignment); db.flush()
    db.add_all([models.AssignmentTarget(assignment_id=assignment.id, class_id=class_id) for class_id in target_ids])
    db.add_all([models.AssignmentRubricCriterion(assignment_id=assignment.id, title=item.title.strip(),
        description=item.description.strip(), points=item.points, position=index)
        for index,item in enumerate(data.rubric)])
    db.commit(); db.refresh(assignment)
    return {"id":assignment.id,"title":assignment.title,"instructions":assignment.instructions,
        "due_at":assignment.due_at,"class_ids":target_ids,"rubric_total":sum(x.points for x in data.rubric)}


@router.get("/api/teacher/assignments")
def teacher_assignments(
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))
):
    query = select(models.Assignment)

    if teacher.role == "teacher":
        query = query.where(models.Assignment.teacher_id == teacher.id)
    elif teacher.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == teacher.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        assignment_ids = select(models.AssignmentTarget.assignment_id).where(models.AssignmentTarget.class_id.in_(class_ids))
        query = query.where(models.Assignment.id.in_(assignment_ids))

    assignments = db.scalars(
        query.order_by(models.Assignment.created_at.desc())
    ).all()

    result = []

    for assignment in assignments:
        count = db.scalar(
            select(func.count()).select_from(
                models.AssignmentSubmission
            ).where(
                models.AssignmentSubmission.assignment_id == assignment.id
            )
        ) or 0

        targets = db.scalars(select(models.AssignmentTarget.class_id).where(
            models.AssignmentTarget.assignment_id == assignment.id
        )).all()
        rubric = db.scalars(select(models.AssignmentRubricCriterion).where(
            models.AssignmentRubricCriterion.assignment_id == assignment.id
        ).order_by(models.AssignmentRubricCriterion.position)).all()
        result.append({
            "id": assignment.id,
            "title": assignment.title,
            "instructions": assignment.instructions,
            "due_at": assignment.due_at,
            "created_at": assignment.created_at,
            "submissions": count,
            "class_ids": targets,
            "rubric": [{"title": item.title, "description": item.description, "points": item.points} for item in rubric],
            "rubric_total": sum(item.points for item in rubric)
        })

    return result


@router.get("/api/teacher/assignments/{assignment_id}/submissions")
def assignment_submissions(
    assignment_id: int,
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))
):
    assignment = db.get(models.Assignment, assignment_id)

    if not assignment:
        raise HTTPException(404, "Assignment not found")

    if teacher.role == "teacher" and assignment.teacher_id != teacher.id:
        raise HTTPException(403, "You cannot access another teacher's assignment")
    if teacher.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == teacher.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        allowed = db.scalar(select(models.AssignmentTarget.id).where(
            models.AssignmentTarget.assignment_id == assignment_id,
            models.AssignmentTarget.class_id.in_(class_ids)))
        if not allowed: raise HTTPException(404, "Assignment not found in your school")

    submissions = db.scalars(
        select(models.AssignmentSubmission).where(
            models.AssignmentSubmission.assignment_id == assignment_id
        ).order_by(models.AssignmentSubmission.submitted_at.desc())
    ).all()

    result = []

    for submission in submissions:
        student = db.get(models.User, submission.student_id)

        result.append({
            "id": submission.id,
            "student_id": submission.student_id,
            "student_name": student.full_name if student else "Unknown student",
            "response": submission.response,
            "score": submission.score,
            "feedback": submission.feedback,
            "submitted_at": submission.submitted_at
        })

    return result


@router.patch("/api/teacher/submissions/{submission_id}/grade")
def grade_submission(
    submission_id: int,
    data: GradeUpdate,
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))
):
    submission = db.get(models.AssignmentSubmission, submission_id)

    if not submission:
        raise HTTPException(404, "Submission not found")

    assignment = db.get(models.Assignment, submission.assignment_id)

    if teacher.role == "teacher" and assignment.teacher_id != teacher.id:
        raise HTTPException(403, "You cannot grade another teacher's submission")
    if teacher.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == teacher.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        allowed = db.scalar(select(models.AssignmentTarget.id).where(
            models.AssignmentTarget.assignment_id == assignment.id,
            models.AssignmentTarget.class_id.in_(class_ids)))
        if not allowed: raise HTTPException(404, "Assignment not found in your school")

    submission.score = data.score
    submission.feedback = data.feedback
    db.commit()

    return {
        "submission_id": submission.id,
        "score": submission.score,
        "feedback": submission.feedback
    }


@router.get("/api/parent/students/{student_id}/assignments")
def parent_student_assignments(
    student_id:int, db:Session=Depends(get_db),
    parent:models.User=Depends(require_roles("parent"))
):
    link=db.scalar(select(models.ParentStudentLink).where(
        models.ParentStudentLink.parent_id==parent.id,
        models.ParentStudentLink.student_id==student_id
    ))
    if not link: raise HTTPException(404,"Linked learner not found")
    enrolled=set(db.scalars(select(models.SchoolEnrollment.class_id).where(
        models.SchoolEnrollment.student_id==student_id
    )).all())
    assignments=db.scalars(select(models.Assignment).order_by(models.Assignment.created_at.desc())).all()
    result=[]
    for assignment in assignments:
        targets=set(db.scalars(select(models.AssignmentTarget.class_id).where(
            models.AssignmentTarget.assignment_id==assignment.id
        )).all())
        if targets and not (targets & enrolled): continue
        submission=db.scalar(select(models.AssignmentSubmission).where(
            models.AssignmentSubmission.assignment_id==assignment.id,
            models.AssignmentSubmission.student_id==student_id
        ))
        result.append({"id":assignment.id,"title":assignment.title,"due_at":assignment.due_at,
            "submitted":submission is not None,"submitted_at":submission.submitted_at if submission else None,
            "submitted_late":bool(submission and assignment.due_at and submission.submitted_at.replace(tzinfo=timezone.utc)>assignment.due_at.replace(tzinfo=timezone.utc)),
            "score":submission.score if submission else None,"feedback":submission.feedback if submission else "",
            "teacher_name":(db.get(models.User,assignment.teacher_id).full_name if db.get(models.User,assignment.teacher_id) else "Teacher")})
    return result


@router.get("/api/parent/students/{student_id}/performance")
def parent_student_performance(
    student_id: int,
    db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    link = db.scalar(
        select(models.ParentStudentLink).where(
            models.ParentStudentLink.parent_id == parent.id,
            models.ParentStudentLink.student_id == student_id
        )
    )

    if not link:
        raise HTTPException(404, "Linked student not found")

    student = db.get(models.User, student_id)

    attempts = db.scalars(
        select(models.QuizAttempt).where(
            models.QuizAttempt.student_id == student_id
        ).order_by(models.QuizAttempt.completed_at.desc())
    ).all()

    completed = db.scalar(
        select(func.count()).select_from(models.LessonProgress).where(
            models.LessonProgress.student_id == student_id,
            models.LessonProgress.completed.is_(True)
        )
    ) or 0
    available_lessons = db.scalar(
        select(func.count()).select_from(models.Lesson)
        .join(models.Course, models.Course.id == models.Lesson.course_id)
        .where(models.Course.is_published.is_(True), models.Lesson.is_published.is_(True))
    ) or 0

    total_questions = sum(item.total for item in attempts)
    total_score = sum(item.score for item in attempts)

    return {
        "student": user_data(student),
        "completed_lessons": completed,
        "available_lessons": available_lessons,
        "lesson_completion_percentage": round(completed * 100 / available_lessons, 1) if available_lessons else 0,
        "quiz_attempts": len(attempts),
        "average_percentage": round(
            total_score * 100 / total_questions, 1
        ) if total_questions else 0,
        "recent_attempts": [
            {
                "id": item.id,
                "course_id": item.course_id,
                "score": item.score,
                "total": item.total,
                "percentage": round(
                    item.score * 100 / item.total, 1
                ) if item.total else 0,
                "completed_at": item.completed_at
            }
            for item in attempts[:10]
        ]
    }


class SchoolAdministratorAssignment(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class SchoolCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40, pattern="^[A-Za-z0-9_-]+$")
    county: str = Field(default="", max_length=100)


class SchoolClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    level: str = Field(default="", max_length=80)
    stream: str = Field(default="", max_length=40)
    academic_year: str = Field(min_length=4, max_length=12)


class SchoolEnrollmentCreate(BaseModel):
    student_id: int


class TeacherClassAssignmentCreate(BaseModel):
    teacher_id: int
    subject: str = Field(default="", max_length=120)


@router.post("/api/admin/schools/{school_id}/administrators", status_code=201)
def assign_school_administrator(school_id: int, data: SchoolAdministratorAssignment,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    email = data.email.strip().lower()
    account = db.scalar(select(models.User).where(models.User.email == email))
    if not account:
        raise HTTPException(404, "No existing account found for this email. Ask the person to register first.")
    if account.role not in {"teacher", "school_admin"}:
        raise HTTPException(409, "Only an existing teacher account can be assigned as a school administrator")
    membership = db.scalar(select(models.SchoolAdminMembership).where(
        models.SchoolAdminMembership.school_id == school_id,
        models.SchoolAdminMembership.user_id == account.id))
    if membership and membership.is_active:
        raise HTTPException(409, "This user is already an administrator of this school")
    if membership:
        membership.is_active = True
        membership.assigned_by = admin.id
    else:
        previous_role = account.role
        if account.role == "school_admin":
            previous_role = db.scalar(select(models.SchoolAdminMembership.previous_role).where(
                models.SchoolAdminMembership.user_id == account.id
            ).order_by(models.SchoolAdminMembership.created_at).limit(1)) or "teacher"
        db.add(models.SchoolAdminMembership(school_id=school_id, user_id=account.id,
            assigned_by=admin.id, is_active=True, previous_role=previous_role))
    account.role = "school_admin"
    db.commit()
    return {"school_id": school_id, "user_id": account.id, "email": account.email,
        "full_name": account.full_name, "role": account.role, "is_active": True}


@router.get("/api/admin/schools/{school_id}/administrators")
def list_school_administrators(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    rows = db.execute(select(models.SchoolAdminMembership, models.User).join(
        models.User, models.User.id == models.SchoolAdminMembership.user_id).where(
        models.SchoolAdminMembership.school_id == school_id,
        models.SchoolAdminMembership.is_active.is_(True)).order_by(models.User.full_name)).all()
    return [{"user_id": user.id, "full_name": user.full_name, "email": user.email,
        "role": user.role, "assigned_at": membership.created_at}
        for membership, user in rows]


@router.delete("/api/admin/schools/{school_id}/administrators/{user_id}")
def remove_school_administrator(school_id: int, user_id: int,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    membership = db.scalar(select(models.SchoolAdminMembership).where(
        models.SchoolAdminMembership.school_id == school_id,
        models.SchoolAdminMembership.user_id == user_id,
        models.SchoolAdminMembership.is_active.is_(True)))
    if not membership:
        raise HTTPException(404, "Active school administrator not found")
    membership.is_active = False
    other_active = db.scalar(select(func.count()).select_from(models.SchoolAdminMembership).where(
        models.SchoolAdminMembership.user_id == user_id,
        models.SchoolAdminMembership.is_active.is_(True),
        models.SchoolAdminMembership.school_id != school_id)) or 0
    if not other_active:
        account = db.get(models.User, user_id)
        if account and account.role == "school_admin":
            restore_role = db.scalar(select(models.SchoolAdminMembership.previous_role).where(
            models.SchoolAdminMembership.user_id == user_id
        ).order_by(models.SchoolAdminMembership.created_at).limit(1)) or "teacher"
            account.role = restore_role
    db.commit()
    return {"school_id": school_id, "user_id": user_id, "is_active": False}


@router.post("/api/admin/schools", status_code=201)
def create_school(
    data: SchoolCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    code = data.code.strip().upper()
    if db.scalar(select(models.School).where(models.School.code == code)):
        raise HTTPException(409, "School code already exists")
    school = models.School(
        name=data.name.strip(), code=code, county=data.county.strip(),
        created_by=admin.id
    )
    db.add(school)
    db.commit()
    db.refresh(school)
    return {"id": school.id, "name": school.name, "code": school.code,
            "county": school.county, "is_active": school.is_active}


@router.get("/api/admin/schools")
def list_schools(
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator", "school_admin"))
):
    query = select(models.School).order_by(models.School.name)
    if admin.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == admin.id,
            models.SchoolAdminMembership.is_active.is_(True))
        query = query.where(models.School.id.in_(school_ids))
    schools = db.scalars(query).all()
    return [
        {"id": school.id, "name": school.name, "code": school.code,
         "county": school.county, "is_active": school.is_active,
         "classes": db.scalar(select(func.count()).select_from(models.SchoolClass)
                              .where(models.SchoolClass.school_id == school.id)) or 0}
        for school in schools
    ]


@router.post("/api/admin/schools/{school_id}/classes", status_code=201)
def create_school_class(
    school_id: int,
    data: SchoolClassCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    name, stream, year = data.name.strip(), data.stream.strip(), data.academic_year.strip()
    existing = db.scalar(select(models.SchoolClass).where(
        models.SchoolClass.school_id == school_id,
        models.SchoolClass.name == name,
        models.SchoolClass.stream == stream,
        models.SchoolClass.academic_year == year
    ))
    if existing:
        raise HTTPException(409, "This class and stream already exists for the academic year")
    item = models.SchoolClass(
        school_id=school_id, name=name, level=data.level.strip(),
        stream=stream, academic_year=year
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "school_id": item.school_id, "name": item.name,
            "level": item.level, "stream": item.stream, "academic_year": item.academic_year}


@router.get("/api/admin/schools/{school_id}/classes")
def list_school_classes(
    school_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    classes = db.scalars(select(models.SchoolClass).where(
        models.SchoolClass.school_id == school_id
    ).order_by(models.SchoolClass.name, models.SchoolClass.stream)).all()
    return [
        {"id": item.id, "name": item.name, "level": item.level,
         "stream": item.stream, "academic_year": item.academic_year,
         "students": db.scalar(select(func.count()).select_from(models.SchoolEnrollment)
                               .where(models.SchoolEnrollment.class_id == item.id)) or 0,
         "teachers": db.scalar(select(func.count()).select_from(models.TeacherClassAssignment)
                               .where(models.TeacherClassAssignment.class_id == item.id)) or 0}
        for item in classes
    ]



class BulkRosterRow(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    subject: str = Field(default="", max_length=120)


class BulkRosterImport(BaseModel):
    rows: list[BulkRosterRow] = Field(min_length=1, max_length=500)


def import_roster_rows(class_id: int, rows: list[BulkRosterRow], role: str, db: Session):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    seen = set()
    results = []
    for index, row in enumerate(rows, start=1):
        email = row.email.strip().lower()
        if email in seen:
            results.append({"row": index, "email": email, "status": "skipped", "reason": "Duplicate email in this file"})
            continue
        seen.add(email)
        user = db.scalar(select(models.User).where(func.lower(models.User.email) == email))
        if not user or not user.is_active or user.role != role:
            results.append({"row": index, "email": email, "status": "skipped", "reason": f"No active {role} account found"})
            continue
        if role == "student":
            existing = db.scalar(select(models.SchoolEnrollment).where(
                models.SchoolEnrollment.class_id == class_id,
                models.SchoolEnrollment.student_id == user.id
            ))
            if existing:
                results.append({"row": index, "email": email, "status": "skipped", "reason": "Already enrolled in this class"})
                continue
            db.add(models.SchoolEnrollment(class_id=class_id, student_id=user.id))
        else:
            subject = row.subject.strip()
            existing = db.scalar(select(models.TeacherClassAssignment).where(
                models.TeacherClassAssignment.class_id == class_id,
                models.TeacherClassAssignment.teacher_id == user.id,
                models.TeacherClassAssignment.subject == subject
            ))
            if existing:
                results.append({"row": index, "email": email, "status": "skipped", "reason": "Already assigned to this class and subject"})
                continue
            db.add(models.TeacherClassAssignment(class_id=class_id, teacher_id=user.id, subject=subject))
        try:
            db.commit()
            results.append({"row": index, "email": email, "status": "imported", "name": user.full_name})
        except Exception:
            db.rollback()
            results.append({"row": index, "email": email, "status": "skipped", "reason": "Could not save this row"})
    imported = sum(item["status"] == "imported" for item in results)
    return {"class_id": class_id, "role": role, "total": len(rows), "imported": imported,
            "skipped": len(results) - imported, "results": results}


@router.post("/api/admin/classes/{class_id}/bulk-students")
def bulk_enrol_students(class_id: int, data: BulkRosterImport,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    return import_roster_rows(class_id, data.rows, "student", db)


@router.post("/api/admin/classes/{class_id}/bulk-teachers")
def bulk_assign_teachers(class_id: int, data: BulkRosterImport,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    return import_roster_rows(class_id, data.rows, "teacher", db)


@router.post("/api/admin/classes/{class_id}/students", status_code=201)
def enroll_student(
    class_id: int,
    data: SchoolEnrollmentCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    student = db.get(models.User, data.student_id)
    if not student or student.role != "student" or not student.is_active:
        raise HTTPException(404, "Active student not found")
    existing = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == data.student_id
    ))
    if existing:
        raise HTTPException(409, "Student is already enrolled in this class")
    enrollment = models.SchoolEnrollment(class_id=class_id, student_id=student.id)
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return {"id": enrollment.id, "class_id": class_id, "student_id": student.id}


@router.post("/api/admin/classes/{class_id}/teachers", status_code=201)
def assign_teacher(
    class_id: int,
    data: TeacherClassAssignmentCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.SchoolClass, class_id):
        raise HTTPException(404, "Class not found")
    teacher = db.get(models.User, data.teacher_id)
    if not teacher or teacher.role != "teacher" or not teacher.is_active:
        raise HTTPException(404, "Active teacher not found")
    subject = data.subject.strip()
    existing = db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == teacher.id,
        models.TeacherClassAssignment.subject == subject
    ))
    if existing:
        raise HTTPException(409, "Teacher is already assigned to this class and subject")
    assignment = models.TeacherClassAssignment(
        class_id=class_id, teacher_id=teacher.id, subject=subject
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return {"id": assignment.id, "class_id": class_id,
            "teacher_id": teacher.id, "subject": subject}



class StudentAdmissionCreate(BaseModel):
    student_id: int
    admission_number: str = Field(min_length=1, max_length=40)
    guardian_name: str = Field(default="", max_length=160)
    guardian_phone: str = Field(default="", max_length=32)
    admission_date: date | None = None
    notes: str = Field(default="", max_length=2000)


class StudentAdmissionStatusUpdate(BaseModel):
    status: str = Field(pattern="^(active|withdrawn|graduated|transferred)$")


class StudentClassTransferCreate(BaseModel):
    target_class_id: int
    reason: str = Field(min_length=5, max_length=500)


def admission_record_data(record, student, class_id=None):
    return {
        "id": record.id,
        "school_id": record.school_id,
        "student_id": record.student_id,
        "student_name": student.full_name,
        "student_email": student.email,
        "admission_number": record.admission_number,
        "guardian_name": record.guardian_name,
        "guardian_phone": record.guardian_phone,
        "admission_date": record.admission_date,
        "status": record.status,
        "notes": record.notes,
        "class_id": class_id,
    }


@router.get("/api/admin/classes/{class_id}/admissions")
def class_admission_register(
    class_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    rows = db.execute(
        select(models.StudentAdmissionRecord, models.User, models.SchoolEnrollment)
        .join(models.User, models.User.id == models.StudentAdmissionRecord.student_id)
        .join(models.SchoolEnrollment, models.SchoolEnrollment.student_id == models.User.id)
        .where(
            models.StudentAdmissionRecord.school_id == school_class.school_id,
            models.SchoolEnrollment.class_id == class_id
        )
        .order_by(models.User.full_name)
    ).all()
    return [admission_record_data(record, student, enrollment.class_id)
            for record, student, enrollment in rows]


@router.post("/api/admin/classes/{class_id}/admissions", status_code=201)
def create_student_admission(
    class_id: int,
    data: StudentAdmissionCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    student = db.get(models.User, data.student_id)
    if not student or student.role != "student" or not student.is_active:
        raise HTTPException(404, "Active student not found")
    enrollment = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == student.id
    ))
    if not enrollment:
        raise HTTPException(409, "Enrol the student in this class before creating an admission record")
    duplicate = db.scalar(select(models.StudentAdmissionRecord).where(
        models.StudentAdmissionRecord.school_id == school_class.school_id,
        (models.StudentAdmissionRecord.student_id == student.id) |
        (func.lower(models.StudentAdmissionRecord.admission_number) == data.admission_number.strip().lower())
    ))
    if duplicate:
        raise HTTPException(409, "Student already has an admission record or admission number is in use")
    record = models.StudentAdmissionRecord(
        school_id=school_class.school_id,
        student_id=student.id,
        admission_number=data.admission_number.strip(),
        guardian_name=data.guardian_name.strip(),
        guardian_phone=data.guardian_phone.strip(),
        admission_date=data.admission_date or date.today(),
        notes=data.notes.strip(),
        created_by=admin.id
    )
    db.add(record)
    db.flush()
    db.add(models.StudentAdmissionEvent(
        admission_record_id=record.id, event_type="admitted", new_status="active",
        reason="Initial admission record created", changed_by=admin.id
    ))
    db.commit()
    db.refresh(record)
    return admission_record_data(record, student, class_id)


@router.patch("/api/admin/admissions/{record_id}/status")
def update_admission_status(
    record_id: int,
    data: StudentAdmissionStatusUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    record = db.get(models.StudentAdmissionRecord, record_id)
    if not record:
        raise HTTPException(404, "Admission record not found")
    previous_status = record.status
    if previous_status == data.status:
        raise HTTPException(409, "Admission status is already set to this value")
    record.status = data.status
    db.add(models.StudentAdmissionEvent(
        admission_record_id=record.id, event_type="status_changed",
        previous_status=previous_status, new_status=data.status,
        reason="Admission status updated", changed_by=admin.id
    ))
    db.commit()
    return {"id": record.id, "status": record.status}


@router.post("/api/admin/admissions/{record_id}/transfers", status_code=201)
def transfer_admitted_student(
    record_id: int,
    data: StudentClassTransferCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    record = db.get(models.StudentAdmissionRecord, record_id)
    if not record:
        raise HTTPException(404, "Admission record not found")
    if record.status != "active":
        raise HTTPException(409, "Only active students can be transferred")
    source = db.scalar(select(models.SchoolEnrollment).join(
        models.SchoolClass, models.SchoolClass.id == models.SchoolEnrollment.class_id
    ).where(
        models.SchoolEnrollment.student_id == record.student_id,
        models.SchoolClass.school_id == record.school_id
    ))
    target = db.get(models.SchoolClass, data.target_class_id)
    if not source or not target or target.school_id != record.school_id:
        raise HTTPException(404, "Current enrolment or target class in this school not found")
    if source.class_id == target.id:
        raise HTTPException(409, "Student is already in the selected class")
    previous_class_id = source.class_id
    source.class_id = target.id
    db.add(models.StudentClassTransfer(
        admission_record_id=record.id,
        from_class_id=previous_class_id,
        to_class_id=target.id,
        reason=data.reason.strip(),
        changed_by=admin.id
    ))
    db.add(models.StudentAdmissionEvent(
        admission_record_id=record.id, event_type="class_transfer",
        from_class_id=previous_class_id, to_class_id=target.id,
        reason=data.reason.strip(), changed_by=admin.id
    ))
    db.commit()
    return {"admission_record_id": record.id, "from_class_id": previous_class_id,
            "to_class_id": target.id, "status": "transferred"}




class SchoolAdmissionCreate(BaseModel):
    class_id: int
    student_id: int
    admission_number: str = Field(min_length=1, max_length=40)
    guardian_name: str = Field(default="", max_length=160)
    guardian_phone: str = Field(default="", max_length=32)
    admission_date: date | None = None
    notes: str = Field(default="", max_length=2000)


@router.post("/api/admin/schools/{school_id}/admissions", status_code=201)
def admit_student_to_school(
    school_id: int, data: SchoolAdmissionCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    school_class = db.get(models.SchoolClass, data.class_id)
    student = db.get(models.User, data.student_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    if not school_class or school_class.school_id != school_id:
        raise HTTPException(404, "Class not found in this school")
    if not student or student.role != "student" or not student.is_active:
        raise HTTPException(404, "Active student account not found")
    duplicate = db.scalar(select(models.StudentAdmissionRecord).where(
        models.StudentAdmissionRecord.school_id == school_id,
        (models.StudentAdmissionRecord.student_id == student.id) |
        (func.lower(models.StudentAdmissionRecord.admission_number) == data.admission_number.strip().lower())
    ))
    if duplicate:
        raise HTTPException(409, "This learner is already admitted or the admission number is in use")
    enrollment = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == data.class_id,
        models.SchoolEnrollment.student_id == student.id
    ))
    if not enrollment:
        enrollment = models.SchoolEnrollment(class_id=data.class_id, student_id=student.id)
        db.add(enrollment)
        db.flush()
    record = models.StudentAdmissionRecord(
        school_id=school_id, student_id=student.id,
        admission_number=data.admission_number.strip(),
        guardian_name=data.guardian_name.strip(),
        guardian_phone=data.guardian_phone.strip(),
        admission_date=data.admission_date or date.today(),
        notes=data.notes.strip(), created_by=admin.id
    )
    db.add(record)
    db.flush()
    db.add(models.StudentAdmissionEvent(
        admission_record_id=record.id, event_type="admitted",
        new_status="active", reason="Initial admission record created",
        changed_by=admin.id
    ))
    db.commit()
    db.refresh(record)
    return admission_record_data(record, student, data.class_id)


@router.get("/api/admin/schools/{school_id}/student-accounts/lookup")
def lookup_school_student_account(school_id: int, email: str, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    school = db.get(models.School, school_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    student = db.scalar(select(models.User).where(
        func.lower(models.User.email) == email.strip().lower(),
        models.User.role == "student", models.User.is_active.is_(True)))
    if not student:
        raise HTTPException(404, "No active student account matches that email. Ask the learner to register first.")
    existing = db.scalar(select(models.StudentAdmissionRecord.id).where(
        models.StudentAdmissionRecord.school_id == school_id,
        models.StudentAdmissionRecord.student_id == student.id,
        models.StudentAdmissionRecord.status == "active"))
    if existing:
        raise HTTPException(409, "This learner is already admitted to your school")
    return {"id":student.id,"full_name":student.full_name,"email":student.email,"phone":student.phone}


@router.get("/api/admin/schools/{school_id}/students")
def school_student_register(
    school_id: int,
    search: str | None = None,
    status: str | None = None,
    class_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    query = select(models.StudentAdmissionRecord, models.User).join(
        models.User, models.User.id == models.StudentAdmissionRecord.student_id
    ).where(models.StudentAdmissionRecord.school_id == school_id)
    if status:
        if status not in {"active", "withdrawn", "graduated", "transferred"}:
            raise HTTPException(400, "Invalid admission status filter")
        query = query.where(models.StudentAdmissionRecord.status == status)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            models.User.full_name.ilike(term) |
            models.User.email.ilike(term) |
            models.StudentAdmissionRecord.admission_number.ilike(term)
        )
    if class_id is not None:
        school_class = db.get(models.SchoolClass, class_id)
        if not school_class or school_class.school_id != school_id:
            raise HTTPException(404, "Class not found in this school")
        query = query.where(models.StudentAdmissionRecord.student_id.in_(
            select(models.SchoolEnrollment.student_id).where(models.SchoolEnrollment.class_id == class_id)
        ))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(
        models.StudentAdmissionRecord.admission_date.desc(),
        models.User.full_name
    ).offset(offset).limit(limit)).all()
    result = []
    for record, student in rows:
        enrollment = db.scalar(select(models.SchoolEnrollment).join(
            models.SchoolClass, models.SchoolClass.id == models.SchoolEnrollment.class_id
        ).where(
            models.SchoolEnrollment.student_id == student.id,
            models.SchoolClass.school_id == school_id
        ).order_by(models.SchoolClass.academic_year.desc()))
        current_class = db.get(models.SchoolClass, enrollment.class_id) if enrollment else None
        item = admission_record_data(record, student, enrollment.class_id if enrollment else None)
        item["class_name"] = current_class.name if current_class else ""
        item["stream"] = current_class.stream if current_class else ""
        result.append(item)
    return {"total": total, "students": result, "limit": limit, "offset": offset}



class BulkStudentProfileUpdate(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=100)
    updates: dict[str, str] = Field(min_length=1, max_length=8)


@router.get("/api/admin/schools/{school_id}/students/export")
def export_school_student_register(
    school_id: int, status: str | None = None,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    query = select(models.StudentAdmissionRecord, models.User).join(
        models.User, models.User.id == models.StudentAdmissionRecord.student_id
    ).where(models.StudentAdmissionRecord.school_id == school_id)
    if status:
        if status not in {"active", "withdrawn", "graduated", "transferred"}:
            raise HTTPException(400, "Invalid admission status filter")
        query = query.where(models.StudentAdmissionRecord.status == status)
    rows = db.execute(query.order_by(models.User.full_name).limit(5000)).all()
    output = []
    for record, student in rows:
        profile = db.scalar(select(models.StudentProfile).where(models.StudentProfile.student_id == student.id))
        enrollment = db.scalar(select(models.SchoolEnrollment).join(
            models.SchoolClass, models.SchoolClass.id == models.SchoolEnrollment.class_id
        ).where(models.SchoolEnrollment.student_id == student.id, models.SchoolClass.school_id == school_id)
        .order_by(models.SchoolClass.academic_year.desc()))
        current_class = db.get(models.SchoolClass, enrollment.class_id) if enrollment else None
        output.append({
            "student_id": student.id, "student_name": student.full_name, "email": student.email,
            "admission_number": record.admission_number, "admission_date": record.admission_date,
            "status": record.status, "class_name": current_class.name if current_class else "",
            "stream": current_class.stream if current_class else "",
            "date_of_birth": profile.date_of_birth if profile else None,
            "gender": profile.gender if profile else "",
            "national_student_number": profile.national_student_number if profile else "",
            "birth_certificate_number": profile.birth_certificate_number if profile else "",
            "county_of_origin": profile.county_of_origin if profile else "",
            "home_address": profile.home_address if profile else "",
            "emergency_contact_name": profile.emergency_contact_name if profile else "",
            "emergency_contact_phone": profile.emergency_contact_phone if profile else ""
        })
    return {"school": school.name, "total": len(output), "students": output, "truncated": len(output) == 5000}


@router.post("/api/admin/schools/{school_id}/students/bulk-profile-update")
def bulk_update_school_student_profiles(
    school_id: int, data: BulkStudentProfileUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    if len(set(data.student_ids)) != len(data.student_ids):
        raise HTTPException(422, "Student IDs must be unique")
    allowed = {"county_of_origin", "home_address", "emergency_contact_name", "emergency_contact_phone"}
    if not data.updates or set(data.updates) - allowed:
        raise HTTPException(422, "Bulk updates may only change county, home address and emergency contact fields")
    limits = {"county_of_origin": 100, "home_address": 300, "emergency_contact_name": 160, "emergency_contact_phone": 32}
    updates = {key: value.strip() for key, value in data.updates.items()}
    if any(len(value) > limits[key] for key, value in updates.items()):
        raise HTTPException(422, "One or more profile fields exceed their allowed length")
    admitted = set(db.scalars(select(models.StudentAdmissionRecord.student_id).where(
        models.StudentAdmissionRecord.school_id == school_id,
        models.StudentAdmissionRecord.student_id.in_(data.student_ids))).all())
    enrolled = set(db.scalars(select(models.SchoolEnrollment.student_id).join(
        models.SchoolClass, models.SchoolClass.id == models.SchoolEnrollment.class_id
    ).where(models.SchoolClass.school_id == school_id,
            models.SchoolEnrollment.student_id.in_(data.student_ids))).all())
    if len(admitted | enrolled) != len(data.student_ids):
        raise HTTPException(422, "Every selected learner must belong to this school")
    for student_id in data.student_ids:
        profile = db.scalar(select(models.StudentProfile).where(models.StudentProfile.student_id == student_id))
        if not profile:
            profile = models.StudentProfile(student_id=student_id, updated_by=admin.id)
            db.add(profile)
            db.flush()
        for key, value in updates.items():
            previous = getattr(profile, key)
            if previous != value:
                db.add(models.StudentProfileChange(student_id=student_id, field_name=key,
                    old_value=str(previous or ""), new_value=value, changed_by=admin.id))
                setattr(profile, key, value)
        profile.updated_by = admin.id
    db.commit()
    return {"updated": len(data.student_ids), "student_ids": data.student_ids}


@router.get("/api/admin/schools/{school_id}/students/duplicates")
def school_student_duplicates(
    school_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    student_ids = db.scalars(select(models.SchoolEnrollment.student_id).join(
        models.SchoolClass, models.SchoolClass.id == models.SchoolEnrollment.class_id
    ).where(models.SchoolClass.school_id == school_id).distinct()).all()
    profiles = db.scalars(select(models.StudentProfile).where(
        models.StudentProfile.student_id.in_(student_ids)
    )).all() if student_ids else []
    groups = {}
    for profile in profiles:
        for field in ("national_student_number", "birth_certificate_number"):
            value = (getattr(profile, field) or "").strip().lower()
            if value:
                groups.setdefault((field, value), set()).add(profile.student_id)
    duplicates = []
    for (field, value), ids in groups.items():
        if len(ids) > 1:
            learners = db.scalars(select(models.User).where(models.User.id.in_(ids))).all()
            duplicates.append({
                "match_field": field, "match_value": value,
                "learners": [{"id": item.id, "full_name": item.full_name, "email": item.email} for item in learners]
            })
    return {"groups": duplicates, "total_groups": len(duplicates)}


@router.get("/api/admin/schools/{school_id}/student-movements")
def school_student_movements(
    school_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    rows = db.execute(
        select(models.StudentAdmissionEvent, models.StudentAdmissionRecord, models.User)
        .join(models.StudentAdmissionRecord, models.StudentAdmissionRecord.id == models.StudentAdmissionEvent.admission_record_id)
        .join(models.User, models.User.id == models.StudentAdmissionRecord.student_id)
        .where(models.StudentAdmissionRecord.school_id == school_id)
        .order_by(models.StudentAdmissionEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [{
        "id": event.id, "student_id": student.id, "student_name": student.full_name,
        "admission_number": record.admission_number, "event_type": event.event_type,
        "previous_status": event.previous_status, "new_status": event.new_status,
        "from_class": (db.get(models.SchoolClass, event.from_class_id).name if event.from_class_id and db.get(models.SchoolClass, event.from_class_id) else ""),
        "to_class": (db.get(models.SchoolClass, event.to_class_id).name if event.to_class_id and db.get(models.SchoolClass, event.to_class_id) else ""),
        "reason": event.reason, "created_at": event.created_at
    } for event, record, student in rows]


class StudentProfileUpdate(BaseModel):
    date_of_birth: date | None = None
    gender: str = Field(default="", max_length=24)
    national_student_number: str = Field(default="", max_length=60)
    birth_certificate_number: str = Field(default="", max_length=60)
    county_of_origin: str = Field(default="", max_length=100)
    home_address: str = Field(default="", max_length=300)
    medical_or_access_notes: str = Field(default="", max_length=3000)
    emergency_contact_name: str = Field(default="", max_length=160)
    emergency_contact_phone: str = Field(default="", max_length=32)


class PreviousSchoolCreate(BaseModel):
    school_name: str = Field(min_length=2, max_length=200)
    county: str = Field(default="", max_length=100)
    last_class: str = Field(default="", max_length=80)
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)
    leaving_reason: str = Field(default="", max_length=300)


def learner_profile_payload(db: Session, student: models.User):
    profile = db.scalar(select(models.StudentProfile).where(models.StudentProfile.student_id == student.id))
    admission = db.scalar(select(models.StudentAdmissionRecord).where(
        models.StudentAdmissionRecord.student_id == student.id
    ).order_by(models.StudentAdmissionRecord.id.desc()))
    links = db.execute(
        select(models.ParentStudentLink, models.User)
        .join(models.User, models.User.id == models.ParentStudentLink.parent_id)
        .where(models.ParentStudentLink.student_id == student.id)
        .order_by(models.User.full_name)
    ).all()
    previous = db.scalars(select(models.StudentPreviousSchool).where(
        models.StudentPreviousSchool.student_id == student.id
    ).order_by(models.StudentPreviousSchool.end_year.desc(), models.StudentPreviousSchool.id.desc())).all()
    transfers = db.scalars(select(models.StudentClassTransfer).join(
        models.StudentAdmissionRecord,
        models.StudentAdmissionRecord.id == models.StudentClassTransfer.admission_record_id
    ).where(models.StudentAdmissionRecord.student_id == student.id)
      .order_by(models.StudentClassTransfer.changed_at)).all()
    current = db.execute(select(models.SchoolClass, models.SchoolEnrollment)
        .join(models.SchoolEnrollment, models.SchoolEnrollment.class_id == models.SchoolClass.id)
        .where(models.SchoolEnrollment.student_id == student.id)
        .order_by(models.SchoolClass.academic_year.desc())).first()
    class_history = [{
        "from_class_id": item.from_class_id,
        "from_class": (db.get(models.SchoolClass, item.from_class_id).name if db.get(models.SchoolClass, item.from_class_id) else "Previous class"),
        "to_class_id": item.to_class_id,
        "to_class": (db.get(models.SchoolClass, item.to_class_id).name if db.get(models.SchoolClass, item.to_class_id) else "New class"),
        "reason": item.reason,
        "changed_at": item.changed_at,
    } for item in transfers]
    return {
        "student": user_data(student),
        "profile": ({
            "date_of_birth": profile.date_of_birth,
            "gender": profile.gender,
            "national_student_number": profile.national_student_number,
            "birth_certificate_number": profile.birth_certificate_number,
            "county_of_origin": profile.county_of_origin,
            "home_address": profile.home_address,
            "medical_or_access_notes": profile.medical_or_access_notes,
            "emergency_contact_name": profile.emergency_contact_name,
            "emergency_contact_phone": profile.emergency_contact_phone,
            "updated_at": profile.updated_at,
        } if profile else {}),
        "admission": (admission_record_data(admission, student) if admission else None),
        "current_class": ({
            "id": current[0].id, "name": current[0].name, "stream": current[0].stream,
            "academic_year": current[0].academic_year
        } if current else None),
        "guardians": [{
            "id": parent.id, "full_name": parent.full_name, "email": parent.email, "phone": parent.phone
        } for link, parent in links],
        "previous_schools": [{
            "id": item.id, "school_name": item.school_name, "county": item.county,
            "last_class": item.last_class, "start_year": item.start_year,
            "end_year": item.end_year, "leaving_reason": item.leaving_reason
        } for item in previous],
        "class_history": class_history,
    }


def profile_access(db: Session, student_id: int, viewer: models.User):
    student = db.get(models.User, student_id)
    if not student or student.role != "student":
        raise HTTPException(404, "Student not found")
    if viewer.role == "parent":
        linked = db.scalar(select(models.ParentStudentLink).where(
            models.ParentStudentLink.parent_id == viewer.id,
            models.ParentStudentLink.student_id == student_id
        ))
        if not linked:
            raise HTTPException(404, "Learner not found")
    elif viewer.role == "student" and viewer.id != student_id:
        raise HTTPException(404, "Learner not found")
    elif viewer.role not in {"administrator", "parent", "student"}:
        raise HTTPException(403, "Insufficient permissions")
    return student


@router.get("/api/admin/students/{student_id}/profile")
def admin_student_profile(student_id: int, db: Session = Depends(get_db),
                          admin: models.User = Depends(require_roles("administrator"))):
    student = profile_access(db, student_id, admin)
    return learner_profile_payload(db, student)


@router.put("/api/admin/students/{student_id}/profile")
def update_admin_student_profile(student_id: int, data: StudentProfileUpdate,
                                 db: Session = Depends(get_db),
                                 admin: models.User = Depends(require_roles("administrator"))):
    student = profile_access(db, student_id, admin)
    profile = db.scalar(select(models.StudentProfile).where(models.StudentProfile.student_id == student_id))
    if not profile:
        profile = models.StudentProfile(student_id=student_id, updated_by=admin.id)
        db.add(profile)
        db.flush()
    for key, value in data.model_dump().items():
        normalized = value.strip() if isinstance(value, str) else value
        previous = getattr(profile, key)
        if previous != normalized:
            db.add(models.StudentProfileChange(
                student_id=student_id, field_name=key,
                old_value=previous.isoformat() if hasattr(previous, "isoformat") else str(previous or ""),
                new_value=normalized.isoformat() if hasattr(normalized, "isoformat") else str(normalized or ""),
                changed_by=admin.id
            ))
            setattr(profile, key, normalized)
    profile.updated_by = admin.id
    db.commit()
    return learner_profile_payload(db, student)


@router.post("/api/admin/students/{student_id}/previous-schools", status_code=201)
def add_previous_school(student_id: int, data: PreviousSchoolCreate,
                        db: Session = Depends(get_db),
                        admin: models.User = Depends(require_roles("administrator"))):
    student = profile_access(db, student_id, admin)
    if data.start_year and data.end_year and data.end_year < data.start_year:
        raise HTTPException(422, "End year cannot be earlier than start year")
    record = models.StudentPreviousSchool(student_id=student_id, created_by=admin.id,
        **{key: value.strip() if isinstance(value, str) else value for key, value in data.model_dump().items()})
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, "school_name": record.school_name, "county": record.county,
        "last_class": record.last_class, "start_year": record.start_year,
        "end_year": record.end_year, "leaving_reason": record.leaving_reason}


@router.delete("/api/admin/students/{student_id}/previous-schools/{record_id}")
def delete_previous_school(student_id: int, record_id: int,
                           db: Session = Depends(get_db),
                           admin: models.User = Depends(require_roles("administrator"))):
    profile_access(db, student_id, admin)
    record = db.scalar(select(models.StudentPreviousSchool).where(
        models.StudentPreviousSchool.id == record_id,
        models.StudentPreviousSchool.student_id == student_id
    ))
    if not record:
        raise HTTPException(404, "Previous school record not found")
    db.delete(record)
    db.commit()
    return {"deleted": True}


@router.get("/api/student/profile")
def own_student_profile(db: Session = Depends(get_db),
                        student: models.User = Depends(require_roles("student"))):
    return learner_profile_payload(db, student)


@router.get("/api/parent/students/{student_id}/profile")
def parent_student_profile(student_id: int, db: Session = Depends(get_db),
                           parent: models.User = Depends(require_roles("parent"))):
    student = profile_access(db, student_id, parent)
    return learner_profile_payload(db, student)


@router.get("/api/admin/admissions/{record_id}/transfers")
def student_transfer_history(
    record_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    record = db.get(models.StudentAdmissionRecord, record_id)
    if not record:
        raise HTTPException(404, "Admission record not found")
    transfers = db.scalars(select(models.StudentClassTransfer).where(
        models.StudentClassTransfer.admission_record_id == record_id
    ).order_by(models.StudentClassTransfer.changed_at.desc())).all()
    return [{
        "id": item.id,
        "from_class_id": item.from_class_id,
        "to_class_id": item.to_class_id,
        "reason": item.reason,
        "changed_by": item.changed_by,
        "changed_at": item.changed_at
    } for item in transfers]


class AttendanceRecordCreate(BaseModel):
    student_id: int
    attendance_date: date
    status: str = Field(pattern="^(present|absent|late|excused)$")
    note: str = Field(default="", max_length=500)


@router.post("/api/classes/{class_id}/attendance", status_code=201)
def record_class_attendance(
    class_id: int,
    data: AttendanceRecordCreate,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_roles("teacher", "administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")

    if actor.role == "teacher":
        assigned = db.scalar(select(models.TeacherClassAssignment).where(
            models.TeacherClassAssignment.class_id == class_id,
            models.TeacherClassAssignment.teacher_id == actor.id
        ))
        if not assigned:
            raise HTTPException(403, "You are not assigned to this class")

    enrollment = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == data.student_id
    ))
    if not enrollment:
        raise HTTPException(404, "Student is not enrolled in this class")

    existing = db.scalar(select(models.AttendanceRecord).where(
        models.AttendanceRecord.class_id == class_id,
        models.AttendanceRecord.student_id == data.student_id,
        models.AttendanceRecord.attendance_date == data.attendance_date
    ))
    if existing:
        raise HTTPException(409, "Attendance has already been recorded for this student and date")

    record = models.AttendanceRecord(
        class_id=class_id, student_id=data.student_id,
        attendance_date=data.attendance_date, status=data.status,
        note=data.note.strip(), recorded_by=actor.id
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, "class_id": class_id, "student_id": data.student_id,
            "attendance_date": record.attendance_date, "status": record.status,
            "note": record.note}


@router.get("/api/classes/{class_id}/attendance")
def list_class_attendance(
    class_id: int,
    attendance_date: date,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_roles("teacher", "administrator"))
):
    if not db.get(models.SchoolClass, class_id):
        raise HTTPException(404, "Class not found")
    if actor.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == actor.id
    )):
        raise HTTPException(403, "You are not assigned to this class")

    rows = db.execute(
        select(models.AttendanceRecord, models.User)
        .join(models.User, models.User.id == models.AttendanceRecord.student_id)
        .where(models.AttendanceRecord.class_id == class_id,
               models.AttendanceRecord.attendance_date == attendance_date)
        .order_by(models.User.full_name)
    ).all()
    return [
        {"id": record.id, "student_id": record.student_id,
         "student_name": student.full_name, "attendance_date": record.attendance_date,
         "status": record.status, "note": record.note}
        for record, student in rows
    ]



class AttendanceCorrection(BaseModel):
    status: str = Field(pattern="^(present|absent|late|excused)$")
    note: str = Field(default="", max_length=500)
    reason: str = Field(min_length=5, max_length=500)


def attendance_record_access(class_id, actor, db):
    if not db.get(models.SchoolClass, class_id):
        raise HTTPException(404, "Class not found")
    if actor.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == actor.id
    )):
        raise HTTPException(403, "You are not assigned to this class")


@router.patch("/api/classes/{class_id}/attendance/{record_id}/corrections")
def correct_class_attendance(
    class_id: int,
    record_id: int,
    data: AttendanceCorrection,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_roles("teacher", "administrator"))
):
    attendance_record_access(class_id, actor, db)
    record = db.get(models.AttendanceRecord, record_id)
    if not record or record.class_id != class_id:
        raise HTTPException(404, "Attendance record not found")
    if record.status == data.status and record.note == data.note.strip():
        raise HTTPException(409, "No attendance changes were made")
    change = models.AttendanceRecordChange(
        attendance_record_id=record.id,
        old_status=record.status,
        new_status=data.status,
        old_note=record.note,
        new_note=data.note.strip(),
        reason=data.reason.strip(),
        changed_by=actor.id
    )
    db.add(change)
    record.status = data.status
    record.note = data.note.strip()
    db.commit()
    db.refresh(change)
    return {"id": record.id, "status": record.status, "note": record.note,
            "correction_id": change.id, "changed_at": change.changed_at}


@router.get("/api/classes/{class_id}/attendance/{record_id}/history")
def class_attendance_history(
    class_id: int,
    record_id: int,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_roles("teacher", "administrator"))
):
    attendance_record_access(class_id, actor, db)
    record = db.get(models.AttendanceRecord, record_id)
    if not record or record.class_id != class_id:
        raise HTTPException(404, "Attendance record not found")
    rows = db.scalars(select(models.AttendanceRecordChange).where(
        models.AttendanceRecordChange.attendance_record_id == record_id
    ).order_by(models.AttendanceRecordChange.changed_at.desc())).all()
    return [{
        "id": row.id, "old_status": row.old_status, "new_status": row.new_status,
        "old_note": row.old_note, "new_note": row.new_note, "reason": row.reason,
        "changed_by": db.get(models.User, row.changed_by).full_name,
        "changed_at": row.changed_at
    } for row in rows]


@router.get("/api/parent/students/{student_id}/attendance")
def parent_student_attendance(
    student_id: int,
    db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    link = db.scalar(select(models.ParentStudentLink).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id
    ))
    if not link:
        raise HTTPException(404, "Linked student not found")

    rows = db.execute(
        select(models.AttendanceRecord, models.SchoolClass, models.School)
        .join(models.SchoolClass, models.SchoolClass.id == models.AttendanceRecord.class_id)
        .join(models.School, models.School.id == models.SchoolClass.school_id)
        .where(models.AttendanceRecord.student_id == student_id)
        .order_by(models.AttendanceRecord.attendance_date.desc())
        .limit(60)
    ).all()
    return [
        {"attendance_date": record.attendance_date, "status": record.status,
         "note": record.note, "class_name": school_class.name,
         "stream": school_class.stream, "school_name": school.name}
        for record, school_class, school in rows
    ]



@router.get("/api/teacher/classes")
def teacher_school_classes(
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))
):
    query = (
        select(models.SchoolClass, models.School)
        .join(models.School, models.School.id == models.SchoolClass.school_id)
        .order_by(models.School.name, models.SchoolClass.name, models.SchoolClass.stream)
    )
    if teacher.role == "teacher":
        query = query.join(
            models.TeacherClassAssignment,
            models.TeacherClassAssignment.class_id == models.SchoolClass.id
        ).where(models.TeacherClassAssignment.teacher_id == teacher.id)
    rows = db.execute(query).all()
    return [
        {"id": school_class.id, "school_id": school.id, "school_name": school.name,
         "name": school_class.name, "stream": school_class.stream,
         "level": school_class.level, "academic_year": school_class.academic_year,
         "students": db.scalar(select(func.count()).select_from(models.SchoolEnrollment)
                               .where(models.SchoolEnrollment.class_id == school_class.id)) or 0}
        for school_class, school in rows
    ]


@router.get("/api/classes/{class_id}/students")
def list_class_students(
    class_id: int,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_roles("teacher", "administrator"))
):
    if not db.get(models.SchoolClass, class_id):
        raise HTTPException(404, "Class not found")
    if actor.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == actor.id
    )):
        raise HTTPException(403, "You are not assigned to this class")
    rows = db.execute(
        select(models.User.id, models.User.full_name, models.User.email)
        .join(models.SchoolEnrollment, models.SchoolEnrollment.student_id == models.User.id)
        .where(models.SchoolEnrollment.class_id == class_id,
               models.User.role == "student", models.User.is_active.is_(True))
        .order_by(models.User.full_name)
    ).all()
    return [{"id": row.id, "full_name": row.full_name, "email": row.email} for row in rows]



@router.get("/api/parent/students")
def parent_linked_students(
    db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    rows = db.execute(
        select(models.User, models.ParentStudentLink)
        .join(models.ParentStudentLink, models.ParentStudentLink.student_id == models.User.id)
        .where(models.ParentStudentLink.parent_id == parent.id,
               models.User.role == "student", models.User.is_active.is_(True))
        .order_by(models.User.full_name)
    ).all()
    return [
        {"id": student.id, "full_name": student.full_name, "email": student.email}
        for student, _link in rows
    ]


class SchoolExamCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    exam_type: str = Field(default="internal", pattern="^(internal|midterm|endterm|mock|national)$")
    start_date: date
    end_date: date


class ExamPaperCreate(BaseModel):
    subject: str = Field(min_length=2, max_length=120)
    paper_name: str = Field(default="Paper 1", min_length=1, max_length=120)
    exam_date: date
    start_time: str = Field(pattern="^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    end_time: str = Field(pattern="^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    venue: str = Field(default="", max_length=120)
    max_marks: int = Field(default=100, ge=1, le=1000)
    teacher_id: int


class ExamMarkUpdate(BaseModel):
    score: float = Field(ge=0)
    teacher_comment: str = Field(default="", max_length=1000)


def exam_access(class_id, actor, db):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if actor.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == actor.id
    )):
        raise HTTPException(403, "You are not assigned to this class")
    return school_class


def exam_data(exam):
    return {"id": exam.id, "class_id": exam.class_id, "title": exam.title,
            "exam_type": exam.exam_type, "academic_year": exam.academic_year,
            "start_date": exam.start_date, "end_date": exam.end_date,
            "status": exam.status}


def exam_paper_data(paper, teacher=None):
    return {"id": paper.id, "exam_id": paper.exam_id, "subject": paper.subject,
            "paper_name": paper.paper_name, "exam_date": paper.exam_date,
            "start_time": paper.start_time, "end_time": paper.end_time,
            "venue": paper.venue, "max_marks": paper.max_marks,
            "teacher_id": paper.teacher_id, "teacher_name": teacher.full_name if teacher else None,
            "status": paper.status}


@router.post("/api/admin/classes/{class_id}/exams", status_code=201)
def create_school_exam(class_id: int, data: SchoolExamCreate,
                       db: Session = Depends(get_db),
                       admin: models.User = Depends(require_roles("administrator"))):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if data.start_date > data.end_date:
        raise HTTPException(422, "Exam start date must be on or before end date")
    title = data.title.strip()
    if db.scalar(select(models.SchoolExam.id).where(
        models.SchoolExam.class_id == class_id,
        models.SchoolExam.title == title,
        models.SchoolExam.academic_year == school_class.academic_year
    )):
        raise HTTPException(409, "An exam with this title already exists for the class and year")
    exam = models.SchoolExam(class_id=class_id, title=title, exam_type=data.exam_type,
        academic_year=school_class.academic_year, start_date=data.start_date,
        end_date=data.end_date, created_by=admin.id)
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam_data(exam)


@router.get("/api/classes/{class_id}/exams")
def list_school_exams(class_id: int, db: Session = Depends(get_db),
                      actor: models.User = Depends(require_roles("teacher", "administrator"))):
    exam_access(class_id, actor, db)
    exams = db.scalars(select(models.SchoolExam).where(
        models.SchoolExam.class_id == class_id
    ).order_by(models.SchoolExam.start_date.desc(), models.SchoolExam.id.desc())).all()
    return [exam_data(item) for item in exams]


@router.post("/api/exams/{exam_id}/papers", status_code=201)
def create_exam_paper(exam_id: int, data: ExamPaperCreate, db: Session = Depends(get_db),
                      actor: models.User = Depends(require_roles("teacher", "administrator"))):
    exam = db.get(models.SchoolExam, exam_id)
    if not exam:
        raise HTTPException(404, "Exam not found")
    exam_access(exam.class_id, actor, db)
    if exam.status != "draft":
        raise HTTPException(409, "Exam schedule is locked after publication")
    if not (exam.start_date <= data.exam_date <= exam.end_date):
        raise HTTPException(422, "Paper date must fall within the exam date range")
    if data.start_time >= data.end_time:
        raise HTTPException(422, "Paper end time must be after start time")
    assignment = db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == exam.class_id,
        models.TeacherClassAssignment.teacher_id == data.teacher_id,
        models.TeacherClassAssignment.subject == data.subject.strip()
    ))
    if not assignment:
        raise HTTPException(422, "Selected teacher is not assigned to this subject in the class")
    if actor.role == "teacher" and data.teacher_id != actor.id:
        raise HTTPException(403, "Teachers can only schedule papers assigned to themselves")
    same_day = db.execute(select(models.ExamPaper, models.SchoolExam).join(
        models.SchoolExam, models.SchoolExam.id == models.ExamPaper.exam_id
    ).where(models.SchoolExam.class_id == exam.class_id,
            models.ExamPaper.exam_date == data.exam_date)).all()
    for existing, _other_exam in same_day:
        if data.start_time < existing.end_time and data.end_time > existing.start_time:
            raise HTTPException(409, "This paper overlaps another scheduled paper for the class")
    paper = models.ExamPaper(exam_id=exam_id, subject=data.subject.strip(),
        paper_name=data.paper_name.strip(), exam_date=data.exam_date,
        start_time=data.start_time, end_time=data.end_time, venue=data.venue.strip(),
        max_marks=data.max_marks, teacher_id=data.teacher_id)
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return exam_paper_data(paper, db.get(models.User, paper.teacher_id))


@router.get("/api/exams/{exam_id}/papers")
def list_exam_papers(exam_id: int, db: Session = Depends(get_db),
                     actor: models.User = Depends(require_roles("teacher", "administrator"))):
    exam = db.get(models.SchoolExam, exam_id)
    if not exam:
        raise HTTPException(404, "Exam not found")
    exam_access(exam.class_id, actor, db)
    rows = db.execute(select(models.ExamPaper, models.User).join(
        models.User, models.User.id == models.ExamPaper.teacher_id
    ).where(models.ExamPaper.exam_id == exam_id).order_by(
        models.ExamPaper.exam_date, models.ExamPaper.start_time)).all()
    return [exam_paper_data(paper, teacher) for paper, teacher in rows]


@router.get("/api/exam-papers/{paper_id}/marks")
def list_exam_paper_marks(paper_id: int, db: Session = Depends(get_db),
                          actor: models.User = Depends(require_roles("teacher", "administrator"))):
    paper = db.get(models.ExamPaper, paper_id)
    if not paper:
        raise HTTPException(404, "Exam paper not found")
    exam = db.get(models.SchoolExam, paper.exam_id)
    exam_access(exam.class_id, actor, db)
    if actor.role == "teacher" and paper.teacher_id != actor.id:
        raise HTTPException(403, "Only the assigned subject teacher can view this mark sheet")
    rows = db.execute(select(models.User, models.ExamMark).join(
        models.SchoolEnrollment, models.SchoolEnrollment.student_id == models.User.id
    ).outerjoin(models.ExamMark, (models.ExamMark.student_id == models.User.id) &
                (models.ExamMark.paper_id == paper_id))
      .where(models.SchoolEnrollment.class_id == exam.class_id,
             models.User.role == "student", models.User.is_active.is_(True))
      .order_by(models.User.full_name)).all()
    return [{"student_id":student.id,"student_name":student.full_name,
             "score":mark.score if mark else None,
             "teacher_comment":mark.teacher_comment if mark else ""}
            for student,mark in rows]


@router.post("/api/exam-papers/{paper_id}/marks/{student_id}")
def save_exam_mark(paper_id: int, student_id: int, data: ExamMarkUpdate,
                   db: Session = Depends(get_db),
                   actor: models.User = Depends(require_roles("teacher", "administrator"))):
    paper = db.get(models.ExamPaper, paper_id)
    if not paper:
        raise HTTPException(404, "Exam paper not found")
    exam = db.get(models.SchoolExam, paper.exam_id)
    exam_access(exam.class_id, actor, db)
    if paper.status != "draft" or exam.status != "draft":
        raise HTTPException(409, "Marks are locked after submission or exam publication")
    if actor.role == "teacher" and paper.teacher_id != actor.id:
        raise HTTPException(403, "Only the assigned subject teacher can enter these marks")
    if data.score > paper.max_marks:
        raise HTTPException(422, "Score cannot exceed the paper maximum marks")
    if not db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == exam.class_id,
        models.SchoolEnrollment.student_id == student_id
    )):
        raise HTTPException(404, "Student is not enrolled in this class")
    mark = db.scalar(select(models.ExamMark).where(
        models.ExamMark.paper_id == paper_id, models.ExamMark.student_id == student_id
    ))
    if not mark:
        mark = models.ExamMark(paper_id=paper_id, student_id=student_id,
            score=data.score, teacher_comment=data.teacher_comment.strip(), entered_by=actor.id)
        db.add(mark)
    else:
        mark.score = data.score
        mark.teacher_comment = data.teacher_comment.strip()
        mark.entered_by = actor.id
    db.commit()
    db.refresh(mark)
    return {"id": mark.id, "paper_id": paper_id, "student_id": student_id,
            "score": mark.score, "max_marks": paper.max_marks}


@router.post("/api/exam-papers/{paper_id}/submit")
def submit_exam_paper_marks(paper_id: int, db: Session = Depends(get_db),
                            actor: models.User = Depends(require_roles("teacher", "administrator"))):
    paper = db.get(models.ExamPaper, paper_id)
    if not paper:
        raise HTTPException(404, "Exam paper not found")
    exam = db.get(models.SchoolExam, paper.exam_id)
    exam_access(exam.class_id, actor, db)
    if actor.role == "teacher" and paper.teacher_id != actor.id:
        raise HTTPException(403, "Only the assigned subject teacher can submit marks")
    if paper.status != "draft":
        raise HTTPException(409, "Paper marks have already been submitted")
    enrolled = db.scalar(select(func.count()).select_from(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == exam.class_id
    )) or 0
    entered = db.scalar(select(func.count()).select_from(models.ExamMark).where(
        models.ExamMark.paper_id == paper_id
    )) or 0
    if entered != enrolled:
        raise HTTPException(409, f"Enter marks for all {enrolled} enrolled learners before submission")
    paper.status = "submitted"
    db.commit()
    return {"paper_id": paper_id, "status": paper.status, "marks_count": entered}


@router.patch("/api/admin/exam-papers/{paper_id}/approve")
def approve_exam_paper(paper_id: int, db: Session = Depends(get_db),
                       admin: models.User = Depends(require_roles("administrator"))):
    paper = db.get(models.ExamPaper, paper_id)
    if not paper:
        raise HTTPException(404, "Exam paper not found")
    if paper.status != "submitted":
        raise HTTPException(409, "Only submitted paper marks can be approved")
    paper.status = "approved"
    paper.approved_by = admin.id
    paper.approved_at = datetime.now(timezone.utc)
    db.commit()
    return {"paper_id": paper_id, "status": paper.status,
            "approved_by": admin.id, "approved_at": paper.approved_at}


@router.patch("/api/admin/exams/{exam_id}/publish")
def publish_school_exam(exam_id: int, db: Session = Depends(get_db),
                        admin: models.User = Depends(require_roles("administrator"))):
    exam = db.get(models.SchoolExam, exam_id)
    if not exam:
        raise HTTPException(404, "Exam not found")
    papers = db.scalars(select(models.ExamPaper).where(models.ExamPaper.exam_id == exam_id)).all()
    if not papers or any(paper.status != "approved" for paper in papers):
        raise HTTPException(409, "All exam papers must have approved marks before results can be published")
    exam.status = "published"
    db.commit()
    return exam_data(exam)


@router.get("/api/classes/{class_id}/exams/{exam_id}/results")
def school_exam_results(class_id: int, exam_id: int, db: Session = Depends(get_db),
                        actor: models.User = Depends(require_roles("teacher", "administrator"))):
    exam = db.get(models.SchoolExam, exam_id)
    if not exam or exam.class_id != class_id:
        raise HTTPException(404, "Exam not found")
    exam_access(class_id, actor, db)
    papers = db.scalars(select(models.ExamPaper).where(
        models.ExamPaper.exam_id == exam_id, models.ExamPaper.status == "approved"
    ).order_by(models.ExamPaper.subject, models.ExamPaper.paper_name)).all()
    students = db.scalars(select(models.User).join(
        models.SchoolEnrollment, models.SchoolEnrollment.student_id == models.User.id
    ).where(models.SchoolEnrollment.class_id == class_id,
            models.User.role == "student", models.User.is_active.is_(True))
        .order_by(models.User.full_name)).all()
    rows = []
    for student in students:
        subject_totals = {}
        total_score = total_max = 0
        for paper in papers:
            mark = db.scalar(select(models.ExamMark).where(
                models.ExamMark.paper_id == paper.id,
                models.ExamMark.student_id == student.id
            ))
            bucket = subject_totals.setdefault(paper.subject, {"subject":paper.subject,"score":0,"max_marks":0})
            if mark:
                bucket["score"] += mark.score
                total_score += mark.score
            bucket["max_marks"] += paper.max_marks
            total_max += paper.max_marks
        rows.append({"student_id":student.id,"student_name":student.full_name,
            "subjects":list(subject_totals.values()),"total_score":total_score,
            "total_max_marks":total_max,
            "percentage":round(total_score*100/total_max,1) if total_max else None})
    ranked = sorted(rows,key=lambda row:(row["percentage"] is None,-(row["percentage"] or 0),row["student_name"]))
    for index,row in enumerate(ranked,1):
        row["rank"] = index if row["percentage"] is not None else None
    return {"exam":exam_data(exam),"papers":[exam_paper_data(item) for item in papers],
            "results":ranked,"published":exam.status == "published"}


def published_exam_result_for_student(exam_id: int, student_id: int, db: Session):
    exam = db.get(models.SchoolExam, exam_id)
    if not exam or exam.status != "published":
        raise HTTPException(404, "Published examination result not found")
    enrolled = db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == exam.class_id,
        models.SchoolEnrollment.student_id == student_id
    ))
    if not enrolled:
        raise HTTPException(404, "Published examination result not found")
    papers = db.scalars(select(models.ExamPaper).where(
        models.ExamPaper.exam_id == exam_id, models.ExamPaper.status == "approved"
    ).order_by(models.ExamPaper.subject, models.ExamPaper.paper_name)).all()
    totals = {}
    total_score = total_max = 0
    for paper in papers:
        subject = totals.setdefault(paper.subject, {"subject": paper.subject, "score": 0, "max_marks": 0, "papers": []})
        mark = db.scalar(select(models.ExamMark).where(models.ExamMark.paper_id == paper.id, models.ExamMark.student_id == student_id))
        score = mark.score if mark else 0
        subject["score"] += score
        subject["max_marks"] += paper.max_marks
        subject["papers"].append({"paper": paper.paper_name, "date": paper.exam_date, "score": score, "max_marks": paper.max_marks, "comment": mark.teacher_comment if mark else ""})
        total_score += score
        total_max += paper.max_marks
    classmates = db.scalars(select(models.User).join(models.SchoolEnrollment, models.SchoolEnrollment.student_id == models.User.id).where(
        models.SchoolEnrollment.class_id == exam.class_id, models.User.role == "student", models.User.is_active.is_(True)
    )).all()
    ranked = []
    for learner in classmates:
        score = 0
        maximum = 0
        for paper in papers:
            mark = db.scalar(select(models.ExamMark.score).where(models.ExamMark.paper_id == paper.id, models.ExamMark.student_id == learner.id))
            if mark is not None:
                score += mark
            maximum += paper.max_marks
        ranked.append((learner.id, round(score * 100 / maximum, 1) if maximum else None))
    ranked.sort(key=lambda item: (item[1] is None, -(item[1] or 0), item[0]))
    position = next((index for index, item in enumerate(ranked, 1) if item[0] == student_id), None)
    student = db.get(models.User, student_id)
    school_class = db.get(models.SchoolClass, exam.class_id)
    school = db.get(models.School, school_class.school_id) if school_class else None
    percentage = round(total_score * 100 / total_max, 1) if total_max else None
    def grade_for(value):
        if value is None or not school_class:
            return {"grade": None, "grade_point": None}
        band = db.scalar(select(models.SchoolGradingBand).where(
            models.SchoolGradingBand.school_id == school_class.school_id,
            models.SchoolGradingBand.min_score <= round(value),
            models.SchoolGradingBand.max_score >= round(value)
        ))
        return {"grade": band.label, "grade_point": band.grade_point} if band else {"grade": None, "grade_point": None}
    overall_grade = grade_for(percentage)
    for subject in totals.values():
        subject_percentage = round(subject["score"] * 100 / subject["max_marks"], 1) if subject["max_marks"] else None
        subject.update({"percentage": subject_percentage, **grade_for(subject_percentage)})
    return {"exam": exam_data(exam), "student": {"id": student.id, "full_name": student.full_name},
            "school": school.name if school else "", "class_name": school_class.name if school_class else "",
            "stream": school_class.stream if school_class else "", "subjects": list(totals.values()),
            "total_score": total_score, "total_max_marks": total_max, "percentage": percentage,
            "class_position": position if percentage is not None else None, "class_size": len(classmates),
            **overall_grade, "published": True}

@router.get("/api/student/exams")
def student_published_exams(db: Session = Depends(get_db), student: models.User = Depends(require_roles("student"))):
    rows = db.execute(select(models.SchoolExam, models.SchoolClass).join(models.SchoolClass, models.SchoolClass.id == models.SchoolExam.class_id)
        .join(models.SchoolEnrollment, models.SchoolEnrollment.class_id == models.SchoolClass.id)
        .where(models.SchoolEnrollment.student_id == student.id, models.SchoolExam.status == "published")
        .order_by(models.SchoolExam.start_date.desc())).all()
    return [{"id": exam.id, "title": exam.title, "exam_type": exam.exam_type, "academic_year": exam.academic_year,
             "start_date": exam.start_date, "end_date": exam.end_date, "class_id": school_class.id, "class_name": school_class.name}
            for exam, school_class in rows]

@router.get("/api/student/exams/{exam_id}/result")
def student_exam_result(exam_id: int, db: Session = Depends(get_db), student: models.User = Depends(require_roles("student"))):
    return published_exam_result_for_student(exam_id, student.id, db)

@router.get("/api/parent/students/{student_id}/exams")
def parent_published_exams(student_id: int, db: Session = Depends(get_db), parent: models.User = Depends(require_roles("parent"))):
    linked = db.scalar(select(models.ParentStudentLink.id).where(models.ParentStudentLink.parent_id == parent.id, models.ParentStudentLink.student_id == student_id))
    if not linked:
        raise HTTPException(404, "Linked student not found")
    rows = db.execute(select(models.SchoolExam, models.SchoolClass).join(models.SchoolClass, models.SchoolClass.id == models.SchoolExam.class_id)
        .join(models.SchoolEnrollment, models.SchoolEnrollment.class_id == models.SchoolClass.id)
        .where(models.SchoolEnrollment.student_id == student_id, models.SchoolExam.status == "published")
        .order_by(models.SchoolExam.start_date.desc())).all()
    return [{"id": exam.id, "title": exam.title, "exam_type": exam.exam_type, "academic_year": exam.academic_year,
             "start_date": exam.start_date, "end_date": exam.end_date, "class_id": school_class.id, "class_name": school_class.name}
            for exam, school_class in rows]

@router.get("/api/parent/students/{student_id}/exams/{exam_id}/result")
def parent_exam_result(student_id: int, exam_id: int, db: Session = Depends(get_db), parent: models.User = Depends(require_roles("parent"))):
    linked = db.scalar(select(models.ParentStudentLink.id).where(models.ParentStudentLink.parent_id == parent.id, models.ParentStudentLink.student_id == student_id))
    if not linked:
        raise HTTPException(404, "Published examination result not found")
    return published_exam_result_for_student(exam_id, student_id, db)
class AcademicTermCreate(BaseModel):
    academic_year: str = Field(min_length=4, max_length=12)
    term_number: int = Field(ge=1, le=3)
    start_date: date
    end_date: date


class AcademicTermStatusUpdate(BaseModel):
    status: str = Field(pattern="^(open|closed)$")


def academic_term_data(term):
    return {
        "id": term.id, "school_id": term.school_id,
        "academic_year": term.academic_year, "term_number": term.term_number,
        "name": term.name, "start_date": term.start_date,
        "end_date": term.end_date, "status": term.status
    }


@router.post("/api/admin/schools/{school_id}/terms", status_code=201)
def create_academic_term(
    school_id: int, data: AcademicTermCreate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school = db.get(models.School, school_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    if data.start_date > data.end_date:
        raise HTTPException(422, "Term start date must be on or before its end date")
    year = data.academic_year.strip()
    if not year:
        raise HTTPException(422, "Academic year is required")
    overlap = db.scalar(select(models.AcademicTerm).where(
        models.AcademicTerm.school_id == school_id,
        models.AcademicTerm.academic_year == year,
        models.AcademicTerm.start_date <= data.end_date,
        models.AcademicTerm.end_date >= data.start_date
    ))
    if overlap:
        raise HTTPException(409, "Term dates overlap an existing term in this academic year")
    existing = db.scalar(select(models.AcademicTerm).where(
        models.AcademicTerm.school_id == school_id,
        models.AcademicTerm.academic_year == year,
        models.AcademicTerm.term_number == data.term_number
    ))
    if existing:
        raise HTTPException(409, "This term already exists for the academic year")
    term = models.AcademicTerm(
        school_id=school_id, academic_year=year, term_number=data.term_number,
        name=f"Term {data.term_number}", start_date=data.start_date,
        end_date=data.end_date, created_by=admin.id
    )
    db.add(term)
    db.commit()
    db.refresh(term)
    return academic_term_data(term)


@router.get("/api/admin/schools/{school_id}/terms")
def list_academic_terms(
    school_id: int, academic_year: str | None = None,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    query = select(models.AcademicTerm).where(models.AcademicTerm.school_id == school_id)
    if academic_year:
        query = query.where(models.AcademicTerm.academic_year == academic_year)
    terms = db.scalars(query.order_by(
        models.AcademicTerm.academic_year.desc(), models.AcademicTerm.term_number
    )).all()
    return [academic_term_data(term) for term in terms]


@router.patch("/api/admin/terms/{term_id}/status")
def update_academic_term_status(
    term_id: int, data: AcademicTermStatusUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    term = db.get(models.AcademicTerm, term_id)
    if not term:
        raise HTTPException(404, "Academic term not found")
    term.status = data.status
    db.commit()
    db.refresh(term)
    return academic_term_data(term)


@router.get("/api/classes/{class_id}/terms")
def class_academic_terms(
    class_id: int, db: Session = Depends(get_db),
    viewer: models.User = Depends(require_roles("teacher", "administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if viewer.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == viewer.id
    )):
        raise HTTPException(403, "You are not assigned to this class")
    terms = db.scalars(select(models.AcademicTerm).where(
        models.AcademicTerm.school_id == school_class.school_id,
        models.AcademicTerm.academic_year == school_class.academic_year
    ).order_by(models.AcademicTerm.term_number)).all()
    return [academic_term_data(term) for term in terms]


@router.get("/api/classes/{class_id}/terms/{term_id}/reports")
def class_term_performance_report(
    class_id: int, term_id: int, db: Session = Depends(get_db),
    viewer: models.User = Depends(require_roles("teacher", "administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    term = db.get(models.AcademicTerm, term_id)
    if not school_class or not term or term.school_id != school_class.school_id or term.academic_year != school_class.academic_year:
        raise HTTPException(404, "Class or academic term not found")
    if viewer.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == viewer.id
    )):
        raise HTTPException(403, "You are not assigned to this class")
    student_ids = db.scalars(select(models.SchoolEnrollment.student_id).where(
        models.SchoolEnrollment.class_id == class_id
    )).all()
    students = db.scalars(select(models.User).where(
        models.User.id.in_(student_ids), models.User.is_active.is_(True)
    )).all() if student_ids else []
    subjects = db.scalars(select(models.TeacherClassAssignment.subject).where(
        models.TeacherClassAssignment.class_id == class_id
    ).distinct()).all()
    subjects = [subject for subject in subjects if subject]
    courses = db.scalars(select(models.Course).where(
        models.Course.subject.in_(subjects)
    )).all() if subjects else []
    course_map = {course.id: course for course in courses}
    attempts = db.scalars(select(models.QuizAttempt).where(
        models.QuizAttempt.student_id.in_(student_ids),
        models.QuizAttempt.course_id.in_(list(course_map)),
        func.date(models.QuizAttempt.completed_at) >= term.start_date,
        func.date(models.QuizAttempt.completed_at) <= term.end_date
    )).all() if student_ids and course_map else []
    attendance = db.scalars(select(models.AttendanceRecord).where(
        models.AttendanceRecord.class_id == class_id,
        models.AttendanceRecord.attendance_date >= term.start_date,
        models.AttendanceRecord.attendance_date <= term.end_date
    )).all()
    scores = {student.id: [] for student in students}
    statuses = {student.id: [] for student in students}
    subject_scores = {}
    for attempt in attempts:
        if attempt.total:
            value = attempt.score * 100 / attempt.total
            scores[attempt.student_id].append(value)
            subject_scores.setdefault(course_map[attempt.course_id].subject, []).append(value)
    for record in attendance:
        if record.student_id in statuses:
            statuses[record.student_id].append(record.status)
    learners = []
    for student in students:
        marks = scores[student.id]
        days = statuses[student.id]
        learners.append({
            "student_id": student.id, "student_name": student.full_name,
            "quiz_attempts": len(marks),
            "average_percentage": round(sum(marks) / len(marks), 1) if marks else None,
            "attendance_records": len(days),
            "attendance_percentage": round(sum(1 for x in days if x in {"present", "late"}) * 100 / len(days), 1) if days else None
        })
    ranked = sorted((x for x in learners if x["average_percentage"] is not None),
                    key=lambda x: (-x["average_percentage"], x["student_name"].lower()))
    for rank, row in enumerate(ranked, 1):
        row["rank"] = rank
    for row in learners:
        row.setdefault("rank", None)
    all_marks = [mark for values in scores.values() for mark in values]
    total_attendance = sum(len(values) for values in statuses.values())
    present = sum(sum(1 for x in values if x in {"present", "late"}) for values in statuses.values())
    return {
        "class": {"id": school_class.id, "name": school_class.name, "stream": school_class.stream,
                  "academic_year": school_class.academic_year},
        "term": academic_term_data(term),
        "summary": {"students": len(students), "quiz_attempts": len(all_marks),
                    "class_average_percentage": round(sum(all_marks) / len(all_marks), 1) if all_marks else None,
                    "attendance_records": total_attendance,
                    "attendance_percentage": round(present * 100 / total_attendance, 1) if total_attendance else None},
        "subject_performance": [{"subject": key, "attempts": len(values),
                                 "average_percentage": round(sum(values) / len(values), 1)}
                                for key, values in sorted(subject_scores.items())],
        "learners": sorted(learners, key=lambda x: (x["rank"] is None, x["rank"] or 10**9, x["student_name"].lower()))
    }


@router.get("/api/classes/{class_id}/reports")
def class_performance_report(
    class_id: int,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(require_roles("teacher", "administrator"))
):
    """Class-level learning and attendance report, restricted to the assigned class."""
    school_class = db.get(models.SchoolClass, class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")

    if viewer.role == "teacher":
        assignment = db.scalar(select(models.TeacherClassAssignment).where(
            models.TeacherClassAssignment.class_id == class_id,
            models.TeacherClassAssignment.teacher_id == viewer.id
        ))
        if not assignment:
            raise HTTPException(403, "You are not assigned to this class")

    enrollments = db.scalars(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == class_id
    )).all()
    student_ids = [item.student_id for item in enrollments]
    students = [db.get(models.User, student_id) for student_id in student_ids]
    students = [item for item in students if item and item.is_active]

    class_subjects = [
        subject for subject in db.scalars(
            select(models.TeacherClassAssignment.subject).where(
                models.TeacherClassAssignment.class_id == class_id
            ).distinct()
        ).all() if subject
    ]
    class_courses = db.scalars(
        select(models.Course).where(models.Course.subject.in_(class_subjects))
    ).all() if class_subjects else []
    course_ids = [item.id for item in class_courses]
    attempts = db.scalars(select(models.QuizAttempt).where(
        models.QuizAttempt.student_id.in_(student_ids),
        models.QuizAttempt.course_id.in_(course_ids)
    ).order_by(models.QuizAttempt.completed_at.desc())).all() if student_ids and course_ids else []
    courses = {item.id: item for item in class_courses}

    subject_scores = {}
    student_scores = {student.id: [] for student in students}
    for attempt in attempts:
        if not attempt.total:
            continue
        percentage = attempt.score * 100 / attempt.total
        course = courses.get(attempt.course_id)
        subject = course.subject if course else "Other"
        subject_scores.setdefault(subject, []).append(percentage)
        if attempt.student_id in student_scores:
            student_scores[attempt.student_id].append(percentage)

    attendance = db.scalars(select(models.AttendanceRecord).where(
        models.AttendanceRecord.class_id == class_id
    )).all()
    attendance_by_student = {student.id: [] for student in students}
    for record in attendance:
        if record.student_id in attendance_by_student:
            attendance_by_student[record.student_id].append(record.status)

    learner_rows = []
    for student in students:
        scores = student_scores[student.id]
        statuses = attendance_by_student[student.id]
        present_count = sum(1 for value in statuses if value in {"present", "late"})
        learner_rows.append({
            "student_id": student.id,
            "student_name": student.full_name,
            "quiz_attempts": len(scores),
            "average_percentage": round(sum(scores) / len(scores), 1) if scores else None,
            "attendance_records": len(statuses),
            "attendance_percentage": round(present_count * 100 / len(statuses), 1) if statuses else None,
            "attendance": {
                "present": statuses.count("present"),
                "late": statuses.count("late"),
                "absent": statuses.count("absent"),
                "excused": statuses.count("excused")
            }
        })

    ranked = sorted(
        (row for row in learner_rows if row["average_percentage"] is not None),
        key=lambda row: (-row["average_percentage"], row["student_name"].lower())
    )
    for position, row in enumerate(ranked, start=1):
        row["rank"] = position
    for row in learner_rows:
        row.setdefault("rank", None)

    all_scores = [score for values in student_scores.values() for score in values]
    attendance_total = sum(len(values) for values in attendance_by_student.values())
    attendance_present = sum(
        sum(1 for value in values if value in {"present", "late"})
        for values in attendance_by_student.values()
    )

    return {
        "class": {
            "id": school_class.id,
            "name": school_class.name,
            "stream": school_class.stream,
            "level": school_class.level,
            "academic_year": school_class.academic_year,
            "school_id": school_class.school_id
        },
        "summary": {
            "students": len(students),
            "quiz_attempts": len(all_scores),
            "class_average_percentage": round(sum(all_scores) / len(all_scores), 1) if all_scores else None,
            "attendance_records": attendance_total,
            "attendance_percentage": round(attendance_present * 100 / attendance_total, 1) if attendance_total else None
        },
        "subject_performance": [
            {"subject": subject, "attempts": len(scores),
             "average_percentage": round(sum(scores) / len(scores), 1)}
            for subject, scores in sorted(subject_scores.items())
        ],
        "learners": sorted(learner_rows, key=lambda row: (
            row["rank"] is None, row["rank"] or 10**9, row["student_name"].lower()
        ))
    }


class TermReportCardCommentUpdate(BaseModel):
    teacher_comment: str = Field(default="", max_length=5000)


def term_report_card_data(record, term):
    return {
        "id": record.id, "term_id": record.term_id, "class_id": record.class_id,
        "student_id": record.student_id, "academic_year": term.academic_year,
        "term_name": term.name, "teacher_comment": record.teacher_comment,
        "status": record.status, "updated_at": record.updated_at,
        "approved_at": record.approved_at
    }


def build_term_report_card_snapshot(class_id, student_id, term, db, teacher):
    snapshot = student_report_card(class_id, student_id, db, teacher)
    assignments = db.scalars(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id
    )).all()
    subjects = sorted({item.subject for item in assignments if item.subject})
    courses = db.scalars(select(models.Course).where(
        models.Course.subject.in_(subjects)
    )).all() if subjects else []
    course_map = {item.id: item for item in courses}
    course_ids = list(course_map)
    attempts = db.scalars(select(models.QuizAttempt).where(
        models.QuizAttempt.student_id == student_id,
        models.QuizAttempt.course_id.in_(course_ids),
        func.date(models.QuizAttempt.completed_at) >= term.start_date,
        func.date(models.QuizAttempt.completed_at) <= term.end_date
    ).order_by(models.QuizAttempt.completed_at.desc())).all() if course_ids else []
    subject_rows = []
    total_score = total_questions = 0
    for subject in subjects:
        matching = [item for item in attempts if course_map[item.course_id].subject == subject and item.total > 0]
        score = sum(item.score for item in matching)
        questions = sum(item.total for item in matching)
        total_score += score
        total_questions += questions
        subject_rows.append({
            "subject": subject, "attempts": len(matching), "score": score, "total": questions,
            "average_percentage": round(score * 100 / questions, 1) if questions else None
        })
    bands = db.scalars(select(models.SchoolGradingBand).where(
        models.SchoolGradingBand.school_id == db.get(models.SchoolClass, class_id).school_id
    ).order_by(models.SchoolGradingBand.min_score.desc())).all()
    for row in subject_rows:
        rounded = round(row["average_percentage"]) if row["average_percentage"] is not None else None
        band = next((item for item in bands if rounded is not None and item.min_score <= rounded <= item.max_score), None)
        row["grade"] = band.label if band else None
        row["grade_point"] = band.grade_point if band else None
    records = db.scalars(select(models.AttendanceRecord).where(
        models.AttendanceRecord.class_id == class_id,
        models.AttendanceRecord.student_id == student_id,
        models.AttendanceRecord.attendance_date >= term.start_date,
        models.AttendanceRecord.attendance_date <= term.end_date
    )).all()
    counts = {status: sum(1 for item in records if item.status == status)
              for status in ("present", "late", "absent", "excused")}
    attended = counts["present"] + counts["late"]
    snapshot["term"] = {"id": term.id, "name": term.name, "number": term.term_number,
                        "academic_year": term.academic_year, "start_date": term.start_date.isoformat(),
                        "end_date": term.end_date.isoformat()}
    snapshot["issued_at"] = date.today().isoformat()
    snapshot["subjects"] = subject_rows
    snapshot["summary"] = {
        "quiz_attempts": sum(item["attempts"] for item in subject_rows),
        "average_percentage": round(total_score * 100 / total_questions, 1) if total_questions else None,
        "attendance_sessions": len(records),
        "attendance_percentage": round(attended * 100 / len(records), 1) if records else None,
        "attendance": counts
    }
    snapshot["approval"] = {"status": "draft", "approved_at": None}
    snapshot["teacher_comment"] = ""
    return snapshot


@router.post("/api/classes/{class_id}/terms/{term_id}/students/{student_id}/report-card/draft")
def save_term_report_card_draft(
    class_id: int, term_id: int, student_id: int, data: TermReportCardCommentUpdate,
    db: Session = Depends(get_db), teacher: models.User = Depends(require_roles("teacher"))
):
    assigned = db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == teacher.id
    ))
    if not assigned:
        raise HTTPException(403, "You are not assigned to this class")
    school_class = db.get(models.SchoolClass, class_id)
    term = db.get(models.AcademicTerm, term_id)
    if not school_class or not term or term.school_id != school_class.school_id or term.academic_year != school_class.academic_year:
        raise HTTPException(404, "Class or academic term not found")
    if term.status != "closed":
        raise HTTPException(409, "Close the academic term before submitting term report cards")
    enrolled = db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == student_id
    ))
    if not enrolled:
        raise HTTPException(404, "Student is not enrolled in this class")
    snapshot = build_term_report_card_snapshot(class_id, student_id, term, db, teacher)
    record = db.scalar(select(models.TermReportCardRecord).where(
        models.TermReportCardRecord.term_id == term_id,
        models.TermReportCardRecord.class_id == class_id,
        models.TermReportCardRecord.student_id == student_id
    ))
    if record and record.status == "approved":
        raise HTTPException(409, "Approved term report cards cannot be edited")
    if not record:
        record = models.TermReportCardRecord(
            term_id=term_id, class_id=class_id, student_id=student_id,
            created_by=teacher.id, updated_by=teacher.id
        )
        db.add(record)
    record.teacher_comment = data.teacher_comment.strip()
    snapshot["teacher_comment"] = record.teacher_comment
    record.snapshot_json = json.dumps(snapshot)
    record.status = "draft"
    record.updated_by = teacher.id
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return {**term_report_card_data(record, term), "snapshot": snapshot}


@router.get("/api/admin/classes/{class_id}/terms/{term_id}/report-cards")
def admin_term_report_card_queue(
    class_id: int, term_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    school_class = db.get(models.SchoolClass, class_id)
    term = db.get(models.AcademicTerm, term_id)
    if not school_class or not term or term.school_id != school_class.school_id or term.academic_year != school_class.academic_year:
        raise HTTPException(404, "Class or academic term not found")
    rows = db.execute(select(models.TermReportCardRecord, models.User)
        .join(models.User, models.User.id == models.TermReportCardRecord.student_id)
        .where(models.TermReportCardRecord.class_id == class_id,
               models.TermReportCardRecord.term_id == term_id)
        .order_by(models.User.full_name)).all()
    return [{**term_report_card_data(record, term), "student_name": student.full_name,
             "snapshot": json.loads(record.snapshot_json or "{}")} for record, student in rows]


@router.patch("/api/admin/term-report-cards/{record_id}/approve")
def approve_term_report_card(
    record_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    record = db.get(models.TermReportCardRecord, record_id)
    if not record:
        raise HTTPException(404, "Term report card not found")
    if not db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == record.class_id,
        models.SchoolEnrollment.student_id == record.student_id
    )):
        raise HTTPException(409, "Learner is no longer enrolled in this class")
    term = db.get(models.AcademicTerm, record.term_id)
    record.status = "approved"
    record.approved_by = admin.id
    record.approved_at = datetime.now(timezone.utc)
    snapshot = json.loads(record.snapshot_json or "{}")
    snapshot["approval"] = {"status": "approved", "approved_at": record.approved_at.isoformat()}
    record.snapshot_json = json.dumps(snapshot)
    db.commit()
    db.refresh(record)
    return term_report_card_data(record, term)


@router.get("/api/parent/students/{student_id}/term-report-cards")
def parent_approved_term_report_cards(
    student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    linked = db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id
    ))
    if not linked:
        raise HTTPException(404, "Linked student not found")
    rows = db.execute(select(models.TermReportCardRecord, models.AcademicTerm)
        .join(models.AcademicTerm, models.AcademicTerm.id == models.TermReportCardRecord.term_id)
        .where(models.TermReportCardRecord.student_id == student_id,
               models.TermReportCardRecord.status == "approved")
        .order_by(models.AcademicTerm.academic_year.desc(), models.AcademicTerm.term_number.desc())).all()
    return [{**term_report_card_data(record, term),
             "snapshot": json.loads(record.snapshot_json or "{}")} for record, term in rows]


@router.get("/api/parent/students/{student_id}/term-report-cards/{record_id}")
def parent_view_term_report_card(
    student_id: int, record_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    linked = db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id
    ))
    record = db.get(models.TermReportCardRecord, record_id)
    if not linked or not record or record.student_id != student_id or record.status != "approved":
        raise HTTPException(404, "Approved linked learner term report card not found")
    return json.loads(record.snapshot_json or "{}")


@router.get("/api/classes/{class_id}/students/{student_id}/report-card")
def student_report_card(
    class_id: int,
    student_id: int,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(require_roles("teacher", "administrator", "parent"))
):
    """Return a printable report card for an enrolled learner with role-scoped access."""
    school_class = db.get(models.SchoolClass, class_id)
    student = db.get(models.User, student_id)
    if not school_class or not student or student.role != "student" or not student.is_active:
        raise HTTPException(404, "Student or class not found")

    enrolled = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == student_id
    ))
    if not enrolled:
        raise HTTPException(404, "Student is not enrolled in this class")

    if viewer.role == "teacher":
        assigned = db.scalar(select(models.TeacherClassAssignment.id).where(
            models.TeacherClassAssignment.class_id == class_id,
            models.TeacherClassAssignment.teacher_id == viewer.id
        ))
        if not assigned:
            raise HTTPException(403, "You are not assigned to this class")
    elif viewer.role == "parent":
        linked = db.scalar(select(models.ParentStudentLink.id).where(
            models.ParentStudentLink.parent_id == viewer.id,
            models.ParentStudentLink.student_id == student_id
        ))
        if not linked:
            raise HTTPException(404, "Linked student not found")
        approved = db.scalars(select(models.ReportCardRecord).where(
            models.ReportCardRecord.class_id == class_id,
            models.ReportCardRecord.student_id == student_id,
            models.ReportCardRecord.status == "approved"
        ).order_by(models.ReportCardRecord.updated_at.desc())).first()
        if not approved:
            raise HTTPException(404, "No approved report card is available yet")
        saved = json.loads(approved.snapshot_json or "{}")
        saved["teacher_comment"] = approved.teacher_comment
        saved["approval"] = {"status": approved.status, "approved_at": approved.approved_at}
        return saved

    assignments = db.scalars(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id
    )).all()
    subject_names = sorted({item.subject for item in assignments if item.subject})
    courses = db.scalars(select(models.Course).where(
        models.Course.subject.in_(subject_names)
    )).all() if subject_names else []
    course_map = {item.id: item for item in courses}
    course_ids = list(course_map)
    attempts = db.scalars(select(models.QuizAttempt).where(
        models.QuizAttempt.student_id == student_id,
        models.QuizAttempt.course_id.in_(course_ids)
    ).order_by(models.QuizAttempt.completed_at.desc())).all() if course_ids else []

    subject_rows = []
    total_score = 0
    total_questions = 0
    for subject in subject_names:
        matching = [item for item in attempts if course_map[item.course_id].subject == subject and item.total > 0]
        questions = sum(item.total for item in matching)
        score = sum(item.score for item in matching)
        total_score += score
        total_questions += questions
        subject_rows.append({
            "subject": subject,
            "attempts": len(matching),
            "score": score,
            "total": questions,
            "average_percentage": round(score * 100 / questions, 1) if questions else None
        })

    records = db.scalars(select(models.AttendanceRecord).where(
        models.AttendanceRecord.class_id == class_id,
        models.AttendanceRecord.student_id == student_id
    ).order_by(models.AttendanceRecord.attendance_date.desc())).all()
    counts = {status: sum(1 for item in records if item.status == status)
              for status in ("present", "late", "absent", "excused")}
    attended = counts["present"] + counts["late"]
    school = db.get(models.School, school_class.school_id)
    grading_bands = db.scalars(select(models.SchoolGradingBand).where(
        models.SchoolGradingBand.school_id == school_class.school_id
    ).order_by(models.SchoolGradingBand.min_score.desc())).all()
    for row in subject_rows:
        score = round(row["average_percentage"]) if row["average_percentage"] is not None else None
        matched = next((band for band in grading_bands if score is not None and band.min_score <= score <= band.max_score), None)
        row["grade"] = matched.label if matched else None
        row["grade_point"] = matched.grade_point if matched else None
    teacher_names = sorted({
        user.full_name for assignment in assignments
        if (user := db.get(models.User, assignment.teacher_id))
    })

    saved_record = db.scalar(select(models.ReportCardRecord).where(
        models.ReportCardRecord.class_id == class_id,
        models.ReportCardRecord.student_id == student_id,
        models.ReportCardRecord.academic_year == school_class.academic_year
    ))
    return {
        "student": {"id": student.id, "name": student.full_name},
        "school": {"name": school.name if school else "School"},
        "class": {"name": school_class.name, "level": school_class.level,
                  "stream": school_class.stream, "academic_year": school_class.academic_year},
        "issued_at": date.today().isoformat(),
        "teachers": teacher_names,
        "teacher_comment": saved_record.teacher_comment if saved_record else "",
        "approval": {"status": saved_record.status, "approved_at": saved_record.approved_at} if saved_record else {"status": "not_saved", "approved_at": None},
        "subjects": subject_rows,
        "summary": {
            "quiz_attempts": sum(item["attempts"] for item in subject_rows),
            "average_percentage": round(total_score * 100 / total_questions, 1) if total_questions else None,
            "attendance_sessions": len(records),
            "attendance_percentage": round(attended * 100 / len(records), 1) if records else None,
            "attendance": counts
        }
    }


class GradingBandItem(BaseModel):
    label: str = Field(min_length=1, max_length=20)
    min_score: int = Field(ge=0, le=100)
    max_score: int = Field(ge=0, le=100)
    grade_point: float | None = Field(default=None, ge=0, le=4)


class GradingScaleUpdate(BaseModel):
    bands: list[GradingBandItem] = Field(min_length=2, max_length=20)


@router.get("/api/admin/schools/{school_id}/grading-scale")
def get_school_grading_scale(
    school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    bands = db.scalars(select(models.SchoolGradingBand).where(
        models.SchoolGradingBand.school_id == school_id
    ).order_by(models.SchoolGradingBand.min_score.desc())).all()
    return {"school_id": school_id, "bands": [
        {"label": band.label, "min_score": band.min_score, "max_score": band.max_score,
         "grade_point": band.grade_point} for band in bands
    ]}


@router.put("/api/admin/schools/{school_id}/grading-scale")
def update_school_grading_scale(
    school_id: int, data: GradingScaleUpdate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    ordered = sorted(data.bands, key=lambda band: band.min_score)
    if ordered[0].min_score != 0 or ordered[-1].max_score != 100:
        raise HTTPException(422, "Grading bands must cover every score from 0 to 100")
    for index, band in enumerate(ordered):
        if band.max_score < band.min_score:
            raise HTTPException(422, "Each grading band maximum must be at least its minimum")
        if index and band.min_score != ordered[index - 1].max_score + 1:
            raise HTTPException(422, "Grading bands must not overlap or leave gaps")
    db.query(models.SchoolGradingBand).filter(
        models.SchoolGradingBand.school_id == school_id
    ).delete(synchronize_session=False)
    db.add_all([models.SchoolGradingBand(
        school_id=school_id, label=band.label.strip(), min_score=band.min_score,
        max_score=band.max_score, grade_point=band.grade_point
    ) for band in ordered])
    db.commit()
    return {"school_id": school_id, "bands": [band.model_dump() for band in ordered]}


class ReportCardCommentUpdate(BaseModel):
    teacher_comment: str = Field(default="", max_length=5000)


def report_card_record_data(record):
    return {
        "id": record.id, "class_id": record.class_id, "student_id": record.student_id,
        "academic_year": record.academic_year, "teacher_comment": record.teacher_comment,
        "status": record.status, "updated_at": record.updated_at,
        "approved_at": record.approved_at
    }


@router.post("/api/classes/{class_id}/students/{student_id}/report-card/draft")
def save_report_card_draft(
    class_id: int, student_id: int, data: ReportCardCommentUpdate,
    db: Session = Depends(get_db), teacher: models.User = Depends(require_roles("teacher"))
):
    assignment = db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == teacher.id
    ))
    if not assignment:
        raise HTTPException(403, "You are not assigned to this class")
    snapshot = student_report_card(class_id, student_id, db, teacher)
    school_class = db.get(models.SchoolClass, class_id)
    record = db.scalar(select(models.ReportCardRecord).where(
        models.ReportCardRecord.class_id == class_id,
        models.ReportCardRecord.student_id == student_id,
        models.ReportCardRecord.academic_year == school_class.academic_year
    ))
    if record and record.status == "approved":
        raise HTTPException(409, "Approved report cards cannot be edited; ask an administrator to reopen it")
    if not record:
        record = models.ReportCardRecord(
            class_id=class_id, student_id=student_id, academic_year=school_class.academic_year,
            created_by=teacher.id, updated_by=teacher.id
        )
        db.add(record)
    record.teacher_comment = data.teacher_comment.strip()
    record.snapshot_json = json.dumps(snapshot)
    record.status = "draft"
    record.updated_by = teacher.id
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return {**report_card_record_data(record), "snapshot": snapshot}


@router.get("/api/admin/classes/{class_id}/report-cards")
def admin_report_card_queue(
    class_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.SchoolClass, class_id):
        raise HTTPException(404, "Class not found")
    rows = db.execute(
        select(models.ReportCardRecord, models.User)
        .join(models.User, models.User.id == models.ReportCardRecord.student_id)
        .where(models.ReportCardRecord.class_id == class_id)
        .order_by(models.User.full_name)
    ).all()
    return [{**report_card_record_data(record), "student_name": student.full_name,
             "snapshot": json.loads(record.snapshot_json or "{}")}
            for record, student in rows]


@router.patch("/api/admin/report-cards/{report_card_id}/approve")
def approve_report_card(
    report_card_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    record = db.get(models.ReportCardRecord, report_card_id)
    if not record:
        raise HTTPException(404, "Report card not found")
    if not db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == record.class_id,
        models.SchoolEnrollment.student_id == record.student_id
    )):
        raise HTTPException(409, "Learner is no longer enrolled in this class")
    record.status = "approved"
    record.approved_by = admin.id
    record.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return report_card_record_data(record)


@router.get("/api/parent/students/{student_id}/report-cards")
def parent_approved_report_cards(
    student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    linked = db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id
    ))
    if not linked:
        raise HTTPException(404, "Linked student not found")
    rows = db.scalars(select(models.ReportCardRecord).where(
        models.ReportCardRecord.student_id == student_id,
        models.ReportCardRecord.status == "approved"
    ).order_by(models.ReportCardRecord.academic_year.desc())).all()
    return [{**report_card_record_data(record), "snapshot": json.loads(record.snapshot_json or "{}")}
            for record in rows]



def build_examination_analytics(class_rows, db, exam_id=None):
    """Aggregate only published exams and administrator-approved papers."""
    class_ids = [row.id for row in class_rows]
    if not class_ids:
        return {"filters":{"exam_id":exam_id},"summary":{"classes":0,"students":0,"exams":0,"papers":0,"average_percentage":None,"pass_rate":None},
                "classes":[],"subjects":[],"teachers":[],"learners_needing_support":[]}
    exams = db.scalars(select(models.SchoolExam).where(
        models.SchoolExam.class_id.in_(class_ids), models.SchoolExam.status == "published",
        *([models.SchoolExam.id == exam_id] if exam_id else [])
    ).order_by(models.SchoolExam.start_date.desc())).all()
    exam_ids = [item.id for item in exams]
    papers = db.scalars(select(models.ExamPaper).where(
        models.ExamPaper.exam_id.in_(exam_ids), models.ExamPaper.status == "approved"
    )) .all() if exam_ids else []
    paper_ids = [item.id for item in papers]
    marks = db.scalars(select(models.ExamMark).where(
        models.ExamMark.paper_id.in_(paper_ids)
    )).all() if paper_ids else []
    paper_map = {item.id:item for item in papers}
    exam_map = {item.id:item for item in exams}
    class_map = {item.id:item for item in class_rows}
    enrolled = {}
    for cls in class_rows:
        ids = db.scalars(select(models.SchoolEnrollment.student_id).where(
            models.SchoolEnrollment.class_id == cls.id
        )).all()
        enrolled[cls.id] = set(ids)
    mark_by_student_exam = {}
    class_values = {cls.id:{"score":0.0,"maximum":0.0,"students":set(),"attempts":0} for cls in class_rows}
    subject_values, teacher_values = {}, {}
    learner_values = {}
    for mark in marks:
        paper = paper_map.get(mark.paper_id)
        exam = exam_map.get(paper.exam_id) if paper else None
        if not paper or not exam or mark.student_id not in enrolled.get(exam.class_id,set()):
            continue
        key=(exam.class_id,mark.student_id,exam.id)
        aggregate=mark_by_student_exam.setdefault(key,{"score":0.0,"maximum":0.0})
        aggregate["score"] += mark.score
        aggregate["maximum"] += paper.max_marks
        bucket=class_values[exam.class_id]
        bucket["score"] += mark.score; bucket["maximum"] += paper.max_marks
        bucket["students"].add(mark.student_id); bucket["attempts"] += 1
        subject=subject_values.setdefault(paper.subject,{"score":0.0,"maximum":0.0,"marks":0,"classes":set()})
        subject["score"] += mark.score; subject["maximum"] += paper.max_marks; subject["marks"] += 1; subject["classes"].add(exam.class_id)
        teacher=teacher_values.setdefault(paper.teacher_id,{"score":0.0,"maximum":0.0,"marks":0,"subjects":set()})
        teacher["score"] += mark.score; teacher["maximum"] += paper.max_marks; teacher["marks"] += 1; teacher["subjects"].add(paper.subject)
        learner=learner_values.setdefault((exam.class_id,mark.student_id),{"score":0.0,"maximum":0.0,"exams":set()})
        learner["score"] += mark.score; learner["maximum"] += paper.max_marks; learner["exams"].add(exam.id)
    class_results=[]
    for cls in class_rows:
        bucket=class_values[cls.id]
        average=round(bucket["score"]*100/bucket["maximum"],1) if bucket["maximum"] else None
        class_results.append({"class_id":cls.id,"class_name":cls.name,"stream":cls.stream,
            "academic_year":cls.academic_year,"students":len(enrolled[cls.id]),"learners_assessed":len(bucket["students"]),
            "papers_marked":bucket["attempts"],"average_percentage":average,
            "pass_rate":round(sum(1 for (cid,_),v in learner_values.items() if cid==cls.id and v["maximum"] and v["score"]*100/v["maximum"]>=50)*100/len([1 for (cid,_),v in learner_values.items() if cid==cls.id and v["maximum"]]),1) if any(cid==cls.id and v["maximum"] for (cid,_),v in learner_values.items()) else None})
    subjects=[{"subject":name,"marks":v["marks"],"classes":len(v["classes"]),
        "average_percentage":round(v["score"]*100/v["maximum"],1) if v["maximum"] else None,
        "pass_rate":round(sum(1 for (cid,_),x in learner_values.items() if x["maximum"] and x["score"]*100/x["maximum"]>=50 and any(p.subject==name and exam_map[p.exam_id].class_id==cid for p in papers))*100/max(1,sum(1 for (cid,_),x in learner_values.items() if x["maximum"] and any(p.subject==name and exam_map[p.exam_id].class_id==cid for p in papers))),1)} for name,v in sorted(subject_values.items())]
    teachers=[]
    for teacher_id,v in teacher_values.items():
        person=db.get(models.User,teacher_id)
        teachers.append({"teacher_id":teacher_id,"teacher_name":person.full_name if person else "Teacher",
            "subjects":sorted(v["subjects"]),"marks":v["marks"],
            "average_percentage":round(v["score"]*100/v["maximum"],1) if v["maximum"] else None})
    support=[]
    for (class_id,student_id),v in learner_values.items():
        if not v["maximum"]: continue
        pct=round(v["score"]*100/v["maximum"],1)
        if pct < 50:
            person=db.get(models.User,student_id); cls=class_map[class_id]
            support.append({"student_id":student_id,"student_name":person.full_name if person else "Learner",
                "class_id":class_id,"class_name":cls.name,"average_percentage":pct,
                "reason":"Below the 50% academic support benchmark"})
    total_score=sum(v["score"] for v in learner_values.values())
    total_max=sum(v["maximum"] for v in learner_values.values())
    return {"filters":{"exam_id":exam_id,"pass_benchmark":50},
        "summary":{"classes":len(class_rows),"students":sum(len(x) for x in enrolled.values()),
            "exams":len(exams),"papers":len(papers),"learners_assessed":len(learner_values),
            "average_percentage":round(total_score*100/total_max,1) if total_max else None,
            "pass_rate":round(sum(1 for v in learner_values.values() if v["maximum"] and v["score"]*100/v["maximum"]>=50)*100/max(1,sum(1 for v in learner_values.values() if v["maximum"])),1) if learner_values else None},
        "examinations":[{"id":x.id,"title":x.title,"class_id":x.class_id,"start_date":x.start_date,"end_date":x.end_date} for x in exams],
        "classes":class_results,"subjects":subjects,"teachers":sorted(teachers,key=lambda x:x["teacher_name"].lower()),
        "learners_needing_support":sorted(support,key=lambda x:(x["average_percentage"],x["student_name"].lower()))}


def build_academic_progress_insights(school_id, class_rows, db):
    """Use approved term snapshots to show longitudinal trends and support signals."""
    class_ids = [row.id for row in class_rows]
    years = {row.academic_year for row in class_rows}
    if not class_ids or not years:
        return {"term_trends": [], "class_term_trends": [], "learner_progress": [], "learners_needing_support": []}
    terms = db.scalars(select(models.AcademicTerm).where(
        models.AcademicTerm.school_id == school_id,
        models.AcademicTerm.academic_year.in_(years)
    ).order_by(models.AcademicTerm.academic_year, models.AcademicTerm.term_number)).all()
    term_map = {item.id: item for item in terms}
    if not term_map:
        return {"term_trends": [], "class_term_trends": [], "learner_progress": [], "learners_needing_support": []}
    records = db.scalars(select(models.TermReportCardRecord).where(
        models.TermReportCardRecord.class_id.in_(class_ids),
        models.TermReportCardRecord.term_id.in_(list(term_map)),
        models.TermReportCardRecord.status == "approved"
    )).all()
    class_map = {item.id: item for item in class_rows}
    term_buckets, class_buckets, learner_buckets = {}, {}, {}
    for record in records:
        term = term_map.get(record.term_id)
        cls = class_map.get(record.class_id)
        if not term or not cls:
            continue
        try:
            snapshot = json.loads(record.snapshot_json or "{}")
        except (TypeError, ValueError):
            continue
        summary = snapshot.get("summary") or {}
        average = summary.get("average_percentage")
        attendance = summary.get("attendance_percentage")
        if average is None:
            subject_rows = [x for x in snapshot.get("subjects", []) if x.get("average_percentage") is not None]
            average = round(sum(x["average_percentage"] for x in subject_rows) / len(subject_rows), 1) if subject_rows else None
        if average is None:
            continue
        key = term.id
        term_bucket = term_buckets.setdefault(key, {"term": term, "scores": [], "attendance": [], "subjects": {}})
        term_bucket["scores"].append(float(average))
        if attendance is not None:
            term_bucket["attendance"].append(float(attendance))
        class_bucket = class_buckets.setdefault((term.id, cls.id), {"term": term, "class": cls, "scores": []})
        class_bucket["scores"].append(float(average))
        for subject in snapshot.get("subjects", []):
            score = subject.get("average_percentage")
            if score is None:
                continue
            bucket = term_bucket["subjects"].setdefault(subject.get("subject") or "Other", [])
            bucket.append(float(score))
        learner = learner_buckets.setdefault((record.student_id, cls.id), {"student_id": record.student_id, "class_id": cls.id, "class_name": cls.name, "terms": []})
        learner["terms"].append({"term_id": term.id, "term": term.name, "academic_year": term.academic_year,
            "term_number": term.term_number, "average_percentage": round(float(average), 1),
            "attendance_percentage": round(float(attendance), 1) if attendance is not None else None})
    term_trends = []
    for term in terms:
        bucket = term_buckets.get(term.id)
        if not bucket:
            continue
        term_trends.append({"term_id": term.id, "term": term.name, "academic_year": term.academic_year,
            "learners_reported": len(bucket["scores"]),
            "average_percentage": round(sum(bucket["scores"]) / len(bucket["scores"]), 1),
            "attendance_percentage": round(sum(bucket["attendance"]) / len(bucket["attendance"]), 1) if bucket["attendance"] else None,
            "subjects": [{"subject": name, "average_percentage": round(sum(scores) / len(scores), 1), "learners_reported": len(scores)}
                for name, scores in sorted(bucket["subjects"].items())]})
    class_term_trends = [{"term_id": term.id, "term": term.name, "academic_year": term.academic_year,
        "class_id": cls.id, "class_name": cls.name, "stream": cls.stream,
        "learners_reported": len(bucket["scores"]),
        "average_percentage": round(sum(bucket["scores"]) / len(bucket["scores"]), 1)}
        for (term_id, class_id), bucket in class_buckets.items()
        for term, cls in [(bucket["term"], bucket["class"])]]
    learner_progress, support = [], []
    for bucket in learner_buckets.values():
        person = db.get(models.User, bucket["student_id"])
        history = sorted(bucket["terms"], key=lambda x: (x["academic_year"], x["term_number"]))
        previous = history[-2] if len(history) > 1 else None
        latest = history[-1]
        change = round(latest["average_percentage"] - previous["average_percentage"], 1) if previous else None
        row = {"student_id": bucket["student_id"], "student_name": person.full_name if person else "Learner",
            "class_id": bucket["class_id"], "class_name": bucket["class_name"], "terms": history,
            "latest_average": latest["average_percentage"], "change_from_previous_term": change,
            "latest_attendance": latest["attendance_percentage"]}
        learner_progress.append(row)
        reasons = []
        if latest["average_percentage"] < 50:
            reasons.append("Latest approved term average is below 50%")
        if latest["attendance_percentage"] is not None and latest["attendance_percentage"] < 85:
            reasons.append("Latest term attendance is below 85%")
        if change is not None and change <= -10:
            reasons.append("Average declined by at least 10 percentage points")
        if reasons:
            support.append({"student_id": row["student_id"], "student_name": row["student_name"],
                "class_id": row["class_id"], "class_name": row["class_name"],
                "latest_average": row["latest_average"], "latest_attendance": row["latest_attendance"],
                "change_from_previous_term": change, "term": latest["term"], "reasons": reasons})
    return {"term_trends": term_trends, "class_term_trends": class_term_trends,
        "learner_progress": sorted(learner_progress, key=lambda x: (x["class_name"].lower(), x["student_name"].lower())),
        "learners_needing_support": sorted(support, key=lambda x: (x["latest_average"], x["student_name"].lower()))}


@router.get("/api/admin/schools/{school_id}/examination-analytics")
def admin_school_examination_analytics(
    school_id:int, exam_id:int|None=None, db:Session=Depends(get_db),
    admin:models.User=Depends(require_roles("administrator"))
):
    school=db.get(models.School,school_id)
    if not school: raise HTTPException(404,"School not found")
    classes=db.scalars(select(models.SchoolClass).where(
        models.SchoolClass.school_id==school_id
    ).order_by(models.SchoolClass.name,models.SchoolClass.stream)).all()
    if exam_id:
        exam=db.get(models.SchoolExam,exam_id)
        if not exam or exam.status!="published" or exam.class_id not in {x.id for x in classes}:
            raise HTTPException(404,"Published examination not found in this school")
    base = build_examination_analytics(classes, db, exam_id)
    progress = build_academic_progress_insights(school_id, classes, db)
    return {"school":{"id":school.id,"name":school.name,"county":school.county},
            **base, "academic_progress": progress}


@router.get("/api/teacher/examination-analytics")
def teacher_examination_analytics(
    class_id:int|None=None, exam_id:int|None=None, db:Session=Depends(get_db),
    teacher:models.User=Depends(require_roles("teacher"))
):
    query=select(models.SchoolClass).distinct().join(models.TeacherClassAssignment,
        models.TeacherClassAssignment.class_id==models.SchoolClass.id).where(
        models.TeacherClassAssignment.teacher_id==teacher.id)
    if class_id: query=query.where(models.SchoolClass.id==class_id)
    classes=db.scalars(query.order_by(models.SchoolClass.name)).all()
    if class_id and not classes: raise HTTPException(403,"You are not assigned to this class")
    if exam_id:
        exam=db.get(models.SchoolExam,exam_id)
        if not exam or exam.status!="published" or exam.class_id not in {x.id for x in classes}:
            raise HTTPException(404,"Published examination not found in your assigned classes")
    return {"teacher":{"id":teacher.id,"name":teacher.full_name},
            **build_examination_analytics(classes,db,exam_id)}


class LiveSessionCreate(BaseModel):
    class_id: int
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=5000)
    starts_at: datetime
    ends_at: datetime
    meeting_url: str = Field(min_length=8, max_length=1000)


class LiveSessionStatusUpdate(BaseModel):
    status: str


def validate_live_url(value: str, field_name: str):
    from urllib.parse import urlparse
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise HTTPException(422, f"{field_name} must be a valid http or https URL")
    return value.strip()


def live_session_data(session, db, student_id=None):
    teacher = db.get(models.User, session.teacher_id)
    participation = None
    if student_id is not None:
        participation = db.scalar(select(models.LiveSessionParticipation.id).where(
            models.LiveSessionParticipation.session_id == session.id,
            models.LiveSessionParticipation.student_id == student_id
        ))
    return {
        "id": session.id, "class_id": session.class_id, "title": session.title,
        "description": session.description, "starts_at": session.starts_at,
        "ends_at": session.ends_at, "meeting_url": session.meeting_url,
        "recording_url": session.recording_url, "status": session.status,
        "teacher_id": session.teacher_id, "teacher_name": teacher.full_name if teacher else "Teacher",
        "joined": bool(participation) if student_id is not None else None
    }


@router.post("/api/teacher/live-sessions", status_code=201)
def create_live_session(
    data: LiveSessionCreate, db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))
):
    school_class = db.get(models.SchoolClass, data.class_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if teacher.role == "teacher" and not db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == data.class_id,
        models.TeacherClassAssignment.teacher_id == teacher.id
    )):
        raise HTTPException(403, "You can only schedule sessions for classes you teach")
    if data.ends_at <= data.starts_at:
        raise HTTPException(422, "Session end must be after its start")
    meeting_url = validate_live_url(data.meeting_url, "meeting_url")
    session = models.LiveClassSession(
        class_id=data.class_id, teacher_id=teacher.id, title=data.title.strip(),
        description=data.description.strip(), starts_at=data.starts_at,
        ends_at=data.ends_at, meeting_url=meeting_url
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return live_session_data(session, db)


@router.get("/api/teacher/live-sessions")
def teacher_live_sessions(
    db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))
):
    query = select(models.LiveClassSession)
    if teacher.role == "teacher":
        assigned_ids = select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == teacher.id
        )
        query = query.where(models.LiveClassSession.class_id.in_(assigned_ids))
    rows = db.scalars(query.order_by(models.LiveClassSession.starts_at.desc())).all()
    return [live_session_data(item, db) for item in rows]


@router.get("/api/student/live-sessions")
def student_live_sessions(
    db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))
):
    class_ids = select(models.SchoolEnrollment.class_id).where(
        models.SchoolEnrollment.student_id == student.id
    )
    rows = db.scalars(select(models.LiveClassSession).where(
        models.LiveClassSession.class_id.in_(class_ids),
        models.LiveClassSession.status.in_(["scheduled", "live", "completed"])
    ).order_by(models.LiveClassSession.starts_at.desc())).all()
    return [live_session_data(item, db, student.id) for item in rows]


@router.get("/api/parent/students/{student_id}/live-sessions")
def parent_student_live_sessions(
    student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))
):
    linked = db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id
    ))
    if not linked:
        raise HTTPException(404, "Learner not found")
    class_ids = select(models.SchoolEnrollment.class_id).where(
        models.SchoolEnrollment.student_id == student_id
    )
    rows = db.scalars(select(models.LiveClassSession).where(
        models.LiveClassSession.class_id.in_(class_ids),
        models.LiveClassSession.status.in_(["scheduled", "live", "completed"])
    ).order_by(models.LiveClassSession.starts_at.desc())).all()
    return [live_session_data(item, db, student_id) for item in rows]


@router.patch("/api/teacher/live-sessions/{session_id}/status")
def update_live_session_status(
    session_id: int, data: LiveSessionStatusUpdate, db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))
):
    if data.status not in {"scheduled", "live", "completed", "cancelled"}:
        raise HTTPException(422, "Invalid session status")
    session = db.get(models.LiveClassSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if teacher.role == "teacher" and session.teacher_id != teacher.id:
        raise HTTPException(403, "Only the session teacher can change its status")
    session.status = data.status
    db.commit()
    db.refresh(session)
    return live_session_data(session, db)


@router.post("/api/student/live-sessions/{session_id}/join")
def record_live_session_join(
    session_id: int, db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))
):
    session = db.get(models.LiveClassSession, session_id)
    if not session or session.status not in {"scheduled", "live"}:
        raise HTTPException(404, "Available live session not found")
    enrolled = db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == session.class_id,
        models.SchoolEnrollment.student_id == student.id
    ))
    if not enrolled:
        raise HTTPException(404, "Session not found")
    record = db.scalar(select(models.LiveSessionParticipation).where(
        models.LiveSessionParticipation.session_id == session_id,
        models.LiveSessionParticipation.student_id == student.id
    ))
    if not record:
        record = models.LiveSessionParticipation(session_id=session_id, student_id=student.id)
        db.add(record)
        db.commit()
        db.refresh(record)
    return {"session_id": session_id, "joined": True, "joined_at": record.joined_at}


class AnnouncementCreate(BaseModel):
    school_id: int | None = None
    class_id: int | None = None
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=1, max_length=10000)


def announcement_visible_query(user, db):
    query = select(models.SchoolAnnouncement)
    if user.role == "administrator":
        return query
    if user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        return query.where(models.SchoolAnnouncement.school_id.in_(school_ids))
    if user.role == "teacher":
        class_ids = select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == user.id
        )
        school_ids = select(models.SchoolClass.school_id).where(models.SchoolClass.id.in_(class_ids))
        return query.where(
            models.SchoolAnnouncement.school_id.in_(school_ids),
            (models.SchoolAnnouncement.class_id.is_(None) |
             models.SchoolAnnouncement.class_id.in_(class_ids))
        )
    if user.role == "student":
        class_ids = select(models.SchoolEnrollment.class_id).where(
            models.SchoolEnrollment.student_id == user.id
        )
        school_ids = select(models.SchoolClass.school_id).where(models.SchoolClass.id.in_(class_ids))
        return query.where(
            models.SchoolAnnouncement.school_id.in_(school_ids),
            (models.SchoolAnnouncement.class_id.is_(None) |
             models.SchoolAnnouncement.class_id.in_(class_ids))
        )
    if user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True)
        )
        return query.where(models.SchoolAnnouncement.school_id.in_(school_ids))
    if user.role == "parent":
        student_ids = select(models.ParentStudentLink.student_id).where(
            models.ParentStudentLink.parent_id == user.id
        )
        class_ids = select(models.SchoolEnrollment.class_id).where(
            models.SchoolEnrollment.student_id.in_(student_ids)
        )
        school_ids = select(models.SchoolClass.school_id).where(models.SchoolClass.id.in_(class_ids))
        return query.where(
            models.SchoolAnnouncement.school_id.in_(school_ids),
            (models.SchoolAnnouncement.class_id.is_(None) |
             models.SchoolAnnouncement.class_id.in_(class_ids))
        )
    raise HTTPException(403, "Announcements are not available for this role")


def announcement_data(item, db, user):
    school = db.get(models.School, item.school_id)
    school_class = db.get(models.SchoolClass, item.class_id) if item.class_id else None
    author = db.get(models.User, item.author_id)
    read = db.scalar(select(models.AnnouncementRead.id).where(
        models.AnnouncementRead.announcement_id == item.id,
        models.AnnouncementRead.user_id == user.id
    ))
    return {
        "id": item.id, "school_id": item.school_id,
        "school_name": school.name if school else "",
        "class_id": item.class_id,
        "class_name": (school_class.name + (" " + school_class.stream if school_class.stream else "")) if school_class else None,
        "title": item.title, "body": item.body, "author_id": item.author_id,
        "author_name": author.full_name if author else "School staff",
        "published_at": item.published_at, "is_read": bool(read)
    }


@router.post("/api/announcements", status_code=201)
def create_announcement(
    data: AnnouncementCreate, db: Session = Depends(get_db),
    author: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))
):
    school_class = db.get(models.SchoolClass, data.class_id) if data.class_id else None
    if author.role == "teacher":
        if not school_class:
            raise HTTPException(422, "Teachers must target one of their assigned classes")
        assigned = db.scalar(select(models.TeacherClassAssignment.id).where(
            models.TeacherClassAssignment.class_id == school_class.id,
            models.TeacherClassAssignment.teacher_id == author.id
        ))
        if not assigned:
            raise HTTPException(403, "You can only announce to classes you teach")
        school_id = school_class.school_id
    else:
        school_id = data.school_id
        if not school_id:
            raise HTTPException(422, "school_id is required for school administrators")
        school = db.get(models.School, school_id)
        if not school or not school.is_active:
            raise HTTPException(404, "Active school not found")
        if author.role == "school_admin":
            membership = db.scalar(select(models.SchoolAdminMembership.id).where(
                models.SchoolAdminMembership.school_id == school_id,
                models.SchoolAdminMembership.user_id == author.id,
                models.SchoolAdminMembership.is_active.is_(True)))
            if not membership:
                raise HTTPException(403, "You do not administer this school")
        if data.class_id and (not school_class or school_class.school_id != school_id):
            raise HTTPException(422, "The selected class must belong to the selected school")
    item = models.SchoolAnnouncement(
        school_id=school_id, class_id=school_class.id if school_class else None,
        author_id=author.id, title=data.title.strip(), body=data.body.strip()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return announcement_data(item, db, author)


@router.get("/api/announcements")
def list_announcements(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("administrator", "teacher", "student", "parent", "school_admin"))
):
    rows = db.scalars(announcement_visible_query(user, db).order_by(
        models.SchoolAnnouncement.published_at.desc()
    ).limit(200)).all()
    return [announcement_data(item, db, user) for item in rows]


@router.post("/api/announcements/{announcement_id}/read")
def mark_announcement_read(
    announcement_id: int, db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("administrator", "teacher", "student", "parent", "school_admin"))
):
    item = db.scalar(announcement_visible_query(user, db).where(
        models.SchoolAnnouncement.id == announcement_id
    ))
    if not item:
        raise HTTPException(404, "Announcement not found")
    receipt = db.scalar(select(models.AnnouncementRead).where(
        models.AnnouncementRead.announcement_id == announcement_id,
        models.AnnouncementRead.user_id == user.id
    ))
    if not receipt:
        receipt = models.AnnouncementRead(announcement_id=announcement_id, user_id=user.id)
        db.add(receipt)
        db.commit()
        db.refresh(receipt)
    return {"announcement_id": announcement_id, "is_read": True, "read_at": receipt.read_at}


class TimetableEntryCreate(BaseModel):
    term_id: int = Field(gt=0)
    class_id: int = Field(gt=0)
    subject: str = Field(min_length=2, max_length=120)
    teacher_id: int = Field(gt=0)
    weekday: int = Field(ge=0, le=6)
    start_time: str = Field(pattern="^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    end_time: str = Field(pattern="^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    room: str = Field(default="", max_length=120)


class TimetableStatusUpdate(BaseModel):
    status: str = Field(pattern="^(published|cancelled)$")


def timetable_entry_data(item, db):
    school_class = db.get(models.SchoolClass, item.class_id)
    term = db.get(models.AcademicTerm, item.term_id)
    teacher = db.get(models.User, item.teacher_id)
    school = db.get(models.School, school_class.school_id) if school_class else None
    return {
        "id": item.id, "term_id": item.term_id, "term_name": term.name if term else "",
        "academic_year": term.academic_year if term else "",
        "school_id": school.id if school else None, "school_name": school.name if school else "",
        "class_id": item.class_id,
        "class_name": (school_class.name + (" " + school_class.stream if school_class.stream else "")) if school_class else "",
        "subject": item.subject, "teacher_id": item.teacher_id,
        "teacher_name": teacher.full_name if teacher else "Unassigned",
        "weekday": item.weekday, "weekday_name": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][item.weekday],
        "start_time": item.start_time, "end_time": item.end_time, "room": item.room,
        "status": item.status
    }


@router.post("/api/admin/timetable", status_code=201)
def create_timetable_entry(
    data: TimetableEntryCreate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator", "school_admin"))
):
    school_class = db.get(models.SchoolClass, data.class_id)
    term = db.get(models.AcademicTerm, data.term_id)
    teacher = db.get(models.User, data.teacher_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if admin.role == "school_admin":
        membership = db.scalar(select(models.SchoolAdminMembership.id).where(
            models.SchoolAdminMembership.school_id == school_class.school_id,
            models.SchoolAdminMembership.user_id == admin.id,
            models.SchoolAdminMembership.is_active.is_(True)))
        if not membership:
            raise HTTPException(403, "You do not administer this school")
    if not term or term.school_id != school_class.school_id or term.academic_year != school_class.academic_year:
        raise HTTPException(422, "Choose an academic term for this class and academic year")
    if term.status != "open":
        raise HTTPException(409, "Timetable changes are only allowed while the academic term is open")
    if not teacher or teacher.role != "teacher" or not teacher.is_active:
        raise HTTPException(422, "Choose an active teacher account")
    subject = data.subject.strip()
    assignment = db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == school_class.id,
        models.TeacherClassAssignment.teacher_id == teacher.id,
        func.lower(models.TeacherClassAssignment.subject) == subject.lower()
    ))
    if not assignment:
        raise HTTPException(422, "The teacher must be assigned to this class and subject")
    if datetime.strptime(data.end_time, "%H:%M").time() <= datetime.strptime(data.start_time, "%H:%M").time():
        raise HTTPException(422, "End time must be later than start time")
    start_min = int(data.start_time[:2]) * 60 + int(data.start_time[3:])
    end_min = int(data.end_time[:2]) * 60 + int(data.end_time[3:])
    conflicts = db.scalars(select(models.TimetableEntry).join(
        models.SchoolClass, models.SchoolClass.id == models.TimetableEntry.class_id
    ).where(
        models.TimetableEntry.term_id == term.id,
        models.TimetableEntry.weekday == data.weekday,
        models.TimetableEntry.status != "cancelled",
        models.TimetableEntry.start_time < data.end_time,
        models.TimetableEntry.end_time > data.start_time
    )).all()
    for existing in conflicts:
        same_class = existing.class_id == school_class.id
        same_teacher = existing.teacher_id == teacher.id
        same_room = bool(data.room.strip()) and existing.room.strip().casefold() == data.room.strip().casefold() and existing.class_id != school_class.id
        if same_class:
            raise HTTPException(409, "Class timetable clash: this class already has a lesson during that time")
        if same_teacher:
            raise HTTPException(409, "Teacher timetable clash: this teacher is already scheduled")
        existing_class = db.get(models.SchoolClass, existing.class_id)
        if same_room and existing_class and existing_class.school_id == school_class.school_id:
            raise HTTPException(409, "Room timetable clash: this room is already booked")
    item = models.TimetableEntry(
        term_id=term.id, class_id=school_class.id, subject=subject, teacher_id=teacher.id,
        weekday=data.weekday, start_time=data.start_time, end_time=data.end_time,
        room=data.room.strip(), status="draft", created_by=admin.id
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return timetable_entry_data(item, db)


@router.get("/api/timetable")
def list_timetable(
    term_id: int | None = None, db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("administrator", "teacher", "student", "parent", "school_admin"))
):
    query = select(models.TimetableEntry).where(models.TimetableEntry.status == "published")
    if user.role == "administrator":
        query = select(models.TimetableEntry)
    elif user.role == "teacher":
        class_ids = select(models.TeacherClassAssignment.class_id).where(models.TeacherClassAssignment.teacher_id == user.id)
        query = query.where(models.TimetableEntry.class_id.in_(class_ids))
    elif user.role == "student":
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id == user.id)
        query = query.where(models.TimetableEntry.class_id.in_(class_ids))
    elif user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        query = query.where(models.TimetableEntry.class_id.in_(class_ids))
    else:
        student_ids = select(models.ParentStudentLink.student_id).where(models.ParentStudentLink.parent_id == user.id)
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id.in_(student_ids))
        query = query.where(models.TimetableEntry.class_id.in_(class_ids))
    if term_id:
        query = query.where(models.TimetableEntry.term_id == term_id)
    rows = db.scalars(query.order_by(
        models.TimetableEntry.weekday, models.TimetableEntry.start_time, models.TimetableEntry.id
    )).all()
    return [timetable_entry_data(item, db) for item in rows]


@router.patch("/api/admin/timetable/{entry_id}/status")
def update_timetable_status(
    entry_id: int, data: TimetableStatusUpdate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    item = db.get(models.TimetableEntry, entry_id)
    if not item:
        raise HTTPException(404, "Timetable entry not found")
    term = db.get(models.AcademicTerm, item.term_id)
    if not term or term.status != "open":
        raise HTTPException(409, "Only open-term timetable entries can be changed")
    if data.status == "published":
        conflicts = db.scalars(select(models.TimetableEntry).where(
            models.TimetableEntry.term_id == item.term_id,
            models.TimetableEntry.weekday == item.weekday,
            models.TimetableEntry.id != item.id,
            models.TimetableEntry.status != "cancelled",
            models.TimetableEntry.start_time < item.end_time,
            models.TimetableEntry.end_time > item.start_time
        )).all()
        for existing in conflicts:
            if existing.class_id == item.class_id:
                raise HTTPException(409, "Class timetable clash: this class already has a lesson during that time")
            if existing.teacher_id == item.teacher_id:
                raise HTTPException(409, "Teacher timetable clash: this teacher is already scheduled")
            if item.room.strip() and existing.room.strip().casefold() == item.room.strip().casefold():
                existing_class = db.get(models.SchoolClass, existing.class_id)
                item_class = db.get(models.SchoolClass, item.class_id)
                if existing_class and item_class and existing_class.school_id == item_class.school_id:
                    raise HTTPException(409, "Room timetable clash: this room is already booked")
    item.status = data.status
    db.commit()
    db.refresh(item)
    return timetable_entry_data(item, db)


class TimetableEntryUpdate(TimetableEntryCreate):
    pass


class TeacherSubstitutionCreate(BaseModel):
    effective_date: date
    substitute_teacher_id: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)


class CalendarEventCreate(BaseModel):
    school_id: int = Field(gt=0)
    class_id: int | None = Field(default=None, gt=0)
    term_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=5000)
    event_type: str = Field(pattern="^(assembly|sports|examination|meeting|holiday|school_event)$")
    event_date: date
    start_time: str = Field(default="", pattern="^$|^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    end_time: str = Field(default="", pattern="^$|^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    venue: str = Field(default="", max_length=160)


class CalendarEventStatusUpdate(BaseModel):
    status: str = Field(pattern="^(published|cancelled)$")


def _validate_timetable_fields(data, db, exclude_id=None):
    school_class = db.get(models.SchoolClass, data.class_id)
    term = db.get(models.AcademicTerm, data.term_id)
    teacher = db.get(models.User, data.teacher_id)
    if not school_class:
        raise HTTPException(404, "Class not found")
    if not term or term.school_id != school_class.school_id or term.academic_year != school_class.academic_year:
        raise HTTPException(422, "Choose an academic term for this class and academic year")
    if term.status != "open":
        raise HTTPException(409, "Timetable changes are only allowed while the academic term is open")
    if not teacher or teacher.role != "teacher" or not teacher.is_active:
        raise HTTPException(422, "Choose an active teacher account")
    subject = data.subject.strip()
    assignment = db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == school_class.id,
        models.TeacherClassAssignment.teacher_id == teacher.id,
        func.lower(models.TeacherClassAssignment.subject) == subject.lower()
    ))
    if not assignment:
        raise HTTPException(422, "The teacher must be assigned to this class and subject")
    if datetime.strptime(data.end_time, "%H:%M").time() <= datetime.strptime(data.start_time, "%H:%M").time():
        raise HTTPException(422, "End time must be later than start time")
    query = select(models.TimetableEntry).where(
        models.TimetableEntry.term_id == term.id,
        models.TimetableEntry.weekday == data.weekday,
        models.TimetableEntry.status != "cancelled",
        models.TimetableEntry.start_time < data.end_time,
        models.TimetableEntry.end_time > data.start_time
    )
    if exclude_id:
        query = query.where(models.TimetableEntry.id != exclude_id)
    for existing in db.scalars(query).all():
        if existing.class_id == school_class.id:
            raise HTTPException(409, "Class timetable clash: this class already has a lesson during that time")
        if existing.teacher_id == teacher.id:
            raise HTTPException(409, "Teacher timetable clash: this teacher is already scheduled")
        other_class = db.get(models.SchoolClass, existing.class_id)
        if data.room.strip() and existing.room.strip().casefold() == data.room.strip().casefold() and other_class and other_class.school_id == school_class.school_id:
            raise HTTPException(409, "Room timetable clash: this room is already booked")
    return school_class, term, teacher, subject


def _timetable_snapshot(item):
    return {"term_id":item.term_id, "class_id":item.class_id, "subject":item.subject,
            "teacher_id":item.teacher_id, "weekday":item.weekday, "start_time":item.start_time,
            "end_time":item.end_time, "room":item.room, "status":item.status}


@router.patch("/api/admin/timetable/{entry_id}")
def edit_timetable_entry(
    entry_id: int, data: TimetableEntryUpdate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    item = db.get(models.TimetableEntry, entry_id)
    if not item:
        raise HTTPException(404, "Timetable entry not found")
    if item.status == "cancelled":
        raise HTTPException(409, "Cancelled timetable entries cannot be edited")
    if db.scalar(select(models.TeacherSubstitution.id).where(
        models.TeacherSubstitution.timetable_entry_id == item.id
    )):
        raise HTTPException(409, "This lesson has substitution history; create a new timetable slot instead of rewriting it")
    school_class, term, teacher, subject = _validate_timetable_fields(data, db, item.id)
    db.add(models.TimetableChange(timetable_entry_id=item.id,
        previous_json=json.dumps(_timetable_snapshot(item)), changed_by=admin.id))
    item.term_id, item.class_id, item.subject = term.id, school_class.id, subject
    item.teacher_id, item.weekday = teacher.id, data.weekday
    item.start_time, item.end_time, item.room = data.start_time, data.end_time, data.room.strip()
    db.commit()
    db.refresh(item)
    return {**timetable_entry_data(item, db), "change_recorded": True}


@router.get("/api/admin/timetable/{entry_id}/history")
def timetable_entry_history(
    entry_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    if not db.get(models.TimetableEntry, entry_id):
        raise HTTPException(404, "Timetable entry not found")
    rows = db.scalars(select(models.TimetableChange).where(
        models.TimetableChange.timetable_entry_id == entry_id
    ).order_by(models.TimetableChange.changed_at.desc())).all()
    return [{"id":row.id, "previous":json.loads(row.previous_json), "changed_at":row.changed_at,
             "changed_by":db.get(models.User, row.changed_by).full_name} for row in rows]


def substitution_data(item, db):
    entry = db.get(models.TimetableEntry, item.timetable_entry_id)
    school_class = db.get(models.SchoolClass, entry.class_id) if entry else None
    return {"id":item.id, "timetable_entry_id":item.timetable_entry_id,
        "effective_date":item.effective_date, "class_id":entry.class_id if entry else None,
        "class_name":(school_class.name + (" " + school_class.stream if school_class and school_class.stream else "")) if school_class else "",
        "subject":entry.subject if entry else "", "start_time":entry.start_time if entry else "",
        "end_time":entry.end_time if entry else "",
        "original_teacher":db.get(models.User, item.original_teacher_id).full_name,
        "substitute_teacher":db.get(models.User, item.substitute_teacher_id).full_name,
        "reason":item.reason}


@router.post("/api/admin/timetable/{entry_id}/substitutions", status_code=201)
def create_teacher_substitution(
    entry_id: int, data: TeacherSubstitutionCreate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    entry = db.get(models.TimetableEntry, entry_id)
    if not entry or entry.status != "published":
        raise HTTPException(404, "Published timetable lesson not found")
    term = db.get(models.AcademicTerm, entry.term_id)
    if not term or term.status != "open" or not (term.start_date <= data.effective_date <= term.end_date):
        raise HTTPException(422, "Substitution date must fall inside the lesson's open academic term")
    if data.effective_date.weekday() != entry.weekday:
        raise HTTPException(422, "Substitution date must match the lesson's weekday")
    substitute = db.get(models.User, data.substitute_teacher_id)
    if not substitute or substitute.role != "teacher" or not substitute.is_active or substitute.id == entry.teacher_id:
        raise HTTPException(422, "Choose a different active teacher account")
    assigned = db.scalar(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == entry.class_id,
        models.TeacherClassAssignment.teacher_id == substitute.id,
        func.lower(models.TeacherClassAssignment.subject) == entry.subject.lower()))
    if not assigned:
        raise HTTPException(422, "Substitute must be assigned to this class and subject")
    if db.scalar(select(models.TeacherSubstitution).where(
        models.TeacherSubstitution.timetable_entry_id == entry.id,
        models.TeacherSubstitution.effective_date == data.effective_date)):
        raise HTTPException(409, "A substitution is already recorded for this lesson and date")
    conflicts = db.scalars(select(models.TimetableEntry).where(
        models.TimetableEntry.term_id == entry.term_id,
        models.TimetableEntry.weekday == entry.weekday,
        models.TimetableEntry.status == "published",
        models.TimetableEntry.id != entry.id,
        models.TimetableEntry.start_time < entry.end_time,
        models.TimetableEntry.end_time > entry.start_time)).all()
    for other in conflicts:
        if other.teacher_id == substitute.id:
            raise HTTPException(409, "Substitute teacher has another class at this time")
        other_sub = db.scalar(select(models.TeacherSubstitution).where(
            models.TeacherSubstitution.timetable_entry_id == other.id,
            models.TeacherSubstitution.effective_date == data.effective_date))
        if other_sub and other_sub.substitute_teacher_id == substitute.id:
            raise HTTPException(409, "Substitute teacher is already covering another class at this time")
    item = models.TeacherSubstitution(timetable_entry_id=entry.id,
        effective_date=data.effective_date, original_teacher_id=entry.teacher_id,
        substitute_teacher_id=substitute.id, reason=data.reason.strip(), created_by=admin.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return substitution_data(item, db)


@router.get("/api/timetable/substitutions")
def list_teacher_substitutions(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("administrator", "teacher", "student", "parent", "school_admin"))
):
    query = select(models.TeacherSubstitution)
    if user.role == "teacher":
        class_ids = select(models.TeacherClassAssignment.class_id).where(models.TeacherClassAssignment.teacher_id == user.id)
        query = query.join(models.TimetableEntry).where(
            models.TimetableEntry.class_id.in_(class_ids) |
            (models.TeacherSubstitution.substitute_teacher_id == user.id))
    elif user.role == "student":
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id == user.id)
        query = query.join(models.TimetableEntry).where(models.TimetableEntry.class_id.in_(class_ids))
    elif user.role == "parent":
        student_ids = select(models.ParentStudentLink.student_id).where(models.ParentStudentLink.parent_id == user.id)
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id.in_(student_ids))
        query = query.join(models.TimetableEntry).where(models.TimetableEntry.class_id.in_(class_ids))
    elif user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        class_ids = select(models.SchoolClass.id).where(models.SchoolClass.school_id.in_(school_ids))
        query = query.join(models.TimetableEntry).where(models.TimetableEntry.class_id.in_(class_ids))
    rows = db.scalars(query.order_by(models.TeacherSubstitution.effective_date,
        models.TeacherSubstitution.id)).all()
    return [substitution_data(item, db) for item in rows]


def calendar_event_data(item, db):
    school = db.get(models.School, item.school_id)
    school_class = db.get(models.SchoolClass, item.class_id) if item.class_id else None
    return {"id":item.id, "school_id":item.school_id, "school_name":school.name if school else "",
        "class_id":item.class_id,
        "class_name":(school_class.name + (" " + school_class.stream if school_class and school_class.stream else "")) if school_class else "Whole school",
        "term_id":item.term_id, "title":item.title, "description":item.description,
        "event_type":item.event_type, "event_date":item.event_date,
        "start_time":item.start_time, "end_time":item.end_time,
        "venue":item.venue, "status":item.status}


def calendar_visible_query(user, db):
    query = select(models.SchoolCalendarEvent)
    if user.role == "administrator":
        return query
    if user.role == "school_admin":
        school_ids = select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))
        return query.where(models.SchoolCalendarEvent.school_id.in_(school_ids))
    if user.role == "teacher":
        class_ids = select(models.TeacherClassAssignment.class_id).where(models.TeacherClassAssignment.teacher_id == user.id)
    elif user.role == "student":
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id == user.id)
    else:
        student_ids = select(models.ParentStudentLink.student_id).where(models.ParentStudentLink.parent_id == user.id)
        class_ids = select(models.SchoolEnrollment.class_id).where(models.SchoolEnrollment.student_id.in_(student_ids))
    school_ids = select(models.SchoolClass.school_id).where(models.SchoolClass.id.in_(class_ids))
    return query.where(models.SchoolCalendarEvent.status == "published",
        models.SchoolCalendarEvent.school_id.in_(school_ids),
        (models.SchoolCalendarEvent.class_id.is_(None) | models.SchoolCalendarEvent.class_id.in_(class_ids)))


@router.post("/api/admin/calendar/events", status_code=201)
def create_calendar_event(
    data: CalendarEventCreate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator", "school_admin"))
):
    school = db.get(models.School, data.school_id)
    term = db.get(models.AcademicTerm, data.term_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    if admin.role == "school_admin":
        membership = db.scalar(select(models.SchoolAdminMembership.id).where(
            models.SchoolAdminMembership.school_id == school.id,
            models.SchoolAdminMembership.user_id == admin.id,
            models.SchoolAdminMembership.is_active.is_(True)))
        if not membership:
            raise HTTPException(403, "You do not administer this school")
    if not term or term.school_id != school.id or not (term.start_date <= data.event_date <= term.end_date):
        raise HTTPException(422, "Event date must fall within the selected school's academic term")
    if term.status != "open":
        raise HTTPException(409, "Calendar events can only be created in an open term")
    if data.class_id:
        school_class = db.get(models.SchoolClass, data.class_id)
        if not school_class or school_class.school_id != school.id or school_class.academic_year != term.academic_year:
            raise HTTPException(422, "Selected class must belong to this school and academic year")
    if bool(data.start_time) != bool(data.end_time):
        raise HTTPException(422, "Provide both start and end times, or leave both blank")
    if data.start_time and data.end_time and data.end_time <= data.start_time:
        raise HTTPException(422, "Event end time must be later than start time")
    item = models.SchoolCalendarEvent(school_id=school.id, class_id=data.class_id,
        term_id=term.id, title=data.title.strip(), description=data.description.strip(),
        event_type=data.event_type, event_date=data.event_date, start_time=data.start_time,
        end_time=data.end_time, venue=data.venue.strip(), status="draft", created_by=admin.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return calendar_event_data(item, db)


@router.get("/api/calendar/events")
def list_calendar_events(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("administrator", "teacher", "student", "parent", "school_admin"))
):
    rows = db.scalars(calendar_visible_query(user, db).order_by(
        models.SchoolCalendarEvent.event_date, models.SchoolCalendarEvent.start_time)).all()
    return [calendar_event_data(item, db) for item in rows]


@router.patch("/api/admin/calendar/events/{event_id}/status")
def update_calendar_event_status(
    event_id: int, data: CalendarEventStatusUpdate, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))
):
    item = db.get(models.SchoolCalendarEvent, event_id)
    if not item:
        raise HTTPException(404, "Calendar event not found")
    term = db.get(models.AcademicTerm, item.term_id)
    if not term or term.status != "open":
        raise HTTPException(409, "Only open-term calendar events can be changed")
    item.status = data.status
    db.commit()
    db.refresh(item)
    return calendar_event_data(item, db)


# CBC competency outcomes and learner evidence portfolios.
class CompetencyOutcomeCreate(BaseModel):
    class_level: str = Field(min_length=1, max_length=80)
    learning_area: str = Field(min_length=1, max_length=120)
    strand: str = Field(default="", max_length=160)
    sub_strand: str = Field(default="", max_length=160)
    outcome: str = Field(min_length=8, max_length=3000)

class CompetencyAssessmentCreate(BaseModel):
    student_id: int = Field(gt=0)
    achievement_level: str = Field(pattern="^(exceeding|meeting|approaching|emerging)$")
    evidence: str = Field(min_length=5, max_length=5000)
    assessed_on: date | None = None

def competency_outcome_data(item):
    return {"id": item.id, "school_id": item.school_id, "class_level": item.class_level,
        "learning_area": item.learning_area, "strand": item.strand, "sub_strand": item.sub_strand,
        "outcome": item.outcome, "is_active": item.is_active}

def competency_assessment_data(item, db):
    outcome = db.get(models.CompetencyOutcome, item.outcome_id)
    teacher = db.get(models.User, item.teacher_id)
    return {"id": item.id, "outcome_id": item.outcome_id, "class_id": item.class_id,
        "student_id": item.student_id, "teacher_name": teacher.full_name if teacher else "",
        "learning_area": outcome.learning_area if outcome else "",
        "strand": outcome.strand if outcome else "", "sub_strand": outcome.sub_strand if outcome else "",
        "outcome": outcome.outcome if outcome else "", "achievement_level": item.achievement_level,
        "evidence": item.evidence, "assessed_on": item.assessed_on, "created_at": item.created_at}

def teacher_can_assess_class(user, class_id, db, learning_area=None):
    if user.role == "administrator":
        return True
    if user.role != "teacher":
        return False
    assignments = db.scalars(select(models.TeacherClassAssignment).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == user.id)).all()
    if not assignments:
        return False
    return learning_area is None or any(not a.subject or a.subject.strip().lower() == learning_area.strip().lower() for a in assignments)

@router.get("/api/admin/schools/{school_id}/competencies")
def list_school_competencies(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    rows = db.scalars(select(models.CompetencyOutcome).where(
        models.CompetencyOutcome.school_id == school_id,
        models.CompetencyOutcome.is_active == True).order_by(
        models.CompetencyOutcome.class_level, models.CompetencyOutcome.learning_area,
        models.CompetencyOutcome.strand, models.CompetencyOutcome.sub_strand)).all()
    return [competency_outcome_data(x) for x in rows]

@router.post("/api/admin/schools/{school_id}/competencies", status_code=201)
def create_school_competency(school_id: int, data: CompetencyOutcomeCreate,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    item = models.CompetencyOutcome(school_id=school_id, class_level=data.class_level.strip(),
        learning_area=data.learning_area.strip(), strand=data.strand.strip(),
        sub_strand=data.sub_strand.strip(), outcome=data.outcome.strip(), created_by=admin.id)
    db.add(item)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, "This competency outcome already exists for the school and class level")
    db.refresh(item)
    return competency_outcome_data(item)

@router.get("/api/teacher/classes/{class_id}/competencies")
def teacher_class_competencies(class_id: int, db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("teacher", "administrator"))):
    cls = db.get(models.SchoolClass, class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    if user.role == "teacher" and not teacher_can_assess_class(user, class_id, db):
        raise HTTPException(403, "You are not assigned to this class")
    rows = db.scalars(select(models.CompetencyOutcome).where(
        models.CompetencyOutcome.school_id == cls.school_id,
        models.CompetencyOutcome.class_level == cls.level,
        models.CompetencyOutcome.is_active == True).order_by(
        models.CompetencyOutcome.learning_area, models.CompetencyOutcome.strand)).all()
    return [competency_outcome_data(x) for x in rows]

@router.post("/api/teacher/classes/{class_id}/competencies/{outcome_id}/assessments", status_code=201)
def create_competency_assessment(class_id: int, outcome_id: int, data: CompetencyAssessmentCreate,
    db: Session = Depends(get_db), user: models.User = Depends(require_roles("teacher", "administrator"))):
    cls = db.get(models.SchoolClass, class_id)
    outcome = db.get(models.CompetencyOutcome, outcome_id)
    if not cls or not outcome or outcome.school_id != cls.school_id or outcome.class_level != cls.level or not outcome.is_active:
        raise HTTPException(404, "Competency outcome not found for this class")
    if not teacher_can_assess_class(user, class_id, db, outcome.learning_area):
        raise HTTPException(403, "You are not assigned to teach this learning area in this class")
    if not db.scalar(select(models.SchoolEnrollment.id).where(
        models.SchoolEnrollment.class_id == class_id,
        models.SchoolEnrollment.student_id == data.student_id)):
        raise HTTPException(404, "Learner is not enrolled in this class")
    student = db.get(models.User, data.student_id)
    if not student or student.role != "student" or not student.is_active:
        raise HTTPException(404, "Learner not found")
    item = models.CompetencyAssessment(outcome_id=outcome_id, class_id=class_id,
        student_id=data.student_id, teacher_id=user.id, achievement_level=data.achievement_level,
        evidence=data.evidence.strip(), assessed_on=data.assessed_on or date.today())
    db.add(item)
    db.commit()
    db.refresh(item)
    return competency_assessment_data(item, db)

def learner_competency_portfolio(student_id, db):
    rows = db.scalars(select(models.CompetencyAssessment).where(
        models.CompetencyAssessment.student_id == student_id).order_by(
        models.CompetencyAssessment.assessed_on.desc(), models.CompetencyAssessment.created_at.desc())).all()
    return [competency_assessment_data(x, db) for x in rows]

@router.get("/api/student/competencies")
def student_competency_portfolio(db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))):
    return learner_competency_portfolio(student.id, db)

@router.get("/api/parent/students/{student_id}/competencies")
def parent_competency_portfolio(student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))):
    if not db.scalar(select(models.ParentStudentLink.id).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id)):
        raise HTTPException(404, "Learner not found")
    return learner_competency_portfolio(student_id, db)

@router.get("/api/teacher/classes/{class_id}/competency-assessments")
def teacher_class_competency_assessments(class_id: int, db: Session = Depends(get_db),
    user: models.User = Depends(require_roles("teacher", "administrator"))):
    cls = db.get(models.SchoolClass, class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    if user.role == "teacher" and not teacher_can_assess_class(user, class_id, db):
        raise HTTPException(403, "You are not assigned to this class")
    rows = db.scalars(select(models.CompetencyAssessment).where(
        models.CompetencyAssessment.class_id == class_id).order_by(
        models.CompetencyAssessment.assessed_on.desc()).limit(500)).all()
    return [competency_assessment_data(x, db) for x in rows]


class StudentDocumentCreate(BaseModel):
    file_id: int
    title: str = Field(min_length=2, max_length=180)
    document_type: str = Field(pattern="^(birth_certificate|identity_document|previous_report|medical_record|transfer_letter|other)$")


@router.post("/api/admin/students/{student_id}/documents", status_code=201)
def register_student_document(student_id: int, data: StudentDocumentCreate,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    profile_access(db, student_id, admin)
    asset = db.get(models.FileAsset, data.file_id)
    if not asset or not asset.is_uploaded or asset.purpose != "student_document" or asset.uploader_id != admin.id:
        raise HTTPException(404, "Uploaded learner document not found")
    if db.scalar(select(models.StudentDocument).where(models.StudentDocument.file_id == asset.id)):
        raise HTTPException(409, "This uploaded file is already linked to a learner record")
    record = models.StudentDocument(student_id=student_id, file_id=asset.id,
        title=data.title.strip(), document_type=data.document_type, uploaded_by=admin.id)
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, "file_id": asset.id, "title": record.title,
        "document_type": record.document_type, "original_name": asset.original_name,
        "content_type": asset.content_type, "size_bytes": asset.size_bytes, "created_at": record.created_at}


@router.get("/api/admin/students/{student_id}/documents")
def list_student_documents(student_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    profile_access(db, student_id, admin)
    rows = db.execute(select(models.StudentDocument, models.FileAsset)
        .join(models.FileAsset, models.FileAsset.id == models.StudentDocument.file_id)
        .where(models.StudentDocument.student_id == student_id)
        .order_by(models.StudentDocument.created_at.desc())).all()
    return [{"id": doc.id, "file_id": asset.id, "title": doc.title,
        "document_type": doc.document_type, "original_name": asset.original_name,
        "content_type": asset.content_type, "size_bytes": asset.size_bytes,
        "created_at": doc.created_at} for doc, asset in rows]


@router.get("/api/admin/students/{student_id}/profile-history")
def student_profile_history(student_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    profile_access(db, student_id, admin)
    rows = db.execute(select(models.StudentProfileChange, models.User)
        .join(models.User, models.User.id == models.StudentProfileChange.changed_by)
        .where(models.StudentProfileChange.student_id == student_id)
        .order_by(models.StudentProfileChange.changed_at.desc())
        .limit(200)).all()
    return [{"id": change.id, "field_name": change.field_name,
        "old_value": change.old_value, "new_value": change.new_value,
        "changed_by": actor.full_name, "changed_at": change.changed_at}
        for change, actor in rows]


# Learner intervention and academic recovery management
class InterventionPlanCreate(BaseModel):
    class_id: int
    student_id: int
    subject: str = Field(default="", max_length=120)
    focus_area: str = Field(min_length=2, max_length=180)
    target_average: float | None = Field(default=None, ge=0, le=100)
    goal: str = Field(min_length=5, max_length=5000)
    support_strategy: str = Field(default="", max_length=8000)
    review_date: date


class InterventionActivityCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    instructions: str = Field(default="", max_length=5000)
    due_date: date


class InterventionActivityUpdate(BaseModel):
    status: str
    completion_note: str = Field(default="", max_length=2000)

class InterventionReviewCreate(BaseModel):
    meeting_date: date
    status: str = "scheduled"
    outcome: str = ""
    progress_summary: str = Field(default="", max_length=5000)
    agreed_actions: str = Field(default="", max_length=5000)
    next_review_date: date | None = None

class SchoolFeeChargeCreate(BaseModel):
    class_id: int | None = None
    academic_year: str = Field(min_length=4, max_length=12)
    term_name: str = Field(default="", max_length=40)
    description: str = Field(min_length=2, max_length=180)
    amount_kes: int = Field(gt=0, le=10000000)
    due_date: date


class StudentFeePaymentCreate(BaseModel):
    receipt_number: str = Field(min_length=3, max_length=60)
    amount_kes: int = Field(gt=0, le=10000000)
    payment_method: str
    transaction_reference: str = Field(default="", max_length=100)
    payer_name: str = Field(default="", max_length=160)
    notes: str = Field(default="", max_length=1000)



def _intervention_baseline(class_id, student_id, db, approved_after=None):
    query = select(models.TermReportCardRecord).join(
        models.AcademicTerm, models.AcademicTerm.id == models.TermReportCardRecord.term_id
    ).where(
        models.TermReportCardRecord.class_id == class_id,
        models.TermReportCardRecord.student_id == student_id,
        models.TermReportCardRecord.status == "approved"
    )
    if approved_after is not None:
        query = query.where(models.TermReportCardRecord.approved_at > approved_after)
    records = db.scalars(query.order_by(models.AcademicTerm.end_date.desc(), models.TermReportCardRecord.approved_at.desc())).all()
    for record in records:
        try:
            snapshot = json.loads(record.snapshot_json or "{}")
            value = (snapshot.get("summary") or {}).get("average_percentage")
            if value is not None:
                return float(value)
            rows = [x.get("average_percentage") for x in snapshot.get("subjects", []) if x.get("average_percentage") is not None]
            if rows:
                return round(sum(float(x) for x in rows) / len(rows), 1)
        except (TypeError, ValueError):
            continue
    return None


def _intervention_data(plan, db, include_draft=True):
    student = db.get(models.User, plan.student_id)
    cls = db.get(models.SchoolClass, plan.class_id)
    activities = db.scalars(select(models.LearnerInterventionActivity).where(
        models.LearnerInterventionActivity.plan_id == plan.id
    ).order_by(models.LearnerInterventionActivity.due_date, models.LearnerInterventionActivity.id)).all()
    latest = _intervention_baseline(plan.class_id, plan.student_id, db, plan.created_at)
    return {
        "id": plan.id, "school_id": plan.school_id, "class_id": plan.class_id,
        "class_name": cls.name if cls else "", "student_id": plan.student_id,
        "student_name": student.full_name if student else "Learner",
        "subject": plan.subject, "focus_area": plan.focus_area,
        "baseline_average": plan.baseline_average, "target_average": plan.target_average,
        "latest_approved_average": latest,
        "change_from_baseline": round(latest - plan.baseline_average, 1) if latest is not None and plan.baseline_average is not None else None,
        "goal": plan.goal, "support_strategy": plan.support_strategy,
        "review_date": plan.review_date, "status": plan.status,
        "created_at": plan.created_at, "approved_at": plan.approved_at,
        "overdue_review": plan.status == "active" and plan.review_date < date.today(),
        "overdue_activities": sum(1 for a in activities if a.status == "pending" and a.due_date < date.today()),
        "activities": [{"id": a.id, "title": a.title, "instructions": a.instructions,
            "due_date": a.due_date, "status": a.status, "completion_note": a.completion_note,
            "completed_at": a.completed_at} for a in activities],
        "reviews": [{"id": r.id, "meeting_date": r.meeting_date, "status": r.status,
            "outcome": r.outcome, "progress_summary": r.progress_summary,
            "agreed_actions": r.agreed_actions, "next_review_date": r.next_review_date}
            for r in db.scalars(select(models.LearnerInterventionReview).where(
                models.LearnerInterventionReview.plan_id == plan.id
            ).order_by(models.LearnerInterventionReview.meeting_date.desc(),
                models.LearnerInterventionReview.id.desc())).all()]
    }


def _teacher_can_access_intervention_class(class_id, teacher, db):
    if teacher.role == "administrator":
        return True
    if teacher.role == "school_admin":
        school_class = db.get(models.SchoolClass, class_id)
        if not school_class:
            return False
        return db.scalar(select(models.SchoolAdminMembership.id).where(
            models.SchoolAdminMembership.school_id == school_class.school_id,
            models.SchoolAdminMembership.user_id == teacher.id,
            models.SchoolAdminMembership.is_active.is_(True))) is not None
    return bool(db.scalar(select(models.TeacherClassAssignment.id).where(
        models.TeacherClassAssignment.class_id == class_id,
        models.TeacherClassAssignment.teacher_id == teacher.id
    )))


@router.post("/api/teacher/intervention-plans", status_code=201)
def create_intervention_plan(data: InterventionPlanCreate, db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))):
    cls = db.get(models.SchoolClass, data.class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    if not _teacher_can_access_intervention_class(cls.id, teacher, db):
        raise HTTPException(403, "You are not assigned to this class")
    enrollment = db.scalar(select(models.SchoolEnrollment).where(
        models.SchoolEnrollment.class_id == cls.id, models.SchoolEnrollment.student_id == data.student_id
    ))
    if not enrollment:
        raise HTTPException(422, "Learner is not enrolled in this class")
    student = db.get(models.User, data.student_id)
    if not student or student.role != "student":
        raise HTTPException(422, "Select a valid learner account")
    if data.review_date < date.today():
        raise HTTPException(422, "Review date cannot be in the past")
    plan = models.LearnerInterventionPlan(
        school_id=cls.school_id, class_id=cls.id, student_id=student.id,
        subject=data.subject.strip(), focus_area=data.focus_area.strip(),
        baseline_average=_intervention_baseline(cls.id, student.id, db),
        target_average=data.target_average, goal=data.goal.strip(),
        support_strategy=data.support_strategy.strip(), review_date=data.review_date,
        status="draft", created_by=teacher.id
    )
    db.add(plan); db.commit(); db.refresh(plan)
    return _intervention_data(plan, db)



@router.get("/api/teacher/intervention-options")
def teacher_intervention_options(db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))):
    query = select(models.SchoolClass)
    if teacher.role == "teacher":
        assigned = select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == teacher.id)
        query = query.where(models.SchoolClass.id.in_(assigned))
    classes = db.scalars(query.order_by(models.SchoolClass.name)).all()
    return [{"id": cls.id, "name": cls.name, "school_id": cls.school_id,
        "learners": [{"id": enrollment.student_id,
            "name": (db.get(models.User, enrollment.student_id).full_name if db.get(models.User, enrollment.student_id) else "Learner")}
            for enrollment in db.scalars(select(models.SchoolEnrollment).where(
                models.SchoolEnrollment.class_id == cls.id)).all()]}
        for cls in classes]


@router.get("/api/admin/schools/{school_id}/intervention-options")
def admin_intervention_options(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    classes = db.scalars(select(models.SchoolClass).where(
        models.SchoolClass.school_id == school_id).order_by(models.SchoolClass.name)).all()
    return [{"id": cls.id, "name": cls.name, "school_id": cls.school_id,
        "learners": [{"id": enrollment.student_id,
            "name": (db.get(models.User, enrollment.student_id).full_name if db.get(models.User, enrollment.student_id) else "Learner")}
            for enrollment in db.scalars(select(models.SchoolEnrollment).where(
                models.SchoolEnrollment.class_id == cls.id)).all()]}
        for cls in classes]


@router.post("/api/teacher/intervention-plans/{plan_id}/reviews", status_code=201)
def create_intervention_review(plan_id: int, data: InterventionReviewCreate,
    db: Session = Depends(get_db), teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))):
    plan = db.get(models.LearnerInterventionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Intervention plan not found")
    if not _teacher_can_access_intervention_class(plan.class_id, teacher, db):
        raise HTTPException(403, "You are not assigned to this class")
    if plan.status != "active":
        raise HTTPException(409, "Reviews can only be recorded for approved active plans")
    if data.status not in {"scheduled", "completed", "cancelled"}:
        raise HTTPException(422, "Review status must be scheduled, completed or cancelled")
    allowed_outcomes = {"improving", "no_change", "declining", "achieved", "continue_support"}
    if data.outcome and data.outcome not in allowed_outcomes:
        raise HTTPException(422, "Invalid review outcome")
    if data.status == "completed" and (not data.outcome or not data.progress_summary.strip()):
        raise HTTPException(422, "Completed reviews require an outcome and progress summary")
    if data.next_review_date and data.next_review_date < data.meeting_date:
        raise HTTPException(422, "Next review date cannot be before this meeting")
    review = models.LearnerInterventionReview(plan_id=plan.id, meeting_date=data.meeting_date,
        status=data.status, outcome=data.outcome, progress_summary=data.progress_summary.strip(),
        agreed_actions=data.agreed_actions.strip(), next_review_date=data.next_review_date,
        reviewed_by=teacher.id)
    db.add(review)
    if data.next_review_date:
        plan.review_date = data.next_review_date
    if data.status == "completed" and data.outcome == "achieved":
        plan.status = "completed"
    db.commit(); db.refresh(review)
    return {"id": review.id, "plan_id": plan.id, "meeting_date": review.meeting_date,
        "status": review.status, "outcome": review.outcome,
        "progress_summary": review.progress_summary, "agreed_actions": review.agreed_actions,
        "next_review_date": review.next_review_date}


@router.get("/api/teacher/intervention-dashboard")
def teacher_intervention_dashboard(class_id: int | None = None, student_id: int | None = None,
    db: Session = Depends(get_db), teacher: models.User = Depends(require_roles("teacher", "administrator"))):
    query = select(models.LearnerInterventionPlan)
    if teacher.role == "teacher":
        assigned = select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == teacher.id)
        query = query.where(models.LearnerInterventionPlan.class_id.in_(assigned))
    if class_id is not None:
        query = query.where(models.LearnerInterventionPlan.class_id == class_id)
    if student_id is not None:
        query = query.where(models.LearnerInterventionPlan.student_id == student_id)
    plans = [_intervention_data(x, db) for x in db.scalars(
        query.order_by(models.LearnerInterventionPlan.review_date, models.LearnerInterventionPlan.created_at.desc())).all()]
    today = date.today()
    return {"summary": {"total_plans": len(plans),
        "active_plans": sum(1 for p in plans if p["status"] == "active"),
        "overdue_reviews": sum(1 for p in plans if p["overdue_review"]),
        "overdue_activities": sum(p["overdue_activities"] for p in plans),
        "completed_plans": sum(1 for p in plans if p["status"] == "completed"),
        "improving": sum(1 for p in plans for r in p["reviews"] if r["status"] == "completed" and r["outcome"] == "improving"),
        "declining": sum(1 for p in plans for r in p["reviews"] if r["status"] == "completed" and r["outcome"] == "declining")},
        "plans": plans}


@router.get("/api/admin/schools/{school_id}/intervention-dashboard")
def admin_school_intervention_dashboard(school_id: int, class_id: int | None = None,
    student_id: int | None = None, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    query = select(models.LearnerInterventionPlan).where(
        models.LearnerInterventionPlan.school_id == school_id)
    if class_id is not None:
        query = query.where(models.LearnerInterventionPlan.class_id == class_id)
    if student_id is not None:
        query = query.where(models.LearnerInterventionPlan.student_id == student_id)
    plans = [_intervention_data(x, db) for x in db.scalars(
        query.order_by(models.LearnerInterventionPlan.review_date, models.LearnerInterventionPlan.created_at.desc())).all()]
    return {"summary": {"total_plans": len(plans),
        "active_plans": sum(1 for p in plans if p["status"] == "active"),
        "overdue_reviews": sum(1 for p in plans if p["overdue_review"]),
        "overdue_activities": sum(p["overdue_activities"] for p in plans),
        "completed_plans": sum(1 for p in plans if p["status"] == "completed"),
        "improving": sum(1 for p in plans for r in p["reviews"] if r["status"] == "completed" and r["outcome"] == "improving"),
        "declining": sum(1 for p in plans for r in p["reviews"] if r["status"] == "completed" and r["outcome"] == "declining")},
        "plans": plans}


@router.get("/api/teacher/intervention-plans")
def teacher_intervention_plans(db: Session = Depends(get_db),
    teacher: models.User = Depends(require_roles("teacher", "administrator"))):
    query = select(models.LearnerInterventionPlan)
    if teacher.role == "teacher":
        assigned = select(models.TeacherClassAssignment.class_id).where(
            models.TeacherClassAssignment.teacher_id == teacher.id)
        query = query.where(models.LearnerInterventionPlan.class_id.in_(assigned))
    plans = db.scalars(query.order_by(models.LearnerInterventionPlan.created_at.desc())).all()
    return [_intervention_data(x, db) for x in plans]


@router.get("/api/admin/schools/{school_id}/intervention-plans")
def admin_intervention_plans(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    plans = db.scalars(select(models.LearnerInterventionPlan).where(
        models.LearnerInterventionPlan.school_id == school_id
    ).order_by(models.LearnerInterventionPlan.created_at.desc())).all()
    return [_intervention_data(x, db) for x in plans]


@router.patch("/api/admin/intervention-plans/{plan_id}/approve")
def approve_intervention_plan(plan_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    plan = db.get(models.LearnerInterventionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Intervention plan not found")
    if plan.status != "draft":
        raise HTTPException(409, "Only draft intervention plans can be approved")
    plan.status = "active"; plan.approved_by = admin.id; plan.approved_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": plan.id, "status": plan.status, "approved_at": plan.approved_at}


@router.post("/api/teacher/intervention-plans/{plan_id}/activities", status_code=201)
def create_intervention_activity(plan_id: int, data: InterventionActivityCreate,
    db: Session = Depends(get_db), teacher: models.User = Depends(require_roles("teacher", "administrator", "school_admin"))):
    plan = db.get(models.LearnerInterventionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Intervention plan not found")
    if not _teacher_can_access_intervention_class(plan.class_id, teacher, db):
        raise HTTPException(403, "You are not assigned to this class")
    if plan.status not in {"draft", "active"}:
        raise HTTPException(409, "Activities cannot be added to a closed plan")
    if data.due_date < date.today():
        raise HTTPException(422, "Activity due date cannot be in the past")
    activity = models.LearnerInterventionActivity(plan_id=plan.id, title=data.title.strip(),
        instructions=data.instructions.strip(), due_date=data.due_date, assigned_by=teacher.id)
    db.add(activity); db.commit(); db.refresh(activity)
    return {"id": activity.id, "plan_id": plan.id, "title": activity.title,
        "instructions": activity.instructions, "due_date": activity.due_date, "status": activity.status}


@router.patch("/api/intervention-activities/{activity_id}")
def update_intervention_activity(activity_id: int, data: InterventionActivityUpdate,
    db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    activity = db.get(models.LearnerInterventionActivity, activity_id)
    if not activity:
        raise HTTPException(404, "Activity not found")
    plan = db.get(models.LearnerInterventionPlan, activity.plan_id)
    if plan.status != "active":
        raise HTTPException(409, "Only activities in an approved active plan can be updated")
    if data.status not in {"pending", "completed"}:
        raise HTTPException(422, "Activity status must be pending or completed")
    if user.role == "student":
        if user.id != plan.student_id:
            raise HTTPException(403, "You can only update your own intervention activities")
    elif user.role in {"teacher", "administrator", "school_admin"}:
        if not _teacher_can_access_intervention_class(plan.class_id, user, db):
            raise HTTPException(403, "You are not assigned to this class")
    else:
        raise HTTPException(403, "Insufficient permissions")
    activity.status = data.status
    activity.completion_note = data.completion_note.strip()
    activity.completed_at = datetime.now(timezone.utc) if data.status == "completed" else None
    db.commit()
    return {"id": activity.id, "status": activity.status, "completed_at": activity.completed_at}


@router.get("/api/student/intervention-plans")
def student_intervention_plans(db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))):
    plans = db.scalars(select(models.LearnerInterventionPlan).where(
        models.LearnerInterventionPlan.student_id == student.id,
        models.LearnerInterventionPlan.status.in_(["active", "completed"])
    ).order_by(models.LearnerInterventionPlan.created_at.desc())).all()
    return [_intervention_data(x, db) for x in plans]


@router.get("/api/parent/students/{student_id}/intervention-plans")
def parent_intervention_plans(student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))):
    linked = db.scalar(select(models.ParentStudentLink).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id))
    if not linked:
        raise HTTPException(404, "Linked learner not found")
    plans = db.scalars(select(models.LearnerInterventionPlan).where(
        models.LearnerInterventionPlan.student_id == student_id,
        models.LearnerInterventionPlan.status.in_(["active", "completed"])
    ).order_by(models.LearnerInterventionPlan.created_at.desc())).all()
    return [_intervention_data(x, db) for x in plans]


# School finance: fee schedules, invoices, receipts and account balances.
def _fee_invoice_data(invoice: models.StudentFeeInvoice, db: Session):
    charge = db.get(models.SchoolFeeCharge, invoice.charge_id)
    student = db.get(models.User, invoice.student_id)
    school = db.get(models.School, invoice.school_id)
    payments = db.scalars(select(models.StudentFeePayment).where(
        models.StudentFeePayment.invoice_id == invoice.id
    ).order_by(models.StudentFeePayment.received_at, models.StudentFeePayment.id)).all()
    paid = sum(p.amount_kes for p in payments)
    balance = max(invoice.amount_kes - paid, 0)
    status = "paid" if balance == 0 else ("overdue" if charge and charge.due_date < date.today() else ("partial" if paid else "unpaid"))
    return {
        "id": invoice.id, "school_id": invoice.school_id,
        "payment_reference": f"EPF-{invoice.school_id}-{invoice.id}",
        "bank_accounts": [{"bank_name": a.bank_name, "account_name": a.account_name,
            "account_number": a.account_number, "branch_name": a.branch_name,
            "currency": a.currency, "payment_instructions": a.payment_instructions}
            for a in db.scalars(select(models.SchoolBankAccount).where(
                models.SchoolBankAccount.school_id == invoice.school_id,
                models.SchoolBankAccount.is_active.is_(True)).order_by(models.SchoolBankAccount.bank_name)).all()],
        "school_name": school.name if school else "",
        "charge_id": invoice.charge_id, "description": charge.description if charge else "Fee",
        "academic_year": charge.academic_year if charge else "",
        "term_name": charge.term_name if charge else "",
        "due_date": charge.due_date if charge else None,
        "class_id": invoice.class_id, "student_id": invoice.student_id,
        "student_name": student.full_name if student else "Learner",
        "amount_kes": invoice.amount_kes, "paid_kes": paid, "balance_kes": balance,
        "status": status, "created_at": invoice.created_at,
        "payments": [{"id": p.id, "receipt_number": p.receipt_number,
            "amount_kes": p.amount_kes, "payment_method": p.payment_method,
            "transaction_reference": p.transaction_reference, "payer_name": p.payer_name,
            "notes": p.notes, "received_at": p.received_at,
            "received_by": (db.get(models.User, p.received_by).full_name if db.get(models.User, p.received_by) else "")}
            for p in payments]
    }


@router.get("/api/admin/schools/{school_id}/finance-options")
def school_finance_options(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    classes = db.scalars(select(models.SchoolClass).where(
        models.SchoolClass.school_id == school_id).order_by(
        models.SchoolClass.academic_year.desc(), models.SchoolClass.name)).all()
    return [{"id": c.id, "name": c.name, "academic_year": c.academic_year,
        "stream": c.stream} for c in classes]


@router.post("/api/admin/schools/{school_id}/fee-charges", status_code=201)
def create_school_fee_charge(school_id: int, data: SchoolFeeChargeCreate,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(404, "School not found")
    class_id = data.class_id
    if class_id is not None:
        cls = db.get(models.SchoolClass, class_id)
        if not cls or cls.school_id != school_id or cls.academic_year != data.academic_year:
            raise HTTPException(422, "Choose a class from this school and academic year")
    duplicate = db.scalar(select(models.SchoolFeeCharge).where(
        models.SchoolFeeCharge.school_id == school_id,
        models.SchoolFeeCharge.class_id == class_id,
        models.SchoolFeeCharge.academic_year == data.academic_year.strip(),
        models.SchoolFeeCharge.term_name == data.term_name.strip(),
        models.SchoolFeeCharge.description == data.description.strip()))
    if duplicate:
        raise HTTPException(409, "A matching fee charge already exists")
    charge = models.SchoolFeeCharge(school_id=school_id, class_id=class_id,
        academic_year=data.academic_year.strip(), term_name=data.term_name.strip(),
        description=data.description.strip(), amount_kes=data.amount_kes,
        due_date=data.due_date, created_by=admin.id)
    db.add(charge); db.commit(); db.refresh(charge)
    return {"id": charge.id, "school_id": school_id, "class_id": class_id,
        "academic_year": charge.academic_year, "term_name": charge.term_name,
        "description": charge.description, "amount_kes": charge.amount_kes,
        "due_date": charge.due_date, "is_active": charge.is_active}


@router.get("/api/admin/schools/{school_id}/fee-charges")
def list_school_fee_charges(school_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    charges = db.scalars(select(models.SchoolFeeCharge).where(
        models.SchoolFeeCharge.school_id == school_id
    ).order_by(models.SchoolFeeCharge.academic_year.desc(), models.SchoolFeeCharge.due_date)).all()
    return [{"id": c.id, "class_id": c.class_id, "academic_year": c.academic_year,
        "term_name": c.term_name, "description": c.description,
        "amount_kes": c.amount_kes, "due_date": c.due_date, "is_active": c.is_active}
        for c in charges]


@router.post("/api/admin/fee-charges/{charge_id}/generate-invoices")
def generate_school_fee_invoices(charge_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    charge = db.get(models.SchoolFeeCharge, charge_id)
    if not charge:
        raise HTTPException(404, "Fee charge not found")
    if not charge.is_active:
        raise HTTPException(409, "This fee charge is inactive")
    class_query = select(models.SchoolClass).where(
        models.SchoolClass.school_id == charge.school_id,
        models.SchoolClass.academic_year == charge.academic_year)
    if charge.class_id is not None:
        class_query = class_query.where(models.SchoolClass.id == charge.class_id)
    classes = db.scalars(class_query).all()
    created = 0
    for cls in classes:
        enrollments = db.scalars(select(models.SchoolEnrollment).where(
            models.SchoolEnrollment.class_id == cls.id)).all()
        for enrollment in enrollments:
            existing = db.scalar(select(models.StudentFeeInvoice).where(
                models.StudentFeeInvoice.charge_id == charge.id,
                models.StudentFeeInvoice.student_id == enrollment.student_id))
            if existing:
                continue
            db.add(models.StudentFeeInvoice(school_id=charge.school_id,
                charge_id=charge.id, class_id=cls.id, student_id=enrollment.student_id,
                amount_kes=charge.amount_kes, created_by=admin.id))
            created += 1
    db.commit()
    return {"charge_id": charge.id, "created_invoices": created,
        "message": "Invoices generated. Existing invoices were left unchanged."}


@router.get("/api/admin/schools/{school_id}/fee-ledger")
def school_fee_ledger(school_id: int, class_id: int | None = None,
    student_id: int | None = None, status: str | None = None,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    if not db.get(models.School, school_id):
        raise HTTPException(404, "School not found")
    query = select(models.StudentFeeInvoice).where(models.StudentFeeInvoice.school_id == school_id)
    if class_id is not None:
        cls = db.get(models.SchoolClass, class_id)
        if not cls or cls.school_id != school_id:
            raise HTTPException(404, "Class not found in this school")
        query = query.where(models.StudentFeeInvoice.class_id == class_id)
    if student_id is not None:
        query = query.where(models.StudentFeeInvoice.student_id == student_id)
    invoices = [_fee_invoice_data(x, db) for x in db.scalars(
        query.order_by(models.StudentFeeInvoice.created_at.desc(), models.StudentFeeInvoice.id.desc())).all()]
    if status:
        if status not in {"unpaid", "partial", "paid", "overdue"}:
            raise HTTPException(422, "Invalid fee status")
        invoices = [x for x in invoices if x["status"] == status]
    return {"summary": {"invoice_count": len(invoices),
        "billed_kes": sum(x["amount_kes"] for x in invoices),
        "collected_kes": sum(x["paid_kes"] for x in invoices),
        "outstanding_kes": sum(x["balance_kes"] for x in invoices),
        "overdue_kes": sum(x["balance_kes"] for x in invoices if x["status"] == "overdue")},
        "invoices": invoices}


@router.post("/api/admin/fee-invoices/{invoice_id}/payments", status_code=201)
def record_school_fee_payment(invoice_id: int, data: StudentFeePaymentCreate,
    db: Session = Depends(get_db), admin: models.User = Depends(require_roles("administrator"))):
    invoice = db.get(models.StudentFeeInvoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "Fee invoice not found")
    method = data.payment_method.strip().lower()
    if method not in {"mpesa", "cash", "bank", "cheque", "other"}:
        raise HTTPException(422, "Payment method must be mpesa, cash, bank, cheque or other")
    if method in {"mpesa", "bank", "cheque"} and not data.transaction_reference.strip():
        raise HTTPException(422, "A transaction reference is required for this payment method")
    if db.scalar(select(models.StudentFeePayment).where(
        models.StudentFeePayment.receipt_number == data.receipt_number.strip())):
        raise HTTPException(409, "Receipt number already exists")
    if data.transaction_reference.strip() and db.scalar(select(models.StudentFeePayment).where(
        models.StudentFeePayment.school_id == invoice.school_id,
        models.StudentFeePayment.transaction_reference == data.transaction_reference.strip())):
        raise HTTPException(409, "This transaction reference has already been recorded")
    payments = db.scalars(select(models.StudentFeePayment).where(
        models.StudentFeePayment.invoice_id == invoice_id)).all()
    paid = sum(p.amount_kes for p in payments)
    balance = invoice.amount_kes - paid
    if data.amount_kes > balance:
        raise HTTPException(422, f"Payment exceeds outstanding balance of KSh {max(balance, 0)}")
    payment = models.StudentFeePayment(school_id=invoice.school_id, invoice_id=invoice.id,
        receipt_number=data.receipt_number.strip(), amount_kes=data.amount_kes,
        payment_method=method, transaction_reference=data.transaction_reference.strip(),
        payer_name=data.payer_name.strip(), notes=data.notes.strip(), received_by=admin.id)
    db.add(payment); db.commit(); db.refresh(payment)
    return {"id": payment.id, "receipt_number": payment.receipt_number,
        "invoice_id": invoice.id, "amount_kes": payment.amount_kes,
        "payment_method": payment.payment_method, "received_at": payment.received_at,
        "balance_kes": balance - payment.amount_kes}


@router.get("/api/admin/fee-invoices/{invoice_id}")
def admin_fee_invoice(invoice_id: int, db: Session = Depends(get_db),
    admin: models.User = Depends(require_roles("administrator"))):
    invoice = db.get(models.StudentFeeInvoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "Fee invoice not found")
    return _fee_invoice_data(invoice, db)


@router.get("/api/parent/students/{student_id}/fee-account")
def parent_student_fee_account(student_id: int, db: Session = Depends(get_db),
    parent: models.User = Depends(require_roles("parent"))):
    linked = db.scalar(select(models.ParentStudentLink).where(
        models.ParentStudentLink.parent_id == parent.id,
        models.ParentStudentLink.student_id == student_id))
    if not linked:
        raise HTTPException(404, "Linked learner not found")
    invoices = [_fee_invoice_data(x, db) for x in db.scalars(
        select(models.StudentFeeInvoice).where(models.StudentFeeInvoice.student_id == student_id)
        .order_by(models.StudentFeeInvoice.created_at.desc())).all()]
    return {"summary": {"billed_kes": sum(x["amount_kes"] for x in invoices),
        "paid_kes": sum(x["paid_kes"] for x in invoices),
        "balance_kes": sum(x["balance_kes"] for x in invoices)},
        "invoices": invoices}


@router.get("/api/student/fee-account")
def student_fee_account(db: Session = Depends(get_db),
    student: models.User = Depends(require_roles("student"))):
    invoices = [_fee_invoice_data(x, db) for x in db.scalars(
        select(models.StudentFeeInvoice).where(models.StudentFeeInvoice.student_id == student.id)
        .order_by(models.StudentFeeInvoice.created_at.desc())).all()]
    return {"summary": {"billed_kes": sum(x["amount_kes"] for x in invoices),
        "paid_kes": sum(x["paid_kes"] for x in invoices),
        "balance_kes": sum(x["balance_kes"] for x in invoices)},
        "invoices": invoices}

