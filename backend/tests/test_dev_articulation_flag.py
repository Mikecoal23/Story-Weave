"""scripts.dev_articulation_flag: only Test Reader, only its own rows, local databases only.

Real (throwaway) schema, local Postgres only; skips, loudly, when none is running.
"""

from collections.abc import Generator

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from support import throwaway_schema

from app.core.config import settings
from app.models import (
    ArticulationFlag,
    Caregiver,
    Child,
    PhonicsPattern,
    VocabularyWord,
    VocabularyWordPattern,
)
from scripts.dev_articulation_flag import (
    FLAG_NOTE,
    TEST_READER_ID,
    FlagScriptError,
    add_flag,
    counts,
    main,
    remove_flag,
)

TABLES = [
    Caregiver.__table__,
    Child.__table__,
    PhonicsPattern.__table__,
    VocabularyWord.__table__,
    VocabularyWordPattern.__table__,
    ArticulationFlag.__table__,
]


@pytest.fixture
def db() -> Generator[Session, None, None]:
    with throwaway_schema(
        "dev_articulation_flag_test", TABLES, not_tested="scripts.dev_articulation_flag"
    ) as session:
        caregiver = Caregiver(display_name="Test Caregiver")
        session.add(caregiver)
        session.flush()
        session.add(
            Child(
                id=TEST_READER_ID,
                caregiver_id=caregiver.id,
                display_name="Test Reader",
                grade_level=1,
            )
        )
        session.flush()
        yield session


def pattern_id(db: Session, code: str) -> int:
    return db.scalar(select(PhonicsPattern.phonics_pattern_id).where(PhonicsPattern.code == code))


def other_child(db: Session) -> Child:
    caregiver = db.scalar(select(Caregiver))
    child = Child(caregiver_id=caregiver.id, display_name="Someone Else", grade_level=1)
    db.add(child)
    db.flush()
    return child


def test_add_creates_one_marked_flag_for_test_reader(db: Session) -> None:
    add_flag(db, "digraph_sh")

    flags = db.scalars(select(ArticulationFlag)).all()
    assert len(flags) == 1
    assert flags[0].child_id == TEST_READER_ID
    assert flags[0].phonics_pattern_id == pattern_id(db, "digraph_sh")
    assert flags[0].phoneme is None
    assert flags[0].note == FLAG_NOTE
    assert counts(db) == (1, 1)


def test_add_refuses_a_pattern_that_already_has_a_flag(db: Session) -> None:
    db.add(
        ArticulationFlag(
            child_id=TEST_READER_ID,
            phonics_pattern_id=pattern_id(db, "digraph_sh"),
            note="made by hand",
        )
    )
    db.flush()

    with pytest.raises(FlagScriptError, match="already has a flag"):
        add_flag(db, "digraph_sh")

    assert counts(db) == (1, 1)


def test_remove_deletes_only_the_row_this_script_added(db: Session) -> None:
    sh = pattern_id(db, "digraph_sh")
    ch = pattern_id(db, "digraph_ch")
    someone_else = other_child(db)
    db.add_all(
        [
            ArticulationFlag(child_id=TEST_READER_ID, phonics_pattern_id=ch, note="made by hand"),
            ArticulationFlag(child_id=someone_else.id, phonics_pattern_id=sh, note=FLAG_NOTE),
        ]
    )
    db.flush()
    add_flag(db, "digraph_sh")
    assert counts(db) == (2, 3)

    remove_flag(db, "digraph_sh")

    assert counts(db) == (1, 2)
    left = {
        (f.child_id, f.phonics_pattern_id, f.note) for f in db.scalars(select(ArticulationFlag))
    }
    assert left == {
        (TEST_READER_ID, ch, "made by hand"),  # another pattern, made by hand: untouched
        (someone_else.id, sh, FLAG_NOTE),  # same pattern and note, other child: untouched
    }


def test_remove_does_not_delete_a_flag_the_script_did_not_add(db: Session) -> None:
    db.add(
        ArticulationFlag(
            child_id=TEST_READER_ID,
            phonics_pattern_id=pattern_id(db, "digraph_sh"),
            note="made by hand",
        )
    )
    db.flush()

    with pytest.raises(FlagScriptError, match="nothing removed"):
        remove_flag(db, "digraph_sh")

    assert counts(db) == (1, 1)


def test_an_unknown_pattern_is_refused_and_lists_the_real_ones(db: Session) -> None:
    with pytest.raises(FlagScriptError, match="digraph_sh"):
        add_flag(db, "not_a_pattern")

    assert counts(db) == (0, 0)


def test_a_child_with_the_right_id_but_another_name_is_refused(db: Session) -> None:
    db.get(Child, TEST_READER_ID).display_name = "Someone Else"
    db.flush()

    with pytest.raises(FlagScriptError, match="No child called"):
        add_flag(db, "digraph_sh")

    assert counts(db) == (0, 0)


def test_a_missing_test_reader_is_refused(db: Session) -> None:
    db.delete(db.get(Child, TEST_READER_ID))
    db.flush()

    with pytest.raises(FlagScriptError, match="No child called"):
        add_flag(db, "digraph_sh")


def test_main_refuses_a_remote_database_and_never_opens_a_session(monkeypatch, capsys) -> None:
    import app.db.session as session_module

    monkeypatch.setattr(
        settings, "database_url", "postgresql+psycopg://user:pw@ep-example.neon.tech/neondb"
    )
    monkeypatch.setattr(
        session_module, "SessionLocal", lambda: pytest.fail("must not touch the database")
    )

    assert main(["add", "--pattern", "digraph_sh"]) == 2
    assert "Refusing" in capsys.readouterr().out


def test_main_has_no_way_to_allow_a_remote_database() -> None:
    with pytest.raises(SystemExit):
        main(["add", "--pattern", "digraph_sh", "--allow-remote"])


def test_add_and_remove_need_a_pattern() -> None:
    with pytest.raises(SystemExit):
        main(["add"])
