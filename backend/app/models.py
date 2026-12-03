"""SQLAlchemy models for the restaurant automation system."""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def _utcnow():
    return datetime.now(timezone.utc)


# Default message templates. Placeholders: {name}, {restaurant}, {code},
# {days_left}. Admins can edit them from the dashboard (Settings tab).
DEFAULT_BIRTHDAY_TEMPLATE = (
    "Hi {name}, your birthday is coming up in 7 days. "
    "We have a special gift waiting for you at {restaurant}. "
    "Come and celebrate with us."
)
DEFAULT_REMINDER_TEMPLATE = (
    "Hi {name}, we still owe you that free appetizer. "
    "Your reward {code} is available for another {days_left} days. "
    "We would love to see you again at {restaurant}."
)


class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    tagline = Column(String, default="")
    review_link = Column(String, default="")
    offer_text = Column(
        String,
        default="Would you like a free appetizer on your next visit?",
    )
    messaging_channel = Column(String, default="sms")  # sms, whatsapp, email
    birthday_template = Column(Text, default=DEFAULT_BIRTHDAY_TEMPLATE)
    reminder_template = Column(Text, default=DEFAULT_REMINDER_TEMPLATE)
    created_at = Column(DateTime, default=_utcnow)

    customers = relationship("Customer", back_populates="restaurant")
    menu_items = relationship("MenuItem", back_populates="restaurant")
    orders = relationship("Order", back_populates="restaurant")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    email = Column(String, nullable=False)
    birthday = Column(Date, nullable=True)
    loyalty_points = Column(Integer, default=0)
    referral_code = Column(String, unique=True, index=True, nullable=False)
    referred_by_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    restaurant = relationship("Restaurant", back_populates="customers")
    referred_by = relationship("Customer", remote_side=[id], backref="referrals")
    reward_codes = relationship("RewardCode", back_populates="customer")
    orders = relationship("Order", back_populates="customer")


class RewardCode(Base):
    __tablename__ = "reward_codes"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    kind = Column(String, default="welcome")  # welcome, birthday, referral
    issued_at = Column(DateTime, default=_utcnow)
    expires_at = Column(DateTime, nullable=False)
    redeemed = Column(Boolean, default=False)
    redeemed_at = Column(DateTime, nullable=True)

    customer = relationship("Customer", back_populates="reward_codes")


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, default="")
    price = Column(Float, nullable=False)
    category = Column(String, default="main")  # starter, main, dessert, drink
    tags = Column(JSON, default=list)  # e.g. ["gluten-free", "vegetarian", "spicy"]
    ingredients = Column(JSON, default=list)
    image_url = Column(String, default="")  # e.g. /uploads/12_ab12cd.png
    available = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    restaurant = relationship("Restaurant", back_populates="menu_items")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    table_number = Column(String, default="")
    # Kitchen flow: new -> preparing -> ready -> served.
    # "placed" is the old status value and is treated as "new".
    status = Column(String, default="new")
    total = Column(Float, default=0.0)
    created_at = Column(DateTime, default=_utcnow)

    restaurant = relationship("Restaurant", back_populates="orders")
    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)
    name = Column(String, nullable=False)
    price = Column(Float, nullable=False)
    quantity = Column(Integer, default=1)

    order = relationship("Order", back_populates="items")


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    rating = Column(Integer, nullable=False)  # 1 to 5
    comment = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class OutboxMessage(Base):
    __tablename__ = "outbox_messages"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    channel = Column(String, default="sms")  # sms, whatsapp, email
    kind = Column(String, nullable=False)  # birthday, reward_reminder, referral, win_back
    body = Column(Text, nullable=False)
    reward_code_id = Column(Integer, ForeignKey("reward_codes.id"), nullable=True)
    scheduled_for = Column(DateTime, default=_utcnow)
    sent_at = Column(DateTime, nullable=True)
    status = Column(String, default="queued")  # queued, sent, simulated
    created_at = Column(DateTime, default=_utcnow)

    customer = relationship("Customer")
