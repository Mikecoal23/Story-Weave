"""Add or remove one test articulation flag for the Test Reader child (local database only).

The app has no screen for articulation flags, so this is the only way to see the feature work.
Run from backend/ (the target database comes from DATABASE_URL / backend/.env):

    uv run python -m scripts.dev_articulation_flag show
    uv run python -m scripts.dev_articulation_flag add --pattern digraph_sh
    uv run python -m scripts.dev_articulation_flag remove --pattern digraph_sh

Safety rails: it refuses any database that isn't on localhost (there is no override), it only
touches the child with TEST_READER_ID and the name "Test Reader", `add` refuses if that child
already has a flag for the pattern, and `remove` deletes only a row this script added (it
marks its rows with FLAG_NOTE). Every run prints the flag counts before and after.
"""

import argparse
import sys
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import ArticulationFlag, Child, PhonicsPattern
from scripts.seed_vocabulary import LOCAL_HOSTS

# The Test Reader child made in the browser on the 2026-11-29 laptop.
TEST_READER_ID = UUID("02f3ea54-8730-4d1d-90e5-d77e35cc3a7e")
TEST_READER_NAME = "Test Reader"
FLAG_NOTE = "dev_articulation_flag.py test flag"


class FlagScriptError(Exception):
    """A reason to stop that is shown to the person running the script."""


def _test_reader(session: Session) -> Child:
    child = session.get(Child, TEST_READER_ID)
    if child is None or child.display_name != TEST_READER_NAME:
        raise FlagScriptError(f'No child called "{TEST_READER_NAME}" with id {TEST_READER_ID}.')
    return child


def _pattern_id(session: Session, code: str) -> int:
    pattern_id = session.scalar(
        select(PhonicsPattern.phonics_pattern_id).where(PhonicsPattern.code == code)
    )
    if pattern_id is None:
        codes = session.scalars(select(PhonicsPattern.code).order_by(PhonicsPattern.sequence_order))
        raise FlagScriptError(f"Unknown pattern {code!r}. Patterns: {', '.join(codes)}")
    return pattern_id


def counts(session: Session) -> tuple[int, int]:
    """(flags on Test Reader, flags on every child)."""
    mine = session.scalar(
        select(func.count())
        .select_from(ArticulationFlag)
        .where(ArticulationFlag.child_id == TEST_READER_ID)
    )
    everyone = session.scalar(select(func.count()).select_from(ArticulationFlag))
    return mine, everyone


def show(session: Session) -> list[str]:
    _test_reader(session)
    rows = session.execute(
        select(PhonicsPattern.code, ArticulationFlag.note, ArticulationFlag.created_at)
        .join(
            PhonicsPattern, PhonicsPattern.phonics_pattern_id == ArticulationFlag.phonics_pattern_id
        )
        .where(ArticulationFlag.child_id == TEST_READER_ID)
        .order_by(ArticulationFlag.created_at)
    ).all()
    return [f"  {code}  note={note!r}  created_at={created}" for code, note, created in rows]


def add_flag(session: Session, code: str) -> None:
    _test_reader(session)
    pattern_id = _pattern_id(session, code)
    already = session.scalar(
        select(func.count())
        .select_from(ArticulationFlag)
        .where(
            ArticulationFlag.child_id == TEST_READER_ID,
            ArticulationFlag.phonics_pattern_id == pattern_id,
        )
    )
    if already:
        raise FlagScriptError(f"{TEST_READER_NAME} already has a flag for {code}; nothing added.")
    session.add(
        ArticulationFlag(child_id=TEST_READER_ID, phonics_pattern_id=pattern_id, note=FLAG_NOTE)
    )
    session.flush()


def remove_flag(session: Session, code: str) -> None:
    _test_reader(session)
    pattern_id = _pattern_id(session, code)
    removed = session.execute(
        delete(ArticulationFlag).where(
            ArticulationFlag.child_id == TEST_READER_ID,
            ArticulationFlag.phonics_pattern_id == pattern_id,
            ArticulationFlag.note == FLAG_NOTE,
        )
    ).rowcount
    if not removed:
        raise FlagScriptError(f"No flag added by this script for {code}; nothing removed.")
    session.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["show", "add", "remove"])
    parser.add_argument("--pattern", help="pattern code, for example digraph_sh (add and remove)")
    parser.add_argument("--dry-run", action="store_true", help="run everything, then roll back")
    args = parser.parse_args(argv)
    if args.action != "show" and not args.pattern:
        parser.error(f"{args.action} needs --pattern")

    # Imported here so --help works without a database configured.
    from app.core.config import settings
    from app.db.session import SessionLocal

    url = make_url(settings.database_url)
    print(f"Target database: host={url.host} port={url.port} database={url.database}")
    if url.host not in LOCAL_HOSTS:
        print("Refusing: not a localhost database. This script has no override.")
        return 2

    with SessionLocal() as session:
        try:
            before = counts(session)
            print(f"Before: {TEST_READER_NAME} has {before[0]} flag(s); all children {before[1]}.")
            if args.action == "add":
                add_flag(session, args.pattern)
            elif args.action == "remove":
                remove_flag(session, args.pattern)
            after = counts(session)
            print(f"After:  {TEST_READER_NAME} has {after[0]} flag(s); all children {after[1]}.")
            for line in show(session):
                print(line)
            if args.dry_run or args.action == "show":
                session.rollback()
                print("(nothing was changed)")
            else:
                session.commit()
                print("COMMITTED.")
        except FlagScriptError as error:
            session.rollback()
            print(f"Stopped: {error}")
            return 1
        except Exception:
            session.rollback()
            raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
