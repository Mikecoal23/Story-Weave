"""Migration 7c3e5b9a1d42 adds `reading_attempt.error_classification` and its rule if missing.

Some databases skipped 4d8ac9f62e11, the migration that normally adds them. Each test builds
a small `reading_attempt` table in a throwaway schema and runs the repair on it.
Local Postgres only; skips, loudly, when none is running.
"""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, Column, Integer, MetaData, String, Table, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from support import throwaway_schema

REVISION = "7c3e5b9a1d42"
COLUMN = "error_classification"
RULE = "ck_reading_attempt_error_classification"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

STARTING_POINTS = ["column and rule missing", "only rule missing", "both present"]


def build_table(starting_point: str) -> Table:
    parts: list[Column | CheckConstraint] = [Column("id", Integer, primary_key=True)]
    if starting_point != "column and rule missing":
        parts.append(Column(COLUMN, String(20)))
    if starting_point == "both present":
        parts.append(
            CheckConstraint(
                f"{COLUMN} IS NULL OR {COLUMN} IN ('articulation', 'unclassified')", name=RULE
            )
        )
    return Table("reading_attempt", MetaData(), *parts)


def run_migration(db: Session, step: str) -> None:
    """Run only this migration's `upgrade` or `downgrade`, on the test's own connection."""
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))
    migration = script.get_revision(REVISION)
    with Operations.context(MigrationContext.configure(db.connection())):
        getattr(migration.module, step)()


def table_shape(db: Session) -> tuple[list[str], list[str]]:
    """The table's column names and rule names."""
    inspector = inspect(db.connection())
    columns = [column["name"] for column in inspector.get_columns("reading_attempt")]
    rules = [str(rule["name"]) for rule in inspector.get_check_constraints("reading_attempt")]
    return columns, rules


def saved_rows(db: Session) -> list[tuple[int, str | None]]:
    rows = db.execute(text(f"SELECT id, {COLUMN} FROM reading_attempt ORDER BY id"))
    return [(row[0], row[1]) for row in rows]


def insert(db: Session, row_id: int, value: str | None) -> None:
    db.execute(
        text(f"INSERT INTO reading_attempt (id, {COLUMN}) VALUES (:id, :value)"),
        {"id": row_id, "value": value},
    )


@pytest.mark.parametrize("starting_point", STARTING_POINTS)
def test_repair_adds_only_what_is_missing_and_keeps_rows(starting_point: str) -> None:
    table = build_table(starting_point)
    with throwaway_schema(
        "repair_migration_test", [table], not_tested="the repair migration", seeded=False
    ) as db:
        # A row saved before the repair. If the column exists, the row has a value to keep.
        if starting_point == "column and rule missing":
            db.execute(text("INSERT INTO reading_attempt (id) VALUES (1)"))
            old_value = None
        else:
            insert(db, 1, "articulation")
            old_value = "articulation"

        run_migration(db, "upgrade")

        assert table_shape(db) == (["id", COLUMN], [RULE])
        assert saved_rows(db) == [(1, old_value)]

        # The rule allows these three values and nothing else.
        insert(db, 2, None)
        insert(db, 3, "articulation")
        insert(db, 4, "unclassified")
        with pytest.raises(IntegrityError, match=RULE), db.begin_nested():
            insert(db, 5, "something else")

        # Running it again changes nothing.
        before = (table_shape(db), saved_rows(db))
        run_migration(db, "upgrade")
        assert (table_shape(db), saved_rows(db)) == before


def test_undoing_the_repair_keeps_the_column_and_its_data() -> None:
    # 4d8ac9f62e11 owns the column, so undoing the repair must not remove it.
    table = build_table("column and rule missing")
    with throwaway_schema(
        "repair_migration_test", [table], not_tested="the repair migration", seeded=False
    ) as db:
        run_migration(db, "upgrade")
        insert(db, 1, "articulation")

        run_migration(db, "downgrade")

        assert table_shape(db) == (["id", COLUMN], [RULE])
        assert saved_rows(db) == [(1, "articulation")]
