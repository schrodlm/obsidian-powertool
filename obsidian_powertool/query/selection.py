"""Choosing notes: by tag, by folder, by what a front matter field says, by when they changed, and by being orphans."""

import datetime
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.vault import Vault, VaultNote


@dataclass(frozen=True)
class Condition:
    """What one front matter field must say. `value` None asks for any value, and '' for none at all."""
    field: str
    value: str | None

    @classmethod
    def parse(cls, text: str) -> "Condition":
        """
        A condition as it is typed on the command line.

        Examples:
            'state=shaky' -> the field says 'shaky', or lists it
            'state='      -> the note does not set the field
            'state'       -> the note sets the field to anything
        """
        field, separator, value = text.partition('=')
        if not field.strip():
            raise VaultError(f"A condition starts with a field's name, as in 'state=shaky': '{text}'")
        return cls(field.strip(), value.strip() if separator else None)

    def holds(self, note: VaultNote) -> bool:
        values = note.values_of(self.field)
        if self.value is None:
            return bool(values)
        if self.value == '':
            return not values
        return any(value.lower() == self.value.lower() for value in values)


_SPAN_RE = re.compile(r'(?P<count>\d+)(?P<unit>[hdw])')
# Python versions differ in which other spellings of a date they read, so only this one is taken.
_DAY_RE = re.compile(r'\d{4}-\d{2}-\d{2}')
_SPAN_UNITS = {'h': datetime.timedelta(hours=1), 'd': datetime.timedelta(days=1), 'w': datetime.timedelta(weeks=1)}


def changed_since(text: str, now: datetime.datetime) -> datetime.datetime:
    """
    The moment a typed span of time reaches back to, or the start of a typed day.

    Examples, at noon of 2026-12-08: '24h' -> noon of 2026-12-07, '7d' -> noon of 2026-12-01, '2w' -> noon of
    2026-11-24, '2026-12-01' -> midnight before 2026-12-01

    Raises:
        VaultError: when the text is neither.
    """
    typed = text.strip().lower()
    refusal = VaultError(f"Give a span of time as '24h', '7d' or '2w', or a day as '2026-12-01': '{text}'")
    span = _SPAN_RE.fullmatch(typed)
    if span:
        try:
            return now - int(span.group('count')) * _SPAN_UNITS[span.group('unit')]
        except OverflowError:
            raise refusal from None
    if not _DAY_RE.fullmatch(typed):
        raise refusal
    try:
        return datetime.datetime.combine(datetime.date.fromisoformat(typed), datetime.time.min)
    except ValueError:
        raise refusal from None


def newest_first(notes: list[VaultNote]) -> list[VaultNote]:
    """The notes by when they changed, the latest first; notes changed at the same moment keep their order."""
    return sorted(notes, key=lambda note: note.changed, reverse=True)


@dataclass(frozen=True)
class Selection:
    """
    The notes a query is about: those in a folder that carry every tag, meet every condition, changed no earlier
    than a moment, and, when only orphans are asked for, that no other note links to.
    """
    tags: tuple[str, ...] = ()
    conditions: tuple[Condition, ...] = ()
    folder: PurePosixPath | None = None
    changed_since: datetime.datetime | None = None
    only_orphans: bool = False

    def of(self, vault: Vault) -> list[VaultNote]:
        """
        The vault's notes the selection holds.

        Raises:
            VaultError: when no note of the vault lies in the selection's folder, so a mistyped folder is not read
                as a folder without matches.
        """
        if self.folder is not None and not vault.has_folder(self.folder):
            raise VaultError(f"The vault has no notes in a folder '{self.folder}'.")
        return [note for note in vault.notes if self._holds(note, vault)]

    def _holds(self, note: VaultNote, vault: Vault) -> bool:
        return (
            (self.folder is None or note.path.is_relative_to(self.folder))
            and all(note.has_tag(tag) for tag in self.tags)
            and all(condition.holds(note) for condition in self.conditions)
            and (self.changed_since is None or note.changed >= self.changed_since)
            and (not self.only_orphans or not vault.linking_to(note))
        )
