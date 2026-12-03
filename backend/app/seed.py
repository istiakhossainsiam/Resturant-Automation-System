"""Seed data: restaurant Bella Casa, full menu, and demo customer Mary.

Mary's journey mirrors the video: her reward code was issued 7 days ago, so
it has 7 days left and a reminder is due. Her birthday is 7 days from today,
so a birthday message is due too. Run the smoke test after seeding to see
both messages appear in the outbox.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from . import automation, models


def _utcnow():
    return datetime.now(timezone.utc)


MENU = [
    # The four chicken dishes from the video, exact names and prices.
    {
        "name": "Grilled Lemon Chicken",
        "description": "Herb-marinated, roasted veg",
        "price": 18.0,
        "category": "main",
        "tags": ["gluten-free"],
        "ingredients": ["chicken breast", "lemon", "herbs", "roasted vegetables"],
    },
    {
        "name": "Chicken Parmigiana",
        "description": "Breaded, mozzarella, marinara",
        "price": 20.0,
        "category": "main",
        "tags": [],
        "ingredients": ["chicken breast", "breadcrumbs", "mozzarella", "marinara sauce"],
    },
    {
        "name": "Chicken Alfredo",
        "description": "Fettuccine, parmesan cream",
        "price": 19.0,
        "category": "main",
        "tags": [],
        "ingredients": ["chicken breast", "fettuccine", "parmesan", "cream"],
    },
    {
        "name": "Crispy Chicken Wings",
        "description": "Honey chili glaze, fresh herbs",
        "price": 12.0,
        "category": "starter",
        "tags": ["gluten-free", "spicy"],
        "ingredients": ["chicken wings", "honey", "chili", "fresh herbs"],
    },
    # Extra dishes so the chat can answer dietary and category questions.
    {
        "name": "Bruschetta",
        "description": "Toasted bread, tomato, basil, olive oil",
        "price": 9.0,
        "category": "starter",
        "tags": ["vegetarian"],
        "ingredients": ["bread", "tomato", "basil", "olive oil", "garlic"],
    },
    {
        "name": "Garden Salad",
        "description": "Mixed leaves, cucumber, cherry tomato, house dressing",
        "price": 10.0,
        "category": "starter",
        "tags": ["vegetarian", "vegan", "gluten-free"],
        "ingredients": ["lettuce", "cucumber", "cherry tomato", "olive oil"],
    },
    {
        "name": "Garlic Butter Shrimp",
        "description": "Pan-seared shrimp in garlic butter",
        "price": 16.0,
        "category": "starter",
        "tags": ["gluten-free"],
        "ingredients": ["shrimp", "garlic", "butter", "parsley"],
    },
    {
        "name": "Margherita Pizza",
        "description": "Tomato, mozzarella, fresh basil",
        "price": 15.0,
        "category": "main",
        "tags": ["vegetarian"],
        "ingredients": ["pizza dough", "tomato", "mozzarella", "basil"],
    },
    {
        "name": "Beef Lasagna",
        "description": "Slow-cooked beef ragu, bechamel, parmesan",
        "price": 21.0,
        "category": "main",
        "tags": [],
        "ingredients": ["beef", "pasta sheets", "bechamel", "parmesan", "tomato"],
    },
    {
        "name": "Vegetable Stir Fry",
        "description": "Seasonal vegetables, ginger, soy, jasmine rice",
        "price": 14.0,
        "category": "main",
        "tags": ["vegetarian", "vegan", "gluten-free", "spicy"],
        "ingredients": ["broccoli", "carrot", "pepper", "ginger", "soy sauce", "rice"],
    },
    {
        "name": "Spicy Arrabbiata Pasta",
        "description": "Penne, tomato, chili, garlic, parmesan",
        "price": 16.0,
        "category": "main",
        "tags": ["vegetarian", "spicy"],
        "ingredients": ["penne", "tomato", "chili", "garlic", "parmesan"],
    },
    {
        "name": "Tiramisu",
        "description": "Coffee-soaked sponge, mascarpone, cocoa",
        "price": 8.0,
        "category": "dessert",
        "tags": ["vegetarian"],
        "ingredients": ["coffee", "mascarpone", "cocoa", "sponge"],
    },
    {
        "name": "Chocolate Lava Cake",
        "description": "Warm chocolate cake with a molten centre",
        "price": 9.0,
        "category": "dessert",
        "tags": ["vegetarian"],
        "ingredients": ["chocolate", "butter", "egg", "flour", "sugar"],
    },
    {
        "name": "Fresh Lemonade",
        "description": "Hand-pressed lemons, light sparkling water",
        "price": 5.0,
        "category": "drink",
        "tags": ["vegetarian", "vegan", "gluten-free"],
        "ingredients": ["lemon", "sugar", "sparkling water", "mint"],
    },
    {
        "name": "Iced Tea",
        "description": "Brewed black tea, peach, ice",
        "price": 4.0,
        "category": "drink",
        "tags": ["vegetarian", "vegan", "gluten-free"],
        "ingredients": ["black tea", "peach", "ice"],
    },
]


def seed(db: Session) -> models.Restaurant:
    existing = db.query(models.Restaurant).filter_by(slug="bella-casa").first()
    if existing:
        return existing

    restaurant = models.Restaurant(
        slug="bella-casa",
        name="Bella Casa",
        tagline="Italian comfort food, made to bring you back.",
        review_link="https://www.google.com/maps/search/Bella+Casa+restaurant",
        offer_text="Would you like a free appetizer on your next visit?",
        messaging_channel="sms",
        birthday_template=models.DEFAULT_BIRTHDAY_TEMPLATE,
        reminder_template=models.DEFAULT_REMINDER_TEMPLATE,
    )
    db.add(restaurant)
    db.commit()
    db.refresh(restaurant)

    for item in MENU:
        db.add(models.MenuItem(restaurant_id=restaurant.id, **item))
    db.commit()

    # Demo customer Mary, exactly as in the video.
    today = date.today()
    mary_birthday = today + timedelta(days=7)
    mary = models.Customer(
        restaurant_id=restaurant.id,
        name="Mary",
        phone="+1 555-010-1234",
        email="mary@example.com",
        birthday=mary_birthday,
        loyalty_points=0,
        referral_code=automation.generate_referral_code(db, "Mary"),
    )
    db.add(mary)
    db.commit()
    db.refresh(mary)

    # Her welcome reward was issued 7 days ago, so 7 days remain.
    automation.issue_reward_code(
        db, mary, kind="welcome", issued_at=_utcnow() - timedelta(days=7)
    )

    # Demo lapsed customer: signed up 45 days ago and never ordered, so he
    # shows up in the insights lapsed list right after a fresh seed.
    lapsed = models.Customer(
        restaurant_id=restaurant.id,
        name="Lapsed Lou",
        phone="+1 555-010-9999",
        email="lou@example.com",
        birthday=today + timedelta(days=100),
        loyalty_points=0,
        referral_code=automation.generate_referral_code(db, "Lapsed Lou"),
    )
    db.add(lapsed)
    db.commit()
    db.refresh(lapsed)
    lapsed.created_at = _utcnow() - timedelta(days=45)
    db.commit()
    return restaurant


def ensure_restaurant_defaults(db: Session) -> None:
    """Backfill messaging channel and message templates on restaurants that
    were created before those columns existed."""
    for restaurant in db.query(models.Restaurant).all():
        changed = False
        if not restaurant.messaging_channel:
            restaurant.messaging_channel = "sms"
            changed = True
        if not restaurant.birthday_template:
            restaurant.birthday_template = models.DEFAULT_BIRTHDAY_TEMPLATE
            changed = True
        if not restaurant.reminder_template:
            restaurant.reminder_template = models.DEFAULT_REMINDER_TEMPLATE
            changed = True
        if changed:
            db.add(restaurant)
    db.commit()
