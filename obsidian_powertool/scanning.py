"""Reading a note: find the structures the tool acts on, each with its place in the text."""

import re
from pathlib import Path
from dataclasses import dataclass

_FRONT_MATTER_RE = re.compile(r'^---\s*\n(?P<raw>.*?)\n---\s*\n', re.DOTALL)
_FENCE_RE = re.compile(r'^[ \t]*(?P<marks>`{3,}|~{3,})(?P<info>.*)')
# The languages of a fenced Dataview query.
_DATAVIEW_LANGUAGES = {'dataview', 'dataviewjs'}
_HEADING_RE = re.compile(r'^#{1,6}[ \t]+(?P<text>.*?)[ \t]*#*[ \t]*$')
# A line with its end. Only a line feed ends a line, as in Markdown; `str.splitlines` also splits at a form feed and at
# the separators Unicode adds.
_LINE_RE = re.compile(r'[^\n]*\n|[^\n]+')
# What opens a list item, with the indentation before it: '- ', '* ', '+ ', '1. ' or '1) '.
LIST_MARKER = r'[ \t]*(?:[-*+]|\d+[.)])[ \t]+'
# Inline code may wrap lines but, like a paragraph, never crosses a blank line.
_INLINE_CODE_RE = re.compile(r'(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).)*?(?<!`)(?P=ticks)(?!`)', re.DOTALL)
_WIKILINK_RE = re.compile(r'(?P<bang>!?)\[\[(?P<inner>[^\]\[]+)\]\]')
_MARKDOWN_LINK_RE = re.compile(r'(?P<bang>!?)\[(?P<text>[^\]]*)\]\((?P<url>[^)]+)\)')
_SIZE_RE = re.compile(r'^(?P<width>\d+)(?:x(?P<height>\d+))?$')
# The file types Obsidian embeds as files rather than notes: images, audio, video and PDF.
_EMBEDDED_FILE_TYPES = {
    '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.svg', '.webp', '.avif',
    '.mp3', '.wav', '.m4a', '.ogg', '.3gp', '.flac', '.webm', '.mp4', '.ogv', '.mov', '.mkv', '.pdf',
}
# An inline tag, #topic or #area/topic, at the start of a line or after a space.
_TAG_RE = re.compile(r'(?:(?<=\s)|^)#(?P<name>[\w/-]+)', re.MULTILINE)
# An Obsidian comment, %%hidden%%, which may span lines.
_COMMENT_RE = re.compile(r'%%.*?%%', re.DOTALL)
# An Obsidian highlight, ==text==, on one line, its text neither starting nor ending with a space.
_HIGHLIGHT_RE = re.compile(r'==(?=\S)[^\n]*?(?<=\S)==')


@dataclass(frozen=True)
class Span:
    """Where a structure sits in the note: character offsets, and the 1-based line and column of its start."""
    start: int
    end: int
    line: int
    column: int


@dataclass(frozen=True)
class Heading:
    span: Span
    level: int
    text: str


@dataclass(frozen=True)
class WikiLink:
    """A link to a note, `[[note#heading|text]]`; `raw` is everything between the brackets."""
    span: Span
    raw: str
    note: str
    heading: str
    display: str | None


@dataclass(frozen=True)
class Embed:
    """An embed, `![[name|alt|300x200]]`."""
    span: Span
    raw: str
    target: str
    alt: str | None
    width: str | None
    height: str | None


@dataclass(frozen=True)
class MarkdownLink:
    span: Span
    text: str
    url: str


@dataclass(frozen=True)
class MarkdownImage:
    span: Span
    alt: str
    url: str


@dataclass(frozen=True)
class CodeRegion:
    """A fenced code block or an inline code span; nothing inside it is a structure."""
    span: Span


@dataclass(frozen=True)
class Comment:
    """An Obsidian comment, `%%hidden%%`; nothing inside it is a structure, and it is never published."""
    span: Span


@dataclass(frozen=True)
class DataviewBlock:
    """A fenced Dataview query (```dataview), a live view of other notes that only Obsidian runs; it is never published."""
    span: Span


@dataclass(frozen=True)
class HighlightMark:
    """One of the two `==` around an Obsidian highlight, `==text==`, which a page writes as bold; the text between them
    is ordinary text."""
    span: Span


@dataclass(frozen=True)
class Tag:
    """An inline tag, `#topic`; `name` is the tag without its `#`."""
    span: Span
    name: str


@dataclass(frozen=True)
class ScannedNote:
    """A note split into its front matter and body, with the body's structures in the order they appear.

    Spans are offsets into `body`; their lines count from the first line of the note itself.
    """
    front_matter: str | None
    body: str
    body_line: int
    headings: list[Heading]
    links: list[WikiLink]
    embeds: list[Embed]
    markdown_links: list[MarkdownLink]
    markdown_images: list[MarkdownImage]
    code: list[CodeRegion]
    comments: list[Comment]
    highlight_marks: list[HighlightMark]
    dataview_blocks: list[DataviewBlock]
    tags: list[Tag]

    @property
    def replaceable(self) -> list[WikiLink | Embed | MarkdownImage | Comment | HighlightMark | DataviewBlock]:
        """The structures a page may rewrite, in text order."""
        structures = [*self.links, *self.embeds, *self.markdown_images, *self.comments, *self.highlight_marks,
                      *self.dataview_blocks]
        return sorted(structures, key=lambda structure: structure.span.start)


def split_front_matter(content: str) -> tuple[str | None, str]:
    """The raw YAML between the opening and closing `---` at the very top of a note, and the body below it."""
    match = _front_matter_match(content)
    if not match:
        return None, content
    return match.group('raw'), content[match.end():]


def front_matter_span(content: str) -> tuple[int, int] | None:
    """Where the raw YAML of a note's front matter starts and ends in its content, or None when it has none."""
    match = _front_matter_match(content)
    return match.span('raw') if match else None


def _front_matter_match(content: str) -> re.Match | None:
    return _FRONT_MATTER_RE.match(content) if content.startswith('---') else None


def scan(content: str) -> ScannedNote:
    """Read a note once and record every structure the tool acts on."""
    front_matter, body = split_front_matter(content)
    body_line = content[:len(content) - len(body)].count('\n') + 1
    return scan_body(body, front_matter=front_matter, body_line=body_line)


def scan_body(body: str, front_matter: str | None = None, body_line: int = 1) -> ScannedNote:
    """Record the structures of a note's body, already separated from its front matter."""
    locate = _Locator(body, body_line)

    fenced, headings, dataview_blocks = _scan_lines(body, locate)
    inline_code = [
        CodeRegion(locate(match.start(), match.end()))
        for match in _INLINE_CODE_RE.finditer(body)
        if not _inside(match.start(), fenced)
    ]
    code = sorted([*fenced, *inline_code], key=lambda region: region.span.start)
    comments = [
        Comment(locate(match.start(), match.end()))
        for match in _COMMENT_RE.finditer(body)
        if not _inside(match.start(), code)
    ]
    # Nothing inside code or a comment is a structure.
    hidden = [*code, *comments]
    headings = [heading for heading in headings if not _inside(heading.span.start, comments)]
    dataview_blocks = [block for block in dataview_blocks if not _inside(block.span.start, comments)]

    links, embeds = [], []
    for match in _WIKILINK_RE.finditer(body):
        if _inside(match.start(), hidden):
            continue
        span = locate(match.start(), match.end())
        inner = match.group('inner')
        if match.group('bang') and not _embeds_a_note(inner):
            embeds.append(_embed(span, inner))
        else:
            # A note embed, ![[Other note]], shows another note inline; a page links to it instead.
            links.append(_wikilink(span, inner))

    markdown_links, markdown_images = [], []
    for match in _MARKDOWN_LINK_RE.finditer(body):
        if _inside(match.start(), hidden):
            continue
        span = locate(match.start(), match.end())
        if match.group('bang'):
            markdown_images.append(MarkdownImage(span, match.group('text'), match.group('url')))
        elif match.group('text'):
            markdown_links.append(MarkdownLink(span, match.group('text'), match.group('url')))

    # A highlight's marks are replaced around the text, so neither may sit inside a link the page rewrites whole, and
    # a highlight that is already bold inside (==**x**==) would become '****x****', so it stays as written.
    rewritten = [*links, *embeds, *markdown_links, *markdown_images]
    highlight_marks = []
    for match in _HIGHLIGHT_RE.finditer(body):
        marks = [(match.start(), match.start() + 2), (match.end() - 2, match.end())]
        text = match.group()[2:-2]
        if text.startswith('*') or text.endswith('*'):
            continue
        if not any(_inside(start, [*hidden, *rewritten]) for start, _ in marks):
            highlight_marks += [HighlightMark(locate(start, end)) for start, end in marks]

    tags = [
        Tag(locate(match.start(), match.end()), match.group('name').rstrip('/'))
        for match in _TAG_RE.finditer(body)
        if _is_tag_name(match.group('name')) and not _inside(match.start(), [*hidden, *rewritten])
    ]

    return ScannedNote(
        front_matter=front_matter,
        body=body,
        body_line=body_line,
        headings=headings,
        links=links,
        embeds=embeds,
        markdown_links=markdown_links,
        markdown_images=markdown_images,
        code=code,
        comments=comments,
        highlight_marks=highlight_marks,
        dataview_blocks=dataview_blocks,
        tags=tags,
    )


def _scan_lines(body: str, locate: "_Locator") -> tuple[list[CodeRegion], list[Heading], list[DataviewBlock]]:
    """Fenced code blocks, the Dataview queries among them, and headings: the structures that occupy whole lines."""
    fenced, headings, dataview_blocks = [], [], []
    fence_start = None
    fence_marks = ''
    fence_language = ''
    offset = 0
    for line in _LINE_RE.findall(body):
        text = line.rstrip('\r\n')
        fence = _FENCE_RE.match(text)
        if fence and fence_start is None:
            fence_start = offset
            fence_marks = fence.group('marks')
            fence_language = fence.group('info').strip().split(' ')[0].lower()
        elif fence and _closes(fence, fence_marks):
            span = locate(fence_start, offset + len(text))
            fenced.append(CodeRegion(span))
            if fence_language in _DATAVIEW_LANGUAGES:
                dataview_blocks.append(DataviewBlock(span))
            fence_start = None
        elif fence_start is None:
            heading = _HEADING_RE.match(text)
            if heading:
                level = len(text) - len(text.lstrip('#'))
                headings.append(Heading(locate(offset, offset + len(text)), level, heading.group('text')))
        offset += len(line)
    if fence_start is not None:
        # An unclosed fence runs to the end of the note, as in Obsidian.
        span = locate(fence_start, len(body))
        fenced.append(CodeRegion(span))
        if fence_language in _DATAVIEW_LANGUAGES:
            dataview_blocks.append(DataviewBlock(span))
    return fenced, headings, dataview_blocks


def _closes(fence: re.Match, opening_marks: str) -> bool:
    """
    Whether a fence line ends the code that `opening_marks` opened: it is made of the same character, is at least as
    long, and names no language. Any other fence line is part of the code, which is how four backticks hold three.
    """
    marks = fence.group('marks')
    return marks[0] == opening_marks[0] and len(marks) >= len(opening_marks) and not fence.group('info').strip()


def _wikilink(span: Span, inner: str) -> WikiLink:
    """
    A wikilink, from the text between its brackets.

    Examples:
        'tmux#Prefix key|the prefix' -> note 'tmux', heading 'Prefix key', display 'the prefix'
        'MFF#Exams#Dates'            -> note 'MFF', heading 'Dates', no display
        '#Prefix key'                -> no note: a heading of the linking note itself
    """
    parts = [part.strip() for part in inner.split('|')]
    note, _, subpath = parts[0].partition('#')
    # A nested subpath (#H1#H2) names its innermost heading last.
    heading = subpath.split('#')[-1].strip()
    # A block reference (#^abc123) names one paragraph, which no page can point at: the link points at the note.
    if heading.startswith('^'):
        heading = ''
    display = parts[1] if len(parts) > 1 else None
    return WikiLink(span, inner, note.strip(), heading, display)


def names_a_file(target: str) -> bool:
    """
    Whether a link or embed target names a file rather than a note: it ends in one of the file types Obsidian embeds.

    Examples: 'a.png' -> True, 'Other note' -> False, 'Version 2.0 notes' -> False
    """
    return Path(target).suffix.lower() in _EMBEDDED_FILE_TYPES


def _embeds_a_note(inner: str) -> bool:
    """
    Whether an embed shows a note rather than a file, judged by its target before any heading.

    Examples: 'Other note' -> True, 'a.png|200' -> False
    """
    return not names_a_file(inner.split('|')[0].split('#')[0].strip())


def _is_tag_name(name: str) -> bool:
    """Obsidian needs a tag to hold something other than digits: '#y1984' and '#1984_' are tags, '#1984' is not."""
    holds_a_word_character = any(character.isalnum() or character == '_' for character in name)
    only_digits = all(character.isdigit() or character == '/' for character in name)
    return holds_a_word_character and not only_digits and '//' not in name


def _embed(span: Span, inner: str) -> Embed:
    """
    An embed, from the text between its brackets: a part that is a size is the size, any other part the alt text.

    Examples:
        'a.png|Flow|200x100' -> target 'a.png', alt 'Flow', width '200', height '100'
        'a.png|200'          -> target 'a.png', no alt, width '200'
    """
    parts = [part.strip() for part in inner.split('|')]
    alt = width = height = None
    for part in parts[1:]:
        size = _SIZE_RE.match(part)
        if size:
            width, height = size.group('width'), size.group('height')
        else:
            alt = part
    return Embed(span, inner, parts[0], alt, width, height)


def _inside(offset: int, regions: list) -> bool:
    """Whether an offset falls within one of the regions, each anything with a span."""
    return any(region.span.start <= offset < region.span.end for region in regions)


class _Locator:
    """Turns character offsets in the body into spans with lines and columns counted in the whole note."""

    def __init__(self, body: str, first_line: int):
        self._line_starts = [0] + [index + 1 for index, char in enumerate(body) if char == '\n']
        self._first_line = first_line

    def __call__(self, start: int, end: int) -> Span:
        line_index = self._line_index(start)
        return Span(start, end, self._first_line + line_index, start - self._line_starts[line_index] + 1)

    def _line_index(self, offset: int) -> int:
        low, high = 0, len(self._line_starts) - 1
        while low < high:
            middle = (low + high + 1) // 2
            if self._line_starts[middle] <= offset:
                low = middle
            else:
                high = middle - 1
        return low
