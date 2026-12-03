"""Database setup: SQLAlchemy engine and session factory (SQLite)."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./restaurant.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_columns():
    """Add columns that newer code expects to a database created earlier.

    SQLAlchemy create_all() never alters an existing table, so new columns
    are added here with plain ALTER TABLE statements. Safe to run on every
    boot: it only adds columns that are missing.
    """
    from sqlalchemy import text

    wanted = {
        "restaurants": [
            ("messaging_channel", "VARCHAR DEFAULT 'sms'"),
            ("birthday_template", "TEXT"),
            ("reminder_template", "TEXT"),
        ],
        "menu_items": [
            ("image_url", "VARCHAR DEFAULT ''"),
        ],
    }
    with engine.begin() as conn:
        for table, columns in wanted.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table})"))
            }
            for name, ddl in columns:
                if name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                    )
