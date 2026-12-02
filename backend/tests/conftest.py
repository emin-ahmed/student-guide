"""Test setup: env vars first, then imports. Needs the docker db (guide_test)."""
import os

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://guide:guide@localhost:5434/guide_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ.update({"ADMIN_API_KEY": "admin-test-key", "ANTHROPIC_API_KEY": "test"})

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.models import apply_schema, engine  # noqa: E402


@pytest.fixture
def db():
    """A Session on the test database, schema dropped and re-applied per test."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    apply_schema(engine)
    with Session(engine) as session:
        yield session
        session.rollback()
