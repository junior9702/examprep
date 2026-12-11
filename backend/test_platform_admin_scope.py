import os
import tempfile
from pathlib import Path

temp_dir = tempfile.TemporaryDirectory()
db_path = Path(temp_dir.name) / "test_platform_admin.db"
os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["JWT_SECRET"] = "isolated-platform-admin-test-secret"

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
    # Seed the platform administrator directly; this role must not gain school-level
    # or learner-wide access through the regular management API.
    with SessionLocal() as db:
        admin = models.User(
            full_name="Platform Test Administrator",
            email="platform-admin@example.com",
            password_hash=hash_password("TestAdminPassword123"),
            role="administrator",
            is_active=True,
        )
        db.add(admin)
        db.commit()

    login = client.post(
        "/api/auth/login",
        json={"email": "platform-admin@example.com", "password": "TestAdminPassword123"},
    )
    check(login.status_code == 200, "Platform administrator can sign in")
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    schools = client.get("/api/admin/schools", headers=admin_headers)
    check(schools.status_code == 200, "Platform administrator can access registered schools")

    users = client.get("/api/admin/users", headers=admin_headers)
    check(users.status_code == 403, "Platform administrator cannot list all users")

    courses = client.get("/api/admin/courses", headers=admin_headers)
    check(courses.status_code == 403, "Platform administrator cannot manage platform-wide courses")

    school_detail = client.get("/api/admin/schools/1/finance-options", headers=admin_headers)
    check(school_detail.status_code == 403, "Platform administrator cannot enter school management")

    guest = client.post("/api/auth/guest")
    check(guest.status_code == 201, "Guest can start a learning session")
    guest_data = guest.json()
    check(guest_data["user"]["role"] == "guest", "Guest session receives the guest role")

    guest_headers = {"Authorization": f"Bearer {guest_data['access_token']}"}
    guest_me = client.get("/api/auth/me", headers=guest_headers)
    check(guest_me.status_code == 200 and guest_me.json()["role"] == "guest",
          "Guest session token authenticates successfully")

print("Platform administrator and guest access tests completed.")
