"""Public API: landing, opt-in, AI chat menu, orders, redeem, feedback."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import ai_chat, automation, models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/restaurants", tags=["public"])


def _get_restaurant(db: Session, slug: str) -> models.Restaurant:
    restaurant = db.query(models.Restaurant).filter_by(slug=slug).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


@router.get("/{slug}", response_model=schemas.RestaurantOut)
def get_restaurant(slug: str, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    menu = (
        db.query(models.MenuItem)
        .filter(models.MenuItem.restaurant_id == restaurant.id)
        .filter(models.MenuItem.available.is_(True))
        .all()
    )
    out = schemas.RestaurantOut.model_validate(restaurant)
    out.menu = [schemas.MenuItemOut.model_validate(m) for m in menu]
    return out


@router.get("/{slug}/menu", response_model=list[schemas.MenuItemOut])
def get_menu(slug: str, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    items = (
        db.query(models.MenuItem)
        .filter(models.MenuItem.restaurant_id == restaurant.id)
        .filter(models.MenuItem.available.is_(True))
        .all()
    )
    return [schemas.MenuItemOut.model_validate(i) for i in items]


@router.post("/{slug}/optin", response_model=schemas.OptInResponse)
def opt_in(slug: str, body: schemas.OptInRequest, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)

    referrer = None
    if body.referral_code:
        referrer = (
            db.query(models.Customer)
            .filter(models.Customer.referral_code == body.referral_code)
            .filter(models.Customer.restaurant_id == restaurant.id)
            .first()
        )
        if not referrer:
            raise HTTPException(status_code=400, detail="Referral code not found")

    existing = (
        db.query(models.Customer)
        .filter(models.Customer.restaurant_id == restaurant.id)
        .filter(models.Customer.phone == body.phone)
        .first()
    )
    if existing:
        customer = existing
        customer.name = body.name
        customer.email = body.email
        if body.birthday:
            customer.birthday = body.birthday
        db.commit()
        db.refresh(customer)
    else:
        customer = models.Customer(
            restaurant_id=restaurant.id,
            name=body.name,
            phone=body.phone,
            email=body.email,
            birthday=body.birthday,
            referral_code=automation.generate_referral_code(db, body.name),
            referred_by_id=referrer.id if referrer else None,
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)

    # One welcome code per customer; reuse the active one if it exists.
    active = (
        db.query(models.RewardCode)
        .filter(models.RewardCode.customer_id == customer.id)
        .filter(models.RewardCode.kind == "welcome")
        .filter(models.RewardCode.redeemed.is_(False))
        .order_by(models.RewardCode.issued_at.desc())
        .first()
    )
    if active:
        code = active
    else:
        code = automation.issue_reward_code(db, customer, kind="welcome")

    return schemas.OptInResponse(
        customer=schemas.CustomerOut.model_validate(customer),
        reward_code=schemas.RewardCodeOut.model_validate(code),
        message=(
            "Welcome. Your free appetizer reward is ready, valid for 14 days. "
            "Show the code on your next visit."
        ),
    )


@router.get("/{slug}/customer/{customer_id}", response_model=schemas.CustomerOut)
def get_customer(slug: str, customer_id: int, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    customer = (
        db.query(models.Customer)
        .filter(models.Customer.id == customer_id)
        .filter(models.Customer.restaurant_id == restaurant.id)
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return schemas.CustomerOut.model_validate(customer)


@router.get(
    "/{slug}/customer/{customer_id}/codes",
    response_model=list[schemas.RewardCodeOut],
)
def get_customer_codes(slug: str, customer_id: int, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    codes = (
        db.query(models.RewardCode)
        .filter(models.RewardCode.customer_id == customer_id)
        .order_by(models.RewardCode.issued_at.desc())
        .all()
    )
    out = []
    for code in codes:
        row = schemas.RewardCodeOut.model_validate(code)
        row.customer_name = code.customer.name if code.customer else None
        out.append(row)
    return out


@router.post("/{slug}/chat", response_model=schemas.ChatResponse)
def chat(slug: str, body: schemas.ChatRequest, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    reply, dishes, intent = ai_chat.answer(db, restaurant.id, body.message)
    return schemas.ChatResponse(
        reply=reply,
        dishes=[schemas.MenuItemOut.model_validate(d) for d in dishes],
        intent=intent,
    )


@router.post("/{slug}/orders", response_model=schemas.OrderOut)
def place_order(slug: str, body: schemas.OrderRequest, db: Session = Depends(get_db)):
    restaurant = _get_restaurant(db, slug)
    total = 0.0
    items_out = []
    for req in body.items:
        item = (
            db.query(models.MenuItem)
            .filter(models.MenuItem.id == req.menu_item_id)
            .filter(models.MenuItem.restaurant_id == restaurant.id)
            .first()
        )
        if not item:
            raise HTTPException(
                status_code=400, detail=f"Menu item {req.menu_item_id} not found"
            )
        total += item.price * req.quantity
        items_out.append((item, req.quantity))

    order = models.Order(
        restaurant_id=restaurant.id,
        customer_id=body.customer_id,
        table_number=body.table_number,
        total=round(total, 2),
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    for item, qty in items_out:
        db.add(
            models.OrderItem(
                order_id=order.id,
                menu_item_id=item.id,
                name=item.name,
                price=item.price,
                quantity=qty,
            )
        )
    db.commit()
    db.refresh(order)
    return schemas.OrderOut.model_validate(order)


@router.get("/{slug}/orders/{order_id}", response_model=schemas.OrderOut)
def get_order_status(slug: str, order_id: int, db: Session = Depends(get_db)):
    """Live kitchen status for one order, polled by the guest's order page."""
    restaurant = _get_restaurant(db, slug)
    order = (
        db.query(models.Order)
        .filter(models.Order.id == order_id)
        .filter(models.Order.restaurant_id == restaurant.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return schemas.OrderOut.model_validate(order)


@router.post("/{slug}/redeem", response_model=schemas.RedeemResponse)
def redeem(slug: str, body: schemas.RedeemRequest, db: Session = Depends(get_db)):
    from datetime import datetime, timezone

    restaurant = _get_restaurant(db, slug)
    code = (
        db.query(models.RewardCode)
        .filter(models.RewardCode.code == body.code.strip().upper())
        .first()
    )
    if not code:
        raise HTTPException(status_code=404, detail="Reward code not found")
    if code.customer.restaurant_id != restaurant.id:
        raise HTTPException(status_code=404, detail="Reward code not found")
    if code.redeemed:
        raise HTTPException(status_code=400, detail="This reward was already redeemed")
    now = datetime.now(timezone.utc)
    expires = code.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if now >= expires:
        raise HTTPException(status_code=400, detail="This reward has expired")

    code.redeemed = True
    code.redeemed_at = now
    customer = code.customer
    customer.loyalty_points += automation.REDEEM_POINTS
    db.commit()
    db.refresh(code)
    db.refresh(customer)

    return schemas.RedeemResponse(
        code=code.code,
        redeemed=True,
        points_earned=automation.REDEEM_POINTS,
        loyalty_points=customer.loyalty_points,
        referral_code=customer.referral_code,
        referral_message=(
            "Bring a friend and enjoy a special discount together. "
            f"Share your referral code {customer.referral_code} and your friend "
            "will enter the same journey with a free appetizer of their own."
        ),
        whatsapp_share_url=_whatsapp_share_url(restaurant, customer),
    )


def _whatsapp_share_url(
    restaurant: models.Restaurant, customer: models.Customer
) -> str:
    """WhatsApp share link for the bring-a-friend offer."""
    import os
    from urllib.parse import quote

    frontend = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    join_url = f"{frontend}/r/{restaurant.slug}?ref={customer.referral_code}"
    text = (
        f"Join me at {restaurant.name}. Use my code {customer.referral_code} "
        f"to get a free appetizer on your next visit. {join_url}"
    )
    return f"https://wa.me/?text={quote(text)}"


@router.post("/{slug}/feedback", response_model=schemas.FeedbackOut)
def leave_feedback(
    slug: str, body: schemas.FeedbackRequest, db: Session = Depends(get_db)
):
    restaurant = _get_restaurant(db, slug)
    feedback = models.Feedback(
        restaurant_id=restaurant.id,
        customer_id=body.customer_id,
        order_id=body.order_id,
        rating=body.rating,
        comment=body.comment,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return schemas.FeedbackOut(
        id=feedback.id,
        rating=feedback.rating,
        comment=feedback.comment,
        review_link=restaurant.review_link,
    )
