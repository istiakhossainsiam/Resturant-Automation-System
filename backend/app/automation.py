"""Reward codes, loyalty points, referrals and retention automation.

Messages are NOT sent to a real SMS or email provider in this demo build.
They are written to the outbox table with status "simulated" and are visible
in the admin dashboard. To send for real, plug Twilio (SMS) or SendGrid
(email) into send_message() and set the keys in .env.
"""
import random
import secrets
import string
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from . import models

REWARD_VALID_DAYS = 14
BIRTHDAY_LEAD_DAYS = 7
REMINDER_AFTER_DAYS = 7
REDEEM_POINTS = 50

_CODE_ALPHABET = string.ascii_uppercase + string.digits


def _utcnow():
    return datetime.now(timezone.utc)


def generate_reward_code(db: Session) -> str:
    """Unique code in the video's format, e.g. MJ-7SY4."""
    while True:
        code = (
            "".join(secrets.choice(string.ascii_uppercase) for _ in range(2))
            + "-"
            + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
        )
        exists = db.query(models.RewardCode).filter_by(code=code).first()
        if not exists:
            return code


def generate_referral_code(db: Session, name: str = "") -> str:
    """Unique referral code, e.g. RF-7K2P."""
    while True:
        code = "RF-" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
        exists = db.query(models.Customer).filter_by(referral_code=code).first()
        if not exists:
            return code


def issue_reward_code(
    db: Session,
    customer: models.Customer,
    kind: str = "welcome",
    issued_at: datetime | None = None,
) -> models.RewardCode:
    issued = issued_at or _utcnow()
    code = models.RewardCode(
        code=generate_reward_code(db),
        customer_id=customer.id,
        kind=kind,
        issued_at=issued,
        expires_at=issued + timedelta(days=REWARD_VALID_DAYS),
    )
    db.add(code)
    db.commit()
    db.refresh(code)
    return code


def render_template(
    template: str,
    name: str = "",
    restaurant: str = "",
    code: str = "",
    days_left: int | None = None,
) -> str:
    """Fill a message template. Unknown placeholders are left as-is, so a
    typo in the admin editor can never crash the automation run."""
    text = template or ""
    text = text.replace("{name}", name)
    text = text.replace("{restaurant}", restaurant)
    text = text.replace("{code}", code)
    if days_left is not None:
        text = text.replace("{days_left}", str(days_left))
    return text


def queue_win_back(db: Session, restaurant: models.Restaurant, customer: models.Customer) -> models.OutboxMessage:
    """One-click win-back message for a lapsed customer.

    Uses the restaurant's messaging channel. Still simulated: the message
    is recorded in the outbox, nothing is actually sent.
    """
    body = (
        f"Hi {customer.name}, we miss you at {restaurant.name}. "
        "It has been a while since your last visit. Come back soon, "
        "your table is waiting and we have a treat for you."
    )
    return queue_message(
        db,
        restaurant.id,
        customer,
        restaurant.messaging_channel or "sms",
        "win_back",
        body,
    )


def queue_message(
    db: Session,
    restaurant_id: int,
    customer: models.Customer,
    channel: str,
    kind: str,
    body: str,
    reward_code_id: int | None = None,
    scheduled_for: datetime | None = None,
) -> models.OutboxMessage:
    msg = models.OutboxMessage(
        restaurant_id=restaurant_id,
        customer_id=customer.id,
        channel=channel,
        kind=kind,
        body=body,
        reward_code_id=reward_code_id,
        scheduled_for=scheduled_for or _utcnow(),
        sent_at=_utcnow(),
        status="simulated",
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def send_message(message: models.OutboxMessage) -> None:
    """Plug a real provider in here (Twilio for SMS, SendGrid for email).

    This demo build only records the message in the outbox as simulated.
    """
    return None


def process_due(db: Session, restaurant_id: int | None = None) -> list[models.OutboxMessage]:
    """Create every retention message that is due right now.

    Birthday: 7 days before the customer's birthday (month and day match).
    Reminder: a reward code issued 7 or more days ago, still unredeemed and
    not expired, that has not had a reminder yet.
    Each rule fires at most once per customer or code.
    """
    today = date.today()
    created: list[models.OutboxMessage] = []

    restaurants = db.query(models.Restaurant)
    if restaurant_id is not None:
        restaurants = restaurants.filter(models.Restaurant.id == restaurant_id)
    restaurants = restaurants.all()

    for restaurant in restaurants:
        customers = (
            db.query(models.Customer)
            .filter(models.Customer.restaurant_id == restaurant.id)
            .all()
        )

        # Birthday messages, 7 days before the birthday.
        target = today + timedelta(days=BIRTHDAY_LEAD_DAYS)
        for customer in customers:
            if not customer.birthday:
                continue
            if (customer.birthday.month, customer.birthday.day) != (target.month, target.day):
                continue
            already = (
                db.query(models.OutboxMessage)
                .filter(models.OutboxMessage.customer_id == customer.id)
                .filter(models.OutboxMessage.kind == "birthday")
                .filter(models.OutboxMessage.scheduled_for >= datetime(today.year, 1, 1, tzinfo=timezone.utc))
                .first()
            )
            if already:
                continue
            channel = restaurant.messaging_channel or "sms"
            body = render_template(
                restaurant.birthday_template or models.DEFAULT_BIRTHDAY_TEMPLATE,
                name=customer.name,
                restaurant=restaurant.name,
            )
            created.append(
                queue_message(db, restaurant.id, customer, channel, "birthday", body)
            )

        # Reward reminders, 7 days after issue, while the code is still valid.
        codes = (
            db.query(models.RewardCode)
            .join(models.Customer, models.RewardCode.customer_id == models.Customer.id)
            .filter(models.Customer.restaurant_id == restaurant.id)
            .filter(models.RewardCode.redeemed.is_(False))
            .all()
        )
        now = _utcnow()
        for code in codes:
            issued = code.issued_at
            if issued.tzinfo is None:
                issued = issued.replace(tzinfo=timezone.utc)
            expires = code.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if now < issued + timedelta(days=REMINDER_AFTER_DAYS):
                continue
            if now >= expires:
                continue
            already = (
                db.query(models.OutboxMessage)
                .filter(models.OutboxMessage.reward_code_id == code.id)
                .filter(models.OutboxMessage.kind == "reward_reminder")
                .first()
            )
            if already:
                continue
            customer = code.customer
            days_left = (expires.date() - today).days
            channel = restaurant.messaging_channel or "sms"
            body = render_template(
                restaurant.reminder_template or models.DEFAULT_REMINDER_TEMPLATE,
                name=customer.name,
                restaurant=restaurant.name,
                code=code.code,
                days_left=days_left,
            )
            created.append(
                queue_message(
                    db, restaurant.id, customer, channel, "reward_reminder", body,
                    reward_code_id=code.id,
                )
            )

    for message in created:
        send_message(message)
    return created


def random_suffix(length: int = 6) -> str:
    return "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(length))
