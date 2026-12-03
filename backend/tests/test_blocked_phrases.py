"""B6: a story must not reach a child with a known unsuitable phrase, even when every word
in it is allowed on its own ("They shut up and went to sleep." passed the word check)."""

from unittest.mock import patch

import pytest

from app.models import PhonicsPattern
from app.schemas.stories import DraftStory
from app.services import story_pipeline
from app.services.story_templates import FALLBACK_TEMPLATES
from app.services.vocabulary_validator import tokenize

# Every word of the fallback templates, plus the words the blocked phrases are made of, so
# a blocked draft passes the word check and only the phrase check can stop it.
ALLOWED = frozenset(
    token
    for template in FALLBACK_TEMPLATES
    for text in (template.title, *template.lines)
    for token in tokenize(text)
) | {"shut", "up", "you", "are", "pig", "trash", "went", "door"}

PATTERNS = [
    PhonicsPattern(
        phonics_pattern_id=1,
        code="digraph_sh",
        label="digraph_sh",
        category="c",
        example_words=["x"],
        sequence_order=10,
    )
]


def draft(*lines: str, title: str = "Ship Wish") -> DraftStory:
    return DraftStory(title=title, theme="a frog", pattern_codes=("digraph_sh",), lines=lines)


CLEAN = draft("A frog sat by a ship.", "The frog had a wish.")
BLOCKED = draft("A frog sat by a ship.", '"Shut up," said the frog.')


def run(drafts: list):
    with patch("app.services.story_pipeline.generate_story_draft", side_effect=drafts) as mock:
        story = story_pipeline.generate_validated_story(PATTERNS, ("frogs",), ALLOWED, 3)
    return story, mock


@pytest.mark.parametrize(
    "story",
    [
        draft("A frog sat by a ship.", "The frog said shut up."),  # in a line
        draft("A frog sat by a ship.", title="Shut Up Frog"),  # in the title
        draft("The frog said shut.", "Up went the ship."),  # across a line break
        draft("A frog sat by a ship.", "SHUT, up!"),  # capitals and punctuation
        draft("A frog sat by a ship.", "You are a pig."),
        draft("A frog sat by a ship.", "You pig!"),
        draft("A frog sat by a ship.", "You are trash."),
    ],
)
def test_a_blocked_phrase_is_found(story: DraftStory) -> None:
    assert story_pipeline.blocked_phrase(story) is not None


@pytest.mark.parametrize(
    "story",
    [
        CLEAN,
        draft("The ship went up.", "The frog shut the door."),
        draft("A pig sat by a ship.", "The frog had a wish."),
    ],
)
def test_normal_sentences_pass(story: DraftStory) -> None:
    assert story_pipeline.blocked_phrase(story) is None


def test_a_blocked_draft_is_retried_and_a_clean_retry_is_used() -> None:
    story, mock = run([BLOCKED, CLEAN])

    assert story.source == "llm"
    assert story.attempts == 2
    assert story.lines == CLEAN.lines
    feedback = mock.call_args_list[1].args[3]
    assert "shut up" in feedback


def test_every_draft_blocked_falls_back_to_a_template() -> None:
    story, _ = run([BLOCKED, BLOCKED, BLOCKED])

    assert story.source == "fallback"
    assert story_pipeline.blocked_phrase(story) is None


def test_no_fallback_template_has_a_blocked_phrase() -> None:
    for template in FALLBACK_TEMPLATES:
        assert story_pipeline.blocked_phrase(template) is None, template.title
