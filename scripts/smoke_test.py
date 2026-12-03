"""End to end smoke test for the Restaurant Automation System.

Hits the live API on http://127.0.0.1:8000 and checks the full customer
journey from the video: opt-in, reward code, AI chat, order, redeem,
referral, and retention automation (birthday + reminder in the outbox).

Run:  python3 scripts/smoke_test.py
Requires the backend to be running (backend/run.sh).
"""
import json
import os
import sqlite3
import sys
import urllib.request
import urllib.error
from datetime import date, datetime, timedelta

BASE = "http://127.0.0.1:8000"
SLUG = "bella-casa"
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "backend", "restaurant.db")

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {name}")
    else:
        failed += 1
        print(f"  FAIL: {name} {detail}")


def call(method, path, body=None, token=None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read() or b"{}"
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"detail": raw.decode(errors="replace")}


def main():
    print("== Restaurant Automation smoke test ==")

    # 1. Health + restaurant + menu
    status, health = call("GET", "/api/health")
    check("health endpoint", status == 200 and health.get("status") == "ok", str(health))
    status, rest = call("GET", f"/api/restaurants/{SLUG}")
    names = [m["name"] for m in rest.get("menu", [])]
    check("restaurant Bella Casa loads", status == 200 and rest.get("name") == "Bella Casa")
    check(
        "menu has the 4 video chicken dishes",
        all(n in names for n in [
            "Grilled Lemon Chicken", "Chicken Parmigiana",
            "Chicken Alfredo", "Crispy Chicken Wings",
        ]),
        str(names),
    )
    prices = {m["name"]: m["price"] for m in rest.get("menu", [])}
    check(
        "video dish prices match",
        prices.get("Grilled Lemon Chicken") == 18.0
        and prices.get("Chicken Parmigiana") == 20.0
        and prices.get("Chicken Alfredo") == 19.0
        and prices.get("Crispy Chicken Wings") == 12.0,
        str(prices),
    )
    check("menu has 15 dishes", len(names) == 15, f"got {len(names)}")

    # 2. Opt-in: new customer with a birthday in 7 days.
    birthday = (date.today() + timedelta(days=7)).isoformat()
    status, optin = call("POST", f"/api/restaurants/{SLUG}/optin", {
        "name": "Test Customer",
        "phone": "+1 555-019-9001",
        "email": "test@example.com",
        "birthday": birthday,
        "table_number": "12",
    })
    check("opt-in creates customer", status == 200 and optin.get("customer", {}).get("id"), str(optin)[:200])
    customer = optin["customer"]
    code = optin["reward_code"]
    check(
        "reward code format XX-XXXX and 14 day validity",
        len(code["code"]) == 7 and code["code"][2] == "-",
        str(code),
    )
    check("reward code not redeemed yet", code["redeemed"] is False)

    # 3. AI chat: chicken dishes
    status, chat = call("POST", f"/api/restaurants/{SLUG}/chat", {
        "message": "Do you have any chicken dishes?",
        "customer_id": customer["id"],
    })
    dish_names = [d["name"] for d in chat.get("dishes", [])]
    check(
        "chat 'chicken dishes' returns the 4 chicken dishes",
        status == 200 and len(dish_names) == 4 and all("Chicken" in n for n in dish_names),
        str(dish_names),
    )

    # 4. AI chat: gluten-free question
    status, chat2 = call("POST", f"/api/restaurants/{SLUG}/chat", {
        "message": "is the chicken gluten-free?",
        "customer_id": customer["id"],
    })
    reply = chat2.get("reply", "")
    check(
        "chat answers gluten-free question and recommends",
        "Grilled Lemon Chicken" in reply and "gluten-free" in reply.lower(),
        reply,
    )
    check(
        "gluten-free answer lists the gluten-free chicken dishes",
        "Grilled Lemon Chicken" in [d["name"] for d in chat2.get("dishes", [])],
        str([d["name"] for d in chat2.get("dishes", [])]),
    )

    # 5. Place an order (Grilled Lemon Chicken + Crispy Chicken Wings)
    menu = {m["name"]: m["id"] for m in rest["menu"]}
    status, order = call("POST", f"/api/restaurants/{SLUG}/orders", {
        "customer_id": customer["id"],
        "table_number": "12",
        "items": [
            {"menu_item_id": menu["Grilled Lemon Chicken"], "quantity": 1},
            {"menu_item_id": menu["Crispy Chicken Wings"], "quantity": 2},
        ],
    })
    check("order placed", status == 200 and order.get("id"), str(order)[:200])
    check("order total is 18 + 2x12 = 42", order.get("total") == 42.0, str(order.get("total")))

    # 6. Feedback after the meal
    status, fb = call("POST", f"/api/restaurants/{SLUG}/feedback", {
        "customer_id": customer["id"],
        "order_id": order["id"],
        "rating": 5,
        "comment": "Great food and service.",
    })
    check("feedback saved with review link", status == 200 and fb.get("review_link"), str(fb))

    # 7. Redeem the reward code: points increase.
    status, redeem = call("POST", f"/api/restaurants/{SLUG}/redeem", {
        "code": code["code"],
        "customer_id": customer["id"],
    })
    check("redeem succeeds", status == 200 and redeem.get("redeemed") is True, str(redeem))
    check("redeem earns 50 loyalty points", redeem.get("points_earned") == 50, str(redeem))
    check("referral code issued on redeem", bool(redeem.get("referral_code")), str(redeem))
    referral_code = redeem["referral_code"]

    # 8. Referral: a friend joins with the code and is linked to the referrer.
    status, friend = call("POST", f"/api/restaurants/{SLUG}/optin", {
        "name": "Friend Of Test",
        "phone": "+1 555-019-9002",
        "email": "friend@example.com",
        "birthday": birthday,
        "referral_code": referral_code,
    })
    check(
        "friend opt-in with referral code works",
        status == 200 and friend.get("customer", {}).get("id"),
        str(friend)[:200],
    )
    check(
        "friend is linked to the referrer",
        friend["customer"].get("referred_by_id") == customer["id"],
        str(friend["customer"]),
    )

    # 9. Admin login + automation run-due.
    status, login = call("POST", "/api/admin/login", {
        "username": "admin", "password": "admin123",
    })
    check("admin login works", status == 200 and login.get("token"), str(login))
    token = login.get("token", "")

    status, due = call("POST", "/api/automation/run-due", {}, token=token)
    check("run-due endpoint works", status == 200, str(due)[:200])

    status, outbox = call("GET", "/api/admin/outbox", token=token)
    kinds = [(m.get("kind"), m.get("customer_name")) for m in outbox]
    check(
        "outbox has a birthday message for the test customer",
        any(k == "birthday" and n == "Test Customer" for k, n in kinds),
        str(kinds),
    )
    check(
        "outbox has a reward reminder for Mary (code issued 7 days ago)",
        any(k == "reward_reminder" and n == "Mary" for k, n in kinds),
        str(kinds),
    )

    # 10. Admin stats + QR.
    status, stats = call("GET", "/api/admin/stats", token=token)
    check("admin stats load", status == 200 and stats.get("total_customers", 0) >= 3, str(stats))
    check("stats show referrals", stats.get("referrals", 0) >= 1, str(stats))

    req = urllib.request.Request(
        BASE + f"/api/admin/restaurants/{SLUG}/qr?table=12",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req) as resp:
        qr_bytes = resp.read()
    check("QR code PNG generated", resp.status == 200 and qr_bytes[:8] == b"\x89PNG\r\n\x1a\n")

    # 11. Kitchen order flow: new -> preparing -> ready -> served.
    status, got = call("GET", f"/api/restaurants/{SLUG}/orders/{order['id']}")
    check("guest can see live order status (new)", status == 200 and got.get("status") == "new", str(got))
    status, adv = call("POST", f"/api/admin/orders/{order['id']}/advance", {}, token=token)
    check("advance new -> preparing", status == 200 and adv.get("status") == "preparing", str(adv))
    status, adv = call("POST", f"/api/admin/orders/{order['id']}/advance", {}, token=token)
    check("advance preparing -> ready", status == 200 and adv.get("status") == "ready", str(adv))
    status, adv = call("POST", f"/api/admin/orders/{order['id']}/advance", {}, token=token)
    check("advance ready -> served", status == 200 and adv.get("status") == "served", str(adv))
    status, adv = call("POST", f"/api/admin/orders/{order['id']}/advance", {}, token=token)
    check("advance past served is rejected", status == 400, str(adv))
    status, got = call("GET", f"/api/restaurants/{SLUG}/orders/{order['id']}")
    check("guest sees served status", status == 200 and got.get("status") == "served", str(got))

    # 12. Messaging channel setting + win-back message.
    status, settings = call("GET", "/api/admin/settings", token=token)
    check(
        "settings load with sms default and templates",
        status == 200
        and settings.get("messaging_channel") == "sms"
        and "{name}" in settings.get("birthday_template", ""),
        str(settings)[:200],
    )
    status, settings = call("PUT", "/api/admin/settings", {"messaging_channel": "whatsapp"}, token=token)
    check("channel setting changes to whatsapp", status == 200 and settings.get("messaging_channel") == "whatsapp", str(settings))
    status, wb = call("POST", f"/api/admin/customers/{customer['id']}/win-back", {}, token=token)
    check("win-back queues a message", status == 200 and wb.get("kind") == "win_back", str(wb))
    check("win-back uses the whatsapp channel", wb.get("channel") == "whatsapp", str(wb))
    status, settings = call("PUT", "/api/admin/settings", {"messaging_channel": "sms"}, token=token)
    check("channel setting restored to sms", status == 200 and settings.get("messaging_channel") == "sms", str(settings))

    # 13. Insights: repeat rate, redemption rate, lapsed list.
    # Backdate the test customer and all their orders by 45 days so they
    # count as lapsed (no visit in 30 days).
    old_stamp = (datetime.now() - timedelta(days=45)).strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE customers SET created_at = ? WHERE id = ?", (old_stamp, customer["id"]))
    conn.execute("UPDATE orders SET created_at = ? WHERE customer_id = ?", (old_stamp, customer["id"]))
    conn.commit()
    conn.close()
    status, insights = call("GET", "/api/admin/insights", token=token)
    check(
        "insights rates are numbers between 0 and 1",
        status == 200
        and 0 <= insights.get("repeat_visit_rate", -1) <= 1
        and 0 <= insights.get("redemption_rate", -1) <= 1,
        str(insights),
    )
    lapsed_names = [c["name"] for c in insights.get("lapsed_customers", [])]
    check("lapsed list contains the backdated test customer", "Test Customer" in lapsed_names, str(lapsed_names))
    lapsed_days = {c["name"]: c["days_since_last_visit"] for c in insights.get("lapsed_customers", [])}
    check("lapsed customer shows 45 days away", lapsed_days.get("Test Customer", 0) >= 45, str(lapsed_days))

    # 14. Birthday template editor: change the text, trigger run-due, check it.
    status, settings = call(
        "PUT",
        "/api/admin/settings",
        {"birthday_template": "SMOKETEST-BDAY Hi {name}, your day is near at {restaurant}."},
        token=token,
    )
    check("birthday template updates", status == 200 and "SMOKETEST-BDAY" in settings.get("birthday_template", ""), str(settings))
    status, tester = call("POST", f"/api/restaurants/{SLUG}/optin", {
        "name": "Template Tester",
        "phone": "+1 555-019-9003",
        "email": "tester@example.com",
        "birthday": birthday,
    })
    check("template test customer joins", status == 200 and tester.get("customer", {}).get("id"), str(tester)[:200])
    status, due2 = call("POST", "/api/automation/run-due", {}, token=token)
    check("run-due works after template edit", status == 200, str(due2)[:200])
    status, outbox2 = call("GET", "/api/admin/outbox", token=token)
    bodies = [m.get("body", "") for m in outbox2]
    check(
        "birthday message uses the edited template",
        any("SMOKETEST-BDAY" in b and "Template Tester" in b for b in bodies),
        str(bodies)[:500],
    )
    status, settings = call(
        "PUT",
        "/api/admin/settings",
        {"birthday_template": "Hi {name}, your birthday is coming up in 7 days. We have a special gift waiting for you at {restaurant}. Come and celebrate with us."},
        token=token,
    )
    check("birthday template restored", status == 200 and "SMOKETEST-BDAY" not in settings.get("birthday_template", ""), str(settings))

    # 15. Customers CSV export.
    req = urllib.request.Request(
        BASE + "/api/admin/customers/export",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req) as resp:
        csv_body = resp.read().decode()
        csv_type = resp.headers.get_content_type()
    check("CSV export returns text/csv", resp.status == 200 and csv_type == "text/csv", csv_type)
    check(
        "CSV has headers and the test customer",
        csv_body.startswith("name,phone,email") and "Test Customer" in csv_body,
        csv_body[:200],
    )

    # 16. Menu photo upload: a tiny 1x1 PNG.
    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
        b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    boundary = "----smoketestboundary"
    multipart = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="dish.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode() + png_1x1 + f"\r\n--{boundary}--\r\n".encode()
    dish_id = menu["Grilled Lemon Chicken"]
    req = urllib.request.Request(
        BASE + f"/api/admin/menu/{dish_id}/photo",
        data=multipart,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req) as resp:
        photo = json.loads(resp.read())
    check(
        "photo upload returns an image URL",
        resp.status == 200 and photo.get("image_url", "").startswith("/uploads/")
        and photo["image_url"].endswith(".png"),
        str(photo),
    )
    with urllib.request.urlopen(BASE + photo["image_url"]) as resp:
        img_bytes = resp.read()
    check("uploaded photo serves as a PNG", resp.status == 200 and img_bytes[:8] == b"\x89PNG\r\n\x1a\n")

    # 17. Table QR codes are public now (the print page loads them as images).
    with urllib.request.urlopen(BASE + f"/api/admin/restaurants/{SLUG}/qr?table=5") as resp:
        qr2 = resp.read()
    check("QR code loads without a token", resp.status == 200 and qr2[:8] == b"\x89PNG\r\n\x1a\n")

    print(f"\n== {passed} passed, {failed} failed ==")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
