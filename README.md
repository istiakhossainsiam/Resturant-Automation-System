# Restaurant Automation System

A complete customer journey system for restaurants, built from the TikTok
video by @telo.tree (a system the video's creator sells for $2,000). One QR
scan turns a first-time guest into a repeat customer: a free appetizer offer,
an AI chat menu, an order, a Google review ask, birthday and reminder texts,
loyalty points, and bring-a-friend referrals.

No external AI or SMS provider is needed. The chat menu is a local matcher
over the menu database, and messages go to a simulated outbox until you plug
in real Twilio or SendGrid keys.

## What it does

1. **QR code on the table.** The guest scans it and sees an opt-in offer for
   a free appetizer on their next visit. They enter name, phone, email and
   birthday, and the system issues a unique reward code valid 14 days
   (format like `MJ-7SY4`).
2. **AI chat menu.** Instead of a static menu, the guest chats. "Do you have
   any chicken dishes?" lists the matching dishes with prices and add
   buttons. "Is the chicken gluten-free?" is answered from the menu data,
   with a gluten-free recommendation. Guests add dishes and place an order
   with their table number.
3. **Post-meal feedback.** After the order, the system asks how the
   experience was and invites a Google review (configurable link per
   restaurant).
4. **Retention automation.** 7 days before a birthday, the guest gets a
   birthday text. If a reward is still unredeemed 7 days after it was
   issued, the guest gets a reminder ("we still owe you that free
   appetizer, your reward is available for another 7 days"). A background
   scheduler runs this every 30 minutes, and an admin can also trigger it
   on demand with `POST /api/automation/run-due`.
5. **Loyalty and referrals.** Redeeming a reward adds 50 loyalty points.
   After redemption the guest gets a bring-a-friend offer with a referral
   code. A friend who joins with that code enters the same journey, linked
   to the referrer.
6. **Admin dashboard.** Stats (customers, codes issued and redeemed, orders,
   revenue, repeat visits, referrals, average rating, repeat-visit rate,
   reward redemption rate), menu CRUD with dish photos, customers with CSV
   export, reward codes, kitchen order flow, automation and outbox log,
   customer insights, message template and channel settings, and QR code
   generation for table cards.
7. **Kitchen order flow.** Orders move new, preparing, ready, served. The
   admin advances an order from the dashboard, and the guest's order page
   polls the live status and shows the progress.
8. **Messaging channels.** Each restaurant picks sms, whatsapp or email as
   its automation channel; the outbox records the channel per message.
   Referral offers include a WhatsApp share link.
9. **Customer insights.** Repeat-visit rate, reward redemption rate, and a
   lapsed-customers list (no visit in 30 days) with a one-click win-back
   message that queues into the outbox.
10. **Menu photos.** The admin can attach a photo to a dish; dish cards in
    the chat menu show it.
11. **Printable table QR cards.** An admin page renders a print-friendly grid
    of QR codes, one per table (tables 1 to 20 by default, configurable),
    ready to print and put on the tables.
12. **Message template editor.** The admin can edit the birthday and reward
    reminder message text (placeholders: {name}, {restaurant}, {code},
    {days_left}); the automation uses the edited templates.
13. **Customer CSV export.** One click in the admin dashboard downloads all
    customers as a CSV file.

## Tech stack

- Backend: Python 3.12, FastAPI, SQLAlchemy, SQLite, Pydantic v2, uvicorn.
- Frontend: React 18, Vite 5, TypeScript, React Router.
- Dark theme with a purple accent, matching the look of the video.

## How to run it

### Backend (port 8000)

```bash
cd backend
cp .env.example .env        # set ADMIN_PASSWORD there
./run.sh                    # creates the venv, installs deps, starts uvicorn
```

Or manually:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The database is created on first boot and seeded automatically
(`restaurant.db` in `backend/`).

### Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173/r/bella-casa?table=12 for the guest journey, or
http://localhost:5173/admin for the dashboard. API calls are proxied to the
backend, so both servers must be running.

### Admin login

Seeded account: username `admin`, password `admin123` (change
`ADMIN_PASSWORD` in `backend/.env` before going live).

## Demo flow: Mary's journey, step by step

The seed data includes the restaurant **Bella Casa** and a demo customer
**Mary**. Her reward code was issued 7 days ago, so it has 7 days left, and
her birthday is 7 days away, so both retention messages are due.

1. Open http://localhost:5173/r/bella-casa?table=12
2. Enter a name, phone, email and birthday, and submit. You get a unique
   reward code valid 14 days.
3. Tap "Open the chat menu and order now".
4. Ask "Do you have any chicken dishes?" The chat lists Grilled Lemon
   Chicken ($18), Chicken Parmigiana ($20), Chicken Alfredo ($19) and
   Crispy Chicken Wings ($12).
5. Ask "is the chicken gluten-free?" The chat answers dish by dish and
   recommends the Grilled Lemon Chicken.
6. Add dishes and place the order for table 12.
7. On the thank-you screen, tap "How was your experience?", leave 5 stars,
   and follow the Google review link.
8. Redeem your reward code on the same page. You earn 50 loyalty points and
   get a referral code (for example `RF-7K2P`).
9. Open the landing page again with `?ref=YOUR-CODE` and join as a friend.
   The friend is linked to you as the referrer.
10. Open http://localhost:5173/admin, log in, and open the Automation log.
    Tap "Run due messages now". You will see a birthday message for your
    test customer and a reward reminder for Mary in the outbox.

Mary's seeded data: phone +1 555-010-1234, email mary@example.com.

## API endpoints

Public:

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/restaurants/{slug}` | Restaurant plus full menu |
| GET | `/api/restaurants/{slug}/menu` | Menu items |
| POST | `/api/restaurants/{slug}/optin` | Join, creates customer and 14-day code |
| GET | `/api/restaurants/{slug}/customer/{id}` | Customer details |
| GET | `/api/restaurants/{slug}/customer/{id}/codes` | Customer reward codes |
| POST | `/api/restaurants/{slug}/chat` | AI chat menu (local matcher) |
| POST | `/api/restaurants/{slug}/orders` | Place an order |
| GET | `/api/restaurants/{slug}/orders/{order_id}` | Live kitchen status of one order |
| POST | `/api/restaurants/{slug}/redeem` | Redeem a code, earn 50 points (includes a WhatsApp referral share link) |
| POST | `/api/restaurants/{slug}/feedback` | Leave feedback, get review link |

Admin (header `Authorization: Bearer <token>`):

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/admin/login` | Admin login, returns a token |
| GET | `/api/admin/stats` | Dashboard stats (includes repeat-visit and redemption rates) |
| GET/POST | `/api/admin/menu` | List or create menu items |
| PUT/DELETE | `/api/admin/menu/{id}` | Update or delete a menu item |
| POST | `/api/admin/menu/{id}/photo` | Upload a dish photo (JPG, PNG, WebP or GIF, under 5 MB) |
| GET | `/api/admin/customers` | Customer list |
| GET | `/api/admin/customers/export` | Download all customers as CSV |
| POST | `/api/admin/customers/{id}/win-back` | Queue a win-back message for a lapsed customer |
| GET | `/api/admin/codes` | Reward code list |
| GET | `/api/admin/orders` | Order list |
| POST | `/api/admin/orders/{id}/advance` | Move an order one kitchen step forward |
| PATCH | `/api/admin/orders/{id}` | Set an order status (new, preparing, ready, served) |
| GET | `/api/admin/outbox` | Automation and outbox log |
| GET | `/api/admin/insights` | Repeat-visit rate, redemption rate, lapsed customers |
| GET/PUT | `/api/admin/settings` | Messaging channel, message templates, review link, offer text |
| GET | `/api/admin/restaurants/{slug}/qr?table=N` | QR code PNG for a table card (public, no login needed) |
| POST | `/api/automation/run-due` | Process due birthday and reminder messages now |

## How the AI chat works (no API key)

`backend/app/ai_chat.py` scores every menu item against the guest's words:
name matches count most, then dietary tags, ingredients, category and
description. It understands greetings, category listings ("starters",
"desserts", "drinks"), dietary questions ("is the chicken gluten-free?",
"show me vegetarian dishes"), price questions ("how much is the Chicken
Alfredo?") and recommendations ("what do you recommend?"). Dietary answers
are computed from the dish tags and ingredients stored in the database, so
editing the menu in the admin dashboard changes the answers.

## How retention automation works

`backend/app/automation.py` runs every 30 minutes in the background
(`app/main.py` lifespan) and can also be triggered with
`POST /api/automation/run-due`:

- Birthday: if a customer's birthday is 7 days away, queue a birthday text.
- Reminder: if a reward code was issued 7 or more days ago, is still
  unredeemed and not expired, and has no reminder yet, queue a reminder
  that states how many days are left.

Each rule fires at most once per customer or code. Messages use the
restaurant's messaging channel (sms, whatsapp or email, set in Settings)
and the message templates the admin edited there. Placeholders:
{name}, {restaurant}, {code}, {days_left}.

Messages are stored in the `outbox_messages` table with status `simulated`
and shown in the admin Automation log. Nothing is actually sent.

## Kitchen order flow

Orders start as `new` and move `new -> preparing -> ready -> served`.
The admin advances an order from the Orders tab (or sets any step directly).
The guest's order page polls `GET /api/restaurants/{slug}/orders/{id}`
every 5 seconds and shows the live progress. Orders placed before this
feature show the old `placed` status, which the dashboard displays as
`new` and advances to `preparing`.

## Customer insights and win-back

The Insights tab shows the repeat-visit rate (customers with 2 or more
orders, out of customers with at least one order), the reward redemption
rate (redeemed codes out of issued codes), and a lapsed-customers list:
customers whose last order, or sign-up if they never ordered, was more
than 30 days ago. Each lapsed customer has a one-click win-back button
that queues a win-back message into the outbox on the restaurant's
messaging channel.

## Pointing it at a real restaurant

1. Edit the seed data in `backend/app/seed.py`: restaurant name, slug,
   tagline, review link (your Google review link), and the full menu with
   prices, categories, dietary tags and ingredients. Then delete
   `backend/restaurant.db` and restart the backend to re-seed.
2. Set the real review link per restaurant (the `review_link` field).
3. Set `FRONTEND_URL` in `backend/.env` to your public frontend URL so the
   table QR codes point at the live site.
4. Change `ADMIN_USERNAME` and `ADMIN_PASSWORD` in `backend/.env`.
5. To send real texts and emails, implement `send_message()` in
   `backend/app/automation.py` with Twilio (SMS) and SendGrid (email), add
   the keys to `.env`, and change the outbox status from `simulated` to
   `sent` after a successful send.
6. For production, replace SQLite with PostgreSQL (change `DATABASE_URL`),
   serve the frontend build (`npm run build` in `frontend/`), and run the
   backend behind a reverse proxy with HTTPS.

## Tests

```bash
python3 scripts/smoke_test.py
```

The smoke test hits the live API end to end: opt-in, reward code format and
14-day validity, chicken dish chat, gluten-free answer, order total, redeem
and points, referral linking, run-due, birthday and reminder messages in the
outbox, admin stats, and QR generation, plus the newer features: kitchen
order status transitions, messaging channel setting and win-back, insights
and the lapsed list, message template editing, customers CSV export, dish
photo upload and serving, and public QR codes. It expects 50 checks to pass.

Frontend build check:

```bash
cd frontend && npm run build
```

## Project layout

```
restaurant-automation/
  backend/
    app/
      main.py            FastAPI app, lifespan, scheduler loop
      database.py        SQLAlchemy engine and session
      models.py          Restaurant, Customer, RewardCode, MenuItem,
                         Order, OrderItem, Feedback, OutboxMessage
      schemas.py         Pydantic v2 request and response models
      ai_chat.py         Local chat menu matcher (no API key)
      automation.py      Reward codes, loyalty, referrals, run-due
      seed.py            Bella Casa seed data and demo customer Mary
      auth.py            Admin token auth
      routers/
        public.py        Guest API (landing, chat, orders, live status, redeem)
        admin.py         Admin API, kitchen flow, insights, settings, photos,
                         CSV export, QR codes
    uploads/             Dish photos uploaded from the admin dashboard
    requirements.txt
    .env.example
    run.sh
  frontend/
    src/
      api.ts             Typed API client
      App.tsx            Routes
      index.css          Dark theme with purple accent
      pages/
        Landing.tsx      QR landing and opt-in, reward code display
        ChatMenu.tsx     AI chat menu, dish cards, cart, order
        FeedbackPage.tsx Feedback, Google review, redeem, referral
        Admin.tsx        Dashboard, menu CRUD, customers, codes,
                         orders, automation log, QR codes
  scripts/
    smoke_test.py        End to end API smoke test
  README.md
```

---

## Built by Zavrixa

Built by [Zavrixa](https://zavrixa.online), a web agency in Chattogram, Bangladesh. We build websites, Django applications, and automation for dental, HVAC, med spa, and roofing businesses in the USA, Canada, Australia, and Europe. Website audit from $50: https://zavrixa.online/audit/
