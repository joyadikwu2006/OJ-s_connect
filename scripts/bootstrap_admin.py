import os

from pydantic import EmailStr, TypeAdapter
from app.auth import hash_password
from app.database import SessionLocal
from app.models import Role, User


def main():
    email = os.environ.get("ADMIN_BOOTSTRAP_EMAIL", "").strip().lower()
    name = os.environ.get("ADMIN_BOOTSTRAP_NAME", "").strip()
    password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD", "")

    if not all([email, name, password]):
        print("Admin bootstrap skipped: credentials not configured.")
        return

    email = TypeAdapter(EmailStr).validate_python(email)

    if len(password) < 12:
        raise ValueError("Admin password must contain at least 12 characters.")

    with SessionLocal() as db:
        existing_admin = db.query(User).filter(
            User.role == Role.ADMIN
        ).first()

        if existing_admin:
            print("An administrator already exists. Bootstrap skipped.")
            return

        existing_user = db.query(User).filter(
            User.email == email
        ).first()

        if existing_user:
            raise ValueError("This email already belongs to another account.")

        admin = User(
            email=email,
            full_name=name,
            role=Role.ADMIN,
            hashed_password=hash_password(password),
        )

        db.add(admin)
        db.commit()

    print("Initial administrator created successfully.")


if __name__ == "__main__":
    main()