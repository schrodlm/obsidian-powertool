"""The tasks a note holds: its list items that start with a pair of brackets, open or not."""

import re
from dataclasses import dataclass

from obsidian_powertool import scanning
from obsidian_powertool.headings import rendered_heading_text
from obsidian_powertool.query.vault import Vault, VaultNote

# A task may stand in a quote or a callout, behind their '>'.
_TASK_RE = re.compile(r'(?:[ \t]*>)*' + scanning.LIST_MARKER + r'\[(?P<status>.)\][ \t]+(?P<text>\S.*)')
_BLOCK_ID_RE = re.compile(r'[ \t]+\^[A-Za-z0-9-]+[ \t]*$')
_OPEN = ' '


@dataclass(frozen=True)
class Task:
    """One list item that starts with a pair of brackets, `- [ ] text`."""
    # The line of the note it stands on, counted from 1 with the front matter.
    line: int
    # The character between the brackets: ' ' for an open task, 'x' for a done one, anything else a status of the
    # owner's own, such as '/' for one in progress.
    status: str
    # Without the `^id` that may mark the task as a block.
    text: str
    # The heading the task stands under, as a reader sees it; None above the first heading.
    heading: str | None

    @property
    def is_open(self) -> bool:
        return self.status == _OPEN


@dataclass(frozen=True)
class NoteTask:
    note: VaultNote
    task: Task


def tasks_in(vault: Vault, notes: list[VaultNote], only_open: bool) -> list[NoteTask]:
    """The tasks of the notes, note by note in the order given."""
    found = []
    for note in notes:
        for task in tasks_of(vault.text(note)):
            if task.is_open or not only_open:
                found.append(NoteTask(note=note, task=task))
    return found


def tasks_of(content: str) -> list[Task]:
    """A note's tasks in the order written. What stands inside fenced or inline code, or inside a comment, is no task."""
    scanned = scanning.scan(content)
    hidden = [region.span for region in (*scanned.code, *scanned.comments)]
    headings = list(scanned.headings)
    heading = None
    tasks = []
    offset = 0
    # Only a line feed ends a line, as the scanner counts lines; `splitlines` would also split at a form feed.
    for index, line in enumerate(scanned.body.split('\n')):
        while headings and headings[0].span.start <= offset:
            heading = rendered_heading_text(headings.pop(0).text).strip()
        task = _TASK_RE.match(line.rstrip('\r'))
        if task and not any(span.start <= offset < span.end for span in hidden):
            tasks.append(Task(
                line=scanned.body_line + index,
                status=task.group('status'),
                text=_BLOCK_ID_RE.sub('', task.group('text')).strip(),
                heading=heading,
            ))
        offset += len(line) + 1
    return tasks
