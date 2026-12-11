import os
import tempfile
from pathlib import Path
from datetime import date, timedelta

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(tmp.name) / "hr_test.db").as_posix()
os.environ["JWT_SECRET"] = "isolated-hr-test-secret"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password


def check(ok, label):
    if not ok:
        raise AssertionError(label)
    print("PASS:", label)


def token_for(client, email, password):
    result = client.post("/api/auth/login", json={"email": email, "password": password})
    check(result.status_code == 200, "Login " + email)
    return {"Authorization": "Bearer " + result.json()["access_token"]}


with TestClient(app) as client:
    with SessionLocal() as db:
        admin = models.User(full_name="Platform Admin", email="hr-admin@example.com",
            password_hash=hash_password("AdminPassword123"), role="administrator")
        teacher = models.User(full_name="Teacher One", email="hr-teacher@example.com",
            password_hash=hash_password("TeacherPassword123"), role="teacher")
        school_admin = models.User(full_name="School Manager", email="hr-manager@example.com",
            password_hash=hash_password("ManagerPassword123"), role="school_admin")
        db.add_all([admin, teacher, school_admin]); db.flush()
        school = models.School(name="HR Test School", code="HRTEST", county="Migori", created_by=admin.id)
        other_school = models.School(name="Other School", code="OTHERHR", county="Kisumu", created_by=admin.id)
        db.add_all([school, other_school]); db.flush()
        db.add(models.SchoolAdminMembership(school_id=school.id, user_id=school_admin.id,
            previous_role="teacher", assigned_by=admin.id))
        cls = models.SchoolClass(school_id=school.id, name="Grade 7", level="Junior", stream="A", academic_year="2026")
        db.add(cls); db.flush()
        db.add(models.TeacherClassAssignment(class_id=cls.id, teacher_id=teacher.id, subject="Mathematics"))
        school_id, other_school_id = school.id, other_school.id
        db.commit()

    admin_headers = token_for(client, "hr-admin@example.com", "AdminPassword123")
    teacher_headers = token_for(client, "hr-teacher@example.com", "TeacherPassword123")

    my_classes = client.get("/api/teacher/my-classes", headers=teacher_headers)
    check(my_classes.status_code == 200
        and my_classes.json()["total_classes"] == 1
        and my_classes.json()["classes"][0]["school_id"] == school_id
        and my_classes.json()["classes"][0]["subjects"] == ["Mathematics"],
        "Teacher dashboard exposes only explicitly assigned classes and subjects")
    check(my_classes.json()["total_students"] == 0,
        "Teacher dashboard reports enrolled learner count without exposing learner records")

    admin_classes = client.get("/api/teacher/my-classes", headers=admin_headers)
    check(admin_classes.status_code == 403, "Non-teacher cannot access teacher class dashboard")
    manager_headers = token_for(client, "hr-manager@example.com", "ManagerPassword123")

    candidates = client.get(f"/api/admin/schools/{school_id}/staff-candidates", headers=manager_headers)
    check(candidates.status_code == 200 and len(candidates.json()) == 1, "School admin sees only eligible teachers")

    created = client.post(f"/api/admin/schools/{school_id}/staff", headers=manager_headers, json={
        "user_id": candidates.json()[0]["id"], "job_title": "Mathematics Teacher",
        "department": "STEM", "employment_type": "permanent", "staff_number": "T-001"
    })
    check(created.status_code == 201, "School admin creates staff profile")
    profile_id = created.json()["id"]

    duplicate = client.post(f"/api/admin/schools/{school_id}/staff", headers=manager_headers, json={
        "user_id": candidates.json()[0]["id"], "job_title": "Duplicate Profile"
    })
    check(duplicate.status_code == 409, "Duplicate staff profile is rejected")

    leave = client.post("/api/staff/me/leave-requests", headers=teacher_headers, json={
        "leave_type": "annual", "start_date": str(date.today() + timedelta(days=5)),
        "end_date": str(date.today() + timedelta(days=7)), "reason": "Family commitment"
    })
    check(leave.status_code == 201 and leave.json()["days_requested"] == 3,
        "Staff member submits inclusive multi-day leave request")
    leave_id = leave.json()["id"]

    overlap = client.post("/api/staff/me/leave-requests", headers=teacher_headers, json={
        "leave_type": "annual", "start_date": str(date.today() + timedelta(days=6)),
        "end_date": str(date.today() + timedelta(days=8)), "reason": "Overlapping dates"
    })
    check(overlap.status_code == 409, "Overlapping pending leave request is rejected")

    listed = client.get(f"/api/admin/schools/{school_id}/leave-requests?status=pending", headers=manager_headers)
    check(listed.status_code == 200 and len(listed.json()) == 1, "School manager sees pending leave requests")

    decision = client.patch(f"/api/admin/schools/{school_id}/leave-requests/{leave_id}", headers=manager_headers,
        json={"status": "approved", "decision_note": "Approved by school"})
    check(decision.status_code == 200 and decision.json()["status"] == "approved",
        "School manager approves leave with audit note")

    attendance = client.post(f"/api/admin/schools/{school_id}/staff-attendance", headers=manager_headers, json={
        "attendance_date": str(date.today()),
        "records": [{"staff_profile_id": profile_id, "status": "present", "note": ""}]
    })
    check(attendance.status_code == 200 and attendance.json()["saved"] == 1,
        "School manager records daily staff attendance")

    attendance_rows = client.get(f"/api/admin/schools/{school_id}/staff-attendance?attendance_date={date.today()}",
        headers=manager_headers)
    check(attendance_rows.status_code == 200 and attendance_rows.json()[0]["status"] == "present",
        "School manager retrieves daily attendance")

    summary = client.get(f"/api/admin/schools/{school_id}/hr-summary", headers=manager_headers)
    check(summary.status_code == 200 and summary.json()["active_staff"] == 1,
        "School HR summary is scoped and accurate")

    forbidden = client.get(f"/api/admin/schools/{other_school_id}/staff", headers=manager_headers)
    check(forbidden.status_code == 403, "School manager cannot access another school's staff")

    my_leave = client.get("/api/staff/me/leave-requests", headers=teacher_headers)
    check(my_leave.status_code == 200 and len(my_leave.json()) == 1,
        "Staff member can view only their own leave history")

    no_profile = client.get("/api/staff/me", headers=admin_headers)
    check(no_profile.status_code == 404, "Non-staff account cannot access staff self-service profile")

print("School HR API tests completed successfully.")
