"""Rewriting one page: each Obsidian link, embed and Markdown image is handed to the links or images module, and
each Obsidian comment and Dataview query is removed, and each highlight written as bold."""

from pathlib import Path

from obsidian_powertool.images import rewrite_embed, rewrite_markdown_image
from obsidian_powertool.links import NoteLinks, rewrite_wikilink
from obsidian_powertool.paths import ObsidianPath, OutputPath
from obsidian_powertool.processors.base import Processor
from obsidian_powertool import scanning
from obsidian_powertool.scanning import Comment, DataviewBlock, Embed, HighlightMark, WikiLink


def rewrite_references(filepath: Path, src_dir: ObsidianPath, dest_dir: OutputPath, copy_dir: Path, links: NoteLinks,
                       processor: Processor):
    """
    Rewrite the links, embeds and Markdown images of the page at `filepath` for the site.

    Only the structures the scanner recognises are replaced; every other character, including
    anything inside code, passes through unchanged. Images are pointed at in `dest_dir` and copied into `copy_dir`,
    and links and images are written as `processor` writes them.
    """
    content = filepath.read_text(encoding='utf-8')
    note = scanning.scan(content)
    pieces = [content[:len(content) - len(note.body)]]
    position = 0
    for structure in note.replaceable:
        pieces.append(note.body[position:structure.span.start])
        original = note.body[structure.span.start:structure.span.end]
        if isinstance(structure, WikiLink):
            pieces.append(rewrite_wikilink(structure, links, processor))
        elif isinstance(structure, (Comment, DataviewBlock)):
            pieces.append('')
        elif isinstance(structure, HighlightMark):
            pieces.append('**')
        elif isinstance(structure, Embed):
            pieces.append(rewrite_embed(structure, src_dir, dest_dir, copy_dir, processor))
        else:
            pieces.append(rewrite_markdown_image(structure, original, src_dir, dest_dir, copy_dir, processor))
        position = structure.span.end
    pieces.append(note.body[position:])
    filepath.write_text("".join(pieces), encoding='utf-8')
