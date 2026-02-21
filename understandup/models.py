"""Peewee ORM models for UnderStandup."""

import datetime
from pathlib import Path

from peewee import (
    CharField,
    DateTimeField,
    ForeignKeyField,
    IntegerField,
    Model,
    SqliteDatabase,
    TextField,
)

DB_PATH = Path(__file__).parent.parent / "understandup.db"

db = SqliteDatabase(None)  # Deferred initialization


class BaseModel(Model):
    """Base model that binds all models to the deferred database."""

    class Meta:
        database = db


class Setting(BaseModel):
    """Key-value store for app configuration (tokens, API keys, preferences)."""

    key = CharField(unique=True)
    value = TextField()


class Repository(BaseModel):
    """A tracked GitHub repository (e.g. 'org/repo')."""

    full_name = CharField(unique=True)
    last_synced_at = DateTimeField(null=True)


class Developer(BaseModel):
    """A developer whose PRs are tracked."""

    display_name = CharField()
    github_username = CharField(unique=True)


class PullRequest(BaseModel):
    """A merged pull request from a tracked repository."""

    repo = ForeignKeyField(Repository, backref="prs", on_delete="CASCADE")
    developer = ForeignKeyField(Developer, backref="prs", on_delete="CASCADE")
    github_id = IntegerField(unique=True)
    title = CharField()
    body = TextField(null=True)
    merged_at = DateTimeField()
    html_url = CharField()
    ai_summary = TextField(null=True)
    created_at = DateTimeField(default=datetime.datetime.now)


ALL_MODELS = [Setting, Repository, Developer, PullRequest]


def init_db(db_path: str | Path | None = None) -> None:
    """Initialize the database connection and create tables.

    Args:
        db_path: Path to the SQLite database file. If None, uses the default path.
                 Pass ':memory:' for an in-memory database (useful for testing).
    """
    resolved = str(DB_PATH) if db_path is None else str(db_path)

    db.init(resolved)
    db.connect(reuse_if_open=True)
    db.create_tables(ALL_MODELS)


def close_db() -> None:
    """Close the database connection if open."""
    if not db.is_closed():
        db.close()
