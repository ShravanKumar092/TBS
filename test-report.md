# Test Report

Run on 2026-12-12 in the project workspace.

## Backend acceptance suite

```text
Command: python -m pytest -q
Result: 15 passed
```

Covers authentication, verification and password reset tokens, rate limits, admin authorization and audit records, unique event codes, event filters, booking validation, inventory updates, idempotent demo payment records, ticket and QR ownership, cancellation, and seat restoration.

## Frontend production build

```text
Command: npm run build
Result: passed (Vite production bundle generated)
```

## Browser end-to-end journeys

```text
Command: npx playwright test --workers=1 --timeout=30000 --reporter=list
Result: 2 passed
```

The member journey registered a user, searched for an event, booked a ticket, viewed the QR pass, cancelled the booking, and verified the pass was no longer shown. The admin journey logged in, created an event, and captured the event management screen. The run produced [member-booking.png](screenshots/member-booking.png) and [admin-events.png](screenshots/admin-events.png).

The browser tests passed, though the Playwright process did not exit cleanly after printing both pass results in this Windows environment. The CI workflow runs the same tests on Ubuntu. An earlier `npx playwright test` invocation (without `--workers=1`) also printed both passes but hung during browser cleanup; it was stopped after the result was confirmed.
