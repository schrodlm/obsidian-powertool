"""A run: index every published note, check them all, and only then write the site, replacing its folders at once."""

from pathlib import Path

from obsidian_powertool.checks import checks_for, fix, validate
from obsidian_powertool.config import Config
from obsidian_powertool.front_matter import read_front_matter
from obsidian_powertool.index import IndexedNote, NoteIndex, build_index
from obsidian_powertool.links import NoteLinks
from obsidian_powertool.mapping import Mapping
from obsidian_powertool.problems import Problem
from obsidian_powertool.processors import Processor, processor_for
from obsidian_powertool.references import rewrite_references
from obsidian_powertool.staging import Staging


def run(config: Config) -> tuple[list[Problem], int]:
    """
    Convert the vault into the site, or with --validate only check it.

    Any error stops the run before the site is touched, and the site's folders are replaced only
    once every page is written.

    Returns:
        Tuple of (problems, number of published notes)
    """
    processor = processor_for(config)
    print("\nIndexing notes...")
    index = build_index(config, processor)
    print(f"Indexed {len(index)} notes")

    problems = validate(index, checks_for(config, processor))
    if config.fix_source:
        problems = fix(problems)
    if config.validate_only or any(problem.is_error for problem in problems):
        return problems, len(index)

    with Staging(config.output_root, replaced_folders(index, config)) as staging:
        write_site(index, processor, config, staging)
        staging.swap()
    return problems, len(index)


def replaced_folders(index: NoteIndex, config: Config) -> list[Path]:
    """
    The site folders a run replaces: the image folder, and each mapping's site folder.

    The site mirrors the vault, so a mapping whose vault folders are all gone replaces its site folder with an empty one.
    A mapping with none of its folders has nothing to replace.
    """
    folders = [config.output_image_dir.path]
    for mapping_folders in index.folders:
        if mapping_folders.any_source_exists or mapping_folders.destination_exists:
            folders.append(mapping_folders.mapping.destination.path)
    return folders


def write_site(index: NoteIndex, processor: Processor, config: Config, staging: Staging):
    """Write a page for every indexed note, and copy the images they show, into the staging folder."""
    for mapping in config.source_mappings:
        mapping : Mapping
        notes = index.notes_in(mapping)
        if not notes:
            continue
        print(f"\nProcessing: {', '.join(str(source) for source in mapping.sources)} -> {mapping.destination}")
        for number, note in enumerate(notes, start=1):
            write_page(note, index, processor, config, staging)
            print(f"Transferred {note.source.name}. [{number}/{len(notes)}]")


def write_page(note: IndexedNote, index: NoteIndex, processor: Processor, config: Config, staging: Staging):
    """Write the page of one checked note, named and linked from what the index holds about it."""
    page_file = note.mapping.destination.path / note.page_path(processor)
    dst = staging.path_for(page_file)
    dst.parent.mkdir(parents=True, exist_ok=True)

    fm = read_front_matter(note.source.read_text(encoding='utf-8'))
    # The title is the note's name, which the page's file name loses: "ABA problém" for aba-problem.md
    fm.add({'title': note.source.stem} | processor.front_matter_defaults())

    dst.write_text(fm.serialize(), encoding='utf-8')

    links = NoteLinks(index=index, own_anchors=note.anchors, page_file=page_file)
    rewrite_references(dst, config.obsidian_image_dir, config.output_image_dir,
                       staging.path_for(config.output_image_dir.path), links, processor)
