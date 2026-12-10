"""A note's tags, and the texts a front matter value lists."""

import datetime
import re

_TAG_SEPARATOR_RE = re.compile(r'[,\s]+')


def carries_tag(tags, tag: str) -> bool:
    """Whether `tags` hold a tag or one nested below it, in any case: 'area' is carried by '#Area/topic'."""
    wanted = tag.lstrip('#').strip('/').lower()
    return any(own.lower() == wanted or own.lower().startswith(wanted + '/') for own in tags)


def front_matter_tags(value) -> list[str]:
    """
    The tags a front matter names: a list of them, or one text holding several.

    Examples: ['a', '#b'] -> ['a', 'b'], 'a, b c' -> ['a', 'b', 'c']
    """
    texts = listed(value) if isinstance(value, list) else _TAG_SEPARATOR_RE.split(' '.join(listed(value)))
    tags = [text.strip().lstrip('#').strip('/') for text in texts]
    return [tag for tag in tags if tag]


def listed(value) -> list[str]:
    """
    A front matter value as the texts it lists: the items of a YAML list, or the one value. Anything that is not a
    text, a number, a date or a truth value, such as a list inside the list, says nothing a query can compare and is
    left out.

    Examples: ['Ann', 'Bob'] -> ['Ann', 'Bob'], 'shaky' -> ['shaky'], True -> ['true'], None -> [], [['a']] -> []
    """
    items = value if isinstance(value, list) else [value]
    return [_as_text(item) for item in items if isinstance(item, (str, int, float, datetime.date))]


def _as_text(value) -> str:
    """A YAML value as its author wrote it, where Python would print it differently: True -> 'true'."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value)
