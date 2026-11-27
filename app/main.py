from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, engine, get_db
from app.models import Category, Product, Vendor, VendorStatus

# Importing routers registers the existing API features.
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.marketplace import router as marketplace_router
from app.routers.payments import router as payments_router


@asynccontextmanager
async def lifespan(application: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

allowed_origins = [
    origin.strip()
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

app.include_router(auth_router)
app.include_router(marketplace_router)
app.include_router(payments_router)
app.include_router(admin_router)


@app.get("/")
def homepage(request: Request, db: Session = Depends(get_db)):
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .order_by(Category.name.asc())
        .limit(8)
        .all()
    )
    vendors = (
        db.query(Vendor)
        .filter(Vendor.status == VendorStatus.APPROVED)
        .order_by(Vendor.rating.desc(), Vendor.created_at.desc())
        .limit(6)
        .all()
    )
    products = (
        db.query(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .filter(
            Product.is_active.is_(True),
            Vendor.status == VendorStatus.APPROVED,
            Product.stock_quantity > 0,
        )
        .order_by(Product.created_at.desc())
        .limit(8)
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "categories": categories,
            "vendors": vendors,
            "products": products,
        },
    )


@app.get("/products")
def product_listing(request: Request, db: Session = Depends(get_db)):
    products = (
        db.query(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .filter(
            Product.is_active.is_(True),
            Vendor.status == VendorStatus.APPROVED,
            Product.stock_quantity > 0,
        )
        .order_by(Product.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="product_listing.html",
        context={"products": products},
    )


@app.get("/stores")
def store_listing(request: Request, db: Session = Depends(get_db)):
    vendors = (
        db.query(Vendor)
        .filter(Vendor.status == VendorStatus.APPROVED)
        .order_by(Vendor.rating.desc(), Vendor.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="store_listing.html",
        context={"vendors": vendors},
    )


@app.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")


@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(request=request, name="register.html")


@app.get("/cart")
def cart_page(request: Request):
    return templates.TemplateResponse(request=request, name="cart.html")


@app.get("/checkout")
def checkout_page(request: Request):
    return templates.TemplateResponse(request=request, name="checkout.html")


@app.get("/account")
def account_page(request: Request):
    return templates.TemplateResponse(request=request, name="account.html")


@app.get("/shop")
def shop_page(request: Request, db: Session = Depends(get_db), q: str | None = None,
              category_id: int | None = None, vendor_id: int | None = None):
    query = db.query(Product).join(Vendor, Product.vendor_id == Vendor.id).filter(
        Product.is_active.is_(True), Vendor.status == VendorStatus.APPROVED
    )
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if vendor_id:
        query = query.filter(Product.vendor_id == vendor_id)
    return templates.TemplateResponse(request=request, name="shop.html", context={
        "products": query.order_by(Product.created_at.desc()).all(),
        "categories": db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name).all(),
        "vendors": db.query(Vendor).filter(Vendor.status == VendorStatus.APPROVED).order_by(Vendor.rating.desc()).all(),
        "q": q or "", "selected_category": category_id, "selected_vendor": vendor_id,
    })


@app.get("/products/{product_id}")
def product_page(product_id: int, request: Request, db: Session = Depends(get_db)):
    product = db.query(Product).join(Vendor, Product.vendor_id == Vendor.id).filter(
        Product.id == product_id, Product.is_active.is_(True), Vendor.status == VendorStatus.APPROVED
    ).first()
    if not product:
        raise HTTPException(404, "Product not found")
    related = db.query(Product).filter(Product.category_id == product.category_id,
                                       Product.id != product.id,
                                       Product.is_active.is_(True)).limit(4).all()
    return templates.TemplateResponse(request=request, name="product.html", context={"product": product, "related": related})


@app.get("/store/{slug}")
def store_page(slug: str, request: Request, db: Session = Depends(get_db), q: str | None = None):
    vendor = db.query(Vendor).filter(Vendor.slug == slug, Vendor.status == VendorStatus.APPROVED).first()
    if not vendor:
        raise HTTPException(404, "Store not found")
    query = db.query(Product).filter(Product.vendor_id == vendor.id, Product.is_active.is_(True))
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    return templates.TemplateResponse(request=request, name="store.html", context={
        "vendor": vendor, "products": query.order_by(Product.created_at.desc()).all(), "q": q or ""
    })


@app.get("/auth")
def auth_page(request: Request):
    return templates.TemplateResponse(request=request, name="auth.html")


@app.get("/cart")
def cart_page(request: Request):
    return templates.TemplateResponse(request=request, name="cart.html")


@app.get("/account")
def account_page(request: Request):
    return templates.TemplateResponse(request=request, name="account.html")


@app.get("/admin")
def admin_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="admin_dashboard.html")


@app.get("/admin/products")
def admin_product_listing(request: Request, db: Session = Depends(get_db)):
    products = (
        db.query(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .filter(Product.is_active.is_(True))
        .order_by(Product.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_product_listing.html",
        context={"products": products},
    )


@app.get("/admin/stores")
def admin_store_listing(request: Request, db: Session = Depends(get_db)):
    vendors = (
        db.query(Vendor)
        .filter(Vendor.status == VendorStatus.APPROVED)
        .order_by(Vendor.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_store_listing.html",
        context={"vendors": vendors},
    )


@app.get("/admin/categories")
def admin_category_listing(request: Request, db: Session = Depends(get_db)):
    categories = (
        db.query(Category)
        .order_by(Category.name.asc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_category_listing.html",
        context={"categories": categories},
    )


@app.get("/admin/vendors")
def admin_vendor_listing(request: Request, db: Session = Depends(get_db)):
    vendors = (
        db.query(Vendor)
        .order_by(Vendor.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_vendor_listing.html",
        context={"vendors": vendors},
    )
