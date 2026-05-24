# Customer-Facing Flask App — Product Catalogue, Cart & Profile

**Version:** 1.0
**Date:** 2026-05-23
**Author:** Rajat Bhardwaj
**Status:** Draft
**Companion to:** `flask_admin_product_catalogue_spec.md`

---

## 1. Overview

This document specifies a **customer-facing Flask web application** that lets shoppers browse the product catalogue managed by the admin app, add items to a cart, manage their profile, and place orders (cash-on-delivery / pay-later; no online payment in v1). The site is designed **mobile-first** and works fully in any modern mobile browser, with PWA basics (manifest + service worker) so it can be added to the home screen.

The customer app **shares the same SQLite database** as the admin app — products written by admins are immediately visible to customers — and adds its own tables for customers, addresses, carts, cart items, and orders.

### 1.1 Goals

- Provide a fast, mobile-first shopping experience for the three catalogue categories: **Vegetables**, **Grocery**, **Dairy Products**.
- Allow signup/login via either **email + password** or **phone + OTP**.
- Persistent server-side cart tied to the customer's account, with a guest cart that merges on login.
- Profile page for personal info, saved addresses, and order history.
- Place an order without online payment (cash on delivery).
- PWA basics: installable, app-like behavior on Android/iOS browsers.

### 1.2 Non-Goals

- No online payment integration (Stripe, Razorpay, UPI, etc.) in v1.
- No delivery slot scheduling, route optimization, or driver app.
- No product reviews/ratings, wishlists, or recommendations.
- No native mobile app (the PWA is the mobile experience).
- No multi-language / i18n.

---

## 2. Tech Stack

| Layer            | Choice                                       | Notes                                                       |
|------------------|----------------------------------------------|-------------------------------------------------------------|
| Language         | Python 3.11+                                 |                                                             |
| Web framework    | Flask 3.x                                    | Blueprints: `catalog`, `cart`, `auth`, `profile`, `orders`  |
| ORM / DB         | Flask-SQLAlchemy on **shared SQLite** `app.db` | Same file the admin app uses                              |
| Migrations       | Flask-Migrate (Alembic)                      | Customer-app migrations add new tables only                 |
| Auth             | Flask-Login (sessions) + Werkzeug hashing    | Both email/password and phone/OTP flows                     |
| OTP / SMS        | Pluggable provider (Twilio / MSG91)          | Interface in `services/sms.py`; dev mode logs OTP to console|
| Forms / CSRF     | Flask-WTF + WTForms                          |                                                             |
| Templating       | Jinja2, mobile-first Bootstrap 5             | Plus small custom CSS for touch targets                     |
| PWA              | Manifest + Service Worker (Workbox or vanilla)| Add-to-home-screen, offline shell, static asset caching     |
| Rate limiting    | Flask-Limiter                                | Aggressive limits on OTP and login                          |
| Testing          | pytest + pytest-flask                        |                                                             |
| Config           | python-dotenv                                |                                                             |

---

## 3. Repository Layout

The customer app lives alongside the admin app in a single repo, sharing models.

```
project_root/
├── shared/
│   ├── __init__.py
│   ├── db.py                 # SQLAlchemy() instance, shared
│   └── models/
│       ├── __init__.py
│       ├── user.py           # admin User (existing)
│       ├── category.py
│       ├── product.py
│       ├── customer.py       # NEW
│       ├── address.py        # NEW
│       ├── cart.py           # NEW (Cart, CartItem)
│       └── order.py          # NEW (Order, OrderItem)
├── admin_app/                # existing app (per admin spec)
├── customer_app/
│   ├── __init__.py           # create_app(); registers blueprints
│   ├── auth/
│   ├── catalog/
│   ├── cart/
│   ├── profile/
│   ├── orders/
│   ├── services/
│   │   └── sms.py            # OTP send/verify
│   ├── templates/
│   │   ├── base.html         # mobile-first
│   │   ├── auth/
│   │   ├── catalog/
│   │   ├── cart/
│   │   ├── profile/
│   │   └── orders/
│   └── static/
│       ├── css/
│       ├── js/
│       ├── img/
│       ├── manifest.webmanifest
│       └── sw.js             # service worker
├── migrations/
├── tests/
├── instance/app.db           # SHARED with admin app
├── wsgi_admin.py
├── wsgi_customer.py
└── requirements.txt
```

The two Flask apps run as **separate WSGI processes** but read/write the same SQLite file. SQLite's default file locking is sufficient for the expected low write volume; WAL mode is enabled at app startup (`PRAGMA journal_mode=WAL;`) to allow concurrent reads with writes.

---

## 4. Data Model (additions to shared schema)

### 4.1 `customers`

| Column         | Type         | Constraints                                                |
|----------------|--------------|------------------------------------------------------------|
| id             | INTEGER      | PK                                                         |
| email          | VARCHAR(120) | UNIQUE (nullable), indexed, lowercased                     |
| phone          | VARCHAR(20)  | UNIQUE (nullable), indexed, E.164 format                   |
| password_hash  | VARCHAR(255) | NULL (NULL means phone-OTP-only account)                   |
| full_name      | VARCHAR(120) | NULL                                                       |
| email_verified | BOOLEAN      | default FALSE                                              |
| phone_verified | BOOLEAN      | default FALSE                                              |
| is_active      | BOOLEAN      | default TRUE                                               |
| created_at     | DATETIME     | default CURRENT_TIMESTAMP                                  |
| last_login_at  | DATETIME     | NULL                                                       |

At least one of `email` or `phone` must be present (enforced at app layer + CHECK constraint).

### 4.2 `addresses`

| Column       | Type         | Constraints                                  |
|--------------|--------------|----------------------------------------------|
| id           | INTEGER      | PK                                           |
| customer_id  | INTEGER      | FK → customers.id, ON DELETE CASCADE         |
| label        | VARCHAR(40)  | e.g., "Home", "Office"                       |
| line1        | VARCHAR(200) | NOT NULL                                     |
| line2        | VARCHAR(200) | NULL                                         |
| city         | VARCHAR(80)  | NOT NULL                                     |
| state        | VARCHAR(80)  | NOT NULL                                     |
| postal_code  | VARCHAR(20)  | NOT NULL                                     |
| country      | VARCHAR(80)  | NOT NULL, default "India"                    |
| is_default   | BOOLEAN      | default FALSE                                |

### 4.3 `carts` and `cart_items`

**Carts** are server-side and tied to a customer, or to a guest session cookie until login.

`carts`

| Column         | Type      | Constraints                                       |
|----------------|-----------|---------------------------------------------------|
| id             | INTEGER   | PK                                                |
| customer_id    | INTEGER   | FK → customers.id, NULL for guest carts, UNIQUE   |
| guest_token    | VARCHAR(64)| UNIQUE, NULL for logged-in carts                 |
| created_at     | DATETIME  | default CURRENT_TIMESTAMP                         |
| updated_at     | DATETIME  | auto-updated                                      |

`cart_items`

| Column     | Type           | Constraints                                                                  |
|------------|----------------|------------------------------------------------------------------------------|
| id         | INTEGER        | PK                                                                           |
| cart_id    | INTEGER        | FK → carts.id, ON DELETE CASCADE                                             |
| product_id | INTEGER        | FK → products.id, ON DELETE RESTRICT                                         |
| quantity   | INTEGER        | NOT NULL, CHECK quantity >= 1                                                |
| unit_price | NUMERIC(10, 2) | snapshot of product price at time of add                                     |
| UNIQUE     | (cart_id, product_id) | a product appears once per cart; "add again" increments quantity      |

### 4.4 `orders` and `order_items`

`orders`

| Column           | Type           | Constraints                                                                  |
|------------------|----------------|------------------------------------------------------------------------------|
| id               | INTEGER        | PK                                                                           |
| order_number     | VARCHAR(20)    | UNIQUE, human-friendly (e.g., `ORD-20260523-0001`)                           |
| customer_id      | INTEGER        | FK → customers.id, NOT NULL                                                  |
| address_id       | INTEGER        | FK → addresses.id, NOT NULL (snapshot fields below also stored)              |
| ship_to_snapshot | TEXT (JSON)    | frozen copy of the address at order time                                     |
| subtotal         | NUMERIC(10, 2) | NOT NULL                                                                     |
| delivery_fee     | NUMERIC(10, 2) | NOT NULL, default 0                                                          |
| total            | NUMERIC(10, 2) | NOT NULL                                                                     |
| payment_method   | VARCHAR(20)    | NOT NULL, fixed to `"cod"` in v1                                             |
| status           | VARCHAR(20)    | NOT NULL, one of: `placed`, `confirmed`, `out_for_delivery`, `delivered`, `cancelled` |
| placed_at        | DATETIME       | default CURRENT_TIMESTAMP                                                    |
| notes            | TEXT           | NULL — customer note to the store                                            |

`order_items`

| Column         | Type           | Constraints                                       |
|----------------|----------------|---------------------------------------------------|
| id             | INTEGER        | PK                                                |
| order_id       | INTEGER        | FK → orders.id, ON DELETE CASCADE                 |
| product_id     | INTEGER        | FK → products.id, ON DELETE RESTRICT              |
| name_snapshot  | VARCHAR(120)   | product name at time of order                     |
| unit_snapshot  | VARCHAR(20)    | unit at time of order                             |
| unit_price     | NUMERIC(10, 2) | NOT NULL                                          |
| quantity       | INTEGER        | NOT NULL                                          |
| line_total     | NUMERIC(10, 2) | NOT NULL                                          |

Snapshots ensure a placed order remains intact even if the admin later edits or deletes the product.

---

## 5. Routes

| Method | Path                                  | Auth | Purpose                                              |
|--------|---------------------------------------|------|------------------------------------------------------|
| GET    | `/`                                   | —    | Home: featured + category tiles                      |
| GET    | `/category/<slug>`                    | —    | List products in a category                          |
| GET    | `/product/<id>`                       | —    | Product detail                                       |
| GET    | `/search?q=...`                       | —    | Search across all active products                    |
| GET    | `/cart`                               | —    | View cart (guest or logged-in)                       |
| POST   | `/cart/add`                           | —    | Add product (`product_id`, `quantity`)               |
| POST   | `/cart/update`                        | —    | Update line quantity                                 |
| POST   | `/cart/remove`                        | —    | Remove a line                                        |
| GET    | `/auth/signup`                        | —    | Choose email or phone                                |
| POST   | `/auth/signup/email`                  | —    | Create account with email + password                 |
| POST   | `/auth/signup/phone`                  | —    | Send OTP to phone                                    |
| POST   | `/auth/verify-otp`                    | —    | Verify OTP, create/login                             |
| GET    | `/auth/login`                         | —    | Login form (email or phone tabs)                     |
| POST   | `/auth/login/email`                   | —    | Email + password login                               |
| POST   | `/auth/login/phone`                   | —    | Send OTP for login                                   |
| GET    | `/auth/logout`                        | ✓    | Logout                                               |
| GET    | `/profile`                            | ✓    | Profile overview                                     |
| POST   | `/profile`                            | ✓    | Update name / linked email / linked phone            |
| GET    | `/profile/addresses`                  | ✓    | List addresses                                       |
| POST   | `/profile/addresses`                  | ✓    | Add address                                          |
| POST   | `/profile/addresses/<id>/edit`        | ✓    | Edit                                                 |
| POST   | `/profile/addresses/<id>/delete`      | ✓    | Delete                                               |
| POST   | `/profile/addresses/<id>/default`     | ✓    | Set as default                                       |
| GET    | `/checkout`                           | ✓    | Review cart, choose address, choose COD              |
| POST   | `/checkout/place-order`               | ✓    | Create order from cart; clear cart                   |
| GET    | `/orders`                             | ✓    | Order history                                        |
| GET    | `/orders/<order_number>`              | ✓    | Order detail / status                                |
| POST   | `/orders/<order_number>/cancel`       | ✓    | Cancel if status is `placed`                         |
| GET    | `/manifest.webmanifest`               | —    | PWA manifest                                         |
| GET    | `/sw.js`                              | —    | Service worker (served from root scope)              |

### 5.1 Guest cart → logged-in cart merge

On login or signup, if a guest cart exists (identified by `guest_token` cookie) it is merged into the customer's cart: matching `product_id`s have quantities summed; new items are inserted; guest cart is deleted; cookie cleared.

---

## 6. Mobile UX

### 6.1 Responsive design

- Single mobile-first stylesheet; breakpoints at 576 px and 992 px for tablet/desktop.
- Bottom navigation bar (sticky) on small screens: **Home · Categories · Cart · Profile**.
- Tap targets ≥ 44 × 44 px.
- Lazy-loaded product images (`loading="lazy"`), `srcset` for thumbnails.
- Sticky "Add to cart" / quantity stepper on the product detail page.

### 6.2 PWA basics

- `manifest.webmanifest` with name, short_name, theme/background color, icons (192, 512, maskable).
- `sw.js` registered at root scope.
  - Pre-cache: app shell (`/`, `/static/css/app.css`, `/static/js/app.js`, base templates' shell, offline fallback page).
  - Runtime cache: product images (stale-while-revalidate).
  - Network-first for HTML; falls back to offline page when offline.
- "Install app" prompt logic for Chrome/Edge; iOS Safari instructions on the profile page.
- No push notifications in v1 (deferred).

### 6.3 Pages

| Page                | Key elements                                                                   |
|---------------------|--------------------------------------------------------------------------------|
| Home                | Search bar, three big category tiles, featured products carousel               |
| Category list       | Filter (price range), sort (name/price), product cards (image, name, price, "+") |
| Product detail      | Image, name, unit, price, description, stock indicator, quantity stepper, "Add to cart" |
| Cart                | Line items with steppers, subtotal, "Proceed to checkout"                       |
| Login/Signup        | Tabs: Email · Phone; clean single-column form                                  |
| Profile             | Name, email, phone (verify badges), "My addresses", "My orders", "Logout"      |
| Addresses           | List with default badge, add/edit modal                                        |
| Checkout            | Address selector, order summary, COD notice, "Place order"                     |
| Order detail        | Status timeline, items, totals, address snapshot, "Cancel" if eligible         |

---

## 7. Authentication & Authorization

- **Email + password:** sign up requires email + password (min 8 chars, at least one letter and one digit). Email verification sent as a tokenized link (token expires in 24 h). Unverified accounts can still log in (v1) but show a banner.
- **Phone + OTP:** sign up / login enters phone → server sends 6-digit OTP via the SMS provider. OTP valid for 5 minutes, single use. Max 5 OTP sends per phone per hour. Max 5 verification attempts per OTP.
- **Sessions:** Flask-Login with remember-cookie support (30 days).
- **Linking:** a customer may add the missing identifier (email to a phone-only account, or vice versa) from the profile page; verification required.
- **Authorization:** all `/profile`, `/checkout`, `/orders` routes require `@login_required`. A customer can only access their own resources (checked via `current_user.id`).
- **CSRF:** Flask-WTF protects all POST forms.

---

## 8. Validation & Business Rules

| Area              | Rule                                                                                              |
|-------------------|---------------------------------------------------------------------------------------------------|
| Email             | Valid RFC-style format; lowercased before storage; max 120 chars; unique across customers         |
| Phone             | E.164 format `^\+[1-9]\d{7,14}$`; unique across customers                                         |
| Password          | ≥ 8 chars, ≥ 1 letter, ≥ 1 digit; hashed with PBKDF2-SHA256                                       |
| Address fields    | line1, city, state, postal_code, country required; postal_code basic regex per country (India: `^\d{6}$`) |
| Cart add          | Product must exist and `is_active=True`; quantity ≥ 1; total quantity per item ≤ 99               |
| Stock             | At add and at checkout, requested quantity ≤ `stock_qty`; otherwise show "Only N available"        |
| Checkout          | Cart non-empty; default or selected address present; all items still active and in stock          |
| Order cancel      | Allowed only while `status == 'placed'`                                                            |
| Price snapshots   | `unit_price` on cart_items is set at add time but **re-validated** at checkout; if changed, customer is shown the new price and must reconfirm |
| Delivery fee      | Flat fee from config (`DELIVERY_FEE` env, default 0); free over a threshold (`FREE_DELIVERY_OVER`) |

---

## 9. Configuration

`.env` (in addition to admin app's keys):

```
SECRET_KEY=<random-32-bytes>
DATABASE_URI=sqlite:///instance/app.db          # SHARED
SMS_PROVIDER=console                            # console | twilio | msg91
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
TWILIO_FROM=+1...
OTP_TTL_SECONDS=300
OTP_MAX_PER_HOUR=5
SESSION_COOKIE_SECURE=True
REMEMBER_COOKIE_DURATION=2592000                # 30 days
DELIVERY_FEE=30
FREE_DELIVERY_OVER=499
PWA_THEME_COLOR=#198754
```

`SMS_PROVIDER=console` logs OTPs to the server console — used for local dev and tests.

---

## 10. Concurrency Notes (shared SQLite)

- Enable WAL: `PRAGMA journal_mode=WAL;` at app startup on both apps.
- Set `PRAGMA busy_timeout=5000;` to retry on lock contention.
- Wrap order placement in a transaction: decrement `stock_qty` for each order item with an optimistic check (`UPDATE products SET stock_qty = stock_qty - :q WHERE id = :id AND stock_qty >= :q`); if any update affects 0 rows, roll back and report the out-of-stock item to the customer.
- Migrations are applied from a single canonical place (the `migrations/` folder at repo root) so both apps see the same schema version.

---

## 11. Security

- HTTPS-only cookies in production (`SESSION_COOKIE_SECURE=True`, `HTTPONLY=True`, `SAMESITE=Lax`).
- CSRF on all state-changing requests.
- Rate limits: login 5/min/IP, OTP send 5/hour/phone, OTP verify 5/OTP.
- Account enumeration: login errors are generic ("Invalid credentials") regardless of whether the identifier exists.
- Password reset: out of scope in v1 for email accounts (manual support flow); phone-OTP login effectively serves as a reset path.
- Content Security Policy header set with strict defaults; only allowed CDNs whitelisted.
- File uploads: not accepted from customers in v1 (avatars deferred).

---

## 12. Testing

**Unit**
- Email and phone validators.
- Cart merge logic (guest → customer).
- Order total calculation (subtotal + delivery_fee).
- OTP generation, expiry, and rate limiting.

**Integration (pytest-flask)**
- Anonymous browsing of catalog and product detail works.
- Guest can add to cart; cart persists across requests via cookie.
- Email signup + login round trip.
- Phone signup + OTP verify round trip (SMS provider = `console`, OTP captured from app log via test fixture).
- Guest cart merges into customer cart on login.
- Checkout fails when address missing / cart empty / item out of stock.
- Successful checkout creates an order, snapshots fields, decrements stock, clears cart.
- Customer cannot view or cancel another customer's order (403).
- Cancel allowed only in `placed`; rejected in other statuses.
- `manifest.webmanifest` and `sw.js` served with correct MIME types.

**Mobile checks (manual)**
- Lighthouse PWA score ≥ 90.
- Add-to-home-screen works on Android Chrome and iOS Safari.
- All tap targets ≥ 44 px; no horizontal scroll at 360 px width.

**Coverage target:** ≥ 80 % on `customer_app/` and new `shared/models/*`.

---

## 13. Deployment

- Two gunicorn services, one per app, behind a single nginx:
  - `wsgi_admin:app` on `127.0.0.1:8001` → nginx `admin.example.com`
  - `wsgi_customer:app` on `127.0.0.1:8002` → nginx `shop.example.com`
- nginx serves `/static/` for each app directly; `sw.js` and `manifest.webmanifest` served from the customer app root scope.
- HTTPS via Let's Encrypt; HSTS enabled.
- Shared SQLite file in `instance/app.db`; nightly `sqlite3 .backup` cron.
- Both apps share `migrations/`; deploys run `flask db upgrade` once.

---

## 14. Open Questions / Future Enhancements

- Online payments (Razorpay/UPI/Stripe) and refund flow.
- Delivery slots and real-time order tracking.
- Push notifications for order status updates.
- Product reviews, ratings, wishlists, recommendations.
- Loyalty points / coupons / promo codes.
- Email and SMS templated notifications on order placed / out for delivery / delivered.
- Multi-language support.
- Native mobile app (React Native / Flutter) sharing a JSON API extracted from this app.

---

*End of spec.*