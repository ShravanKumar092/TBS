# Test Report

Run on 2026-12-11 in the project workspace.

```text
Command: python -m pytest -q
Result: 10 passed
```

The backend suite covers auth and protected routes, privilege assignment, event create/update/delete and event-code uniqueness, event search, ticket validation, inventory updates, booking totals, event-start restrictions, cancellation ownership and repeat cancellation, and inventory restoration.

Frontend production build:

```text
Command: npm run build
Result: passed (Vite production bundle generated)
```
