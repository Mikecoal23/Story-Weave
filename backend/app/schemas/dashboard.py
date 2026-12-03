from pydantic import BaseModel


class PatternProgress(BaseModel):
    label: str
    fill: int  # the engine's confidence as a percent, 0-100


# Mirrors the `Dashboard` type in frontend/src/api/types.ts. Keep the two in step.
class DashboardResponse(BaseModel):
    has_read: bool  # the child has ever had a scored word (any week)
    sessions: int  # reading sessions this week that have at least one scored word
    last_story: str | None  # story of the newest session with a scored word; None until then
    working_on: list[str]  # pattern labels
    strongest: str | None  # None until a pattern is mastered
    patterns: list[PatternProgress]
    try_at_home: list[str]  # practice words
