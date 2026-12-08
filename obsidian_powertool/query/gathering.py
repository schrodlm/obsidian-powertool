"""Gathering what the vault says about a topic into one answer of a chosen length."""

from collections.abc import Sequence
from dataclasses import dataclass

from obsidian_powertool.query.search import Match, search
from obsidian_powertool.query.sections import Section, sections_of
from obsidian_powertool.query.vault import Vault, VaultNote
from obsidian_powertool.query.words import word_count

# A note this short is gathered whole: choosing a section of it would save little and lose its thread.
_SHORT_NOTE_WORDS = 300
# A note holding less of the topic than this is beside it: of 'raft elections', a note that only says 'elections'.
_LEAST_SHARE_OF_TOPIC = 0.5
# Each match considered costs reading its note again, and beyond this many the budget is long spent.
_MATCHES_CONSIDERED = 50


@dataclass(frozen=True)
class Contribution:
    """What one note contributes: all of its text, or what one section says itself."""
    note: VaultNote
    # None when the contribution is the whole note.
    section: Section | None
    text: str

    @property
    def word_count(self) -> int:
        return word_count(self.text)


@dataclass(frozen=True)
class Gathered:
    contributions: list[Contribution]
    # The notes on the topic whose contribution did not fit, best first.
    left_out: list[VaultNote]


def gather(vault: Vault, notes: list[VaultNote], topic: str, word_budget: int,
           other_wordings: Sequence[str] = ()) -> Gathered:
    """
    The text of the notes among `notes` that say most about the topic, best first, until `word_budget` words are
    gathered. A short note comes whole and so does a note named for the topic, when it fits; a long note contributes
    the section that says most about the topic, without the sections below it, and so does a short note that does
    not fit whole, unless it is the best match or that section is a heading alone. A contribution that does not fit
    is left out and a smaller one further down may still be taken; the best one is always taken, so there is an
    answer when the budget is smaller than it. A note without text contributes nothing. `other_wordings`
    say the topic in other words, as for `search`.
    """
    matches = search(vault, notes, topic, _MATCHES_CONSIDERED, other_wordings).matches
    contributions: list[Contribution] = []
    left_out = []
    remaining = word_budget
    for match in matches:
        if match.share_of_topic < _LEAST_SHARE_OF_TOPIC or match.note.is_placeholder:
            continue
        contribution = _contribution_of(vault, match, remaining, is_best=not contributions)
        if contributions and contribution.word_count > remaining:
            left_out.append(match.note)
            continue
        contributions.append(contribution)
        remaining -= contribution.word_count
    return Gathered(contributions, left_out)


def _contribution_of(vault: Vault, match: Match, remaining: int, is_best: bool) -> Contribution:
    body = vault.body(match.note)
    is_short = match.note.word_count <= _SHORT_NOTE_WORDS
    if match.note.word_count <= remaining and (is_short or match.named_for_topic):
        return Contribution(match.note, None, body)
    # A note found by its name alone has no best section; its opening says what it is about.
    section = match.section or next(iter(sections_of(body)), None)
    if section is None:
        return Contribution(match.note, None, body)
    # The best match is printed whatever its length, so a short one keeps its thread. Further down, a part of a
    # short note is better than none of it, as long as the part says something.
    if is_short and (is_best or _is_a_heading_alone(section)):
        return Contribution(match.note, None, body)
    return Contribution(match.note, section, section.own_text)


def _is_a_heading_alone(section: Section) -> bool:
    return section.heading is not None and len(section.own_text.strip().splitlines()) <= 1
