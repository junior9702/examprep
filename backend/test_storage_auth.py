"""Storage API authorization checks that do not require live Supabase credentials."""
import os
import tempfile
from pathlib import Path

temp_dir = tempfile.TemporaryDirectory()
db_path = Path(temp_dir.name) / "test_storage.db"
os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["JWT_SECRET"] = "isolated-storage-test-secret"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password, create_access_token


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


with TestClient(app) as client:
    with SessionLocal() as db:
        admin = models.User(
            full_name="Storage Admin",
            email="storage.admin@example.com",
            password_hash=hash_password("AdminPassword123"),
            role="administrator",
        )
        teacher = models.User(
            full_name="Storage Teacher",
            email="storage.teacher@example.com",
            password_hash=hash_password("TeacherPassword123"),
            role="teacher",
        )
        student = models.User(
            full_name="Storage Student",
            email="storage.student@example.com",
            password_hash=hash_password("StudentPassword123"),
            role="student",
        )
        db.add_all([admin, teacher, student])
        db.commit()
        db.refresh(admin)
        db.refresh(teacher)
        db.refresh(student)
        admin_token = create_access_token(admin.id)
        teacher_token = create_access_token(teacher.id)
        student_token = create_access_token(student.id)

    payload = {
        "filename": "lesson.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1024,
        "purpose": "study_material",
    }
    check(
        client.post("/api/files/create-upload", json=payload).status_code == 401,
        "File upload initialization requires authentication",
    )
    check(
        client.post(
            "/api/files/create-upload",
            json=payload,
            headers={"Authorization": f"Bearer {student_token}"},
        ).status_code == 403,
        "Students cannot upload course study materials",
    )
    check(
        client.post(
            "/api/files/create-upload",
            json={**payload, "purpose": "assignment_attachment", "assignment_id": 999},
            headers={"Authorization": f"Bearer {student_token}"},
        ).status_code == 404,
        "Assignment attachments require a real assignment",
    )
    check(
        client.post(
            "/api/files/create-upload",
            json=payload,
            headers={"Authorization": f"Bearer {teacher_token}"},
        ).status_code == 503,
        "Authorized teacher reaches server-side Storage configuration check",
    )
    check(
        client.post(
            "/api/files/create-upload",
            json=payload,
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code == 503,
        "Authorized administrator reaches server-side Storage configuration check",
    )

print("Storage authorization checks completed.")
