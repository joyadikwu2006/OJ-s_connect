"""Release stock held by payment attempts that have been abandoned too long."""
import argparse
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models import OrderStatus, Payment, PaymentStatus


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--older-than-minutes", type=int, default=60)
    args = parser.parse_args()
    if args.older_than_minutes < 1:
        parser.error("--older-than-minutes must be positive")
    cutoff = datetime.utcnow() - timedelta(minutes=args.older_than_minutes)
    expired = 0
    with SessionLocal() as db:
        payments = (
            db.query(Payment)
            .join(Payment.order)
            .filter(
                Payment.status.in_((PaymentStatus.INITIATED, PaymentStatus.PENDING)),
                Payment.created_at < cutoff,
                Payment.order.has(status=OrderStatus.PENDING),
            )
            .with_for_update(skip_locked=True)
            .all()
        )
        for payment in payments:
            order = payment.order
            # Recheck after acquiring the payment row lock so verification and
            # cleanup cannot both release the same stock reservation.
            if payment.status not in (PaymentStatus.INITIATED, PaymentStatus.PENDING) or order.status != OrderStatus.PENDING:
                continue
            for item in order.items:
                item.product.stock_quantity += item.quantity
            order.status = OrderStatus.CANCELLED
            for fulfillment in order.fulfillments:
                fulfillment.status = OrderStatus.CANCELLED
            payment.status = PaymentStatus.FAILED
            expired += 1
        db.commit()
    print(f"Expired {expired} pending payment(s)")


if __name__ == "__main__":
    main()
