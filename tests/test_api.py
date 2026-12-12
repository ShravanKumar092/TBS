from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, engine
from app.models import User
from app.database import SessionLocal


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register(client, email="guest@example.com", role="user"):
    response = client.post("/api/auth/register", json={"name": "Guest", "email": email, "password": "secret123"})
    assert response.status_code == 201
    verification_token = response.json().get("verification_token")
    if verification_token:
        assert client.post("/api/auth/verify-email", json={"token": verification_token}).status_code == 200
    else:
        raise AssertionError("Test environment should expose its verification token")
    if role == "admin":
        with SessionLocal() as db:
            db.query(User).filter(User.email == email).update({"role": "admin"})
            db.commit()
        return client.post("/api/auth/login", json={"email": email, "password": "secret123"}).json()["access_token"]
    return client.post("/api/auth/login", json={"email": email, "password": "secret123"}).json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def event_payload(**overrides):
    payload = {"code": "EVT-001", "name": "Summer Sounds", "venue": "Central Park", "category": "concert", "starts_at": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(), "price": 25.0, "seats_available": 20, "description": "An evening of live music"}
    payload.update(overrides)
    return payload


def create_event(client, admin_token, **overrides):
    return client.post("/api/events", headers=auth(admin_token), json=event_payload(**overrides))


def test_register_login_and_protected_events(client):
    token = register(client)
    attempted_admin = client.post("/api/auth/register", json={"name": "Not Admin", "email": "nope@example.com", "password": "secret123", "role": "admin"})
    assert attempted_admin.status_code == 201
    assert attempted_admin.json()["user"]["role"] == "user"
    assert client.get("/api/bookings/me").status_code == 401
    login = client.post("/api/auth/login", json={"email": "guest@example.com", "password": "secret123"})
    assert login.status_code == 200
    assert client.get("/api/events", headers=auth(token)).status_code == 200


def test_admin_event_crud_and_duplicate_code_rejected(client):
    admin = register(client, "admin@example.com", "admin")
    user = register(client)
    assert create_event(client, user).status_code == 403
    assert create_event(client, admin).status_code == 201
    duplicate = create_event(client, admin, name="Duplicate")
    assert duplicate.status_code == 409
    assert "code" in duplicate.json()["detail"].lower()
    update = client.put("/api/events/1", headers=auth(admin), json=event_payload(code="EVT-002"))
    assert update.status_code == 200
    assert client.delete("/api/events/1", headers=auth(admin)).status_code == 204


def test_booking_decrements_seats_persists_total_and_cancellation_restores(client):
    admin, user = register(client, "admin@example.com", "admin"), register(client)
    event = create_event(client, admin).json()
    booked = client.post(f"/api/events/{event['id']}/book", headers=auth(user), json={"tickets": 3})
    assert booked.status_code == 201
    booking = booked.json()
    assert booking["total_price"] == 75
    assert booking["status"] == "confirmed"
    assert client.get("/api/events", headers=auth(user)).json()[0]["seats_available"] == 17
    assert client.post(f"/api/bookings/{booking['id']}/cancel", headers=auth(user)).status_code == 200
    assert client.post(f"/api/bookings/{booking['id']}/cancel", headers=auth(user)).status_code == 409
    assert client.get("/api/events", headers=auth(user)).json()[0]["seats_available"] == 20


@pytest.mark.parametrize("tickets", [0, -1, 1.5, "2"])
def test_invalid_ticket_count_does_not_change_inventory(client, tickets):
    admin, user = register(client, "admin@example.com", "admin"), register(client)
    event = create_event(client, admin).json()
    response = client.post(f"/api/events/{event['id']}/book", headers=auth(user), json={"tickets": tickets})
    assert response.status_code == 422
    assert client.get("/api/events", headers=auth(user)).json()[0]["seats_available"] == 20


def test_insufficient_seats_past_event_and_wrong_owner_cancel(client):
    admin, user, other = register(client, "admin@example.com", "admin"), register(client), register(client, "other@example.com")
    event = create_event(client, admin, seats_available=1).json()
    assert client.post(f"/api/events/{event['id']}/book", headers=auth(user), json={"tickets": 2}).status_code == 409
    past = create_event(client, admin, code="EVT-PAST", starts_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat()).json()
    assert client.post(f"/api/events/{past['id']}/book", headers=auth(user), json={"tickets": 1}).status_code == 409
    booking = client.post(f"/api/events/{event['id']}/book", headers=auth(user), json={"tickets": 1}).json()
    assert client.post(f"/api/bookings/{booking['id']}/cancel", headers=auth(other)).status_code == 403


def test_search_and_add_seats(client):
    admin = register(client, "admin@example.com", "admin")
    event = create_event(client, admin).json()
    results = client.get("/api/events/search?name=Summer&category=concert&min_price=20&max_price=30", headers=auth(admin))
    assert [item["id"] for item in results.json()] == [event["id"]]
    assert client.post(f"/api/events/{event['id']}/add-seats", headers=auth(admin), json={"seats": 5}).json()["seats_available"] == 25


def test_event_times_are_stored_and_returned_as_utc(client):
    admin = register(client, "admin@example.com", "admin")
    event = create_event(client, admin, starts_at="2030-01-01T10:00:00+05:30").json()
    returned = datetime.fromisoformat(event["starts_at"])
    assert returned.utcoffset() == timedelta(0)
    assert returned.hour == 4 and returned.minute == 30
