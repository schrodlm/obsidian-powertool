"""What `create` does: write a note the vault does not have yet, and never one that is there."""

import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from obsidian_powertool import note_files
from obsidian_powertool.errors import VaultError
from obsidian_powertool.fields import is_field_name
from obsidian_powertool.front_matter import FrontMatter, yaml_text
from obsidian_powertool.query.adding import with_line_ends
from obsidian_powertool.query.vault import Vault, VaultNote

# What Obsidian refuses in a note's name, or reads as part of a link to it.
_NOT_IN_A_NAME = '#^[]|\\:*?"<>'
_NOTE_SUFFIX = '.md'
# The Unicode categories of control characters and of the separators of lines and paragraphs.
_LINE_BREAKING = ('Cc', 'Zl', 'Zp')


@dataclass(frozen=True)
class Created:
    """A note that was just written."""
    note: VaultNote
    # The notes that linked it before it was written.
    linked_from: tuple[VaultNote, ...]


def create_note(vault: Vault, excluded: tuple[PurePosixPath, ...], asked: str, tags: tuple[str, ...],
                fields: tuple[tuple[str, str], ...], text: str) -> Created:
    """
    Write a new note at the path asked for, with the folders above it.

    Raises:
        VaultError: when the path is no place for a note, something is there already in any case of its letters,
            another note has the name, the tags and fields cannot be written, or the note cannot be written.
    """
    path = new_note_path(asked)
    if any(path.is_relative_to(folder) for folder in excluded):
        raise VaultError(f"Cannot create {path}: the vault's settings leave that folder out.")
    in_the_way = _in_the_way(vault.root, path)
    if in_the_way == path:
        raise VaultError(f"{path} is written already; 'append' adds to it.")
    if in_the_way is not None:
        raise VaultError(f"Cannot create {path}: {in_the_way} is there, and differs only in the case of its letters.")
    name = path.name[:-len(_NOTE_SUFFIX)]
    # A link by name leads to one of the notes with that name, so a second one could take links from the first. The
    # notes the settings leave out are read too: Obsidian leads links to them like to any other.
    named_so = [note for note in Vault.read(vault.root, ()).notes if note.name.lower() == name.lower()]
    if named_so:
        raise VaultError(f"Cannot create {path}: {named_so[0].path} has that name, and links to it would no longer be certain.")
    note_file = vault.root / path
    # A folder that is a link may lead anywhere, and a vault is read without following such links.
    if note_file.parent.resolve() != (vault.root.resolve() / path.parent):
        raise VaultError(f"Cannot create {path}: its folder is a link to another place.")
    try:
        content = new_note_content(tags, fields, text)
    except ValueError as error:
        raise VaultError(f"Cannot create {path}: {error}.") from error
    note_files.create(note_file, content)

    # Read again, so that the links to the new note are resolved as every query resolves them.
    with_note = Vault.read(vault.root, excluded)
    note = next(note for note in with_note.notes if note.path == path)
    return Created(note=note, linked_from=with_note.linking_to(note))


def new_note_path(asked: str) -> PurePosixPath:
    """
    Where in the vault a new note is written, as typed: its folders, its name, and '.md' when that was left out.

    Examples: 'Paxos' -> Paxos.md, '/notes/Paxos.md' -> notes/Paxos.md

    Raises:
        VaultError: when the path leaves the vault, lies in a hidden folder, or names the note in a way a link to it
            could not be written.
    """
    path = PurePosixPath(asked.strip().strip('/'))
    if not path.name:
        raise VaultError(f"Give the note a name: '{asked}'")
    if not path.name.lower().endswith(_NOTE_SUFFIX):
        path = path.with_name(path.name + _NOTE_SUFFIX)
    for part in path.parts:
        # '..' starts with a dot too.
        if part.startswith('.'):
            raise VaultError(f"A note is created inside the vault and outside its hidden folders: '{asked}'")
        if any(character in _NOT_IN_A_NAME or unicodedata.category(character) in _LINE_BREAKING for character in part):
            raise VaultError(f"A note's path cannot hold any of {' '.join(_NOT_IN_A_NAME)}, nor a line end: '{asked}'")
        name = part[:-len(_NOTE_SUFFIX)] if part.lower().endswith(_NOTE_SUFFIX) else part
        if part != part.strip() or name.endswith(('.', ' ')):
            raise VaultError(f"A folder or a note's name cannot start or end with a space, nor end with a dot: '{asked}'")
    return path


def new_note_content(tags: tuple[str, ...], fields: tuple[tuple[str, str], ...], text: str) -> str:
    """
    The content of a new note: front matter when it has tags or fields, then its text. Text that brings front
    matter of its own is the whole note.

    Example: tags ('distributed',), fields (('state', 'new'),), text 'A protocol.' ->
        '---\ntags: [distributed]\nstate: new\n---\nA protocol.\n'

    Raises:
        ValueError: when a tag is empty, a field is given twice or cannot be named so, the text has front matter
            beside tags or fields, or the front matter would not read back as given.
    """
    body = with_line_ends(text, '\n')
    if body.strip():
        body += '\n'
    if not tags and not fields:
        return body
    if FrontMatter(body).body != body:
        raise ValueError("the text has front matter of its own, which cannot be joined with tags and fields given beside it")
    lines = []
    expected: dict = {}
    if tags:
        if not all(tag.strip() for tag in tags):
            raise ValueError("a tag is empty")
        lines.append(f"tags: [{', '.join(yaml_text(tag) for tag in tags)}]")
        expected['tags'] = list(tags)
    for field, value in fields:
        if not is_field_name(field):
            raise ValueError(f"'{field}' cannot be written as a field's name")
        if field in expected:
            raise ValueError(f"the field '{field}' is given twice")
        lines.append(f"{field}: {yaml_text(value)}")
        expected[field] = value
    content = '\n'.join(['---', *lines, '---', body])
    written = FrontMatter(content)
    if written.yaml_error is not None or written.metadata != expected or written.body != body:
        raise ValueError("its tags and fields cannot be written as front matter that reads back as given")
    return content


def _in_the_way(vault_root: Path, path: PurePosixPath) -> PurePosixPath | None:
    """
    What stands where the note would, or where a folder above it would under a name that differs only in case: a
    vault that holds both breaks as soon as it is copied to a system that does not tell them apart.
    """
    folder = vault_root
    for depth, part in enumerate(path.parts):
        if not folder.is_dir():
            return None
        is_the_note = depth == len(path.parts) - 1
        for entry in sorted(os.listdir(folder)):
            if _same_name(entry, part) and (is_the_note or entry != part):
                return PurePosixPath(*path.parts[:depth], entry)
        folder = folder / part
    return None


def _same_name(one: str, other: str) -> bool:
    """Whether two names differ at most in case, or in how their accented letters are stored."""
    return unicodedata.normalize('NFC', one).casefold() == unicodedata.normalize('NFC', other).casefold()
