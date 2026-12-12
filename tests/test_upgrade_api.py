from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import ActionToken, AuditLog, Event, Notification, Payment, Ticket
from test_api import auth, create_event, event_payload, register

@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_health_routes_report_database_state():
    with TestClient(app) as client:
        assert client.get("/health/live").json() == {"status": "alive"}
        assert client.get("/health/ready").json()["database"] == "ok"


def test_login_rate_limit_persists_and_returns_clear_error():
    with TestClient(app) as client:
        register(client, "limited@example.com")
        for _ in range(5):
            assert client.post("/api/auth/login", json={"email": "limited@example.com", "password": "wrong-password"}).status_code == 401
        limited = client.post("/api/auth/login", json={"email": "limited@example.com", "password": "secret123"})
        assert limited.status_code == 429
        assert "too many" in limited.json()["detail"].lower()


def test_email_verification_and_password_reset_tokens_are_single_use():
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json={"name": "New Member", "email": "verify@example.com", "password": "secret123"})
        assert registered.status_code == 201
        verification_token = registered.json()["verification_token"]
        assert client.post("/api/auth/login", json={"email": "verify@example.com", "password": "secret123"}).status_code == 403
        assert client.post("/api/auth/verify-email", json={"token": verification_token}).status_code == 200
        assert client.post("/api/auth/verify-email", json={"token": verification_token}).status_code == 400
        login = client.post("/api/auth/login", json={"email": "verify@example.com", "password": "secret123"})
        assert login.status_code == 200
        old_auth = auth(login.json()["access_token"])
        reset_request = client.post("/api/auth/request-password-reset", json={"email": "verify@example.com"})
        reset_token = reset_request.json()["reset_token"]
        assert client.post("/api/auth/reset-password", json={"token": reset_token, "password": "new-secret-123"}).status_code == 200
        assert client.post("/api/auth/reset-password", json={"token": reset_token, "password": "new-secret-456"}).status_code == 400
        assert client.get("/api/events", headers=old_auth).status_code == 401
        assert client.post("/api/auth/login", json={"email": "verify@example.com", "password": "new-secret-123"}).status_code == 200


def test_booking_creates_demo_payment_ticket_codes_notification_and_audit():
    with TestClient(app) as client:
        admin = register(client, "admin-upgrade@example.com", "admin")
        user = register(client, "member-upgrade@example.com")
        event = create_event(client, admin, code="UPGRADE-1").json()
        headers = {**auth(user), "Idempotency-Key": "checkout-upgrade-1"}
        response = client.post(f"/api/events/{event['id']}/book", headers=headers, json={"tickets": 2})
        assert response.status_code == 201
        data = response.json()
        assert data["payment"]["status"] == "demo_paid"
        assert len(data["ticket_codes"]) == 2
        qr = client.get(f"/api/tickets/{data['ticket_codes'][0]}/qr.svg", headers=auth(user))
        assert qr.status_code == 200 and "<svg" in qr.text
        other = register(client, "other-member@example.com")
        assert client.get(f"/api/tickets/{data['ticket_codes'][0]}/qr.svg", headers=auth(other)).status_code == 404
        again = client.post(f"/api/events/{event['id']}/book", headers=headers, json={"tickets": 2})
        assert again.status_code == 201 and again.json()["id"] == data["id"]
        with SessionLocal() as db:
            assert db.query(Payment).count() == 1
            assert db.query(Ticket).count() == 2
            assert db.query(Notification).filter(Notification.template == "booking.confirmed").count() == 1
            assert db.query(AuditLog).filter(AuditLog.action == "booking.created").count() == 1
            assert db.query(Event).filter(Event.id == event["id"]).one().seats_available == 18
        assert client.post(f"/api/bookings/{data['id']}/cancel", headers=auth(user)).status_code == 200
        assert client.get(f"/api/tickets/{data['ticket_codes'][0]}/qr.svg", headers=auth(user)).status_code == 409


def test_admin_event_write_is_audited():
    with TestClient(app) as client:
        admin = register(client, "audit@example.com", "admin")
        created = create_event(client, admin, code="AUDIT-1")
        assert created.status_code == 201
        with SessionLocal() as db:
            log = db.query(AuditLog).filter(AuditLog.action == "event.created").one()
            assert log.entity_id == str(created.json()["id"])
