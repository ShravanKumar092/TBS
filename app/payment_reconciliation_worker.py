"""Reconcile provider state if a Stripe webhook delivery was missed."""
import logging
from datetime import datetime, timedelta, timezone

from .database import SessionLocal
from .main import _fulfill_paid_booking, release_pending_booking, create_stripe_refund
from .models import Booking, Payment
from .payments import retrieve_checkout_session, retrieve_refund

logger = logging.getLogger("encore.payments.reconcile")


def reconcile_payments(limit: int = 100) -> tuple[int, int]:
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=2)
    with SessionLocal() as db:
        checkout_ids = [row[0] for row in db.query(Payment.id).filter(
            Payment.provider == "stripe", Payment.status == "pending",
            Payment.provider_reference.is_not(None), Payment.created_at <= cutoff,
        ).order_by(Payment.id).limit(limit).all()]
        refund_ids = [row[0] for row in db.query(Payment.id).filter(
            Payment.provider == "stripe", Payment.status.in_(("refund_pending", "refund_required")),
            Payment.refund_reference.is_not(None),
        ).order_by(Payment.id).limit(limit).all()]

    reconciled = failed = 0
    for payment_id in checkout_ids:
        with SessionLocal() as db:
            payment = db.get(Payment, payment_id)
            if not payment or payment.status != "pending" or not payment.provider_reference:
                continue
            booking = db.get(Booking, payment.booking_id)
            session_id = payment.provider_reference
        try:
            state = retrieve_checkout_session(session_id)
            with SessionLocal() as db:
                payment = db.get(Payment, payment_id)
                booking = db.get(Booking, payment.booking_id)
                payment.payment_intent_reference = state.get("payment_intent") or payment.payment_intent_reference
                if state.get("payment_status") == "paid":
                    fulfilled = _fulfill_paid_booking(db, booking, payment, state)
                    late = not fulfilled and booking.status != "confirmed"
                    if late:
                        payment.status = "refund_required"
                    db.commit()
                    if late and payment.payment_intent_reference:
                        refund = create_stripe_refund(payment_intent=payment.payment_intent_reference, booking_id=booking.id, idempotency_key=f"late-payment-{booking.id}")
                        with SessionLocal() as save_db:
                            saved = save_db.get(Payment, payment_id)
                            saved.refund_reference = refund["id"]
                            saved.status = "refunded" if refund["status"] == "succeeded" else "refund_pending"
                            save_db.commit()
                elif state.get("status") == "expired":
                    release_pending_booking(db, booking, payment, "expired")
                    db.commit()
                else:
                    db.commit()
            reconciled += 1
        except Exception:
            logger.exception("Stripe checkout reconciliation failed", extra={"payment_id": payment_id})
            failed += 1

    for payment_id in refund_ids:
        with SessionLocal() as db:
            payment = db.get(Payment, payment_id)
            refund_id = payment.refund_reference if payment else None
            refund_required = bool(payment and payment.status == "refund_required")
            payment_intent = payment.payment_intent_reference if payment else None
            booking_id = payment.booking_id if payment else None
            session_id = payment.provider_reference if payment else None
        if refund_required:
            try:
                if not payment_intent and session_id:
                    payment_intent = retrieve_checkout_session(session_id).get("payment_intent")
                if not payment_intent:
                    raise RuntimeError("Stripe has not returned a payment intent for the late payment")
                refund = create_stripe_refund(payment_intent=payment_intent, booking_id=booking_id,
                                              idempotency_key=f"late-payment-{booking_id}")
                with SessionLocal() as db:
                    payment = db.get(Payment, payment_id)
                    payment.payment_intent_reference = payment_intent
                    payment.refund_reference = refund["id"]
                    payment.status = "refunded" if refund["status"] == "succeeded" else "refund_pending"
                    db.commit()
                reconciled += 1
            except Exception:
                logger.exception("Required late-payment refund reconciliation failed", extra={"payment_id": payment_id})
                failed += 1
            continue
        if not refund_id:
            continue
        try:
            state = retrieve_refund(refund_id)
            with SessionLocal() as db:
                payment = db.get(Payment, payment_id)
                payment.status = "refunded" if state["status"] == "succeeded" else "refund_failed" if state["status"] == "failed" else "refund_pending"
                db.commit()
            reconciled += 1
        except Exception:
            logger.exception("Stripe refund reconciliation failed", extra={"payment_id": payment_id})
            failed += 1
    return reconciled, failed
