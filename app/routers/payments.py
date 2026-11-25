import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Payment, PaymentStatus, Order
from app.config import settings

router=APIRouter(prefix="/api/payments",tags=["payments"])

@router.get("/verify/{provider}/{reference}")
def verify(provider:str,reference:str,db:Session=Depends(get_db)):
    payment=db.query(Payment).filter(Payment.provider_reference==reference).first()
    if not payment:
        raise HTTPException(404,"Payment reference not found")
    if provider=="paystack":
        if not settings.paystack_secret_key:
            raise HTTPException(503,"Paystack secret key is not configured")
        r=httpx.get("https://api.paystack.co/transaction/verify/"+reference,headers={"Authorization":"Bearer "+settings.paystack_secret_key},timeout=15)
        data=r.json().get("data",{})
        if r.status_code==200 and data.get("status")=="success" and int(data.get("amount",0))==int(payment.amount*100):
            payment.status=PaymentStatus.VERIFIED
            payment.provider_reference=reference
            payment.order.status="confirmed"
            db.commit();return {"verified":True}
    elif provider=="flutterwave":
        if not settings.flutterwave_secret_key:
            raise HTTPException(503,"Flutterwave secret key is not configured")
        r=httpx.get("https://api.flutterwave.com/v3/transactions/"+reference+"/verify",headers={"Authorization":"Bearer "+settings.flutterwave_secret_key},timeout=15)
        data=r.json().get("data",{})
        if r.status_code==200 and data.get("status")=="successful" and float(data.get("amount",0))==float(payment.amount):
            payment.status=PaymentStatus.VERIFIED
            payment.order.status="confirmed"
            db.commit();return {"verified":True}
    payment.status=PaymentStatus.FAILED;db.commit()
    raise HTTPException(400,"Payment could not be verified")
