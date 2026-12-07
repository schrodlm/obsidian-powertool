"""Choosing notes by tag, by folder and by what a front matter field says."""

from pathlib import PurePosixPath

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.selection import Condition, Selection

NOTES = {
    "notes/CAN.md": "---\ntags: [embedded]\nstate: Shaky\n---\nx",
    "notes/GPIO.md": "---\ntags: [embedded, stm32/hal]\n---\nx",
    "notes/RAFT.md": "---\ntags: [distributed]\nstate: solid\nreviewers: [Ann, Bob]\n---\nx",
    "logs/day.md": "x",
}


def names(selection: Selection, vault) -> list[str]:
    return [note.name for note in selection.of(vault)]


class TestCondition:
    def test_a_field_and_a_value_ask_for_that_value(self):
        assert Condition.parse("state=shaky") == Condition("state", "shaky")

    def test_a_field_and_nothing_after_the_sign_ask_for_no_value(self):
        assert Condition.parse("state=") == Condition("state", "")

    def test_a_field_alone_asks_for_any_value(self):
        assert Condition.parse("state") == Condition("state", None)

    def test_spaces_around_the_field_and_the_value_are_dropped(self):
        assert Condition.parse(" state = in progress ") == Condition("state", "in progress")

    def test_a_condition_without_a_field_is_refused(self):
        with pytest.raises(VaultError, match="starts with a field's name"):
            Condition.parse("=shaky")


class TestSelection:
    def test_an_empty_selection_holds_every_note(self, read_vault):
        assert names(Selection(), read_vault(NOTES)) == ["day", "CAN", "GPIO", "RAFT"]

    def test_a_tag_selects_its_notes_and_those_of_tags_nested_below_it(self, read_vault):
        vault = read_vault(NOTES)
        assert names(Selection(tags=("embedded",)), vault) == ["CAN", "GPIO"]
        assert names(Selection(tags=("stm32",)), vault) == ["GPIO"]

    def test_several_tags_must_all_be_carried(self, read_vault):
        assert names(Selection(tags=("embedded", "stm32/hal")), read_vault(NOTES)) == ["GPIO"]

    def test_a_value_is_compared_in_any_case(self, read_vault):
        assert names(Selection(conditions=(Condition("state", "shaky"),)), read_vault(NOTES)) == ["CAN"]

    def test_a_value_matches_one_item_of_a_list(self, read_vault):
        assert names(Selection(conditions=(Condition("reviewers", "bob"),)), read_vault(NOTES)) == ["RAFT"]

    def test_no_value_selects_the_notes_that_do_not_set_the_field(self, read_vault):
        assert names(Selection(conditions=(Condition("state", ""),)), read_vault(NOTES)) == ["day", "GPIO"]

    def test_any_value_selects_the_notes_that_set_the_field(self, read_vault):
        assert names(Selection(conditions=(Condition("state", None),)), read_vault(NOTES)) == ["CAN", "RAFT"]

    def test_several_conditions_must_all_hold(self, read_vault):
        selection = Selection(tags=("embedded",), conditions=(Condition("state", ""),))
        assert names(selection, read_vault(NOTES)) == ["GPIO"]

    def test_a_folder_selects_the_notes_below_it(self, read_vault):
        assert names(Selection(folder=PurePosixPath("logs")), read_vault(NOTES)) == ["day"]

    def test_a_folder_without_notes_is_refused_rather_than_read_as_no_match(self, read_vault):
        with pytest.raises(VaultError, match="no notes in a folder 'nots'"):
            Selection(folder=PurePosixPath("nots")).of(read_vault(NOTES))
