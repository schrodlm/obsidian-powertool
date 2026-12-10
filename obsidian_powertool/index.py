"""The index: what a run knows about every published note before it writes any page."""

from dataclasses import dataclass, field
from pathlib import Path

from obsidian_powertool.config import Config
from obsidian_powertool.errors import ConversionError
from obsidian_powertool.front_matter import read_front_matter
from obsidian_powertool.headings import HeadingAnchors
from obsidian_powertool.images import local_image_name
from obsidian_powertool.mapping import Mapping, most_specific_folder
from obsidian_powertool.naming import slugify
from obsidian_powertool.paths import ObsidianPath
from obsidian_powertool.processors import Processor
from obsidian_powertool.forbidden_links import ForbiddenLink, UnlinkableNotes
from obsidian_powertool.publishing import LinkPolicy, is_held_back, is_published
from obsidian_powertool import scanning
from obsidian_powertool.scanning import Embed, MarkdownImage, WikiLink


@dataclass(frozen=True)
class Page:
    """Where a note is published: its slugified path below its mapping's site folder, and how its addresses start."""
    # Before the site generator's own naming, such as Jekyll's date in front of a post: 'moje-projekty/first-entry.md'.
    neutral_path: Path
    start: str


@dataclass(frozen=True)
class IndexedFrontMatter:
    """A note's front matter as its page is written, with tabs in the YAML read as spaces."""
    # The YAML exactly as the note has it, or None when the note has no front matter.
    yaml: str | None
    # The parsed fields; empty when there are none or the YAML does not parse.
    values: dict
    # Why the YAML does not parse, or None when it does.
    error: str | None


@dataclass(frozen=True)
class ImageReference:
    """A vault image a note shows: its name in the vault's image folder, the line that shows it, and whether the file is there."""
    name: str
    line: int
    exists: bool


@dataclass(frozen=True)
class IndexedNote:
    """A published note as the checks, other notes and its writer see it: its names, front matter, headings and references, but not its text."""
    source: Path
    mapping: Mapping
    # None when the note's name has no letters or digits to build a slug from.
    page: Page | None
    front_matter: IndexedFrontMatter
    anchors: HeadingAnchors
    links: list[WikiLink]
    # Images on the web are not the vault's, and are left out.
    images: list[ImageReference]
    # The line of each Dataview query, which the page leaves out.
    dataview_lines: list[int] = field(default_factory=list)
    # Where the note names a held-back note that may not be linked.
    forbidden_links: list[ForbiddenLink] = field(default_factory=list)

    def page_path(self, processor: Processor) -> Path:
        """
        The page's path below its mapping's site folder, named by the processor.

        Example: 'publish/posts/Turing Machine.md' with 'layout: post' and 'date: 2024-12-20' -> '2024-12-20-turing-machine.md'

        Raises:
            ValueError: if the front matter lacks what the convention needs.
        """
        return processor.page_path(self.page.neutral_path, self.front_matter.values)


@dataclass(frozen=True)
class MappingFolders:
    """Which of a mapping's vault folders are missing, and whether its site folder exists."""
    mapping: Mapping
    missing_sources: tuple[ObsidianPath, ...]
    destination_exists: bool

    @property
    def any_source_exists(self) -> bool:
        return len(self.missing_sources) < len(self.mapping.sources)


class NoteIndex:
    """Every published note, found by the name a link gives it, every note that could not be read, and the mapped folders."""

    def __init__(self, notes: list[IndexedNote], unreadable: dict[Path, str] | None = None,
                 folders: list[MappingFolders] | None = None):
        self.notes = notes
        # Why each unreadable note could not be read.
        self.unreadable = unreadable or {}
        self.folders = folders or []
        # Exact names and lowercased names share one table; a later note replaces an earlier one under the same key.
        self._by_name: dict[str, IndexedNote] = {}
        for note in notes:
            if note.page is None:
                continue
            self._by_name[note.source.stem] = note
            self._by_name[note.source.stem.lower()] = note

    def __len__(self) -> int:
        return len(self.notes)

    def find(self, name: str) -> IndexedNote | None:
        """The note a link names, matched by its exact name first and then case-insensitively, or None."""
        return self._by_name.get(name) or self._by_name.get(name.lower())

    def notes_in(self, mapping: Mapping) -> list[IndexedNote]:
        return [note for note in self.notes if note.mapping == mapping]


def build_index(config: Config, processor: Processor) -> NoteIndex:
    """
    Read every published note of every mapping into the index, each note once: a note belongs to the most specific
    mapped vault folder that holds it, so mapping 'uni' and 'uni/master/courses' indexes each course once.

    Example: 'notes/2PC.md' is indexed with url '/notes/2pc.html', found by '2PC' or '2pc'.
    """
    notes = []
    unreadable = {}
    folders = []
    mapped = [source for mapping in config.source_mappings for source in mapping.sources]
    unlinkable = _unlinkable_notes(config)

    for mapping in config.source_mappings:
        mapping : Mapping
        missing = tuple(source for source in mapping.sources if not source.exists())
        folders.append(MappingFolders(mapping, missing, mapping.destination.exists()))

        for source in mapping.sources:
            if source in missing:
                continue
            for md_file in source.rglob("*.md"):
                if most_specific_folder(md_file, mapped) != source:
                    continue
                try:
                    content = md_file.read_text(encoding='utf-8')
                except Exception as e:
                    unreadable[md_file] = str(e)
                    continue
                if is_published(md_file, content, config.never_publish):
                    notes.append(_index_note(md_file, content, mapping, config, processor, unlinkable))

    return NoteIndex(notes, unreadable, folders)


def _unlinkable_notes(config: Config) -> UnlinkableNotes:
    """
    Every note of the vault, mapped or not, held back by a rule whose links are an error. The vault is walked only
    when the config has such a rule.
    """
    rules = tuple(rule for rule in config.never_publish if rule.links is LinkPolicy.ERROR)
    held_back = []
    for md_file in sorted(config.obsidian_root.rglob("*.md")) if rules else []:
        try:
            content = md_file.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            # A folder rule needs no content, so an unreadable note below such a folder is still held back.
            content = ''
        if is_held_back(md_file, content, rules):
            held_back.append(md_file)
    return UnlinkableNotes(config.obsidian_root, held_back)


def _index_note(md_file: Path, content: str, mapping: Mapping, config: Config, processor: Processor,
                unlinkable: UnlinkableNotes) -> IndexedNote:
    scanned = scanning.scan(content)
    fm = read_front_matter(content)
    return IndexedNote(
        source=md_file,
        mapping=mapping,
        page=_page(md_file, mapping, processor),
        front_matter=IndexedFrontMatter(yaml=scanned.front_matter, values=fm.metadata, error=fm.yaml_error),
        anchors=HeadingAnchors(scanned.body, processor.anchor_ids),
        links=scanned.links,
        images=_images([*scanned.embeds, *scanned.markdown_images], config),
        dataview_lines=[block.span.line for block in scanned.dataview_blocks],
        forbidden_links=unlinkable.links_in(content),
    )


def _images(references: list[Embed | MarkdownImage], config: Config) -> list[ImageReference]:
    images = []
    for reference in sorted(references, key=lambda reference: reference.span.start):
        name = local_image_name(reference)
        if name is not None:
            images.append(ImageReference(name, reference.span.line, (config.obsidian_image_dir / name).exists()))
    return images


def _page(md_file: Path, mapping: Mapping, processor: Processor) -> Page | None:
    try:
        output_slug = slugify(ObsidianPath(md_file))
    except ConversionError:
        return None
    neutral_path = mapping.subdirectory_for(md_file) / output_slug
    start = mapping.url if mapping.url is not None else processor.default_start(mapping.destination.name)
    return Page(neutral_path=neutral_path, start=start)
