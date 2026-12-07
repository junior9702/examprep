import re
from datetime import datetime, timezone
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from . import models


def _kenyan_e164(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    elif digits.startswith("254"):
        pass
    return "+" + digits if digits.startswith("254") and len(digits) == 12 else ""


def _email_content(event: str, principal: str, school: models.School, reference: str):
    if event == "application_received":
        subject = f"We received {school.name}'s ExamPrep school application"
        body = (f"Hello {principal},\n\nWe have received your registration application for {school.name}. "
                f"Your application reference is {reference}. Its current status is PENDING REVIEW. "
                "We will notify you again when the review is complete. Please keep this reference for your records.\n\nExamPrep Kenya")
    else:
        subject = f"{school.name} is approved on ExamPrep Kenya"
        body = (f"Congratulations {principal},\n\nYour school, {school.name}, has been approved on ExamPrep Kenya. "
                f"Your school code is {school.code}. You can now sign in using the email address used during registration. "
                f"Open {settings.public_app_url.rstrip('/')} and choose the school administrator/principal sign-in.\n\nExamPrep Kenya")
    return subject, body


def _send_email(recipient: str, subject: str, body: str) -> str:
    if not settings.resend_api_key or not settings.notification_from_email:
        raise RuntimeError("Email provider is not configured (RESEND_API_KEY and NOTIFICATION_FROM_EMAIL are required)")
    response = httpx.post("https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"},
        json={"from": settings.notification_from_email, "to": [recipient], "subject": subject, "text": body}, timeout=15.0)
    response.raise_for_status()
    return str(response.json().get("id", ""))


def _send_whatsapp(recipient: str, event: str, principal: str, school: models.School, reference: str) -> str:
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        raise RuntimeError("WhatsApp provider is not configured (WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID missing)")
    phone = _kenyan_e164(recipient)
    if not phone:
        raise RuntimeError("Principal phone number must be a valid Kenyan mobile number")
    template = (settings.whatsapp_application_received_template if event == "application_received"
                else settings.whatsapp_application_approved_template)
    values = [principal, school.name, reference] if event == "application_received" else [principal, school.name, school.code, settings.public_app_url.rstrip("/")]
    payload = {"messaging_product": "whatsapp", "to": phone.lstrip("+"), "type": "template",
        "template": {"name": template, "language": {"code": "en"}, "components": [{
            "type": "body", "parameters": [{"type": "text", "text": str(value)} for value in values]
        }]}}
    response = httpx.post(f"https://graph.facebook.com/{settings.whatsapp_api_version}/{settings.whatsapp_phone_number_id}/messages",
        headers={"Authorization": f"Bearer {settings.whatsapp_access_token}", "Content-Type": "application/json"},
        json=payload, timeout=15.0)
    response.raise_for_status()
    messages = response.json().get("messages", [])
    return str(messages[0].get("id", "")) if messages else ""


def notify_school_contact(db: Session, event: str, principal: models.User, school: models.School, reference: str) -> list[dict]:
    """Send or retry the two onboarding notifications without undoing school creation/approval."""
    subject, body = _email_content(event, principal.full_name, school, reference)
    channels = [("email", principal.email), ("whatsapp", principal.phone or "")]
    results = []
    for channel, recipient in channels:
        delivery = db.scalar(select(models.SchoolNotificationDelivery).where(
            models.SchoolNotificationDelivery.school_id == school.id,
            models.SchoolNotificationDelivery.event == event,
            models.SchoolNotificationDelivery.channel == channel))
        if delivery and delivery.status == "sent":
            results.append({"channel": channel, "status": "sent", "already_sent": True})
            continue
        if not delivery:
            delivery = models.SchoolNotificationDelivery(school_id=school.id, event=event,
                channel=channel, recipient=recipient or "not-provided", status="pending")
            db.add(delivery)
            db.flush()
        delivery.recipient = recipient or "not-provided"
        delivery.error_message = ""
        try:
            message_id = (_send_email(recipient, subject, body) if channel == "email"
                          else _send_whatsapp(recipient, event, principal.full_name, school, reference))
            delivery.status = "sent"
            delivery.provider_message_id = message_id or None
            delivery.sent_at = datetime.now(timezone.utc)
            results.append({"channel": channel, "status": "sent"})
        except Exception as exc:
            delivery.status = "failed"
            delivery.error_message = str(exc)[:1000]
            results.append({"channel": channel, "status": "failed", "reason": str(exc)[:240]})
        db.commit()
    return results
