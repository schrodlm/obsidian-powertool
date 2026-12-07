"""The words a query compares, so that neither case nor accents keep a typed word from the one a note uses."""

import re

from anyascii import anyascii

# A typed word this short matches whole words only, so 'a' does not match every word starting with it.
_SHORTEST_START = 3
# A word that only starts a word of the note ('replic' in 'replication') is worth this much of a whole match.
_START_SHARE = 0.6


def words_of(text: str) -> list[str]:
    """
    The words of a text: lowercase and without accents.

    Example: 'ABA problém (2)' -> ['aba', 'problem', '2']
    """
    return re.findall(r'[a-z0-9]+', anyascii(text).lower())


def share(wanted: str, word: str) -> float:
    """How much of a match a note's word is for a typed one: 1 for the same word, less when it only starts with it."""
    if word == wanted:
        return 1.0
    if len(wanted) >= _SHORTEST_START and word.startswith(wanted):
        return _START_SHARE
    return 0.0


def word_count(text: str) -> int:
    """How long a text is, as a reader counts: the pieces between its spaces."""
    return len(text.split())
