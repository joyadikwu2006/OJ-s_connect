from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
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
