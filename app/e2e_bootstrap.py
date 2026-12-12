"""Prepare a disposable, deterministic database for the local Playwright suite."""
from .database import Base, DATABASE_URL, SessionLocal
from .main import hash_password
from .models import User

ADMIN_EMAIL = "e2e-admin@example.com"
ADMIN_PASSWORD = "e2e-password-at-least-twelve"

with SessionLocal() as db:
    if not DATABASE_URL.endswith("e2e.db"):
        raise RuntimeError("E2E bootstrap only operates on the disposable e2e.db database")
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    user = User(name="Encore E2E Admin", email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PASSWORD), role="admin", email_verified=True)
    db.add(user)
    db.commit()
