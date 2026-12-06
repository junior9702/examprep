import os, tempfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(tmp.name) / "school_onboarding_test.db").as_posix()
os.environ["JWT_SECRET"] = "isolated-school-onboarding-test-secret"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password

def check(ok, label):
    if not ok:
        raise AssertionError(label)
    print("PASS:", label)

with TestClient(app) as client:
    with SessionLocal() as db:
        admin = models.User(full_name="Platform Admin", email="platform-admin-onboard@example.com",
            password_hash=hash_password("AdminPassword123"), role="administrator")
        db.add(admin)
        db.commit()

    application = client.post("/api/school-onboarding/applications", json={
        "school_name": "Rongo Test Academy", "school_code": "RONGO-ONBOARD-TEST",
        "county": "Migori", "school_type": "Secondary",
        "full_name": "Principal Applicant", "email": "principal-onboard@example.com",
        "phone": "0712345678", "password": "PrincipalPassword123"
    })
    check(application.status_code == 201, "Principal submits a school application")
    school_ref = application.json()["application_reference"]
    check(school_ref.startswith("EP-SCH-"), "Application returns a reference")

    duplicate = client.post("/api/school-onboarding/applications", json={
        "school_name": "Duplicate Academy", "school_code": "RONGO-ONBOARD-TEST",
        "county": "Migori", "school_type": "Secondary",
        "full_name": "Another Principal", "email": "another-principal@example.com",
        "phone": "0712345679", "password": "PrincipalPassword123"
    })
    check(duplicate.status_code == 409, "Duplicate school code is rejected")

    blocked_login = client.post("/api/auth/login", json={
        "email": "principal-onboard@example.com", "password": "PrincipalPassword123"
    })
    check(blocked_login.status_code == 403, "Principal cannot sign in before school approval")

    admin_login = client.post("/api/auth/login", json={
        "email": "platform-admin-onboard@example.com", "password": "AdminPassword123"
    })
    headers = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
    pending = client.get("/api/admin/school-onboarding/applications", headers=headers)
    check(pending.status_code == 200 and len(pending.json()) == 1, "Platform admin sees pending school application")
    school_id = pending.json()[0]["id"]

    approved = client.post(f"/api/admin/school-onboarding/applications/{school_id}/approve", headers=headers)
    check(approved.status_code == 200 and approved.json()["approved"], "Platform admin approves school")
    principal_login = client.post("/api/auth/login", json={
        "email": "principal-onboard@example.com", "password": "PrincipalPassword123"
    })
    check(principal_login.status_code == 200, "Approved principal can sign in")
    principal_headers = {"Authorization": "Bearer " + principal_login.json()["access_token"]}
    schools = client.get("/api/admin/schools", headers=principal_headers)
    check(schools.status_code == 200 and len(schools.json()) == 1, "Principal sees their approved school only")

print("School onboarding workflow tests completed successfully.")
