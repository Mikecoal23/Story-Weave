"""A recording with no speech must not be saved or count against mastery.

These go through the real audio route and the real `score_line_audio`, with only the Azure
SDK faked, on a throwaway schema. Skips, loudly, when no local Postgres is running.
"""

import json
import shutil
import sys
import wave
from collections.abc import Generator
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from support import throwaway_schema

from app.core.config import settings
from app.db.session import get_db
from app.main import app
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

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is not installed")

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

LINE = "The blue lamp and black clock had fun."


@pytest.fixture
def db() -> Generator[Session, None, None]:
    with throwaway_schema(
        "no_speech_test", TABLES, not_tested="the no-speech guard on the audio route"
    ) as session:
        yield session


@pytest.fixture(autouse=True)
def fake_azure_settings(monkeypatch) -> None:
    # Fake values only: the SDK itself is faked, so nothing is sent to Azure.
    monkeypatch.setattr(settings, "azure_speech_key", "test-key")
    monkeypatch.setattr(settings, "azure_speech_region", "test-region")


def silent_wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(rate)
        wav_file.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


def use_fake_azure(monkeypatch, reason: str, error_types: list[str] | None = None) -> None:
    """Make the Azure SDK return `reason` ("no-match" or "ok"). For "ok", each word of LINE
    gets the matching Azure error type ("None", "Omission", ...)."""
    sdk = MagicMock()
    sdk.ResultReason = SimpleNamespace(
        NoMatch="no-match", Canceled="canceled", RecognizedSpeech="ok"
    )
    properties = {}
    if error_types is not None:
        words = [
            {"Word": word, "PronunciationAssessment": {"ErrorType": error_type}}
            for word, error_type in zip(LINE.split(), error_types, strict=True)
        ]
        properties = {
            sdk.PropertyId.SpeechServiceResponse_JsonResult: json.dumps(
                {"NBest": [{"Words": words}]}
            )
        }
    sdk.SpeechRecognizer.return_value.recognize_once.return_value = SimpleNamespace(
        reason=reason, properties=properties
    )
    cognitiveservices = SimpleNamespace(speech=sdk)
    monkeypatch.setitem(sys.modules, "azure", SimpleNamespace(cognitiveservices=cognitiveservices))
    monkeypatch.setitem(sys.modules, "azure.cognitiveservices", cognitiveservices)
    monkeypatch.setitem(sys.modules, "azure.cognitiveservices.speech", sdk)


def start_reading(db: Session) -> ReadingSession:
    caregiver = Caregiver(display_name="Test Caregiver")
    db.add(caregiver)
    db.flush()
    child = Child(caregiver_id=caregiver.id, display_name="Test Child", grade_level=1)
    db.add(child)
    db.flush()
    story = Story(child_id=child.id, title="Test", status="validated")
    db.add(story)
    db.flush()
    reading = ReadingSession(child_id=child.id, story_id=story.id)
    db.add_all([StoryLine(story_id=story.id, line_number=1, text=LINE), reading])
    db.flush()
    return reading


def post_line_1(db: Session, reading: ReadingSession):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        return TestClient(app).post(
            f"/sessions/{reading.id}/lines/1/audio",
            files={"audio": ("line.wav", silent_wav(), "audio/wav")},
        )
    finally:
        app.dependency_overrides.pop(get_db, None)


def saved_words(db: Session, reading: ReadingSession) -> int:
    return db.scalar(
        select(func.count())
        .select_from(ReadingAttempt)
        .where(ReadingAttempt.reading_session_id == reading.id)
    )


def mastery_by_code(db: Session, reading: ReadingSession) -> dict[str, tuple[int, int]]:
    rows = db.execute(
        select(PhonicsPattern.code, PhonicsMastery.correct_count, PhonicsMastery.attempts_count)
        .join(PhonicsPattern)
        .where(PhonicsMastery.child_id == reading.child_id)
    )
    return {code: (correct, attempts) for code, correct, attempts in rows}


@needs_ffmpeg
def test_no_speech_saves_nothing_and_leaves_mastery_alone(db: Session, monkeypatch) -> None:
    reading = start_reading(db)
    use_fake_azure(monkeypatch, "no-match")

    response = post_line_1(db, reading)

    assert response.status_code == 200
    assert response.json() == {"status": "no_speech", "result": None}
    assert saved_words(db, reading) == 0
    assert mastery_by_code(db, reading) == {}


@needs_ffmpeg
def test_every_word_omitted_is_treated_as_no_speech(db: Session, monkeypatch) -> None:
    # Very quiet speech can come back as "recognised" with every word omitted.
    reading = start_reading(db)
    use_fake_azure(monkeypatch, "ok", ["Omission"] * len(LINE.split()))

    response = post_line_1(db, reading)

    assert response.status_code == 200
    assert response.json() == {"status": "no_speech", "result": None}
    assert saved_words(db, reading) == 0
    assert mastery_by_code(db, reading) == {}


@needs_ffmpeg
def test_a_partial_read_still_saves_the_skipped_word_as_missed(db: Session, monkeypatch) -> None:
    reading = start_reading(db)
    error_types = ["Omission" if word == "black" else "None" for word in LINE.split()]
    use_fake_azure(monkeypatch, "ok", error_types)

    response = post_line_1(db, reading)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "complete"
    statuses = {word["expected_word"]: word["status"] for word in body["result"]["words"]}
    assert statuses["black"] == "missed"
    assert statuses["blue"] == "mastered"
    assert saved_words(db, reading) == len(LINE.split())
    assert mastery_by_code(db, reading)["blend_bl"] == (1, 2)  # blue right, black missed


@needs_ffmpeg
def test_no_speech_after_a_good_read_keeps_the_good_read(db: Session, monkeypatch) -> None:
    # A silent re-record used to replace the earlier read of the same line.
    reading = start_reading(db)
    use_fake_azure(monkeypatch, "ok", ["None"] * len(LINE.split()))
    assert post_line_1(db, reading).json()["status"] == "complete"
    before = mastery_by_code(db, reading)

    use_fake_azure(monkeypatch, "no-match")
    response = post_line_1(db, reading)

    assert response.json() == {"status": "no_speech", "result": None}
    assert saved_words(db, reading) == len(LINE.split())
    assert mastery_by_code(db, reading) == before
