from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.scoring import ScoreResult


class StartSessionRequest(BaseModel):
    child_id: UUID
    story_id: UUID


class StartSessionResponse(BaseModel):
    id: UUID


class LineAudioResponse(BaseModel):
    """Response from POST /sessions/{session_id}/lines/{line_number}/audio.

    `status` is present from day one so a future {"status": "pending", "job_id": ...}
    variant is an additive change, not a breaking one (see planning.md, 2026-09-30).
    `result` contains the per-word scores returned by the scoring service.
    `"no_speech"` means Azure heard nothing: `result` is None and nothing was saved.
    """

    status: Literal["complete", "no_speech"]
    result: ScoreResult | None = None
