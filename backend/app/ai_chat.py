"""Local AI chat menu: a keyword and tag matcher over the menu database.

No external API key is used. The matcher scores dishes by keyword hits in the
name, category, dietary tags, ingredients and description, and understands
dietary questions such as "is the chicken gluten-free?" so it can answer from
the menu data and recommend a matching dish.
"""
import re
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from . import models

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "do", "does", "did", "you",
    "have", "has", "had", "any", "some", "what", "which", "who", "whom",
    "whose", "when", "where", "why", "how", "can", "could", "would", "should",
    "please", "me", "my", "i", "we", "us", "it", "its", "in", "on", "at",
    "for", "of", "to", "with", "and", "or", "not", "no", "yes", "get", "give",
    "show", "list", "tell", "about", "there", "here", "your", "yours", "want",
    "like", "need", "looking", "find", "recommend", "suggest", "best",
}

CATEGORY_WORDS = {
    "starter": "starter",
    "starters": "starter",
    "appetizer": "starter",
    "appetizers": "starter",
    "main": "main",
    "mains": "main",
    "entree": "main",
    "entrees": "main",
    "dessert": "dessert",
    "desserts": "dessert",
    "sweet": "dessert",
    "drink": "drink",
    "drinks": "drink",
    "beverage": "drink",
    "beverages": "drink",
}

DIETARY_WORDS = {
    "gluten-free": "gluten-free",
    "gluten free": "gluten-free",
    "glutenfree": "gluten-free",
    "vegetarian": "vegetarian",
    "veg": "vegetarian",
    "vegan": "vegan",
    "spicy": "spicy",
    "hot": "spicy",
    "halal": "halal",
    "dairy-free": "dairy-free",
    "dairy free": "dairy-free",
    "nut-free": "nut-free",
    "nut free": "nut-free",
}


def _tokens(text: str) -> List[str]:
    text = text.lower()
    for phrase in ("gluten-free", "gluten free", "dairy-free", "dairy free",
                   "nut-free", "nut free"):
        text = text.replace(phrase, phrase.replace(" ", "-"))
    words = re.findall(r"[a-z0-9][a-z0-9\-]*", text)
    return [w for w in words if w not in STOPWORDS]


def _score_item(item: models.MenuItem, tokens: List[str]) -> float:
    name = item.name.lower()
    category = (item.category or "").lower()
    description = (item.description or "").lower()
    tags = [t.lower() for t in (item.tags or [])]
    ingredients = [i.lower() for i in (item.ingredients or [])]
    score = 0.0
    for token in tokens:
        if token in name:
            score += 4.0
        if token == category or token in CATEGORY_WORDS and CATEGORY_WORDS[token] == category:
            score += 2.5
        if token in tags:
            score += 3.0
        for ingredient in ingredients:
            if token in ingredient:
                score += 2.0
                break
        if token in description:
            score += 1.0
    return score


def _find_dish_by_name(items: List[models.MenuItem], text: str) -> Optional[models.MenuItem]:
    """Find a dish mentioned by name, longest name first."""
    lowered = text.lower()
    for item in sorted(items, key=lambda i: -len(i.name)):
        if item.name.lower() in lowered:
            return item
    return None


def answer(
    db: Session,
    restaurant_id: int,
    message: str,
) -> Tuple[str, List[models.MenuItem], str]:
    """Answer a customer chat message. Returns (reply, dishes, intent)."""
    text = message.strip()
    lowered = text.lower()
    items = (
        db.query(models.MenuItem)
        .filter(models.MenuItem.restaurant_id == restaurant_id)
        .filter(models.MenuItem.available.is_(True))
        .all()
    )
    if not items:
        return ("Our menu is being updated right now, please ask a member of staff.",
                [], "general")

    tokens = _tokens(text)

    # Greeting
    if re.match(r"^(hi|hello|hey|good (morning|afternoon|evening))\b", lowered):
        mains = [i for i in items if i.category == "main"][:4]
        reply = (
            "Hello, and welcome to our table. I can help you find a dish, "
            "check ingredients, or filter by dietary needs. Try asking for "
            "chicken dishes, starters, desserts, or something gluten-free. "
            "Here are a few of our most popular mains to start with."
        )
        return reply, mains, "greeting"

    # Dietary question about a named dish: "is the chicken gluten-free?"
    diet_match = None
    for phrase, tag in DIETARY_WORDS.items():
        if phrase in lowered:
            diet_match = tag
            break

    named = _find_dish_by_name(items, text)
    is_question = any(w in lowered for w in (" is ", " are ", " does ", " do ", "?", "contain", "contains"))

    if diet_match and is_question:
        if named:
            has_tag = diet_match in [t.lower() for t in (named.tags or [])]
            if has_tag:
                reply = (
                    f"Yes, the {named.name} is {diet_match}. "
                    f"It is made with {', '.join(named.ingredients) if named.ingredients else 'fresh ingredients'}. "
                    f"It costs ${named.price:.2f}."
                )
            else:
                reply = (
                    f"No, the {named.name} is not {diet_match}. "
                    f"It contains {', '.join(named.ingredients) if named.ingredients else 'ingredients that do not fit that diet'}. "
                )
            # Recommend a matching option in the same food family.
            family = named.name.split()[0].lower()
            options = [
                i for i in items
                if diet_match in [t.lower() for t in (i.tags or [])]
                and i.id != named.id
                and (family in i.name.lower() or family in (i.description or "").lower()
                     or any(family in ing.lower() for ing in (i.ingredients or [])))
            ]
            if not options:
                options = [
                    i for i in items
                    if diet_match in [t.lower() for t in (i.tags or [])]
                    and i.id != named.id
                ]
            if options:
                pick = options[0]
                reply += (
                    f" A good {diet_match} option is the {pick.name} "
                    f"at ${pick.price:.2f}."
                )
                return reply, [named, pick], "dietary_question"
            return reply, [named], "dietary_question"

        # No named dish: if a food family word is present (e.g. "chicken"),
        # answer dish by dish for that family, then recommend a matching one.
        family_items = []
        for token in tokens:
            group = [i for i in items if token in i.name.lower().split()]
            if len(group) >= 2:
                family_items = group
                break
        if family_items:
            good = [i for i in family_items if diet_match in [t.lower() for t in (i.tags or [])]]
            bad = [i for i in family_items if i not in good]
            parts = []
            if good:
                parts.append(
                    "Yes, " + ", ".join(f"the {i.name}" for i in good) + f" {'is' if len(good) == 1 else 'are'} {diet_match}."
                )
            if bad:
                parts.append(
                    "The " + ", ".join(i.name for i in bad) + f" {'is' if len(bad) == 1 else 'are'} not {diet_match}."
                )
            reply = " ".join(parts)
            if good:
                pick = good[0]
                reply += (
                    f" A good {diet_match} option is the {pick.name} "
                    f"at ${pick.price:.2f}. {pick.description}"
                )
                return reply, good, "dietary_question"
            return reply, family_items, "dietary_question"

        # No named dish and no family word: list everything with that tag.
        options = [i for i in items if diet_match in [t.lower() for t in (i.tags or [])]]
        if options:
            names = ", ".join(f"{i.name} (${i.price:.2f})" for i in options)
            reply = (
                f"Here are our {diet_match} dishes: {names}. "
                f"Tap add on any dish to put it in your order."
            )
            return reply, options, "dietary_list"
        reply = (
            f"Sorry, we do not have any {diet_match} dishes on the menu right now. "
            "Our Garden Salad and Vegetable Stir Fry are the closest vegetarian choices."
        )
        return reply, [], "dietary_list"

    # "How much is X?" price question
    if named and any(w in lowered for w in ("price", "cost", "much", "how much")):
        reply = f"The {named.name} costs ${named.price:.2f}. {named.description}"
        return reply, [named], "price"

    # Recommendation request
    if any(w in lowered for w in ("recommend", "suggest", "popular", "best", "favourite", "favorite")):
        scored = sorted(items, key=lambda i: (i.category == "main", i.price), reverse=True)
        pick = scored[0]
        reply = (
            f"Our most loved dish is the {pick.name} at ${pick.price:.2f}. "
            f"{pick.description} "
            "Would you like to add it to your order?"
        )
        return reply, [pick], "recommendation"

    # Category or keyword listing: score every dish and return the matches.
    scored = [(item, _score_item(item, tokens)) for item in items]
    scored = [(i, s) for i, s in scored if s > 0]
    scored.sort(key=lambda pair: -pair[1])

    if scored:
        top = [i for i, _ in scored]
        category_hit = None
        for token in tokens:
            if token in CATEGORY_WORDS:
                category_hit = CATEGORY_WORDS[token]
                break
        if category_hit:
            reply = f"Here are our {category_hit}s:"
        elif diet_match:
            reply = f"Here are our {diet_match} dishes:"
        else:
            key = tokens[0] if tokens else "menu"
            reply = f"Here is what we have for {key}:"
        return reply, top, "listing"

    # Fallback
    reply = (
        "I can help you find dishes by type, for example chicken dishes, "
        "starters, desserts or drinks, and I can check dietary needs such as "
        "gluten-free or vegetarian. What would you like?"
    )
    return reply, [], "general"
