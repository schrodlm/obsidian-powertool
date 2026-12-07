"""Finding the notes relevant to a topic: by its words in a note's name, tags, headings and text."""

from dataclasses import dataclass

from obsidian_powertool.query.vault import Vault, VaultNote
from obsidian_powertool.query.words import share, words_of

# What one searched word is worth where it is found: a note named for a topic says more than one that mentions it.
_NAME_WORTH = 12
_TAG_WORTH = 6
_HEADING_WORTH = 5
_TEXT_WORTH = 1
# Beyond this many mentions a note says nothing more about being relevant.
_TEXT_MENTIONS_COUNTED = 4
# The whole name being the whole search is worth more than its words being found apart.
_WHOLE_NAME_WORTH = 15
_LONGEST_EXCERPT = 160
# How many notes linked with the shown matches are listed below them.
_NEIGHBOUR_LIMIT = 5


@dataclass(frozen=True)
class Match:
    """A note the search found, and why."""
    note: VaultNote
    score: float
    # The searched words found anywhere in the note.
    found: tuple[str, ...]
    # Where they were found, in the order a reader should trust them: 'name', 'alias', 'tag', 'heading', 'text'.
    found_in: tuple[str, ...]
    # The first line of the note's text that holds a searched word, or None when only its name or tags do.
    excerpt: str | None


@dataclass(frozen=True)
class Neighbour:
    """A note that is not among the matches shown, linked to or from some of them."""
    note: VaultNote
    matches: tuple[VaultNote, ...]


@dataclass(frozen=True)
class SearchResult:
    matches: list[Match]
    # How many notes matched before the limit cut the list.
    total: int
    neighbours: list[Neighbour]


def search(vault: Vault, notes: list[VaultNote], topic: str, limit: int) -> SearchResult:
    """
    The notes among `notes` that hold the topic's words, best first, and the notes linked with the best of them,
    which may lie anywhere in the vault.

    A word counts for more in a note's name than in its tags, there for more than in a heading, and least in the
    text; a note holding only some of the words keeps that share of its score. Each note's text is read from disk
    once and kept no longer than it takes to score it.
    """
    wanted = tuple(dict.fromkeys(words_of(topic)))
    matches = []
    for note in notes:
        match = _match(note, wanted, vault.body(note))
        if match is not None:
            matches.append(match)
    # The sort keeps notes with the same score in the vault's order.
    matches.sort(key=lambda match: -match.score)
    shown = matches[:limit]
    return SearchResult(shown, len(matches), _neighbours(vault, shown))


def _match(note: VaultNote, wanted: tuple[str, ...], body: str) -> Match | None:
    places = {
        'name': (words_of(note.name), _NAME_WORTH),
        'alias': ([word for alias in note.aliases for word in words_of(alias)], _NAME_WORTH),
        'tag': ([word for tag in note.tags for word in words_of(tag)], _TAG_WORTH),
        'heading': ([word for heading in note.headings for word in words_of(heading)], _HEADING_WORTH),
    }
    text_words = words_of(body)

    score = 0.0
    found = []
    found_in = []
    for word in wanted:
        word_score = 0.0
        for place, (words, worth) in places.items():
            best = max((share(word, candidate) for candidate in words), default=0.0)
            if best:
                word_score += worth * best
                found_in.append(place)
        mentions = sum(share(word, candidate) for candidate in text_words)
        if mentions:
            word_score += _TEXT_WORTH * min(mentions, _TEXT_MENTIONS_COUNTED)
            found_in.append('text')
        if word_score:
            found.append(word)
            score += word_score
    if not found:
        return None
    if wanted == tuple(words_of(note.name)):
        score += _WHOLE_NAME_WORTH
    order = [*places, 'text']
    return Match(
        note=note,
        score=score * len(found) / len(wanted),
        found=tuple(found),
        found_in=tuple(place for place in order if place in found_in),
        excerpt=_excerpt(body, wanted),
    )


def _excerpt(body: str, wanted: tuple[str, ...]) -> str | None:
    """The first line of the text holding a searched word, on one line and cut to a readable length."""
    for line in body.splitlines():
        if any(share(word, candidate) for candidate in words_of(line) for word in wanted):
            excerpt = ' '.join(line.split())
            if len(excerpt) > _LONGEST_EXCERPT:
                return excerpt[:_LONGEST_EXCERPT - 3].rstrip() + '...'
            return excerpt
    return None


def _neighbours(vault: Vault, shown: list[Match]) -> list[Neighbour]:
    """The notes linked with most of the shown matches, without those matches themselves."""
    shown_paths = {match.note.path for match in shown}
    linked: dict = {}
    for match in shown:
        for neighbour in (*vault.links_of(match.note).notes, *vault.linking_to(match.note)):
            if neighbour.path in shown_paths:
                continue
            _, matches = linked.setdefault(neighbour.path, (neighbour, {}))
            matches.setdefault(match.note.path, match.note)
    neighbours = [Neighbour(note, tuple(matches.values())) for note, matches in linked.values()]
    neighbours.sort(key=lambda neighbour: (-len(neighbour.matches), str(neighbour.note.path).lower()))
    return neighbours[:_NEIGHBOUR_LIMIT]
