"""Add reading_attempt.error_classification and its rule if they are missing.

4d8ac9f62e11 normally adds them. But daca9dcb1e3e used to follow 9cde937f7a48, and was later
changed to follow 4d8ac9f62e11. A database already at daca9dcb1e3e therefore never ran
4d8ac9f62e11, even though it reports the same version as one that did. This migration checks
the real table, so it repairs those databases and changes nothing on the others.

It has to read a real database, so it can't be used with `alembic upgrade --sql`.

Revision ID: 7c3e5b9a1d42
Revises: 4f2a9c1d8b63
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7c3e5b9a1d42"
down_revision: str | None = "4f2a9c1d8b63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "reading_attempt"
COLUMN = "error_classification"
RULE = "ck_reading_attempt_error_classification"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns(TABLE)}
    rules = {rule["name"] for rule in inspector.get_check_constraints(TABLE)}

    # The same column and rule as 4d8ac9f62e11, each added only if it is missing.
    if COLUMN not in columns:
        op.add_column(TABLE, sa.Column(COLUMN, sa.String(length=20), nullable=True))
    if RULE not in rules:
        op.create_check_constraint(
            RULE,
            TABLE,
            "error_classification IS NULL OR "
            "error_classification IN ('articulation', 'unclassified')",
        )


def downgrade() -> None:
    # Does nothing on purpose: 4d8ac9f62e11 owns the column and removes it in its own downgrade.
    pass
