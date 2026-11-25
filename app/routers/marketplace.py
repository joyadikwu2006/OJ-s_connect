from decimal import Decimal
from slugify import slugify
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Category, Vendor, Product, ProductImage, Cart, CartItem, Address, Order, OrderItem, Review, Payment, VendorStatus, Role, OrderStatus, PaymentStatus
from app.schemas import *
from app.auth import get_current_user, require_roles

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
def vendors(db:Session=Depends(get_db), status:VendorStatus|None=None):
    q=db.query(Vendor)
    if status: q=q.filter(Vendor.status==status)
    return q.all()

@router.get("/vendors/{slug}", response_model=VendorOut)
def vendor(slug:str,db:Session=Depends(get_db)):
    v=db.query(Vendor).filter(Vendor.slug==slug).first()
    if not v: raise HTTPException(404,"Store not found")
    return v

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
    query=db.query(Product).filter(Product.is_active==True)
    if q: query=query.filter(or_(Product.name.ilike(f"%{q}%"),Product.description.ilike(f"%{q}%")))
    if category_id: query=query.filter(Product.category_id==category_id)
    if vendor_id: query=query.filter(Product.vendor_id==vendor_id)
    return query.order_by(Product.created_at.desc()).all()

@router.get("/products/{product_id}", response_model=ProductOut)
def product(product_id:int,db:Session=Depends(get_db)):
    p=db.get(Product,product_id)
    if not p or not p.is_active: raise HTTPException(404,"Product not found")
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
    for k,val in payload.model_dump().items(): setattr(p,k,val)
    p.slug=slugify(payload.name);db.commit();db.refresh(p);return p

@router.delete("/products/{product_id}")
def delete_product(product_id:int,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    p=db.get(Product,product_id)
    if not p: raise HTTPException(404,"Product not found")
    if not user.vendor or p.vendor_id!=user.vendor.id: raise HTTPException(403,"This product belongs to another store")
    db.delete(p);db.commit();return {"deleted":True}

@router.get("/cart")
def cart(db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    c=_cart_for(user.id,db)
    return {"items":[{"id":i.id,"quantity":i.quantity,"product":i.product} for i in c.items]}

@router.post("/cart/items")
def add_cart(payload:CartItemCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    p=db.get(Product,payload.product_id)
    if not p or not p.is_active: raise HTTPException(404,"Product not found")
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
    for item in cart.items:
        if not item.product.is_active: raise HTTPException(400,f"{item.product.name} is unavailable")
        if item.quantity>item.product.stock_quantity: raise HTTPException(400,f"{item.product.name} has insufficient stock")
        subtotal+=Decimal(str(item.product.price))*item.quantity
    import uuid
    order=Order(order_number="MH-"+uuid.uuid4().hex[:10].upper(),customer_id=user.id,address_id=address.id,status=OrderStatus.PENDING,subtotal=subtotal,delivery_fee=Decimal("0"),total=subtotal,payment_method=payload.payment_method)
    db.add(order);db.flush()
    for item in cart.items:
        line=Decimal(str(item.product.price))*item.quantity
        db.add(OrderItem(order_id=order.id,vendor_id=item.product.vendor_id,product_id=item.product_id,quantity=item.quantity,unit_price=item.product.price,line_total=line))
        item.product.stock_quantity-=item.quantity
    db.delete(cart);db.commit();db.refresh(order)
    db.add(Payment(order_id=order.id,provider=payload.payment_method,amount=order.total,status=PaymentStatus.INITIATED));db.commit()
    return order

@router.get("/orders", response_model=list[OrderOut])
def customer_orders(db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))): return db.query(Order).filter(Order.customer_id==user.id).order_by(Order.created_at.desc()).all()

@router.get("/vendor/orders", response_model=list[OrderOut])
def vendor_orders(db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR))):
    if not user.vendor: return []
    ids=[row[0] for row in db.query(OrderItem.order_id).filter(OrderItem.vendor_id==user.vendor.id).distinct().all()]
    return db.query(Order).filter(Order.id.in_(ids)).order_by(Order.created_at.desc()).all()

@router.patch("/orders/{order_id}/status", response_model=OrderOut)
def vendor_status(order_id:int,payload:StatusUpdate,db:Session=Depends(get_db),user=Depends(require_roles(Role.VENDOR,Role.ADMIN))):
    order=db.get(Order,order_id)
    if not order: raise HTTPException(404,"Order not found")
    if user.role==Role.VENDOR:
        if not user.vendor or not db.query(OrderItem).filter(OrderItem.order_id==order.id,OrderItem.vendor_id==user.vendor.id).first(): raise HTTPException(403,"This order is not assigned to your store")
    order.status=payload.status;db.commit();db.refresh(order);return order

@router.post("/products/{product_id}/reviews", response_model=ReviewOut)
def review(product_id:int,payload:ReviewCreate,db:Session=Depends(get_db),user=Depends(require_roles(Role.CUSTOMER))):
    purchased=db.query(OrderItem).join(Order).filter(OrderItem.product_id==product_id,Order.customer_id==user.id,Order.status==OrderStatus.DELIVERED).first()
    if not purchased: raise HTTPException(403,"You can review only purchased and delivered products")
    existing=db.query(Review).filter(Review.user_id==user.id,Review.product_id==product_id).first()
    if existing: raise HTTPException(409,"You have already reviewed this product")
    r=Review(user_id=user.id,product_id=product_id,**payload.model_dump());db.add(r);db.commit();db.refresh(r)
    product=db.get(Product,product_id);reviews=db.query(Review).filter(Review.product_id==product_id).all();product.rating=sum(x.rating for x in reviews)/len(reviews);db.commit();return r
