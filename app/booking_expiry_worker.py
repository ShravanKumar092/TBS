"""Expire stale unpaid checkout reservations and return their inventory."""
from datetime import datetime, timezone
from sqlalchemy import update

from .database import SessionLocal
from .models import Booking, Event, Payment


def expire_pending_bookings(now: datetime | None = None) -> int:
    cutoff = now or datetime.now(timezone.utc).replace(tzinfo=None)
    expired = 0
    with SessionLocal() as db:
        booking_ids = list(db.query(Booking.id).filter(
            Booking.status == "pending_payment",
            Booking.payment_expires_at.is_not(None),
            Booking.payment_expires_at <= cutoff,
        ).order_by(Booking.id).all())
        for (booking_id,) in booking_ids:
            booking = db.query(Booking).filter(Booking.id == booking_id).with_for_update().one_or_none()
            if not booking or booking.status != "pending_payment" or not booking.payment_expires_at or booking.payment_expires_at > cutoff:
                continue
            booking.status = "expired"
            booking.payment_expires_at = None
            db.execute(update(Event).where(Event.id == booking.event_id).values(seats_available=Event.seats_available + booking.tickets))
            payment = db.query(Payment).filter(Payment.booking_id == booking_id).one_or_none()
            if payment and payment.status == "pending":
                payment.status = "expired"
            expired += 1
        db.commit()
    return expired


if __name__ == "__main__":
    print(f"Expired checkout reservations: {expire_pending_bookings()}")
