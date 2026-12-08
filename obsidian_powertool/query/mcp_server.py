"""The queries and the commands that write as tools of an MCP server, which an agent's program starts and talks to
over the standard streams."""

import argparse
import importlib.metadata
import json
import math
import os
import sys
import traceback
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from obsidian_powertool.errors import ConfigError, VaultError
from obsidian_powertool.fields import parse_new_field, set_field
from obsidian_powertool.query import rendering
from obsidian_powertool.query.adding import add_text
from obsidian_powertool.query.commands import DEFAULT_GATHERED_WORDS, DEFAULT_LIMIT, selection_of
from obsidian_powertool.query.gathering import gather
from obsidian_powertool.query.new_notes import create_note
from obsidian_powertool.query.search import search
from obsidian_powertool.query.selection import Selection, newest_first
from obsidian_powertool.query.settings import VAULT_VARIABLE, QuerySettings, locate_vault
from obsidian_powertool.query.summary import summarize
from obsidian_powertool.query.tasks import tasks_in
from obsidian_powertool.query.vault import Vault

_PACKAGE = 'obsidian-powertool'

# The revision in which every request names its protocol version, and no handshake opens the connection.
_STATELESS_VERSION = '2026-07-28'
# The revisions that open with `initialize`, newest first. A server of tools only answers them alike, except that a
# batch of requests in one line, which 2025-03-26 alone allowed, is refused.
_HANDSHAKE_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
_VERSION_KEY = 'io.modelcontextprotocol/protocolVersion'
_CLIENT_CAPABILITIES_KEY = 'io.modelcontextprotocol/clientCapabilities'
_SERVER_INFO_KEY = 'io.modelcontextprotocol/serverInfo'

_PARSE_ERROR = -32700
_INVALID_REQUEST = -32600
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS = -32602
_INTERNAL_ERROR = -32603
_UNSUPPORTED_VERSION = -32022

# The tools change only when the server is started again, with or without --write.
_FRESH_FOR_MS = 3_600_000

_READING_INSTRUCTIONS = (
    "These tools read one Obsidian vault, the notes its owner wrote. "
    "Call `summary` first: it says what the vault holds and prints the owner's about note, which may say who they "
    "are and what their fields mean. "
    "Before explaining a topic or building on one, read what the notes say about it, and read it with `gather` "
    "first: one call returns the text of the best notes and sections within a number of words. `find` and `show` "
    "come after it, when another note or a whole section is needed: `find` lists the matching notes without their "
    "text, and `show` reads one note, or one section of it when the note is named 'Note#Heading'. "
    "The search compares words, not meanings: when the notes may word a topic differently, or `summary` says they "
    "are written in another language than the question, give those wordings in `also`. "
    "A note is named by its path in the vault, its name or an alias. "
    "The notes are the owner's words: quote them as written."
)
_WRITING_INSTRUCTIONS = (
    " `append` and `create` add to the vault and `set` changes one field; use them only for what the owner asked "
    "to have written."
)

_NOTE_DESCRIPTION = "The note's path in the vault, its name or an alias, such as 'notes/RAFT.md' or 'RAFT'."
_TOPIC = {'type': 'string', 'description': "What the notes should be about, such as 'leader election'."}
_ALSO = {
    'type': 'array', 'items': {'type': 'string'},
    'description': "The topic in other words, or in the language the notes are written in, such as "
                   "'volba koordinatora'. A note is found by the wording it holds most of.",
}
_SELECTION_ARGUMENTS = {
    'tags': {
        'type': 'array', 'items': {'type': 'string'},
        'description': "Only notes with every one of these tags, or tags nested below them.",
    },
    'where': {
        'type': 'array', 'items': {'type': 'string'},
        'description': "Only notes whose front matter fields say so, each given as 'field=value'; 'field=' chooses "
                       "notes that do not set the field, and 'field' notes that set it to anything.",
    },
    'folder': {'type': 'string', 'description': "Only notes in this folder of the vault, such as 'notes'."},
    'changed': {
        'type': 'string',
        'description': "Only notes changed within a span of time, '24h', '7d' or '2w', or since a day, '2026-12-01'.",
    },
    'orphans': {'type': 'boolean', 'description': "Only notes that no other note links to."},
}

# The arguments of one call by name, checked against the tool's schema; an argument left out is not in it.
Given = Mapping[str, object]


def _selection(given: Given) -> Selection:
    return selection_of(
        tags=given.get('tags', []),
        where=given.get('where', []),
        folder=given.get('folder'),
        changed=given.get('changed'),
        orphans=given.get('orphans', False),
    )


def _summary(vault: Vault, settings: QuerySettings, given: Given) -> str:
    return rendering.summary_text(summarize(vault, settings))


def _gather(vault: Vault, settings: QuerySettings, given: Given) -> str:
    gathered = gather(vault, _selection(given).of(vault), given['topic'], given.get('max_words', DEFAULT_GATHERED_WORDS),
                      given.get('also', ()))
    return rendering.gathered_text(gathered, settings.fields)


def _find(vault: Vault, settings: QuerySettings, given: Given) -> str:
    result = search(vault, _selection(given).of(vault), given['topic'], given.get('limit', DEFAULT_LIMIT),
                    given.get('also', ()))
    return rendering.search_text(result, settings.fields)


def _show(vault: Vault, settings: QuerySettings, given: Given) -> str:
    note, part = vault.named_with_part(given['note'])
    shown = vault.shown(note, with_text=given.get('text', True), part=part, with_outline=given.get('outline', False))
    return rendering.shown_note_text(shown, settings.fields)


def _notes(vault: Vault, settings: QuerySettings, given: Given) -> str:
    notes = _selection(given).of(vault)
    newest = given.get('newest', False)
    if newest:
        notes = newest_first(notes)
    return rendering.notes_text(notes, settings.fields, with_changed=newest or 'changed' in given)


def _unwritten(vault: Vault, settings: QuerySettings, given: Given) -> str:
    return rendering.unwritten_text(vault.unwritten(_selection(given).of(vault)))


def _tasks(vault: Vault, settings: QuerySettings, given: Given) -> str:
    only_open = not given.get('all', False)
    return rendering.tasks_text(tasks_in(vault, _selection(given).of(vault), only_open), only_open)


def _set(vault: Vault, settings: QuerySettings, given: Given) -> str:
    note = vault.named(given['note'])
    field = given['field'].strip()
    if not field or '=' in field:
        raise VaultError(f"Give the field's name alone, such as 'state': '{given['field']}'")
    value = given['value'].strip() or None
    before = set_field(vault.root / note.path, field, value)
    return rendering.change_text(note, field, before, value)


def _append(vault: Vault, settings: QuerySettings, given: Given) -> str:
    note, heading = vault.named_with_part(given['note'])
    return rendering.added_text(note, add_text(vault.root / note.path, heading, given['text']))


def _create(vault: Vault, settings: QuerySettings, given: Given) -> str:
    fields = tuple(parse_new_field(field) for field in given.get('fields', []))
    created = create_note(vault, settings.exclude, given['path'], tuple(given.get('tags', [])), fields, given.get('text', ''))
    return rendering.created_text(created)


@dataclass(frozen=True)
class Tool:
    """One command as an agent's program sees it: what it does, and the arguments it takes."""
    name: str
    title: str
    description: str
    # The JSON Schema of each argument, by the argument's name.
    properties: Mapping[str, Mapping[str, object]]
    required: tuple[str, ...]
    # What the tool answers about a vault for the arguments of one call, as its command would print it.
    answer: Callable[[Vault, QuerySettings, Given], str]
    writes: bool = False
    # Whether a call can take away something a note said.
    replaces: bool = False
    # Whether calling it again with the same arguments leaves the vault as the first call left it.
    repeatable: bool = True

    def listed(self) -> dict[str, object]:
        """The tool as `tools/list` describes it."""
        return {
            'name': self.name,
            'title': self.title,
            'description': self.description,
            'inputSchema': {
                'type': 'object',
                'properties': dict(self.properties),
                'required': list(self.required),
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': not self.writes,
                'destructiveHint': self.replaces,
                'idempotentHint': self.repeatable,
                'openWorldHint': False,
            },
        }

    def refusal(self, given: Given) -> str | None:
        """Why the arguments of a call are not ones the tool takes, or None when they are."""
        unknown = sorted(set(given) - set(self.properties))
        if unknown:
            return f"'{self.name}' takes no argument '{unknown[0]}'. It takes: {', '.join(self.properties) or 'none'}."
        missing = [name for name in self.required if name not in given]
        if missing:
            return f"'{self.name}' needs the argument '{missing[0]}'."
        for name, value in given.items():
            expected = _mismatch(self.properties[name], value)
            if expected:
                return f"The argument '{name}' of '{self.name}' has to be {expected}."
        return None


def _mismatch(schema: Mapping[str, object], value: object) -> str | None:
    """What a value should have been when it does not fit its argument's schema, or None when it fits."""
    kind = schema['type']
    if kind == 'string':
        return None if _is_text(value) else "a text, without control characters"
    if kind == 'boolean':
        return None if isinstance(value, bool) else "true or false"
    if kind == 'integer':
        # In Python true is also the number 1, which no caller means by it.
        is_count = isinstance(value, int) and not isinstance(value, bool) and value >= schema['minimum']
        return None if is_count else f"a whole number, at least {schema['minimum']}"
    if kind == 'array':
        is_texts = isinstance(value, list) and all(_is_text(item) for item in value)
        return None if is_texts else "a list of texts, without control characters"
    raise ValueError(f"No check for an argument of type '{kind}'")


def _is_text(value: object) -> bool:
    """
    Whether a value is text that can go into a note or name one. JSON can spell what a command line cannot: a NUL,
    and half of a surrogate pair, which no file can hold as UTF-8.
    """
    if not isinstance(value, str):
        return False
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return not any(ord(character) < 0x20 and character not in '\t\n\r' for character in value)


TOOLS = (
    Tool(
        name='summary',
        title='Summarize the vault',
        description="What the vault holds: its notes counted by folder, by tag, by the language they are written "
                    "in and by what chosen fields say, and the text of the about note when the owner named one. "
                    "Call it first.",
        properties={},
        required=(),
        answer=_summary,
    ),
    Tool(
        name='gather',
        title='Gather what the notes say about a topic',
        description="The text of the notes and sections that match a topic best, put together within a number of "
                    "words. The cheapest way to read what the vault says about something.",
        properties={
            'topic': _TOPIC,
            'also': _ALSO,
            'max_words': {
                'type': 'integer', 'minimum': 1,
                'description': f"How many words of text to gather ({DEFAULT_GATHERED_WORDS} without it). The best "
                               "match is returned even when it alone is longer.",
            },
            **_SELECTION_ARGUMENTS,
        },
        required=('topic',),
        answer=_gather,
    ),
    Tool(
        name='find',
        title='Find the notes about a topic',
        description="The notes relevant to a topic, best first, each on one line, the best with an excerpt of the "
                    "section that says most, and the notes linked with them. For choosing notes, not for reading "
                    "them: `gather` reads what they say about the topic, `show` one of them.",
        properties={
            'topic': _TOPIC,
            'also': _ALSO,
            'limit': {'type': 'integer', 'minimum': 1, 'description': f"How many notes to list ({DEFAULT_LIMIT} without it)."},
            **_SELECTION_ARGUMENTS,
        },
        required=('topic',),
        answer=_find,
    ),
    Tool(
        name='show',
        title='Read one note',
        description="One note: its tags and fields, the notes it links to, the notes that link to it, and its text. "
                    "Named 'Note#Heading' it returns only that section, named 'Note#^id' only the block marked so.",
        properties={
            'note': {'type': 'string', 'description': _NOTE_DESCRIPTION + " 'RAFT#Leader election' names one section of it."},
            'text': {'type': 'boolean', 'description': "False leaves the text out, to follow links from note to note cheaply."},
            'outline': {
                'type': 'boolean',
                'description': "True lists the note's sections with their lengths; with `text` false, to choose one "
                               "before reading.",
            },
        },
        required=('note',),
        answer=_show,
    ),
    Tool(
        name='notes',
        title='List notes',
        description="The notes of the vault, one on a line with its tags, chosen fields and length, or only those "
                    "the arguments choose.",
        properties={
            'newest': {'type': 'boolean', 'description': "True puts the most recently changed note first."},
            **_SELECTION_ARGUMENTS,
        },
        required=(),
        answer=_notes,
    ),
    Tool(
        name='unwritten',
        title='List unwritten notes',
        description="The notes that links name and nobody wrote yet, the most linked first, with the notes that "
                    "link each. The arguments choose the notes whose links are read.",
        properties=_SELECTION_ARGUMENTS,
        required=(),
        answer=_unwritten,
    ),
    Tool(
        name='tasks',
        title='List tasks',
        description="The open tasks of the notes, the list items written '- [ ] text', with the note and line of each.",
        properties={
            'all': {'type': 'boolean', 'description': "True also lists the tasks that are done or have another status."},
            **_SELECTION_ARGUMENTS,
        },
        required=(),
        answer=_tasks,
    ),
    Tool(
        name='set',
        title='Set a front matter field',
        description="Change what one front matter field of a note says. Nothing else in the note changes, and the "
                    "answer says what the field said before.",
        properties={
            'note': {'type': 'string', 'description': _NOTE_DESCRIPTION},
            'field': {'type': 'string', 'description': "The field's name, such as 'state'."},
            'value': {'type': 'string', 'description': "What the field should say. An empty text removes the field."},
        },
        required=('note', 'field', 'value'),
        answer=_set,
        writes=True,
        replaces=True,
    ),
    Tool(
        name='append',
        title='Add text to a note',
        description="Add text at the end of a note, or at the end of what one of its sections says itself. Nothing "
                    "that is there changes. Text that opens code, a comment or a formula without closing it is "
                    "refused, and so is a heading or block id the note has already.",
        properties={
            'note': {
                'type': 'string',
                'description': _NOTE_DESCRIPTION + " 'RAFT#Log' puts the text under that heading, given by its whole "
                                                   "text; upper and lower case do not matter.",
            },
            'text': {'type': 'string', 'description': "The Markdown text to add."},
        },
        required=('note', 'text'),
        answer=_append,
        writes=True,
        repeatable=False,
    ),
    Tool(
        name='create',
        title='Create a note',
        description="Write a note the vault does not have yet, and name the notes that linked it already. A note "
                    "that is there is never replaced.",
        properties={
            'path': {'type': 'string', 'description': "Where in the vault the note goes, such as 'notes/Paxos'."},
            'text': {'type': 'string', 'description': "The note's Markdown text. Without it the note is a placeholder."},
            'tags': {'type': 'array', 'items': {'type': 'string'}, 'description': "Tags for its front matter."},
            'fields': {
                'type': 'array', 'items': {'type': 'string'},
                'description': "Fields for its front matter, each given as 'field=value'.",
            },
        },
        required=('path',),
        answer=_create,
        writes=True,
        repeatable=False,
    ),
)


class _Refused(Exception):
    """A request the protocol answers with an error instead of a result."""

    def __init__(self, code: int, message: str, data: Mapping[str, object] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class Server:
    """Answers the messages of an MCP client about one vault, in both forms the protocol has had."""

    def __init__(self, root: Path, read_only: bool, version: str):
        self._root = root
        self._tools = {tool.name: tool for tool in TOOLS if not (read_only and tool.writes)}
        self._info = {'name': _PACKAGE, 'version': version}
        self._instructions = _READING_INSTRUCTIONS + ('' if read_only else _WRITING_INSTRUCTIONS)

    def reply(self, line: str) -> str | None:
        """
        The line that answers one line from the client, or None when the line asks for no answer, as a notification
        does.

        Example: '{"jsonrpc":"2.0","id":1,"method":"ping"}' -> '{"jsonrpc": "2.0", "id": 1, "result": {}}'
        """
        try:
            # Python's reader takes NaN and numbers too large to hold, and its writer would hand them back as they
            # came, which is JSON to no one else.
            message = json.loads(line, parse_constant=_refuse_number, parse_float=_finite)
        except (ValueError, RecursionError):
            return _error_line(None, _PARSE_ERROR, "The line is not JSON.")
        if not isinstance(message, dict):
            return _error_line(None, _INVALID_REQUEST, "A message is one JSON object.")
        if not isinstance(message.get('method'), str):
            # An answer to a request, which this server never makes, is nothing to answer.
            is_answer = 'result' in message or 'error' in message
            return None if is_answer else _error_line(message.get('id'), _INVALID_REQUEST, "The message names no method.")
        if 'id' not in message:
            return None
        try:
            params = message.get('params')
            result = self._result(message['method'], {} if params is None else params)
        except _Refused as refused:
            return _error_line(message['id'], refused.code, refused.message, refused.data)
        except Exception as error:
            traceback.print_exc(file=sys.stderr)
            return _error_line(message['id'], _INTERNAL_ERROR, f"The server failed: {error!r}")
        return json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': result})

    def _result(self, method: str, params: object) -> dict[str, object]:
        if not isinstance(params, dict):
            raise _Refused(_INVALID_PARAMS, "The params of a request are one JSON object.")
        if method == 'initialize':
            return self._handshake(params)
        # A request that names its protocol version is of the stateless revision. One that names none is taken
        # for a request after a handshake, since nothing else tells the two apart.
        meta = params.get('_meta')
        names_version = isinstance(meta, dict) and _VERSION_KEY in meta
        if names_version:
            _refuse_unless_supported(meta)
        may_be_kept = method in ('server/discover', 'tools/list')
        if method == 'server/discover':
            if not names_version:
                raise _Refused(_INVALID_PARAMS, f"The request's _meta has to name '{_VERSION_KEY}'.")
            result = self._discovered()
        elif method == 'tools/list':
            result = {'tools': [tool.listed() for tool in self._tools.values()]}
        elif method == 'tools/call':
            result = self._called(params)
        elif method == 'ping':
            result = {}
        else:
            raise _Refused(_METHOD_NOT_FOUND, f"The server has no method '{method}'.")
        return _complete(result, may_be_kept) if names_version else result

    def _handshake(self, params: Mapping[str, object]) -> dict[str, object]:
        asked = params.get('protocolVersion')
        return {
            'protocolVersion': asked if asked in _HANDSHAKE_VERSIONS else _HANDSHAKE_VERSIONS[0],
            'capabilities': {'tools': {}},
            'serverInfo': self._info,
            'instructions': self._instructions,
        }

    def _discovered(self) -> dict[str, object]:
        return {
            'supportedVersions': [_STATELESS_VERSION],
            'capabilities': {'tools': {}},
            'instructions': self._instructions,
            '_meta': {_SERVER_INFO_KEY: self._info},
        }

    def _called(self, params: Mapping[str, object]) -> dict[str, object]:
        tool = self._tools.get(params.get('name')) if isinstance(params.get('name'), str) else None
        if tool is None:
            raise _Refused(_INVALID_PARAMS, f"Unknown tool: {params.get('name')}")
        arguments = params.get('arguments')
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise _Refused(_INVALID_PARAMS, "The arguments of a call are one JSON object.")
        # Some clients spell an argument they leave out as null.
        given = {name: value for name, value in arguments.items() if value is not None}
        refusal = tool.refusal(given)
        if refusal:
            return _tool_result(refusal, is_error=True)
        try:
            # A folder that is gone, as on a drive taken out, would read as a vault of no notes, and `create` would
            # make it anew.
            if not self._root.is_dir():
                raise VaultError(f"The vault is not there any more: {self._root}")
            # The vault is read anew for every call, so the answer is true of the notes as they are now.
            settings = QuerySettings.of(self._root)
            vault = Vault.read(self._root, settings.exclude)
            return _tool_result(tool.answer(vault, settings, given), is_error=False)
        except (VaultError, ConfigError) as error:
            return _tool_result(str(error), is_error=True)
        except OSError as error:
            return _tool_result(f"{error.strerror}: {error.filename}", is_error=True)


def _refuse_unless_supported(meta: Mapping[str, object]):
    asked = meta[_VERSION_KEY]
    if asked != _STATELESS_VERSION:
        raise _Refused(_UNSUPPORTED_VERSION, "Unsupported protocol version",
                       {'supported': [_STATELESS_VERSION], 'requested': asked})
    if not isinstance(meta.get(_CLIENT_CAPABILITIES_KEY), dict):
        raise _Refused(_INVALID_PARAMS, f"The request's _meta has to give '{_CLIENT_CAPABILITIES_KEY}'.")


def _complete(result: dict[str, object], may_be_kept: bool) -> dict[str, object]:
    """A result as the stateless revision wants it: marked complete and, where a client may keep it, for how long."""
    complete = {'resultType': 'complete', **result}
    if may_be_kept:
        complete.update({'ttlMs': _FRESH_FOR_MS, 'cacheScope': 'public'})
    return complete


def _tool_result(text: str, is_error: bool) -> dict[str, object]:
    return {'content': [{'type': 'text', 'text': text}], 'isError': is_error}


def _error_line(request_id: object, code: int, message: str, data: Mapping[str, object] | None = None) -> str:
    error = {'code': code, 'message': message}
    if data is not None:
        error['data'] = data
    return json.dumps({'jsonrpc': '2.0', 'id': request_id, 'error': error})


def _refuse_number(constant: str):
    raise ValueError(f"{constant} is no JSON number")


def _finite(digits: str) -> float:
    number = float(digits)
    if not math.isfinite(number):
        raise ValueError(f"{digits} is too large a number")
    return number


def serve(server: Server, lines: Iterable[bytes], answers: BinaryIO):
    """Answer the client's messages, one on a line as UTF-8, until it sends no more."""
    for line in lines:
        if not line.strip():
            continue
        try:
            reply = server.reply(line.decode('utf-8'))
        except UnicodeDecodeError:
            reply = _error_line(None, _PARSE_ERROR, "The line is not UTF-8.")
        if reply is not None:
            answers.write(reply.encode('ascii') + b'\n')
            answers.flush()


def run(arguments: argparse.Namespace) -> int:
    """Serve the vault on the standard streams until the client closes the input, and return the exit code."""
    try:
        root = locate_vault(arguments.vault, os.environ, Path.cwd())
    except VaultError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    server = Server(root, read_only=not arguments.write, version=_installed_version())
    answers = sys.stdout.buffer
    # The client reads every line of the output as a message, so whatever else prints goes to the error stream.
    sys.stdout = sys.stderr
    try:
        serve(server, sys.stdin.buffer, answers)
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    return 0


def _installed_version() -> str:
    try:
        return importlib.metadata.version(_PACKAGE)
    except importlib.metadata.PackageNotFoundError:
        # Run from a checkout that was never installed.
        return 'unknown'


def add_command(commands: argparse._SubParsersAction):
    """Add `mcp` to the program's commands."""
    description = ('Serve the vault to an agent as an MCP server on the standard streams: the queries become tools '
                   'the agent calls, and with --write the commands that write too')
    added = commands.add_parser('mcp', help=description, description=description)
    added.add_argument('--vault', metavar='DIR',
                       help=f'The vault to serve (default: the vault the command runs in, else ${VAULT_VARIABLE}, else the only vault Obsidian has opened)')
    added.add_argument('--write', action='store_true',
                       help="Also serve the tools that write: 'set', 'append' and 'create'")
    added.set_defaults(run=run)
