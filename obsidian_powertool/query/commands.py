"""The queries as commands of the program, and the three commands that write: `set`, `append` and `create`."""

import argparse
import datetime
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from obsidian_powertool.errors import ConfigError, VaultError
from obsidian_powertool.fields import parse_assignment, parse_new_field, set_field
from obsidian_powertool.query import rendering
from obsidian_powertool.query.adding import add_text
from obsidian_powertool.query.gathering import gather
from obsidian_powertool.query.new_notes import create_note
from obsidian_powertool.query.search import search
from obsidian_powertool.query.selection import Condition, Selection, changed_since, newest_first
from obsidian_powertool.query.settings import VAULT_VARIABLE, QuerySettings, locate_vault, vault_path
from obsidian_powertool.query.summary import summarize
from obsidian_powertool.query.tasks import tasks_in
from obsidian_powertool.query.vault import Vault

_EXAMPLES = """\
examples:
  obsidian-powertool summary
  obsidian-powertool find leader election --limit 5
  obsidian-powertool gather leader election --max-words 800
  obsidian-powertool gather leader election --also "volba koordinatora"    (the topic in the notes' language)
  obsidian-powertool notes --tag embedded --where state=shaky
  obsidian-powertool notes --folder notes --where state=      (notes that do not set the field)
  obsidian-powertool notes --changed 7d --newest              (what was worked on this week)
  obsidian-powertool unwritten                                (what the notes point at and nobody wrote)
  obsidian-powertool tasks --folder projects
  obsidian-powertool show "notes/RAFT.md" --no-text --outline
  obsidian-powertool show "RAFT#Leader election"
  obsidian-powertool set "notes/RAFT.md" state=solid
  obsidian-powertool append "RAFT#Log" "Entries are never rewritten."
  obsidian-powertool create notes/Paxos --tag distributed - < paxos.md      (the text comes from the input)
"""

_NOTE_LINE = """
every note is printed on one line:
  notes/RAFT.md  [distributed_system]  state=solid  109 words
  its path in the vault, its tags, the fields the vault's settings choose, and its length.
  'placeholder' marks a note with no text yet, 'draft' a note its front matter marks 'draft: true'.
  With --changed or --newest, 'notes' ends the line with the day the note's file last changed: 'changed 2026-12-01'.
  A field means what the vault's owner means by it; the summary's about note may say.
"""

DEFAULT_LIMIT = 10
DEFAULT_GATHERED_WORDS = 1500
_FROM_INPUT = '-'


def run(arguments: argparse.Namespace) -> int:
    """Carry out the command the arguments ask for, print its answer, and return the exit code."""
    try:
        print(answer(arguments, os.environ, Path.cwd()))
        sys.stdout.flush()
    except (VaultError, ConfigError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        # The reader, such as `head`, has what it wanted; Python would complain again when it closes the output.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except OSError as error:
        print(f"error: {error.strerror}: {error.filename}", file=sys.stderr)
        return 1
    return 0


def answer(arguments: argparse.Namespace, environment: Mapping[str, str], working_directory: Path) -> str:
    """
    What one command prints.

    Raises:
        VaultError: when there is no vault to ask, or the command names a note the vault does not have.
        ConfigError: when the vault's query settings are not valid.
    """
    root = locate_vault(arguments.vault, environment, working_directory)
    settings = QuerySettings.of(root)
    vault = Vault.read(root, settings.exclude)
    return arguments.handler(vault, settings, arguments)


def _summary(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    summary = summarize(vault, settings)
    return rendering.as_json(rendering.summary_data(summary)) if arguments.json else rendering.summary_text(summary)


def _notes(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    notes = _selection(arguments).of(vault)
    if arguments.newest:
        notes = newest_first(notes)
    if arguments.json:
        return rendering.as_json([rendering.note_data(note) for note in notes])
    return rendering.notes_text(notes, settings.fields, with_changed=arguments.newest or arguments.changed is not None)


def _unwritten(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    unwritten = vault.unwritten(_selection(arguments).of(vault))
    return rendering.as_json(rendering.unwritten_data(unwritten)) if arguments.json else rendering.unwritten_text(unwritten)


def _tasks(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    only_open = not arguments.all
    tasks = tasks_in(vault, _selection(arguments).of(vault), only_open)
    return rendering.as_json(rendering.tasks_data(tasks)) if arguments.json else rendering.tasks_text(tasks, only_open)


def _find(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    result = search(vault, _selection(arguments).of(vault), ' '.join(arguments.words), arguments.limit, arguments.also)
    return rendering.as_json(rendering.search_data(result)) if arguments.json else rendering.search_text(result, settings.fields)


def _gather(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    gathered = gather(vault, _selection(arguments).of(vault), ' '.join(arguments.words), arguments.max_words, arguments.also)
    if arguments.json:
        return rendering.as_json(rendering.gathered_data(gathered))
    return rendering.gathered_text(gathered, settings.fields)


def _show(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    note, part = vault.named_with_part(arguments.note)
    shown = vault.shown(note, with_text=arguments.text, part=part, with_outline=arguments.outline)
    return rendering.as_json(rendering.shown_note_data(shown)) if arguments.json else rendering.shown_note_text(shown, settings.fields)


def _set(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    note = vault.named(arguments.note)
    field, value = parse_assignment(arguments.field)
    before = set_field(vault.root / note.path, field, value)
    if arguments.json:
        return rendering.as_json(rendering.change_data(note, field, before, value))
    return rendering.change_text(note, field, before, value)


def _append(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    note, heading = vault.named_with_part(arguments.note)
    added = add_text(vault.root / note.path, heading, _text_given(arguments.text))
    return rendering.as_json(rendering.added_data(note, added)) if arguments.json else rendering.added_text(note, added)


def _create(vault: Vault, settings: QuerySettings, arguments: argparse.Namespace) -> str:
    fields = tuple(parse_new_field(field) for field in arguments.field)
    created = create_note(vault, settings.exclude, arguments.path, tuple(arguments.tag), fields, _text_given(arguments.text))
    return rendering.as_json(rendering.created_data(created)) if arguments.json else rendering.created_text(created)


def _text_given(text: str) -> str:
    """
    The text an argument gives, or the text on the input when the argument is '-'.

    Raises:
        VaultError: when the input holds no text, as after a command before the pipe that failed.
    """
    if text != _FROM_INPUT:
        return text
    from_input = sys.stdin.read()
    if not from_input.strip():
        raise VaultError("The input held no text.")
    return from_input


def _selection(arguments: argparse.Namespace) -> Selection:
    return selection_of(arguments.tag, arguments.where, arguments.folder, arguments.changed, arguments.orphans)


def selection_of(tags: list[str], where: list[str], folder: str | None, changed: str | None, orphans: bool) -> Selection:
    """
    The notes that the options of a command choose, each option as it is typed.

    Example: selection_of(['embedded'], ['state=shaky'], 'notes', '7d', False)

    Raises:
        VaultError: when a condition or the time is not written as the options ask.
    """
    return Selection(
        tags=tuple(tags),
        conditions=tuple(Condition.parse(condition) for condition in where),
        folder=None if folder is None else vault_path(folder),
        changed_since=None if changed is None else changed_since(changed, datetime.datetime.now()),
        only_orphans=orphans,
    )


def add_commands(commands: argparse._SubParsersAction):
    """Add the queries and the commands that write to the program's commands."""
    # Given to every command, so the options that say which vault and which form the answer takes work on all of them.
    everywhere = argparse.ArgumentParser(add_help=False)
    everywhere.add_argument('--vault', metavar='DIR',
                            help=f'The vault to ask (default: the vault the command runs in, else ${VAULT_VARIABLE}, else the only vault Obsidian has opened)')
    everywhere.add_argument('--json', action='store_true', help='Print the answer as JSON')

    selecting = argparse.ArgumentParser(add_help=False)
    selecting.add_argument('--tag', action='append', default=[], metavar='TAG',
                           help='Only notes with this tag or one nested below it; repeat to require several')
    selecting.add_argument('--where', action='append', default=[], metavar='FIELD[=VALUE]',
                           help="Only notes whose front matter field says VALUE; 'FIELD=' for notes that do not set "
                                "it, 'FIELD' for notes that set it to anything; repeat to require several")
    selecting.add_argument('--folder', metavar='DIR', help='Only notes in this folder of the vault')
    selecting.add_argument('--changed', metavar='SINCE',
                           help="Only notes changed within a span of time, '24h', '7d' or '2w', or since a day, '2026-12-01'")
    selecting.add_argument('--orphans', action='store_true', help='Only notes that no other note links to')

    wordings = argparse.ArgumentParser(add_help=False)
    wordings.add_argument('--also', action='append', default=[], metavar='WORDING',
                          help="The topic in other words, or in the language the notes are written in; a note is "
                               "found by the wording it holds most of; repeat for several")

    def command(name: str, handler, parents: list, description: str, prints_notes: bool) -> argparse.ArgumentParser:
        added = commands.add_parser(name, parents=[everywhere, *parents], help=description, description=description,
                                    epilog=_EXAMPLES + (_NOTE_LINE if prints_notes else ''),
                                    formatter_class=argparse.RawDescriptionHelpFormatter)
        added.set_defaults(handler=handler, run=run)
        return added

    command('summary', _summary, [], 'What the vault holds: its notes counted by folder and by tag', prints_notes=False)
    notes = command('notes', _notes, [selecting], 'The notes of the vault, or those a tag, a folder, a field or a time chooses', prints_notes=True)
    notes.add_argument('--newest', action='store_true', help='The most recently changed note first')
    command('unwritten', _unwritten, [selecting],
            'The notes that are linked but not written yet, the most linked first; the options choose the notes '
            'whose links are read', prints_notes=False)
    tasks = command('tasks', _tasks, [selecting], 'The open tasks, `- [ ] text`, of the notes', prints_notes=False)
    tasks.add_argument('--all', action='store_true', help='Also the tasks that are done or have another status')
    find = command('find', _find, [selecting, wordings], 'The notes relevant to a topic, best first, and the notes linked with them', prints_notes=True)
    find.add_argument('words', nargs='+', metavar='WORD', help='What the notes should be about')
    find.add_argument('--limit', type=_count, default=DEFAULT_LIMIT, metavar='N',
                      help=f'How many notes to show (default: {DEFAULT_LIMIT})')
    gathering = command('gather', _gather, [selecting, wordings],
                        'What the notes say about a topic: the text of the best notes and sections, within a number of words',
                        prints_notes=True)
    gathering.add_argument('words', nargs='+', metavar='WORD', help='What the notes should be about')
    gathering.add_argument('--max-words', type=_count, default=DEFAULT_GATHERED_WORDS, metavar='N',
                           help=f'How many words of text to gather (default: {DEFAULT_GATHERED_WORDS}); the best '
                                'match is printed even when it alone is longer')
    show = command('show', _show, [], 'One note: the notes it links to, the notes that link to it, and its text', prints_notes=True)
    show.add_argument('note', metavar='NOTE[#PART]',
                      help="The note's path, name or alias; with '#Heading' only that section of its text, with "
                           "'#^id' only the block it marks so")
    show.add_argument('--no-text', dest='text', action='store_false',
                      help='Leave the text out, to follow links from note to note cheaply')
    show.add_argument('--outline', action='store_true',
                      help="List the note's sections with their lengths, to choose one before reading")
    change = command('set', _set, [], "Change what one front matter field of a note says; nothing else in the note changes", prints_notes=False)
    change.add_argument('note', metavar='NOTE', help="The note's path, name or alias")
    change.add_argument('field', metavar='FIELD=VALUE', help="The field and its new text; 'FIELD=' removes the field")
    append = command('append', _append, [],
                     'Add text at the end of a note, or of one of its sections; nothing that is there changes',
                     prints_notes=False)
    append.add_argument('note', metavar='NOTE[#HEADING]',
                        help="The note's path, name or alias; with '#Heading' the text goes to the end of what that "
                             "section says itself, above its deeper sections")
    append.add_argument('text', metavar='TEXT',
                        help="The text to add; '-' reads it from the input, and a text that starts with '-' goes after '--'")
    create = command('create', _create, [], 'Write a note the vault does not have yet; a note that is there is never replaced',
                     prints_notes=False)
    create.add_argument('path', metavar='PATH', help="Where in the vault the note goes, such as 'notes/Paxos'")
    create.add_argument('text', metavar='TEXT', nargs='?', default='',
                        help="The note's text; '-' reads it from the input, and without it the note is a placeholder")
    create.add_argument('--tag', action='append', default=[], metavar='TAG', help='A tag for its front matter; repeat for several')
    create.add_argument('--field', action='append', default=[], metavar='FIELD=VALUE',
                        help='A field for its front matter; repeat for several')


def _count(text: str) -> int:
    count = int(text)
    if count < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return count

