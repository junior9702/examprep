"""Isolated PayHero subscription flow tests. PayHero HTTP calls are mocked; no live payment is sent."""
import os
import tempfile
from pathlib import Path

_db_dir = tempfile.TemporaryDirectory()
_db_path = Path(_db_dir.name) / "test_payhero.db"
os.environ["DATABASE_URL"] = "sqlite:///" + _db_path.as_posix()
os.environ["JWT_SECRET"] = "isolated-payhero-test-secret-long-enough-32-bytes"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password
import app.payments as payments


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


with TestClient(app) as client:
    with SessionLocal() as db:
        admin = models.User(
            full_name="PayHero Test Admin",
            email="payhero.admin@example.com",
            password_hash=hash_password("AdminPassword123"),
            role="administrator",
            is_active=True,
        )
        db.add(admin)
        db.commit()

    admin_login = client.post("/api/auth/login", json={
        "email": "payhero.admin@example.com", "password": "AdminPassword123"
    })
    check(admin_login.status_code == 200, "Administrator login")
    admin_token = admin_login.json()["access_token"]

    student_register = client.post("/api/auth/register", json={
        "full_name": "PayHero Test Student",
        "email": "payhero.student@example.com",
        "phone": "0712345678",
        "password": "StudentPassword123",
        "role": "student",
    })
    check(student_register.status_code == 201, "Student registration")
    student_token = student_register.json()["access_token"]

    plans = client.get("/api/admin/subscription-plans", headers=auth(admin_token))
    check(plans.status_code == 200 and len(plans.json()) == 3, "Three default subscription plans seeded")
    monthly = next(plan for plan in plans.json() if plan["code"] == "monthly")
    update = client.patch(
        f"/api/admin/subscription-plans/{monthly['id']}",
        headers=auth(admin_token),
        json={"price_kes": 250, "is_active": True},
    )
    check(update.status_code == 200 and update.json()["price_kes"] == 250, "Administrator configures monthly KES price")

    payments.settings.payhero_basic_token = "test-basic-token"
    payments.settings.payhero_channel_id = 123
    payments.settings.payhero_public_base_url = "https://api.example.com"
    payments.settings.payhero_callback_token = "test-callback-secret"

    def fake_payhero(path, method="GET", payload=None):
        if path == "/api/v2/payments" and method == "POST":
            check(payload["amount"] == 250, "STK Push uses the configured plan price")
            check(payload["phone_number"] == "254712345678", "Kenyan phone number normalized")
            return {"success": True, "status": "QUEUED", "reference": "PAYHERO-TEST-REF", "CheckoutRequestID": "CHECKOUT-TEST-123"}
        if path.startswith("/api/v2/transaction-status?"):
            return {"status": "SUCCESS", "provider_reference": "TESTRECEIPT123"}
        raise AssertionError(f"Unexpected PayHero request: {method} {path}")

    payments._payhero_request = fake_payhero

    unavailable = client.get("/api/subscription-plans")
    check(unavailable.status_code == 200 and len(unavailable.json()) == 1, "Only active subscription plans are public")

    started = client.post(
        "/api/payments/stk-push",
        headers=auth(student_token),
        json={"plan_id": monthly["id"], "phone_number": "0712345678"},
    )
    check(started.status_code == 202, "Student can initiate a PayHero STK Push")
    payment = started.json()["payment"]
    check(payment["status"] == "PENDING", "STK Push remains pending before confirmation")

    callback = client.post(
        "/api/payments/payhero/callback/test-callback-secret",
        json={"status": True, "response": {
            "Amount": 250,
            "ExternalReference": payment["external_reference"],
            "CheckoutRequestID": "CHECKOUT-TEST-123",
            "MpesaReceiptNumber": "TESTRECEIPT123",
            "Status": "Success",
            "ResultCode": 0,
        }},
    )
    check(callback.status_code == 200 and callback.json()["status"] == "SUCCESS", "Callback and provider status confirm payment")

    subscription = client.get("/api/subscriptions/me", headers=auth(student_token))
    check(subscription.status_code == 200 and subscription.json()["active"], "Confirmed payment activates student subscription")

    wrong_secret = client.post(
        "/api/payments/payhero/callback/wrong-secret",
        json={"response": {"ExternalReference": payment["external_reference"]}},
    )
    check(wrong_secret.status_code == 404, "Callback rejects an invalid callback secret")

print("\nALL MOCKED PAYHERO TESTS PASSED")
