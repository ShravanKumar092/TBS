"""Promote or create an administrator using explicit command-line credentials."""
import argparse
from .database import Base, SessionLocal, engine
from .main import hash_password
from .models import User

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == args.email.lower()).first()
        if user:
            user.name, user.password_hash, user.role = args.name, hash_password(args.password), "admin"
        else:
            db.add(User(name=args.name, email=args.email.lower(), password_hash=hash_password(args.password), role="admin"))
        db.commit()
    print(f"Administrator ready: {args.email.lower()}")

if __name__ == "__main__":
    main()
