"""What `append` does: add text at the end of a note or of one of its sections, and change nothing that is there."""

import re
from dataclasses import dataclass
from pathlib import Path

from obsidian_powertool import note_files, scanning
from obsidian_powertool.errors import VaultError
from obsidian_powertool.headings import heading_key, rendered_heading_text
from obsidian_powertool.query.sections import Section, sections_of

_LINE_END_RE = re.compile(r'\r\n|\r|\n')
_LIST_ITEM_RE = re.compile(scanning.LIST_MARKER)
_BLOCK_MARK = '^'
_BLOCK_ID_RE = re.compile(r'(?:^|[ \t])\^(?P<id>[A-Za-z0-9-]+)[ \t]*$', re.MULTILINE)
_PROBE = 'probe'
# What hides or sets apart everything up to its second mark, where the scanner sees nothing until that mark comes.
_PAIRED_MARKS = ('%%', '$$')
# Everything the scanner finds in a note's body.
_STRUCTURES = ('headings', 'links', 'embeds', 'markdown_links', 'markdown_images', 'code', 'comments', 'highlight_marks',
               'dataview_blocks', 'tags')


@dataclass(frozen=True)
class Added:
    """A text that went into a note, and where."""
    # The heading it was added under, as the note writes it; None for the end of the note.
    heading: str | None
    # The line of the note the text starts on, counted from 1 with the front matter.
    line: int
    # As it stands in the note, with the note's line ends.
    text: str


def add_text(note_file: Path, heading: str | None, text: str) -> Added:
    """
    Add the text at the end of the note, or with a heading at the end of what that section says itself, above its
    deeper sections, and write the note back with every other character as it was.

    Raises:
        VaultError: when the text cannot be added that way, or the note cannot be written.
    """
    content = note_files.read(note_file)
    try:
        changed, added = with_text_added(content, heading, text)
    except ValueError as error:
        raise VaultError(f"Cannot add to {note_file.name}: {error}.") from error
    note_files.replace(note_file, content, changed)
    return added


def with_line_ends(text: str, line_end: str) -> str:
    """The text without the line ends around it, and with every line end inside it written as `line_end`."""
    return line_end.join(_LINE_END_RE.split(text.strip('\r\n')))


def with_text_added(content: str, heading: str | None, text: str) -> tuple[str, Added]:
    """
    A note's content with the text added, and where it went. A blank line parts the text from the paragraph above
    it; a list item added below a list item continues the list, and text right below a heading follows it directly.

    The result is read back before it is returned: unless every heading and link outside the text is then read as
    it was before, nothing is returned at all.

    Example: 'Append only.' added under 'Log' in '## Log\nEntries.\n\n## Votes\n' ->
        '## Log\nEntries.\n\nAppend only.\n\n## Votes\n'

    Raises:
        ValueError: when there is no text, the note has no such heading or several of them, the text opens code, a
            comment or a formula it does not close, the text brings a heading or a block id the note has already or
            a heading that would end the section it is added to, or the note with the text in it would be read
            differently.
    """
    mark = note_files.BYTE_ORDER_MARK if content.startswith(note_files.BYTE_ORDER_MARK) else ''
    note = content[len(mark):]
    scanned = scanning.scan(note)
    body = scanned.body
    body_start = len(note) - len(body)
    line_end = '\r\n' if '\r\n' in note else '\n'
    added_text = with_line_ends(text, line_end)
    if not added_text.strip():
        raise ValueError("there is no text to add")
    if not _closes_what_it_opens(added_text):
        raise ValueError("the text opens code, a comment or a formula that it does not close")

    section = None if heading is None else _section_headed(body, heading)
    _refuse_what_takes_over_links(scanned, added_text, section)
    point = _end_of_text(body, len(body) if section is None else section.start + len(section.own_text))
    above = body[:point]
    below = body[point:]
    directly_below_heading = section is not None and '\n' not in body[section.start:point]
    separator = _separator(above, added_text, line_end, directly_below_heading)
    changed_note = note[:body_start] + above + separator + added_text + (below or line_end)

    text_start = body_start + point + len(separator)
    _refuse_unless_read_as_before(note, changed_note, text_start, text_start + len(added_text), added=len(changed_note) - len(note))
    added = Added(
        heading=None if section is None else section.heading,
        line=changed_note[:text_start].count('\n') + 1,
        text=added_text,
    )
    return mark + changed_note, added


def _section_headed(body: str, heading: str) -> Section:
    """
    The one section with that heading, as Obsidian compares headings. A place to write to is named in full: the
    start of a heading, which is enough to read a section, is not.
    """
    if heading.strip().startswith(_BLOCK_MARK):
        raise ValueError("a block cannot be added to; name a heading")
    sections = [section for section in sections_of(body) if section.heading]
    # 'C' and 'C++' compare alike as links do, so a heading typed as the note writes it is taken first.
    headed = [section for section in sections if section.heading.lower() == heading.strip().lower()]
    if not headed:
        headed = [section for section in sections if heading_key(section.heading) == heading_key(heading)]
    if not headed:
        raise ValueError(f"it has no heading '{heading}'")
    if len(headed) > 1:
        raise ValueError(f"it has {len(headed)} sections under '{headed[0].heading}'")
    return headed[0]


def _end_of_text(body: str, end: int) -> int:
    """Where the last line with text ends, before `end`: the blank lines after it stay below whatever is added."""
    last = len(body[:end].rstrip(' \t\r\n'))
    if last == 0:
        return end
    while last < end and body[last] in ' \t':
        last += 1
    return last


def _closes_what_it_opens(text: str) -> bool:
    """Whether a heading written below the text would still be read as one in Obsidian."""
    below = scanning.scan_body(f"{text}\n\n# {_PROBE}\n").headings
    if not below or below[-1].text != _PROBE:
        return False
    return text.count('<!--') == text.count('-->') and all(text.count(mark) % 2 == 0 for mark in _PAIRED_MARKS)


def _refuse_what_takes_over_links(note: scanning.ScannedNote, text: str, section: Section | None):
    """
    Raises:
        ValueError: when the text brings a heading or a block id the note has already, so that a link to it would no
            longer lead to one place, or a heading that would take the deeper sections of `section` away from it.
    """
    headings = {heading_key(rendered_heading_text(heading.text)) for heading in note.headings}
    for heading in scanning.scan_body(text).headings:
        shown = rendered_heading_text(heading.text).strip()
        if heading_key(shown) in headings:
            raise ValueError(f"the note has a heading '{shown}' already, and a link to it would no longer be certain")
        if section is not None and heading.level <= section.level:
            raise ValueError(f"the heading '{shown}' would end the section the text is added to; give it more than {'#' * section.level}")
    block_ids = {mark.group('id').lower() for mark in _BLOCK_ID_RE.finditer(note.body)}
    for mark in _BLOCK_ID_RE.finditer(text):
        if mark.group('id').lower() in block_ids:
            raise ValueError(f"the note marks a block '^{mark.group('id')}' already")


def _separator(above: str, added_text: str, line_end: str, directly_below_heading: bool) -> str:
    if not above:
        return ''
    if not above.strip():
        return '' if above.endswith('\n') else line_end
    if directly_below_heading:
        return line_end
    last_line = _LINE_END_RE.split(above)[-1]
    if _LIST_ITEM_RE.match(last_line) and _LIST_ITEM_RE.match(added_text):
        return line_end
    return line_end * 2


def _refuse_unless_read_as_before(note: str, changed_note: str, text_start: int, text_end: int, added: int):
    """
    Raises:
        ValueError: when the note with the text in it has other front matter, the text stands inside code, or
            anything the scanner finds outside the text no longer stands where it stood.
    """
    before = scanning.scan(note)
    after = scanning.scan(changed_note)
    if before.front_matter != after.front_matter:
        raise ValueError("with the text in it, the note's front matter would be read differently")
    # Front matter takes the blank lines below it, so the body of a note with nothing else starts where the text does.
    body_before = len(note) - len(before.body)
    body_after = len(changed_note) - len(after.body)
    if any(body_after + code.span.start < text_start < body_after + code.span.end for code in after.code):
        raise ValueError("the note leaves code open above that place, and the text would become part of it")
    for kind in _STRUCTURES:
        places_before = [(body_before + structure.span.start, body_before + structure.span.end) for structure in getattr(before, kind)]
        places_after = [(body_after + structure.span.start, body_after + structure.span.end) for structure in getattr(after, kind)]
        outside_the_text = [
            (_before_the_text_was_added(start, text_start, added), _before_the_text_was_added(end, text_start, added))
            for start, end in places_after
            if not text_start <= start < text_end
        ]
        if outside_the_text != places_before:
            raise ValueError("the text would change how the rest of the note is read; close what it opens, such as a comment or code")


def _before_the_text_was_added(place: int, text_start: int, added: int) -> int:
    return place if place <= text_start else place - added
