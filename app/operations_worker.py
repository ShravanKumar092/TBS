"""Run queued email, checkout expiry, and provider reconciliation jobs."""
import logging
import time

from .booking_expiry_worker import expire_pending_bookings
from .notification_worker import send_batch
from .payment_reconciliation_worker import reconcile_payments

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("encore.operations")


def run_once():
    sent, failed_notifications = send_batch()
    expired = expire_pending_bookings()
    reconciled, failed_payments = reconcile_payments()
    logger.info("operations cycle", extra={"emails_sent": sent, "email_failures": failed_notifications,
                                           "reservations_expired": expired, "payments_reconciled": reconciled,
                                           "payment_failures": failed_payments})


if __name__ == "__main__":
    while True:
        try:
            run_once()
        except Exception:
            logger.exception("operations cycle failed")
        time.sleep(60)
