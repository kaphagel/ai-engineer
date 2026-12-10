"""Shared test fixtures."""

import os
import uuid
from collections.abc import Iterator

import pytest

from iaiep import db


@pytest.fixture
def conn() -> Iterator[db.Connection]:
    """A connection to a fresh, migrated schema of the database in ``DATABASE_URL``, dropped afterwards."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    with db.connect() as admin:
        admin.execute(f"CREATE SCHEMA {schema}".encode())  # generated name, not user input
    try:
        with db.connect(schema=schema) as c:
            db.migrate(c)
            yield c
    finally:
        with db.connect() as admin:
            admin.execute(f"DROP SCHEMA {schema} CASCADE".encode())


@pytest.fixture(autouse=True)
def empty_revision_store(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test sees an empty revision store, never the developer's own ``store/`` (ADR-0032)."""
    monkeypatch.setenv("IAIEP_STORE", str(tmp_path_factory.mktemp("store")))
