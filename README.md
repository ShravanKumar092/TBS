# Encore — Event Ticket Booking

Encore is a full-stack event discovery and ticket booking SPA. It uses React, Tailwind CSS, FastAPI, SQLAlchemy, and persistent SQLite or PostgreSQL storage. Members can search upcoming events, book and cancel tickets, and view ticket QR passes. Administrators manage events and seat inventory.

## Features

- JWT login, role-based event administration, email verification, one-time password reset links, and database-backed login throttling.
- Search by name, venue, category, date range, and ticket price range.
- Transactional inventory changes, booking price snapshots, idempotency keys, booking status, and ticket QR passes.
- Cancellation ownership and event-time checks, ticket restoration, audit records, and queued notifications.
- Alembic schema migrations, PostgreSQL support, health/readiness endpoints, structured request logs, Docker Compose, and CI workflows.
- Demo payment records are supported for local journeys. Live payment-provider checkout and refunds are not configured.

## Requirements

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- Docker Desktop for the PostgreSQL Compose setup (optional).

## Run locally with SQLite

### Backend

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a unique random `JWT_SECRET` in `.env`, then apply the schema and start the API:

```powershell
python -m alembic upgrade head
uvicorn app.main:app --reload
```

The API is at `http://localhost:8000`, docs at `/docs`, and liveness/readiness checks at `/health/live` and `/health/ready`. Migrations create the SQLite `tickets.db` database; the app does not create tables on startup.

Create an admin using hidden password prompts (minimum 12 characters):

```powershell
python -m app.seed_admin --name "Event Admin" --email admin@example.com
```

### Frontend

```powershell
npm ci
npm run dev
```

Open `http://localhost:5173`. The Vite development proxy sends `/api` requests to `http://localhost:8000`. Registration returns a verification link token in non-production mode so the local UI can verify the account during the signup journey. In production, verification and reset links are delivered via the notification worker.

### PostgreSQL via Docker Compose

Copy `.env.example` to `.env`, set a strong `POSTGRES_PASSWORD` and `JWT_SECRET`, then run:

```powershell
docker compose up --build
```

Compose starts PostgreSQL, applies migrations before the API starts, runs the notification worker, and serves the SPA at `http://localhost:8080`. The local Compose defaults use demo payments and console email previews. Configure `EMAIL_DELIVERY=smtp` and the `SMTP_*` variables to deliver messages through an SMTP account. Do not commit `.env` or production credentials.

## Authentication and email

Public registration creates member accounts only. In production, an unverified account cannot log in. Verification and password reset tokens are single-use, stored as hashes, and expire. Resetting a password invalidates previously issued bearer tokens. The development notification mode previews email content in the worker output; production requires SMTP delivery.

Run or inspect queued notification delivery with:

```powershell
python -m app.notification_worker
```

Login throttling currently allows five failed attempts per email and remote address within 15 minutes. `AuditLog` records auth and admin actions. Before a public launch, add a managed secrets service, operational alerting/retention policies, and review deployment-specific rate limits.

## API overview

Protected routes require `Authorization: Bearer <token>`. Event writes and seat changes require an administrator role.

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register a member |
| POST | `/api/auth/verify-email` | Consume a verification token |
| POST | `/api/auth/login` | Log in |
| POST | `/api/auth/request-password-reset` | Request a password reset |
| POST | `/api/auth/reset-password` | Consume a reset token |
| GET | `/api/events` | List upcoming events |
| GET | `/api/events/search` | Search by name, venue, category, dates, or price |
| POST / PUT / DELETE | `/api/events` or `/api/events/{id}` | Admin event management |
| POST | `/api/events/{id}/book` | Book `{ "tickets": 2 }`; accepts an `Idempotency-Key` header |
| POST | `/api/events/{id}/add-seats` | Admin adds `{ "seats": 50 }` |
| GET | `/api/bookings/me` | View current member bookings |
| POST | `/api/bookings/{id}/cancel` | Cancel an eligible owned booking |
| GET | `/api/tickets/{code}/qr.svg` | Fetch an active, owned ticket QR code |

## Tests and reports

```powershell
python -m pytest -q
npm run build
npm run test:e2e
```

The Python suite includes API and upgrade acceptance tests for auth, verification/reset flows, rate limits, audit records, uniqueness, filters, booking validation, inventory, payment idempotency, ticket issuance, QR ownership, cancellation, and inventory restoration. Playwright covers the member booking/cancellation and admin event journeys. Its test environment uses a disposable SQLite database and local demo payment mode. CI also runs backend tests against PostgreSQL and builds the frontend.

Latest recorded test results are in [test-report.md](test-report.md). Browser automation must complete successfully before treating its journey screenshots as submission evidence.

## Screenshots

Captured by the passing Playwright journeys (`npm run test:e2e`):

![Member My Tickets with an active QR pass](screenshots/member-booking.png)

![Admin event management screen](screenshots/admin-events.png)

## Remaining production work

- Configure a real payment provider with checkout, webhook signature verification, payment reconciliation, refunds, and booking expiry. Current payment records explicitly use demo mode; cancellation does not issue a payment refund.
- Provision managed PostgreSQL and secrets, supply production SMTP credentials, and run backup/restore drills.
- Deploy to a hosting provider, set production origins and HTTPS, and configure monitoring, alerting, and log retention. Docker Compose is a local deployment scaffold, not a hosted production deployment.
- Replace the reconstructed chat transcript in `prompts/` with a native tool export if the client makes one available.

## My AI Usage

**ChatGPT (Codex)** assisted with project scaffolding, acceptance test design, API and UI implementation, debugging, documentation, and the upgrade work. The assistant helped identify business-rule edge cases and proposed an upgrade path. I reviewed the changes against automated acceptance tests and frontend builds; the browser suite did not complete, so those flows still need an end-to-end run.

AI assistance sped up the initial structure and let me test a broader set of edge cases, while the generated changes still required review and corrections. The chat client did not provide a native conversation export. The visible conversation text has been copied into `prompts/chatgpt-session.txt`; it is not a verbatim exported history and should be replaced with the exact export if available.

## Git workflow

This kata uses a fresh repository initialized for this assessment. Backend behaviors were developed test-first, including new upgrade acceptance tests. AI-assisted commits include a co-author trailer. A Git bundle is included as `encore-assessment.bundle`.
