"""The vault as a query sees it: every note with its fields, tags and links, but not its text."""

import datetime
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from obsidian_powertool import scanning
from obsidian_powertool.errors import VaultError
from obsidian_powertool.front_matter import read_front_matter
from obsidian_powertool.publishing import is_draft, is_placeholder
from obsidian_powertool.query.sections import Section, part_named, sections_of
from obsidian_powertool.query.words import share, word_count, words_of

# 'https:', 'mailto:' and the like: what a Markdown link to something outside the vault starts with.
_SCHEME_RE = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*:')
_TAG_SEPARATOR_RE = re.compile(r'[,\s]+')
# How many notes are offered in place of one that was asked for and not found.
_SUGGESTIONS = 3


@dataclass(frozen=True)
class VaultNote:
    """One note: where it is, what its front matter says, and what it names. Its text stays on disk."""
    # Below the vault's root, with forward slashes: 'notes/2PC.md'.
    path: PurePosixPath
    # The parsed fields; empty when there are none or the YAML does not parse.
    front_matter: dict
    # Why the YAML does not parse, or None when it does.
    front_matter_error: str | None
    # From the front matter and from the text, each once, as first written.
    tags: tuple[str, ...]
    aliases: tuple[str, ...]
    headings: tuple[str, ...]
    # What each link names, as written: 'RAFT', 'uni/courses/NSWI035'.
    links: tuple[str, ...]
    # Markdown links that may point at a note: '../notes/RAFT.md'. Most point elsewhere, and only a resolved one counts.
    markdown_links: tuple[str, ...]
    word_count: int
    is_draft: bool
    is_placeholder: bool
    # When the note's file last changed, in local time. A fresh checkout of a vault gives every note the same moment.
    changed: datetime.datetime

    @property
    def name(self) -> str:
        """The name a link gives the note: 'notes/2PC.md' -> '2PC'."""
        return self.path.stem

    def values_of(self, field: str) -> tuple[str, ...]:
        """
        A front matter field as text, one item per value; empty when the note does not set it.

        Examples: 'state: shaky' -> ('shaky',), 'authors: [Ann, Bob]' -> ('Ann', 'Bob'), 'draft: true' -> ('true',)
        """
        return tuple(_listed(self.front_matter.get(field)))

    def has_tag(self, tag: str) -> bool:
        """Whether the note carries a tag or one nested below it, in any case: 'area' is carried by '#Area/topic'."""
        wanted = tag.lstrip('#').strip('/').lower()
        return any(own.lower() == wanted or own.lower().startswith(wanted + '/') for own in self.tags)


@dataclass(frozen=True)
class LinkedNotes:
    """Where one note's links lead: the notes they resolve to, and the names of the notes not written yet."""
    notes: tuple[VaultNote, ...]
    unwritten: tuple[str, ...]


@dataclass(frozen=True)
class UnwrittenNote:
    """A note that links name and nobody has written yet."""
    # As the first of the notes linking it writes it, without a folder: 'Paxos'.
    name: str
    linked_from: tuple[VaultNote, ...]


@dataclass(frozen=True)
class ShownNote:
    """One note with everything around it: where its links lead, which notes link to it, and what was asked of its text."""
    note: VaultNote
    links: LinkedNotes
    linked_from: tuple[VaultNote, ...]
    # The whole note, or the one part asked for; None when no text was asked for.
    text: str | None
    # What the part asked for is called in the note, its heading or '^id'; None when the whole note was asked for.
    part: str | None
    # The note's sections in order; None when no outline was asked for.
    outline: tuple[Section, ...] | None


class Vault:
    """Every note of a vault, with the links between them resolved the way Obsidian resolves them."""

    def __init__(self, root: Path, notes: list[VaultNote], unreadable: dict[PurePosixPath, str], other_files: set[str]):
        self.root = root
        self.notes = sorted(notes, key=lambda note: _key(note.path.as_posix()))
        # Why each unreadable note could not be read.
        self.unreadable = unreadable
        # The lowercased names of the vault's files that are not notes, which a link may name without being unwritten.
        self._other_files = other_files
        # Several notes share a key when their paths differ only in case.
        self._by_path: dict[str, list[VaultNote]] = {}
        self._by_name: dict[str, list[VaultNote]] = {}
        for note in self.notes:
            self._by_path.setdefault(_key(note.path.as_posix()), []).append(note)
            self._by_name.setdefault(note.name.lower(), []).append(note)
        self._links = {note.path: self._linked_notes(note) for note in self.notes}
        self._linking: dict[PurePosixPath, list[VaultNote]] = {}
        for note in self.notes:
            for target in self._links[note.path].notes:
                self._linking.setdefault(target.path, []).append(note)

    @classmethod
    def read(cls, root: Path, excluded: tuple[PurePosixPath, ...]) -> "Vault":
        """
        Read every note below `root`, each once. A folder whose name starts with a dot, such as .obsidian, is skipped,
        and so is every folder and note in `excluded`, given as paths below the root.
        """
        notes = []
        unreadable = {}
        other_files = set()
        for folder, subfolders, files in os.walk(root):
            below_root = PurePosixPath(Path(folder).relative_to(root).as_posix())
            subfolders[:] = [
                name for name in subfolders if not name.startswith('.') and below_root / name not in excluded
            ]
            for file_name in files:
                path = below_root / file_name
                if path in excluded:
                    continue
                if not file_name.lower().endswith('.md'):
                    other_files.add(file_name.lower())
                    continue
                note_file = Path(folder) / file_name
                try:
                    content = _read_text(note_file)
                    changed = datetime.datetime.fromtimestamp(note_file.stat().st_mtime)
                # A time stamp no calendar holds makes `fromtimestamp` raise one of the last two.
                except (OSError, UnicodeDecodeError, ValueError, OverflowError) as error:
                    unreadable[path] = str(error)
                    continue
                notes.append(_read_note(path, content, changed))
        return cls(root, notes, unreadable, other_files)

    def text(self, note: VaultNote) -> str:
        """The note as it is written, front matter included."""
        return _read_text(self.root / note.path)

    def body(self, note: VaultNote) -> str:
        """The note's text below its front matter."""
        return scanning.split_front_matter(self.text(note))[1]

    def links_of(self, note: VaultNote) -> LinkedNotes:
        return self._links[note.path]

    def linking_to(self, note: VaultNote) -> tuple[VaultNote, ...]:
        """The notes that link to this one."""
        return tuple(self._linking.get(note.path, ()))

    def unwritten(self, notes: list[VaultNote]) -> list[UnwrittenNote]:
        """The notes that `notes` link to and nobody has written, the most linked first."""
        names: dict[str, str] = {}
        linked_from: dict[str, list[VaultNote]] = {}
        for note in notes:
            for link in self.links_of(note).unwritten:
                # Links that give a folder or the '.md' mean the same note as the bare name.
                name = _without_extension(posixpath.basename(link))
                names.setdefault(name.lower(), name)
                sources = linked_from.setdefault(name.lower(), [])
                if note not in sources:
                    sources.append(note)
        found = [UnwrittenNote(name=names[key], linked_from=tuple(linked_from[key])) for key in names]
        return sorted(found, key=lambda note: (-len(note.linked_from), note.name.lower()))

    def shown(self, note: VaultNote, with_text: bool, part: str | None, with_outline: bool) -> ShownNote:
        """
        The note with its links both ways. `part` narrows its text to the sections with that heading, or to the
        block marked '^id'.

        Raises:
            VaultError: when the note has no such section or block.
        """
        found = None
        if part is not None:
            found = part_named(self.body(note), part)
            if found is None:
                raise VaultError(f"{note.path} has no part '{part}'. 'show --outline' lists its headings.")
        text = None
        if with_text:
            text = self.text(note) if found is None else found.text
        return ShownNote(
            note=note,
            links=self.links_of(note),
            linked_from=self.linking_to(note),
            text=text,
            part=None if found is None else found.name,
            outline=tuple(sections_of(self.body(note))) if with_outline else None,
        )

    def named_with_part(self, asked: str) -> tuple[VaultNote, str | None]:
        """
        The note a person means, and the part of it named after a '#', when there is one. A '#' belongs to the
        note's name whenever a note is named so.

        Examples: 'RAFT#Leader election' -> (RAFT, 'Leader election'); 'C# basics' -> (C# basics, None);
            'C# basics#Types' -> (C# basics, 'Types')

        Raises:
            VaultError: as `named` raises it, for the note's name without any part.
        """
        try:
            return self.named(asked), None
        except VaultError as no_such_note:
            error = no_such_note
        cuts = [index for index, character in enumerate(asked) if character == '#']
        for cut in reversed(cuts):
            try:
                return self.named(asked[:cut]), asked[cut + 1:] or None
            except VaultError as no_such_note:
                error = no_such_note
        raise error

    def has_folder(self, folder: PurePosixPath) -> bool:
        """Whether any note lies in the folder, given as a path below the root."""
        return any(note.path.is_relative_to(folder) for note in self.notes)

    def named(self, asked: str) -> VaultNote:
        """
        The one note a person means by a path, a name or an alias, tried in that order.

        Examples: 'notes/2PC.md', 'notes/2pc', '2PC', 'Two-phase commit' (an alias of 2PC)

        Raises:
            VaultError: when no note, or more than one, answers to what is asked, or the note cannot be read.
        """
        path = _without_extension(posixpath.normpath(asked.strip().strip('/')))
        wanted = path.lower()
        found = self._at(path)
        if not found:
            found = self._by_name.get(wanted) or [
                note for note in self.notes if any(alias.lower() == wanted for alias in note.aliases)
            ]
        if len(found) == 1:
            return found[0]
        if found:
            paths = ', '.join(str(note.path) for note in found)
            raise VaultError(f"Several notes are named '{asked}': {paths}. Give the path of the one you mean.")
        for unreadable, reason in self.unreadable.items():
            if wanted in (_key(unreadable.as_posix()), unreadable.stem.lower()):
                raise VaultError(f"The note {unreadable} cannot be read: {reason}")
        raise VaultError(f"No note is named '{asked}'.{self._nearest_names(wanted)}")

    def _at(self, path: str) -> list[VaultNote]:
        """The notes at a path given without '.md': the one written in that very case, else all that differ only in case."""
        candidates = self._by_path.get(path.lower(), [])
        same_case = [note for note in candidates if _without_extension(note.path.as_posix()) == path]
        return same_case or candidates

    def _resolve(self, link: str, source: VaultNote) -> VaultNote | None:
        """
        The note a link written in `source` leads to, or None when no such note is written.

        Obsidian reads a link as a path, in any case and with or without '.md': first from the linking note's folder,
        then from the vault's root, then as the end of any note's path. Of several notes with that ending the one
        nearest the root wins, so the answer does not depend on the order the vault was read in.

        Example: [[RAFT]] in 'logs/day.md' -> 'notes/RAFT.md', unless 'logs/RAFT.md' exists
        """
        path = _without_extension(link.strip().strip('/'))
        if not path:
            return None
        beside_source = posixpath.normpath(posixpath.join(source.path.parent.as_posix(), path))
        for candidate in (beside_source, posixpath.normpath(path)):
            found = self._at(candidate)
            if found:
                return found[0]
        ending = '/' + path.lower()
        endings = [
            note for note in self._by_name.get(posixpath.basename(path).lower(), [])
            if ('/' + _key(note.path.as_posix())).endswith(ending)
        ]
        return min(endings, key=lambda note: (len(note.path.parts), _key(note.path.as_posix())), default=None)

    def _linked_notes(self, note: VaultNote) -> LinkedNotes:
        resolved: dict[PurePosixPath, VaultNote] = {}
        unwritten: dict[str, str] = {}
        for link in note.links:
            target = self._resolve(link, note)
            if target is None:
                # A link to a file the vault has, such as a spreadsheet, names no note at all.
                if posixpath.basename(link).lower() not in self._other_files:
                    unwritten.setdefault(link.lower(), link)
            elif target.path != note.path:
                resolved.setdefault(target.path, target)
        for link in note.markdown_links:
            target = self._resolve(link, note)
            if target is not None and target.path != note.path:
                resolved.setdefault(target.path, target)
        return LinkedNotes(tuple(resolved.values()), tuple(unwritten.values()))

    def _nearest_names(self, wanted: str) -> str:
        """What to add to 'no such note': the few notes whose names share the most words with the one asked for."""
        words = words_of(wanted)
        shared = [
            (sum(max((share(word, own) for own in words_of(note.name)), default=0.0) for word in words), note)
            for note in self.notes
        ]
        nearest = sorted((pair for pair in shared if pair[0]), key=lambda pair: -pair[0])
        if not nearest:
            return ''
        return ' Did you mean: ' + ', '.join(str(note.path) for _, note in nearest[:_SUGGESTIONS]) + '?'


def _read_note(path: PurePosixPath, content: str, changed: datetime.datetime) -> VaultNote:
    scanned = scanning.scan(content)
    front_matter = read_front_matter(content)
    fields = front_matter.metadata
    return VaultNote(
        path=path,
        front_matter=fields,
        front_matter_error=front_matter.yaml_error,
        tags=_unique([*_front_matter_tags(fields.get('tags')), *(tag.name for tag in scanned.tags)]),
        aliases=_unique(_listed(fields.get('aliases'))),
        headings=tuple(heading.text for heading in scanned.headings),
        links=_unique(link.note for link in scanned.links if link.note and not scanning.names_a_file(link.note)),
        markdown_links=_unique(filter(None, (_vault_path(link.url) for link in scanned.markdown_links))),
        word_count=word_count(scanned.body),
        is_draft=is_draft(front_matter),
        is_placeholder=is_placeholder(front_matter),
        changed=changed,
    )


def _read_text(note_file: Path) -> str:
    # Some editors start a file with a byte order mark, which is not part of the note.
    return note_file.read_text(encoding='utf-8-sig')


def _listed(value) -> list[str]:
    """
    A front matter value as the texts it lists: the items of a YAML list, or the one value. Anything that is not a
    text, a number, a date or a truth value, such as a list inside the list, says nothing a query can compare and is
    left out.

    Examples: ['Ann', 'Bob'] -> ['Ann', 'Bob'], 'shaky' -> ['shaky'], True -> ['true'], None -> [], [['a']] -> []
    """
    items = value if isinstance(value, list) else [value]
    return [_as_text(item) for item in items if isinstance(item, (str, int, float, datetime.date))]


def _front_matter_tags(value) -> list[str]:
    """
    The tags a front matter names: a list of them, or one text holding several.

    Examples: ['a', '#b'] -> ['a', 'b'], 'a, b c' -> ['a', 'b', 'c']
    """
    texts = _listed(value) if isinstance(value, list) else _TAG_SEPARATOR_RE.split(' '.join(_listed(value)))
    tags = [text.strip().lstrip('#').strip('/') for text in texts]
    return [tag for tag in tags if tag]


def _unique(items) -> tuple[str, ...]:
    """Each item once, in any case, as first written and in the order first seen."""
    seen: dict[str, str] = {}
    for item in items:
        seen.setdefault(item.lower(), item)
    return tuple(seen.values())


def _as_text(value) -> str:
    """A YAML value as its author wrote it, where Python would print it differently: True -> 'true'."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value)


def _vault_path(url: str) -> str | None:
    """
    The vault path a Markdown link may point at, or None when it points outside the vault or at a file.

    Examples: 'RAFT.md' -> 'RAFT', '../Two%20phase.md#Votes' -> '../Two phase', 'https://x.org' -> None, '#Votes' -> None
    """
    target = url.strip()
    if target.startswith('<'):
        target = target[1:].partition('>')[0]
    else:
        # A title may follow the destination: (RAFT.md "The paper").
        target = target.split(' "')[0].strip()
    if _SCHEME_RE.match(target):
        return None
    path = unquote(target.partition('#')[0]).lstrip('/')
    if not path or scanning.names_a_file(path):
        return None
    return path


def _without_extension(path: str) -> str:
    return path[:-3] if path.lower().endswith('.md') else path


def _key(path: str) -> str:
    """The form under which a note's path and a link to it meet: lowercase, without '.md'."""
    return _without_extension(path).lower()
