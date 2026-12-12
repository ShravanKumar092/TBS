# Encore — Event Ticket Booking

Encore is a full-stack event discovery and ticket booking SPA. It uses React, Tailwind CSS, FastAPI, SQLAlchemy, and persistent SQLite or PostgreSQL storage. Members search events, book tickets, manage cancellations, and view QR ticket passes. Administrators manage events and inventory.

## Features

- JWT authentication, administrator authorization, email verification, one-time password resets, throttled login attempts, and audit records.
- Search by name, venue, category, date range, and price range.
- Idempotent booking, reserved inventory, price snapshots, QR tickets, cancellation, and seat restoration.
- Demo payments for local journeys and optional Stripe Checkout with verified webhooks, duplicate event protection, full eligible refunds, expiry, and reconciliation.
- Alembic migrations, PostgreSQL support, SQLite/PostgreSQL backup utilities, health/readiness routes, structured request logs, Docker Compose, and CI.

## Requirements

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- PostgreSQL client utilities for PostgreSQL backup and restore checks; Docker Desktop is optional for the local PostgreSQL Compose setup.

## Run locally with SQLite

### Backend

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a unique `JWT_SECRET` in `.env`, then migrate and start the API:

```powershell
python -m alembic upgrade head
uvicorn app.main:app --reload
```

The API is at `http://localhost:8000`, docs at `/docs`, and liveness/readiness endpoints at `/health/live` and `/health/ready`. Migrations create `tickets.db`; the application does not create database tables on startup.

Create an administrator using hidden password prompts (minimum 12 characters):

```powershell
python -m app.seed_admin --name "Event Admin" --email admin@example.com
```

### Frontend

```powershell
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://localhost:8000`. In non-production registration returns a one-time verification token to the local UI. In production the notification worker delivers verification and reset links through SMTP.

## PostgreSQL and Docker Compose

Copy `.env.example` to `.env`, set strong `POSTGRES_PASSWORD` and `JWT_SECRET` values, and run:

```powershell
docker compose up --build
```

Compose starts PostgreSQL, applies migrations before the API starts, runs the operations worker, serves the SPA at `http://localhost:8080`, and writes daily backups to a retained Docker volume (seven most recent files). That local volume is not an offsite or managed backup. Production should use the database provider's automated backups and an offsite copy.

## Hosted deployment blueprint

`render.yaml` defines a Render Blueprint with managed PostgreSQL, an API web service, the operations worker, and the static React site. Connect this repository in Render and create a Blueprint from `render.yaml`. During setup, provide:

- `FRONTEND_ORIGINS`: the deployed static site's HTTPS origin.
- `FRONTEND_PUBLIC_URL`: the same site URL, used in verification, reset, and checkout links.
- `VITE_API_URL`: the deployed API URL ending in `/api`.
- Stripe test or live secret key and webhook signing secret, plus SMTP host, user, password, and sender.

After the services have assigned their HTTPS URLs, set the three URL values in the dashboard and redeploy the API, worker, and static site. Configure the Stripe webhook endpoint as `https://<api-host>/api/payments/stripe/webhook`. The blueprint keeps credentials out of source control and generates the JWT secret. Choose a paid database plan with automated backups and point-in-time recovery for production, then schedule an offsite backup and perform a restore drill. Configure provider alerts and log retention after deployment. The blueprint is infrastructure configuration; it does not provision services until imported into an authorized Render account.

## Stripe Checkout

Local runs default to demo payments. To exercise a Stripe test account, configure `PAYMENTS_MODE=stripe`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, and `FRONTEND_PUBLIC_URL` in `.env`, restart the API, and forward Stripe test events to `/api/payments/stripe/webhook` (for example with the Stripe CLI). The current checkout currency is USD.

The API reserves seats for 30 minutes while Checkout is pending. It confirms bookings and issues QR tickets only after a valid, amount-matched Stripe webhook. Webhook event IDs are stored to make delivery idempotent. If a customer cancels before the event, the API requests a full refund before completing cancellation. Unpaid reservations expire and return seats. The operations worker reconciles missed Checkout/refund webhooks and expires pending reservations once per minute.

Production startup requires a 32-character `JWT_SECRET`, Stripe secret and webhook keys, SMTP delivery settings, and an HTTPS `FRONTEND_PUBLIC_URL`. Store these in your hosting provider's secret manager. Never put provider keys in source control or browser code.

## Email and operations

The worker sends queued verification, password reset, booking, and cancellation messages. In development, `EMAIL_DELIVERY=console` prints previews; production requires SMTP configuration.

Run the worker locally with:

```powershell
python -m app.operations_worker
```

Create a backup and validate it locally:

```powershell
python -m app.database_backup --output .\backups\encore-manual.sqlite3
python -m app.database_restore_check --backup .\backups\encore-manual.sqlite3
```

For PostgreSQL the backup command uses `pg_dump`; restore validation requires `pg_restore`, `createdb`, and `dropdb`, and temporarily creates an isolated database using the configured database credentials. The CI workflow runs a full PostgreSQL backup/restore check. A managed provider backup/restore drill still needs to be run after that provider is provisioned.

Login throttling currently allows five failed attempts per email and remote address within 15 minutes. Request logs include request ID, route, status, and duration; they omit passwords and authorization headers. Configure external log retention, alerting, and monitoring in the hosting environment.

## API overview

Protected routes require `Authorization: Bearer <token>`. Event changes require an administrator role.

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register a member |
| POST | `/api/auth/verify-email` | Consume a verification token |
| POST | `/api/auth/login` | Log in |
| POST | `/api/auth/request-password-reset` | Request a password reset |
| POST | `/api/auth/reset-password` | Consume a reset token |
| GET | `/api/events` | List upcoming events |
| GET | `/api/events/search` | Search by event, venue, category, dates, or price |
| POST / PUT / DELETE | `/api/events` or `/api/events/{id}` | Admin event management |
| POST | `/api/events/{id}/book` | Demo-mode booking; accepts `Idempotency-Key` |
| POST | `/api/events/{id}/checkout` | Stripe checkout and temporary reservation |
| POST | `/api/payments/stripe/webhook` | Verify and process Stripe webhook events |
| GET | `/api/payments/checkout-result` | Read the logged-in owner's checkout status |
| POST | `/api/events/{id}/add-seats` | Admin adds seats |
| GET | `/api/bookings/me` | View bookings |
| POST | `/api/bookings/{id}/cancel` | Cancel an eligible owned booking and refund Stripe payment |
| GET | `/api/tickets/{code}/qr.svg` | Fetch an active, owned QR ticket |

## Tests and reports

```powershell
python -m pytest -q
npm run build
npm run test:e2e
```

The Python suite covers authentication, token expiry and reuse, throttling, authorization/audit, search, inventory rules, Stripe checkout and verified webhook fulfillment, webhook deduplication, refund handling, reservation expiry, QR ownership, and SQLite backup restore. Playwright covers member booking/QR/cancellation and admin event creation. CI also runs the backend tests and a PostgreSQL backup/restore check.

Latest results are in [test-report.md](test-report.md).

## Screenshots

Captured by the passing Playwright journeys:

![Member My Tickets view with a QR pass](screenshots/member-booking.png)

![Admin event management view](screenshots/admin-events.png)

## Remaining external setup

- Add Stripe test/live keys and webhook configuration to a secret manager, then verify transactions against the account. Code is integrated; this workspace has no Stripe account credentials.
- Provision managed PostgreSQL, SMTP, secret storage, offsite backups, and provider-side monitoring. Docker Compose is a local scaffold, not a hosted production deployment.
- The project is published at [github.com/ShravanKumar092/TBS](https://github.com/ShravanKumar092/TBS). The Render blueprint is ready to import, but this workspace has no Render account connection, so hosted provisioning and production secret configuration remain outstanding.
- Request a ChatGPT account data export from Settings → Data Controls → Export Data. When the archive is ready, replace `prompts/chatgpt-session.txt` with the exact exported conversation artifact. The current file is a reconstruction, not a native export.

## My AI Usage

**ChatGPT (Codex)** assisted with project scaffolding, acceptance test design, API and UI implementation, debugging, documentation, and the upgrades. I reviewed the changes against backend tests, frontend builds, migration/backup checks, and browser journeys.

AI assistance sped up the initial structure and expanded the tested edge cases, while generated changes still needed review and corrections. The visible conversation text has been copied into `prompts/chatgpt-session.txt`; it is not an exact export. A native account export can be requested through ChatGPT Settings → Data Controls.

## Git workflow

This kata uses a fresh repository initialized for the assessment. Backend behaviors were developed test-first, including the upgrade acceptance cases. AI-assisted commits include a co-author trailer. The verified Git bundle is included as `encore-assessment.bundle`.
