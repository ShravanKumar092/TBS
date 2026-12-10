# Encore — Event Ticket Booking

Encore is a full-stack event discovery and ticket booking app. It pairs a responsive React single-page interface with a FastAPI REST API and persistent SQLite storage. Members can find upcoming events, book tickets, and manage cancellations; administrators can manage event listings and seat inventory.

## Features

- Email and password registration and login with signed bearer tokens.
- Role-checked event administration and a command-line admin provisioning tool.
- Search by event name, venue, category, date range, and price range.
- Booking inventory updates, booking-time price snapshots, ownership checks, and seat restoration on eligible cancellations.
- Responsive event discovery, booking history, and admin UI.
- SQLite by default, with the option to use another SQLAlchemy database URL.

## Requirements

- Python 3.11 or newer.
- Node.js 20 or newer and npm.

## Run locally

### Backend

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`; interactive API docs are at `http://localhost:8000/docs`. SQLite creates `tickets.db` in the project directory on first run. Set a unique `JWT_SECRET` in `.env` before using the app beyond local development.

Create the first administrator in another terminal. Use a unique password and keep it private:

```powershell
python -m app.seed_admin --name "Event Admin" --email admin@example.com --password "change-this-password"
```

Public registration always creates a regular member account. To configure another database, set `DATABASE_URL` to a SQLAlchemy URL before starting the API.

### Frontend

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. The frontend expects the API at `http://localhost:8000/api`. Set `VITE_API_URL` if the API uses a different origin, and set `FRONTEND_ORIGIN` on the backend to the frontend's origin for CORS.

## API overview

All event and booking routes require `Authorization: Bearer <token>`. Event writes and seat changes additionally require an admin role.

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register a member |
| POST | `/api/auth/login` | Log in |
| GET | `/api/events` | List upcoming events |
| GET | `/api/events/search` | Filter with `name`, `venue`, `category`, `date_from`, `date_to`, `min_price`, and `max_price` |
| POST / PUT / DELETE | `/api/events` or `/api/events/{id}` | Admin event management |
| POST | `/api/events/{id}/book` | Book `{ "tickets": 2 }` |
| POST | `/api/events/{id}/add-seats` | Admin adds `{ "seats": 50 }` |
| GET | `/api/bookings/me` | View the current member's bookings |
| POST | `/api/bookings/{id}/cancel` | Cancel an eligible owned booking |

Errors use clear HTTP status codes and JSON `detail` messages. A booking is rejected if its event has started or its requested inventory is unavailable; cancellation is allowed only once, by its owner, before the event starts.

## Tests

Run the backend acceptance suite:

```powershell
python -m pytest -q
```

Latest report: **10 passed**. The suite resets its SQLite schema between tests and covers authentication, admin-only operations, unique event codes, filtering, UTC date handling, price snapshots, ticket validation and inventory, past-event rejection, cancellation ownership, duplicate cancellation, and seat restoration.

## Screenshots

The logged-out landing page introduces Encore. Create a member account for event discovery and My Tickets; administrator accounts also see event controls. Screenshots are not included in this workspace copy: the browser access host was unavailable and local API port binding was denied during this session, so the running application could not be captured end to end.

## My AI Usage

**ChatGPT (Codex)** was used during this assessment to scaffold the FastAPI and React application, shape acceptance tests around the stated business rules, implement API and interface code, and prepare setup documentation. It also identified that letting a user choose an admin role during public registration would be unsafe, so administrator provisioning is kept to a local command-line tool.

The assistant ran the backend tests and production build after implementation. AI assistance made it faster to establish the project structure and explore edge cases, but generated code still needed acceptance checks and security review. The browser could not be reached for visual review in this environment. The available conversation record for this assessment is in `prompts/`; the chat client did not expose a direct history export.

## Git workflow

This repository was initialized for this kata after receiving the assessment. Backend tests were authored and run before the API implementation (red on the missing app, then green after implementation). Keep future changes small and commit each test-first behavior with a descriptive message and an AI co-author trailer when AI assistance was used.

## Submission follow-through

- Capture screenshots of the landing page, event discovery, member bookings, and admin event tools after the app can be opened with the API available. They are not included in this workspace copy.
- `prompts/chatgpt-session.txt` contains the visible messages reconstructed for this session because no chat export was available. Replace it with the tool's verbatim export if one becomes available; do not treat this reconstruction as a native export.
- A complete Git bundle is included as `encore-assessment.bundle`; a public remote and live deployment are optional follow-up work.

## Production upgrade roadmap

1. Move from local SQLite to managed PostgreSQL and add Alembic migrations, backups, and restore checks.
2. Add browser-based end-to-end tests for registration, booking, cancellation, and admin workflows; capture the required screenshots in the same pass.
3. Expand the event filter UI to expose venue, date range, and price range, which are already supported by the search API.
4. Add account verification, password reset, rate limits, audit logs, and a secrets manager. Replace the development JWT fallback and the admin CLI's visible password argument with secure configuration and hidden input.
5. Add payment-provider checkout with idempotent payment records, refund rules, and booking expiry; add email confirmations and QR-code tickets after payment is successful.
6. Add CI for backend and frontend checks, a Docker setup, structured logs, health checks, and monitored deployment.
