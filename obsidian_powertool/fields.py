"""What `set` does: change what one front matter field of a note says, and nothing else in the note."""

import re
from pathlib import Path

import yaml

from obsidian_powertool import note_files, scanning
from obsidian_powertool.errors import VaultError
from obsidian_powertool.front_matter import FrontMatter, yaml_text


def parse_assignment(text: str) -> tuple[str, str | None]:
    """
    A field and its new value as typed on the command line; no value asks for the field's removal.

    Examples: 'state=solid' -> ('state', 'solid'), 'state = in progress' -> ('state', 'in progress'), 'state=' -> ('state', None)

    Raises:
        VaultError: when the text names no field or has no '='.
    """
    field, separator, value = text.partition('=')
    if not field.strip() or not separator:
        raise VaultError(f"Give the field and its value as 'state=solid', or 'state=' to remove it: '{text}'")
    return field.strip(), value.strip() or None


def parse_new_field(text: str) -> tuple[str, str]:
    """
    A field of a note that is being created and its value, as typed on the command line.

    Example: 'state=new' -> ('state', 'new')

    Raises:
        VaultError: when the text is no field with a value.
    """
    field, _, value = text.partition('=')
    if not field.strip() or not value.strip():
        raise VaultError(f"Give a new note's field a value, as 'state=new': '{text}'")
    return field.strip(), value.strip()


def set_field(note_file: Path, field: str, value: str | None) -> str | None:
    """
    Give a field of the note a text value, or with None remove it, and write the note back with that one line of its
    front matter changed and every other character as it was. Returns what the field said before, None when unset.

    Raises:
        VaultError: when the note cannot be changed that way, or cannot be written.
    """
    content = note_files.read(note_file)
    try:
        before = FrontMatter(content.removeprefix(note_files.BYTE_ORDER_MARK)).get(field)
        changed = with_field(content, field, value)
    except ValueError as error:
        raise VaultError(f"Cannot change {note_file.name}: {error}.") from error
    if changed != content:
        note_files.replace(note_file, content, changed)
    return None if before is None else str(before)


def with_field(content: str, field: str, value: str | None) -> str:
    """
    A note's content with one field given a text value, or with None removed. A note without front matter gets one
    holding just the field; front matter that held only the removed field stays, empty.

    The result is read back before it is returned: unless the front matter then says exactly what it said before,
    with this one field changed, nothing is returned at all.

    Example: 'state' set to 'solid' in '---\ntags: [a]\nstate: shaky\n---\nText' -> '---\ntags: [a]\nstate: solid\n---\nText'

    Raises:
        ValueError: when the field has no one line to change, or changing it would change anything else: the front
            matter is not valid YAML or is never closed, the field's value spans several lines or is followed by a
            comment, or the field is written twice or in a form only YAML's own reader can find.
    """
    mark = note_files.BYTE_ORDER_MARK if content.startswith(note_files.BYTE_ORDER_MARK) else ''
    note = content[len(mark):]
    before = FrontMatter(note)
    if before.yaml_error is not None:
        raise ValueError(f"its front matter is not valid YAML: {before.yaml_error}")
    if not is_field_name(field):
        raise ValueError(f"'{field}' cannot be written as a field's name")

    span = scanning.front_matter_span(note)
    if span is None:
        if note.startswith('---'):
            raise ValueError("its front matter is never closed")
        line_end = '\r\n' if '\r\n' in note else '\n'
        changed = note if value is None else f"---{line_end}{field}: {yaml_text(value)}{line_end}---{line_end}{note}"
    else:
        start, end = span
        changed = note[:start] + _with_field_line(note[start:end], field, value, before) + note[end:]

    expected = before.metadata
    if value is None:
        expected.pop(field, None)
    else:
        expected[field] = value
    after = FrontMatter(changed)
    if after.yaml_error is not None or after.metadata != expected or after.body != before.body:
        raise ValueError(f"its front matter is written in a way that changing '{field}' would change more than that field")
    return mark + changed


def _with_field_line(raw: str, field: str, value: str | None, front_matter: FrontMatter) -> str:
    """The front matter's YAML with the field's line replaced, removed or added, every line keeping its own line end."""
    lines = [_Line(text) for text in raw.splitlines(keepends=True)]
    own = [index for index, line in enumerate(lines) if re.match(rf'{re.escape(field)}[ \t]*:(\s|$)', line.text)]
    if len(own) > 1:
        raise ValueError(f"its field '{field}' is written twice")
    if not own and field in front_matter.metadata:
        raise ValueError(f"its field '{field}' is not written on a line of its own")

    if own:
        line = lines[own[0]]
        following = lines[own[0] + 1].text if own[0] + 1 < len(lines) else ''
        written_value = line.text.split(':', 1)[1].strip()
        if following[:1] in (' ', '\t', '-') or written_value[:1] in ('|', '>'):
            raise ValueError(f"its field '{field}' spans several lines")
        if ' #' in line.text:
            raise ValueError(f"its field '{field}' has a comment on its line")
        if value is not None:
            line.text = f"{field}: {yaml_text(value)}"
        else:
            # The last line's end belongs to the closing '---', so whatever line becomes the last takes it over.
            if own[0] == len(lines) - 1:
                if len(lines) == 1:
                    return line.end
                lines[-2].end = line.end
            del lines[own[0]]
    elif value is not None:
        last_end = lines[-1].end if lines else ''
        if lines:
            lines[-1].end = '\r\n' if last_end == '\r' or '\r\n' in raw else '\n'
        lines.append(_Line(f"{field}: {yaml_text(value)}{last_end}"))
    return ''.join(line.text + line.end for line in lines)


class _Line:
    """One line of the front matter, split into its text and whatever ends it."""

    def __init__(self, line: str):
        self.text = line.rstrip('\r\n')
        self.end = line[len(self.text):]


def is_field_name(text: str) -> bool:
    """Whether YAML reads the text as a field's name and as that same text: 'state' is, 'true', '#x' and 'a: b' are not."""
    try:
        return yaml.safe_load(f"{text}: x") == {text: 'x'}
    # PyYAML fails in more ways than YAMLError on text that looks like a date, a number or a tag.
    except Exception:
        return False
