"""The parts of one note: the sections its headings open, and the blocks it marks with an id."""

import re
from dataclasses import dataclass

from obsidian_powertool import scanning
from obsidian_powertool.headings import heading_key, rendered_heading_text
from obsidian_powertool.query.words import word_count

_BLOCK_ID_RE = re.compile(r'(?:^|[ \t])\^(?P<id>[A-Za-z0-9-]+)[ \t]*$')
_LIST_ITEM_RE = re.compile(scanning.LIST_MARKER)
_BLOCK_MARK = '^'


@dataclass(frozen=True)
class Section:
    """A heading with everything below it up to the next heading of its level or above, deeper sections included."""
    # As a reader sees it, a link shown by its text; None for the text above the note's first heading.
    heading: str | None
    # 1 for '#', 2 for '##'; 0 for the text above the first heading.
    level: int
    # Where in the note's body the section starts.
    start: int
    # The heading's line and all below it that belongs to the section.
    text: str
    # Without the deeper sections: what the section says itself.
    own_text: str

    @property
    def word_count(self) -> int:
        return word_count(self.text)


@dataclass(frozen=True)
class Part:
    """A part of a note that was asked for by name: one section, several with the same heading, or a block."""
    # What the part is called in the note: the heading as written, or '^id'.
    name: str
    text: str


def sections_of(body: str) -> list[Section]:
    """
    A note's sections in the order they are written. Text above the first heading is a section without a heading,
    left out when it is blank.

    Example: '# A\\none\\n## B\\ntwo\\n# C\\n' -> A (holding B), B, C
    """
    headings = scanning.scan_body(body).headings
    starts = [heading.span.start for heading in headings]
    sections = []
    lead = body[:starts[0] if starts else len(body)]
    if lead.strip():
        sections.append(Section(heading=None, level=0, start=0, text=lead, own_text=lead))
    for index, heading in enumerate(headings):
        own_end = starts[index + 1] if index + 1 < len(headings) else len(body)
        end = next(
            (later.span.start for later in headings[index + 1:] if later.level <= heading.level),
            len(body),
        )
        sections.append(Section(
            heading=rendered_heading_text(heading.text).strip(),
            level=heading.level,
            start=heading.span.start,
            text=body[heading.span.start:end],
            own_text=body[heading.span.start:own_end],
        ))
    return sections


def part_named(body: str, name: str) -> Part | None:
    """
    The part of a note that a link's `#...` would reach: a block for '^id', otherwise the sections with that heading.
    Of a path of headings, 'Top#Votes', the last one names the part, as in Obsidian.

    Examples: 'Leader election' -> that section; '^votes' -> the block marked so; 'Notes', a heading the note has
    twice -> both sections, one after the other
    """
    wanted = name.split('#')[-1].strip()
    if wanted.startswith(_BLOCK_MARK):
        block = block_with_id(body, wanted[len(_BLOCK_MARK):])
        return None if block is None else Part(wanted, block)
    sections = sections_named(body, wanted)
    if not sections:
        return None
    return Part(sections[0].heading, '\n'.join(section.text for section in sections))


def sections_named(body: str, heading: str) -> list[Section]:
    """
    Every section whose heading a link would reach by that name, as Obsidian compares headings; failing that, the
    one section whose heading starts with the name.

    Examples: 'leader election' -> '## Leader election'; 'Leader' -> the same, unless another heading starts so too
    """
    wanted = heading_key(heading)
    headed = [section for section in sections_of(body) if section.heading]
    exact = [section for section in headed if heading_key(section.heading) == wanted]
    if exact:
        return exact
    starting = [section for section in headed if wanted and heading_key(section.heading).startswith(wanted)]
    return starting if len(starting) == 1 else []


def block_with_id(body: str, block_id: str) -> str | None:
    """
    The block a note marks with `^id`: the list item that ends with the mark, or the paragraph that ends with it or
    stands right above it. The mark itself is left out, and a mark inside code is none.

    Example: 'Votes are final. ^votes' asked for 'votes' -> 'Votes are final.'
    """
    scanned = scanning.scan_body(body)
    in_code = [region.span for region in scanned.code]
    heading_starts = {heading.span.start for heading in scanned.headings}
    lines = body.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    texts = [line.rstrip('\r\n') for line in lines]

    for index, line in enumerate(texts):
        mark = _BLOCK_ID_RE.search(line)
        if mark is None or mark.group('id').lower() != block_id.lower():
            continue
        if any(span.start <= starts[index] + mark.start() < span.end for span in in_code):
            continue
        marked = line[:mark.start()].rstrip()
        if marked and _LIST_ITEM_RE.match(line):
            return marked
        end = index
        if not marked:
            # A mark on a line of its own names the block above it, across blank lines.
            while end > 0 and not texts[end - 1].strip():
                end -= 1
        first = end
        while first > 0 and texts[first - 1].strip() and starts[first - 1] not in heading_starts:
            first -= 1
        return '\n'.join([*texts[first:end], marked]).strip() or None
    return None
