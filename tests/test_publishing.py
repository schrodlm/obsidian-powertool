"""Which notes are published: every note but a draft and a placeholder."""

from pathlib import Path

from obsidian_powertool.front_matter import FrontMatter
from obsidian_powertool.publishing import DRAFT, is_draft, is_placeholder, is_published

NOTE = Path("/vault/notes/Hello.md")


class TestDraft:
    def test_a_note_marked_draft_true_is_a_draft(self):
        assert is_draft(FrontMatter("---\ndraft: true\n---\nText"))

    def test_any_other_note_is_not(self):
        assert not is_draft(FrontMatter("---\ndraft: false\n---\nText"))
        assert not is_draft(FrontMatter("---\ndraft: 'true'\n---\nText"))
        assert not is_draft(FrontMatter("Text"))


class TestPlaceholder:
    def test_a_note_with_nothing_below_its_front_matter_is_a_placeholder(self):
        assert is_placeholder(FrontMatter("---\ntags: [a]\n---\n\n  \n"))
        assert is_placeholder(FrontMatter(""))

    def test_a_note_with_text_is_not(self):
        assert not is_placeholder(FrontMatter("---\ntags: [a]\n---\nText"))


class TestPublished:
    def test_a_note_with_text_that_is_no_draft_is_published(self):
        assert is_published(NOTE, "---\ntags: [a]\n---\nText", (DRAFT,))

    def test_a_draft_and_a_placeholder_are_not(self):
        assert not is_published(NOTE, "---\ndraft: true\n---\nText", (DRAFT,))
        assert not is_published(NOTE, "---\ntags: [a]\n---\n", (DRAFT,))
