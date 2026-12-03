"""Pydantic v2 schemas for request and response bodies."""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


# ---------- Restaurant / menu ----------

class MenuItemOut(BaseModel):
    id: int
    name: str
    description: str = ""
    price: float
    category: str
    tags: List[str] = []
    ingredients: List[str] = []
    image_url: str = ""
    available: bool = True

    model_config = {"from_attributes": True}


class MenuItemCreate(BaseModel):
    name: str
    description: str = ""
    price: float
    category: str = "main"
    tags: List[str] = []
    ingredients: List[str] = []
    image_url: str = ""
    available: bool = True


class MenuItemUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    ingredients: Optional[List[str]] = None
    image_url: Optional[str] = None
    available: Optional[bool] = None


class RestaurantOut(BaseModel):
    id: int
    slug: str
    name: str
    tagline: str = ""
    review_link: str = ""
    offer_text: str = ""
    messaging_channel: str = "sms"
    birthday_template: str = ""
    reminder_template: str = ""
    menu: List[MenuItemOut] = []

    model_config = {"from_attributes": True}


class SettingsOut(BaseModel):
    messaging_channel: str = "sms"
    birthday_template: str = ""
    reminder_template: str = ""
    review_link: str = ""
    offer_text: str = ""

    model_config = {"from_attributes": True}


class SettingsUpdate(BaseModel):
    messaging_channel: Optional[str] = None  # sms, whatsapp, email
    birthday_template: Optional[str] = None
    reminder_template: Optional[str] = None
    review_link: Optional[str] = None
    offer_text: Optional[str] = None


# ---------- Opt-in / customer ----------

class OptInRequest(BaseModel):
    name: str
    phone: str
    email: EmailStr
    birthday: Optional[date] = None
    table_number: Optional[str] = ""
    referral_code: Optional[str] = None


class RewardCodeOut(BaseModel):
    code: str
    kind: str
    issued_at: datetime
    expires_at: datetime
    redeemed: bool = False
    redeemed_at: Optional[datetime] = None
    customer_name: Optional[str] = None

    model_config = {"from_attributes": True}


class CustomerOut(BaseModel):
    id: int
    name: str
    phone: str
    email: str
    birthday: Optional[date] = None
    loyalty_points: int = 0
    referral_code: str
    referred_by_id: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class OptInResponse(BaseModel):
    customer: CustomerOut
    reward_code: RewardCodeOut
    message: str


# ---------- Chat ----------

class ChatRequest(BaseModel):
    message: str
    customer_id: Optional[int] = None


class ChatResponse(BaseModel):
    reply: str
    dishes: List[MenuItemOut] = []
    intent: str = "general"


# ---------- Orders ----------

class OrderItemRequest(BaseModel):
    menu_item_id: int
    quantity: int = 1


class OrderRequest(BaseModel):
    customer_id: Optional[int] = None
    table_number: str = ""
    items: List[OrderItemRequest] = Field(min_length=1)


class OrderItemOut(BaseModel):
    menu_item_id: int
    name: str
    price: float
    quantity: int

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    customer_id: Optional[int] = None
    table_number: str = ""
    status: str
    total: float
    created_at: datetime
    items: List[OrderItemOut] = []

    model_config = {"from_attributes": True}


class OrderStatusUpdate(BaseModel):
    status: str  # new, preparing, ready, served


# ---------- Redeem / feedback ----------

class RedeemRequest(BaseModel):
    code: str
    customer_id: Optional[int] = None


class RedeemResponse(BaseModel):
    code: str
    redeemed: bool
    points_earned: int
    loyalty_points: int
    referral_code: str
    referral_message: str
    whatsapp_share_url: str = ""


class FeedbackRequest(BaseModel):
    customer_id: Optional[int] = None
    order_id: Optional[int] = None
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class FeedbackOut(BaseModel):
    id: int
    rating: int
    comment: str
    review_link: str = ""

    model_config = {"from_attributes": True}


# ---------- Admin ----------

class AdminLoginRequest(BaseModel):
    username: str
    password: str


class AdminLoginResponse(BaseModel):
    token: str
    username: str


class StatsOut(BaseModel):
    total_customers: int
    codes_issued: int
    codes_redeemed: int
    total_orders: int
    total_revenue: float
    repeat_visits: int
    referrals: int
    pending_messages: int
    avg_rating: Optional[float] = None
    repeat_visit_rate: float = 0.0
    redemption_rate: float = 0.0


class LapsedCustomerOut(BaseModel):
    id: int
    name: str
    phone: str
    email: str
    last_visit: Optional[datetime] = None
    days_since_last_visit: int

    model_config = {"from_attributes": True}


class InsightsOut(BaseModel):
    repeat_visit_rate: float = 0.0
    redemption_rate: float = 0.0
    customers_with_orders: int = 0
    repeat_customers: int = 0
    lapsed_customers: List[LapsedCustomerOut] = []


class OutboxOut(BaseModel):
    id: int
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    channel: str
    kind: str
    body: str
    scheduled_for: datetime
    sent_at: Optional[datetime] = None
    status: str

    model_config = {"from_attributes": True}


class RunDueResponse(BaseModel):
    processed: int
    messages: List[OutboxOut] = []
