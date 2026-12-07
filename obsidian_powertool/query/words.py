"""The words a query compares, so that neither case nor accents keep a typed word from the one a note uses."""

import re

from anyascii import anyascii

# A typed word this short matches whole words only, so 'a' does not match every word starting with it.
_SHORTEST_START = 3
# A word that only starts a word of the note ('replic' in 'replication') is worth this much of a whole match.
_START_SHARE = 0.6
# The singular of a typed plural ('timer' for 'timers') is nearly the word itself.
_SINGULAR_SHARE = 0.9


def words_of(text: str) -> list[str]:
    """
    The words of a text: lowercase and without accents.

    Example: 'ABA problém (2)' -> ['aba', 'problem', '2']
    """
    return re.findall(r'[a-z0-9]+', anyascii(text).lower())


# Words of a question that say nothing about its topic. A vault written in another language holds few of them, so
# their rarity there would otherwise count for them.
_QUESTION_WORDS = frozenset("""
    a an the this that these those of in on at to for from by with about into over under and or but not no
    is are was were be been do does did can could should would will has have had
    i me my mine you your we our it its they their there
    what which who whom whose when where why how
    tell say says said explain describe know known knows anything something any some
    note notes vault write wrote written
""".split())


def topic_words(text: str) -> tuple[str, ...]:
    """
    The words of a topic as typed, each once, without the words of a question around them; all of them when nothing
    else is left.

    Examples: 'What do I know about hashing?' -> ('hashing',), 'what is this' -> ('what', 'is', 'this')
    """
    words = tuple(dict.fromkeys(words_of(text)))
    telling = tuple(word for word in words if word not in _QUESTION_WORDS)
    return telling or words


def share(wanted: str, word: str) -> float:
    """
    How much of a match a note's word is for a typed one: 1 for the same word, less when it only starts with it. A
    typed English plural also finds its singular.

    Examples: ('raft', 'raft') -> 1, ('replic', 'replication') -> 0.6, ('timers', 'timer') -> 0.9, ('raft', 'craft') -> 0
    """
    if word == wanted:
        return 1.0
    if len(wanted) < _SHORTEST_START:
        return 0.0
    if word.startswith(wanted):
        return _START_SHARE
    if _is_plural(wanted) and word == wanted[:-1]:
        return _SINGULAR_SHARE
    return 0.0


def word_count(text: str) -> int:
    """How long a text is, as a reader counts: the pieces between its spaces."""
    return len(text.split())


def _is_plural(word: str) -> bool:
    """Whether dropping the last letter of an English word may give its singular: 'timers' yes, 'class' and 'status' no."""
    return len(word) > _SHORTEST_START and word.endswith('s') and not word.endswith(('ss', 'us', 'is'))
