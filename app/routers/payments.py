import httpx
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Payment, PaymentStatus, OrderStatus, Role, VendorFulfillment
from app.config import settings
from app.auth import get_current_user
from urllib.parse import quote
from fastapi.responses import RedirectResponse

router=APIRouter(prefix="/api/payments",tags=["payments"])


@router.get("/methods")
def payment_methods():
    methods = []
    if settings.paystack_secret_key:
        methods.append("paystack")
    if settings.flutterwave_secret_key:
        methods.append("flutterwave")
    return {"methods": methods}


def _restore_stock(payment:Payment, db:Session):
    if payment.status == PaymentStatus.FAILED:
        return
    if payment.status != PaymentStatus.VERIFIED:
        if payment.order.status != OrderStatus.CANCELLED:
            for item in payment.order.items:
                item.product.stock_quantity += item.quantity
        payment.order.status = OrderStatus.CANCELLED
        for fulfillment in payment.order.fulfillments:
            fulfillment.status = OrderStatus.CANCELLED


def _object(value):
    return value if isinstance(value, dict) else None


def _decimal(value):
    if isinstance(value, bool) or value is None:
        raise InvalidOperation
    if isinstance(value, (int, float, str)):
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise InvalidOperation
    raise InvalidOperation


def _verify_payment(provider:str, reference:str, transaction_id:str|None, db:Session, user=None):
    if provider not in ("paystack","flutterwave"):
        raise HTTPException(404,"Payment provider not found")

    payment=db.query(Payment).join(Payment.order).with_for_update().filter(
        Payment.provider==provider,
        Payment.provider_reference==reference,
    ).first()
    if not payment:
        raise HTTPException(404,"Payment reference not found")
    if user is not None and user.role != Role.ADMIN and payment.order.customer_id != user.id:
        raise HTTPException(403,"This payment does not belong to you")
    if payment.status == PaymentStatus.VERIFIED:
        return {"verified":True}
    if payment.status == PaymentStatus.FAILED:
        raise HTTPException(400,"Payment is in a terminal failed state")

    if provider=="paystack":
        if not settings.paystack_secret_key:
            raise HTTPException(503,"Paystack secret key is not configured")
    elif not settings.flutterwave_secret_key:
        raise HTTPException(503,"Flutterwave secret key is not configured")

    if provider=="flutterwave" and (not transaction_id or not transaction_id.isdigit()):
        raise HTTPException(400,"A valid Flutterwave transaction ID is required")

    try:
        if provider=="paystack":
            response=httpx.get(
                "https://api.paystack.co/transaction/verify/"+quote(reference, safe=""),
                headers={"Authorization":"Bearer "+settings.paystack_secret_key},
                timeout=15,
            )
        else:
            response=httpx.get(
                "https://api.flutterwave.com/v3/transactions/"+transaction_id+"/verify",
                headers={"Authorization":"Bearer "+settings.flutterwave_secret_key},
                timeout=15,
            )

        try:
            body=response.json()
        except (ValueError, TypeError):
            raise HTTPException(502,"Provider returned malformed JSON")

        body=_object(body)
        if body is None:
            raise HTTPException(502,"Unexpected provider response structure")
        data=_object(body.get("data"))
        if data is None:
            raise HTTPException(502,"Provider response missing transaction data")

        if provider=="paystack":
            provider_status=data.get("status")
            currency=data.get("currency")
            returned_reference=data.get("reference")
            try:
                returned_amount=_decimal(data.get("amount"))/Decimal("100")
            except InvalidOperation:
                raise HTTPException(502,"Provider returned an invalid amount")

            associated=(
                isinstance(returned_reference,str)
                and returned_reference==reference
                and isinstance(currency,str)
                and currency=="NGN"
                and returned_amount==Decimal(str(payment.amount))
            )
            if not associated:
                raise HTTPException(400,"Payment verification fields do not match")

            if response.status_code==200 and provider_status=="success":
                payment.status=PaymentStatus.VERIFIED
                payment.verified_at=datetime.utcnow()
                if payment.order.status==OrderStatus.PENDING:
                    payment.order.status=OrderStatus.CONFIRMED
                for fulfillment in payment.order.fulfillments:
                    fulfillment.status=OrderStatus.CONFIRMED
                db.commit()
                return {"verified":True}

            if response.status_code==200 and provider_status in ("failed","abandoned"):
                _restore_stock(payment,db)
                payment.status=PaymentStatus.FAILED
                db.commit()
                raise HTTPException(400,"Payment was definitively failed by Paystack")

            raise HTTPException(400,"Paystack transaction is not confirmed")

        provider_status=data.get("status")
        currency=data.get("currency")
        returned_tx_ref=data.get("tx_ref")
        returned_id=data.get("id")
        try:
            returned_amount=_decimal(data.get("amount"))
        except InvalidOperation:
            raise HTTPException(502,"Provider returned an invalid amount")

        try:
            returned_id=int(returned_id) if returned_id is not None else None
            requested_id=int(transaction_id)
        except (TypeError,ValueError):
            returned_id=None
            requested_id=None

        associated=(
            isinstance(returned_tx_ref,str)
            and returned_tx_ref==reference
            and returned_id is not None
            and returned_id==requested_id
            and isinstance(currency,str)
            and currency=="NGN"
            and returned_amount==Decimal(str(payment.amount))
        )
        if not associated:
            raise HTTPException(400,"Payment verification fields do not match")

        if response.status_code==200 and provider_status=="successful":
            payment.status=PaymentStatus.VERIFIED
            payment.verified_at=datetime.utcnow()
            if payment.order.status==OrderStatus.PENDING:
                payment.order.status=OrderStatus.CONFIRMED
            for fulfillment in payment.order.fulfillments:
                fulfillment.status=OrderStatus.CONFIRMED
            db.commit()
            return {"verified":True}

        if response.status_code==200 and provider_status in ("failed","cancelled","unsuccessful"):
            _restore_stock(payment,db)
            payment.status=PaymentStatus.FAILED
            db.commit()
            raise HTTPException(400,"Payment was definitively failed by Flutterwave")

        raise HTTPException(400,"Flutterwave transaction is not confirmed")

    except httpx.TimeoutException:
        raise HTTPException(502,"Payment provider timed out")
    except httpx.HTTPError:
        raise HTTPException(502,"Payment provider unavailable")


@router.get("/verify/{provider}/{reference}")
def verify(provider:str, reference:str, transaction_id:str|None=None,
           db:Session=Depends(get_db), user=Depends(get_current_user)):
    return _verify_payment(provider, reference, transaction_id, db, user)


@router.get("/return/{provider}/{reference}")
def payment_return(provider:str, reference:str, transaction_id:str|None=None,
                   tx_ref:str|None=None, db:Session=Depends(get_db)):
    # Providers redirect a browser without the customer's bearer token. Verify
    # the provider's signed server response before showing a result to the user.
    if tx_ref is not None and tx_ref != reference:
        return RedirectResponse("/account?payment=failed", status_code=303)
    try:
        _verify_payment(provider, reference, transaction_id, db)
    except HTTPException:
        return RedirectResponse("/account?payment=failed", status_code=303)
    return RedirectResponse("/account?payment=verified", status_code=303)
