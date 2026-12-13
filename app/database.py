import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker


load_dotenv()


# --------------------------------------------------
# Database Configuration
# --------------------------------------------------

database_url_override = os.getenv("DATABASE_URL")

if database_url_override:
    # Use explicit DATABASE_URL when provided.
    # This is especially useful for integration tests.
    DATABASE_URL = make_url(database_url_override)

else:
    # Otherwise, construct the URL from individual variables.
    required_vars = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]

    missing = [
        key for key in required_vars
        if not os.getenv(key)
    ]

    if missing:
        raise RuntimeError(
            "Missing database environment variables: "
            + ", ".join(missing)
        )

    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
    )


# --------------------------------------------------
# SQLAlchemy Engine and Session
# --------------------------------------------------

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


# --------------------------------------------------
# Base Model
# --------------------------------------------------

class Base(DeclarativeBase):
    pass


# --------------------------------------------------
# Database Dependency
# --------------------------------------------------

def get_db():
    with SessionLocal() as session:
        yield session
