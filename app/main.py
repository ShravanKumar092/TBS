import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import update

from .database import Base, SessionLocal, engine
from .models import Booking, Event, User

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Encore — Event Ticket Booking API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
SECRET = os.getenv("JWT_SECRET", "development-secret-change-me")

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class EventIn(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=180)
    venue: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=50)
    starts_at: datetime
    price: float = Field(ge=0)
    seats_available: int = Field(ge=0)
    description: str = ""

    @field_validator("starts_at")
    @classmethod
    def normalize_start_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

class BookingIn(BaseModel):
    tickets: int = Field(ge=1, strict=True)

class SeatsIn(BaseModel):
    seats: int = Field(ge=1, strict=True)

class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    venue: str
    category: str
    starts_at: datetime
    price: float
    seats_available: int
    description: str

    @field_validator("starts_at")
    @classmethod
    def mark_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

class BookingOut(BaseModel):
    id: int
    event_id: int
    event_name: str
    event_code: str
    venue: str
    starts_at: datetime
    tickets: int
    total_price: float
    booked_at: datetime
    status: str

    @field_validator("starts_at")
    @classmethod
    def mark_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

Db = Annotated[Session, Depends(db_session)]

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000).hex()

def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest = stored.split("$", 1)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 240_000).hex()
    return hmac.compare_digest(actual, digest)

def token_for(user: User) -> str:
    payload = {"sub": str(user.id), "role": user.role, "exp": int(time.time()) + 60 * 60 * 24}
    b64 = __import__("base64").urlsafe_b64encode
    header = b64(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    encoded = b64(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    signed = f"{header}.{encoded}"
    signature = hmac.new(SECRET.encode(), signed.encode(), hashlib.sha256).hexdigest()
    # JWT signatures use base64url-encoded bytes (rather than hexadecimal).
    signature = __import__("base64").urlsafe_b64encode(bytes.fromhex(signature)).decode().rstrip("=")
    return f"{signed}.{signature}"

def current_user(db: Db, authorization: Annotated[str | None, Header()] = None) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")
    try:
        header, encoded, signature = authorization[7:].split(".")
        signed = f"{header}.{encoded}"
        expected = __import__("base64").urlsafe_b64encode(hmac.new(SECRET.encode(), signed.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        header_data = json.loads(__import__("base64").urlsafe_b64decode(header + "=" * (-len(header) % 4)))
        if header_data.get("alg") != "HS256":
            raise ValueError()
        payload = json.loads(__import__("base64").urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if payload["exp"] < time.time():
            raise ValueError()
        user = db.get(User, int(payload["sub"]))
        if not user:
            raise ValueError()
        return user
    except Exception:
        raise HTTPException(401, "Invalid or expired token")

def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user

UserDep = Annotated[User, Depends(current_user)]
AdminDep = Annotated[User, Depends(admin_user)]

def serialize_booking(booking: Booking):
    return BookingOut(id=booking.id, event_id=booking.event_id, event_name=booking.event.name, event_code=booking.event.code, venue=booking.event.venue, starts_at=booking.event.starts_at, tickets=booking.tickets, total_price=booking.total_price, booked_at=booking.booked_at, status=booking.status)

@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, db: Db):
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    db.refresh(user)
    return {"access_token": token_for(user), "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}

@app.post("/api/auth/login")
def login(body: LoginIn, db: Db):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"access_token": token_for(user), "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}

@app.get("/api/events", response_model=list[EventOut])
def list_events(db: Db, user: UserDep):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return db.query(Event).filter(Event.starts_at >= now).order_by(Event.starts_at).all()

@app.get("/api/events/search", response_model=list[EventOut])
def search_events(db: Db, user: UserDep, name: str | None = None, venue: str | None = None, category: str | None = None, date_from: datetime | None = None, date_to: datetime | None = None, min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    query = db.query(Event).filter(Event.starts_at >= now)
    for field, value in ((Event.name, name), (Event.venue, venue), (Event.category, category)):
        if value:
            query = query.filter(field.ilike(f"%{value}%"))
    if date_from:
        date_from = date_from.astimezone(timezone.utc).replace(tzinfo=None) if date_from.tzinfo else date_from
        query = query.filter(Event.starts_at >= date_from)
    if date_to:
        date_to = date_to.astimezone(timezone.utc).replace(tzinfo=None) if date_to.tzinfo else date_to
        query = query.filter(Event.starts_at <= date_to)
    if min_price is not None: query = query.filter(Event.price >= min_price)
    if max_price is not None: query = query.filter(Event.price <= max_price)
    return query.order_by(Event.starts_at).all()

@app.post("/api/events", response_model=EventOut, status_code=201)
def create_event(body: EventIn, db: Db, admin: AdminDep):
    event = Event(**body.model_dump())
    db.add(event)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Event code already exists")
    db.refresh(event)
    return event

@app.put("/api/events/{event_id}", response_model=EventOut)
def update_event(event_id: int, body: EventIn, db: Db, admin: AdminDep):
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    for key, value in body.model_dump().items(): setattr(event, key, value)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Event code already exists")
    db.refresh(event)
    return event

@app.delete("/api/events/{event_id}", status_code=204)
def delete_event(event_id: int, db: Db, admin: AdminDep):
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    if db.query(Booking).filter(Booking.event_id == event_id).first(): raise HTTPException(409, "Events with bookings cannot be deleted")
    db.delete(event); db.commit()
    return Response(status_code=204)

@app.post("/api/events/{event_id}/book", response_model=BookingOut, status_code=201)
def book_event(event_id: int, body: BookingIn, db: Db, user: UserDep):
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    if event.starts_at <= datetime.now(timezone.utc).replace(tzinfo=None): raise HTTPException(409, "This event has already started")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    result = db.execute(update(Event).where(Event.id == event_id, Event.starts_at > now, Event.seats_available >= body.tickets).values(seats_available=Event.seats_available - body.tickets))
    if result.rowcount != 1: raise HTTPException(409, "Not enough seats available or event has already started")
    db.refresh(event)
    booking = Booking(user_id=user.id, event_id=event.id, tickets=body.tickets, total_price=round(event.price * body.tickets, 2), booked_at=datetime.now(timezone.utc).replace(tzinfo=None), status="confirmed")
    db.add(booking); db.commit(); db.refresh(booking)
    return serialize_booking(booking)

@app.post("/api/events/{event_id}/add-seats", response_model=EventOut)
def add_seats(event_id: int, body: SeatsIn, db: Db, admin: AdminDep):
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    event.seats_available += body.seats; db.commit(); db.refresh(event)
    return event

@app.get("/api/bookings/me", response_model=list[BookingOut])
def my_bookings(db: Db, user: UserDep):
    bookings = db.query(Booking).filter(Booking.user_id == user.id).order_by(Booking.booked_at.desc()).all()
    return [serialize_booking(booking) for booking in bookings]

@app.post("/api/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, db: Db, user: UserDep):
    booking = db.get(Booking, booking_id)
    if not booking: raise HTTPException(404, "Booking not found")
    if booking.user_id != user.id: raise HTTPException(403, "You can only cancel your own bookings")
    if booking.status == "cancelled": raise HTTPException(409, "Booking is already cancelled")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    result = db.execute(update(Booking).where(Booking.id == booking_id, Booking.status == "confirmed", Booking.event_id == Event.id, Event.starts_at > now).values(status="cancelled"))
    if result.rowcount != 1: raise HTTPException(409, "Bookings can only be cancelled before the event starts")
    db.execute(update(Event).where(Event.id == booking.event_id).values(seats_available=Event.seats_available + booking.tickets))
    db.commit(); db.refresh(booking)
    return serialize_booking(booking)
