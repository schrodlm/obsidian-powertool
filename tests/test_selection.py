"""Choosing notes by tag, by folder, by what a front matter field says, by when they changed and by being orphans."""

import datetime
import os
from pathlib import PurePosixPath

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.selection import Condition, Selection, changed_since, newest_first
from obsidian_powertool.query.vault import Vault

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

    def test_a_moment_selects_the_notes_changed_at_it_or_later(self, write_vault):
        root = write_vault({"old.md": "x", "new.md": "x"})
        os.utime(root / "old.md", (0, datetime.datetime(2026, 12, 1, 9).timestamp()))
        os.utime(root / "new.md", (0, datetime.datetime(2026, 12, 7, 9).timestamp()))
        vault = Vault.read(root, ())
        assert names(Selection(changed_since=datetime.datetime(2026, 12, 7, 9)), vault) == ["new"]
        assert names(Selection(changed_since=datetime.datetime(2026, 12, 1)), vault) == ["new", "old"]

    def test_orphans_are_the_notes_no_other_note_links_to(self, read_vault):
        vault = read_vault({"a.md": "[[b]]", "b.md": "[[gone]]", "c.md": "x"})
        assert names(Selection(only_orphans=True), vault) == ["a", "c"]

    def test_a_note_linking_only_itself_is_an_orphan(self, read_vault):
        vault = read_vault({"a.md": "[[a]]"})
        assert names(Selection(only_orphans=True), vault) == ["a"]


class TestChangedSince:
    NOW = datetime.datetime(2026, 12, 8, 12)

    def test_a_span_of_hours_days_or_weeks_reaches_back_from_now(self):
        assert changed_since("24h", self.NOW) == datetime.datetime(2026, 12, 7, 12)
        assert changed_since("7d", self.NOW) == datetime.datetime(2026, 12, 1, 12)
        assert changed_since(" 2W ", self.NOW) == datetime.datetime(2026, 11, 24, 12)

    def test_a_day_is_its_start(self):
        assert changed_since("2026-12-01", self.NOW) == datetime.datetime(2026, 12, 1)

    def test_anything_else_is_refused(self):
        for text in ("yesterday", "7", "d", "7 days", ""):
            with pytest.raises(VaultError, match="Give a span of time as '24h', '7d' or '2w'"):
                changed_since(text, self.NOW)

    def test_a_day_with_a_time_or_in_another_spelling_is_refused(self):
        for text in ("2026-12-01T10:00", "2026-12-01T10:00:00+01:00", "20261201", "2026-W49", "2026-13-01"):
            with pytest.raises(VaultError, match="Give a span of time"):
                changed_since(text, self.NOW)

    def test_a_span_reaching_before_any_calendar_is_refused(self):
        with pytest.raises(VaultError, match="Give a span of time"):
            changed_since("99999999999d", self.NOW)


class TestNewestFirst:
    def test_the_note_changed_last_comes_first_and_equal_moments_keep_their_order(self, write_vault):
        root = write_vault({"a.md": "x", "b.md": "x", "c.md": "x"})
        for name, day in (("a.md", 1), ("b.md", 7), ("c.md", 1)):
            os.utime(root / name, (0, datetime.datetime(2026, 12, day).timestamp()))
        assert [note.name for note in newest_first(Vault.read(root, ()).notes)] == ["b", "a", "c"]
