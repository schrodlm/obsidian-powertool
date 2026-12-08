"""What a query prints: lines a person or an agent reads, or the same answer as JSON for a program."""

import json
import math

from obsidian_powertool.query.adding import Added
from obsidian_powertool.query.gathering import Contribution, Gathered
from obsidian_powertool.query.new_notes import Created
from obsidian_powertool.query.search import Match, SearchResult
from obsidian_powertool.query.sections import Section
from obsidian_powertool.query.summary import UNSET, Group, Summary
from obsidian_powertool.query.tasks import NoteTask
from obsidian_powertool.query.vault import ShownNote, UnwrittenNote, VaultNote
from obsidian_powertool.query.words import word_count

_NO_MATCH = "No notes match."
_NO_MATCH_FOR_TOPIC = (
    _NO_MATCH + " The search compares words, not meanings: say the topic in other words, or in the language the "
    "notes are written in."
)


def as_json(data) -> str:
    return json.dumps(_json_value(data), ensure_ascii=False, indent=2)


def note_line(note: VaultNote, fields: tuple[str, ...]) -> str:
    """
    One note on one line: its path, tags, the chosen fields it sets, its length, and what kind of note it is.

    Example: 'notes/2PC.md  [distributed_system]  state=shaky  412 words'
    """
    parts = [str(note.path)]
    if note.tags:
        parts.append(f"[{', '.join(note.tags)}]")
    for field in fields:
        values = note.values_of(field)
        if values:
            parts.append(f"{field}={', '.join(values)}")
    if note.is_placeholder:
        parts.append('placeholder')
    else:
        parts.append(_counted(note.word_count, 'word'))
    if note.is_draft:
        parts.append('draft')
    if note.front_matter_error is not None:
        parts.append('invalid front matter')
    return '  '.join(parts)


def note_data(note: VaultNote) -> dict:
    return {
        'path': str(note.path),
        'name': note.name,
        'tags': list(note.tags),
        'aliases': list(note.aliases),
        'front_matter': note.front_matter,
        'front_matter_error': note.front_matter_error,
        'words': note.word_count,
        'changed': note.changed.isoformat(timespec='seconds'),
        'placeholder': note.is_placeholder,
        'draft': note.is_draft,
    }


def notes_text(notes: list[VaultNote], fields: tuple[str, ...], with_changed: bool) -> str:
    if not notes:
        return _NO_MATCH
    if not with_changed:
        return '\n'.join(note_line(note, fields) for note in notes)
    return '\n'.join(f"{note_line(note, fields)}  changed {note.changed.date().isoformat()}" for note in notes)


def unwritten_text(unwritten: list[UnwrittenNote]) -> str:
    """Example: 'Paxos  linked from 2 notes: notes/Consensus.md, notes/RAFT.md'"""
    if not unwritten:
        return "Every linked note is written."
    return '\n'.join(
        f"{note.name}  linked from {_counted(len(note.linked_from), 'note')}: {_paths(note.linked_from)}" for note in unwritten
    )


def unwritten_data(unwritten: list[UnwrittenNote]) -> list[dict]:
    return [{'name': note.name, 'linked_from': [str(source.path) for source in note.linked_from]} for note in unwritten]


def tasks_text(tasks: list[NoteTask], only_open: bool) -> str:
    """Example: "projects/Printer.md:12  [ ] Order the belt  (under 'Next')" """
    if not tasks:
        return "No open tasks." if only_open else "No tasks."
    lines = []
    for found in tasks:
        task = found.task
        under = '' if task.heading is None else f"  (under '{task.heading}')"
        lines.append(f"{found.note.path}:{task.line}  [{task.status}] {task.text}{under}")
    return '\n'.join(lines)


def tasks_data(tasks: list[NoteTask]) -> list[dict]:
    return [
        {
            'path': str(found.note.path),
            'line': found.task.line,
            'status': found.task.status,
            'open': found.task.is_open,
            'text': found.task.text,
            'heading': found.task.heading,
        }
        for found in tasks
    ]


def summary_text(summary: Summary) -> str:
    whole = summary.whole
    kinds = [_counted(summary.placeholders, 'placeholder'), _counted(summary.drafts, 'draft')]
    lines = [f"Vault {summary.root.name} at {summary.root}: {_counted(whole.notes, 'note')} ({', '.join(kinds)})"]
    lines += [f"{field}: {_counts(values)}" for field, values in whole.fields.items()]
    if summary.languages:
        lines.append(f"written in: {_counts(summary.languages)}")
    if summary.about is not None:
        lines += ['', f"About, from {summary.about.path}:", summary.about.text]
    lines += ['', 'Folders', *_group_lines(summary.folders)]
    lines += ['', 'Tags', *_group_lines(summary.tags)]
    if summary.invalid_front_matter:
        lines += ['', 'Front matter that is not valid YAML, so its fields and tags are not read:']
        lines += [f"  {path}" for path in summary.invalid_front_matter]
    if summary.unreadable:
        lines += ['', 'Notes that could not be read:']
        lines += [f"  {path}" for path in summary.unreadable]
    return '\n'.join(lines)


def summary_data(summary: Summary) -> dict:
    return {
        'vault': summary.root.name,
        'root': str(summary.root),
        'notes': summary.whole.notes,
        'placeholders': summary.placeholders,
        'drafts': summary.drafts,
        'fields': summary.whole.fields,
        'languages': summary.languages,
        'about': None if summary.about is None else {'path': str(summary.about.path), 'text': summary.about.text},
        'folders': [_group_data(group) for group in summary.folders],
        'tags': [_group_data(group) for group in summary.tags],
        'invalid_front_matter': [str(path) for path in summary.invalid_front_matter],
        'unreadable': [str(path) for path in summary.unreadable],
    }


def search_text(result: SearchResult, fields: tuple[str, ...]) -> str:
    if not result.matches:
        return _NO_MATCH_FOR_TOPIC
    lines = []
    for match in result.matches:
        lines.append(f"{note_line(match.note, fields)}  found in: {', '.join(match.found_in)}")
        lines += _where_lines(match)
    if result.total > len(result.matches):
        lines.append(f"... and {result.total - len(result.matches)} more; raise the limit to see them.")
    if result.neighbours:
        lines += ['', 'Linked with these:']
        for neighbour in result.neighbours:
            names = ', '.join(match.name for match in neighbour.matches)
            lines.append(f"{note_line(neighbour.note, fields)}  linked with: {names}")
    return '\n'.join(lines)


def _where_lines(match: Match) -> list[str]:
    """Example: "    under 'Leader election' (24 words): A follower that hears no heartbeat becomes a candidate." """
    if match.section is None:
        return []
    if match.section.heading is None:
        return [] if match.excerpt is None else [f"    {match.excerpt}"]
    under = f"    under '{match.section.heading}' ({_counted(match.section.word_count, 'word')})"
    return [under if match.excerpt is None else f"{under}: {match.excerpt}"]


def gathered_text(gathered: Gathered, fields: tuple[str, ...]) -> str:
    if not gathered.contributions:
        return _NO_MATCH_FOR_TOPIC
    entries = []
    for contribution in gathered.contributions:
        entries.append(f"=== {note_line(contribution.note, fields)}  {_which_text(contribution)}\n\n{contribution.text.strip()}")
    lines = ['\n\n'.join(entries)]
    if gathered.left_out:
        lines += ['', f"=== Not gathered, {_counted(len(gathered.left_out), 'more note')} on the topic:"]
        lines += [note_line(note, fields) for note in gathered.left_out]
    return '\n'.join(lines)


def _which_text(contribution: Contribution) -> str:
    """Example: "under 'Leader election', 24 words" """
    if contribution.section is None:
        return 'the whole note'
    words = _counted(contribution.word_count, 'word')
    if contribution.section.heading is None:
        return f"above its first heading, {words}"
    return f"under '{contribution.section.heading}', {words}"


def gathered_data(gathered: Gathered) -> dict:
    return {
        'words': sum(contribution.word_count for contribution in gathered.contributions),
        'contributions': [
            {
                'path': str(contribution.note.path),
                'whole_note': contribution.section is None,
                'heading': None if contribution.section is None else contribution.section.heading,
                'words': contribution.word_count,
                'text': contribution.text,
            }
            for contribution in gathered.contributions
        ],
        'left_out': [note_data(note) for note in gathered.left_out],
    }


def search_data(result: SearchResult) -> dict:
    return {
        'total': result.total,
        'matches': [
            note_data(match.note) | {
                'found': list(match.found),
                'found_in': list(match.found_in),
                'section': None if match.section is None else _section_data(match.section),
                'excerpt': match.excerpt,
            }
            for match in result.matches
        ],
        'linked': [
            note_data(neighbour.note) | {'linked_with': [str(match.path) for match in neighbour.matches]}
            for neighbour in result.neighbours
        ],
    }


def shown_note_text(shown: ShownNote, fields: tuple[str, ...]) -> str:
    lines = [note_line(shown.note, fields)]
    if shown.links.notes:
        lines.append(f"Links to: {_paths(shown.links.notes)}")
    if shown.links.unwritten:
        lines.append(f"Links to notes not written yet: {', '.join(shown.links.unwritten)}")
    if shown.linked_from:
        lines.append(f"Linked from: {_paths(shown.linked_from)}")
    if shown.outline is not None:
        lines += ['Sections:', *_outline_lines(shown.outline)]
    if shown.text is not None:
        if shown.part is not None:
            lines += ['', f"{shown.part}, {_counted(word_count(shown.text), 'word')}:"]
        lines += ['', shown.text]
    return '\n'.join(lines)


def _section_data(section: Section) -> dict:
    """`heading` is None for the text above the note's first heading."""
    return {'heading': section.heading, 'level': section.level, 'words': section.word_count}


def _outline_lines(outline: tuple[Section, ...]) -> list[str]:
    """Example: '  ## Leader election  24 words', indented by the heading's level."""
    lines = []
    for section in outline:
        heading = '(above the first heading)' if section.heading is None else f"{'#' * section.level} {section.heading}"
        lines.append(f"{'  ' * max(section.level, 1)}{heading}  {_counted(section.word_count, 'word')}")
    return lines


def shown_note_data(shown: ShownNote) -> dict:
    data = note_data(shown.note) | {
        'links_to': [str(target.path) for target in shown.links.notes],
        'unwritten': list(shown.links.unwritten),
        'linked_from': [str(source.path) for source in shown.linked_from],
    }
    if shown.outline is not None:
        data['sections'] = [_section_data(section) for section in shown.outline]
    if shown.part is not None:
        data['part'] = shown.part
    if shown.text is not None:
        data['text'] = shown.text
    return data


def change_text(note: VaultNote, field: str, before: str | None, after: str | None) -> str:
    """Example: 'notes/RAFT.md: state: shaky -> solid'"""
    return f"{note.path}: {field}: {UNSET if before is None else before} -> {UNSET if after is None else after}"


def change_data(note: VaultNote, field: str, before: str | None, after: str | None) -> dict:
    return {'path': str(note.path), 'field': field, 'before': before, 'after': after}


def added_text(note: VaultNote, added: Added) -> str:
    """Example: "notes/RAFT.md: added 12 words under 'Log', from line 14" """
    where = 'at its end' if added.heading is None else f"under '{added.heading}'"
    return f"{note.path}: added {_counted(word_count(added.text), 'word')} {where}, from line {added.line}"


def added_data(note: VaultNote, added: Added) -> dict:
    return {'path': str(note.path), 'heading': added.heading, 'line': added.line, 'words': word_count(added.text)}


def created_text(created: Created) -> str:
    """Example: 'notes/Paxos.md: created, 120 words; linked from 2 notes: notes/Consensus.md, notes/RAFT.md'"""
    said = [f"{created.note.path}: created, {_counted(created.note.word_count, 'word')}"]
    if created.linked_from:
        said.append(f"linked from {_counted(len(created.linked_from), 'note')}: {_paths(created.linked_from)}")
    return '; '.join(said)


def created_data(created: Created) -> dict:
    return {
        'path': str(created.note.path),
        'words': created.note.word_count,
        'linked_from': [str(source.path) for source in created.linked_from],
    }


def _json_value(value):
    """
    A value as JSON can hold it. Front matter is whatever YAML read: a date, a number that is not one, a field named
    by something other than a text. JSON has none of those, so each is written as its text.
    """
    if isinstance(value, dict):
        return {key if isinstance(key, str) else str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _counted(count: int, thing: str) -> str:
    """'1 word', '2 words'."""
    return f"{count} {thing}" if count == 1 else f"{count} {thing}s"


def _paths(notes) -> str:
    return ', '.join(str(note.path) for note in notes)


def _counts(values: dict[str, int]) -> str:
    return ', '.join(f"{value} {count}" for value, count in values.items())


def _group_lines(groups: list[Group]) -> list[str]:
    """
    One line per group, the names and counts in columns: '  embedded   10  state: shaky 2, (unset) 8'. A field that
    none of a group's notes set is left off its line.
    """
    name_width = max((len(group.name) for group in groups), default=0)
    count_width = max((len(str(group.notes)) for group in groups), default=0)
    lines = []
    for group in groups:
        fields = '  '.join(
            f"{field}: {_counts(values)}" for field, values in group.fields.items() if set(values) != {UNSET}
        )
        lines.append(f"  {group.name:<{name_width}}  {group.notes:>{count_width}}  {fields}".rstrip())
    return lines


def _group_data(group: Group) -> dict:
    return {'name': group.name, 'notes': group.notes, 'fields': group.fields}
