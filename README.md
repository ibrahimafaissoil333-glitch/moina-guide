# Moina-guide

[![Tests](https://github.com/ibrahimafaissoil333-glitch/moina-guide/actions/workflows/tests.yml/badge.svg)](https://github.com/ibrahimafaissoil333-glitch/moina-guide/actions/workflows/tests.yml)

**[moina-guide.fr](https://moina-guide.fr)**: an installable web app (PWA) that helps prepare for a birth and a baby's arrival:
maternity bag with photos, pregnancy appointments, the mother's medicines, baby care, and reminders that ring
on the phone until they are stopped. It also helps follow the care of an elderly or sick relative.

> The app's interface is in French; this README is in English for reviewers.

## Stack

| Layer | Technology |
|---|---|
| Front end | Single-page PWA in vanilla JavaScript (`public/index.html`), service worker (`public/sw.js`), installable on iPhone and Android |
| API | **Python 3.12 · Django 5.2**, served as a Vercel serverless function (`api/index.py` → WSGI) |
| Database | **PostgreSQL on Neon** (Frankfurt region), accessed through the Django ORM |
| Notifications | Web Push (VAPID) with `pywebpush`; e-mails through the Brevo API |
| Scheduling | `GET /api/cron` called every minute by an external cron |
| CI | GitHub Actions: ruff + `manage.py check` + pytest against a real PostgreSQL 16 |

```
Phone / browser (PWA) ──HTTPS──▶ Vercel ──▶ static files (index.html, sw.js, icons)
                                       └──▶ /api/*  ──▶ Django (api/index.py) ──▶ Neon PostgreSQL
cron-job.org ──every minute──▶ /api/cron ──▶ Web Push to the phones + Brevo e-mail
```

## Project layout

```
backend/
  moina/        settings, URLs, WSGI
  core/         shared code: password hashing, signed tokens, rate limiting, e-mail, JSON/CORS layer
  accounts/     sign-up, login, profile, password reset by e-mail      → /api/auth
  userdata/     each account's data (lists, photos, reminders, meds)   → /api/state
  appconfig/    public app settings + admin area                       → /api/config, /api/admin
  payments/     payments declared by users, validated by the admin     → /api/payments
  reminders/    push subscriptions, due-reminder logic, cron           → /api/push, /api/cron
api/index.py    Vercel entry point
public/         the PWA (front end), served as static files by Vercel
```

## Notable design choices

- **Migration without data loss.** The API was first written in Node.js. The Django rewrite keeps the same URLs and
  JSON contract, so the front end did not change. It also reads the existing password hashes
  (`scrypt$salt$key`) and session tokens (HMAC-SHA256). Tests check both against values produced by the old
  Node.js code (`core/tests.py`).
- **Existing schema.** The tables already lived in Neon, so models are `managed = False` in production (Django never
  alters them). In tests, `MOINA_MANAGE_TABLES=1` lets Django create them in an empty database.
- **Pure scheduling logic.** `reminders/schedule.py` decides which reminders are due (advance notice, daily
  reminders, medicine times) without touching the database, which makes it unit-testable.
- **Security.**
  - Rate limiting is stored in PostgreSQL, with one atomic `INSERT … ON CONFLICT` per attempt. It covers login,
    sign-up, password reset, and the admin code (blocked for 30 min after 8 failures).
  - Password-reset links work once and expire after 1 hour; only their SHA-256 hash is stored.
  - CORS is limited to the site's own domains.
  - Security headers (CSP, HSTS, X-Frame-Options…) are set in `vercel.json`.
  - There are no secrets in the code: everything comes from environment variables.
- **Reminders ring until stopped.** Each send is recorded in `reminder_sent`. The notification repeats at the
  chosen interval (for up to 3 h) until it is acknowledged, either from the notification itself through an
  HMAC-signed link or from the app.

## Running locally

```bash
cd backend
pip install -r requirements-dev.txt
# tests: needs a local PostgreSQL
TEST_DATABASE_URL=postgres://postgres@localhost:5432/moina_test pytest
# the whole app (PWA + API) on http://localhost:8000, with an empty local database
export DATABASE_URL=postgres://postgres@localhost:5432/moina MOINA_MANAGE_TABLES=1 DJANGO_DEBUG=1 SESSION_SECRET=dev
python manage.py migrate --run-syncdb && python manage.py runserver
```

## Environment variables

| Name | Purpose |
|---|---|
| `DATABASE_URL` | Neon connection string |
| `SESSION_SECRET` | Signs session tokens and reminder-stop links |
| `ADMIN_CODE` / `RECOVERY_CODE` | Initial admin code and recovery code (the admin code can then be changed from the app; stored hashed) |
| `BREVO_API_KEY`, `MAIL_FROM_EMAIL` | E-mail sending |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Web Push |

## API

| Route | Methods | Description |
|---|---|---|
| `/api/auth?action=signup\|login\|forgot\|recover` | POST | Accounts and password reset |
| `/api/auth` | GET, PATCH | Logged-in profile, password change |
| `/api/state` | GET, PUT | The account's data |
| `/api/config` | GET, PUT (admin) | App settings |
| `/api/admin?action=…` | GET, POST, PATCH, DELETE | Admin: accounts, payments, admin code |
| `/api/payments` | GET, POST | Payments declared by the user |
| `/api/push` | GET, POST, DELETE · `?action=ack` | Push subscriptions, stopping a reminder |
| `/api/cron` | GET | Sends due reminders (at most one run every 20 s) |
