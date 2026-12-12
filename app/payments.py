"""Stripe Checkout and webhook primitives; all secrets stay server-side."""
import os
import stripe


def _stripe_key() -> str:
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("STRIPE_SECRET_KEY is not configured")
    stripe.api_key = key
    return key


def create_checkout_session(*, booking_id: int, event_name: str, tickets: int,
                            amount_cents: int, currency: str, customer_email: str,
                            success_url: str, cancel_url: str, expires_at: int,
                            idempotency_key: str) -> dict:
    _stripe_key()
    session = stripe.checkout.Session.create(
        mode="payment",
        payment_method_types=["card"],
        customer_email=customer_email,
        line_items=[{"quantity": tickets, "price_data": {
            "currency": currency,
            "unit_amount": amount_cents // tickets,
            "product_data": {"name": event_name, "description": f"{tickets} event ticket(s)"},
        }}],
        metadata={"booking_id": str(booking_id)},
        payment_intent_data={"metadata": {"booking_id": str(booking_id)}},
        success_url=success_url,
        cancel_url=cancel_url,
        expires_at=expires_at,
        idempotency_key=idempotency_key,
    )
    return {"id": session.id, "url": session.url,
            "payment_intent": session.payment_intent, "expires_at": session.expires_at}


def verify_stripe_event(payload: bytes, signature: str):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not secret:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET is not configured")
    return stripe.Webhook.construct_event(payload, signature, secret)


def create_stripe_refund(*, payment_intent: str, booking_id: int, idempotency_key: str) -> dict:
    _stripe_key()
    refund = stripe.Refund.create(
        payment_intent=payment_intent,
        reason="requested_by_customer",
        metadata={"booking_id": str(booking_id)},
        idempotency_key=idempotency_key,
    )
    return {"id": refund.id, "status": refund.status}


def retrieve_checkout_session(session_id: str) -> dict:
    _stripe_key()
    session = stripe.checkout.Session.retrieve(session_id)
    return {"id": session.id, "payment_status": session.payment_status,
            "status": session.status, "payment_intent": session.payment_intent,
            "amount_total": session.amount_total, "currency": session.currency,
            "metadata": dict(session.metadata or {})}


def retrieve_refund(refund_id: str) -> dict:
    _stripe_key()
    refund = stripe.Refund.retrieve(refund_id)
    return {"id": refund.id, "status": refund.status}
