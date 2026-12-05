from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings

# This project installs psycopg v3 (psycopg[binary]), not psycopg2.
# Supabase's standard connection string starts with postgresql://; tell
# SQLAlchemy explicitly to use its psycopg v3 dialect.
database_url = settings.database_url.strip()
if database_url.startswith("postgres://"):
    database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
elif database_url.startswith("postgresql://"):
    database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]

# Supabase's transaction pooler may reuse a backend connection for a
# different client. Disable psycopg's automatic prepared statements to avoid
# DuplicatePreparedStatement errors (for example, "_pg3_0 already exists").
if database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    connect_args = {"prepare_threshold": None}

engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
