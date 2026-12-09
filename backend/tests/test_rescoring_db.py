"""Reading the same line again in the same reading session: the latest read replaces the first.

The mic stays on after a line is scored, so a child can record a line several times. Without
this rule every upload adds to `phonics_mastery`. Real (throwaway) schema, local Postgres only;
skips, loudly, when none is running.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from support import throwaway_schema

from app.models import (
    ArticulationFlag,
    Caregiver,
    Child,
    PhonicsMastery,
    PhonicsPattern,
    ReadingAttempt,
    ReadingSession,
    Story,
    StoryLine,
    StoryPattern,
    VocabularyWord,
    VocabularyWordPattern,
)
from app.schemas.scoring import ScoreResult, WordScore
from app.services.dashboard import build_dashboard
from app.services.scoring import process_line_score

TABLES = [
    Caregiver.__table__,
    Child.__table__,
    PhonicsPattern.__table__,
    PhonicsMastery.__table__,
    VocabularyWord.__table__,
    VocabularyWordPattern.__table__,
    Story.__table__,
    StoryPattern.__table__,
    StoryLine.__table__,
    ReadingSession.__table__,
    ReadingAttempt.__table__,
    ArticulationFlag.__table__,
]

# blend_bl twice (blue, black), blend_cl once (clock), final_blend_mp once (lamp); "The",
# "and" and "had" are sight words and "fun" has no pattern.
LINE = "The blue lamp and black clock had fun."


@pytest.fixture
def db() -> Generator[Session, None, None]:
    with throwaway_schema(
        "rescoring_test", TABLES, not_tested="re-reading a line in one session"
    ) as session:
        yield session


def start_reading(db: Session, *line_texts: str) -> tuple[ReadingSession, list[StoryLine]]:
    caregiver = Caregiver(display_name="Test Caregiver")
    db.add(caregiver)
    db.flush()
    child = Child(caregiver_id=caregiver.id, display_name="Test Child", grade_level=1)
    db.add(child)
    db.flush()
    story = Story(child_id=child.id, title="Test", status="validated")
    db.add(story)
    db.flush()
    lines = [
        StoryLine(story_id=story.id, line_number=number, text=text)
        for number, text in enumerate(line_texts, start=1)
    ]
    reading = ReadingSession(child_id=child.id, story_id=story.id)
    db.add_all([*lines, reading])
    db.flush()
    return reading, lines


def score(words: str, status: str) -> ScoreResult:
    return ScoreResult(words=[WordScore(expected_word=w, status=status) for w in words.split()])


def mastery_by_code(db: Session, reading: ReadingSession) -> dict[str, tuple[int, int, float]]:
    rows = db.execute(
        select(
            PhonicsPattern.code,
            PhonicsMastery.correct_count,
            PhonicsMastery.attempts_count,
            PhonicsMastery.mastery_score,
        )
        .join(PhonicsPattern)
        .where(PhonicsMastery.child_id == reading.child_id)
    )
    return {code: (correct, attempts, float(ratio)) for code, correct, attempts, ratio in rows}


def attempt_count(db: Session, reading: ReadingSession) -> int:
    return db.scalar(
        select(func.count())
        .select_from(ReadingAttempt)
        .where(ReadingAttempt.reading_session_id == reading.id)
    )


def test_reading_a_line_again_in_the_same_session_replaces_the_first_read(db: Session) -> None:
    reading, (line,) = start_reading(db, LINE)

    for _ in range(5):  # one line recorded five times
        process_line_score(db, reading.id, line.id, score(LINE, "mastered"))

    assert mastery_by_code(db, reading)["blend_bl"] == (2, 2, 1.0)  # one read, not five
    assert mastery_by_code(db, reading)["blend_cl"] == (1, 1, 1.0)
    assert attempt_count(db, reading) == len(LINE.split())  # one read's attempts, not five


def test_a_worse_second_read_replaces_a_better_first_read(db: Session) -> None:
    reading, (line,) = start_reading(db, LINE)

    process_line_score(db, reading.id, line.id, score(LINE, "mastered"))
    process_line_score(db, reading.id, line.id, score(LINE, "missed"))

    assert mastery_by_code(db, reading)["blend_bl"] == (0, 2, 0.0)


def test_a_good_second_read_replaces_a_failed_first_take(db: Session) -> None:
    # A silent first take is scored as all "missed" (Azure NoMatch); the retry is the real read.
    reading, (line,) = start_reading(db, LINE)

    process_line_score(db, reading.id, line.id, score(LINE, "missed"))
    process_line_score(db, reading.id, line.id, score(LINE, "mastered"))

    assert mastery_by_code(db, reading)["blend_bl"] == (2, 2, 1.0)


def test_taking_back_a_mastered_read_takes_back_its_correct_counts(db: Session) -> None:
    # Line 1 keeps the pattern's attempts above 0, so the correct count has to be taken back
    # for real.
    reading, (first, second) = start_reading(db, "The blue lamp.", "The blue lamp.")

    process_line_score(db, reading.id, first.id, score("The blue lamp.", "missed"))
    process_line_score(db, reading.id, second.id, score("The blue lamp.", "mastered"))
    assert mastery_by_code(db, reading)["blend_bl"] == (1, 2, 0.5)

    process_line_score(db, reading.id, second.id, score("The blue lamp.", "missed"))

    assert mastery_by_code(db, reading)["blend_bl"] == (0, 2, 0.0)


def test_a_different_line_in_the_same_session_is_not_replaced(db: Session) -> None:
    reading, (first, second) = start_reading(db, LINE, "The blue lamp.")

    process_line_score(db, reading.id, first.id, score(LINE, "mastered"))
    process_line_score(db, reading.id, second.id, score("The blue lamp.", "mastered"))

    assert mastery_by_code(db, reading)["blend_bl"] == (3, 3, 1.0)


def test_a_row_that_falls_back_to_zero_attempts_keeps_the_table_constraints(db: Session) -> None:
    # The second read has no SH word at all, so SH goes 1 -> 0 attempts: score 0, no
    # division by zero, and correct <= attempts still holds.
    reading, (line,) = start_reading(db, "ship")

    process_line_score(db, reading.id, line.id, score("ship", "mastered"))
    process_line_score(db, reading.id, line.id, score("the", "mastered"))  # a sight word

    assert mastery_by_code(db, reading)["digraph_sh"] == (0, 0, 0.0)
    assert attempt_count(db, reading) == 1  # only the sight-word attempt remains


def test_a_pattern_link_added_after_the_first_read_cannot_push_counts_below_zero(
    db: Session,
) -> None:
    # "ship" was read when it had only SH. Then it gets a CH link too (a re-seed). Taking
    # the first read back must not decrement a CH row that never counted it.
    reading, (line,) = start_reading(db, "ship")
    process_line_score(db, reading.id, line.id, score("ship", "missed"))
    ship_id = db.scalar(
        select(VocabularyWord.vocabulary_word_id).where(VocabularyWord.word == "ship")
    )
    ch_id = db.scalar(
        select(PhonicsPattern.phonics_pattern_id).where(PhonicsPattern.code == "digraph_ch")
    )
    db.add(VocabularyWordPattern(vocabulary_word_id=ship_id, phonics_pattern_id=ch_id))
    db.add(
        PhonicsMastery(
            child_id=reading.child_id,
            phonics_pattern_id=ch_id,
            mastery_score=0,
            attempts_count=0,
            correct_count=0,
        )
    )
    db.flush()

    process_line_score(db, reading.id, line.id, score("ship", "mastered"))  # no CheckViolation

    counts = mastery_by_code(db, reading)
    assert counts["digraph_sh"] == (1, 1, 1.0)
    assert counts["digraph_ch"] == (1, 1, 1.0)  # clamped at 0, then the new read counted


def test_a_word_missed_and_then_read_right_is_no_longer_a_practice_word(db: Session) -> None:
    reading, (line,) = start_reading(db, "clock")

    process_line_score(db, reading.id, line.id, score("clock", "missed"))
    assert "clock" in build_dashboard(db, reading.child_id).try_at_home

    process_line_score(db, reading.id, line.id, score("clock", "mastered"))
    assert "clock" not in build_dashboard(db, reading.child_id).try_at_home


# --- Articulation flags and re-recording -------------------------------------------------
# A flag says "this child can't say this pattern yet", so a wrong read of a flagged pattern is
# saved (and labelled `articulation`) but not counted. Taking an earlier read back must undo
# exactly what that read counted. In these tests every row gets the same database time (one
# transaction), so a flag made "later" is given an explicit `created_at`.

LATER = datetime.now(UTC) + timedelta(hours=1)


def flag_pattern(
    db: Session, reading: ReadingSession, code: str, created_at: datetime | None = None
) -> ArticulationFlag:
    pattern_id = db.scalar(
        select(PhonicsPattern.phonics_pattern_id).where(PhonicsPattern.code == code)
    )
    extra = {} if created_at is None else {"created_at": created_at}
    flag = ArticulationFlag(
        child_id=reading.child_id, phonics_pattern_id=pattern_id, note="test flag", **extra
    )
    db.add(flag)
    db.flush()
    return flag


def add_mastery(
    db: Session,
    reading: ReadingSession,
    code: str,
    correct: int,
    attempts: int,
    last_practised_at: datetime | None = None,
) -> PhonicsMastery:
    """A mastery row from an earlier day, so a wrong take-back shows as a changed count."""
    pattern_id = db.scalar(
        select(PhonicsPattern.phonics_pattern_id).where(PhonicsPattern.code == code)
    )
    row = PhonicsMastery(
        child_id=reading.child_id,
        phonics_pattern_id=pattern_id,
        mastery_score=correct / attempts,
        attempts_count=attempts,
        correct_count=correct,
        last_practised_at=last_practised_at,
    )
    db.add(row)
    db.flush()
    return row


def test_a_flagged_miss_is_not_counted_and_is_labelled_articulation(db: Session) -> None:
    reading, (line,) = start_reading(db, "ship")
    flag_pattern(db, reading, "digraph_sh")

    result = process_line_score(db, reading.id, line.id, score("ship", "missed"))

    assert mastery_by_code(db, reading) == {}  # nothing counted, and no empty row made
    assert result.words[0].error_classification == "articulation"
    assert attempt_count(db, reading) == 1  # the read itself is still saved


def test_re_recording_a_flagged_miss_does_not_take_back_a_count_it_never_added(
    db: Session,
) -> None:
    reading, (line,) = start_reading(db, "ship")
    flag_pattern(db, reading, "digraph_sh")
    add_mastery(db, reading, "digraph_sh", correct=1, attempts=1)  # read on an earlier day

    process_line_score(db, reading.id, line.id, score("ship", "missed"))
    process_line_score(db, reading.id, line.id, score("ship", "missed"))

    assert mastery_by_code(db, reading)["digraph_sh"] == (1, 1, 1.0)  # still the earlier day's


def test_a_flag_added_between_recordings_takes_back_the_count_the_first_read_added(
    db: Session,
) -> None:
    reading, (line,) = start_reading(db, "ship")
    process_line_score(db, reading.id, line.id, score("ship", "missed"))  # no flag yet: counted
    assert mastery_by_code(db, reading)["digraph_sh"] == (0, 1, 0.0)
    flag_pattern(db, reading, "digraph_sh", created_at=LATER)

    result = process_line_score(db, reading.id, line.id, score("ship", "missed"))

    # The first read's count is taken back, and the flagged re-read adds nothing.
    assert mastery_by_code(db, reading) == {"digraph_sh": (0, 0, 0.0)}
    assert result.words[0].error_classification == "articulation"


def test_a_flagged_word_with_two_patterns_still_counts_its_other_pattern(db: Session) -> None:
    # "shake" is digraph_sh and silent_e_a; only digraph_sh is flagged.
    reading, (line,) = start_reading(db, "shake")
    flag_pattern(db, reading, "digraph_sh")

    result = process_line_score(db, reading.id, line.id, score("shake", "missed"))
    assert mastery_by_code(db, reading) == {"silent_e_a": (0, 1, 0.0)}
    assert result.words[0].error_classification == "articulation"

    # Re-recorded correctly: the flagged pattern was never counted, so only silent_e_a is
    # taken back; then a correct read counts for both, flagged pattern included.
    correct = process_line_score(db, reading.id, line.id, score("shake", "mastered"))
    assert mastery_by_code(db, reading) == {
        "digraph_sh": (1, 1, 1.0),
        "silent_e_a": (1, 1, 1.0),
    }
    assert correct.words[0].error_classification is None


def test_a_flag_added_after_a_flagged_read_does_not_hide_a_count_that_was_added(
    db: Session,
) -> None:
    reading, (line,) = start_reading(db, "shake")
    flag_pattern(db, reading, "digraph_sh")
    process_line_score(db, reading.id, line.id, score("shake", "missed"))  # counts silent_e_a
    flag_pattern(db, reading, "silent_e_a", created_at=LATER)  # flagged only after that read

    process_line_score(db, reading.id, line.id, score("shake", "missed"))

    # silent_e_a's count from the first read is taken back (it was flagged too late to be
    # skipped), and the second read skips both patterns. digraph_sh never got a row.
    assert mastery_by_code(db, reading) == {"silent_e_a": (0, 0, 0.0)}


def test_a_skipped_pattern_keeps_its_old_last_practised_time(db: Session) -> None:
    reading, (line,) = start_reading(db, "ship")
    flag_pattern(db, reading, "digraph_sh")
    earlier = datetime(2026, 1, 1, tzinfo=UTC)
    row = add_mastery(db, reading, "digraph_sh", 1, 1, last_practised_at=earlier)

    process_line_score(db, reading.id, line.id, score("ship", "missed"))

    assert row.last_practised_at == earlier  # "last time a word of this pattern was counted"


def test_known_limit_a_flag_removed_between_recordings_takes_back_one_count_too_many(
    db: Session,
) -> None:
    # Pins a known limitation, not a wanted result. The first read was skipped because of
    # the flag. Once the flag row is deleted, nothing says which pattern it skipped, so the
    # re-record takes back one count that was never added. The right answer would be (1, 2);
    # this gives (0, 1). Nothing in the app deletes flags (only a manual edit can).
    reading, (line,) = start_reading(db, "ship")
    flag = flag_pattern(db, reading, "digraph_sh")
    add_mastery(db, reading, "digraph_sh", correct=1, attempts=1)
    process_line_score(db, reading.id, line.id, score("ship", "missed"))
    db.delete(flag)
    db.flush()

    process_line_score(db, reading.id, line.id, score("ship", "missed"))

    assert mastery_by_code(db, reading)["digraph_sh"] == (0, 1, 0.0)


def test_the_database_rejects_an_unknown_error_classification(db: Session) -> None:
    reading, (line,) = start_reading(db, "ship")

    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(
            ReadingAttempt(
                reading_session_id=reading.id,
                story_line_id=line.id,
                word_index=1,
                expected_word="ship",
                result_status="shaky",
                error_classification="bogus",
            )
        )
        db.flush()
