"""Tables. SQLite on your laptop, Postgres (Neon) when deployed."""
from datetime import datetime, timezone

from sqlalchemy import (JSON, Column, DateTime, Integer, MetaData, String, Table, Text,
                        UniqueConstraint, create_engine)
from sqlalchemy.pool import StaticPool

from app import config

url = config.DATABASE_URL.replace("postgresql://", "postgresql+psycopg://")
extra = {}
if url.endswith(":memory:"):          # tests: one shared in-memory database
    extra = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
engine = create_engine(url, pool_pre_ping=True, **extra)
meta = MetaData()


def now():
    return datetime.now(timezone.utc)


conversations = Table(
    "conversations", meta,
    Column("id", String, primary_key=True),
    Column("tenant", String, index=True),     # hash of the TMS key
    Column("key_enc", Text),                  # the TMS key, encrypted
    Column("awb", String, index=True),
    Column("phone_hash", String),
    Column("state", String, index=True),
    Column("reason", String),
    Column("language", String),
    Column("data", JSON),                     # ndr_id, pending action, etc.
    Column("created_at", DateTime(timezone=True)),
    Column("last_bot_at", DateTime(timezone=True)),
    Column("resolved_at", DateTime(timezone=True)),
)

events = Table(                               # the timeline
    "events", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("conversation_id", String, index=True),
    Column("at", DateTime(timezone=True)),
    Column("kind", String),                   # bot, customer, ops, write, system
    Column("text", Text),
    Column("speech", Text),                   # how to say it aloud (bot messages only)
    Column("vlang", String),                  # voice language for it, e.g. hi-IN
)

writes = Table(                               # the write ledger
    "writes", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("conversation_id", String),
    Column("tenant", String),
    Column("ndr_id", String),
    Column("action", String),
    Column("payload", JSON),
    Column("status", String),                 # pending, done, rejected
    UniqueConstraint("tenant", "ndr_id", "action"),
)

opt_outs = Table(
    "opt_outs", meta,
    Column("tenant", String, primary_key=True),
    Column("phone_hash", String, primary_key=True),
)

meta.create_all(engine)


def _add_missing_columns():
    """create_all never alters an existing table, so add the two newer event columns on databases made earlier."""
    from sqlalchemy import inspect, text as sql
    have = {c["name"] for c in inspect(engine).get_columns("events")}
    for name, kind in (("speech", "TEXT"), ("vlang", "VARCHAR")):
        if name not in have:
            with engine.begin() as db:
                db.execute(sql(f"ALTER TABLE events ADD COLUMN {name} {kind}"))


_add_missing_columns()
