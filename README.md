# PulseNotify — Flight Price Monitor & Alert System

You check a flight price today and it's ₹6,200. Tomorrow it's ₹9,800. PulseNotify solves that: users set price alerts for routes they care about ("notify me if DEL–BOM drops below ₹4,500"), and the system watches prices in the background and fires a notification the moment a target is hit — the same pattern behind Google Flights alerts, Skyscanner notifications, and Hopper.

Built with **Django + DRF + SimpleJWT + Celery (worker & beat) + Redis + PostgreSQL**, with a single-file frontend served at `/`.

---

## How it works

```
User sets alert: route=DEL-BOM, threshold=₹4500
        ↓
POST /api/alerts/            → PriceAlert saved to DB
        ↓
Celery Beat fires every 60 seconds
        ↓
check_prices task wakes up
        ↓
GET /api/flights/price/?route=DEL-BOM     (our own mock endpoint)
        ↓
{ "route": "DEL-BOM", "price": 4200 }
        ↓
4200 <= 4500 threshold? YES
        ↓
send_notification.delay()    (async — Beat never waits)
        ↓
NotificationLog written, alert marked TRIGGERED
        ↓
GET /api/admin/summary/      → Admin sees platform-wide stats
```

Two Celery tasks drive the system:

- **`check_prices`** — scheduled by Celery Beat every 60s. Collects distinct routes with active alerts, fetches the current price for each by calling our own price feed with `requests.get()` (backend-to-backend), and fires `send_notification.delay()` for every alert whose threshold is met. Feed errors are isolated per route — one bad route never kills the run.
- **`send_notification`** — runs asynchronously. Atomically writes a `NotificationLog` and marks the alert `TRIGGERED`. Idempotent: an alert that is no longer `ACTIVE` is never notified twice.

---

## Project structure

```
PulseNotify/
├── docker-compose.yml           # Postgres 16 + Redis 7
├── requirements.txt             # pinned dependencies
├── .env.example                 # copy to .env — never commit .env
├── manage.py
├── pulsenotify/                 # project
│   ├── celery.py                # Celery app
│   ├── urls.py                  # /api/... + frontend at /
│   └── settings/
│       ├── base.py              # shared config (apps, DRF, JWT, Celery, logging)
│       ├── local.py             # dev: DEBUG=True, Postgres via Docker
│       ├── local_sqlite.py      # zero-dependency quick start (SQLite, eager Celery)
│       ├── production.py        # DEBUG=False, hardened security
│       └── test.py              # in-memory SQLite, eager Celery — used by CI/tests
├── pulse/                       # app
│   ├── models.py                # UserProfile, PriceAlert, NotificationLog
│   ├── signals.py               # post_save → auto-create UserProfile
│   ├── serializers.py           # validation (codes, thresholds, duplicates)
│   ├── permissions.py           # IsAdminUser (profile.role check)
│   ├── exceptions.py            # consistent {"error": {...}} envelope for ALL errors
│   ├── tasks.py                 # check_prices, send_notification
│   ├── services/
│   │   ├── pricing.py           # MOCK_PRICES + price generation (swap-able)
│   │   ├── live_pricing.py      # live Google Flights prices via SerpApi (cached)
│   │   └── notifications.py     # atomic, idempotent notification writes
│   ├── views/
│   │   ├── auth.py              # register, login
│   │   ├── alerts.py            # list/create, deactivate, my notifications
│   │   ├── flights.py           # mock price feed
│   │   └── reports.py           # admin summary (DB-side aggregation)
│   └── tests/                   # 84 tests — see Testing section
├── frontend/index.html          # single-file UI with a token-based design system
└── postman/PulseNotify.postman_collection.json   # all 13 scenarios
```

**Architecture notes**

- **Service layer**: pricing and notification logic live in `pulse/services/`, not in views/tasks — swap the mock feed for a real flight API without touching HTTP or Celery code.
- **Consistent errors**: every API error is `{"error": {"code", "message", "details"}}` via a custom DRF exception handler, so clients handle failures uniformly.
- **Security**: role is never accepted from a request body; alert ownership is enforced with 404 (never leaking that another user's alert exists); all counting on the admin endpoint happens in the database; secrets come only from `.env`.
- **Logging**: structured logging for auth events, alert lifecycle, task runs, and feed failures.

---

## Data models

| Model | Fields | Notes |
|---|---|---|
| `UserProfile` | user (1:1), role (`admin`/`user`), created_at | auto-created via `post_save` signal, role defaults to `user` |
| `PriceAlert` | user (FK), origin, destination, threshold_price, status (`active`/`inactive`/`triggered`), created_at | indexed on status and route |
| `NotificationLog` | alert (FK), triggered_price, message, notified_at | immutable audit trail |

---

## API

| # | Method & path | Auth | Behaviour |
|---|---|---|---|
| 1 | `POST /api/auth/register/` | Public | Creates user + profile, returns `{username, access, role}` (201). Duplicate username → 400. Role from body is ignored. |
| 2 | `POST /api/auth/login/` | Public | `authenticate()` → fresh JWT (200) or 401. |
| 3 | `POST /api/alerts/` | JWT | Creates alert owned by `request.user` (201). `user`/`status` in body ignored. Validates codes & positive threshold. |
| 4 | `GET /api/alerts/` | JWT | Only the caller's alerts. Empty list → `200 []`, never 404. |
| 5 | `DELETE /api/alerts/<id>/` | JWT | Soft delete → status `inactive`, returns `200 {"status": "inactive"}`. Missing **or other user's** alert → 404. |
| 6 | `GET /api/flights/price/?route=DEL-BOM` | Public | Random price in the route's range (200). Unknown route → 404. |
| 7 | `GET /api/admin/summary/` | JWT + admin | Aggregated stats + top routes (200). Regular user → 403. |
| + | `GET /api/notifications/` | JWT | (Extra) The caller's notification history — powers the frontend. |

Mock routes: `DEL-BOM` (3000–7000), `BLR-HYD` (1500–4000), `DEL-BLR` (4000–9000), `BOM-GOA` (2000–5000).

---

## Running the project

### 1. Setup

```bash
git clone <repo> && cd PulseNotify
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit values; never commit .env
docker compose up -d          # Postgres + Redis
python manage.py migrate
```

### 2. Run all three processes (separate terminals)

```bash
# Terminal 1 — API + frontend
python manage.py runserver

# Terminal 2 — Celery worker (watch send_notification tasks arrive)
celery -A pulsenotify worker --loglevel=info

# Terminal 3 — Celery beat (watch check_prices fire every 60s)
celery -A pulsenotify beat --loglevel=info
```

Open **http://localhost:8000/** — the frontend is served at the root, no CORS needed.

### Quick start without Docker

```bash
DJANGO_SETTINGS_MODULE=pulsenotify.settings.local_sqlite python manage.py migrate
DJANGO_SETTINGS_MODULE=pulsenotify.settings.local_sqlite python manage.py runserver
```

Celery runs eagerly in this mode; trigger a check manually:

```bash
DJANGO_SETTINGS_MODULE=pulsenotify.settings.local_sqlite python manage.py shell \
  -c "from pulse.tasks import check_prices; print(check_prices())"
```

### Promote a user to admin

```bash
python manage.py shell -c "
from pulse.models import UserProfile
UserProfile.objects.filter(user__username='alice').update(role='admin')"
```

(or via PGAdmin / Django admin at `/admin/`).

---

## Live flight prices (Google Flights)

By default prices are simulated. To use **real prices from Google Flights**, get a free API key at [serpapi.com](https://serpapi.com/) and put it in `.env`:

```bash
SERPAPI_API_KEY=your-key-here
```

Restart the server and Celery. `GET /api/flights/price/?route=DEL-BOM` now returns the cheapest one-way economy fare (in INR) and works for **any** pair of 3-letter airport codes, not just the demo routes. The response says where the price came from:

```json
{ "route": "DEL-BOM", "price": 4321, "date": "2026-12-09", "source": "google_flights", "fetched_at": "2026-12-08T12:30:00+00:00" }
```

Price alerts use the same live prices, because the Celery task calls this endpoint.

| Setting | Default | Meaning |
|---|---|---|
| `SERPAPI_API_KEY` | empty | Empty means simulated prices are used. |
| `PRICE_PROVIDER` | auto | `serpapi` if a key is set, otherwise `mock`. Set it explicitly to force one or the other. |
| `LIVE_PRICE_CACHE_SECONDS` | `21600` (6 h) | How long a live price is reused before it is fetched again. |
| `LIVE_PRICE_DAYS_AHEAD` | `1` | Alerts have no travel date, so live prices are for a flight this many days from today. Pass `&date=YYYY-MM-DD` to price a specific day. |

**Quota:** SerpApi's free plan allows 250 searches a month and 50 an hour. Prices are cached in Redis, shared by the web server and the Celery worker, so the every-minute alert check doesn't call SerpApi each time. With the default 6-hour cache, each route uses about 120 searches a month, so the free plan covers about 2 routes. Failed lookups are cached for 10 minutes. The **price calendar is always simulated**: 30 live searches per view would use up the quota almost immediately.

Errors: an invalid route returns `404`. If the live price can't be fetched (no flights, API error, network error), the endpoint returns `503` with the standard error envelope.

---

## Testing

84 tests cover the three required tests **plus** authentication, authorization, notification logging, admin reporting, task failure modes, and validation edge cases:

- **Required (brief §8)**: threshold comparison logic, NotificationLog creation, alert scoping.
- **Auth**: register 201 + token + default role, duplicate (incl. case-insensitive) 400, role injection ignored, missing/short fields 400, password hashing, login 200/401, token grants access.
- **Authorization**: 401 without JWT on all protected endpoints, list scoping, cross-user deactivate → 404 (no information leak), admin summary 403 for regular users.
- **Alerts**: soft delete keeps the row, `user_id`/`status` in body ignored, code normalisation, invalid payload matrix (negative/zero/non-numeric threshold, bad codes, origin == destination).
- **Price feed**: price within range, case-insensitivity, unknown/missing route 404, no auth required.
- **Live prices**: SerpApi request shape, lowest-price parsing and fallback, caching (including errors), API/network/no-flight errors → 503 without leaking the key, route/date validation, missing key.
- **Celery tasks**: fires below/at threshold, skips above, skips inactive/triggered alerts (no HTTP calls when nothing is active), survives non-200s, network errors, malformed JSON and bad price types, per-route error isolation, request timeout set, idempotent notifications (no duplicates), missing alert handled gracefully.
- **Admin reporting**: exact aggregate counts, top-route ordering, empty platform zeroes.
- **Signals/models**: profile auto-creation, no duplicate profiles, defaults, `route` property.

```bash
# hermetic run (SQLite in-memory, eager Celery — no services needed)
python manage.py test --settings=pulsenotify.settings.test

# or against your Docker Postgres
python manage.py test
```

All tests pass. Celery tasks are tested with `CELERY_TASK_ALWAYS_EAGER` and a mocked `requests.get`, so the suite is fast and deterministic.

---

## Postman

Import `postman/PulseNotify.postman_collection.json` — all 13 required scenarios with assertions. Requests 1/3 store the JWT into collection variables automatically; for scenario 12, promote a user to admin, log in as them, and paste the token into the `admin_token` variable.

---

## Frontend

A single-file app (`frontend/index.html`) served by Django at `/`:

- **Design system**: design tokens (4px spacing scale, modular type scale, semantic color scales, radius/elevation tokens), reusable button/input/badge/table styles with hover/focus/loading/disabled states.
- **Flows**: register & login, **guest mode** (check live prices without an account — login is only required to set/manage alerts), create alerts with inline field-level validation errors, live price check against the mock feed, alert list with status badges and soft-deactivate, notification history, and an admin dashboard (stat cards + top-routes bars) that appears only for admin users.
- **Offers**: interactive coupon cards (copy-to-clipboard codes, a tap-to-reveal mystery deal) and a dismissible first-time-user banner — shown to guests and newly registered users (client-side demo data).
- **States**: skeleton loaders, empty states, error states, toast notifications; auto-refresh every 30s so triggered alerts appear without a reload.
- Accessible: focus-visible outlines, ARIA tabs/live regions, WCAG-AA color contrast.

---

## Environment configuration

Settings are split per the brief (`base.py` / `local.py` / `production.py`), all secrets come from `.env` (see `.env.example`), and `.env` is gitignored. Set `DJANGO_SETTINGS_MODULE=pulsenotify.settings.local` for development and `.production` when deploying.
