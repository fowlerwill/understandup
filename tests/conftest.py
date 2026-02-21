"""Shared test fixtures."""

import pytest

from understandup.models import ALL_MODELS, close_db, db


@pytest.fixture(autouse=True)
def _setup_test_db() -> None:  # type: ignore[misc]
    """Set up an in-memory SQLite database for each test."""
    db.init(":memory:")
    db.connect()
    db.create_tables(ALL_MODELS)
    yield  # type: ignore[misc]
    db.drop_tables(ALL_MODELS)
    close_db()
