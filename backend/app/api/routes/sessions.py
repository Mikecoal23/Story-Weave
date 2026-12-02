import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import ReadingSession, Story, StoryLine
from app.schemas.sessions import LineAudioResponse, StartSessionRequest, StartSessionResponse
from app.services.scoring import (
    AudioAssessmentNotConfiguredError,
    NoSpeechHeardError,
    process_line_score,
    score_line_audio,
)

router = APIRouter()
logger = logging.getLogger(__name__)
MAX_AUDIO_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post("/sessions", response_model=StartSessionResponse, status_code=201)
def start_session(body: StartSessionRequest, db: Session = Depends(get_db)) -> StartSessionResponse:
    story = db.get(Story, body.story_id)
    if story is None or story.child_id != body.child_id:
        raise HTTPException(status_code=404, detail="Story not found for this child")
    reading_session = ReadingSession(child_id=body.child_id, story_id=body.story_id)
    db.add(reading_session)
    db.commit()
    return StartSessionResponse(id=reading_session.id)


@router.post(
    "/sessions/{session_id}/lines/{line_number}/audio",
    response_model=LineAudioResponse,
)
def upload_line_audio(
    session_id: UUID,
    line_number: int = Path(ge=1),
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> LineAudioResponse:
    reading_session = db.get(ReadingSession, session_id)
    if reading_session is None:
        raise HTTPException(status_code=404, detail="Reading session not found")
    if reading_session.status != "in_progress":
        raise HTTPException(status_code=409, detail="Reading session is not in progress")

    story_line = db.scalar(
        select(StoryLine).where(
            StoryLine.story_id == reading_session.story_id,
            StoryLine.line_number == line_number,
        )
    )
    if story_line is None:
        raise HTTPException(status_code=404, detail="Story line not found")

    audio_bytes = audio.file.read(MAX_AUDIO_UPLOAD_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Audio upload exceeds the 10 MB limit")

    try:
        score_result = score_line_audio(audio_bytes, story_line.text)
    except NoSpeechHeardError:
        # Nothing is saved, and an earlier read of this line stays as it was
        return LineAudioResponse(status="no_speech")
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except TimeoutError as error:
        raise HTTPException(status_code=504, detail="Audio assessment timed out") from error
    except AudioAssessmentNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except RuntimeError as error:
        logger.exception("Audio assessment failed; returning 502")
        raise HTTPException(status_code=502, detail="Azure Speech assessment failed") from error

    # process_line_score saves the score and returns it with each wrong word labelled
    # (articulation or unclassified), so send back that result, not Azure's plain one
    score_result = process_line_score(db, session_id, story_line.id, score_result)
    db.commit()
    return LineAudioResponse(status="complete", result=score_result)
