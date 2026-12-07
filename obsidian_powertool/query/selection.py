"""Choosing notes: by tag, by folder, and by what a front matter field says."""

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


@dataclass(frozen=True)
class Selection:
    """The notes a query is about: those in a folder that carry every tag and meet every condition."""
    tags: tuple[str, ...] = ()
    conditions: tuple[Condition, ...] = ()
    folder: PurePosixPath | None = None

    def of(self, vault: Vault) -> list[VaultNote]:
        """
        The vault's notes the selection holds.

        Raises:
            VaultError: when no note of the vault lies in the selection's folder, so a mistyped folder is not read
                as a folder without matches.
        """
        if self.folder is not None and not vault.has_folder(self.folder):
            raise VaultError(f"The vault has no notes in a folder '{self.folder}'.")
        return [note for note in vault.notes if self._holds(note)]

    def _holds(self, note: VaultNote) -> bool:
        return (
            (self.folder is None or note.path.is_relative_to(self.folder))
            and all(note.has_tag(tag) for tag in self.tags)
            and all(condition.holds(note) for condition in self.conditions)
        )
