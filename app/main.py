from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.config import settings
from app.database import Base, engine, get_db, ensure_auth_schema
from app.models import Category, Product, Vendor, VendorStatus, Role
from app.auth import require_page_roles

# Importing routers registers the existing API features.
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.marketplace import router as marketplace_router
from app.routers.payments import router as payments_router


@asynccontextmanager
async def lifespan(application: FastAPI):
    if settings.environment.lower() != "production":
        Base.metadata.create_all(bind=engine)
    else:
        # Production schema changes are applied by Alembic before the server
        # starts; fail fast if the configured database cannot be reached.
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    # Best-effort guard for environments without migrations.
    ensure_auth_schema()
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


def _shop_response(request: Request, db: Session, q: str | None = None,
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


@app.get("/products")
def product_listing(request: Request, db: Session = Depends(get_db), q: str | None = None,
                    category_id: int | None = None, vendor_id: int | None = None):
    return _shop_response(request, db, q, category_id, vendor_id)


@app.get("/stores")
def store_listing(request: Request, db: Session = Depends(get_db)):
    vendors = (
        db.query(Vendor)
        .filter(Vendor.status == VendorStatus.APPROVED)
        .order_by(Vendor.rating.desc(), Vendor.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(request=request, name="store_listing.html", context={"vendors": vendors})


@app.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="auth.html", context={"auth_mode": "login"})


@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(request=request, name="auth.html", context={"auth_mode": "register"})


@app.get("/cart")
def cart_page(request: Request):
    return templates.TemplateResponse(request=request, name="cart.html")


@app.get("/checkout")
def checkout_page(request: Request):
    return RedirectResponse(url="/cart", status_code=303)


@app.get("/account")
def account_page(request: Request):
    return templates.TemplateResponse(request=request, name="account.html")


@app.get("/vendor")
def vendor_dashboard(request: Request, vendor=Depends(require_page_roles(Role.VENDOR))):
    return templates.TemplateResponse(request=request, name="vendor_dashboard.html",
                                     context={"has_vendor_store": vendor.vendor is not None})


@app.get("/shop")
def shop_page(request: Request, db: Session = Depends(get_db), q: str | None = None,
              category_id: int | None = None, vendor_id: int | None = None):
    return _shop_response(request, db, q, category_id, vendor_id)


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


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "ok"}


@app.get("/admin")
def admin_dashboard(request: Request, admin=Depends(require_page_roles(Role.ADMIN))):
    return templates.TemplateResponse(request=request, name="admin_dashboard.html")


@app.get("/admin/products")
def admin_product_listing(admin=Depends(require_page_roles(Role.ADMIN))):
    return RedirectResponse(url="/admin#products", status_code=303)


@app.get("/admin/stores")
def admin_store_listing(admin=Depends(require_page_roles(Role.ADMIN))):
    return RedirectResponse(url="/admin#vendors", status_code=303)


@app.get("/admin/categories")
def admin_category_listing(admin=Depends(require_page_roles(Role.ADMIN))):
    return RedirectResponse(url="/admin#categories", status_code=303)


@app.get("/admin/vendors")
def admin_vendor_listing(admin=Depends(require_page_roles(Role.ADMIN))):
    return RedirectResponse(url="/admin#vendors", status_code=303)
