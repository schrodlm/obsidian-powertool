"""The summary: a vault's notes counted by folder, by tag and by what the chosen fields say."""

from pathlib import PurePosixPath

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.settings import QuerySettings
from obsidian_powertool.query.summary import Group, summarize

NOTES = {
    "notes/CAN.md": "---\ntags: [embedded]\nstate: shaky\n---\nx",
    "notes/GPIO.md": "---\ntags: [embedded, stm32/hal]\n---\nx",
    "notes/RAFT.md": "---\ntags: [Distributed]\nstate: [Solid, reviewed]\n---\nx",
    "notes/empty.md": "",
    "logs/day.md": "---\ndraft: true\n---\nx",
    "About me.md": "---\ntags: [meta]\n---\n\nI write firmware.\n",
}


CZECH = "Proces, který si všimne, že koordinátor mlčí, se prohlásí za kandidáta, nebo je pomalý."
ENGLISH = "The leader is the one that the others agree on, and it sends the log to them."


def counts(groups: list[Group]) -> dict[str, int]:
    return {group.name: group.notes for group in groups}


class TestSummary:
    def test_the_vault_is_named_by_its_folder_and_counted_whole(self, read_vault):
        summary = summarize(read_vault(NOTES), QuerySettings())
        assert summary.root.name == "vault"
        assert summary.whole.notes == 6
        assert summary.placeholders == 1
        assert summary.drafts == 1

    def test_notes_are_counted_by_the_folder_in_the_root_largest_first(self, read_vault):
        summary = summarize(read_vault(NOTES), QuerySettings())
        assert list(counts(summary.folders).items()) == [("notes", 4), ("(root)", 1), ("logs", 1)]

    def test_notes_are_counted_under_every_tag_they_carry_and_the_tags_above_a_nested_one(self, read_vault):
        summary = summarize(read_vault(NOTES), QuerySettings())
        assert counts(summary.tags) == {
            "embedded": 2, "(no tag)": 2, "Distributed": 1, "meta": 1, "stm32": 1, "stm32/hal": 1,
        }

    def test_a_chosen_field_divides_the_whole_vault_and_every_group(self, read_vault):
        summary = summarize(read_vault(NOTES), QuerySettings(fields=("state",)))
        assert summary.whole.fields == {"state": {"reviewed": 1, "shaky": 1, "solid": 1, "(unset)": 4}}
        embedded = next(group for group in summary.tags if group.name == "embedded")
        assert embedded.fields == {"state": {"shaky": 1, "(unset)": 1}}

    def test_without_chosen_fields_nothing_is_divided(self, read_vault):
        assert summarize(read_vault(NOTES), QuerySettings()).whole.fields == {}

    def test_the_about_note_gives_its_text_below_the_front_matter(self, read_vault):
        summary = summarize(read_vault(NOTES), QuerySettings(about="about me"))
        assert summary.about.path == PurePosixPath("About me.md")
        assert summary.about.text == "I write firmware."

    def test_no_about_note_is_named_by_default(self, read_vault):
        assert summarize(read_vault(NOTES), QuerySettings()).about is None

    def test_an_about_note_the_vault_does_not_have_is_refused(self, read_vault):
        with pytest.raises(VaultError, match="No note is named 'Who am I'"):
            summarize(read_vault(NOTES), QuerySettings(about="Who am I"))

    def test_notes_whose_front_matter_or_text_cannot_be_read_are_listed(self, read_vault):
        summary = summarize(read_vault({"a.md": "---\ntags: [a\n---\nx", "b.md": b"\xff\xfe"}), QuerySettings())
        assert summary.invalid_front_matter == [PurePosixPath("a.md")]
        assert summary.unreadable == [PurePosixPath("b.md")]

    def test_notes_are_counted_by_the_language_they_are_written_in_the_most_used_first(self, read_vault):
        summary = summarize(read_vault({"a.md": ENGLISH, "b.md": CZECH, "c.md": CZECH, "short.md": "RAFT"}), QuerySettings())
        assert list(summary.languages.items()) == [("Czech", 2), ("English", 1)]

    def test_a_language_of_fewer_than_one_note_in_twenty_is_left_out(self, read_vault):
        notes = {f"note {number}.md": ENGLISH for number in range(20)}
        assert summarize(read_vault({**notes, "stray.md": CZECH}), QuerySettings()).languages == {"English": 20}

    def test_a_vault_of_notes_too_short_to_tell_names_no_language(self, read_vault):
        assert summarize(read_vault(NOTES), QuerySettings()).languages == {}
