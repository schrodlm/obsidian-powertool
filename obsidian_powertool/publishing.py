"""Which notes are published."""

from obsidian_powertool.front_matter import FrontMatter


def is_draft(front_matter: FrontMatter) -> bool:
    """A draft is a note marked `draft: true`."""
    return front_matter.get('draft') is True


def is_placeholder(front_matter: FrontMatter) -> bool:
    """A placeholder is a note with nothing below its front matter."""
    return not front_matter.body.strip()


def is_published(content: str) -> bool:
    """A note is published unless it is a draft or a placeholder."""
    front_matter = FrontMatter(content)
    return not is_draft(front_matter) and not is_placeholder(front_matter)
