from decimal import Decimal
from slugify import slugify
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Category, Vendor, Product, ProductImage, Cart, CartItem, Address, Order, OrderItem, Review, Payment, VendorStatus, Role, OrderStatus, PaymentStatus, VendorFulfillment
from app.schemas import *
from app.auth import get_current_user, require_roles
import httpx
import uuid
from app.config import settings
from pathlib import Path
from app.models import VendorReview, Report

router = APIRouter(prefix="/api", tags=["marketplace"])

def _cart_for(user_id:int, db:Session):
    cart=db.query(Cart).filter(Cart.user_id==user_id).first()
    if not cart:
        cart=Cart(user_id=user_id); db.add(cart); db.commit(); db.refresh(cart)
    return cart

@router.get("/categories", response_model=list[CategoryOut])
def categories(db:Session=Depends(get_db)): return db.query(Category).filter(Category.is_active==True).all()

@router.post("/categories", response_model=CategoryOut)
def create_category(name:str, db:Session=Depends(get_db), admin=Depends(require_roles(Role.ADMIN))):
    cat=Category(name=name.strip(),slug=slugify(name)); db.add(cat); db.commit(); db.refresh(cat); return cat

@router.get("/vendors", response_model=list[VendorOut])
def vendors(db:Session=Depends(get_db)):
    return db.query(Vendor).filter(Vendor.status==VendorStatus.APPROVED).all()

@router.get("/vendors/{slug}", response_model=VendorOut)
def vendor(slug:str,db:Session=Depends(get_db)):
    v=db.query(Vendor).filter(Vendor.slug==slug, Vendor.status==VendorStatus.APPROVED).first()
    if not v: raise HTTPException(404,"Store not found")
    return v

@router.get("/vendors/me", response_model=VendorOut)
def my_vendor(db:Session=Depends(get_db), user=Depends(require_roles(Role.VENDOR))):
    vendor = db.query(Vendor).filter(Vendor.owner_id == user.id).first()
    if not vendor:
        raise HTTPException(404, "Store not created")
    return vendor

@router.post("/vendors", response_model=VendorOut)
def register_vendor(payload:VendorCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    if user.vendor: raise HTTPException(409,"You already have a store")
    slug=slugify(payload.slug)
    if db.query(Vendor).filter(Vendor.slug==slug).first(): raise HTTPException(409,"Store URL is already in use")
    v=Vendor(owner_id=user.id,slug=slug,**payload.model_dump(exclude={"slug"})); db.add(v);db.commit();db.refresh(v);return v

@router.put("/vendors/me", response_model=VendorOut)
def update_vendor(payload:VendorCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    v=user.vendor
    if not v: raise HTTPException(404,"Store not created")
    new_slug=slugify(payload.slug)
    if new_slug!=v.slug and db.query(Vendor).filter(Vendor.slug==new_slug).first(): raise HTTPException(409,"Store URL is already in use")
    for k,val in payload.model_dump(exclude={"slug"}).items(): setattr(v,k,val)
    v.slug=new_slug;db.commit();db.refresh(v);return v

@router.get("/products", response_model=list[ProductOut])
def products(q:str|None=None,category_id:int|None=None,vendor_id:int|None=None,db:Session=Depends(get_db)):
    query=db.query(Product).join(Vendor, Product.vendor_id==Vendor.id).filter(Product.is_active==True, Vendor.status==VendorStatus.APPROVED)
    if q: query=query.filter(or_(Product.name.ilike(f"%{q}%"),Product.description.ilike(f"%{q}%")))
    if category_id: query=query.filter(Product.category_id==category_id)
    if vendor_id: query=query.filter(Product.vendor_id==vendor_id)
    return query.order_by(Product.created_at.desc()).all()

@router.get("/products/{product_id}", response_model=ProductOut)
def product(product_id:int,db:Session=Depends(get_db)):
    p=db.query(Product).join(Vendor, Product.vendor_id==Vendor.id).filter(Product.id==product_id,Product.is_active==True,Vendor.status==VendorStatus.APPROVED).first()
    if not p: raise HTTPException(404,"Product not found")
    return p

@router.post("/products", response_model=ProductOut)
def add_product(payload:ProductCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    if not user.vendor: raise HTTPException(400,"Create a store first")
    if user.vendor.status!=VendorStatus.APPROVED: raise HTTPException(403,"Store must be approved before adding products")
    if not db.get(Category,payload.category_id): raise HTTPException(404,"Category not found")
    p=Product(vendor_id=user.vendor.id,slug=slugify(payload.name),**payload.model_dump());db.add(p);db.commit();db.refresh(p);return p

@router.put("/products/{product_id}", response_model=ProductOut)
def edit_product(product_id:int,payload:ProductCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    p=db.get(Product,product_id)
    if not p: raise HTTPException(404,"Product not found")
    if not user.vendor or p.vendor_id!=user.vendor.id: raise HTTPException(403,"This product belongs to another store")
    if user.vendor.status!=VendorStatus.APPROVED: raise HTTPException(403,"Store must be approved before editing products")
    for k,val in payload.model_dump().items(): setattr(p,k,val)
    p.slug=slugify(payload.name);db.commit();db.refresh(p);return p

@router.delete("/products/{product_id}")
def delete_product(product_id:int,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    p=db.get(Product,product_id)
    if not p: raise HTTPException(404,"Product not found")
    if not user.vendor or p.vendor_id!=user.vendor.id: raise HTTPException(403,"This product belongs to another store")
    if user.vendor.status!=VendorStatus.APPROVED: raise HTTPException(403,"Store must be approved before deactivating products")
    p.is_active=False;db.commit();db.refresh(p);return {"deleted":True}

@router.get("/cart")
def cart(db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    c=_cart_for(user.id,db)
    return {"items":[{"id":i.id,"quantity":i.quantity,"product":i.product} for i in c.items]}

@router.post("/cart/items")
def add_cart(payload:CartItemCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    p=db.get(Product,payload.product_id)
    if not p or not p.is_active:
        raise HTTPException(404,"Product not found")
    if p.vendor.status != VendorStatus.APPROVED:
        raise HTTPException(400,"Product is unavailable")
    if payload.quantity>p.stock_quantity: raise HTTPException(400,"Requested quantity exceeds available stock")
    c=_cart_for(user.id,db); item=next((x for x in c.items if x.product_id==p.id),None)
    if item:
        item.quantity=min(p.stock_quantity,item.quantity+payload.quantity)
    else:
        item=CartItem(cart_id=c.id,product_id=p.id,quantity=payload.quantity);db.add(item)
    db.commit();return {"ok":True}

@router.put("/cart/items/{item_id}")
def update_cart(item_id:int,quantity:int=Query(ge=0),db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    c=_cart_for(user.id,db);item=db.get(CartItem,item_id)
    if not item or item.cart_id!=c.id: raise HTTPException(404,"Cart item not found")
    if quantity==0: db.delete(item)
    elif quantity>item.product.stock_quantity: raise HTTPException(400,"Requested quantity exceeds available stock")
    else:item.quantity=quantity
    db.commit();return {"ok":True}

@router.get("/addresses", response_model=list[AddressOut])
def addresses(db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))): return db.query(Address).filter(Address.user_id==user.id).all()

@router.post("/addresses", response_model=AddressOut)
def add_address(payload:AddressCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    if payload.is_default: db.query(Address).filter(Address.user_id==user.id).update({"is_default":False})
    a=Address(user_id=user.id,**payload.model_dump());db.add(a);db.commit();db.refresh(a);return a

@router.post("/checkout", response_model=OrderOut)
def checkout(payload:CheckoutCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    cart=_cart_for(user.id,db)
    if not cart.items: raise HTTPException(400,"Cart is empty")
    address=db.get(Address,payload.address_id)
    if not address or address.user_id!=user.id: raise HTTPException(404,"Address not found")

    subtotal=Decimal("0")
    locked_items=[]
    for item in cart.items:
        product=db.query(Product).with_for_update().filter(Product.id==item.product_id).first()
        if not product or not product.is_active:
            db.rollback(); raise HTTPException(400,f"A product is unavailable")
        if product.vendor.status != VendorStatus.APPROVED:
            db.rollback(); raise HTTPException(400,f"{product.name} is unavailable")
        if item.quantity>product.stock_quantity:
            db.rollback(); raise HTTPException(400,f"{product.name} has insufficient stock")
        subtotal+=Decimal(str(product.price))*item.quantity
        locked_items.append((item,product))

    delivery_fee = Decimal(str(settings.delivery_fee))
    total = subtotal + delivery_fee
    order = Order(
        order_number="MH-" + uuid.uuid4().hex[:10].upper(),
        customer_id=user.id,
        address_id=address.id,
        status=OrderStatus.PENDING,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        payment_method=payload.payment_method,
    )
    db.add(order)
    db.flush()

    for item,product in locked_items:
        line=Decimal(str(product.price))*item.quantity
        db.add(OrderItem(order_id=order.id,vendor_id=product.vendor_id,product_id=product.id,quantity=item.quantity,unit_price=product.price,line_total=line))
        product.stock_quantity-=item.quantity
    for vendor_id in {product.vendor_id for _, product in locked_items}:
        db.add(VendorFulfillment(order_id=order.id, vendor_id=vendor_id))

    # Use a full UUID for provider references; the former 40-bit suffix was
    # too short to safely identify a payment-return URL.
    reference=order.order_number + "-" + uuid.uuid4().hex
    authorization_url=None
    try:
        if payload.payment_method=="paystack":
            if not settings.paystack_secret_key:
                db.rollback(); raise HTTPException(503,"Paystack secret key is not configured")
            response=httpx.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":"Bearer "+settings.paystack_secret_key},json={"email":(user.email if user.email and not str(user.email).endswith("@noemail.ojconnect.local") else f"order-{reference.lower()}@payments.ojconnect.local"),"amount":int(order.total*100),"reference":reference,"currency":"NGN","callback_url":settings.base_url+"/api/payments/return/paystack/"+reference},timeout=15)
            data=response.json()
            if response.status_code!=200 or not data.get("status"):
                db.rollback(); raise HTTPException(502,"Could not initialize Paystack payment")
            authorization_url=data.get("data",{}).get("authorization_url")
        else:
            if not settings.flutterwave_secret_key:
                db.rollback(); raise HTTPException(503,"Flutterwave secret key is not configured")
            response=httpx.post("https://api.flutterwave.com/v3/payments",headers={"Authorization":"Bearer "+settings.flutterwave_secret_key},json={"tx_ref":reference,"amount":str(order.total),"currency":"NGN","redirect_url":settings.base_url+"/api/payments/return/flutterwave/"+reference,"customer":{"email":(user.email if user.email and not str(user.email).endswith("@noemail.ojconnect.local") else f"order-{reference.lower()}@payments.ojconnect.local"),"name":user.full_name}},timeout=15)
            data=response.json()
            if response.status_code!=200 or data.get("status")!="success":
                db.rollback(); raise HTTPException(502,"Could not initialize Flutterwave payment")
            authorization_url=data.get("data",{}).get("link")
    except httpx.HTTPError:
        db.rollback(); raise HTTPException(502,"Payment provider unavailable")

    if not authorization_url:
        db.rollback(); raise HTTPException(502,"Payment provider did not return an authorization URL")

    payment=Payment(order_id=order.id,provider=payload.payment_method,provider_reference=reference,amount=order.total,status=PaymentStatus.PENDING,authorization_url=authorization_url)
    db.add(payment)
    db.delete(cart)
    db.commit(); db.refresh(order)
    return {
        "id":order.id,"order_number":order.order_number,"status":order.status,"subtotal":order.subtotal,
        "delivery_fee":order.delivery_fee,"total":order.total,"payment_method":order.payment_method,
        "created_at":order.created_at,"items":order.items,"payment_authorization_url":authorization_url
    }

@router.get("/orders", response_model=list[OrderOut])
def customer_orders(db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))): return db.query(Order).filter(Order.customer_id==user.id).order_by(Order.created_at.desc()).all()

@router.get("/vendor/orders")
def vendor_orders(db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    if not user.vendor: return []
    ids=[row[0] for row in db.query(OrderItem.order_id).filter(OrderItem.vendor_id==user.vendor.id).distinct().all()]
    orders=db.query(Order).filter(Order.id.in_(ids)).order_by(Order.created_at.desc()).all()
    result=[]
    for order in orders:
        own_items=[item for item in order.items if item.vendor_id==user.vendor.id]
        fulfillment=db.query(VendorFulfillment).filter_by(order_id=order.id,vendor_id=user.vendor.id).first()
        vendor_total=sum((item.line_total for item in own_items),Decimal("0"))
        result.append({
            "id":order.id,"order_number":order.order_number,"status":order.status,
            "fulfillment_status":fulfillment.status if fulfillment else order.status,
            "total":vendor_total,
            "payment_method":order.payment_method,"created_at":order.created_at,
            "items":[{"product_id":item.product_id,"name":item.product.name,"quantity":item.quantity,
                      "unit_price":item.unit_price,"line_total":item.line_total} for item in own_items]
        })
    return result

@router.patch("/orders/{order_id}/status")
def vendor_status(order_id:int,payload:StatusUpdate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR,Role.ADMIN))):
    order=db.get(Order,order_id)
    if not order: raise HTTPException(404,"Order not found")

    if user.role==Role.VENDOR:
        if not user.vendor or user.vendor.status!=VendorStatus.APPROVED:
            raise HTTPException(403,"Store must be approved before updating orders")
        if not db.query(OrderItem).filter(OrderItem.order_id==order.id,OrderItem.vendor_id==user.vendor.id).first():
            raise HTTPException(403,"This order is not assigned to your store")
        if not db.query(Payment).filter(Payment.order_id==order.id,Payment.status==PaymentStatus.VERIFIED).first():
            raise HTTPException(400,"Order has no verified payment")
        fulfillment=db.query(VendorFulfillment).filter_by(order_id=order.id,vendor_id=user.vendor.id).with_for_update().first()
        if not fulfillment:
            vendor_ids=[row[0] for row in db.query(OrderItem.vendor_id).filter(OrderItem.order_id==order.id).distinct().all()]
            rows={vendor_id:VendorFulfillment(order_id=order.id,vendor_id=vendor_id,status=order.status) for vendor_id in vendor_ids}
            db.add_all(rows.values());db.flush()
            fulfillment=rows[user.vendor.id]
        current_status=fulfillment.status
    else:
        fulfillment=None
        current_status=order.status

    allowed_transitions={
        OrderStatus.CONFIRMED:OrderStatus.PROCESSING,
        OrderStatus.PROCESSING:OrderStatus.SHIPPED,
        OrderStatus.SHIPPED:OrderStatus.DELIVERED,
    }
    if allowed_transitions.get(current_status)!=payload.status:
        raise HTTPException(400,"Invalid order status transition")

    if fulfillment:
        fulfillment.status=payload.status
        db.flush()
        statuses=[row[0] for row in db.query(VendorFulfillment.status).filter(VendorFulfillment.order_id==order.id).all()]
        stage={OrderStatus.CONFIRMED:1,OrderStatus.PROCESSING:2,OrderStatus.SHIPPED:3,OrderStatus.DELIVERED:4}
        order.status=min(statuses,key=lambda state:stage.get(state,0))
        own_items=[item for item in order.items if item.vendor_id==user.vendor.id]
        result={"id":order.id,"order_number":order.order_number,"status":order.status,
                "fulfillment_status":fulfillment.status,
                "items":[{"product_id":item.product_id,"name":item.product.name,"quantity":item.quantity,
                          "unit_price":item.unit_price,"line_total":item.line_total} for item in own_items]}
    else:
        order.status=payload.status
        for row in order.fulfillments:
            row.status=payload.status
        result=order
    db.commit();db.refresh(order);return result

@router.post("/products/{product_id}/reviews", response_model=ReviewOut)
def review(product_id:int,payload:ReviewCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    purchased=db.query(OrderItem).join(Order).filter(OrderItem.product_id==product_id,Order.customer_id==user.id,Order.status==OrderStatus.DELIVERED).first()
    if not purchased: raise HTTPException(403,"You can review only purchased and delivered products")
    existing=db.query(Review).filter(Review.user_id==user.id,Review.product_id==product_id).first()
    if existing: raise HTTPException(409,"You have already reviewed this product")
    r=Review(user_id=user.id,product_id=product_id,**payload.model_dump());db.add(r);db.commit();db.refresh(r)
    product=db.get(Product,product_id);reviews=db.query(Review).filter(Review.product_id==product_id).all();product.rating=sum(x.rating for x in reviews)/len(reviews);db.commit();return r

@router.get("/vendors/{slug}/reviews")
def vendor_reviews(slug: str, db: Session = Depends(get_db)):
    vendor = db.query(Vendor).filter(Vendor.slug == slug, Vendor.status == VendorStatus.APPROVED).first()
    if not vendor:
        raise HTTPException(404, "Store not found")
    reviews = db.query(VendorReview).filter(VendorReview.vendor_id == vendor.id).all()
    return {"average": round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else 0.0,
            "count": len(reviews),
            "items": [{"id": r.id, "user_id": r.user_id, "rating": r.rating,
                       "comment": r.comment, "created_at": r.created_at} for r in reviews]}


@router.post("/vendors/{slug}/reviews")
def add_vendor_review(slug: str, payload: VendorReviewCreate,
                      db: Session = Depends(get_db),
                      user=Depends(require_roles(Role.CUSTOMER))):
    vendor = db.query(Vendor).filter(Vendor.slug == slug, Vendor.status == VendorStatus.APPROVED).first()
    if not vendor:
        raise HTTPException(404, "Store not found")
    purchased = db.query(OrderItem).join(Order).filter(
        OrderItem.vendor_id == vendor.id,
        Order.customer_id == user.id,
        Order.status == OrderStatus.DELIVERED,
    ).first()
    if not purchased:
        raise HTTPException(403, "You can review a store only after receiving an order")
    existing = db.query(VendorReview).filter(VendorReview.user_id == user.id,
                                             VendorReview.vendor_id == vendor.id).first()
    if existing:
        raise HTTPException(409, "You have already reviewed this store")
    review = VendorReview(user_id=user.id, vendor_id=vendor.id, **payload.model_dump())
    db.add(review)
    db.flush()
    vendor_reviews = db.query(VendorReview).filter(VendorReview.vendor_id == vendor.id).all()
    vendor.rating = sum(r.rating for r in vendor_reviews) / len(vendor_reviews)
    db.commit()
    db.refresh(review)
    return review


@router.post("/reports")
def create_report(payload: ReportCreate, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    if payload.target_type == "vendor":
        target = db.query(Vendor).filter(Vendor.id == payload.target_id, Vendor.status == VendorStatus.APPROVED).first()
    else:
        target = db.query(Product).join(Vendor, Product.vendor_id == Vendor.id).filter(
            Product.id == payload.target_id,
            Product.is_active.is_(True),
            Vendor.status == VendorStatus.APPROVED,
        ).first()
    if not target:
        raise HTTPException(404, "Reported item not found")
    existing = db.query(Report).filter(
        Report.reporter_id == user.id,
        Report.target_type == payload.target_type,
        Report.target_id == payload.target_id,
        Report.status != "resolved",
    ).first()
    if existing:
        raise HTTPException(409, "You have already reported this item")
    report = Report(reporter_id=user.id, **payload.model_dump())
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "status": report.status.value,
            "created_at": report.created_at}


@router.get("/vendor/dashboard")
def vendor_dashboard(db: Session = Depends(get_db),
                    user=Depends(require_roles(Role.VENDOR))):
    if not user.vendor:
        return {"vendor": None, "products": 0, "active_products": 0,
                "orders": 0, "revenue": 0.0}
    vendor = user.vendor
    order_ids = [row[0] for row in db.query(OrderItem.order_id)
                 .filter(OrderItem.vendor_id == vendor.id).distinct().all()]
    orders = db.query(Order).filter(Order.id.in_(order_ids)).all() if order_ids else []
    revenue = sum((Decimal(str(order.total)) for order in orders
                   if order.status == OrderStatus.DELIVERED), Decimal("0"))
    return {"vendor": {"id": vendor.id, "business_name": vendor.business_name,
                       "status": vendor.status.value, "rating": vendor.rating},
            "products": db.query(Product).filter(Product.vendor_id == vendor.id).count(),
            "active_products": db.query(Product).filter(Product.vendor_id == vendor.id,
                                                         Product.is_active.is_(True)).count(),
            "orders": len(orders), "revenue": float(revenue)}


def _detect_image_type(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "webp"
    return None


@router.post("/products/{product_id}/images")
def upload_product_image(product_id: int, file: UploadFile = File(...),
                         db: Session = Depends(get_db),
                         user=Depends(require_roles(Role.VENDOR))):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    if not user.vendor or product.vendor_id != user.vendor.id:
        raise HTTPException(403, "This product belongs to another store")
    if not file.filename:
        raise HTTPException(400, "A file name is required")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(400, "Only JPG, PNG, and WebP images are allowed")
    content = file.file.read(settings.max_upload_limit * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_limit * 1024 * 1024:
        raise HTTPException(413, "Image exceeds the upload size limit")
    detected = _detect_image_type(content)
    allowed = {".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".webp": "webp"}
    if detected is None or detected != allowed[suffix]:
        raise HTTPException(400, "Uploaded file content does not match the allowed image type")

    upload_dir = Path("app/static/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{detected}"
    (upload_dir / filename).write_bytes(content)
    image = ProductImage(product_id=product.id,
                         image_url=f"/static/uploads/{filename}",
                         is_primary=not bool(product.images))
    db.add(image)
    db.commit()
    db.refresh(image)
    return {"id": image.id, "image_url": image.image_url,
            "is_primary": image.is_primary}
