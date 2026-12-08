"""The summary: what a vault holds, counted by folder, by tag, by language and by what the chosen fields say."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from obsidian_powertool.query.languages import language_of
from obsidian_powertool.query.settings import QuerySettings
from obsidian_powertool.query.vault import Vault, VaultNote

# The place in a count of the notes that do not set the field.
UNSET = '(unset)'
# The place in a count of the notes directly in the vault's root, and of the notes without a tag.
_ROOT = '(root)'
_UNTAGGED = '(no tag)'
# A language told for a smaller share of the notes than this is more likely a misread note.
_LEAST_SHARE_OF_A_LANGUAGE = 0.05


@dataclass(frozen=True)
class Group:
    """Some of the vault's notes, such as those carrying one tag: how many, and how each chosen field divides them."""
    name: str
    notes: int
    # Field -> value -> how many notes say so. A note that lists two values is counted under both.
    fields: dict[str, dict[str, int]]


@dataclass(frozen=True)
class About:
    """The note that describes the vault or its owner, and its text below the front matter."""
    path: PurePosixPath
    text: str


@dataclass(frozen=True)
class Summary:
    root: Path
    whole: Group
    placeholders: int
    drafts: int
    # None when the vault's settings name no about note.
    about: About | None
    # The languages the notes are written in -> how many notes, the most used first. Notes too short to tell are
    # not counted.
    languages: dict[str, int]
    folders: list[Group]
    tags: list[Group]
    invalid_front_matter: list[PurePosixPath]
    unreadable: list[PurePosixPath]


def summarize(vault: Vault, settings: QuerySettings) -> Summary:
    """
    Count the vault's notes: all of them, then by the folder in the root that holds them, then by tag. A note with
    two tags is counted under both, and a nested tag also under each tag above it.

    Raises:
        VaultError: when the settings name an about note the vault does not have.
    """
    by_folder: dict[str, list[VaultNote]] = {}
    by_tag: dict[str, list[VaultNote]] = {}
    tag_names: dict[str, str] = {}
    for note in vault.notes:
        folder = note.path.parts[0] if len(note.path.parts) > 1 else _ROOT
        by_folder.setdefault(folder, []).append(note)
        for tag in _with_parents(note.tags) or (_UNTAGGED,):
            tag_names.setdefault(tag.lower(), tag)
            by_tag.setdefault(tag.lower(), []).append(note)

    about = None
    if settings.about is not None:
        note = vault.named(settings.about)
        about = About(note.path, vault.body(note).strip())

    return Summary(
        root=vault.root,
        whole=_group(vault.root.name, vault.notes, settings.fields),
        placeholders=sum(note.is_placeholder for note in vault.notes),
        drafts=sum(note.is_draft for note in vault.notes),
        about=about,
        languages=_languages(vault),
        folders=_largest_first(_group(name, notes, settings.fields) for name, notes in by_folder.items()),
        tags=_largest_first(_group(tag_names[key], notes, settings.fields) for key, notes in by_tag.items()),
        invalid_front_matter=[note.path for note in vault.notes if note.front_matter_error is not None],
        unreadable=sorted(vault.unreadable),
    )


def _languages(vault: Vault) -> dict[str, int]:
    told: Counter[str] = Counter()
    for note in vault.notes:
        language = language_of(vault.body(note))
        if language is not None:
            told[language] += 1
    fewest = _LEAST_SHARE_OF_A_LANGUAGE * sum(told.values())
    return {language: notes for language, notes in told.most_common() if notes >= fewest}


def _with_parents(tags: tuple[str, ...]) -> tuple[str, ...]:
    """Each tag and every tag it is nested below, once: ('area/topic',) -> ('area', 'area/topic')."""
    seen: dict[str, str] = {}
    for tag in tags:
        parts = tag.split('/')
        for depth in range(1, len(parts) + 1):
            name = '/'.join(parts[:depth])
            seen.setdefault(name.lower(), name)
    return tuple(seen.values())


def _group(name: str, notes: list[VaultNote], fields: tuple[str, ...]) -> Group:
    counts = {}
    for field in fields:
        values = Counter()
        for note in notes:
            values.update({value.lower() for value in note.values_of(field)} or {UNSET})
        # The values most notes share first, and the notes that say nothing last.
        ordered = sorted(values.items(), key=lambda item: (item[0] == UNSET, -item[1], item[0]))
        counts[field] = dict(ordered)
    return Group(name, len(notes), counts)


def _largest_first(groups) -> list[Group]:
    return sorted(groups, key=lambda group: (-group.notes, group.name.lower()))
