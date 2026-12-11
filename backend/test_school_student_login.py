import os, tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_tmp.name) / "student_login.db").as_posix()
os.environ["JWT_SECRET"] = "student-login-isolated-test-secret"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password

with TestClient(app) as client:
    with SessionLocal() as db:
        admin = models.User(full_name="School Admin", email="school-admin-login@example.com",
            password_hash=hash_password("AdminPassword123"), role="school_admin", is_active=True)
        student = models.User(full_name="Test Learner", email="learner-login@example.com",
            password_hash=hash_password("OldPassword123"), role="student", is_active=True)
        db.add_all([admin, student]); db.flush()
        school = models.School(name="Rongo Test Academy", code="RONGO-LOGIN-TEST",
            county="Migori", is_active=True, created_by=admin.id)
        db.add(school); db.flush()
        cls = models.SchoolClass(school_id=school.id, name="Form 1", level="Form 1",
            stream="East", academic_year="2026")
        db.add(cls); db.flush()
        db.add(models.SchoolEnrollment(class_id=cls.id, student_id=student.id))
        record = models.StudentAdmissionRecord(school_id=school.id, student_id=student.id,
            admission_number="RGA/2026/001", status="active", created_by=admin.id)
        db.add(record)
        student.password_hash = hash_password("RGA/2026/001")
        db.commit()

    good = client.post("/api/auth/student-login", json={
        "school_name": "Rongo Test Academy", "admission_number": "RGA/2026/001"
    })
    assert good.status_code == 200, good.text
    assert good.json()["user"]["role"] == "student"
    assert good.json()["access_token"]

    wrong_school = client.post("/api/auth/student-login", json={
        "school_name": "Other Academy", "admission_number": "RGA/2026/001"
    })
    assert wrong_school.status_code == 401

    wrong_admission = client.post("/api/auth/student-login", json={
        "school_name": "Rongo Test Academy", "admission_number": "WRONG"
    })
    assert wrong_admission.status_code == 401

    with SessionLocal() as db:
        record = db.query(models.StudentAdmissionRecord).first()
        record.status = "withdrawn"
        db.commit()
    inactive = client.post("/api/auth/student-login", json={
        "school_name": "Rongo Test Academy", "admission_number": "RGA/2026/001"
    })
    assert inactive.status_code == 401

print("School student login tests passed.")
