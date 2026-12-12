import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import update
import qrcode
import qrcode.image.svg

from .database import Base, SessionLocal, engine
from .models import ActionToken, AuditLog, AuthAttempt, Booking, Event, Notification, Payment, Ticket, User

app = FastAPI(title="Encore — Event Ticket Booking API", version="1.0.0")
origins = [value.strip() for value in os.getenv("FRONTEND_ORIGINS", os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")).split(",") if value.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
configured_secret = os.getenv("JWT_SECRET")
if ENVIRONMENT == "production" and (not configured_secret or len(configured_secret) < 32):
    raise RuntimeError("Production requires a JWT_SECRET of at least 32 characters")
SECRET = configured_secret or "development-secret-change-me"
logger = logging.getLogger("encore.api")

@app.middleware("http")
async def request_logging(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info(json.dumps({"request_id": request_id, "method": request.method, "path": request.url.path, "status": response.status_code, "duration_ms": round((time.perf_counter() - started) * 1000, 2)}))
    return response

@app.get("/health/live")
def health_live():
    return {"status": "alive"}

@app.get("/health/ready")
def health_ready():
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        return {"status": "ready", "database": "ok"}
    except Exception:
        logger.exception("Database readiness check failed")
        raise HTTPException(503, "Database unavailable")

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class EmailIn(BaseModel):
    email: EmailStr

class TokenIn(BaseModel):
    token: str = Field(min_length=20)

class ResetPasswordIn(TokenIn):
    password: str = Field(min_length=12)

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
    payment: dict
    ticket_codes: list[str]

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
    payload = {"sub": str(user.id), "role": user.role, "tv": user.token_version, "exp": int(time.time()) + 60 * 60 * 24}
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
        if not user or payload.get("tv", 0) != user.token_version:
            raise ValueError()
        if not user.email_verified:
            raise HTTPException(403, "Verify your email before using this account")
        return user
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(401, "Invalid or expired token")

def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user

UserDep = Annotated[User, Depends(current_user)]
AdminDep = Annotated[User, Depends(admin_user)]

def serialize_booking(booking: Booking):
    payment = booking.payment
    return BookingOut(id=booking.id, event_id=booking.event_id, event_name=booking.event.name, event_code=booking.event.code, venue=booking.event.venue, starts_at=booking.event.starts_at, tickets=booking.tickets, total_price=booking.total_price, booked_at=booking.booked_at, status=booking.status, payment={"provider": payment.provider, "status": payment.status, "reference": payment.provider_reference} if payment else {"provider": "none", "status": "unpaid", "reference": ""}, ticket_codes=[ticket.code for ticket in booking.tickets_issued])

def record_audit(db: Session, actor: User | None, action: str, entity_type: str, entity_id: int | str | None, details: dict | None = None):
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, entity_type=entity_type, entity_id=str(entity_id) if entity_id is not None else None, details=json.dumps(details or {}, separators=(",", ":")), created_at=datetime.now(timezone.utc).replace(tzinfo=None)))

def queue_notification(db: Session, user_id: int, template: str, payload: dict):
    db.add(Notification(user_id=user_id, template=template, payload=json.dumps(payload, separators=(",", ":")), status="queued", created_at=datetime.now(timezone.utc).replace(tzinfo=None)))

def issue_action_token(db: Session, user: User, purpose: str, ttl_minutes: int = 30) -> str:
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    db.add(ActionToken(user_id=user.id, purpose=purpose, token_hash=token_hash, expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=ttl_minutes)))
    queue_notification(db, user.id, f"account.{purpose}", {"email": user.email, "token": raw})
    return raw

def consume_action_token(db: Session, raw: str, purpose: str) -> ActionToken:
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    action_token = db.query(ActionToken).filter(ActionToken.token_hash == token_hash, ActionToken.purpose == purpose, ActionToken.used_at.is_(None)).first()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not action_token or action_token.expires_at <= now:
        raise HTTPException(400, "This link is invalid or expired")
    action_token.used_at = now
    return action_token

@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, db: Db):
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), email_verified=False)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    db.refresh(user)
    verification_token = issue_action_token(db, user, "verify-email", 24 * 60)
    db.commit()
    result = {"token_type": "bearer", "verification_required": True, "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}
    if ENVIRONMENT != "production": result["verification_token"] = verification_token
    return result

@app.post("/api/auth/verify-email")
def verify_email(body: TokenIn, db: Db):
    action_token = consume_action_token(db, body.token, "verify-email")
    user = db.get(User, action_token.user_id)
    if not user: raise HTTPException(400, "This link is invalid or expired")
    user.email_verified = True
    record_audit(db, user, "auth.email_verified", "user", user.id)
    db.commit()
    return {"verified": True}

@app.post("/api/auth/request-password-reset")
def request_password_reset(body: EmailIn, db: Db):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    result = {"message": "If the account exists, a password reset link will be sent."}
    if user and user.email_verified:
        token = issue_action_token(db, user, "reset-password")
        db.commit()
        if ENVIRONMENT != "production": result["reset_token"] = token
    return result

@app.post("/api/auth/reset-password")
def reset_password(body: ResetPasswordIn, db: Db):
    action_token = consume_action_token(db, body.token, "reset-password")
    user = db.get(User, action_token.user_id)
    if not user: raise HTTPException(400, "This link is invalid or expired")
    user.password_hash = hash_password(body.password)
    user.token_version += 1
    db.query(ActionToken).filter(ActionToken.user_id == user.id, ActionToken.purpose == "reset-password", ActionToken.used_at.is_(None)).update({"used_at": datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)
    record_audit(db, user, "auth.password_reset", "user", user.id)
    db.commit()
    return {"message": "Password reset. You can now log in."}

@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, db: Db):
    email = body.email.lower()
    remote = hashlib.sha256((request.client.host if request.client else "unknown").encode()).hexdigest()
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=15)
    recent = db.query(AuthAttempt).filter(AuthAttempt.email == email, AuthAttempt.remote_key == remote, AuthAttempt.attempted_at >= cutoff).count()
    if recent >= 5:
        raise HTTPException(429, "Too many login attempts. Try again in 15 minutes.")
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password, user.password_hash):
        db.add(AuthAttempt(email=email, remote_key=remote, attempted_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        db.commit()
        raise HTTPException(401, "Email or password is incorrect")
    if not user.email_verified:
        raise HTTPException(403, "Verify your email before logging in")
    db.query(AuthAttempt).filter(AuthAttempt.email == email, AuthAttempt.remote_key == remote).delete(synchronize_session=False)
    record_audit(db, user, "auth.login", "user", user.id)
    db.commit()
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
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Event code already exists")
    record_audit(db, admin, "event.created", "event", event.id, {"code": event.code})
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
    record_audit(db, admin, "event.updated", "event", event.id, {"code": body.code})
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
    record_audit(db, admin, "event.deleted", "event", event.id, {"code": event.code})
    db.delete(event); db.commit()
    return Response(status_code=204)

@app.post("/api/events/{event_id}/book", response_model=BookingOut, status_code=201)
def book_event(event_id: int, body: BookingIn, db: Db, user: UserDep, idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None):
    if idempotency_key:
        existing = db.query(Booking).filter(Booking.idempotency_key == idempotency_key).first()
        if existing:
            if existing.user_id != user.id or existing.event_id != event_id or existing.tickets != body.tickets:
                raise HTTPException(409, "Idempotency key was already used for a different booking")
            return serialize_booking(existing)
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    if event.starts_at <= datetime.now(timezone.utc).replace(tzinfo=None): raise HTTPException(409, "This event has already started")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if os.getenv("PAYMENTS_MODE", "demo") != "demo":
        raise HTTPException(503, "No live payment provider is configured; demo mode is required for bookings")
    result = db.execute(update(Event).where(Event.id == event_id, Event.starts_at > now, Event.seats_available >= body.tickets).values(seats_available=Event.seats_available - body.tickets))
    if result.rowcount != 1: raise HTTPException(409, "Not enough seats available or event has already started")
    db.refresh(event)
    booking = Booking(user_id=user.id, event_id=event.id, tickets=body.tickets, total_price=round(event.price * body.tickets, 2), booked_at=datetime.now(timezone.utc).replace(tzinfo=None), status="confirmed", idempotency_key=idempotency_key)
    db.add(booking); db.flush()
    db.add(Payment(booking_id=booking.id, provider="demo", provider_reference=f"demo_{uuid.uuid4().hex}", amount=booking.total_price, status="demo_paid", created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
    for _ in range(body.tickets):
        db.add(Ticket(booking_id=booking.id, code=secrets.token_urlsafe(24), status="valid"))
    record_audit(db, user, "booking.created", "booking", booking.id, {"event_id": event.id, "tickets": body.tickets, "payment_mode": "demo"})
    queue_notification(db, user.id, "booking.confirmed", {"booking_id": booking.id, "event_name": event.name, "tickets": body.tickets})
    db.commit(); db.refresh(booking)
    return serialize_booking(booking)

@app.post("/api/events/{event_id}/add-seats", response_model=EventOut)
def add_seats(event_id: int, body: SeatsIn, db: Db, admin: AdminDep):
    event = db.get(Event, event_id)
    if not event: raise HTTPException(404, "Event not found")
    event.seats_available += body.seats
    record_audit(db, admin, "event.seats_added", "event", event.id, {"seats": body.seats})
    db.commit(); db.refresh(event)
    return event

@app.get("/api/bookings/me", response_model=list[BookingOut])
def my_bookings(db: Db, user: UserDep):
    bookings = db.query(Booking).filter(Booking.user_id == user.id).order_by(Booking.booked_at.desc()).all()
    return [serialize_booking(booking) for booking in bookings]

@app.get("/api/tickets/{ticket_code}/qr.svg")
def ticket_qr(ticket_code: str, db: Db, user: UserDep):
    ticket = db.query(Ticket).join(Booking).filter(Ticket.code == ticket_code, Booking.user_id == user.id).first()
    if not ticket: raise HTTPException(404, "Ticket not found")
    if ticket.status != "valid": raise HTTPException(409, "This ticket is no longer valid")
    image = qrcode.make(f"ENCORE-TICKET:{ticket.code}", image_factory=qrcode.image.svg.SvgPathImage)
    output = io.BytesIO()
    image.save(output)
    return Response(content=output.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "private, no-store"})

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
    for ticket in booking.tickets_issued:
        ticket.status = "cancelled"
    record_audit(db, user, "booking.cancelled", "booking", booking.id, {"tickets": booking.tickets})
    queue_notification(db, user.id, "booking.cancelled", {"booking_id": booking.id, "event_name": booking.event.name})
    db.commit(); db.refresh(booking)
    return serialize_booking(booking)
