"""Which notes are published: every note but a placeholder and those a rule holds back."""

from pathlib import Path

import pytest

from obsidian_powertool.errors import ConfigError
from obsidian_powertool.front_matter import FrontMatter
from obsidian_powertool.paths import ObsidianPath
from obsidian_powertool.publishing import DRAFT, LinkPolicy, is_draft, is_held_back, is_placeholder, is_published, never_publish_rule

VAULT = Path("/vault")
NOTE = VAULT / "notes" / "Hello.md"


@pytest.fixture(autouse=True)
def configure_root():
    ObsidianPath.configure_root(VAULT)


def held_back(entry: dict, content: str, note_file: Path = NOTE) -> bool:
    """Whether the rule of a config entry holds back a note with this content."""
    return is_held_back(note_file, content, (never_publish_rule(entry | {"links": "error"}),))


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
    def test_a_note_with_text_that_no_rule_holds_back_is_published(self):
        assert is_published(NOTE, "---\ntags: [a]\n---\nText", (DRAFT,))

    def test_a_draft_and_a_placeholder_are_not(self):
        assert not is_published(NOTE, "---\ndraft: true\n---\nText", (DRAFT,))
        assert not is_published(NOTE, "---\ntags: [a]\n---\n", (DRAFT,))

    def test_a_note_one_of_several_rules_holds_back_is_not(self):
        rules = (DRAFT, never_publish_rule({"front_matter": {"tags": "work"}, "links": "error"}))
        assert not is_published(NOTE, "---\ntags: [work]\n---\nText", rules)


class TestFolderRule:
    PRIVATE = {"folder": "private"}

    def test_holds_back_every_note_below_its_folder(self):
        assert held_back(self.PRIVATE, "Text", VAULT / "private" / "Plan.md")
        assert held_back(self.PRIVATE, "Text", VAULT / "private" / "work" / "Plan.md")

    def test_leaves_notes_elsewhere_alone(self):
        assert not held_back(self.PRIVATE, "Text", VAULT / "notes" / "Plan.md")
        assert not held_back(self.PRIVATE, "Text", VAULT / "private notes" / "Plan.md")

    def test_holds_back_a_note_elsewhere_that_is_a_link_to_a_note_below_its_folder(self, tmp_path):
        ObsidianPath.configure_root(tmp_path)
        (tmp_path / "private").mkdir()
        (tmp_path / "notes").mkdir()
        (tmp_path / "private" / "Plan.md").write_text("Text")
        (tmp_path / "notes" / "Plan.md").symlink_to(tmp_path / "private" / "Plan.md")
        assert held_back(self.PRIVATE, "Text", tmp_path / "notes" / "Plan.md")


class TestFieldRule:
    INTERNAL = {"front_matter": {"audience": "internal"}}
    SECRET = {"front_matter": {"secret": True}}

    def test_holds_back_a_note_whose_field_says_the_value(self):
        assert held_back(self.INTERNAL, "---\naudience: internal\n---\nText")

    def test_holds_back_a_note_whose_field_lists_the_value(self):
        assert held_back(self.INTERNAL, "---\naudience: [public, internal]\n---\nText")

    def test_leaves_a_note_alone_when_the_field_is_unset_or_says_something_else(self):
        assert not held_back(self.INTERNAL, "Text")
        assert not held_back(self.INTERNAL, "---\naudience: public\n---\nText")
        assert not held_back(self.INTERNAL, "---\naudience: Internal\n---\nText")

    def test_a_truth_value_is_not_the_text_that_spells_it(self):
        assert held_back(self.SECRET, "---\nsecret: true\n---\nText")
        assert not held_back(self.SECRET, "---\nsecret: 'true'\n---\nText")
        assert not held_back(self.SECRET, "---\nsecret: 1\n---\nText")

    def test_a_field_indented_with_a_tab_still_counts(self):
        assert held_back(self.SECRET, "---\nmeta:\n\tkept: yes\nsecret: true\n---\nText")

    def test_a_byte_order_mark_before_the_front_matter_does_not_hide_the_field(self):
        assert held_back(self.SECRET, "\ufeff---\nsecret: true\n---\nText")


class TestTagRule:
    WORK = {"front_matter": {"tags": "work"}}

    def test_holds_back_a_note_tagged_in_its_front_matter(self):
        assert held_back(self.WORK, "---\ntags: [embedded, work]\n---\nText")
        assert held_back(self.WORK, "---\ntags: work, embedded\n---\nText")

    def test_holds_back_a_note_tagged_under_tag_or_a_capital_letter(self):
        assert held_back(self.WORK, "---\ntag: work\n---\nText")
        assert held_back(self.WORK, "---\nTags: [work]\n---\nText")

    def test_holds_back_a_note_tagged_in_its_text(self):
        assert held_back(self.WORK, "Text about #work things\n")

    def test_holds_back_a_note_with_a_tag_nested_below_it_in_any_case(self):
        assert held_back(self.WORK, "---\ntags: [Work/printer]\n---\nText")
        assert held_back(self.WORK, "Text #WORK/printer\n")

    @pytest.mark.parametrize("text", ["`#work`", "%%#work%%", "(#work)", "[[x|#work]]", "```\n#work\n```"])
    def test_holds_back_a_note_with_the_tag_written_where_obsidian_shows_none(self, text):
        assert held_back(self.WORK, f"Text {text}\n")

    @pytest.mark.parametrize("tags", ["[[work]]", "{work: 1}", "[{area: [work]}]"])
    def test_holds_back_a_note_with_the_tag_nested_in_its_front_matter(self, tags):
        assert held_back(self.WORK, f"---\ntags: {tags}\n---\nText")

    def test_leaves_a_note_with_other_tags_alone(self):
        assert not held_back(self.WORK, "---\ntags: [workshop]\n---\nText #homework, home#work and [x](page#work)\n")


class TestRuleFromConfig:
    def test_a_rule_says_what_links_to_its_notes_become(self):
        assert never_publish_rule({"folder": "private", "links": "text"}).links is LinkPolicy.TEXT
        assert never_publish_rule({"folder": "private", "links": "error"}).links is LinkPolicy.ERROR

    @pytest.mark.parametrize("entry", [
        {"folder": "private"},
        {"folder": "private", "links": "hide"},
        {"links": "error"},
        {"folder": "private", "front_matter": {"draft": True}, "links": "error"},
        {"folder": "", "links": "error"},
        {"folder": "/elsewhere", "links": "error"},
        {"front_matter": {"draft": True, "secret": True}, "links": "error"},
        {"front_matter": {"tags": ["a", "b"]}, "links": "error"},
        {"front_matter": {"tags": True}, "links": "error"},
        {"front_matter": "draft", "links": "error"},
        {"folder": "private", "links": "error", "link": "text"},
        "private",
    ])
    def test_an_entry_that_is_no_rule_raises(self, entry):
        with pytest.raises(ConfigError, match="never_publish"):
            never_publish_rule(entry)
