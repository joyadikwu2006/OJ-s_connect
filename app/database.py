from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_auth_schema():
    """Best-effort schema guard for deployments without migrations.
    Adds auth columns introduced after initial release.
    """
    dialect = engine.dialect.name
    statements = []
    if dialect == "postgresql":
        statements = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS username VARCHAR(50)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS birthday TIMESTAMP",
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)",
        ]
    elif dialect == "sqlite":
        # SQLite doesn't support IF NOT EXISTS for ADD COLUMN on older versions; ignore duplicate errors.
        statements = [
            "ALTER TABLE users ADD COLUMN username VARCHAR(50)",
            "ALTER TABLE users ADD COLUMN birthday DATETIME",
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)",
        ]
    else:
        return

    with engine.begin() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
            except Exception:
                # Column/index may already exist.
                pass
