import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
        outsider = models.User(full_name="Other Principal", email="other@test.example",
            password_hash=hash_password("OtherPassword123"), role="school_admin")
        db.add_all([principal, learner, outsider])
        db.flush()
        school = models.School(name="Test School", code="TEST-OPS", county="Nairobi", created_by=principal.id)
        other_school = models.School(name="Other School", code="OTHER-OPS", county="Kiambu", created_by=outsider.id)
        db.add_all([school, other_school])
        db.flush()
        db.add(models.SchoolAdminMembership(school_id=school.id, user_id=principal.id, assigned_by=principal.id))
        db.add(models.SchoolAdminMembership(school_id=other_school.id, user_id=outsider.id, assigned_by=outsider.id))
        db.commit()
        school_id, other_school_id, learner_id = school.id, other_school.id, learner.id

    login = client.post("/api/auth/login", json={"email":"principal@test.example","password":"SchoolAdminPassword123"})
    check(login.status_code == 200, "School administrator can sign in")
    headers = {"Authorization":"Bearer "+login.json()["access_token"]}

    created_class = client.post(f"/api/admin/schools/{school_id}/classes", headers=headers,
        json={"name":"Grade 7","level":"Junior Secondary","stream":"East","academic_year":"2026"})
    check(created_class.status_code == 201, "School administrator can create a class in their school")
    class_id = created_class.json()["id"]

    register = client.get(f"/api/admin/schools/{school_id}/classes", headers=headers)
    check(register.status_code == 200 and len(register.json()) == 1, "School administrator can view their class register")

    admission = client.post(f"/api/admin/schools/{school_id}/admissions", headers=headers,
        json={"class_id":class_id,"student_id":learner_id,"admission_number":"TEST/001",
              "guardian_name":"Test Guardian","guardian_phone":"+254700000000"})
    check(admission.status_code == 201, "School administrator can admit and enrol a learner atomically")

    students = client.get(f"/api/admin/schools/{school_id}/students", headers=headers)
    check(students.status_code == 200 and students.json()["total"] == 1, "School administrator can view the school learner register")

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
