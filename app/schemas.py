from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional, Literal
from app.models import Role, VendorStatus, OrderStatus

class UserCreate(BaseModel):
    full_name: str = Field(min_length=2,max_length=120)
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    username: Optional[str] = Field(default=None, min_length=3, max_length=50, pattern=r'^[A-Za-z0-9._]+$')
    birthday: Optional[datetime] = None
    password: str = Field(min_length=8,max_length=128)

    @model_validator(mode="after")
    def require_email_or_phone(self):
        if not (self.email or (self.phone and self.phone.strip())):
            raise ValueError("Provide an email address or mobile number.")
        return self

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class Login(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str

    @model_validator(mode="before")
    @classmethod
    def accept_email_alias(cls, data):
        # Backward compat: allow {"email": "...", "password": "..."}
        if isinstance(data, dict) and "identifier" not in data and "email" in data:
            data = {**data, "identifier": data.get("email")}
        return data

class PasswordResetRequestIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)

class PasswordResetRequestOut(BaseModel):
    ok: bool
    message: str
    reset_token: Optional[str] = None
    reset_link: Optional[str] = None
    expires_in_minutes: int = 30

class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: int
    full_name: str
    email: Optional[str] = None
    phone: Optional[str]
    username: Optional[str] = None
    birthday: Optional[datetime] = None
    role: Role
    is_active: bool
    model_config={"from_attributes":True}

    @model_validator(mode="after")
    def hide_synthetic_email(self):
        if self.email and self.email.endswith("@noemail.ojconnect.local"):
            self.email = None
        return self

class AddressCreate(BaseModel):
    label: str="Home"
    recipient_name: str
    phone: str
    line1: str
    city: str
    state: str
    postal_code: Optional[str]=None
    is_default: bool=False

class AddressOut(AddressCreate):
    id: int
    model_config={"from_attributes":True}

class VendorCreate(BaseModel):
    business_name: str
    slug: str
    description: str=""
    logo_url: Optional[str]=None
    banner_url: Optional[str]=None
    location: Optional[str]=None
    phone: Optional[str]=None
    email: Optional[str]=None

class VendorOut(BaseModel):
    id:int
    business_name:str
    slug:str
    description:str
    logo_url:Optional[str]
    banner_url:Optional[str]
    location:Optional[str]
    phone:Optional[str]
    rating:float
    status:VendorStatus
    model_config={"from_attributes":True}

class CategoryOut(BaseModel):
    id:int
    name:str
    slug:str
    model_config={"from_attributes":True}

class ProductCreate(BaseModel):
    category_id:int
    name:str
    description:str=""
    price:Decimal=Field(gt=0)
    stock_quantity:int=Field(ge=0)
    is_active:bool=True

class ProductOut(BaseModel):
    id:int
    name:str
    slug:str
    description:str
    price:Decimal
    stock_quantity:int
    is_active:bool
    rating:float
    category:CategoryOut
    vendor:VendorOut
    images:list[dict]=[]
    model_config={"from_attributes":True}

class CartItemCreate(BaseModel):
    product_id:int
    quantity:int=Field(ge=1)

class CartItemOut(BaseModel):
    id:int
    quantity:int
    product:ProductOut
    model_config={"from_attributes":True}

class CheckoutCreate(BaseModel):
    address_id:int
    payment_method:Literal["paystack","flutterwave"]="paystack"

class OrderItemOut(BaseModel):
    id:int
    vendor_id:int
    product_id:int
    quantity:int
    unit_price:Decimal
    line_total:Decimal
    model_config={"from_attributes":True}

class OrderOut(BaseModel):
    id:int
    order_number:str
    status:OrderStatus
    subtotal:Decimal
    delivery_fee:Decimal
    total:Decimal
    payment_method:str
    created_at:datetime
    items:list[OrderItemOut]=[]
    payment_authorization_url:Optional[str]=None
    model_config={"from_attributes":True}

class StatusUpdate(BaseModel):
    status:OrderStatus

class ReviewCreate(BaseModel):
    rating:int=Field(ge=1,le=5)
    comment:Optional[str]=None

class ReviewOut(BaseModel):
    id:int
    user_id:int
    product_id:int
    rating:int
    comment:Optional[str]
    created_at:datetime
    model_config={"from_attributes":True}

class VendorRegistration(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = None
    password: str = Field(min_length=8, max_length=128)


class VendorReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None


class ReportCreate(BaseModel):
    target_type: Literal["vendor", "product"]
    target_id: int = Field(gt=0)
    reason: str = Field(min_length=10, max_length=2000)


class PlatformSettingOut(BaseModel):
    key: str
    value: str
