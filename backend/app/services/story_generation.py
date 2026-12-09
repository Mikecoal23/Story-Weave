import json
import re
from collections.abc import Sequence

import anthropic

from app.core.config import settings
from app.models import PhonicsPattern
from app.schemas.stories import DraftStory

# A live call takes about 2 s (measured 2026-10-23). The SDK default is a 600 s read timeout
# plus 2 hidden retries; the pipeline already retries, so the SDK must not.
_REQUEST_TIMEOUT_SECONDS = 15.0


# Must match the names in the frontend's characterEmoji map (child-ui/ChildApp.tsx).
CHARACTERS = (
    "fish",
    "frog",
    "dragon",
    "rocket",
    "dinosaur",
    "cat",
    "dog",
    "unicorn",
    "robot",
    "bear",
    "bird",
    "bug",
    "ship",
    "default",
)

# Same list as spaceWords in the frontend's ChildApp.tsx.
_SPACE_WORDS = re.compile(
    r"\b(space|spaceship|sky|planets?|rockets?|aliens?|astronauts?)\b", re.IGNORECASE
)


class LLMNotConfiguredError(RuntimeError):
    """ANTHROPIC_API_KEY is not set, so no draft can be requested."""


_SYSTEM_PROMPT = (
    """You write short decodable stories for children in grades 1-3 learning to read.

Rules:
- Use ONLY words from the allowed vocabulary list. Never use a word that is not in that list.
- Spell each word exactly as it is in the list. Do not add -s, -es, -ed or -ing unless that
  exact form is in the list.
- Do not give characters names. Call them by an allowed word, such as "the frog" or "the girl".
- The child's interests are only a hint for the theme. Do not write an interest word unless it
  is in the list.
- Before you answer, check every word of the title and lines against the list and replace any
  word that is not in it.
- The story must be 6-8 lines, one short sentence per line.
- Work in as many of the target phonics patterns as you naturally can.
- Pick the "character" that best fits the story from this list: """
    + ", ".join(CHARACTERS)
    + """.
  If none fit, use "default".
  "ship" means a boat on the sea. For a spaceship or anything in space, use "rocket".
- Respond with ONLY a JSON object, no other text, shaped exactly like:
  {"title": "...", "theme": "...", "character": "...", "lines": ["...", "...", ...]}
"""
)


def _build_user_prompt(
    patterns: Sequence[PhonicsPattern],
    interests: tuple[str, ...],
    vocab_constraints: frozenset[str],
    feedback: str | None = None,
) -> str:
    pattern_lines = "\n".join(
        f"- {pattern.code} ({pattern.label}): e.g. {', '.join(pattern.example_words)}"
        for pattern in patterns
    )
    interests_line = ", ".join(interests) if interests else "no particular theme"
    vocab_line = ", ".join(sorted(vocab_constraints))
    prompt = (
        f"Target phonics patterns:\n{pattern_lines}\n\n"
        f"Child's interests: {interests_line}\n\n"
        f"Allowed vocabulary (use only these words): {vocab_line}"
    )
    if feedback:
        prompt += f"\n\nYour previous attempt was rejected. {feedback}"
    return prompt


def _extract_json_object(raw_text: str) -> str:
    """The JSON object inside a model reply.

    Haiku wraps its JSON in a ```json fence despite the prompt, so take everything from the
    first `{` to the last `}`. A reply with no braces is passed through unchanged and fails
    in `json.loads`, which the pipeline counts as a bad reply.
    """
    start, end = raw_text.find("{"), raw_text.rfind("}")
    if start == -1 or end < start:
        return raw_text
    return raw_text[start : end + 1]


def generate_story_draft(
    patterns: Sequence[PhonicsPattern],
    interests: tuple[str, ...],
    vocab_constraints: frozenset[str],
    feedback: str | None = None,
) -> DraftStory:
    """Ask the LLM for one story draft. Not validated against the vocabulary --
    that's the validator's job (see story_pipeline). `feedback` is why the previous
    draft was rejected, appended to the prompt on a retry."""
    if not settings.anthropic_api_key:
        # Without this the SDK raises a bare TypeError, which looks like a bad reply.
        raise LLMNotConfiguredError("ANTHROPIC_API_KEY is not set in backend/.env")
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=_REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    message = client.messages.create(
        model=settings.anthropic_story_model,
        max_tokens=1024,
        system=_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": _build_user_prompt(patterns, interests, vocab_constraints, feedback),
            }
        ],
    )
    # Every "this reply is not a story" case raises ValueError, which the pipeline counts as
    # a bad reply (one used attempt). A non-text first block has no `.text`.
    raw_text = getattr(message.content[0], "text", None) if message.content else None
    if not isinstance(raw_text, str):
        raise ValueError("The reply has no text block")
    data = json.loads(_extract_json_object(raw_text))
    if not isinstance(data, dict):
        raise ValueError("The reply is not a JSON object")
    lines = data["lines"]
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise ValueError("The reply's lines are not a list of strings")
    # A missing or unknown character isn't worth a retry; just show the default.
    character = data.get("character")
    if character not in CHARACTERS:
        character = "default"
    # The model sometimes picks "ship" (the sea) or nothing for a space story despite the prompt.
    if character in ("ship", "default") and _SPACE_WORDS.search(
        f"{data['theme']} {' '.join(lines)}"
    ):
        character = "rocket"
    return DraftStory(
        title=data["title"],
        theme=data["theme"],
        pattern_codes=tuple(pattern.code for pattern in patterns),
        lines=tuple(lines),
        character=character,
    )
