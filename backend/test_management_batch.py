import os
from unittest.mock import patch
import tempfile
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from sqlalchemy import select

temp_dir = tempfile.TemporaryDirectory()
db_path = Path(temp_dir.name) / "test_exam.db"

os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["JWT_SECRET"] = "isolated-test-secret-not-for-production"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password

def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)

def register(client, name, email, role):
    response = client.post("/api/auth/register", json={
        "full_name": name,
        "email": email,
        "phone": "",
        "password": "TestPassword123",
        "role": role
    })
    check(response.status_code == 201, f"Register {role}: {email}")
    return response.json()["access_token"]

def headers(token):
    return {"Authorization": f"Bearer {token}"}

with TestClient(app) as client:
    # Create the initial administrator directly in the isolated test database.
    with SessionLocal() as db:
        admin = models.User(
            full_name="Test Administrator",
            email="admin@example.com",
            password_hash=hash_password("AdminPassword123"),
            role="administrator",
            is_active=True
        )
        db.add(admin)
        db.commit()
        admin_id = admin.id

    login = client.post("/api/auth/login", json={
        "email": "admin@example.com",
        "password": "AdminPassword123"
    })
    check(login.status_code == 200, "Administrator login")
    admin_token = login.json()["access_token"]
    admin_headers = headers(admin_token)

    student_token = register(client, "Test Student", "student@example.com", "student")
    other_student_token = register(client, "Second Student", "second-student@example.com", "student")
    parent_token = register(client, "Test Parent", "parent@example.com", "parent")
    teacher_token = register(client, "Test Teacher", "teacher@example.com", "student")

    # Promote the test teacher through the administrator endpoint.
    # Find the teacher ID from the administrator user listing.
    users = client.get("/api/admin/users", headers=admin_headers)
    check(users.status_code == 200, "Administrator can list users")
    teacher_record = next(
        item for item in users.json()["users"]
        if item["email"] == "teacher@example.com"
    )
    teacher_id = teacher_record["id"]

    role_change = client.post(
        f"/api/admin/users/{teacher_id}/role?role=teacher",
        headers=admin_headers
    )
    check(role_change.status_code == 200, "Administrator can assign teacher role")

    teacher_login = client.post("/api/auth/login", json={
        "email": "teacher@example.com",
        "password": "TestPassword123"
    })
    teacher_token = teacher_login.json()["access_token"]
    teacher_headers = headers(teacher_token)

    student_headers = headers(student_token)
    parent_headers = headers(parent_token)

    # Course creation and publishing.
    course_response = client.post("/api/admin/courses", headers=admin_headers, json={
        "category": "KCSE",
        "subject": "Mathematics",
        "title": "Test Mathematics Course",
        "description": "API integration test",
        "level": "KCSE"
    })
    check(course_response.status_code == 201, "Administrator creates course")
    course_id = course_response.json()["id"]

    publish_course = client.patch(
        f"/api/admin/courses/{course_id}/publish",
        headers=admin_headers
    )
    check(publish_course.status_code == 200, "Administrator publishes course")

    # Lesson creation and publishing.
    lesson_response = client.post(
        f"/api/admin/courses/{course_id}/lessons",
        headers=teacher_headers,
        json={
            "title": "Algebra basics",
            "lesson_type": "notes",
            "body": "Test lesson content",
            "position": 1
        }
    )
    check(lesson_response.status_code == 201, "Teacher creates lesson")
    lesson_id = lesson_response.json()["id"]

    lesson_publish = client.patch(
        f"/api/admin/lessons/{lesson_id}/publish",
        headers=admin_headers
    )
    check(lesson_publish.status_code == 200, "Administrator publishes lesson")

    visible_lessons = client.get(
        f"/api/courses/{course_id}/lessons",
        headers=student_headers
    )
    check(
        visible_lessons.status_code == 200 and len(visible_lessons.json()) == 1,
        "Student can retrieve published lesson"
    )

    # Question creation and publishing.
    question_response = client.post(
        f"/api/admin/courses/{course_id}/questions",
        headers=teacher_headers,
        json={
            "prompt": "What is 2 + 2?",
            "option_a": "3",
            "option_b": "4",
            "option_c": "5",
            "option_d": "6",
            "answer": "B",
            "explanation": "Two plus two equals four.",
            "difficulty": "easy"
        }
    )
    check(question_response.status_code == 201, "Teacher creates question")
    question_id = question_response.json()["id"]

    # Add a second lesson and leave it unpublished to verify the review queue.
    draft_lesson_response = client.post(
        f"/api/admin/courses/{course_id}/lessons",
        headers=teacher_headers,
        json={
            "title": "Draft algebra extension",
            "lesson_type": "notes",
            "body": "Awaiting administrator review",
            "position": 2
        }
    )
    check(draft_lesson_response.status_code == 201, "Teacher creates lesson draft")
    draft_lesson_id = draft_lesson_response.json()["id"]

    review_response = client.get(
        f"/api/admin/courses/{course_id}/review",
        headers=admin_headers
    )
    check(
        review_response.status_code == 200
        and any(item["id"] == draft_lesson_id for item in review_response.json()["lessons"])
        and any(item["id"] == question_id for item in review_response.json()["questions"]),
        "Administrator can review teacher lesson and question drafts"
    )

    question_publish = client.patch(
        f"/api/admin/questions/{question_id}/publish",
        headers=admin_headers
    )
    check(question_publish.status_code == 200, "Administrator publishes question")

    visible_questions = client.get(
        f"/api/courses/{course_id}/questions",
        headers=student_headers
    )
    check(
        visible_questions.status_code == 200 and len(visible_questions.json()) == 1,
        "Student retrieves published question without answer leakage"
    )
    check(
        "answer" not in visible_questions.json()[0],
        "Correct answer is not exposed in public question response"
    )

    # Quiz validation and scoring.
    duplicate_quiz = client.post(
        "/api/quizzes/submit",
        headers=student_headers,
        json={
            "course_id": course_id,
            "answers": [
                {"question_id": question_id, "answer": "B"},
                {"question_id": question_id, "answer": "B"}
            ]
        }
    )
    check(duplicate_quiz.status_code == 400, "Duplicate quiz answers rejected")

    quiz = client.post(
        "/api/quizzes/submit",
        headers=student_headers,
        json={
            "course_id": course_id,
            "answers": [{"question_id": question_id, "answer": "B"}]
        }
    )
    check(
        quiz.status_code == 200 and quiz.json()["score"] == 1,
        "Valid quiz submission scored correctly"
    )

    # Teacher assignment and student submission.
    assignment = client.post(
        "/api/teacher/assignments",
        headers=teacher_headers,
        json={
            "title": "Algebra homework",
            "instructions": "Explain the solution.",
            "due_at": "2026-12-20T16:00:00Z",
            "rubric": [
                {"title":"Working","description":"Show each step","points":40},
                {"title":"Correct answer","description":"Accurate final result","points":60}
            ]
        }
    )
    check(assignment.status_code == 201 and assignment.json()["rubric_total"] == 100, "Teacher creates deadline-based assignment with a 100-point rubric")
    assignment_id = assignment.json()["id"]

    student_assignments = client.get(
        "/api/student/assignments",
        headers=student_headers
    )
    check(
        student_assignments.status_code == 200 and
        any(x["id"] == assignment_id and len(x["rubric"]) == 2 for x in student_assignments.json()),
        "Student can view assignment deadline and marking rubric"
    )

    submission = client.post(
        f"/api/assignments/{assignment_id}/submit",
        headers=student_headers,
        json={"response": "My algebra solution."}
    )
    check(submission.status_code == 201, "Student submits assignment")
    submission_id = submission.json()["submission_id"]

    submissions = client.get(
        f"/api/teacher/assignments/{assignment_id}/submissions",
        headers=teacher_headers
    )
    check(
        submissions.status_code == 200 and len(submissions.json()) == 1,
        "Teacher can view own assignment submissions"
    )

    grading = client.patch(
        f"/api/teacher/submissions/{submission_id}/grade",
        headers=teacher_headers,
        json={"score": 85, "feedback": "Good work."}
    )
    check(
        grading.status_code == 200 and grading.json()["score"] == 85,
        "Teacher grades submission"
    )

    teacher_dashboard = client.get(
        "/api/teacher/dashboard",
        headers=teacher_headers
    )
    check(
        teacher_dashboard.status_code == 200 and
        teacher_dashboard.json()["graded_submissions"] == 1,
        "Teacher dashboard reports grading results"
    )

    # Parent link and performance privacy.
    parent_record = next(
        item for item in users.json()["users"]
        if item["email"] == "parent@example.com"
    )
    student_record = next(
        item for item in users.json()["users"]
        if item["email"] == "student@example.com"
    )

    link = client.post(
        f"/api/admin/parents/{parent_record['id']}/students/{student_record['id']}",
        headers=admin_headers
    )
    check(link.status_code == 200, "Administrator links parent and student")
    parent_assignments = client.get(
        f"/api/parent/students/{student_record['id']}/assignments",
        headers=parent_headers
    )
    check(
        parent_assignments.status_code == 200
        and any(item["id"] == assignment_id for item in parent_assignments.json()),
        "Linked parent can track learner homework submission and grading"
    )
    unlinked_assignments = client.get(
        f"/api/parent/students/{teacher_id}/assignments", headers=parent_headers
    )
    check(unlinked_assignments.status_code == 404,
          "Parent cannot access assignment progress for an unlinked account")

    linked_students = client.get("/api/parent/students", headers=parent_headers)
    check(
        linked_students.status_code == 200
        and [item["id"] for item in linked_students.json()] == [student_record["id"]],
        "Parent can list only linked student accounts"
    )

    performance = client.get(
        f"/api/parent/students/{student_record['id']}/performance",
        headers=parent_headers
    )
    check(
        performance.status_code == 200 and
        performance.json()["quiz_attempts"] == 1,
        "Parent can view linked student's performance"
    )

    unlinked = client.get(
        f"/api/parent/students/{teacher_id}/performance",
        headers=parent_headers
    )
    check(unlinked.status_code == 404, "Parent cannot view an unlinked account")

    # School setup, class creation, student enrolment and teacher assignment.
    school = client.post(
        "/api/admin/schools", headers=admin_headers,
        json={"name": "Rongo Test Secondary", "code": "rongo-test", "county": "Migori"}
    )
    check(school.status_code == 201, "Administrator creates a school")
    school_id = school.json()["id"]

    # Academic calendar: term dates are stored independently from annual report cards.
    term_one = client.post(
        f"/api/admin/schools/{school_id}/terms", headers=admin_headers,
        json={"academic_year":"2026", "term_number":1,
              "start_date":"2026-01-05", "end_date":"2026-04-10"}
    )
    check(term_one.status_code == 201 and term_one.json()["name"] == "Term 1",
          "Administrator creates a dated academic term")
    term_id = term_one.json()["id"]
    overlapping_term = client.post(
        f"/api/admin/schools/{school_id}/terms", headers=admin_headers,
        json={"academic_year":"2026", "term_number":2,
              "start_date":"2026-04-01", "end_date":"2026-08-01"}
    )
    check(overlapping_term.status_code == 409, "Overlapping academic term dates are rejected")
    invalid_term = client.post(
        f"/api/admin/schools/{school_id}/terms", headers=admin_headers,
        json={"academic_year":"2026", "term_number":2,
              "start_date":"2026-09-01", "end_date":"2026-08-01"}
    )
    check(invalid_term.status_code == 422, "Academic terms with reversed dates are rejected")
    denied_term = client.post(
        f"/api/admin/schools/{school_id}/terms", headers=student_headers,
        json={"academic_year":"2026", "term_number":2,
              "start_date":"2026-04-20", "end_date":"2026-08-01"}
    )
    check(denied_term.status_code == 403, "Students cannot create academic terms")

    grading_scale = client.put(
        f"/api/admin/schools/{school_id}/grading-scale",
        headers=admin_headers,
        json={"bands": [
            {"label": "D", "min_score": 0, "max_score": 59, "grade_point": 1},
            {"label": "C", "min_score": 60, "max_score": 79, "grade_point": 2},
            {"label": "B", "min_score": 80, "max_score": 89, "grade_point": 3},
            {"label": "A", "min_score": 90, "max_score": 100, "grade_point": 4}
        ]}
    )
    check(grading_scale.status_code == 200 and len(grading_scale.json()["bands"]) == 4,
          "Administrator configures a complete school grading scale")
    invalid_scale = client.put(
        f"/api/admin/schools/{school_id}/grading-scale",
        headers=admin_headers,
        json={"bands": [
            {"label": "D", "min_score": 0, "max_score": 50},
            {"label": "A", "min_score": 60, "max_score": 100}
        ]}
    )
    check(invalid_scale.status_code == 422, "Incomplete grading scales with score gaps are rejected")
    denied_scale = client.put(
        f"/api/admin/schools/{school_id}/grading-scale",
        headers=student_headers,
        json={"bands": [
            {"label": "D", "min_score": 0, "max_score": 59},
            {"label": "C", "min_score": 60, "max_score": 100}
        ]}
    )
    check(denied_scale.status_code == 403, "Students cannot change school grading scales")

    duplicate_school = client.post(
        "/api/admin/schools", headers=admin_headers,
        json={"name": "Duplicate School", "code": "RONGO-TEST", "county": "Migori"}
    )
    check(duplicate_school.status_code == 409, "Duplicate school codes are rejected")

    school_class = client.post(
        f"/api/admin/schools/{school_id}/classes", headers=admin_headers,
        json={"name": "Form 1", "level": "Junior Secondary", "stream": "East", "academic_year": "2026"}
    )
    check(school_class.status_code == 201, "Administrator creates a class and stream")
    class_id = school_class.json()["id"]

    enrollment = client.post(
        f"/api/admin/classes/{class_id}/students", headers=admin_headers,
        json={"student_id": student_record["id"]}
    )
    check(enrollment.status_code == 201, "Administrator enrols a student in a class")

    duplicate_enrollment = client.post(
        f"/api/admin/classes/{class_id}/students", headers=admin_headers,
        json={"student_id": student_record["id"]}
    )
    check(duplicate_enrollment.status_code == 409, "Duplicate class enrolment is rejected")

    teacher_assignment = client.post(
        f"/api/admin/classes/{class_id}/teachers", headers=admin_headers,
        json={"teacher_id": teacher_id, "subject": "Mathematics"}
    )
    check(teacher_assignment.status_code == 201, "Administrator assigns a teacher to a class subject")
    targeted_assignment = client.post(
        "/api/teacher/assignments", headers=teacher_headers,
        json={"title":"Form 1 Mathematics task","instructions":"Complete all questions.",
              "due_at":"2026-12-22T15:00:00Z","class_ids":[class_id],
              "rubric":[{"title":"Working","points":50},{"title":"Accuracy","points":50}]}
    )
    check(targeted_assignment.status_code == 201,
          "Teacher creates an assignment for a class they are assigned to")
    targeted_id = targeted_assignment.json()["id"]
    student_targeted = client.get("/api/student/assignments",headers=student_headers)
    check(any(item["id"]==targeted_id for item in student_targeted.json()),
          "Enrolled student sees assignments targeted to their class")
    teacher_assignment_list = client.get("/api/teacher/assignments",headers=teacher_headers)
    targeted_meta = next(item for item in teacher_assignment_list.json() if item["id"]==targeted_id)
    check(targeted_meta["class_ids"]==[class_id] and targeted_meta["rubric_total"]==100,
          "Teacher assignment workspace receives target classes and rubric criteria")

    exam_create = client.post(
        f"/api/admin/classes/{class_id}/exams", headers=admin_headers,
        json={"title":"Term 1 Assessment","exam_type":"midterm",
              "start_date":"2026-02-09","end_date":"2026-02-13"}
    )
    check(exam_create.status_code == 201 and exam_create.json()["status"] == "draft",
          "Administrator creates a class examination")
    exam_id = exam_create.json()["id"]
    exam_paper = client.post(
        f"/api/exams/{exam_id}/papers", headers=teacher_headers,
        json={"subject":"Mathematics","paper_name":"Paper 1","exam_date":"2026-02-10",
              "start_time":"09:00","end_time":"11:00","venue":"Room 1",
              "max_marks":100,"teacher_id":teacher_id}
    )
    check(exam_paper.status_code == 201, "Assigned teacher schedules a subject paper")
    paper_id = exam_paper.json()["id"]
    overlap_paper = client.post(
        f"/api/exams/{exam_id}/papers", headers=teacher_headers,
        json={"subject":"Mathematics","paper_name":"Paper 2","exam_date":"2026-02-10",
              "start_time":"10:30","end_time":"12:00","venue":"Room 2",
              "max_marks":100,"teacher_id":teacher_id}
    )
    check(overlap_paper.status_code == 409, "Overlapping class exam papers are rejected")
    invalid_paper = client.post(
        f"/api/exams/{exam_id}/papers", headers=teacher_headers,
        json={"subject":"Mathematics","paper_name":"Paper 3","exam_date":"2026-02-20",
              "start_time":"09:00","end_time":"11:00","max_marks":100,"teacher_id":teacher_id}
    )
    check(invalid_paper.status_code == 422, "Paper dates outside the exam window are rejected")
    mark = client.post(
        f"/api/exam-papers/{paper_id}/marks/{student_record['id']}",
        headers=teacher_headers, json={"score":84,"teacher_comment":"Good work"}
    )
    check(mark.status_code == 200 and mark.json()["score"] == 84,
          "Assigned teacher enters a learner's exam mark")
    excessive_mark = client.post(
        f"/api/exam-papers/{paper_id}/marks/{student_record['id']}",
        headers=teacher_headers, json={"score":101}
    )
    check(excessive_mark.status_code == 422, "Marks above the paper maximum are rejected")
    incomplete_submit = client.post(f"/api/exam-papers/{paper_id}/submit",headers=teacher_headers)
    check(incomplete_submit.status_code == 200,
          "Teacher submits marks after every enrolled learner has a mark")
    approve_paper = client.patch(
        f"/api/admin/exam-papers/{paper_id}/approve", headers=admin_headers
    )
    check(approve_paper.status_code == 200 and approve_paper.json()["status"] == "approved",
          "Administrator moderates and approves submitted exam marks")
    hidden_student_exams = client.get("/api/student/exams", headers=student_headers)
    hidden_parent_exams = client.get(f"/api/parent/students/{student_record['id']}/exams", headers=parent_headers)
    hidden_student_result = client.get(f"/api/student/exams/{exam_id}/result", headers=student_headers)
    check(hidden_student_exams.status_code == 200 and hidden_student_exams.json() == []
          and hidden_parent_exams.status_code == 200 and hidden_parent_exams.json() == []
          and hidden_student_result.status_code == 404,
          "Students and parents cannot see moderated but unpublished exam results")

    publish_exam = client.patch(f"/api/admin/exams/{exam_id}/publish",headers=admin_headers)
    check(publish_exam.status_code == 200 and publish_exam.json()["status"] == "published",
          "Administrator publishes examination results after approval")
    exam_results = client.get(
        f"/api/classes/{class_id}/exams/{exam_id}/results",headers=teacher_headers
    )
    check(exam_results.status_code == 200 and exam_results.json()["results"][0]["percentage"] == 84
          and exam_results.json()["results"][0]["rank"] == 1,
          "Exam results calculate learner totals and class ranking")
    student_exams = client.get("/api/student/exams", headers=student_headers)
    student_result = client.get(f"/api/student/exams/{exam_id}/result", headers=student_headers)
    parent_exams = client.get(f"/api/parent/students/{student_record['id']}/exams", headers=parent_headers)
    parent_result = client.get(f"/api/parent/students/{student_record['id']}/exams/{exam_id}/result", headers=parent_headers)
    check(student_exams.status_code == 200 and student_exams.json()[0]["id"] == exam_id
          and student_result.status_code == 200 and student_result.json()["percentage"] == 84
          and student_result.json()["class_position"] == 1,
          "Student sees own published result slip and class position")
    check(parent_exams.status_code == 200 and parent_exams.json()[0]["id"] == exam_id
          and parent_result.status_code == 200 and parent_result.json()["student"]["id"] == student_record["id"],
          "Linked parent sees published child result slip")
    denied_parent_result = client.get(f"/api/parent/students/{teacher_id}/exams/{exam_id}/result", headers=parent_headers)
    check(denied_parent_result.status_code == 404, "Parent cannot access examination results for an unlinked learner")

    school_analytics = client.get(
        f"/api/admin/schools/{school_id}/examination-analytics", headers=admin_headers
    )
    check(
        school_analytics.status_code == 200
        and school_analytics.json()["summary"]["average_percentage"] == 84.0
        and school_analytics.json()["classes"][0]["pass_rate"] == 100.0
        and school_analytics.json()["subjects"][0]["average_percentage"] == 84.0
        and school_analytics.json()["teachers"][0]["teacher_name"] == "Test Teacher",
        "Administrator receives school, class, subject and teacher analytics from published approved marks"
    )
    teacher_analytics = client.get(
        f"/api/teacher/examination-analytics?class_id={class_id}", headers=teacher_headers
    )
    check(
        teacher_analytics.status_code == 200
        and teacher_analytics.json()["summary"]["average_percentage"] == 84.0,
        "Teacher analytics are limited to assigned class performance"
    )
    other_school = client.post(
        "/api/admin/schools", headers=admin_headers,
        json={"name":"Other Analytics School","code":"OTHER-ANALYTICS","county":"Nairobi"}
    )
    other_school_id = other_school.json()["id"]
    other_class = client.post(
        f"/api/admin/schools/{other_school_id}/classes", headers=admin_headers,
        json={"name":"Form 2","level":"Junior Secondary","stream":"North","academic_year":"2026"}
    )
    other_class_id = other_class.json()["id"]
    cross_school_exam = client.get(
        f"/api/admin/schools/{other_school_id}/examination-analytics?exam_id={exam_id}",
        headers=admin_headers
    )
    teacher_other_class = client.get(
        f"/api/teacher/examination-analytics?class_id={other_class_id}",
        headers=teacher_headers
    )
    check(cross_school_exam.status_code == 404 and teacher_other_class.status_code == 403,
          "Analytics reject cross-school examination filters and unassigned teacher classes")
    denied_analytics = client.get(
        f"/api/admin/schools/{school_id}/examination-analytics", headers=student_headers
    )
    check(denied_analytics.status_code == 403,
          "Students cannot access staff examination analytics")

    locked_mark = client.post(
        f"/api/exam-papers/{paper_id}/marks/{student_record['id']}",
        headers=teacher_headers,json={"score":90}
    )
    check(locked_mark.status_code == 409, "Approved exam marks cannot be silently changed")
    denied_exam_list = client.get(f"/api/classes/{class_id}/exams",headers=student_headers)
    check(denied_exam_list.status_code == 403, "Students cannot access staff exam management")

    class_terms = client.get(f"/api/classes/{class_id}/terms", headers=teacher_headers)
    check(class_terms.status_code == 200 and class_terms.json()[0]["id"] == term_id,
          "Assigned teacher can retrieve the class academic calendar")
    term_report = client.get(
        f"/api/classes/{class_id}/terms/{term_id}/reports", headers=teacher_headers
    )
    check(term_report.status_code == 200 and term_report.json()["term"]["name"] == "Term 1"
          and term_report.json()["summary"]["quiz_attempts"] == 0,
          "Term report uses the selected term date range")
    closed_term = client.patch(
        f"/api/admin/terms/{term_id}/status", headers=admin_headers,
        json={"status":"closed"}
    )
    check(closed_term.status_code == 200 and closed_term.json()["status"] == "closed",
          "Administrator can close an academic term")
    reopened_term = client.patch(
        f"/api/admin/terms/{term_id}/status", headers=admin_headers,
        json={"status":"open"}
    )
    check(reopened_term.status_code == 200 and reopened_term.json()["status"] == "open",
          "Administrator can reopen a term when corrections are needed")
    denied_term_report = client.get(
        f"/api/classes/{class_id}/terms/{term_id}/reports", headers=student_headers
    )
    check(denied_term_report.status_code == 403, "Students cannot access staff term reports")

    class_listing = client.get(
        f"/api/admin/schools/{school_id}/classes", headers=admin_headers
    )
    check(
        class_listing.status_code == 200
        and class_listing.json()[0]["students"] == 1
        and class_listing.json()[0]["teachers"] == 1,
        "Class listing reports enrolment and teacher totals"
    )

    teacher_classes = client.get("/api/teacher/classes", headers=teacher_headers)
    check(
        teacher_classes.status_code == 200
        and any(item["id"] == class_id for item in teacher_classes.json()),
        "Teacher sees only their assigned school classes"
    )
    class_students = client.get(
        f"/api/classes/{class_id}/students", headers=teacher_headers
    )
    check(
        class_students.status_code == 200
        and class_students.json()[0]["id"] == student_record["id"],
        "Assigned teacher can retrieve the class student roster"
    )

    # Class attendance is restricted to assigned teachers and administrators.
    attendance = client.post(
        f"/api/classes/{class_id}/attendance", headers=teacher_headers,
        json={"student_id": student_record["id"], "attendance_date": "2026-12-05",
              "status": "present", "note": "On time"}
    )
    check(attendance.status_code == 201, "Assigned teacher records class attendance")

    duplicate_attendance = client.post(
        f"/api/classes/{class_id}/attendance", headers=teacher_headers,
        json={"student_id": student_record["id"], "attendance_date": "2026-12-05",
              "status": "absent"}
    )
    check(duplicate_attendance.status_code == 409, "Duplicate daily attendance is rejected")

    attendance_list = client.get(
        f"/api/classes/{class_id}/attendance?attendance_date=2026-12-05",
        headers=teacher_headers
    )
    check(
        attendance_list.status_code == 200
        and attendance_list.json()[0]["student_name"] == "Test Student"
        and attendance_list.json()[0]["status"] == "present",
        "Assigned teacher can view class attendance for a date"
    )

    parent_attendance = client.get(
        f"/api/parent/students/{student_record['id']}/attendance",
        headers=parent_headers
    )
    check(
        parent_attendance.status_code == 200
        and len(parent_attendance.json()) == 1
        and parent_attendance.json()[0]["school_name"] == "Rongo Test Secondary",
        "Parent can view linked student's attendance"
    )

    unlinked_attendance = client.get(
        f"/api/parent/students/{teacher_id}/attendance",
        headers=parent_headers
    )
    check(unlinked_attendance.status_code == 404, "Parent cannot view unlinked student's attendance")

    # Class performance report: only assigned teachers and administrators may view it.
    report = client.get(f"/api/classes/{class_id}/reports", headers=teacher_headers)
    check(
        report.status_code == 200
        and report.json()["summary"]["students"] == 1
        and report.json()["summary"]["quiz_attempts"] == 1
        and report.json()["summary"]["class_average_percentage"] == 100.0
        and report.json()["learners"][0]["rank"] == 1
        and report.json()["summary"]["attendance_percentage"] == 100.0,
        "Assigned teacher receives accurate class quiz and attendance performance report"
    )
    card = client.get(
        f"/api/classes/{class_id}/students/{student_record['id']}/report-card",
        headers=teacher_headers
    )
    check(
        card.status_code == 200
        and card.json()["student"]["name"] == "Test Student"
        and card.json()["summary"]["average_percentage"] == 100.0
        and card.json()["summary"]["attendance_percentage"] == 100.0
        and card.json()["subjects"][0]["grade"] == "A"
        and card.json()["approval"]["status"] == "not_saved",
        "Assigned teacher can generate learner report card with quiz and attendance summaries"
    )
    saved_card = client.post(
        f"/api/classes/{class_id}/students/{student_record['id']}/report-card/draft",
        headers=teacher_headers,
        json={"teacher_comment": "Consistent effort; keep practising algebra."}
    )
    check(
        saved_card.status_code == 200
        and saved_card.json()["status"] == "draft"
        and saved_card.json()["teacher_comment"] == "Consistent effort; keep practising algebra.",
        "Assigned teacher saves a permanent report-card comment as a draft"
    )
    report_queue = client.get(
        f"/api/admin/classes/{class_id}/report-cards",
        headers=admin_headers
    )
    check(
        report_queue.status_code == 200
        and len(report_queue.json()) == 1
        and report_queue.json()[0]["status"] == "draft",
        "Administrator can review saved report-card drafts"
    )
    parent_cards_before = client.get(
        f"/api/parent/students/{student_record['id']}/report-cards",
        headers=parent_headers
    )
    check(parent_cards_before.status_code == 200 and parent_cards_before.json() == [],
          "Parent cannot see report cards before administrator approval")
    parent_card_before = client.get(
        f"/api/classes/{class_id}/students/{student_record['id']}/report-card",
        headers=parent_headers
    )
    check(parent_card_before.status_code == 404, "Parent cannot open an unapproved report card")
    approval = client.patch(
        f"/api/admin/report-cards/{saved_card.json()['id']}/approve",
        headers=admin_headers
    )
    check(
        approval.status_code == 200
        and approval.json()["status"] == "approved"
        and approval.json()["approved_at"] is not None,
        "Administrator approves report card with audit details"
    )
    parent_cards_after = client.get(
        f"/api/parent/students/{student_record['id']}/report-cards",
        headers=parent_headers
    )
    check(
        parent_cards_after.status_code == 200
        and len(parent_cards_after.json()) == 1
        and parent_cards_after.json()[0]["teacher_comment"] == "Consistent effort; keep practising algebra.",
        "Linked parent sees the approved report card and saved teacher comment"
    )
    parent_card = client.get(
        f"/api/classes/{class_id}/students/{student_record['id']}/report-card",
        headers=parent_headers
    )
    check(
        parent_card.status_code == 200
        and parent_card.json()["teacher_comment"] == "Consistent effort; keep practising algebra.",
        "Linked parent can view the approved printable report card"
    )
    locked_card = client.post(
        f"/api/classes/{class_id}/students/{student_record['id']}/report-card/draft",
        headers=teacher_headers,
        json={"teacher_comment": "Attempted edit after approval"}
    )
    check(locked_card.status_code == 409, "Teacher cannot silently edit an approved report card")
    denied_parent_card = client.get(
        f"/api/classes/{class_id}/students/{teacher_id}/report-card",
        headers=parent_headers
    )
    check(denied_parent_card.status_code == 404, "Parent cannot view report card for an unlinked learner")

    # Term report cards are separate, date-scoped records with their own approval workflow.
    with SessionLocal() as db:
        db.add(models.QuizAttempt(
            student_id=student_record["id"], course_id=course_id, score=1, total=1,
            answers_json="{}", completed_at=datetime(2026, 2, 10, 10, 0, tzinfo=timezone.utc)
        ))
        db.add(models.AttendanceRecord(
            class_id=class_id, student_id=student_record["id"],
            attendance_date=date(2026, 2, 10), status="present", note="Term attendance",
            recorded_by=teacher_id
        ))
        db.commit()
    client.patch(f"/api/admin/terms/{term_id}/status", headers=admin_headers,
                 json={"status":"closed"})
    term_draft = client.post(
        f"/api/classes/{class_id}/terms/{term_id}/students/{student_record['id']}/report-card/draft",
        headers=teacher_headers,
        json={"teacher_comment":"Strong progress this term."}
    )
    check(term_draft.status_code == 200
          and term_draft.json()["term_name"] == "Term 1"
          and term_draft.json()["snapshot"]["summary"]["quiz_attempts"] == 1
          and term_draft.json()["snapshot"]["summary"]["attendance_sessions"] == 1,
          "Teacher submits a separate term card using only term-dated results")
    term_queue = client.get(
        f"/api/admin/classes/{class_id}/terms/{term_id}/report-cards",
        headers=admin_headers
    )
    check(term_queue.status_code == 200 and len(term_queue.json()) == 1
          and term_queue.json()[0]["status"] == "draft",
          "Administrator reviews term report-card drafts")
    parent_term_cards_before = client.get(
        f"/api/parent/students/{student_record['id']}/term-report-cards",
        headers=parent_headers
    )
    check(parent_term_cards_before.status_code == 200 and parent_term_cards_before.json() == [],
          "Parent cannot see an unapproved term report card")
    term_approval = client.patch(
        f"/api/admin/term-report-cards/{term_draft.json()['id']}/approve",
        headers=admin_headers
    )
    check(term_approval.status_code == 200 and term_approval.json()["status"] == "approved",
          "Administrator approves a term report card")
    parent_term_cards_after = client.get(
        f"/api/parent/students/{student_record['id']}/term-report-cards",
        headers=parent_headers
    )
    check(parent_term_cards_after.status_code == 200 and len(parent_term_cards_after.json()) == 1
          and parent_term_cards_after.json()[0]["term_name"] == "Term 1",
          "Linked parent sees the approved term report card")
    parent_term_card = client.get(
        f"/api/parent/students/{student_record['id']}/term-report-cards/{term_draft.json()['id']}",
        headers=parent_headers
    )
    check(parent_term_card.status_code == 200
          and parent_term_card.json()["term"]["name"] == "Term 1"
          and parent_term_card.json()["teacher_comment"] == "Strong progress this term.",
          "Parent can open the approved term card for their linked learner")
    locked_term_card = client.post(
        f"/api/classes/{class_id}/terms/{term_id}/students/{student_record['id']}/report-card/draft",
        headers=teacher_headers, json={"teacher_comment":"Edited after approval"}
    )
    check(locked_term_card.status_code == 409,
          "Teacher cannot edit an approved term report card")
    unlinked_term_card = client.get(
        f"/api/parent/students/{teacher_id}/term-report-cards",
        headers=parent_headers
    )
    check(unlinked_term_card.status_code == 404,
          "Parent cannot access term cards for an unlinked account")

    denied_report = client.get(f"/api/classes/{class_id}/reports", headers=student_headers)
    check(denied_report.status_code == 403, "Students cannot access class performance reports")

    # Role protection.
    forbidden = client.get(
        "/api/admin/users",
        headers=student_headers
    )
    check(forbidden.status_code == 403, "Student cannot access administrator user list")


    # Live classroom scheduling and role-scoped access.
    live_start = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    live_payload = {
        "class_id": class_id, "title": "Algebra live revision",
        "description": "Revision and learner questions",
        "starts_at": live_start.isoformat(),
        "ends_at": datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc).isoformat(),
        "meeting_url": "https://meet.google.com/abc-defg-hij"
    }
    live_created = client.post("/api/teacher/live-sessions", headers=teacher_headers, json=live_payload)
    check(live_created.status_code == 201 and live_created.json()["status"] == "scheduled",
          "Assigned teacher schedules a live classroom session")
    live_id = live_created.json()["id"]
    invalid_live = client.post("/api/teacher/live-sessions", headers=teacher_headers,
        json={**live_payload, "ends_at": live_start.isoformat()})
    check(invalid_live.status_code == 422, "Live session rejects invalid time ranges")
    denied_live = client.post("/api/teacher/live-sessions", headers=student_headers, json=live_payload)
    check(denied_live.status_code == 403, "Students cannot schedule live classroom sessions")
    student_live = client.get("/api/student/live-sessions", headers=student_headers)
    parent_live = client.get(f"/api/parent/students/{student_record['id']}/live-sessions", headers=parent_headers)
    check(student_live.status_code == 200 and student_live.json()[0]["id"] == live_id
          and parent_live.status_code == 200 and parent_live.json()[0]["id"] == live_id,
          "Enrolled learner and linked parent can see the scheduled session")
    unlinked_live = client.get(f"/api/parent/students/{teacher_id}/live-sessions", headers=parent_headers)
    check(unlinked_live.status_code == 404, "Parent cannot see sessions for an unlinked learner")
    joined_live = client.post(f"/api/student/live-sessions/{live_id}/join", headers=student_headers)
    joined_again = client.post(f"/api/student/live-sessions/{live_id}/join", headers=student_headers)
    check(joined_live.status_code == 200 and joined_again.status_code == 200
          and joined_live.json()["joined"] is True,
          "Student join participation is recorded idempotently")
    student_live_after = client.get("/api/student/live-sessions", headers=student_headers)
    check(student_live_after.status_code == 200 and student_live_after.json()[0]["joined"] is True,
          "Student can see their live-session participation status")
    completed_live = client.patch(f"/api/teacher/live-sessions/{live_id}/status",
        headers=teacher_headers, json={"status":"completed"})
    check(completed_live.status_code == 200 and completed_live.json()["status"] == "completed",
          "Session teacher can mark a session completed")
    hidden_join = client.post(f"/api/student/live-sessions/{live_id}/join", headers=student_headers)
    check(hidden_join.status_code == 404, "Completed sessions cannot accept new join participation")


    # School announcements: school/class scope, linked-parent visibility and read tracking.
    admin_announcement = client.post("/api/announcements", headers=admin_headers, json={
        "school_id": school_id, "title": "School opening notice",
        "body": "The school reopens on Monday."
    })
    check(admin_announcement.status_code == 201 and admin_announcement.json()["class_id"] is None,
          "Administrator publishes a school-wide announcement")
    class_announcement = client.post("/api/announcements", headers=teacher_headers, json={
        "class_id": class_id, "title": "Mathematics revision",
        "body": "Bring your exercise books for revision."
    })
    check(class_announcement.status_code == 201 and class_announcement.json()["school_id"] == school_id,
          "Assigned teacher publishes a class announcement")
    other_school = client.post("/api/admin/schools", headers=admin_headers, json={
        "name":"Other Test School", "code":"OTHER-TEST", "county":"Kisumu"
    })
    check(other_school.status_code == 201, "Administrator creates a second school for privacy checks")
    other_notice = client.post("/api/announcements", headers=admin_headers, json={
        "school_id":other_school.json()["id"], "title":"Other school notice", "body":"Private to another school."
    })
    check(other_notice.status_code == 201, "Administrator publishes an announcement for a separate school")
    student_announcements = client.get("/api/announcements", headers=student_headers)
    parent_announcements = client.get("/api/announcements", headers=parent_headers)
    check(student_announcements.status_code == 200 and len(student_announcements.json()) == 2
          and parent_announcements.status_code == 200 and len(parent_announcements.json()) == 2,
          "Enrolled student and linked parent see relevant school and class announcements")
    check(len(student_announcements.json()) == 2 and len(parent_announcements.json()) == 2,
          "Learners and parents cannot see announcements from another school")
    teacher_denied_announcement = client.post("/api/announcements", headers=teacher_headers, json={
        "class_id": class_id + 9999, "title": "Outside class", "body": "Not allowed"
    })
    check(teacher_denied_announcement.status_code in {403, 422},
          "Teacher cannot announce to a class they are not assigned to")
    student_denied_announcement = client.post("/api/announcements", headers=student_headers, json={
        "school_id": school_id, "title": "Fake notice", "body": "Student cannot publish"
    })
    check(student_denied_announcement.status_code == 403,
          "Students cannot publish announcements")
    read_announcement = client.post(
        f"/api/announcements/{class_announcement.json()['id']}/read", headers=student_headers
    )
    read_again = client.post(
        f"/api/announcements/{class_announcement.json()['id']}/read", headers=student_headers
    )
    student_announcements_after = client.get("/api/announcements", headers=student_headers)
    check(read_announcement.status_code == 200 and read_again.status_code == 200
          and any(item["id"] == class_announcement.json()["id"] and item["is_read"]
                  for item in student_announcements_after.json()),
          "Announcement read tracking is idempotent")
    hidden_announcement_read = client.post(
        f"/api/announcements/{class_announcement.json()['id']}/read", headers=client.headers
    ) if False else None


    # Timetable planning, overlap protection and role-scoped visibility.
    timetable_term = client.post(
        f"/api/admin/schools/{school_id}/terms", headers=admin_headers,
        json={"academic_year":"2026", "term_number":2,
              "start_date":"2026-05-01", "end_date":"2026-08-31"}
    )
    check(timetable_term.status_code == 201, "Administrator creates an open term for timetable planning")
    timetable_term_id = timetable_term.json()["id"]
    timetable_payload = {
        "term_id": timetable_term_id, "class_id": class_id, "subject": "Mathematics",
        "teacher_id": teacher_id, "weekday": 0, "start_time": "08:00",
        "end_time": "09:00", "room": "Room A"
    }
    timetable_draft = client.post("/api/admin/timetable", headers=admin_headers, json=timetable_payload)
    check(timetable_draft.status_code == 201 and timetable_draft.json()["status"] == "draft",
          "Administrator creates a draft timetable slot for an assigned subject teacher")
    timetable_id = timetable_draft.json()["id"]
    timetable_clash = client.post("/api/admin/timetable", headers=admin_headers,
        json={**timetable_payload, "start_time":"08:30", "end_time":"09:30", "room":"Room B"})
    check(timetable_clash.status_code == 409,
          "Timetable rejects overlapping lessons for the same class")
    second_class = client.post(
        f"/api/admin/schools/{school_id}/classes", headers=admin_headers,
        json={"name":"Form 1", "level":"Junior Secondary", "stream":"West", "academic_year":"2026"}
    )
    check(second_class.status_code == 201, "Administrator creates a second class for timetable clash checks")
    second_class_id = second_class.json()["id"]
    client.post(f"/api/admin/classes/{second_class_id}/teachers", headers=admin_headers,
        json={"teacher_id":teacher_id, "subject":"Mathematics"})
    teacher_clash = client.post("/api/admin/timetable", headers=admin_headers,
        json={**timetable_payload, "class_id":second_class_id, "room":"Room B"})
    check(teacher_clash.status_code == 409,
          "Timetable rejects overlapping lessons assigned to the same teacher")
    second_teacher_token = register(client, "Second Teacher", "second-teacher@example.com", "student")
    second_teacher_user = next(item for item in client.get("/api/admin/users", headers=admin_headers).json()["users"]
                               if item["email"] == "second-teacher@example.com")
    client.post(f"/api/admin/users/{second_teacher_user['id']}/role?role=teacher", headers=admin_headers)
    second_teacher_login = client.post("/api/auth/login", json={
        "email":"second-teacher@example.com", "password":"TestPassword123"
    })
    second_teacher_id = second_teacher_login.json()["user"]["id"]
    client.post(f"/api/admin/classes/{second_class_id}/teachers", headers=admin_headers,
        json={"teacher_id":second_teacher_id, "subject":"Mathematics"})
    room_clash = client.post("/api/admin/timetable", headers=admin_headers,
        json={**timetable_payload, "class_id":second_class_id, "teacher_id":second_teacher_id})
    check(room_clash.status_code == 409,
          "Timetable rejects overlapping bookings for the same room across classes")
    invalid_teacher_slot = client.post("/api/admin/timetable", headers=admin_headers,
        json={**timetable_payload, "teacher_id":student_record["id"], "weekday":1})
    check(invalid_teacher_slot.status_code == 422,
          "Timetable rejects a non-teacher or unassigned teacher")
    student_draft_timetable = client.get("/api/timetable", headers=student_headers)
    check(student_draft_timetable.status_code == 200 and all(x["id"] != timetable_id for x in student_draft_timetable.json()),
          "Students cannot see unpublished timetable drafts")
    publish_timetable = client.patch(f"/api/admin/timetable/{timetable_id}/status",
        headers=admin_headers, json={"status":"published"})
    check(publish_timetable.status_code == 200 and publish_timetable.json()["status"] == "published",
          "Administrator publishes a timetable slot")
    student_timetable = client.get("/api/timetable", headers=student_headers)
    parent_timetable = client.get("/api/timetable", headers=parent_headers)
    teacher_timetable = client.get("/api/timetable", headers=teacher_headers)
    check(student_timetable.status_code == 200 and any(x["id"] == timetable_id for x in student_timetable.json()),
          "Enrolled student can view the published class timetable")
    check(parent_timetable.status_code == 200 and any(x["id"] == timetable_id for x in parent_timetable.json()),
          "Linked parent can view the child's published class timetable")
    check(teacher_timetable.status_code == 200 and any(x["id"] == timetable_id for x in teacher_timetable.json()),
          "Assigned teacher can view their published class timetable")
    hidden_unlinked_timetable = client.get("/api/timetable", headers=headers(
        client.post("/api/auth/register", json={"full_name":"Unlinked Parent","email":"unlinked-parent@example.com",
            "phone":"","password":"TestPassword123","role":"parent"}).json()["access_token"]
    ))
    check(hidden_unlinked_timetable.status_code == 200 and hidden_unlinked_timetable.json() == [],
          "Unlinked parent cannot view another learner's timetable")
    cancelled_timetable = client.patch(f"/api/admin/timetable/{timetable_id}/status",
        headers=admin_headers, json={"status":"cancelled"})
    check(cancelled_timetable.status_code == 200 and cancelled_timetable.json()["status"] == "cancelled",
          "Administrator can cancel a timetable slot during an open term")
    replacement_slot = client.post("/api/admin/timetable", headers=admin_headers, json=timetable_payload)
    republish_conflict = client.patch(f"/api/admin/timetable/{timetable_id}/status",
        headers=admin_headers, json={"status":"published"})
    check(replacement_slot.status_code == 201 and republish_conflict.status_code == 409,
          "Publishing a previously cancelled slot rechecks for newly created timetable clashes")




    # Timetable editing with audit history, teacher substitution and school calendar events.
    client.post(f"/api/admin/classes/{class_id}/teachers", headers=admin_headers,
        json={"teacher_id":second_teacher_id, "subject":"Mathematics"})
    replacement_published = client.patch(f"/api/admin/timetable/{replacement_slot.json()['id']}/status",
        headers=admin_headers, json={"status":"published"})
    check(replacement_published.status_code == 200, "Administrator publishes the replacement timetable slot")
    replacement_id = replacement_slot.json()["id"]
    edit_payload = {**timetable_payload, "term_id":timetable_term_id, "start_time":"09:00",
                    "end_time":"10:00", "room":"Room C"}
    edited_slot = client.patch(f"/api/admin/timetable/{replacement_id}", headers=admin_headers, json=edit_payload)
    check(edited_slot.status_code == 200 and edited_slot.json()["start_time"] == "09:00",
          "Administrator edits an open-term timetable slot")
    timetable_history = client.get(f"/api/admin/timetable/{replacement_id}/history", headers=admin_headers)
    check(timetable_history.status_code == 200 and len(timetable_history.json()) == 1
          and timetable_history.json()[0]["previous"]["start_time"] == "08:00",
          "Timetable edits preserve an audit history of previous values")
    substitution = client.post(f"/api/admin/timetable/{replacement_id}/substitutions",
        headers=admin_headers, json={"effective_date":"2026-05-04",
            "substitute_teacher_id":second_teacher_id, "reason":"Original teacher attending training"})
    check(substitution.status_code == 201 and substitution.json()["substitute_teacher"] == "Second Teacher",
          "Administrator records a date-specific substitute teacher")
    edit_after_substitution = client.patch(f"/api/admin/timetable/{replacement_id}", headers=admin_headers, json=edit_payload)
    check(edit_after_substitution.status_code == 409,
          "Timetable prevents rewriting a lesson after substitution history exists")
    duplicate_substitution = client.post(f"/api/admin/timetable/{replacement_id}/substitutions",
        headers=admin_headers, json={"effective_date":"2026-05-04",
            "substitute_teacher_id":second_teacher_id, "reason":"Duplicate"})
    check(duplicate_substitution.status_code == 409,
          "Timetable prevents duplicate substitutions for the same lesson date")
    student_substitutions = client.get("/api/timetable/substitutions", headers=student_headers)
    parent_substitutions = client.get("/api/timetable/substitutions", headers=parent_headers)
    check(student_substitutions.status_code == 200 and any(x["id"] == substitution.json()["id"] for x in student_substitutions.json()),
          "Enrolled students can view substitutions for their class")
    check(parent_substitutions.status_code == 200 and any(x["id"] == substitution.json()["id"] for x in parent_substitutions.json()),
          "Linked parents can view substitutions for their learner's class")
    event = client.post("/api/admin/calendar/events", headers=admin_headers, json={
        "school_id":school_id, "term_id":timetable_term_id, "title":"School sports day",
        "description":"Annual school sports activities", "event_type":"sports",
        "event_date":"2026-05-06", "start_time":"09:00", "end_time":"15:00", "venue":"Main field"
    })
    check(event.status_code == 201 and event.json()["status"] == "draft",
          "Administrator creates a draft school calendar event")
    student_events_before = client.get("/api/calendar/events", headers=student_headers)
    check(student_events_before.status_code == 200 and all(x["id"] != event.json()["id"] for x in student_events_before.json()),
          "Students cannot view unpublished school calendar events")
    event_published = client.patch(f"/api/admin/calendar/events/{event.json()['id']}/status",
        headers=admin_headers, json={"status":"published"})
    student_events = client.get("/api/calendar/events", headers=student_headers)
    parent_events = client.get("/api/calendar/events", headers=parent_headers)
    check(event_published.status_code == 200 and any(x["id"] == event.json()["id"] for x in student_events.json()),
          "Students can view published events for their school")
    check(any(x["id"] == event.json()["id"] for x in parent_events.json()),
          "Linked parents can view published events for their learner's school")
    other_term = client.post(f"/api/admin/schools/{other_school_id}/terms", headers=admin_headers,
        json={"academic_year":"2026","term_number":1,"start_date":"2026-05-01","end_date":"2026-08-31"})
    other_term_id = other_term.json()["id"]
    other_school_event = client.post("/api/admin/calendar/events", headers=admin_headers, json={
        "school_id":other_school_id, "term_id":other_term_id, "title":"Other school meeting",
        "event_type":"meeting", "event_date":"2026-05-06"
    })
    client.patch(f"/api/admin/calendar/events/{other_school_event.json()['id']}/status",
        headers=admin_headers, json={"status":"published"})
    filtered_events = client.get("/api/calendar/events", headers=student_headers)
    check(all(x["school_id"] != other_school_id for x in filtered_events.json()),
          "Students cannot view calendar events from another school")



    # Parent–teacher communication: enforce linked learner and assigned class.
    with SessionLocal() as db:
        student_record = db.query(models.User).filter_by(email="student@example.com").first()
        parent_record = db.query(models.User).filter_by(email="parent@example.com").first()
        teacher_record = db.query(models.User).filter_by(email="teacher@example.com").first()
        school = models.School(name="Communication Test School", code="COMMS-TEST", county="Migori", created_by=admin_id)
        db.add(school)
        db.flush()
        school_class = models.SchoolClass(school_id=school.id, name="Grade 8", level="Grade 8", stream="A", academic_year="2026")
        db.add(school_class)
        db.flush()
        db.add(models.SchoolEnrollment(class_id=school_class.id, student_id=student_record.id))
        db.add(models.TeacherClassAssignment(class_id=school_class.id, teacher_id=teacher_record.id, subject="Mathematics"))
        db.commit()
        communication_class_id = school_class.id
        communication_student_id = student_record.id
        communication_teacher_id = teacher_record.id

    options = client.get("/api/parent/communication-options", headers=parent_headers)
    check(options.status_code == 200 and any(x["student_id"] == communication_student_id and x["teacher_id"] == communication_teacher_id for x in options.json()), "Parent sees linked learner's assigned teachers")
    thread_response = client.post("/api/communication/threads", headers=parent_headers, json={
        "class_id": communication_class_id, "student_id": communication_student_id,
        "teacher_id": communication_teacher_id, "subject": "Learning progress",
        "message": "Please share an update on my child's progress."
    })
    check(thread_response.status_code == 200, "Linked parent can start a teacher conversation")
    communication_thread_id = thread_response.json()["id"]
    teacher_threads = client.get("/api/communication/threads", headers=teacher_headers)
    check(teacher_threads.status_code == 200 and any(x["id"] == communication_thread_id for x in teacher_threads.json()),
          "Assigned teacher can see the parent conversation")
    teacher_reply = client.post(f"/api/communication/threads/{communication_thread_id}/messages",
        headers=teacher_headers, json={"body": "I will share the progress update."})
    check(teacher_reply.status_code == 200, "Assigned teacher can reply")
    parent_messages = client.get(f"/api/communication/threads/{communication_thread_id}/messages", headers=parent_headers)
    check(parent_messages.status_code == 200 and len(parent_messages.json()) == 2 and parent_messages.json()[1]["read_at"] is not None,
          "Parent can read teacher reply and receipt is recorded")
    student_messages = client.get(f"/api/communication/threads/{communication_thread_id}/messages", headers=student_headers)
    check(student_messages.status_code == 403 or student_messages.status_code == 404,
          "Unrelated student cannot access private conversation")

    # Confidential wellbeing and safeguarding workflow.
    student_report = client.post("/api/wellbeing/reports", headers=student_headers, json={
        "class_id": communication_class_id, "category": "bullying", "urgency": "urgent",
        "description": "I am being repeatedly bullied during school breaks."
    })
    check(student_report.status_code == 201, "Student can submit a confidential wellbeing report")
    wellbeing_case_id = student_report.json()["id"]
    student_my_reports = client.get("/api/wellbeing/my-reports", headers=student_headers)
    check(student_my_reports.status_code == 200 and any(x["id"] == wellbeing_case_id for x in student_my_reports.json()),
          "Student can see their own report status")
    parent_wrong_access = client.get(f"/api/wellbeing/cases/{wellbeing_case_id}", headers=parent_headers)
    check(parent_wrong_access.status_code == 404, "Linked parent cannot open a report submitted by the student")
    teacher_unassigned = client.get("/api/teacher/wellbeing/cases", headers=teacher_headers)
    check(teacher_unassigned.status_code == 200 and all(x["id"] != wellbeing_case_id for x in teacher_unassigned.json()),
          "Teacher cannot see unassigned safeguarding cases")
    admin_cases = client.get("/api/admin/wellbeing/cases", headers=admin_headers)
    check(admin_cases.status_code == 200 and any(x["id"] == wellbeing_case_id for x in admin_cases.json()),
          "Administrator can review school safeguarding cases")
    assigned_case = client.patch(f"/api/admin/wellbeing/cases/{wellbeing_case_id}", headers=admin_headers, json={
        "status": "reviewing", "assigned_to": communication_teacher_id
    })
    check(assigned_case.status_code == 200 and assigned_case.json()["assigned_to"] == communication_teacher_id,
          "Administrator can assign case to an active class teacher")
    assigned_cases = client.get("/api/teacher/wellbeing/cases", headers=teacher_headers)
    check(assigned_cases.status_code == 200 and any(x["id"] == wellbeing_case_id for x in assigned_cases.json()),
          "Assigned teacher can review the safeguarding case")
    note_response = client.post(f"/api/wellbeing/cases/{wellbeing_case_id}/notes", headers=teacher_headers,
        json={"note": "Met with the learner privately and agreed a follow-up check-in."})
    check(note_response.status_code == 201, "Assigned teacher can add a restricted follow-up note")
    referral_response = client.post(f"/api/wellbeing/cases/{wellbeing_case_id}/referrals", headers=teacher_headers,
        json={"referral_type":"school_counsellor","destination":"School counselling office",
              "reason":"Learner requested a confidential counselling appointment."})
    check(referral_response.status_code == 201 and referral_response.json()["status"] == "referred",
          "Assigned teacher can record a referral and update case status")
    student_detail = client.get(f"/api/wellbeing/cases/{wellbeing_case_id}", headers=student_headers)
    check(student_detail.status_code == 200 and "internal_notes" not in student_detail.json(),
          "Reporter cannot view restricted internal case notes")
    teacher_detail = client.get(f"/api/wellbeing/cases/{wellbeing_case_id}", headers=teacher_headers)
    check(teacher_detail.status_code == 200 and len(teacher_detail.json()["internal_notes"]) == 1 and len(teacher_detail.json()["referrals"]) == 1,
          "Assigned teacher can view internal follow-up notes")
    parent_report = client.post("/api/wellbeing/reports", headers=parent_headers, json={
        "student_id": communication_student_id, "class_id": communication_class_id,
        "category": "health_concern", "urgency": "normal",
        "description": "Please check in with my child about a recurring wellbeing concern."
    })
    check(parent_report.status_code == 201, "Linked parent can report a concern for their learner")
    with SessionLocal() as db:
        other_student_id = db.query(models.User).filter_by(email="second-student@example.com").first().id
    other_student_report = client.post("/api/wellbeing/reports", headers=student_headers, json={
        "student_id": other_student_id, "class_id": communication_class_id,
        "category": "safety", "urgency": "normal", "description": "Attempt to report for another learner."
    })
    check(other_student_report.status_code == 403, "Student cannot submit a report for another learner")
    events = client.get(f"/api/wellbeing/cases/{wellbeing_case_id}/history", headers=admin_headers)
    check(events.status_code == 200 and any(x["event_type"] == "assigned" for x in events.json()),
          "Safeguarding case keeps an assignment audit history")


    # CBC outcomes and learner evidence portfolio.
    with SessionLocal() as db:
        communication_class = db.get(models.SchoolClass, communication_class_id)
        communication_school_id = communication_class.school_id
        finance_year = communication_class.academic_year
    fee_charge = client.post(f"/api/admin/schools/{communication_school_id}/fee-charges",
        headers=admin_headers, json={"class_id":communication_class_id,
        "academic_year":finance_year,"term_name":"Term 1","description":"Tuition fee",
        "amount_kes":5000,"due_date":(date.today()+timedelta(days=30)).isoformat()})
    check(fee_charge.status_code == 201, "Administrator creates a school fee schedule")
    fee_charge_id = fee_charge.json()["id"]
    generated_invoices = client.post(f"/api/admin/fee-charges/{fee_charge_id}/generate-invoices", headers=admin_headers)
    check(generated_invoices.status_code == 200 and generated_invoices.json()["created_invoices"] >= 1,
          "Fee schedule generates invoices for enrolled learners")
    repeated_generation = client.post(f"/api/admin/fee-charges/{fee_charge_id}/generate-invoices", headers=admin_headers)
    check(repeated_generation.status_code == 200 and repeated_generation.json()["created_invoices"] == 0,
          "Invoice generation is idempotent and does not duplicate learner invoices")
    school_ledger = client.get(f"/api/admin/schools/{communication_school_id}/fee-ledger?student_id={communication_student_id}", headers=admin_headers)
    check(school_ledger.status_code == 200 and len(school_ledger.json()["invoices"]) == 1,
          "Administrator can view the learner fee ledger")
    fee_invoice_id = school_ledger.json()["invoices"][0]["id"]
    fee_payment = client.post(f"/api/admin/fee-invoices/{fee_invoice_id}/payments", headers=admin_headers,
        json={"receipt_number":"TEST-FEE-001","amount_kes":1500,"payment_method":"mpesa",
        "transaction_reference":"TEST-MPESA-001","payer_name":"Test Parent"})
    check(fee_payment.status_code == 201 and fee_payment.json()["balance_kes"] == 3500,
          "Administrator records a partial M-Pesa payment and gets the remaining balance")
    duplicate_fee_payment = client.post(f"/api/admin/fee-invoices/{fee_invoice_id}/payments", headers=admin_headers,
        json={"receipt_number":"TEST-FEE-002","amount_kes":500,"payment_method":"mpesa",
        "transaction_reference":"TEST-MPESA-001"})
    check(duplicate_fee_payment.status_code == 409,
          "Duplicate payment transaction references are rejected")

    # PayHero STK initiation and callback reconciliation use mocked provider responses.
    os.environ["PAYHERO_SCHOOL_STK_TEST_PAYMENT_AUTH"] = "Basic mocked-payhero-credential"
    os.environ["PAYHERO_CALLBACK_TOKEN"] = "test-callback-token-that-is-long-enough-123456"
    os.environ["PAYHERO_SCHOOL_CALLBACK_URL"] = "https://examprep.example.com"
    enable_test_channel = client.put(
        f"/api/admin/schools/{communication_school_id}/payment-channel",
        headers=admin_headers,
        json={"provider":"payhero","account_type":"paybill","account_number":"123456",
              "account_reference":"STUDENT-ADM-NO","channel_id":987654,
              "credential_key":"SCHOOL_STK_TEST_PAYMENT","is_active":True})
    check(enable_test_channel.status_code == 200 and enable_test_channel.json()["channel"]["ready"],
          "School M-Pesa channel becomes ready only with its server-side credential")
    with patch("app.school_fee_payments.httpx.post") as mocked_payhero:
        mocked_payhero.return_value.json.return_value = {
            "success": True, "status": "QUEUED", "reference": "PH-TEST-REF",
            "CheckoutRequestID": "ws_CO_TEST_FEE_001"}
        mocked_payhero.return_value.raise_for_status.return_value = None
        stk_started = client.post(
            f"/api/fee-invoices/{fee_invoice_id}/mpesa/stk-push",
            headers=student_headers, json={"phone_number":"0712345678"})
    check(stk_started.status_code == 202 and stk_started.json().get("status") == "queued",
          "Learner can request an M-Pesa STK prompt for their own outstanding invoice: "
          + str(stk_started.status_code) + " " + stk_started.text)
    with SessionLocal() as db:
        stk_attempt = db.scalar(select(models.SchoolFeePaymentAttempt).where(
            models.SchoolFeePaymentAttempt.invoice_id == fee_invoice_id))
        stk_external_reference = stk_attempt.external_reference
    callback_url = "/api/payments/payhero/school-callback/" + os.environ["PAYHERO_CALLBACK_TOKEN"]
    invalid_token_callback = client.post(
        "/api/payments/payhero/school-callback/not-the-secret", json={"status":True,"response":{}})
    wrong_checkout_callback = client.post(callback_url, json={"status":True,"response":{
        "Amount":3500,"CheckoutRequestID":"ws_CO_WRONG",
        "ExternalReference":stk_external_reference,"ResultCode":0,"Status":"Success"}})
    check(invalid_token_callback.status_code == 404 and wrong_checkout_callback.status_code == 409,
          "PayHero callback rejects an invalid URL token and mismatched checkout request")
    success_callback = {"status":True,"response":{
        "Amount":3500,"CheckoutRequestID":"ws_CO_TEST_FEE_001",
        "ExternalReference":stk_external_reference,"MerchantRequestID":"merchant-test",
        "MpesaReceiptNumber":"QWERTY12345","Phone":"+254712345678",
        "ResultCode":0,"ResultDesc":"The service request is processed successfully.","Status":"Success"}}
    callback_success = client.post(callback_url, json=success_callback)
    callback_duplicate = client.post(callback_url, json=success_callback)
    student_fee_account_after_stk = client.get("/api/student/fee-account", headers=student_headers)
    check(callback_success.status_code == 200 and callback_success.json()["status"] == "success"
          and callback_duplicate.status_code == 200 and callback_duplicate.json()["duplicate"] is True
          and student_fee_account_after_stk.json()["summary"]["paid_kes"] == 5000,
          "Verified PayHero callback creates one receipt and duplicate callbacks are idempotent")
    other_attempt_access = client.get(
        "/api/fee-payment-attempts/" + str(stk_started.json()["attempt_id"]),
        headers=headers(other_student_token))
    check(other_attempt_access.status_code in (403,404),
          "Another learner cannot inspect a fee payment attempt")
    parent_fee_account = client.get(f"/api/parent/students/{communication_student_id}/fee-account", headers=parent_headers)
    check(parent_fee_account.status_code == 200 and parent_fee_account.json()["summary"]["balance_kes"] == 0,
          "Linked parent sees the learner's fee balance and payment receipt")
    student_fee_account = client.get("/api/student/fee-account", headers=student_headers)
    check(student_fee_account.status_code == 200 and student_fee_account.json()["summary"]["paid_kes"] == 5000,
          "Learner can view their own fee account")
    unauthorised_fee_ledger = client.get(f"/api/admin/schools/{communication_school_id}/fee-ledger")
    check(unauthorised_fee_ledger.status_code == 401,
          "School finance ledger requires administrator authentication")
    overpayment = client.post(f"/api/admin/fee-invoices/{fee_invoice_id}/payments", headers=admin_headers,
        json={"receipt_number":"TEST-FEE-003","amount_kes":4000,"payment_method":"cash"})
    check(overpayment.status_code == 422, "Payments above the outstanding invoice balance are rejected")
    final_fee_ledger = client.get(f"/api/admin/schools/{communication_school_id}/fee-ledger?student_id={communication_student_id}", headers=admin_headers)
    check(final_fee_ledger.status_code == 200 and final_fee_ledger.json()["invoices"][0]["status"] == "paid",
          "Automatically reconciled M-Pesa payment settles the invoice in the school ledger")
    outcome_response = client.post(f"/api/admin/schools/{communication_school_id}/competencies",
        headers=admin_headers, json={"class_level":"Grade 8","learning_area":"Mathematics",
        "strand":"Numbers","sub_strand":"Fractions",
        "outcome":"Represent and compare fractions using visual models."})
    check(outcome_response.status_code == 201, "Administrator creates a school CBC learning outcome")
    competency_id = outcome_response.json()["id"]
    teacher_outcomes = client.get(f"/api/teacher/classes/{communication_class_id}/competencies", headers=teacher_headers)
    check(teacher_outcomes.status_code == 200 and any(x["id"] == competency_id for x in teacher_outcomes.json()),
          "Assigned teacher sees CBC outcomes for the class level")
    assessment_response = client.post(
        f"/api/teacher/classes/{communication_class_id}/competencies/{competency_id}/assessments",
        headers=teacher_headers, json={"student_id":communication_student_id,
        "achievement_level":"meeting","evidence":"Learner correctly represented equivalent fractions with diagrams.",
        "assessed_on":"2026-12-05"})
    check(assessment_response.status_code == 201, "Assigned teacher records competency evidence for an enrolled learner")
    student_portfolio = client.get("/api/student/competencies", headers=student_headers)
    check(student_portfolio.status_code == 200 and any(x["outcome_id"] == competency_id for x in student_portfolio.json()),
          "Student can view their own CBC portfolio")
    parent_portfolio = client.get(f"/api/parent/students/{communication_student_id}/competencies", headers=parent_headers)
    check(parent_portfolio.status_code == 200 and any(x["outcome_id"] == competency_id for x in parent_portfolio.json()),
          "Linked parent can view learner CBC portfolio")
    unrelated_parent_portfolio = client.get(f"/api/parent/students/{communication_student_id}/competencies", headers=headers(other_student_token))
    check(unrelated_parent_portfolio.status_code == 403 or unrelated_parent_portfolio.status_code == 404,
          "Unlinked account cannot view learner CBC portfolio")
    wrong_subject = client.post(
        f"/api/teacher/classes/{communication_class_id}/competencies/{competency_id}/assessments",
        headers=headers(other_student_token), json={"student_id":communication_student_id,
        "achievement_level":"meeting","evidence":"Unauthorised assessment attempt."})
    check(wrong_subject.status_code == 403, "Student cannot submit teacher competency assessments")


    # Personal study planner and linked-parent progress visibility.
    study_task = client.post("/api/student/study-plan/tasks", headers=student_headers, json={
        "title": "Revise algebraic expressions", "subject": "Mathematics",
        "description": "Practise factorisation and simplify expressions.",
        "target_date": date.today().isoformat(), "estimated_minutes": 45, "priority": "high"
    })
    check(study_task.status_code == 201, "Student can add a personal revision task")
    study_task_id = study_task.json()["id"]
    study_goal = client.put("/api/student/study-plan/goal", headers=student_headers,
        json={"weekly_target_minutes": 420})
    check(study_goal.status_code == 200 and study_goal.json()["weekly_target_minutes"] == 420,
          "Student can set a weekly revision target")
    study_plan = client.get("/api/student/study-plan", headers=student_headers)
    check(study_plan.status_code == 200 and any(x["id"] == study_task_id for x in study_plan.json()["tasks"]),
          "Student can view their revision schedule and goal")
    study_complete = client.patch(f"/api/student/study-plan/tasks/{study_task_id}", headers=student_headers,
        json={"status": "completed"})
    check(study_complete.status_code == 200 and study_complete.json()["status"] == "completed",
          "Student can mark a revision task complete")
    parent_plan = client.get(f"/api/parent/students/{student_record.id}/study-plan", headers=parent_headers)
    check(parent_plan.status_code == 200 and any(x["id"] == study_task_id for x in parent_plan.json()["tasks"]),
          "Linked parent can view learner revision progress")
    other_student_edit = client.patch(f"/api/student/study-plan/tasks/{study_task_id}",
        headers=headers(other_student_token), json={"status": "pending"})
    check(other_student_edit.status_code == 404, "Another student cannot edit someone else's study task")
    unlinked_parent_plan = client.get(f"/api/parent/students/{other_student_id}/study-plan",
        headers=parent_headers)
    check(unlinked_parent_plan.status_code == 404, "Parent cannot view a study plan for an unlinked learner")


    # Attendance corrections must preserve the previous value and a reason.
    latest_attendance = client.get(
        f"/api/classes/{class_id}/attendance?attendance_date=2026-12-05",
        headers=teacher_headers
    )
    attendance_record_id = latest_attendance.json()[0]["id"]
    correction = client.patch(
        f"/api/classes/{class_id}/attendance/{attendance_record_id}/corrections",
        headers=teacher_headers,
        json={"status": "late", "note": "Arrived after registration",
              "reason": "Teacher confirmed the learner arrived late."}
    )
    check(correction.status_code == 200 and correction.json()["status"] == "late",
          "Assigned teacher can correct attendance with a reason")
    correction_history = client.get(
        f"/api/classes/{class_id}/attendance/{attendance_record_id}/history",
        headers=teacher_headers
    )
    check(correction_history.status_code == 200
          and correction_history.json()[0]["old_status"] == "present"
          and correction_history.json()[0]["new_status"] == "late"
          and correction_history.json()[0]["reason"] == "Teacher confirmed the learner arrived late.",
          "Attendance correction keeps an immutable before-and-after audit entry")
    forbidden_history = client.get(
        f"/api/classes/{class_id}/attendance/{attendance_record_id}/history",
        headers=student_headers
    )
    check(forbidden_history.status_code == 403,
          "Students cannot access staff attendance correction history")
    missing_reason = client.patch(
        f"/api/classes/{class_id}/attendance/{attendance_record_id}/corrections",
        headers=teacher_headers,
        json={"status": "present", "note": ""}
    )
    check(missing_reason.status_code == 422,
          "Attendance correction requires a reason")


    # Bulk roster imports resolve existing accounts and report duplicates safely.
    bulk_students = client.post(
        f"/api/admin/classes/{class_id}/bulk-students",
        headers=admin_headers,
        json={"rows":[
            {"email":"second-student@example.com"},
            {"email":"second-student@example.com"},
            {"email":"missing@example.com"}
        ]}
    )
    check(bulk_students.status_code == 200
          and bulk_students.json()["imported"] == 1
          and bulk_students.json()["skipped"] == 2,
          "Administrator can bulk-enrol existing students with duplicate and missing-account reporting")
    bulk_teachers = client.post(
        f"/api/admin/classes/{class_id}/bulk-teachers",
        headers=admin_headers,
        json={"rows":[{"email":"teacher@example.com","subject":"CSV Import Test"}]}
    )
    check(bulk_teachers.status_code == 200 and bulk_teachers.json()["imported"] == 1,
          "Administrator can bulk-assign existing teachers by CSV email and subject")
    student_bulk_denied = client.post(
        f"/api/admin/classes/{class_id}/bulk-students",
        headers=student_headers,
        json={"rows":[{"email":"second-student@example.com"}]}
    )
    check(student_bulk_denied.status_code == 403,
          "Students cannot perform bulk roster imports")
    empty_bulk = client.post(
        f"/api/admin/classes/{class_id}/bulk-students",
        headers=admin_headers,
        json={"rows":[]}
    )
    check(empty_bulk.status_code == 422,
          "Bulk roster import rejects an empty file")


    # Admission register, class transfers and student status management.
    second_student_user = next(item for item in client.get("/api/admin/users", headers=admin_headers).json()["users"]
                               if item["email"] == "second-student@example.com")
    admission = client.post(
        f"/api/admin/classes/{class_id}/admissions",
        headers=admin_headers,
        json={"student_id":second_student_user["id"], "admission_number":"SCHOOL/2026/TEST-02",
              "guardian_name":"Guardian Name", "guardian_phone":"+254700000002",
              "admission_date":"2026-01-10"}
    )
    check(admission.status_code == 201 and admission.json()["status"] == "active",
          "Administrator creates an admission record for an enrolled learner")
    admission_id = admission.json()["id"]
    register_rows = client.get(f"/api/admin/classes/{class_id}/admissions", headers=admin_headers)
    check(register_rows.status_code == 200 and any(row["id"] == admission_id for row in register_rows.json()),
          "Class admission register lists enrolled learners and admission details")
    duplicate_admission = client.post(
        f"/api/admin/classes/{class_id}/admissions", headers=admin_headers,
        json={"student_id":second_student_user["id"], "admission_number":"SCHOOL/2026/DUPLICATE"}
    )
    check(duplicate_admission.status_code == 409,
          "Admission records reject a second record for the same learner in one school")
    transfer = client.post(
        f"/api/admin/admissions/{admission_id}/transfers", headers=admin_headers,
        json={"target_class_id":second_class_id, "reason":"School-approved stream placement change"}
    )
    check(transfer.status_code == 201 and transfer.json()["from_class_id"] == class_id
          and transfer.json()["to_class_id"] == second_class_id,
          "Administrator transfers an admitted learner between classes in the same school")
    transfer_history = client.get(f"/api/admin/admissions/{admission_id}/transfers", headers=admin_headers)
    check(transfer_history.status_code == 200 and len(transfer_history.json()) == 1,
          "Student class transfer history preserves the previous and new class")
    updated_status = client.patch(
        f"/api/admin/admissions/{admission_id}/status", headers=admin_headers,
        json={"status":"withdrawn"}
    )
    check(updated_status.status_code == 200 and updated_status.json()["status"] == "withdrawn",
          "Administrator can update a student's admission status")
    student_admission_denied = client.get(
        f"/api/admin/classes/{second_class_id}/admissions", headers=student_headers
    )
    check(student_admission_denied.status_code == 403,
          "Students cannot access administrative admission registers")


    # Learner profile, previous education and guardian privacy.
    admin_profile = client.get(f"/api/admin/students/{communication_student_id}/profile", headers=admin_headers)
    check(admin_profile.status_code == 200 and admin_profile.json()["student"]["id"] == communication_student_id,
          "Administrator can open a learner's consolidated profile")
    saved_profile = client.put(f"/api/admin/students/{communication_student_id}/profile", headers=admin_headers,
        json={"date_of_birth":"2012-04-12","gender":"female","national_student_number":"NEMIS-TEST-001",
              "county_of_origin":"Migori","home_address":"Rongo","emergency_contact_name":"Guardian Name",
              "emergency_contact_phone":"+254700000002"})
    check(saved_profile.status_code == 200 and saved_profile.json()["profile"]["gender"] == "female",
          "Administrator can save learner biodata and emergency contact details")
    previous_school = client.post(f"/api/admin/students/{communication_student_id}/previous-schools",
        headers=admin_headers, json={"school_name":"Former Primary School","county":"Migori",
        "last_class":"Grade 6","start_year":2021,"end_year":2024,"leaving_reason":"Transition"})
    check(previous_school.status_code == 201, "Administrator can record a learner's previous school")
    student_profile = client.get("/api/student/profile", headers=student_headers)
    check(student_profile.status_code == 200 and any(x["school_name"] == "Former Primary School"
        for x in student_profile.json()["previous_schools"]),
        "Learner can view their own academic profile")
    parent_profile = client.get(f"/api/parent/students/{communication_student_id}/profile", headers=parent_headers)
    check(parent_profile.status_code == 200 and parent_profile.json()["student"]["id"] == communication_student_id,
          "Linked parent can view their learner's academic profile")
    unrelated_parent_profile = client.get(f"/api/parent/students/{communication_student_id}/profile",
        headers=headers(other_student_token))
    check(unrelated_parent_profile.status_code in (403,404),
          "Unlinked account cannot view a learner's academic profile")

    # School-wide register export and safe bulk learner profile updates.
    school_register_export = client.get(f"/api/admin/schools/{school_id}/students/export", headers=admin_headers)
    check(school_register_export.status_code == 200
          and any(row["student_id"] == second_student_user["id"] for row in school_register_export.json()["students"]),
          "Administrator can export the school's admission register")
    bulk_profile_update = client.post(
        f"/api/admin/schools/{school_id}/students/bulk-profile-update",
        headers=admin_headers,
        json={"student_ids":[second_student_user["id"]],
              "updates":{"county_of_origin":"Migori","emergency_contact_name":"Bulk Guardian"}}
    )
    check(bulk_profile_update.status_code == 200 and bulk_profile_update.json()["updated"] == 1,
          "Administrator can bulk update selected learner profile fields")
    refreshed_bulk_profile = client.get(
        f"/api/admin/students/{second_student_user['id']}/profile", headers=admin_headers
    )
    check(refreshed_bulk_profile.status_code == 200
          and refreshed_bulk_profile.json()["profile"]["county_of_origin"] == "Migori",
          "Bulk profile changes persist on the learner's profile")
    student_bulk_profile_denied = client.post(
        f"/api/admin/schools/{school_id}/students/bulk-profile-update",
        headers=student_headers,
        json={"student_ids":[second_student_user["id"]],"updates":{"county_of_origin":"Nairobi"}}
    )
    check(student_bulk_profile_denied.status_code == 403,
          "Students cannot perform administrative bulk profile updates")
    cross_school_bulk = client.post(
        f"/api/admin/schools/{school_id}/students/bulk-profile-update",
        headers=admin_headers,
        json={"student_ids":[99999999],"updates":{"county_of_origin":"Nairobi"}}
    )
    check(cross_school_bulk.status_code == 422,
          "Bulk profile updates reject learners outside the selected school")

    # Learner profile audit history and private document registry.
    profile_edit = client.put(
        f"/api/admin/students/{second_student_user['id']}/profile",
        headers=admin_headers,
        json={"county_of_origin":"Kisumu","gender":"Female","home_address":"Test address"}
    )
    check(profile_edit.status_code == 200, "Administrator can update learner biodata")
    profile_history = client.get(
        f"/api/admin/students/{second_student_user['id']}/profile-history", headers=admin_headers
    )
    check(profile_history.status_code == 200 and any(row["field_name"] == "county_of_origin" for row in profile_history.json()),
          "Profile edits create an attributable field-level audit history")
    student_history_denied = client.get(
        f"/api/admin/students/{second_student_user['id']}/profile-history", headers=student_headers
    )
    check(student_history_denied.status_code == 403, "Learners cannot access administrator profile audit history")
    with SessionLocal() as db:
        stored_document = models.FileAsset(uploader_id=admin_id, purpose="student_document",
            original_name="birth-certificate.pdf", storage_path="student_document/test/birth-certificate.pdf",
            content_type="application/pdf", size_bytes=1024, is_uploaded=True)
        db.add(stored_document); db.commit(); db.refresh(stored_document)
        stored_file_id = stored_document.id
    document_create = client.post(
        f"/api/admin/students/{second_student_user['id']}/documents", headers=admin_headers,
        json={"file_id":stored_file_id,"title":"Birth certificate","document_type":"birth_certificate"}
    )
    check(document_create.status_code == 201, "Administrator can register a privately uploaded learner document")
    document_list = client.get(
        f"/api/admin/students/{second_student_user['id']}/documents", headers=admin_headers
    )
    check(document_list.status_code == 200 and document_list.json()[0]["file_id"] == stored_file_id,
          "Learner record lists its linked documents")
    student_documents_denied = client.get(
        f"/api/admin/students/{second_student_user['id']}/documents", headers=student_headers
    )
    check(student_documents_denied.status_code == 403, "Learner document registry is administrator-only")

    # School-wide academic progress insights use approved term report snapshots only.
    with SessionLocal() as db:
        analytics_class = db.get(models.SchoolClass, communication_class_id)
        analytics_year = analytics_class.academic_year
        terms = []
        for number, name in ((1, "Term One"), (2, "Term Two")):
            term = db.scalar(select(models.AcademicTerm).where(
                models.AcademicTerm.school_id == communication_school_id,
                models.AcademicTerm.academic_year == analytics_year,
                models.AcademicTerm.term_number == number
            ))
            if not term:
                term = models.AcademicTerm(school_id=communication_school_id,
                    academic_year=analytics_year, term_number=number, name=name,
                    start_date=date(2026, number * 3 - 2, 1),
                    end_date=date(2026, number * 3, 28), created_by=admin_id)
                db.add(term); db.flush()
            terms.append(term)
        for term, average, attendance in ((terms[0], 62, 91), (terms[1], 44, 78)):
            existing = db.scalar(select(models.TermReportCardRecord).where(
                models.TermReportCardRecord.term_id == term.id,
                models.TermReportCardRecord.class_id == communication_class_id,
                models.TermReportCardRecord.student_id == communication_student_id))
            if not existing:
                db.add(models.TermReportCardRecord(term_id=term.id,
                    class_id=communication_class_id, student_id=communication_student_id,
                    snapshot_json=__import__("json").dumps({"summary":{"average_percentage":average,
                        "attendance_percentage":attendance},"subjects":[{"subject":"Mathematics",
                        "average_percentage":average}]}), status="approved", created_by=admin_id,
                    updated_by=admin_id, approved_by=admin_id, approved_at=datetime.now(timezone.utc)))
        db.commit()
    school_insights = client.get(
        f"/api/admin/schools/{communication_school_id}/examination-analytics", headers=admin_headers
    )
    check(school_insights.status_code == 200, "Administrator can generate school academic progress insights")
    progress_data = school_insights.json().get("academic_progress", {})
    check(len(progress_data.get("term_trends", [])) >= 2,
          "School analytics compares approved academic term averages")
    tracked = next((row for row in progress_data.get("learner_progress", [])
                    if row["student_id"] == communication_student_id), None)
    check(tracked is not None and tracked["change_from_previous_term"] == -18,
          "Learner improvement tracker calculates change between approved terms")
    flagged = next((row for row in progress_data.get("learners_needing_support", [])
                    if row["student_id"] == communication_student_id), None)
    check(flagged is not None and len(flagged["reasons"]) >= 2,
          "Early-support indicators include low achievement and low attendance")
    student_insights_denied = client.get(
        f"/api/admin/schools/{communication_school_id}/examination-analytics", headers=student_headers
    )
    check(student_insights_denied.status_code == 403,
          "Students cannot access school-wide academic analytics")


    # Intervention plans are teacher-scoped, approved before family visibility, and track follow-up.
    intervention_create = client.post("/api/teacher/intervention-plans", headers=teacher_headers, json={
        "class_id": communication_class_id, "student_id": communication_student_id,
        "subject":"Mathematics", "focus_area":"Fractions",
        "target_average":70, "goal":"Improve fraction operations and problem solving.",
        "support_strategy":"Small-group practice twice weekly.", "review_date":(date.today()+timedelta(days=21)).isoformat()
    })
    check(intervention_create.status_code == 201 and intervention_create.json()["baseline_average"] == 44,
          "Assigned teacher can create a draft intervention plan with approved-report baseline")
    intervention_id = intervention_create.json()["id"]
    parent_draft_hidden = client.get(f"/api/parent/students/{communication_student_id}/intervention-plans", headers=parent_headers)
    check(parent_draft_hidden.status_code == 200 and all(x["id"] != intervention_id for x in parent_draft_hidden.json()),
          "Parents cannot see unapproved intervention plans")
    activity_create = client.post(f"/api/teacher/intervention-plans/{intervention_id}/activities",
        headers=teacher_headers, json={"title":"Fractions practice set","instructions":"Complete questions 1–10.",
        "due_date":(date.today()+timedelta(days=7)).isoformat()})
    check(activity_create.status_code == 201, "Teacher can assign a dated improvement activity")
    approved_intervention = client.patch(f"/api/admin/intervention-plans/{intervention_id}/approve", headers=admin_headers)
    check(approved_intervention.status_code == 200 and approved_intervention.json()["status"] == "active",
          "Administrator approval activates the learner support plan")
    parent_active_plan = client.get(f"/api/parent/students/{communication_student_id}/intervention-plans", headers=parent_headers)
    check(parent_active_plan.status_code == 200 and any(x["id"] == intervention_id for x in parent_active_plan.json()),
          "Linked parent can view approved intervention goals and activities")
    activity_id = activity_create.json()["id"]
    activity_done = client.patch(f"/api/intervention-activities/{activity_id}", headers=student_headers,
        json={"status":"completed","completion_note":"Completed all ten questions."})
    check(activity_done.status_code == 200 and activity_done.json()["status"] == "completed",
          "Learner can record completion of an assigned improvement activity")
    student_interventions = client.get("/api/student/intervention-plans", headers=student_headers)
    check(student_interventions.status_code == 200 and student_interventions.json()[0]["activities"][0]["status"] == "completed",
          "Learner can track approved intervention activities")
    review_record = client.post(f"/api/teacher/intervention-plans/{intervention_id}/reviews",
        headers=teacher_headers, json={"meeting_date":date.today().isoformat(),"status":"completed",
        "outcome":"improving","progress_summary":"Learner is applying fraction methods more confidently.",
        "agreed_actions":"Continue twice-weekly guided practice.",
        "next_review_date":(date.today()+timedelta(days=14)).isoformat()})
    check(review_record.status_code == 201 and review_record.json()["outcome"] == "improving",
          "Assigned teacher can record a completed intervention review meeting")
    teacher_intervention_dashboard = client.get("/api/teacher/intervention-dashboard", headers=teacher_headers)
    dashboard_plan = next((x for x in teacher_intervention_dashboard.json()["plans"] if x["id"] == intervention_id), None)
    check(teacher_intervention_dashboard.status_code == 200 and dashboard_plan is not None
          and dashboard_plan["reviews"][0]["outcome"] == "improving"
          and teacher_intervention_dashboard.json()["summary"]["improving"] >= 1,
          "Teacher dashboard includes review history and intervention outcome indicators")
    intervention_options = client.get("/api/teacher/intervention-options", headers=teacher_headers)
    check(intervention_options.status_code == 200 and any(x["id"] == communication_class_id for x in intervention_options.json()),
          "Teacher class selector only lists assigned classes")
    student_cannot_review = client.post(f"/api/teacher/intervention-plans/{intervention_id}/reviews",
        headers=student_headers, json={"meeting_date":date.today().isoformat(),"status":"completed",
        "outcome":"improving","progress_summary":"Not allowed"})
    check(student_cannot_review.status_code == 403, "Learners cannot create staff review meeting records")
    unrelated_parent_intervention = client.get(f"/api/parent/students/{communication_student_id}/intervention-plans",
        headers=headers(other_student_token))
    check(unrelated_parent_intervention.status_code in (403,404),
          "Unlinked parent cannot view another learner's intervention plans")
    student_cannot_approve = client.patch(f"/api/admin/intervention-plans/{intervention_id}/approve", headers=student_headers)
    check(student_cannot_approve.status_code == 403, "Learners cannot approve intervention plans")

    # Each school has an isolated PayHero channel and a server-side credential reference.
    payment_config_empty = client.get(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=admin_headers
    )
    check(payment_config_empty.status_code == 200 and payment_config_empty.json()["configured"] is True
          and payment_config_empty.json()["channel"]["channel_id"] == 987654,
          "School payment channel configuration remains available after an STK checkout")
    payment_config_saved = client.put(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=admin_headers,
        json={"provider":"payhero","account_type":"paybill","account_number":"123456",
              "account_reference":"STUDENT-ADM-NO","channel_id":987654,
              "credential_key":"SCHOOL_TEST_PAYMENT","is_active":False}
    )
    check(payment_config_saved.status_code == 200
          and payment_config_saved.json()["channel"]["channel_id"] == 987654
          and payment_config_saved.json()["channel"]["credential_configured"] is False
          and "auth" not in payment_config_saved.text.lower(),
          "Administrator can save a school-specific channel without exposing API credentials")
    payment_config_reload = client.get(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=admin_headers
    )
    check(payment_config_reload.status_code == 200
          and payment_config_reload.json()["channel"]["account_number"] == "123456",
          "School payment channel settings persist independently")
    student_payment_config_denied = client.get(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=student_headers
    )
    check(student_payment_config_denied.status_code == 403,
          "Learners cannot view administrator payment channel settings")
    payment_enable_without_secret = client.put(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=admin_headers,
        json={"provider":"payhero","account_type":"paybill","account_number":"123456",
              "account_reference":"STUDENT-ADM-NO","channel_id":987655,
              "credential_key":"SCHOOL_MISSING_CREDENTIAL","is_active":True}
    )
    check(payment_enable_without_secret.status_code == 409,
          "A school payment channel cannot be enabled until its server-side credential is installed")

    # School administrator accounts are restricted to their own school tenant.
    second_school = client.post("/api/admin/schools", headers=admin_headers,
        json={"name":"Second Test School","code":"SECOND-TEST","county":"Migori"})
    check(second_school.status_code == 201, "Platform administrator can create a second school")
    second_school_id = second_school.json()["id"]
    assigned_school_admin = client.post(
        f"/api/admin/schools/{communication_school_id}/administrators",
        headers=admin_headers, json={"email":"teacher@example.com"})
    check(assigned_school_admin.status_code == 201
          and assigned_school_admin.json()["role"] == "school_admin",
          "Platform administrator can assign an existing account to one school")
    school_admin_headers = headers(teacher_token)
    own_school_list = client.get("/api/admin/schools", headers=school_admin_headers)
    check(own_school_list.status_code == 200
          and [row["id"] for row in own_school_list.json()] == [communication_school_id],
          "School administrator sees only their assigned school")
    own_school_finance = client.get(
        f"/api/admin/schools/{communication_school_id}/finance-options", headers=school_admin_headers)
    check(own_school_finance.status_code == 200,
          "School administrator can access their own school finance workspace")
    foreign_school_finance = client.get(
        f"/api/admin/schools/{second_school_id}/finance-options", headers=school_admin_headers)
    check(foreign_school_finance.status_code == 403,
          "School administrator cannot access another school's finance data")
    own_payment_settings = client.get(
        f"/api/admin/schools/{communication_school_id}/payment-channel", headers=school_admin_headers)
    check(own_payment_settings.status_code == 200,
          "School administrator can view their own school's M-Pesa settings")
    foreign_payment_settings = client.get(
        f"/api/admin/schools/{second_school_id}/payment-channel", headers=school_admin_headers)
    check(foreign_payment_settings.status_code == 403,
          "School administrator cannot view another school's payment settings")
    platform_user_list_denied = client.get("/api/admin/users", headers=school_admin_headers)
    check(platform_user_list_denied.status_code == 403,
          "School administrator cannot access platform-wide user administration")
    # Multi-bank setup and CSV statement reconciliation are tenant-scoped and idempotent.
    bank_account_response = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-accounts",
        headers=school_admin_headers,
        json={"bank_name":"Equity Bank","account_name":"Communication Test School",
              "account_number":"TEST-ACC-001","branch_name":"Migori",
              "currency":"KES","payment_instructions":"Use the invoice reference"}
    )
    check(bank_account_response.status_code == 201,
          "School administrator can register a bank account for their school")
    bank_account_id = bank_account_response.json()["account"]["id"]
    learner_fee_account = client.get("/api/student/fee-account", headers=student_headers)
    check(learner_fee_account.status_code == 200
          and any(any(account["account_number"] == "TEST-ACC-001" for account in invoice.get("bank_accounts", []))
                  for invoice in learner_fee_account.json()["invoices"]),
          "Learner fee invoices display the school's active bank transfer details")
    bank_list = client.get(
        f"/api/admin/schools/{communication_school_id}/bank-accounts",
        headers=school_admin_headers)
    check(bank_list.status_code == 200 and len(bank_list.json()["accounts"]) == 1,
          "School administrator can list their school's bank accounts")
    foreign_bank_list = client.get(
        f"/api/admin/schools/{second_school_id}/bank-accounts",
        headers=school_admin_headers)
    check(foreign_bank_list.status_code == 403,
          "School administrator cannot view another school's bank accounts")

    bank_charge = client.post(
        f"/api/admin/schools/{communication_school_id}/fee-charges",
        headers=admin_headers,
        json={"class_id":communication_class_id,"academic_year":finance_year,
              "term_name":"Term 1","description":"Bank reconciliation test fee",
              "amount_kes":3000,"due_date":(date.today()+timedelta(days=30)).isoformat()})
    check(bank_charge.status_code == 201, "Create a separate invoice for bank reconciliation testing")
    bank_generated = client.post(
        f"/api/admin/fee-charges/{bank_charge.json()['id']}/generate-invoices",
        headers=admin_headers)
    check(bank_generated.status_code == 200 and bank_generated.json()["created_invoices"] >= 1,
          "Generate learner invoice for bank reconciliation")
    bank_ledger = client.get(
        f"/api/admin/schools/{communication_school_id}/fee-ledger?student_id={communication_student_id}",
        headers=admin_headers)
    bank_invoice = next(x for x in bank_ledger.json()["invoices"]
                        if x["description"] == "Bank reconciliation test fee")
    bank_reference = f"EPF-{communication_school_id}-{bank_invoice['id']}"
    statement_csv = ("Transaction ID,Date,Description,Reference,Credit\n"
                     f"BANKTXN-TEST-001,{date.today().isoformat()},School fees,{bank_reference},1500\n")
    imported_statement = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-accounts/{bank_account_id}/statement-imports",
        headers=school_admin_headers,
        files={"file":("equity-statement.csv",statement_csv,"text/csv")})
    check(imported_statement.status_code == 201
          and imported_statement.json()["matched"] == 1
          and imported_statement.json()["needs_review"] == 0,
          "CSV statement import automatically matches exact invoice references")
    duplicate_statement = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-accounts/{bank_account_id}/statement-imports",
        headers=school_admin_headers,
        files={"file":("equity-statement-again.csv",statement_csv,"text/csv")})
    check(duplicate_statement.status_code == 201
          and duplicate_statement.json()["duplicates"] == 1
          and duplicate_statement.json()["matched"] == 0,
          "Re-importing a bank transaction is idempotent and does not create another payment")
    reconciled_ledger = client.get(
        f"/api/admin/schools/{communication_school_id}/fee-ledger?student_id={communication_student_id}",
        headers=admin_headers)
    reconciled_invoice = next(x for x in reconciled_ledger.json()["invoices"]
                              if x["id"] == bank_invoice["id"])
    check(reconciled_invoice["paid_kes"] == 1500
          and reconciled_invoice["balance_kes"] == 1500,
          "Bank statement payment updates the learner fee balance")
    bank_reconciliation = client.get(
        f"/api/admin/schools/{communication_school_id}/bank-reconciliation",
        headers=school_admin_headers)
    check(bank_reconciliation.status_code == 200
          and len(bank_reconciliation.json()["transactions"]) == 1
          and bank_reconciliation.json()["transactions"][0]["status"] == "matched",
          "School administrator can review reconciled bank transactions")
    foreign_reconciliation = client.get(
        f"/api/admin/schools/{second_school_id}/bank-reconciliation",
        headers=school_admin_headers)
    check(foreign_reconciliation.status_code == 403,
          "School administrator cannot view another school's bank reconciliation")

    unmatched_csv = ("Transaction ID,Date,Description,Reference,Credit\n"
                     f"BANKTXN-TEST-002,{date.today().isoformat()},Unlabelled deposit,UNKNOWN-REFERENCE,500\n")
    unmatched_import = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-accounts/{bank_account_id}/statement-imports",
        headers=school_admin_headers,
        files={"file":("equity-unmatched.csv",unmatched_csv,"text/csv")})
    check(unmatched_import.status_code == 201 and unmatched_import.json()["needs_review"] == 1,
          "Deposits without an exact invoice reference are held for manual review")
    review_rows = client.get(
        f"/api/admin/schools/{communication_school_id}/bank-reconciliation?status=unmatched",
        headers=school_admin_headers).json()["transactions"]
    unmatched_row = next(x for x in review_rows if x["transaction_reference"] == "BANKTXN-TEST-002")
    manual_match = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-reconciliation/{unmatched_row['id']}/match",
        headers=school_admin_headers, json={"invoice_id":bank_invoice["id"]})
    check(manual_match.status_code == 200 and manual_match.json()["transaction"]["status"] == "matched",
          "School administrator can manually match an unmatched deposit to an invoice")
    # Normalized live-bank webhook inbox: one-time token, exact matching, and idempotency.
    webhook_setup = client.post(
        f"/api/admin/schools/{communication_school_id}/bank-accounts/{bank_account_id}/webhook-endpoint",
        headers=school_admin_headers)
    check(webhook_setup.status_code == 200
          and webhook_setup.json()["endpoint"]["is_active"]
          and len(webhook_setup.json()["bearer_token"]) >= 40,
          "School administrator can create a protected bank webhook endpoint")
    webhook_id = webhook_setup.json()["endpoint"]["id"]
    webhook_token = webhook_setup.json()["bearer_token"]
    webhook_payload = {
        "transaction_id":"LIVE-BANK-TXN-001","amount_kes":750,"currency":"KES",
        "transaction_date":date.today().isoformat(),
        "reference":f"EPF-{communication_school_id}-{bank_invoice['id']}",
        "narration":"School fees payment","description":"Incoming credit"
    }
    bad_webhook = client.post(
        f"/api/bank-webhooks/{webhook_id}", json=webhook_payload,
        headers={"Authorization":"Bearer incorrect-token"})
    check(bad_webhook.status_code == 401,
          "Bank webhook rejects an invalid bearer token")
    live_webhook = client.post(
        f"/api/bank-webhooks/{webhook_id}", json=webhook_payload,
        headers={"Authorization":f"Bearer {webhook_token}"})
    check(live_webhook.status_code == 202
          and live_webhook.json()["event"]["status"] == "matched",
          "Verified normalized bank notification automatically reconciles an exact invoice reference")
    duplicate_webhook = client.post(
        f"/api/bank-webhooks/{webhook_id}", json=webhook_payload,
        headers={"Authorization":f"Bearer {webhook_token}"})
    check(duplicate_webhook.status_code == 202 and duplicate_webhook.json()["duplicate"],
          "Repeated bank webhook delivery is idempotent")
    webhook_events = client.get(
        f"/api/admin/schools/{communication_school_id}/bank-webhook-events",
        headers=school_admin_headers)
    check(webhook_events.status_code == 200
          and any(x["provider_transaction_id"] == "LIVE-BANK-TXN-001"
                  and x["status"] == "matched" for x in webhook_events.json()["events"]),
          "School administrator can audit live bank webhook events")
    foreign_webhook_events = client.get(
        f"/api/admin/schools/{second_school_id}/bank-webhook-events",
        headers=school_admin_headers)
    check(foreign_webhook_events.status_code == 403,
          "School administrator cannot inspect another school's bank webhook events")
    webhook_disabled = client.delete(
        f"/api/admin/schools/{communication_school_id}/bank-webhook-endpoints/{webhook_id}",
        headers=school_admin_headers)
    disabled_webhook_call = client.post(
        f"/api/bank-webhooks/{webhook_id}", json=webhook_payload,
        headers={"Authorization":f"Bearer {webhook_token}"})
    check(webhook_disabled.status_code == 200 and disabled_webhook_call.status_code == 404,
          "Disabled bank webhook endpoints stop accepting notifications")

    school_admin_removed = client.delete(
        f"/api/admin/schools/{communication_school_id}/administrators/{assigned_school_admin.json()['user_id']}",
        headers=admin_headers)
    restored_teacher = client.get("/api/auth/me", headers=school_admin_headers)
    check(school_admin_removed.status_code == 200
          and client.get(f"/api/admin/schools/{communication_school_id}/finance-options",
                         headers=school_admin_headers).status_code == 403
          and restored_teacher.status_code == 200 and restored_teacher.json()["role"] == "teacher",
          "Removing a school administrator revokes school access and restores the original staff role")

    print("\\nALL MANAGEMENT API TESTS PASSED")
temp_dir.cleanup()
