# Test Report

Run on 2026-12-12 in the project workspace.

## Backend tests

```text
Command: python -m pytest -q
Result: 20 passed
```

Covers authentication and authorization, verification/reset token reuse, login throttling, event uniqueness/search, booking validation and inventory, demo idempotency, Stripe Checkout reservation, webhook signature rejection/fulfillment/deduplication, cancellation/refund behavior, unpaid reservation expiry, ticket QR ownership, and SQLite backup/restore validation.

## Frontend production build

```text
Command: npm run build
Result: passed (Vite production bundle generated)
```

## Browser journeys

```text
Command: npx playwright test --workers=1 --timeout=30000 --reporter=list
Result: 2 passed
```

The member journey registered, searched, booked, opened the QR pass, cancelled, and verified the ticket was no longer active. The admin journey logged in and created an event. Screenshots are [member-booking.png](screenshots/member-booking.png) and [admin-events.png](screenshots/admin-events.png).

Both tests reported `ok`, but Playwright did not exit cleanly after browser teardown in this Windows workspace. The test process was stopped after the two passing results appeared. CI runs the same journeys on Ubuntu.

## Migrations, backups, and Compose

```text
Command: alembic upgrade head (fresh SQLite database)
Result: both schema revisions applied

Command: python -m app.database_backup --output ./backup-check/encore-test.sqlite3
Result: backup created with SHA-256 checksum

Command: python -m app.database_restore_check --backup ./backup-check/encore-test.sqlite3
Result: restore integrity check passed at schema a73c4dd164b2

Command: docker compose config --quiet (required secrets supplied in process environment)
Result: passed

Command: Python YAML parse of render.yaml
Result: passed; hosted blueprint structure and service references parse successfully
```

The CI workflow includes a full PostgreSQL `pg_dump` and isolated `pg_restore` validation. This local workspace did not run a managed PostgreSQL service or a real Stripe transaction; the Stripe tests use mocked provider responses and the real SDK's signature verifier.
