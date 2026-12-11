import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import select

temp_dir = tempfile.TemporaryDirectory()
db_path = Path(temp_dir.name) / "test_school_operations.db"
os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["JWT_SECRET"] = "isolated-school-operations-test-secret"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


with TestClient(app) as client:
    with SessionLocal() as db:
        principal = models.User(full_name="School Admin", email="principal@test.example",
            password_hash=hash_password("SchoolAdminPassword123"), role="school_admin")
        learner = models.User(full_name="Test Learner", email="learner@test.example",
            password_hash=hash_password("LearnerPassword123"), role="student")
        teacher = models.User(full_name="Class Teacher", email="teacher@test.example",
            password_hash=hash_password("TeacherPassword123"), role="teacher")
        outsider = models.User(full_name="Other Principal", email="other@test.example",
            password_hash=hash_password("OtherPassword123"), role="school_admin")
        db.add_all([principal, learner, teacher, outsider])
        db.flush()
        school = models.School(name="Test School", code="TEST-OPS", county="Nairobi", created_by=principal.id)
        other_school = models.School(name="Other School", code="OTHER-OPS", county="Kiambu", created_by=outsider.id)
        db.add_all([school, other_school])
        db.flush()
        db.add(models.SchoolAdminMembership(school_id=school.id, user_id=principal.id, assigned_by=principal.id))
        db.add(models.SchoolAdminMembership(school_id=other_school.id, user_id=outsider.id, assigned_by=outsider.id))
        db.commit()
        school_id, other_school_id, learner_id, teacher_id, principal_id = school.id, other_school.id, learner.id, teacher.id, principal.id

    login = client.post("/api/auth/login", json={"email":"principal@test.example","password":"SchoolAdminPassword123"})
    check(login.status_code == 200, "School administrator can sign in")
    headers = {"Authorization":"Bearer "+login.json()["access_token"]}

    created_class = client.post(f"/api/admin/schools/{school_id}/classes", headers=headers,
        json={"name":"Grade 7","level":"Junior Secondary","stream":"East","academic_year":"2026"})
    check(created_class.status_code == 201, "School administrator can create a class in their school")
    class_id = created_class.json()["id"]

    with SessionLocal() as db:
        db.add(models.TeacherClassAssignment(class_id=class_id,teacher_id=teacher_id,subject="Mathematics"))
        db.add(models.AcademicTerm(school_id=school_id,academic_year="2026",term_number=1,name="Term 1",
            start_date=date(2026,1,1),end_date=date(2026,12,31),status="open",created_by=principal_id))
        db.commit()
        term_id=db.scalar(select(models.AcademicTerm.id).where(models.AcademicTerm.school_id==school_id))

    assignment = client.post("/api/teacher/assignments", headers=headers,
        json={"title":"Grade 7 Mathematics Practice","instructions":"Complete all questions.",
              "due_at":(datetime.now(timezone.utc)+timedelta(days=7)).isoformat(),
              "class_ids":[class_id],"rubric":[{"title":"Working","points":50,"description":"Clear method"},
              {"title":"Accuracy","points":50,"description":"Correct answers"}]})
    check(assignment.status_code == 201, "School administrator can create a class assignment with a marking rubric (HTTP "+str(assignment.status_code)+": "+assignment.text+")")
    assignment_id = assignment.json()["id"]
    assignments = client.get("/api/teacher/assignments", headers=headers)
    check(assignments.status_code == 200 and len(assignments.json()) == 1,
          "School administrator sees assignments from their own school")
    submissions = client.get(f"/api/teacher/assignments/{assignment_id}/submissions", headers=headers)
    check(submissions.status_code == 200, "School administrator can review submissions for their school assignments")

    announcement = client.post("/api/announcements", headers=headers,
        json={"school_id":school_id,"class_id":class_id,"title":"Welcome to Term 1","body":"Classes begin as scheduled."})
    check(announcement.status_code == 201, "School administrator can publish a school or class announcement")
    visible_announcements = client.get("/api/announcements", headers=headers)
    check(visible_announcements.status_code == 200 and len(visible_announcements.json()) == 1,
          "School administrator sees announcements from their own school")

    timetable = client.post("/api/admin/timetable", headers=headers,
        json={"term_id":term_id,"class_id":class_id,"subject":"Mathematics","teacher_id":teacher_id,
              "weekday":0,"start_time":"08:00","end_time":"08:40","room":"Room 1"})
    check(timetable.status_code == 201, "School administrator can create a class timetable")
    published = client.patch(f"/api/admin/timetable/{timetable.json()['id']}/status", headers=headers,
        json={"status":"published"})
    check(published.status_code == 200, "School administrator can publish a timetable entry")
    visible_timetable = client.get("/api/timetable", headers=headers)
    check(visible_timetable.status_code == 200 and len(visible_timetable.json()) == 1,
          "School administrator can view their school's published timetable")

    event = client.post("/api/admin/calendar/events", headers=headers,
        json={"school_id":school_id,"class_id":class_id,"term_id":term_id,
              "title":"Parent meeting","description":"Term progress meeting","event_type":"meeting",
              "event_date":"2026-12-12","start_time":"10:00","end_time":"11:00","venue":"Hall"})
    check(event.status_code == 201, "School administrator can create a school calendar event")
    published_event = client.patch(f"/api/admin/calendar/events/{event.json()['id']}/status", headers=headers,
        json={"status":"published"})
    check(published_event.status_code == 200, "School administrator can publish a school calendar event")
    visible_events = client.get("/api/calendar/events", headers=headers)
    check(visible_events.status_code == 200 and len(visible_events.json()) == 1,
          "School administrator can view their school's calendar events")

    register = client.get(f"/api/admin/schools/{school_id}/classes", headers=headers)
    check(register.status_code == 200 and len(register.json()) == 1, "School administrator can view their class register")

    lookup = client.get(f"/api/admin/schools/{school_id}/student-accounts/lookup?email=learner@test.example", headers=headers)
    check(lookup.status_code == 200 and lookup.json()["id"] == learner_id,
          "School administrator can securely find a learner account by registered email (HTTP "+str(lookup.status_code)+": "+lookup.text+")")

    admission = client.post(f"/api/admin/schools/{school_id}/admissions", headers=headers,
        json={"class_id":class_id,"student_id":learner_id,"admission_number":"TEST/001",
              "guardian_name":"Test Guardian","guardian_phone":"+254700000000"})
    check(admission.status_code == 201, "School administrator can admit and enrol a learner atomically")

    students = client.get(f"/api/admin/schools/{school_id}/students", headers=headers)
    check(students.status_code == 200 and students.json()["total"] == 1, "School administrator can view the school learner register")

    competency = client.post(f"/api/admin/schools/{school_id}/competencies", headers=headers,
        json={"class_level":"Grade 7","learning_area":"Mathematics","strand":"Numbers",
              "sub_strand":"Whole numbers","outcome":"Apply number concepts to solve problems."})
    check(competency.status_code == 201, "School administrator can configure school CBC outcomes")
    competencies = client.get(f"/api/admin/schools/{school_id}/competencies", headers=headers)
    check(competencies.status_code == 200 and len(competencies.json()) == 1,
          "School administrator can view the school's CBC outcomes")

    intervention = client.post("/api/teacher/intervention-plans", headers=headers,
        json={"class_id":class_id,"student_id":learner_id,"subject":"Mathematics",
              "focus_area":"Number operations","target_average":70,
              "goal":"Improve accuracy in number operations.","support_strategy":"Weekly guided practice",
              "review_date":(date.today()+timedelta(days=30)).isoformat()})
    check(intervention.status_code == 201, "School administrator can create a learner intervention plan")
    intervention_id = intervention.json()["id"]
    dashboard = client.get(f"/api/admin/schools/{school_id}/intervention-dashboard", headers=headers)
    check(dashboard.status_code == 200 and dashboard.json()["summary"]["total_plans"] == 1,
          "School administrator can monitor learner intervention plans")
    approved_plan = client.patch(f"/api/admin/intervention-plans/{intervention_id}/approve", headers=headers)
    check(approved_plan.status_code == 200, "School administrator can approve an intervention plan")

    learner_login = client.post("/api/auth/login", json={"email":"learner@test.example","password":"LearnerPassword123"})
    learner_headers = {"Authorization":"Bearer "+learner_login.json()["access_token"]}
    concern = client.post("/api/wellbeing/reports", headers=learner_headers,
        json={"class_id":class_id,"category":"bullying","urgency":"normal",
              "description":"A learner has reported repeated bullying in class."})
    check(concern.status_code == 201, "Learners can submit confidential safeguarding reports")
    cases = client.get("/api/admin/wellbeing/cases", headers=headers)
    check(cases.status_code == 200 and len(cases.json()) == 1,
          "School administrator can view safeguarding cases from their own school")
    case_id = cases.json()[0]["id"]
    case_detail = client.get(f"/api/wellbeing/cases/{case_id}", headers=headers)
    check(case_detail.status_code == 200, "School administrator can open a safeguarding case")
    updated_case = client.patch(f"/api/admin/wellbeing/cases/{case_id}", headers=headers,
        json={"status":"reviewing"})
    check(updated_case.status_code == 200 and updated_case.json()["status"] == "reviewing",
          "School administrator can update safeguarding case status")

    book = client.post(f"/api/admin/schools/{school_id}/library", headers=headers,
        json={"title":"Mathematics Grade 7","author":"ExamPrep","copies_total":2})
    check(book.status_code == 201, "School administrator can catalogue library books")
    book_id = book.json()["id"]

    loan = client.post(f"/api/admin/schools/{school_id}/library/{book_id}/loans", headers=headers,
        json={"student_id":learner_id,"due_at":(datetime.now(timezone.utc)+timedelta(days=7)).isoformat()})
    check(loan.status_code == 201 and loan.json()["copies_available"] == 1, "Library can issue books to admitted learners")

    returned = client.post(f"/api/admin/schools/{school_id}/library/loans/{loan.json()['loan_id']}/return", headers=headers)
    check(returned.status_code == 200, "Library can record a book return")

    expense = client.post(f"/api/admin/schools/{school_id}/expenses", headers=headers,
        json={"category":"Utilities","description":"Water bill","vendor":"Water Company","amount_kes":2000,"payment_method":"bank"})
    check(expense.status_code == 201 and expense.json()["status"] == "submitted", "School can record a pending expense")
    expense_id = expense.json()["id"]
    approved = client.patch(f"/api/admin/schools/{school_id}/expenses/{expense_id}", headers=headers,
        json={"status":"approved"})
    check(approved.status_code == 200 and approved.json()["status"] == "approved", "School can approve an expense")
    paid = client.patch(f"/api/admin/schools/{school_id}/expenses/{expense_id}", headers=headers,
        json={"status":"paid"})
    check(paid.status_code == 200 and paid.json()["status"] == "paid", "Approved expenses can be marked paid")

    pledge = client.post(f"/api/admin/schools/{school_id}/pledges", headers=headers,
        json={"learner_id":learner_id,"guardian_name":"Test Guardian","guardian_phone":"+254700000000",
              "purpose":"Library support","amount_pledged":3000})
    check(pledge.status_code == 201, "School can register a parent or community pledge")
    pledge_id = pledge.json()["id"]
    receipt = client.post(f"/api/admin/schools/{school_id}/pledges/{pledge_id}/receipts", headers=headers,
        json={"amount_kes":1000,"payment_method":"mpesa","reference":"MPESA-TEST-1"})
    check(receipt.status_code == 201 and receipt.json()["status"] == "partial", "Pledge receipts update the outstanding balance")

    cashbook = client.get(f"/api/admin/schools/{school_id}/cashbook", headers=headers)
    check(cashbook.status_code == 200 and cashbook.json()["total_expenses_kes"] == 2000
          and cashbook.json()["total_income_kes"] == 1000, "Cashbook consolidates received pledges and paid expenses")
    summary = client.get(f"/api/admin/schools/{school_id}/finance/summary", headers=headers)
    check(summary.status_code == 200 and summary.json()["net_cashflow_kes"] == -1000,
          "Finance summary reports net cashflow and outstanding pledges")

    isolated = client.get(f"/api/admin/schools/{other_school_id}/classes", headers=headers)
    check(isolated.status_code == 403, "School administrators cannot access another school's records")

print("School operations workflow tests completed.")
