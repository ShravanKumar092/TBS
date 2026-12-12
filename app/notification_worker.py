"""Deliver queued account and booking email notifications over SMTP."""
import json
import os
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from sqlalchemy import select

from .database import SessionLocal
from .models import Notification, User

def build_message(recipient: str, template: str, payload: dict) -> EmailMessage:
    frontend = os.getenv("FRONTEND_PUBLIC_URL", "http://localhost:5173").rstrip("/")
    message = EmailMessage()
    message["To"] = recipient
    if template == "account.verify-email":
        message["Subject"] = "Verify your Encore account"
        link = f"{frontend}/?verify={payload['token']}"
        message.set_content(f"Verify your Encore account by opening this link: {link}\nThe link expires in 24 hours.")
    elif template == "account.reset-password":
        message["Subject"] = "Reset your Encore password"
        link = f"{frontend}/?reset={payload['token']}"
        message.set_content(f"Choose a new Encore password using this link: {link}\nThe link expires in 30 minutes.")
    elif template == "booking.confirmed":
        message["Subject"] = f"Your tickets for {payload['event_name']}"
        message.set_content(f"Your demo booking is confirmed for {payload['event_name']}. Tickets: {payload['tickets']}.")
    elif template == "booking.cancelled":
        message["Subject"] = f"Booking cancelled: {payload['event_name']}"
        message.set_content(f"Your booking for {payload['event_name']} has been cancelled.")
    else:
        raise ValueError("Unknown notification template")
    message["From"] = os.getenv("SMTP_FROM", "encore@example.invalid")
    return message

def deliver(message: EmailMessage):
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls()
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)

def send_batch(limit: int = 50) -> tuple[int, int]:
    if os.getenv("ENVIRONMENT", "development") == "production" and os.getenv("EMAIL_DELIVERY") != "smtp":
        raise RuntimeError("Production notification delivery requires EMAIL_DELIVERY=smtp")
    sent = failed = 0
    with SessionLocal() as db:
        ids = list(db.scalars(select(Notification.id).where(Notification.status == "queued").order_by(Notification.id).limit(limit)))
    for notification_id in ids:
        with SessionLocal() as db:
            row = db.execute(select(Notification).where(Notification.id == notification_id, Notification.status == "queued").with_for_update(skip_locked=True)).scalar_one_or_none()
            if row is None:
                continue
            row.status = "processing"
            row.attempts += 1
            db.commit()
            payload = json.loads(row.payload)
            user = db.get(User, row.user_id)
            recipient = user.email if user else ""
            template = row.template
        try:
            message = build_message(recipient, template, payload)
            if os.getenv("EMAIL_DELIVERY", "console") == "smtp":
                deliver(message)
            else:
                print(f"[email preview] To: {recipient}\n{message.as_string()}")
            with SessionLocal() as db:
                row = db.get(Notification, notification_id)
                row.status = "sent"
                row.sent_at = datetime.now(timezone.utc).replace(tzinfo=None)
                row.payload = "{}"  # remove action tokens and personal message data after delivery
                row.last_error = None
                db.commit()
            sent += 1
        except Exception as error:
            with SessionLocal() as db:
                row = db.get(Notification, notification_id)
                row.status = "failed" if row.attempts >= 5 else "queued"
                row.last_error = type(error).__name__[:120]
                db.commit()
            failed += 1
    return sent, failed

if __name__ == "__main__":
    sent, failed = send_batch()
    print(f"Notifications sent: {sent}; failed or retried: {failed}")
