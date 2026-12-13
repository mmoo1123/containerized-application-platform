
import os
from urllib.parse import urlparse

import pytest

from sqlalchemy import delete, inspect

from app.database import engine, SessionLocal
from app.models import Task
from app.queue import redis_connection


@pytest.fixture(scope="session", autouse=True)
def verify_test_environment():

    if engine.url.database != "taskdb_test":
        raise RuntimeError(
            "Tests must use the dedicated taskdb_test database"
        )

    redis_url = urlparse(os.environ.get("REDIS_URL", ""))

    if redis_url.port != 6380:
        raise RuntimeError(
            "Tests must use the dedicated Redis test instance on port 6380"
        )

    if not inspect(engine).has_table("tasks"):
        raise RuntimeError(
            "Test database is not migrated. Run alembic upgrade head."
        )

    redis_connection.ping()


@pytest.fixture(autouse=True)
def clean_test_state():

    redis_connection.flushdb()

    with SessionLocal() as session:
        session.execute(delete(Task))
        session.commit()

    yield

    redis_connection.flushdb()

    with SessionLocal() as session:
        session.execute(delete(Task))
        session.commit()
