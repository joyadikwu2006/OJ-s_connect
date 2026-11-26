from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Vendor, VendorStatus, Product, Order, Category, Role
from app.auth import require_roles

router=APIRouter(prefix="/api/admin",tags=["admin"])

@router.get("/stats")
def stats(db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))):
    return {"users":db.query(User).count(),"vendors":db.query(Vendor).count(),"pending_vendors":db.query(Vendor).filter(Vendor.status==VendorStatus.PENDING).count(),"products":db.query(Product).count(),"orders":db.query(Order).count(),"revenue":float(sum((o.total for o in db.query(Order).all()),0))}

@router.get("/users")
def users(db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))):
    return [{"id":u.id,"full_name":u.full_name,"email":u.email,"role":u.role.value,"is_active":u.is_active} for u in db.query(User).all()]

@router.patch("/users/{user_id}/active")
def deactivate_user(user_id:int,is_active:bool,db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))):
    u=db.get(User,user_id)
    if not u: raise HTTPException(404,"User not found")
    if u.id == admin.id:
        raise HTTPException(400,"Administrators cannot deactivate themselves")
    u.is_active=is_active;db.commit();return {"id":u.id,"is_active":u.is_active}

@router.get("/vendors")
def vendors(db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))): return db.query(Vendor).all()

@router.patch("/vendors/{vendor_id}/status")
def vendor_status(vendor_id:int,status:VendorStatus,db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))):
    v=db.get(Vendor,vendor_id)
    if not v: raise HTTPException(404,"Vendor not found")
    v.status=status;db.commit();return {"id":v.id,"status":v.status.value}

@router.get("/orders")
def all_orders(db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))): return db.query(Order).order_by(Order.created_at.desc()).all()

@router.delete("/categories/{category_id}")
def delete_category(category_id:int,db:Session=Depends(get_db),admin=Depends(require_roles(Role.ADMIN))):
    c=db.get(Category,category_id)
    if not c: raise HTTPException(404,"Category not found")
    db.delete(c);db.commit();return {"deleted":True}
