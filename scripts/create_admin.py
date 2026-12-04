"""Create the first administrator account without exposing a password in shell history."""
import argparse
from getpass import getpass
from pydantic import EmailStr, TypeAdapter, ValidationError

from app.auth import hash_password
from app.database import SessionLocal
from app.models import Role, User


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    try:
        email = TypeAdapter(EmailStr).validate_python(args.email.strip()).lower()
    except ValidationError:
        parser.error("--email must be a valid email address")
    if not args.name.strip():
        parser.error("--name cannot be blank")
    password = getpass("New admin password (8+ characters): ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 8:
        parser.error("Password must be at least 8 characters")
    if password != confirmation:
        parser.error("Passwords do not match")

    with SessionLocal() as db:
        if db.query(User).filter(User.email == email).first():
            parser.error("An account with this email already exists")
        db.add(User(
            email=email,
            full_name=args.name.strip(),
            role=Role.ADMIN,
            hashed_password=hash_password(password),
        ))
        db.commit()
    print(f"Administrator created: {email}")


if __name__ == "__main__":
    main()
