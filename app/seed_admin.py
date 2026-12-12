"""Promote or create an administrator using explicit command-line credentials."""
import argparse
import getpass
import sys
from .database import SessionLocal
from .main import hash_password
from .models import User

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password-stdin", action="store_true", help="read a password from stdin (automation only)")
    args = parser.parse_args()
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Admin password (12+ chars): ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            parser.error("passwords do not match")
    if len(password) < 12:
        parser.error("password must be at least 12 characters")
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == args.email.lower()).first()
        if user:
            user.name, user.password_hash, user.role, user.email_verified = args.name, hash_password(password), "admin", True
        else:
            db.add(User(name=args.name, email=args.email.lower(), password_hash=hash_password(password), role="admin", email_verified=True))
        db.commit()
    print(f"Administrator ready: {args.email.lower()}")

if __name__ == "__main__":
    main()
