"""Create a staff account (there is no public sign-up).

Usage:
    python -m scripts.create_staff admin@gadgetmy.com
The password is asked interactively so it never lands in shell history.
"""

import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app import models  # noqa: F401
from app.auth import hash_password
from app.db import Base, SessionLocal, engine
from app.models import Staff


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.create_staff <email>")
    try:
        email = TypeAdapter(EmailStr).validate_python(sys.argv[1]).lower()
    except ValidationError:
        sys.exit("Invalid email")

    password = getpass.getpass("Password (min 8 chars): ")
    if len(password) < 8:
        sys.exit("Password too short")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Staff).where(Staff.email == email)):
            sys.exit(f"Staff {email} already exists")
        db.add(Staff(email=email, password_hash=hash_password(password)))
        db.commit()
    print(f"Created staff {email}")


if __name__ == "__main__":
    main()
