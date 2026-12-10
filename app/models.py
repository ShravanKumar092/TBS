from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)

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
    user = relationship("User")
    event = relationship("Event")

