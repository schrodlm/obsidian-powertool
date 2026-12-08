"""Finding the notes relevant to a topic: by its words in a note's name, tags, headings and text."""

import dataclasses
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from obsidian_powertool.query.sections import Section, sections_of
from obsidian_powertool.query.vault import Vault, VaultNote
from obsidian_powertool.query.words import share, topic_words, words_of

# What one searched word is worth where it is found: a note named for a topic says more than one that mentions it.
_PLACE_WORTH = {'name': 12, 'alias': 12, 'tag': 6, 'heading': 5}
_TEXT_WORTH = 1
# Beyond this many mentions a note says nothing more about being relevant.
_TEXT_MENTIONS_COUNTED = 4
# A note whose whole name lies within the topic is about it, which is worth more than its words being found apart.
_WHOLE_NAME_WORTH = 15
# How rare a word is among the notes is the logarithm search engines use for it, with their smoothing of one half.
# Its square is what the word weighs: with the plain logarithm the several common words of a question typed whole
# still outweigh its one telling word.
_RARITY_SMOOTHING = 0.5
_RARITY_POWER = 2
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
    # How much of the topic those words are, from 0 to 1, a rare word being more of it than a common one.
    share_of_topic: float
    # Where they were found, in the order a reader should trust them: 'name', 'alias', 'tag', 'heading', 'text'.
    found_in: tuple[str, ...]
    # Whether every word of the note's name is among the searched words: the note is about the topic as a whole.
    named_for_topic: bool
    # The section whose own text says most about the searched words; None when only the note's name or tags hold
    # them. Its heading is None for text above the first heading. Known only for the matches a search shows.
    section: Section | None = None
    # The first line of that section, below its heading, that holds a searched word.
    excerpt: str | None = None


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


def search(vault: Vault, notes: list[VaultNote], topic: str, limit: int, other_wordings: Sequence[str] = ()) -> SearchResult:
    """
    The notes among `notes` that hold the topic's words, best first, and the notes linked with the best of them,
    which may lie anywhere in the vault.

    A word counts for more in a note's name than in its tags, there for more than in a heading, and least in the
    text. A word few of the notes hold counts for more than one most of them hold, so in 'reset by the watchdog' the
    last word decides; a note holding only some of the words keeps the share of its score those words carry.

    `other_wordings` say the topic in other words or in another language. Each wording is searched for on its own
    and a note is matched by the one it holds most of, so a note in Czech found by 'volba koordinatora' is not held
    to the words of 'leader election' as well.
    """
    read = [_NoteWords.of(note, vault.body(note)) for note in notes]
    vocabulary = set()
    for words in read:
        for place in words.places:
            vocabulary.update(place)
    wordings = dict.fromkeys(topic_words(wording) for wording in (topic, *other_wordings))
    searched_per_wording = [_searched_words(wanted, read, vocabulary) for wanted in wordings]
    found = [best for best in (_best_match(words, searched_per_wording) for words in read) if best is not None]
    # The sort keeps notes with the same score in the vault's order.
    found.sort(key=lambda best: -best.match.score)
    shown = [_with_section(best.match, vault.body(best.match.note), best.searched) for best in found[:limit]]
    return SearchResult(shown, len(found), _neighbours(vault, shown))


@dataclass(frozen=True)
class _NoteWords:
    """How often each word stands in each place of one note, counted once for the whole search."""
    note: VaultNote
    name: Counter
    alias: Counter
    tag: Counter
    heading: Counter
    text: Counter

    @classmethod
    def of(cls, note: VaultNote, body: str) -> "_NoteWords":
        return cls(
            note=note,
            name=Counter(words_of(note.name)),
            alias=Counter(word for alias in note.aliases for word in words_of(alias)),
            tag=Counter(word for tag in note.tags for word in words_of(tag)),
            heading=Counter(word for heading in note.headings for word in words_of(heading)),
            text=Counter(words_of(body)),
        )

    @property
    def places(self) -> tuple[Counter, ...]:
        return (self.name, self.alias, self.tag, self.heading, self.text)


@dataclass(frozen=True)
class _SearchedWord:
    """One word of the topic, compared once with every word the searched notes hold."""
    word: str
    # How much the word tells notes apart: a word in one note of a hundred weighs many times what a word in every
    # other note does.
    weight: float
    # The words of the notes that match it, each with how much of a match it is.
    shares: dict[str, float]

    def best_share(self, words: Counter) -> float:
        """The best match any of the words is."""
        return max((self.shares[word] for word in self.shares.keys() & words.keys()), default=0.0)

    def mentions(self, words: Counter) -> float:
        """How often the word is mentioned, a word that only starts with it counting for less than one mention."""
        mentions = sum(self.shares[word] * words[word] for word in self.shares.keys() & words.keys())
        return min(mentions, _TEXT_MENTIONS_COUNTED)


def _searched_words(wanted: tuple[str, ...], read: list[_NoteWords], vocabulary: set[str]) -> list[_SearchedWord]:
    """The words of one wording, compared with `vocabulary`, every word the read notes hold."""
    searched = []
    for word in wanted:
        shares = {}
        for candidate in vocabulary:
            candidate_share = share(word, candidate)
            if candidate_share:
                shares[candidate] = candidate_share
        holding = sum(1 for words in read if any(shares.keys() & place.keys() for place in words.places))
        rarity = math.log(1 + (len(read) - holding + _RARITY_SMOOTHING) / (holding + _RARITY_SMOOTHING))
        searched.append(_SearchedWord(word=word, weight=rarity ** _RARITY_POWER, shares=shares))
    return searched


@dataclass(frozen=True)
class _Found:
    """A note's match with one wording, and the words of that wording."""
    match: Match
    searched: list[_SearchedWord]

    @property
    def rank(self) -> tuple[float, float]:
        # A wording the note holds whole says more than a higher score for half of another, which a gathering
        # would then leave out as beside the topic.
        return (self.match.share_of_topic, self.match.score)


def _best_match(words: _NoteWords, searched_per_wording: list[list[_SearchedWord]]) -> _Found | None:
    """The note's match with the wording it holds most of; of two it holds alike, the one it scores more with."""
    best = None
    for searched in searched_per_wording:
        match = _match(words, searched)
        if match is None:
            continue
        found = _Found(match, searched)
        if best is None or found.rank > best.rank:
            best = found
    return best


def _match(words: _NoteWords, searched: list[_SearchedWord]) -> Match | None:
    score = 0.0
    found = []
    found_in = set()
    for wanted in searched:
        word_score = 0.0
        for place, worth in _PLACE_WORTH.items():
            best = wanted.best_share(getattr(words, place))
            if best:
                word_score += worth * best
                found_in.add(place)
        mentions = wanted.mentions(words.text)
        if mentions:
            word_score += _TEXT_WORTH * mentions
            found_in.add('text')
        if word_score:
            found.append(wanted)
            score += word_score * wanted.weight
    if not found:
        return None
    weights = {wanted.word: wanted.weight for wanted in searched}
    named_for_topic = bool(words.name) and all(word in weights for word in words.name)
    if named_for_topic:
        score += _WHOLE_NAME_WORTH * sum(weights[word] for word in words.name)
    share_of_topic = sum(wanted.weight for wanted in found) / (sum(weights.values()) or 1.0)
    return Match(
        note=words.note,
        score=score * share_of_topic,
        found=tuple(wanted.word for wanted in found),
        share_of_topic=share_of_topic,
        found_in=tuple(place for place in (*_PLACE_WORTH, 'text') if place in found_in),
        named_for_topic=named_for_topic,
    )


def _with_section(match: Match, body: str, searched: list[_SearchedWord]) -> Match:
    """The match with the section whose own text mentions the searched words most, the rarer words counting for more."""
    best = None
    best_score = 0.0
    for section in sections_of(body):
        section_words = Counter(words_of(section.own_text))
        score = sum(wanted.weight * wanted.mentions(section_words) for wanted in searched)
        if score > best_score:
            best, best_score = section, score
    if best is None:
        return match
    return dataclasses.replace(match, section=best, excerpt=_excerpt(best, tuple(wanted.word for wanted in searched)))


def _excerpt(section: Section, wanted: tuple[str, ...]) -> str | None:
    """The first line below the section's heading that holds a searched word, on one line and cut to a readable length."""
    lines = section.own_text.splitlines()
    for line in lines if section.heading is None else lines[1:]:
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
