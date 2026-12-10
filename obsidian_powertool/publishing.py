"""Which notes are published, and the rules that hold a note back from the site."""

import re
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import Path

from obsidian_powertool.errors import ConfigError
from obsidian_powertool.front_matter import FrontMatter, read_front_matter
from obsidian_powertool.note_files import BYTE_ORDER_MARK
from obsidian_powertool.paths import ObsidianPath
from obsidian_powertool.tags import carries_tag, front_matter_tags


# '#topic' or '#area/topic' wherever it is written, unless it continues a word or another tag.
_WRITTEN_TAG_RE = re.compile(r'(?<![\w#/])#([\w/-]+)')


class LinkPolicy(Enum):
    """What a published note's link to a held-back note becomes: its plain text, or an error that stops the run."""
    TEXT = 'text'
    ERROR = 'error'


class Candidate:
    """A note as the never-publish rules see it: its file, its front matter and its tags."""

    def __init__(self, note_file: Path, content: str):
        self.note_file = Path(note_file)
        self._content = content.removeprefix(BYTE_ORDER_MARK)
        # Tabs in the YAML are read as spaces, as on the page, so a field indented with one still counts.
        self.front_matter = read_front_matter(self._content)

    @cached_property
    def tags(self) -> list[str]:
        """
        Every tag the note could be said to carry: those of its front matter's 'tags' or 'tag', however they are
        nested there, and every '#tag' in its text, also in code, in a comment or behind a bracket, where Obsidian
        shows none. A rule that holds notes back by tag would rather hold back one note too many.
        """
        named = [
            tag
            for field, value in self.front_matter.metadata.items()
            if str(field).lower() in ('tags', 'tag')
            for text in _texts_in(value)
            for tag in front_matter_tags(text)
        ]
        return [*named, *(match.group(1).rstrip('/') for match in _WRITTEN_TAG_RE.finditer(self._content))]


@dataclass(frozen=True)
class FolderRule:
    """Holds back every note below a vault folder, also one a link in another folder leads to."""
    folder: ObsidianPath
    links: LinkPolicy

    def holds_back(self, candidate: Candidate) -> bool:
        folder = Path(self.folder)
        return candidate.note_file.is_relative_to(folder) or candidate.note_file.resolve().is_relative_to(folder)


@dataclass(frozen=True)
class FieldRule:
    """
    Holds back every note whose front matter says a value in a field. A field that lists several values says each
    of them. The field 'tags' is read more widely than Obsidian reads tags: it also counts a tag written anywhere
    in the note's text, a tag nested below the value, and any case.
    """
    field: str
    value: object
    links: LinkPolicy

    def holds_back(self, candidate: Candidate) -> bool:
        if self.field == 'tags':
            return carries_tag(candidate.tags, self.value)
        own = candidate.front_matter.get(self.field)
        values = own if isinstance(own, list) else [own]
        # YAML's true is not the text 'true', and 1 is not true.
        return any(type(value) is type(self.value) and value == self.value for value in values)


NeverPublishRule = FolderRule | FieldRule

# A note marked `draft: true`: the rule every vault has.
DRAFT = FieldRule('draft', True, LinkPolicy.TEXT)


def never_publish_rule(entry) -> NeverPublishRule:
    """
    A rule from its config entry: a vault folder, or one front matter field with its value, and what links become.

    Examples:
        {folder: private, links: error}
        {front_matter: {tags: work}, links: error}
        {front_matter: {status: wip}, links: text}

    Raises:
        ConfigError: when the entry names no folder or field, names both, or 'links' is neither 'text' nor 'error'.
    """
    if not isinstance(entry, dict) or ('folder' in entry) == ('front_matter' in entry):
        raise ConfigError(
            f"A never_publish rule needs either 'folder: <vault folder>' or 'front_matter: {{<field>: <value>}}': {entry!r}"
        )
    unknown = sorted(str(key) for key in set(entry) - {'folder', 'front_matter', 'links'})
    if unknown:
        raise ConfigError(f"A never_publish rule does not know {', '.join(unknown)}: {entry!r}")
    policies = {policy.value: policy for policy in LinkPolicy}
    if entry.get('links') not in policies:
        raise ConfigError(f"A never_publish rule needs 'links: text' or 'links: error': {entry!r}")
    links = policies[entry['links']]

    if 'folder' in entry:
        if not isinstance(entry['folder'], str) or not entry['folder'].strip():
            raise ConfigError(f"A never_publish folder must be a vault folder's name: {entry!r}")
        try:
            return FolderRule(ObsidianPath(entry['folder']), links)
        except ValueError as error:
            raise ConfigError(f"A never_publish folder must be inside the vault: {entry!r}") from error

    fields = entry['front_matter']
    if not isinstance(fields, dict) or len(fields) != 1:
        raise ConfigError(f"A never_publish rule names one front matter field; write one rule per field: {entry!r}")
    (field, value), = fields.items()
    if not isinstance(field, str) or isinstance(value, (list, dict)) or value is None:
        raise ConfigError(f"A never_publish rule needs one field with one value: {entry!r}")
    if field == 'tags' and not isinstance(value, str):
        raise ConfigError(f"A never_publish tag must be text: {entry!r}")
    return FieldRule(field, value, links)


def _texts_in(value) -> list:
    """Every plain value of a front matter value, out of whatever lists and mappings hold it: {'work': [1, 'a']} -> ['work', 1, 'a']"""
    if isinstance(value, dict):
        return [text for key, inner in value.items() for text in (key, *_texts_in(inner))]
    if isinstance(value, list):
        return [text for inner in value for text in _texts_in(inner)]
    return [value]


def is_draft(front_matter: FrontMatter) -> bool:
    """A draft is a note marked `draft: true`."""
    return front_matter.get('draft') is True


def is_placeholder(front_matter: FrontMatter) -> bool:
    """A placeholder is a note with nothing below its front matter."""
    return not front_matter.body.strip()


def is_held_back(note_file: Path, content: str, rules: tuple[NeverPublishRule, ...]) -> bool:
    """Whether any of the rules holds back the note in `note_file` with this content."""
    candidate = Candidate(note_file, content)
    return any(rule.holds_back(candidate) for rule in rules)


def is_published(note_file: Path, content: str, rules: tuple[NeverPublishRule, ...]) -> bool:
    """A note is published unless a rule holds it back or it is a placeholder."""
    return not is_held_back(note_file, content, rules) and not is_placeholder(FrontMatter(content))
