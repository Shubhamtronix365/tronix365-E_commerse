from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    JSON,
    Boolean,
    DateTime,
    LargeBinary,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from database import Base
from pydantic import BaseModel, field_validator
from typing import List, Optional, Dict, Any
from datetime import datetime
import json
import re
from utils import sanitize_html, sanitize_description, sanitize_blog_html


class ProductDB(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True)
    description = Column(String)
    price = Column(Float)
    category = Column(String)
    image = Column(String)
    images = Column(JSON, nullable=True, default=list)  # Gallery images (1 to n)
    specs = Column(JSON)  # Store specs as JSON
    skv = Column(String, unique=True, nullable=True)  # Seller Known Value
    mrp = Column(Float, nullable=True)  # Maximum Retail Price
    sale_price = Column(Float, nullable=True)  # Discounted Price
    features = Column(JSON, nullable=True)  # Bullet points
    stock = Column(Integer, default=100)  # Real Stock Quantity
    applications = Column(JSON, nullable=True)  # Applications list
    warranty_info = Column(String, nullable=True)  # e.g. "6 Months Manufacturer Warranty"
    country_of_origin = Column(String, nullable=True)  # e.g. "India"
    useful_links = Column(JSON, nullable=True)  # List of dicts/strings
    package_includes = Column(JSON, nullable=True)  # Items in box
    attachments = Column(JSON, nullable=True)  # Downloadable PDFs/Manuals/Schematics
    parent_id = Column(Integer, ForeignKey("products.id"), nullable=True)  # Parent product ID for variants
    variant_name = Column(String, nullable=True)  # e.g. "4 PIN", "100 RPM", "0.1 uF"
    variant_type = Column(String, nullable=True)  # e.g. "Pin Count", "Speed (RPM)", "Capacitance"
    # Tower Order & On-Demand Sourcing Fields
    is_tower_order_eligible = Column(Boolean, default=True)
    tower_order_only = Column(Boolean, default=False)  # Sourced on-demand, not sold via direct cart checkout
    factory_lead_days = Column(Integer, default=7)  # Factory production/procurement time
    shipping_lead_days = Column(Integer, default=3)  # Shipping transit time
    moq = Column(Integer, default=1)  # Minimum Order Quantity for Tower Orders

    # Shipping & Dimensions (Shiprocket)
    sku = Column(String, nullable=True, index=True)
    weight = Column(Float, default=0.2)    # in kg (default 200g)
    length = Column(Float, default=10.0)   # in cm
    breadth = Column(Float, default=10.0)  # in cm
    height = Column(Float, default=5.0)    # in cm
    is_price_pending = Column(Boolean, default=False)  # True if product lacked price in Excel




class UserDB(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    full_name = Column(String)
    phone = Column(String, nullable=True)
    role = Column(String, default="user")  # 'admin' or 'user'
    is_active = Column(Boolean, default=True)
    is_2fa_enabled = Column(Boolean, default=False)
    two_factor_secret = Column(String, nullable=True)
    profile_picture = Column(String, nullable=True)
    otp_blocked_until = Column(DateTime(timezone=True), nullable=True)

    refresh_tokens = relationship(
        "RefreshTokenDB", back_populates="user", cascade="all, delete-orphan"
    )
    wishlist_items = relationship(
        "WishlistItemDB", back_populates="user", cascade="all, delete-orphan"
    )
    cart_items = relationship(
        "CartItemDB", back_populates="user", cascade="all, delete-orphan"
    )
    addresses = relationship(
        "AddressDB", back_populates="user", cascade="all, delete-orphan"
    )


class OrderItemDB(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    bundle_id = Column(Integer, ForeignKey("bundles.id"), nullable=True)
    quantity = Column(Integer)
    price_at_purchase = Column(Float)  # Lock price at time of order
    product_sku = Column(String, nullable=True)  # Snapshot SKU at purchase

    order = relationship("OrderDB", back_populates="items")
    product = relationship("ProductDB")


class OrderDB(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_email = Column(String, index=True)
    total_amount = Column(Float)
    status = Column(String, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationship to OrderItemDB
    items = relationship(
        "OrderItemDB", back_populates="order", cascade="all, delete-orphan"
    )

    # Coupon & Discount
    coupon_code = Column(String, nullable=True)
    discount_amount = Column(Float, default=0.0)

    # Payment & Shipping Details
    txnid = Column(String, unique=True, index=True, nullable=True)
    full_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    address_line = Column(String, nullable=True)
    city = Column(String, nullable=True)
    state = Column(String, nullable=True)
    pincode = Column(String, nullable=True)

    # Enhanced Shipping & Logistics Details
    courier = Column(String, nullable=True)
    tracking_number = Column(String, nullable=True)
    estimated_delivery_date = Column(String, nullable=True)
    estimated_arrival_time = Column(String, nullable=True)

    # Cancellation & Return/Exchange Details
    cancellation_reason = Column(String, nullable=True)
    cancellation_date = Column(DateTime(timezone=True), nullable=True)
    refund_status = Column(String, nullable=True)
    return_reason = Column(String, nullable=True)
    rejection_reason = Column(String, nullable=True)

    # GST & B2B Company Details
    is_gst_invoice = Column(Boolean, default=False)
    gstin = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    company_address = Column(String, nullable=True)
    gst_rate = Column(Float, default=18.0)
    gst_amount = Column(Float, default=0.0)
    subtotal_before_gst = Column(Float, default=0.0)

    # Customer-selected Shipping Method
    shipping_method = Column(String, nullable=True)   # e.g. 'express', 'surface', 'pickup'
    shipping_cost = Column(Float, default=0.0)         # shipping charge in ₹
    country = Column(String, default="India")

    # Shiprocket Logistics & Shipping Integration
    shiprocket_order_id = Column(String, nullable=True, index=True)
    shiprocket_shipment_id = Column(String, nullable=True, unique=True, index=True)
    shiprocket_awb_code = Column(String, nullable=True, index=True)
    shiprocket_courier_name = Column(String, nullable=True)
    shiprocket_courier_id = Column(Integer, nullable=True)
    shiprocket_status = Column(String, nullable=True)
    shiprocket_status_code = Column(Integer, nullable=True)
    shiprocket_pickup_token = Column(String, nullable=True)
    shiprocket_label_url = Column(String, nullable=True)
    shiprocket_manifest_url = Column(String, nullable=True)
    shiprocket_tracking_data = Column(JSON, nullable=True)
    shiprocket_created_at = Column(DateTime(timezone=True), nullable=True)
    shiprocket_last_tracking_update = Column(DateTime(timezone=True), nullable=True)



# Pydantic Schemas (API Request/Response)
class ProductBase(BaseModel):
    title: str
    description: str

    @field_validator("title", mode="before")
    @classmethod
    def sanitize_title(cls, v):
        return sanitize_html(v)

    @field_validator("description", mode="before")
    @classmethod
    def sanitize_desc(cls, v):
        return sanitize_description(v)

    @field_validator("specs", mode="before")
    @classmethod
    def normalize_specs(cls, v):
        if not v:
            return v
        if isinstance(v, str):
            try:
                v = json.loads(v.strip().rstrip('.'))
            except Exception:
                pass
        if isinstance(v, dict):
            if len(v) == 1:
                k, val = list(v.items())[0]
                if "{" in k or "}" in str(val) or ":" in str(val):
                    full_str = f"{k}: {val}".strip().rstrip('.')
                    if "}{" in full_str:
                        full_str = full_str.split("}{")[0]
                    if not full_str.startswith("{"):
                        full_str = "{" + full_str
                    if not full_str.endswith("}"):
                        full_str = full_str + "}"
                    try:
                        parsed = json.loads(full_str)
                        if isinstance(parsed, dict):
                            v = parsed
                    except Exception:
                        matches = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', full_str)
                        if matches:
                            v = {mk.strip().strip('"{}:'): mv.strip().strip('"') for mk, mv in matches}
            cleaned = {}
            for k, val in v.items():
                clean_k = str(k).strip().strip('"{}:').strip()
                clean_v = str(val).strip().strip('"').strip()
                if clean_k and clean_v:
                    cleaned[clean_k] = clean_v
            return cleaned
        return v

    @field_validator("features", mode="before")
    @classmethod
    def normalize_features(cls, v):
        if not v:
            return v
        if isinstance(v, str):
            import json
            try:
                v = json.loads(v)
            except Exception:
                pass
        if isinstance(v, dict):
            return [f"{str(k).strip('"{}: ')}: {str(val).strip('"{}:. ')}" for k, val in v.items()]
        if isinstance(v, list):
            import re
            cleaned = []
            for item in v:
                s = str(item).strip()
                s = re.sub(r'^[{\["\'\s]+|[}\]"\'\s.,;]+$', '', s).strip()
                s = re.sub(r'["\']?\s*\}\.?$', '', s).strip()
                m = re.match(r'^["\']?([^"\'\:]+)["\']?\s*:\s*["\']?(.*?)["\']?$', s)
                if m:
                    ck = m.group(1).strip('"{}: ').strip()
                    cv = m.group(2).strip('"{}:. ').strip()
                    cv = re.sub(r',([^\s])', r', \1', cv)
                    if ck and cv:
                        s = f"{ck}: {cv}"
                if s and s not in cleaned:
                    cleaned.append(s)
            return cleaned
        return v

    price: float
    category: str
    image: Optional[str] = None
    images: Optional[List[str]] = []
    specs: Optional[Dict[str, str]] = None
    skv: Optional[str] = None
    mrp: Optional[float] = None
    sale_price: Optional[float] = None
    features: Optional[List[str]] = None
    stock: int = 0
    applications: Optional[List[str]] = None
    warranty_info: Optional[str] = None
    country_of_origin: Optional[str] = None
    useful_links: Optional[Any] = None
    package_includes: Optional[List[str]] = None
    attachments: Optional[Any] = None
    parent_id: Optional[int] = None
    variant_name: Optional[str] = None
    variant_type: Optional[str] = None
    is_tower_order_eligible: Optional[bool] = True
    tower_order_only: Optional[bool] = False
    factory_lead_days: Optional[int] = 7
    shipping_lead_days: Optional[int] = 3
    moq: Optional[int] = 1
    sku: Optional[str] = None
    weight: Optional[float] = 0.2
    length: Optional[float] = 10.0
    breadth: Optional[float] = 10.0
    height: Optional[float] = 5.0
    is_price_pending: Optional[bool] = False

    @field_validator("specs", "features", "applications", "useful_links", "package_includes", "attachments", "images", mode="before")
    @classmethod
    def parse_json_fields(cls, v):
        if isinstance(v, str):
            import json
            try:
                return json.loads(v)
            except:
                pass
        return v


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None
    image: Optional[str] = None
    images: Optional[List[str]] = None
    specs: Optional[Dict[str, str]] = None
    skv: Optional[str] = None
    mrp: Optional[float] = None
    sale_price: Optional[float] = None
    features: Optional[List[str]] = None
    stock: Optional[int] = None
    applications: Optional[List[str]] = None
    warranty_info: Optional[str] = None
    country_of_origin: Optional[str] = None
    useful_links: Optional[Any] = None
    package_includes: Optional[List[str]] = None
    attachments: Optional[Any] = None
    parent_id: Optional[int] = None
    variant_name: Optional[str] = None
    variant_type: Optional[str] = None
    is_tower_order_eligible: Optional[bool] = None
    tower_order_only: Optional[bool] = None
    factory_lead_days: Optional[int] = None
    shipping_lead_days: Optional[int] = None
    moq: Optional[int] = None
    sku: Optional[str] = None
    weight: Optional[float] = None
    length: Optional[float] = None
    breadth: Optional[float] = None
    height: Optional[float] = None
    is_price_pending: Optional[bool] = None




class Product(ProductBase):
    id: int
    variants: Optional[List[Any]] = None

    class Config:
        from_attributes = True


class OrderItem(BaseModel):
    product_id: Optional[int] = None
    quantity: int
    price_at_purchase: Optional[float] = None
    product_sku: Optional[str] = None
    product: Optional[Product] = None

    class Config:
        from_attributes = True


class OrderCreate(BaseModel):
    items: List[OrderItem]
    total_amount: float
    customer_email: str
    status: str = "pending"
    full_name: Optional[str] = None
    phone: Optional[str] = None
    address_line: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    is_gst_invoice: Optional[bool] = False
    gstin: Optional[str] = None
    company_name: Optional[str] = None
    company_address: Optional[str] = None
    gst_rate: Optional[float] = 18.0
    gst_amount: Optional[float] = None
    subtotal_before_gst: Optional[float] = None
    shipping_method: Optional[str] = None
    shipping_cost: Optional[float] = 0.0
    country: Optional[str] = "India"


class Order(OrderCreate):
    id: int
    txnid: Optional[str] = None
    created_at: Optional[datetime] = None
    coupon_code: Optional[str] = None
    discount_amount: Optional[float] = 0.0
    courier: Optional[str] = None
    tracking_number: Optional[str] = None
    estimated_delivery_date: Optional[str] = None
    estimated_arrival_time: Optional[str] = None
    cancellation_reason: Optional[str] = None
    cancellation_date: Optional[datetime] = None
    refund_status: Optional[str] = None
    return_reason: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_gst_invoice: Optional[bool] = False
    gstin: Optional[str] = None
    company_name: Optional[str] = None
    company_address: Optional[str] = None
    gst_rate: Optional[float] = 18.0
    gst_amount: Optional[float] = 0.0
    subtotal_before_gst: Optional[float] = 0.0
    shipping_method: Optional[str] = None
    shipping_cost: Optional[float] = 0.0
    country: Optional[str] = "India"
    shiprocket_order_id: Optional[str] = None
    shiprocket_shipment_id: Optional[str] = None
    shiprocket_awb_code: Optional[str] = None
    shiprocket_courier_name: Optional[str] = None
    shiprocket_courier_id: Optional[int] = None
    shiprocket_status: Optional[str] = None
    shiprocket_status_code: Optional[int] = None
    shiprocket_pickup_token: Optional[str] = None
    shiprocket_label_url: Optional[str] = None
    shiprocket_manifest_url: Optional[str] = None
    shiprocket_tracking_data: Optional[Any] = None
    shiprocket_created_at: Optional[datetime] = None
    shiprocket_last_tracking_update: Optional[datetime] = None

    class Config:
        from_attributes = True



class OrderStatusUpdate(BaseModel):
    status: Optional[str] = None
    courier: Optional[str] = None
    custom_courier: Optional[str] = None
    tracking_number: Optional[str] = None
    estimated_delivery_date: Optional[str] = None
    estimated_arrival_time: Optional[str] = None
    cancellation_reason: Optional[str] = None
    refund_status: Optional[str] = None
    return_reason: Optional[str] = None
    rejection_reason: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class UserBase(BaseModel):
    email: str
    full_name: str | None = None
    phone: Optional[str] = None


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    password: Optional[str] = None
    profile_picture: Optional[str] = None


class UserResponse(UserBase):
    id: int
    role: str
    is_active: bool
    profile_picture: Optional[str] = None

    class Config:
        from_attributes = True


class UserLogin(BaseModel):
    email: str
    password: str


class Token(BaseModel):
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: Optional[str] = "bearer"
    user_name: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    signup_session: Optional[str] = None


class TokenData(BaseModel):
    email: str | None = None

    email: str | None = None


class ReviewDB(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    user_email = Column(String)
    user_name = Column(String)
    rating = Column(Integer)
    comment = Column(String)
    created_at = Column(String)  # Store as ISO string for simplicity


class ReviewCreate(BaseModel):
    rating: int
    comment: str

    @field_validator("comment", mode="before")
    @classmethod
    def sanitize_comment(cls, v):
        return sanitize_html(v)


class ReviewResponse(BaseModel):
    id: int
    rating: int
    comment: str
    user_name: str
    user_email: str
    created_at: str

    class Config:
        from_attributes = True


class ProductQnADB(Base):
    __tablename__ = "product_qna"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    user_name = Column(String, default="Customer")
    user_email = Column(String, nullable=True)
    question = Column(String, nullable=False)
    answer = Column(String, nullable=True)
    answered_by = Column(String, nullable=True)
    answered_at = Column(String, nullable=True)
    is_faq = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class QnACreate(BaseModel):
    question: str

    @field_validator("question", mode="before")
    @classmethod
    def sanitize_question(cls, v):
        if not v or not str(v).strip():
            raise ValueError("Question cannot be empty")
        return sanitize_html(str(v).strip())


class QnAAnswer(BaseModel):
    answer: str
    is_faq: Optional[bool] = False

    @field_validator("answer", mode="before")
    @classmethod
    def sanitize_answer(cls, v):
        if not v or not str(v).strip():
            raise ValueError("Answer cannot be empty")
        return sanitize_html(str(v).strip())


class QnAAdminCreate(BaseModel):
    product_id: int
    question: str
    answer: Optional[str] = None
    is_faq: Optional[bool] = True

    @field_validator("question", mode="before")
    @classmethod
    def sanitize_question(cls, v):
        if not v or not str(v).strip():
            raise ValueError("Question cannot be empty")
        return sanitize_html(str(v).strip())

    @field_validator("answer", mode="before")
    @classmethod
    def sanitize_answer(cls, v):
        return sanitize_html(str(v).strip()) if v else None


class QnAResponse(BaseModel):
    id: int
    product_id: int
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    question: str
    answer: Optional[str] = None
    answered_by: Optional[str] = None
    answered_at: Optional[str] = None
    is_faq: Optional[bool] = False
    created_at: Optional[Any] = None
    product_title: Optional[str] = None
    product_sku: Optional[str] = None
    product_image: Optional[str] = None

    class Config:
        from_attributes = True


class ContactMessageDB(Base):
    __tablename__ = "contact_messages"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    email = Column(String)
    message = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EmailLogDB(Base):
    __tablename__ = "email_logs"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    recipient = Column(String, index=True)
    subject = Column(String)
    status_trigger = Column(String, index=True)
    delivery_status = Column(String, default="sent")
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EmailLogResponse(BaseModel):
    id: int
    order_id: Optional[int] = None
    recipient: str
    subject: str
    status_trigger: str
    delivery_status: str
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RefreshTokenDB(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    token = Column(String, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("UserDB", back_populates="refresh_tokens")


class OTPDB(Base):
    __tablename__ = "otps"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, index=True, nullable=False)
    otp_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_verified = Column(Boolean, default=False)
    attempts = Column(Integer, default=0)


class WishlistItemDB(Base):
    __tablename__ = "wishlist_items"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    product_id = Column(Integer, ForeignKey("products.id"))

    user = relationship("UserDB", back_populates="wishlist_items")
    product = relationship("ProductDB")


class CartItemDB(Base):
    __tablename__ = "cart_items"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    bundle_id = Column(Integer, ForeignKey("bundles.id"), nullable=True)
    quantity = Column(Integer, default=1)
    selected = Column(Boolean, default=True)

    user = relationship("UserDB", back_populates="cart_items")
    product = relationship("ProductDB")
    bundle = relationship("BundleDB")
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    abandoned_email_sent_at = Column(DateTime(timezone=True), nullable=True)


class CouponDB(Base):
    __tablename__ = "coupons"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True)
    discount_type = Column(String)  # 'percentage' or 'fixed'
    discount_value = Column(Float)
    min_purchase = Column(Float, default=0.0)
    expiry_date = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)
    usage_limit = Column(Integer, nullable=True)
    used_count = Column(Integer, default=0)


class BundleDB(Base):
    __tablename__ = "bundles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(String)
    original_price = Column(Float)
    bundle_price = Column(Float)
    is_active = Column(Boolean, default=True)
    expiry_date = Column(DateTime(timezone=True), nullable=True)
    usage_limit = Column(Integer, nullable=True)
    used_count = Column(Integer, default=0, nullable=False)

    products = relationship(
        "BundleProductDB", back_populates="bundle", cascade="all, delete-orphan"
    )


class BundleProductDB(Base):
    __tablename__ = "bundle_products"

    id = Column(Integer, primary_key=True, index=True)
    bundle_id = Column(Integer, ForeignKey("bundles.id"))
    product_id = Column(Integer, ForeignKey("products.id"))

    bundle = relationship("BundleDB", back_populates="products")
    product = relationship("ProductDB")


# Pydantic Schemas for Wishlist & Cart
class WishlistCreate(BaseModel):
    product_id: int


class WishlistResponse(BaseModel):
    id: int
    product_id: int
    product: Optional[Product] = None

    class Config:
        from_attributes = True


class CartItemCreate(BaseModel):
    product_id: int
    quantity: int = 1
    selected: bool = True
    bundle_id: Optional[int] = None


class CartItemUpdate(BaseModel):
    quantity: Optional[int] = None
    selected: Optional[bool] = None


class CartItemResponse(BaseModel):
    id: int
    product_id: int
    bundle_id: Optional[int] = None
    quantity: int
    selected: bool
    product: Optional[Product] = None
    bundle: Optional[BundleResponse] = None
    bundle_warning: Optional[str] = None

    class Config:
        from_attributes = True


class CartMergeRequest(BaseModel):
    items: List[CartItemCreate]


# Pydantic Schemas for Bundles
class BundleProductResponse(BaseModel):
    id: Optional[int] = None
    product_id: Optional[int] = None
    product: Optional[Product] = None

    class Config:
        from_attributes = True


class BundleResponse(BaseModel):
    id: int
    name: str
    description: str
    original_price: float
    bundle_price: float
    is_active: bool
    expiry_date: Optional[datetime] = None
    usage_limit: Optional[int] = None
    used_count: Optional[int] = 0
    products: List[BundleProductResponse]

    @field_validator("used_count", mode="before")
    @classmethod
    def default_used_count(cls, v):
        return v if v is not None else 0

    class Config:
        from_attributes = True


class BundleCreate(BaseModel):
    name: str
    description: str
    original_price: float
    bundle_price: float
    product_ids: List[int]
    expiry_date: Optional[datetime] = None
    usage_limit: Optional[int] = None


class BundleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    bundle_price: Optional[float] = None
    is_active: Optional[bool] = None
    expiry_date: Optional[datetime] = None
    usage_limit: Optional[int] = None


# Pydantic Schemas for Coupons
class CouponBase(BaseModel):
    code: str
    discount_type: str
    discount_value: float
    min_purchase: float = 0.0
    expiry_date: datetime
    is_active: bool = True
    usage_limit: Optional[int] = None


class CouponCreate(CouponBase):
    pass


class CouponResponse(CouponBase):
    id: int
    used_count: Optional[int] = 0

    @field_validator("used_count", mode="before")
    @classmethod
    def default_used_count(cls, v):
        return v if v is not None else 0

    class Config:
        from_attributes = True


class CouponUpdate(BaseModel):
    code: Optional[str] = None
    discount_type: Optional[str] = None
    is_active: Optional[bool] = None
    discount_value: Optional[float] = None
    min_purchase: Optional[float] = None
    usage_limit: Optional[int] = None
    expiry_date: Optional[datetime] = None


class OTPSendRequest(BaseModel):
    email: str


class OTPVerifyRequest(BaseModel):
    email: str
    otp: str
    signup_session: Optional[str] = None


class CategoryDB(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    icon = Column(String, default="Package")
    color = Column(String, default="from-slate-400 to-slate-600")
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)


class CategoryBase(BaseModel):
    name: str
    icon: Optional[str] = "Package"
    color: Optional[str] = "from-slate-400 to-slate-600"
    sort_order: Optional[int] = 0
    is_active: Optional[bool] = True


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class CategoryResponse(CategoryBase):
    id: int

    class Config:
        from_attributes = True


class TowerOrderDB(Base):
    __tablename__ = "tower_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String, unique=True, index=True)  # e.g. "TO-2026-1001"
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_name = Column(String)
    product_sku = Column(String, nullable=True)
    product_image = Column(String, nullable=True)

    # Step 1: Customer Details, Quantities & Target Price
    customer_name = Column(String)
    customer_email = Column(String, index=True)
    customer_phone = Column(String)
    company_name = Column(String, nullable=True)
    gstin = Column(String, nullable=True)
    delivery_address = Column(String, nullable=True)
    delivery_city = Column(String, nullable=True)
    delivery_state = Column(String, nullable=True)
    delivery_pincode = Column(String, nullable=True)

    requested_qty = Column(Integer)
    immediate_qty = Column(Integer, default=0)
    backorder_qty = Column(Integer)
    target_price = Column(Float)
    target_total = Column(Float, nullable=True)
    customer_notes = Column(String, nullable=True)
    required_by_date = Column(String, nullable=True)

    # Step 2: Sales Team Contact
    sales_rep_notes = Column(String, nullable=True)
    contacted_at = Column(DateTime(timezone=True), nullable=True)

    # Step 3: Proforma Invoice / Quotation
    pi_number = Column(String, nullable=True)
    quoted_unit_price = Column(Float, nullable=True)
    quoted_total_amount = Column(Float, nullable=True)
    quotation_notes = Column(String, nullable=True)
    pi_file_url = Column(String, nullable=True)
    quotation_sent_at = Column(DateTime(timezone=True), nullable=True)

    # Step 4 & 5: Customer Payment (NEFT/RTGS/IMPS) & Admin Verification
    payment_mode = Column(String, nullable=True)  # NEFT, RTGS, IMPS, UPI
    payment_ref_utr = Column(String, nullable=True)
    payment_amount_received = Column(Float, nullable=True)
    payment_receipt_url = Column(String, nullable=True)
    payment_received_at = Column(DateTime(timezone=True), nullable=True)
    payment_status = Column(String, default="pending")  # pending, submitted, verified

    # Step 6: Material Shipping & Lead Time
    factory_lead_days = Column(Integer, default=7)
    shipping_lead_days = Column(Integer, default=3)
    estimated_dispatch_date = Column(String, nullable=True)
    estimated_delivery_date = Column(String, nullable=True)
    courier_name = Column(String, nullable=True)
    tracking_number = Column(String, nullable=True)
    tracking_url = Column(String, nullable=True)
    shipped_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)

    # Overall Status: requested, contacted, quotation_sent, payment_pending, payment_received, in_production, shipped, delivered, cancelled
    status = Column(String, default="requested")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("UserDB")
    product = relationship("ProductDB")


# Pydantic Schemas for Tower Orders
class TowerOrderCreate(BaseModel):
    product_id: Optional[int] = None
    product_name: str
    product_sku: Optional[str] = None
    product_image: Optional[str] = None
    customer_name: str
    customer_email: str
    customer_phone: str
    company_name: Optional[str] = None
    gstin: Optional[str] = None
    delivery_address: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_state: Optional[str] = None
    delivery_pincode: Optional[str] = None
    requested_qty: int
    immediate_qty: Optional[int] = 0
    backorder_qty: Optional[int] = None
    target_price: float
    target_total: Optional[float] = None
    customer_notes: Optional[str] = None
    required_by_date: Optional[str] = None

    @field_validator("customer_name", "product_name", "customer_notes", mode="before")
    @classmethod
    def sanitize_inputs(cls, v):
        if isinstance(v, str):
            return sanitize_html(v)
        return v


class TowerOrderStatusUpdate(BaseModel):
    status: str
    sales_rep_notes: Optional[str] = None


class TowerOrderQuotationUpdate(BaseModel):
    pi_number: Optional[str] = None
    quoted_unit_price: float
    quoted_total_amount: float
    quotation_notes: Optional[str] = None
    pi_file_url: Optional[str] = None
    factory_lead_days: Optional[int] = None
    shipping_lead_days: Optional[int] = None


class TowerOrderPaymentSubmit(BaseModel):
    payment_mode: str  # NEFT / RTGS / IMPS
    payment_ref_utr: str
    payment_receipt_url: Optional[str] = None


class TowerOrderPaymentVerify(BaseModel):
    payment_amount_received: float
    payment_status: str = "verified"
    status: str = "payment_received"


class TowerOrderShipmentUpdate(BaseModel):
    courier_name: str
    tracking_number: str
    tracking_url: Optional[str] = None
    estimated_delivery_date: Optional[str] = None
    status: str = "shipped"


class TowerOrderResponse(BaseModel):
    id: int
    order_number: str
    user_id: Optional[int] = None
    product_id: Optional[int] = None
    product_name: str
    product_sku: Optional[str] = None
    product_image: Optional[str] = None
    customer_name: str
    customer_email: str
    customer_phone: str
    company_name: Optional[str] = None
    gstin: Optional[str] = None
    delivery_address: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_state: Optional[str] = None
    delivery_pincode: Optional[str] = None
    requested_qty: int
    immediate_qty: Optional[int] = 0
    backorder_qty: Optional[int] = None
    target_price: float
    target_total: Optional[float] = None
    customer_notes: Optional[str] = None
    required_by_date: Optional[str] = None
    sales_rep_notes: Optional[str] = None
    contacted_at: Optional[datetime] = None
    pi_number: Optional[str] = None
    quoted_unit_price: Optional[float] = None
    quoted_total_amount: Optional[float] = None
    quotation_notes: Optional[str] = None
    pi_file_url: Optional[str] = None
    quotation_sent_at: Optional[datetime] = None
    payment_mode: Optional[str] = None
    payment_ref_utr: Optional[str] = None
    payment_amount_received: Optional[float] = None
    payment_receipt_url: Optional[str] = None
    payment_received_at: Optional[datetime] = None
    payment_status: Optional[str] = "pending"
    factory_lead_days: Optional[int] = 7
    shipping_lead_days: Optional[int] = 3
    estimated_dispatch_date: Optional[str] = None
    estimated_delivery_date: Optional[str] = None
    courier_name: Optional[str] = None
    tracking_number: Optional[str] = None
    tracking_url: Optional[str] = None
    shipped_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    status: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# =====================================================================
# SAVED ADDRESSES (ADDRESS BOOK)
# =====================================================================

class AddressDB(Base):
    __tablename__ = "addresses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    label = Column(String, default="Home")  # Home, Office, Factory, Warehouse, Other
    full_name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    address_line = Column(String, nullable=False)
    landmark = Column(String, nullable=True)
    city = Column(String, nullable=False)
    state = Column(String, nullable=False)
    pincode = Column(String, nullable=False)
    is_default = Column(Boolean, default=False)
    is_gst_invoice = Column(Boolean, default=False)
    company_name = Column(String, nullable=True)
    gstin = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("UserDB", back_populates="addresses")


class AddressBase(BaseModel):
    label: Optional[str] = "Home"
    full_name: str
    phone: str
    address_line: str
    landmark: Optional[str] = None
    city: str
    state: str
    pincode: str
    is_default: Optional[bool] = False
    is_gst_invoice: Optional[bool] = False
    company_name: Optional[str] = None
    gstin: Optional[str] = None


class AddressCreate(AddressBase):
    pass


class AddressUpdate(BaseModel):
    label: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    address_line: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    is_default: Optional[bool] = None
    is_gst_invoice: Optional[bool] = None
    company_name: Optional[str] = None
    gstin: Optional[str] = None


class AddressResponse(AddressBase):
    id: int
    user_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# =====================================================================
# BLOG POSTS
# =====================================================================

class BlogPostDB(Base):
    __tablename__ = "blog_posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    summary = Column(String, nullable=True)
    content = Column(String, nullable=False)
    category = Column(String, index=True, default="Tutorials")  # Tutorials, Hardware Review, Robotics & AI, IoT, Guides
    layout_type = Column(String, default="article")  # article, hardware_guide, project_showcase
    cover_image = Column(String, nullable=True)
    author_name = Column(String, default="Tronix365 Team")
    author_role = Column(String, default="Hardware Engineer")
    author_avatar = Column(String, nullable=True)
    tags = Column(JSON, default=list)  # list of strings
    reading_time_minutes = Column(Integer, default=5)
    is_published = Column(Boolean, default=False, index=True)
    status = Column(String, default="draft", index=True)  # draft, pending_approval, published, rejected
    rejection_reason = Column(String, nullable=True)
    author_id = Column(String, nullable=True, index=True)
    reviewed_by = Column(String, nullable=True)
    featured = Column(Boolean, default=False, index=True)
    views_count = Column(Integer, default=0)
    components_used = Column(JSON, default=list)  # list of dicts: [{"name": "ESP32", "sku": "ESP-32S", "product_id": 12, "link": "/product/12"}]
    meta_title = Column(String, nullable=True)
    meta_description = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BlogPostBase(BaseModel):
    title: str
    slug: Optional[str] = None
    summary: Optional[str] = None
    content: str
    category: Optional[str] = "Tutorials"
    layout_type: Optional[str] = "article"
    cover_image: Optional[str] = None
    author_name: Optional[str] = "Tronix365 Team"
    author_role: Optional[str] = "Hardware Engineer"
    author_avatar: Optional[str] = None
    tags: Optional[List[str]] = []
    reading_time_minutes: Optional[int] = 5
    is_published: Optional[bool] = False
    status: Optional[str] = "draft"
    rejection_reason: Optional[str] = None
    author_id: Optional[str] = None
    reviewed_by: Optional[str] = None
    featured: Optional[bool] = False
    components_used: Optional[List[Dict[str, Any]]] = []
    meta_title: Optional[str] = None
    meta_description: Optional[str] = None


class BlogPostCreate(BlogPostBase):
    @field_validator("content")
    @classmethod
    def sanitize_blog_content(cls, v: str) -> str:
        if v:
            return sanitize_blog_html(v)
        return v

    @field_validator("reading_time_minutes")
    @classmethod
    def validate_reading_time(cls, v: Optional[int]) -> Optional[int]:
        if v is not None:
            return max(2, v)
        return 2


class BlogPostUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    summary: Optional[str] = None
    content: Optional[str] = None
    category: Optional[str] = None
    layout_type: Optional[str] = None
    cover_image: Optional[str] = None
    author_name: Optional[str] = None
    author_role: Optional[str] = None
    author_avatar: Optional[str] = None
    tags: Optional[List[str]] = None
    reading_time_minutes: Optional[int] = None
    is_published: Optional[bool] = None
    status: Optional[str] = None
    rejection_reason: Optional[str] = None
    author_id: Optional[str] = None
    reviewed_by: Optional[str] = None
    featured: Optional[bool] = None
    components_used: Optional[List[Dict[str, Any]]] = None
    meta_title: Optional[str] = None
    meta_description: Optional[str] = None

    @field_validator("content")
    @classmethod
    def sanitize_blog_content(cls, v: Optional[str]) -> Optional[str]:
        if v:
            return sanitize_blog_html(v)
        return v

    @field_validator("reading_time_minutes")
    @classmethod
    def validate_reading_time(cls, v: Optional[int]) -> Optional[int]:
        if v is not None:
            return max(2, v)
        return v


class BlogPostResponse(BlogPostBase):
    id: int
    slug: str
    views_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class BlogPostDetailResponse(BlogPostResponse):
    related_posts: List[BlogPostResponse] = []


class BlogPostListResponse(BaseModel):
    posts: List[BlogPostResponse]
    total: int
    page: int
    limit: int
    total_pages: int


# =====================================================================
# PERSISTENT UPLOADED MEDIA (DATABASE BACKED FOR LIFETIME STORAGE)
# =====================================================================

class UploadedMediaDB(Base):
    __tablename__ = "uploaded_media"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), unique=True, index=True, nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False)
    data = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


