"""Admin API: login, stats, menu CRUD, customers, codes, orders, outbox,
automation run-due, and QR codes for table cards."""
import csv
import io
import os
import secrets
from datetime import datetime, timedelta, timezone

import qrcode
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import auth, automation, models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/admin", tags=["admin"])

automation_router = APIRouter(prefix="/api/automation", tags=["automation"])

ORDER_FLOW = ["new", "preparing", "ready", "served"]
ORDER_NEXT = {"new": "preparing", "preparing": "ready", "ready": "served", "placed": "preparing"}

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "uploads")
ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_PHOTO_BYTES = 5 * 1024 * 1024


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _repeat_visit_rate(db: Session) -> tuple[float, int, int]:
    """Share of ordering customers who came back for a second order."""
    counts = (
        db.query(models.Order.customer_id, func.count(models.Order.id))
        .filter(models.Order.customer_id.is_not(None))
        .group_by(models.Order.customer_id)
        .all()
    )
    with_orders = len(counts)
    repeat = sum(1 for _, n in counts if n >= 2)
    rate = (repeat / with_orders) if with_orders else 0.0
    return round(rate, 3), with_orders, repeat


def _redemption_rate(db: Session) -> float:
    issued = db.query(func.count(models.RewardCode.id)).scalar() or 0
    if not issued:
        return 0.0
    redeemed = (
        db.query(func.count(models.RewardCode.id))
        .filter(models.RewardCode.redeemed.is_(True))
        .scalar()
        or 0
    )
    return round(redeemed / issued, 3)


def _lapsed_customers(db: Session) -> list[schemas.LapsedCustomerOut]:
    """Customers whose last visit (latest order, else sign-up) was over
    30 days ago."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    out: list[schemas.LapsedCustomerOut] = []
    for customer in db.query(models.Customer).all():
        last_order = (
            db.query(func.max(models.Order.created_at))
            .filter(models.Order.customer_id == customer.id)
            .scalar()
        )
        last_visit = _aware(last_order) or _aware(customer.created_at)
        if last_visit is None or last_visit >= cutoff:
            continue
        out.append(
            schemas.LapsedCustomerOut(
                id=customer.id,
                name=customer.name,
                phone=customer.phone,
                email=customer.email,
                last_visit=last_visit,
                days_since_last_visit=(now - last_visit).days,
            )
        )
    out.sort(key=lambda c: c.days_since_last_visit, reverse=True)
    return out


@automation_router.post("/run-due", response_model=schemas.RunDueResponse)
def run_due(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    created = automation.process_due(db)
    return schemas.RunDueResponse(
        processed=len(created), messages=[_outbox_row(m) for m in created]
    )


@router.post("/login", response_model=schemas.AdminLoginResponse)
def login(body: schemas.AdminLoginRequest):
    if body.username != auth.ADMIN_USERNAME or body.password != auth.ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Wrong username or password")
    return schemas.AdminLoginResponse(
        token=auth.create_token(body.username), username=body.username
    )


@router.get("/stats", response_model=schemas.StatsOut)
def stats(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    total_customers = db.query(func.count(models.Customer.id)).scalar() or 0
    codes_issued = db.query(func.count(models.RewardCode.id)).scalar() or 0
    codes_redeemed = (
        db.query(func.count(models.RewardCode.id))
        .filter(models.RewardCode.redeemed.is_(True))
        .scalar()
        or 0
    )
    total_orders = db.query(func.count(models.Order.id)).scalar() or 0
    total_revenue = db.query(func.coalesce(func.sum(models.Order.total), 0.0)).scalar() or 0.0
    repeat_visits = (
        db.query(models.Order.customer_id)
        .filter(models.Order.customer_id.is_not(None))
        .group_by(models.Order.customer_id)
        .having(func.count(models.Order.id) >= 2)
        .count()
    )
    referrals = (
        db.query(func.count(models.Customer.id))
        .filter(models.Customer.referred_by_id.is_not(None))
        .scalar()
        or 0
    )
    pending = (
        db.query(func.count(models.OutboxMessage.id))
        .filter(models.OutboxMessage.status == "queued")
        .scalar()
        or 0
    )
    avg_rating = db.query(func.avg(models.Feedback.rating)).scalar()
    repeat_rate, with_orders, repeat = _repeat_visit_rate(db)
    return schemas.StatsOut(
        total_customers=total_customers,
        codes_issued=codes_issued,
        codes_redeemed=codes_redeemed,
        total_orders=total_orders,
        total_revenue=round(float(total_revenue), 2),
        repeat_visits=repeat_visits,
        referrals=referrals,
        pending_messages=pending,
        avg_rating=round(float(avg_rating), 1) if avg_rating else None,
        repeat_visit_rate=repeat_rate,
        redemption_rate=_redemption_rate(db),
    )


@router.get("/insights", response_model=schemas.InsightsOut)
def insights(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    repeat_rate, with_orders, repeat = _repeat_visit_rate(db)
    return schemas.InsightsOut(
        repeat_visit_rate=repeat_rate,
        redemption_rate=_redemption_rate(db),
        customers_with_orders=with_orders,
        repeat_customers=repeat,
        lapsed_customers=_lapsed_customers(db),
    )


@router.post("/customers/{customer_id}/win-back", response_model=schemas.OutboxOut)
def win_back(
    customer_id: int,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    customer = db.query(models.Customer).filter_by(id=customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    restaurant = (
        db.query(models.Restaurant)
        .filter_by(id=customer.restaurant_id)
        .first()
    )
    message = automation.queue_win_back(db, restaurant, customer)
    return _outbox_row(message)


@router.get("/settings", response_model=schemas.SettingsOut)
def get_settings(
    db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)
):
    restaurant = db.query(models.Restaurant).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return schemas.SettingsOut(
        messaging_channel=restaurant.messaging_channel or "sms",
        birthday_template=restaurant.birthday_template
        or models.DEFAULT_BIRTHDAY_TEMPLATE,
        reminder_template=restaurant.reminder_template
        or models.DEFAULT_REMINDER_TEMPLATE,
        review_link=restaurant.review_link,
        offer_text=restaurant.offer_text,
    )


@router.put("/settings", response_model=schemas.SettingsOut)
def update_settings(
    body: schemas.SettingsUpdate,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    restaurant = db.query(models.Restaurant).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    data = body.model_dump(exclude_unset=True)
    if "messaging_channel" in data and data["messaging_channel"] not in (
        "sms",
        "whatsapp",
        "email",
    ):
        raise HTTPException(
            status_code=400,
            detail="messaging_channel must be sms, whatsapp or email",
        )
    for key, value in data.items():
        setattr(restaurant, key, value)
    db.commit()
    db.refresh(restaurant)
    return schemas.SettingsOut(
        messaging_channel=restaurant.messaging_channel or "sms",
        birthday_template=restaurant.birthday_template
        or models.DEFAULT_BIRTHDAY_TEMPLATE,
        reminder_template=restaurant.reminder_template
        or models.DEFAULT_REMINDER_TEMPLATE,
        review_link=restaurant.review_link,
        offer_text=restaurant.offer_text,
    )


@router.get("/menu", response_model=list[schemas.MenuItemOut])
def list_menu(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    items = db.query(models.MenuItem).order_by(models.MenuItem.category, models.MenuItem.name).all()
    return [schemas.MenuItemOut.model_validate(i) for i in items]


@router.post("/menu", response_model=schemas.MenuItemOut)
def create_menu_item(
    body: schemas.MenuItemCreate,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    restaurant = db.query(models.Restaurant).first()
    item = models.MenuItem(restaurant_id=restaurant.id, **body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return schemas.MenuItemOut.model_validate(item)


@router.put("/menu/{item_id}", response_model=schemas.MenuItemOut)
def update_menu_item(
    item_id: int,
    body: schemas.MenuItemUpdate,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    item = db.query(models.MenuItem).filter_by(id=item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return schemas.MenuItemOut.model_validate(item)


@router.post("/menu/{item_id}/photo", response_model=schemas.MenuItemOut)
async def upload_menu_photo(
    item_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    item = db.query(models.MenuItem).filter_by(id=item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_PHOTO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Photo must be a JPG, PNG, WebP or GIF file",
        )
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Photo must be under 5 MB")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = f"{item_id}_{secrets.token_hex(6)}{ext}"
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as out:
        out.write(data)
    item.image_url = f"/uploads/{filename}"
    db.commit()
    db.refresh(item)
    return schemas.MenuItemOut.model_validate(item)


@router.delete("/menu/{item_id}")
def delete_menu_item(
    item_id: int,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    item = db.query(models.MenuItem).filter_by(id=item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": item_id}


@router.get("/customers/export")
def export_customers(
    db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)
):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "name",
            "phone",
            "email",
            "birthday",
            "loyalty_points",
            "referral_code",
            "referred_by_id",
            "created_at",
        ]
    )
    customers = db.query(models.Customer).order_by(models.Customer.created_at).all()
    for c in customers:
        writer.writerow(
            [
                c.name,
                c.phone,
                c.email,
                c.birthday.isoformat() if c.birthday else "",
                c.loyalty_points,
                c.referral_code,
                c.referred_by_id or "",
                c.created_at.isoformat() if c.created_at else "",
            ]
        )
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="customers.csv"'},
    )


@router.get("/customers", response_model=list[schemas.CustomerOut])
def list_customers(
    db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)
):
    customers = db.query(models.Customer).order_by(models.Customer.created_at.desc()).all()
    return [schemas.CustomerOut.model_validate(c) for c in customers]


@router.get("/codes", response_model=list[schemas.RewardCodeOut])
def list_codes(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    codes = db.query(models.RewardCode).order_by(models.RewardCode.issued_at.desc()).all()
    out = []
    for code in codes:
        row = schemas.RewardCodeOut.model_validate(code)
        row.customer_name = code.customer.name if code.customer else None
        out.append(row)
    return out


@router.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    orders = db.query(models.Order).order_by(models.Order.created_at.desc()).all()
    return [schemas.OrderOut.model_validate(o) for o in orders]


@router.post("/orders/{order_id}/advance", response_model=schemas.OrderOut)
def advance_order(
    order_id: int,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    """Move an order one step along the kitchen flow: new -> preparing ->
    ready -> served. The old "placed" status counts as "new"."""
    order = db.query(models.Order).filter_by(id=order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    current = order.status or "new"
    nxt = ORDER_NEXT.get(current)
    if nxt is None:
        raise HTTPException(
            status_code=400, detail=f"Order is already {current}, it cannot advance"
        )
    order.status = nxt
    db.commit()
    db.refresh(order)
    return schemas.OrderOut.model_validate(order)


@router.patch("/orders/{order_id}", response_model=schemas.OrderOut)
def set_order_status(
    order_id: int,
    body: schemas.OrderStatusUpdate,
    db: Session = Depends(get_db),
    _user: str = Depends(auth.verify_token),
):
    if body.status not in ORDER_FLOW:
        raise HTTPException(
            status_code=400,
            detail="status must be one of: new, preparing, ready, served",
        )
    order = db.query(models.Order).filter_by(id=order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    order.status = body.status
    db.commit()
    db.refresh(order)
    return schemas.OrderOut.model_validate(order)


def _outbox_row(message: models.OutboxMessage) -> schemas.OutboxOut:
    row = schemas.OutboxOut.model_validate(message)
    row.customer_name = message.customer.name if message.customer else None
    return row


@router.get("/outbox", response_model=list[schemas.OutboxOut])
def list_outbox(db: Session = Depends(get_db), _user: str = Depends(auth.verify_token)):
    messages = (
        db.query(models.OutboxMessage)
        .order_by(models.OutboxMessage.created_at.desc())
        .all()
    )
    return [_outbox_row(m) for m in messages]


@router.get("/restaurants/{slug}/qr")
def table_qr(slug: str, table: str = "", db: Session = Depends(get_db)):
    """Public QR code image for a table card. No login needed: the code only
    points at the public landing page, so the print page can load it with a
    plain img tag."""
    restaurant = db.query(models.Restaurant).filter_by(slug=slug).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    frontend = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    url = f"{frontend}/r/{slug}"
    if table:
        url += f"?table={table}"
    img = qrcode.make(url)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png")
