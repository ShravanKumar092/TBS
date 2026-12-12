from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)
    token_version = Column(Integer, default=0, nullable=False)

class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    code = Column(String(40), unique=True, index=True, nullable=False)
    name = Column(String(180), nullable=False)
    venue = Column(String(180), nullable=False)
    category = Column(String(50), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    price = Column(Float, nullable=False)
    seats_available = Column(Integer, nullable=False)
    description = Column(Text, default="")

class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False)
    tickets = Column(Integer, nullable=False)
    total_price = Column(Float, nullable=False)
    booked_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), default="confirmed", nullable=False)
    idempotency_key = Column(String(120), unique=True, nullable=True)
    payment_expires_at = Column(DateTime(timezone=True), nullable=True)
    user = relationship("User")
    event = relationship("Event")
    payment = relationship("Payment", uselist=False, back_populates="booking", cascade="all, delete-orphan")
    tickets_issued = relationship("Ticket", back_populates="booking", cascade="all, delete-orphan")

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), unique=True, nullable=False)
    provider = Column(String(30), nullable=False, default="demo")
    provider_reference = Column(String(100), unique=True, nullable=True)
    payment_intent_reference = Column(String(100), unique=True, nullable=True)
    refund_reference = Column(String(100), unique=True, nullable=True)
    checkout_url = Column(Text, nullable=True)
    currency = Column(String(3), nullable=False, default="usd")
    amount = Column(Float, nullable=False)
    status = Column(String(30), nullable=False, default="demo_paid")
    created_at = Column(DateTime(timezone=True), nullable=False)
    booking = relationship("Booking", back_populates="payment")

class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="valid")
    booking = relationship("Booking", back_populates="tickets_issued")

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    template = Column(String(60), nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(80), nullable=True)
    details = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), nullable=False)

class AuthAttempt(Base):
    __tablename__ = "auth_attempts"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False, index=True)
    remote_key = Column(String(64), nullable=False, index=True)
    attempted_at = Column(DateTime(timezone=True), nullable=False, index=True)

class ActionToken(Base):
    __tablename__ = "action_tokens"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    purpose = Column(String(30), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)

class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id = Column(Integer, primary_key=True)
    provider_event_id = Column(String(120), unique=True, nullable=False)
    event_type = Column(String(120), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=False)

