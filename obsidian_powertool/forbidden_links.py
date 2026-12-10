"""Finding a published note's links to the held-back notes that may not be linked.

A note is searched as text, front matter and code included, and not through the scanner: whatever the page would
carry of such a note's name or path counts, in whatever way it is written.
"""

import re
import unicodedata
import urllib.parse
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

# A wikilink's target: what follows '[[' up to its heading, its text or its end. It may run over a line's end, and
# needs no closing brackets to be found.
_WIKILINK_TARGET_RE = re.compile(r'\[\[([^\[\]|#]+)')
# Where a link that is no wikilink says what it leads to: '](target)', '](<target>)', '[name]: target', href="target".
_LINK_TARGET_RE = re.compile(
    r'\]\(\s*<([^>\n]*)>|\]\(\s*([^)\s]*)|^\s*\[[^\]\n]+\]:\s*<?([^>\s]+)|(?:href|src)\s*=\s*["\']([^"\'\n]*)',
    re.MULTILINE | re.IGNORECASE,
)
# What a path written in a line of text cannot start behind: 'see `docs/plan.md`' starts at 'docs'.
_FOLDER_START_RE = re.compile(r'[\s(<\["\'`=:]')
# A backslash that only keeps Markdown from reading the next character: 'Secret\_plan'.
_MARKDOWN_ESCAPE_RE = re.compile(r'\\([!-.:-@\[\]^_`{-~])')
_PATH_SEPARATORS_RE = re.compile(r'[/\\]+')


@dataclass(frozen=True)
class ForbiddenLink:
    """One place where a note names a held-back note that may not be linked."""
    line: int
    # The line as the note writes it.
    written: str
    # The held-back note, by its path in the vault.
    note: PurePosixPath
    # Whether only the note's name is written, without a folder: a published note of that name is then the one meant.
    by_name_alone: bool


class UnlinkableNotes:
    """The held-back notes whose rules make a link to them an error, anywhere in the vault."""

    def __init__(self, vault_root: Path, note_files: list[Path]):
        self._by_name: dict[str, list[PurePosixPath]] = {}
        for note_file in note_files:
            note = PurePosixPath(note_file.relative_to(vault_root).as_posix())
            self._by_name.setdefault(_key(note.stem), []).append(note)
        names = sorted(self._by_name, key=len, reverse=True)
        in_folders = sorted(
            {f"{_key(note.parent.name)}/{name}" for name, notes in self._by_name.items() for note in notes if note.parent.name},
            key=len, reverse=True,
        )
        # The note's file name, or its name behind its folder as a link without '.md' writes it. Neither is found
        # inside a longer name: 'plan.md' is not in 'floorplan.md' or 'my-plan.md'.
        written = [re.escape(name) + r'\.md' for name in names] + [re.escape(path) + r'(?![\w-])' for path in in_folders]
        self._file_name_re = re.compile(r'(?<![\w-])(?:' + '|'.join(written) + r')(?!\w)') if names else None

    def links_in(self, content: str) -> list[ForbiddenLink]:
        """
        Every place where a note's content names one of these notes: a wikilink or embed, a link of another kind,
        and the note's file name, or its name behind its folder, written in any other way.

        Example: '[[Plan|the plan]]', '[plan](Plan)', '[plan](../private/Plan.md)' and 'private/Plan' all name 'private/Plan.md'.
        """
        if self._file_name_re is None:
            return []
        found: dict[tuple[int, PurePosixPath], ForbiddenLink] = {}
        lines = content.splitlines()
        for pattern in (_WIKILINK_TARGET_RE, _LINK_TARGET_RE):
            for match in pattern.finditer(content):
                target = next(group for group in match.groups() if group is not None)
                number = content.count('\n', 0, match.start()) + 1
                for written in _spellings(target.split('#')[0].split('?')[0]):
                    # A link in a table ends its target with a backslash: '[[Plan\\|the plan]]'.
                    written = ' '.join(written.split()).rstrip('/ ').removesuffix('.md')
                    self._find(written.rsplit('/', 1)[-1].strip(), written, number, lines[number - 1], found)
        for number, line in enumerate(lines, start=1):
            for text in _spellings(line):
                for match in self._file_name_re.finditer(text):
                    written = text[:match.end()].removesuffix('.md')
                    self._find(match.group(0).removesuffix('.md').rsplit('/', 1)[-1], written, number, line, found)
        return sorted(found.values(), key=lambda link: link.line)

    def _find(self, name: str, written: str, number: int, line: str, found: dict[tuple[int, PurePosixPath], ForbiddenLink]):
        """Add to `found` that `written`, which ends with `name`, names one of these notes on a line, when it does."""
        note, by_name_alone = self._named(name, written)
        if note is None:
            return
        earlier = found.get((number, note))
        # One line may name the note twice; the place that gives its folder is the one that cannot mean another note.
        if earlier is None or (earlier.by_name_alone and not by_name_alone):
            found[(number, note)] = ForbiddenLink(number, line.strip(), note, by_name_alone)

    def _named(self, name: str, written: str) -> tuple[PurePosixPath | None, bool]:
        """
        The note of this name that `written`, the text that ends with the name, means, and whether it gives the
        name without a folder. Behind a folder that is not the note's own, the name is another file's. Both
        arguments are in the form `_key` gives, with '/' between folders.

        Examples, for the note 'private/Plan.md':
            ('plan', 'see ../plan') -> (the note, True)
            ('plan', '../private/plan') -> (the note, False)
            ('plan', 'docs/plan') -> (None, False)
        """
        notes = self._by_name.get(name, [])
        for note in notes:
            if note.parent.name and written.endswith(f"{_key(note.parent.name)}/{name}"):
                return note, False
        before = written[:len(written) - len(name)]
        folder = _FOLDER_START_RE.split(before[:-1].rsplit('/', 1)[-1])[-1] if before.endswith('/') else ''
        if notes and folder in ('', '.', '..'):
            return notes[0], True
        return None, False


def _key(text: str) -> str:
    """The form in which a name and a link to it meet: one Unicode spelling of each letter and space, in no case."""
    return unicodedata.normalize('NFKC', text).casefold()


def _spellings(text: str) -> set[str]:
    """
    The ways a written name or path may be meant, each in the form `_key` gives with one '/' between folders: as it
    stands, with its percent-encoding read ('Secret%20plan'), and with its Markdown escapes dropped ('Secret\\_plan').
    """
    decoded = urllib.parse.unquote(text)
    spellings = {text, decoded, _MARKDOWN_ESCAPE_RE.sub(r'\1', text), _MARKDOWN_ESCAPE_RE.sub(r'\1', decoded)}
    return {_PATH_SEPARATORS_RE.sub('/', _key(spelling)) for spelling in spellings}
