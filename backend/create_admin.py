"""Create the first ExamPrep Kenya administrator interactively."""
import getpass
from sqlalchemy import select
from app.database import Base, engine, SessionLocal
from app.models import User
from app.security import hash_password

Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    existing = db.scalar(select(User).where(User.role == "administrator"))
    if existing:
        print(f"An administrator already exists: {existing.email}")
        raise SystemExit(0)
    name = input("Administrator full name: ").strip()
    email = input("Administrator email: ").strip().lower()
    password = getpass.getpass("Password (minimum 12 characters): ")
    if len(name) < 2 or "@" not in email or len(password) < 12:
        raise SystemExit("Please provide a valid name, email and password of at least 12 characters.")
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit("That email is already registered. Promote the existing account through a controlled admin operation.")
    user = User(full_name=name, email=email, password_hash=hash_password(password), role="administrator")
    db.add(user)
    db.commit()
    print("Administrator account created.")
