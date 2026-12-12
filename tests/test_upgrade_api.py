from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import ActionToken, AuditLog, Booking, Event, Notification, Payment, Ticket, User, WebhookEvent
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


def test_stripe_checkout_reserves_seats_until_verified_webhook_then_issues_tickets(monkeypatch):
    from app import main

    monkeypatch.setenv("PAYMENTS_MODE", "stripe")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_for_unit_test")
    with TestClient(app) as client:
        admin = register(client, "stripe-admin@example.com", "admin")
        user = register(client, "stripe-member@example.com")
        event = create_event(client, admin, code="STRIPE-1").json()
        monkeypatch.setattr(main, "create_checkout_session", lambda **kwargs: {"id": "cs_test_one", "url": "https://checkout.stripe.test/session", "payment_intent": "pi_test_one", "expires_at": int((datetime.now(timezone.utc) + timedelta(minutes=30)).timestamp())})
        response = client.post(f"/api/events/{event['id']}/checkout", headers={**auth(user), "Idempotency-Key": "stripe-checkout-1"}, json={"tickets": 2})
        assert response.status_code == 201
        checkout = response.json()
        assert checkout["checkout_url"] == "https://checkout.stripe.test/session"
        with SessionLocal() as db:
            booking = db.query(Booking).one()
            assert booking.status == "pending_payment"
            assert booking.event.seats_available == 18
            assert db.query(Ticket).count() == 0
            assert db.query(Payment).one().status == "pending"

        event_payload = {"id": "evt_checkout_paid_1", "type": "checkout.session.completed", "data": {"object": {"id": "cs_test_one", "payment_intent": "pi_test_one", "payment_status": "paid", "amount_total": 5000, "currency": "usd", "metadata": {"booking_id": str(checkout["booking_id"])}}}}
        monkeypatch.setattr(main, "verify_stripe_event", lambda payload, signature: event_payload)
        first = client.post("/api/payments/stripe/webhook", content=b"signed-body", headers={"Stripe-Signature": "unit-test-signature"})
        duplicate = client.post("/api/payments/stripe/webhook", content=b"signed-body", headers={"Stripe-Signature": "unit-test-signature"})
        assert first.status_code == duplicate.status_code == 200
        assert first.json()["processed"] is True and duplicate.json()["duplicate"] is True
        with SessionLocal() as db:
            booking = db.query(Booking).one()
            assert booking.status == "confirmed"
            assert db.query(Payment).one().status == "paid"
            assert db.query(Ticket).count() == 2
            assert db.query(WebhookEvent).count() == 1


def test_stripe_cancellation_refunds_and_releases_inventory(monkeypatch):
    from app import main

    monkeypatch.setenv("PAYMENTS_MODE", "stripe")
    with TestClient(app) as client:
        admin = register(client, "refund-admin@example.com", "admin")
        user = register(client, "refund-member@example.com")
        event = create_event(client, admin, code="REFUND-1").json()
        with SessionLocal() as db:
            user_id = db.query(User).filter(User.email == "refund-member@example.com").one().id
            booking = Booking(user_id=user_id, event_id=event["id"], tickets=1, total_price=event["price"], booked_at=datetime.now(timezone.utc).replace(tzinfo=None), status="confirmed")
            db.add(booking)
            db.flush()
            db.add(Payment(booking_id=booking.id, provider="stripe", provider_reference="cs_refund", payment_intent_reference="pi_refund", amount=booking.total_price, status="paid", created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
            db.execute(Event.__table__.update().where(Event.id == event["id"]).values(seats_available=19))
            db.commit()
            booking_id = booking.id
        monkeypatch.setattr(main, "create_stripe_refund", lambda **kwargs: {"id": "re_test_one", "status": "succeeded"})
        response = client.post(f"/api/bookings/{booking_id}/cancel", headers=auth(user))
        assert response.status_code == 200
        with SessionLocal() as db:
            assert db.get(Booking, booking_id).status == "cancelled"
            assert db.query(Payment).one().status == "refunded"
            assert db.query(Payment).one().refund_reference == "re_test_one"
            assert db.get(Event, event["id"]).seats_available == 20


def test_stripe_expired_checkout_returns_reserved_seats(monkeypatch):
    from app.booking_expiry_worker import expire_pending_bookings

    with TestClient(app) as client:
        admin = register(client, "expiry-admin@example.com", "admin")
        user = register(client, "expiry-member@example.com")
        event = create_event(client, admin, code="EXPIRY-1").json()
        with SessionLocal() as db:
            user_id = db.query(User).filter(User.email == "expiry-member@example.com").one().id
            booking = Booking(user_id=user_id, event_id=event["id"], tickets=3, total_price=event["price"] * 3, booked_at=datetime.now(timezone.utc).replace(tzinfo=None), status="pending_payment", payment_expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1))
            db.add(booking)
            db.flush()
            db.add(Payment(booking_id=booking.id, provider="stripe", provider_reference="cs_expired", amount=booking.total_price, status="pending", created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
            db.execute(Event.__table__.update().where(Event.id == event["id"]).values(seats_available=17))
            db.commit()
        assert expire_pending_bookings() == 1
        with SessionLocal() as db:
            assert db.query(Booking).one().status == "expired"
            assert db.query(Payment).one().status == "expired"
            assert db.get(Event, event["id"]).seats_available == 20


def test_stripe_webhook_rejects_an_invalid_signature(monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    with TestClient(app) as client:
        response = client.post("/api/payments/stripe/webhook", content=b"{}", headers={"Stripe-Signature": "t=1,v1=invalid"})
        assert response.status_code == 400


def test_sqlite_database_backup_can_be_restored_and_checked(tmp_path):
    import sqlite3
    from app.database_backup import backup_database
    from app.database_restore_check import verify_sqlite_restore

    source = tmp_path / "source.db"
    backup = tmp_path / "encore-test-backup.db"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        db.execute("INSERT INTO alembic_version VALUES ('test_revision')")
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL)")
        db.execute("INSERT INTO users(email) VALUES ('backup@example.com')")
    digest = backup_database(f"sqlite:///{source.as_posix()}", backup)
    assert len(digest) == 64
    assert verify_sqlite_restore(backup) == "schema=test_revision, integrity=ok"
