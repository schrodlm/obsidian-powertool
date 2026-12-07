"""Changing what one front matter field of a note says, and nothing else in the note."""

import os
import stat

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.fields import parse_assignment, set_field, with_field


class TestParseAssignment:
    def test_a_field_and_its_value_are_split_at_the_first_equals_sign(self):
        assert parse_assignment("state=solid") == ("state", "solid")
        assert parse_assignment("state = in progress") == ("state", "in progress")
        assert parse_assignment("formula=a=b") == ("formula", "a=b")

    def test_no_value_asks_for_the_fields_removal(self):
        assert parse_assignment("state=") == ("state", None)

    def test_text_without_a_field_or_an_equals_sign_is_refused(self):
        for text in ("state", "=solid", " "):
            with pytest.raises(VaultError, match="Give the field and its value as 'state=solid'"):
                parse_assignment(text)


class TestWithField:
    def test_a_field_the_note_sets_gets_the_new_value_on_its_own_line(self):
        content = "---\ntags:\n  - a\nstate: shaky\nlanguage: czech\n---\n\nText\n"
        assert with_field(content, "state", "solid") == "---\ntags:\n  - a\nstate: solid\nlanguage: czech\n---\n\nText\n"

    def test_a_field_the_note_lacks_is_added_as_the_last_line(self):
        assert with_field("---\ntags: [a]\n---\nText", "state", "solid") == "---\ntags: [a]\nstate: solid\n---\nText"

    def test_a_note_without_front_matter_gets_one_holding_the_field(self):
        assert with_field("Text\n", "state", "solid") == "---\nstate: solid\n---\nText\n"

    def test_empty_front_matter_is_filled(self):
        assert with_field("---\n\n---\nText", "state", "solid") == "---\nstate: solid\n---\nText"

    def test_no_value_removes_the_fields_line(self):
        assert with_field("---\ntags: [a]\nstate: shaky\n---\nText", "state", None) == "---\ntags: [a]\n---\nText"

    def test_removing_the_only_field_leaves_the_front_matter_empty(self):
        assert with_field("---\nstate: shaky\n---\nText", "state", None) == "---\n\n---\nText"

    def test_removing_a_field_the_note_lacks_changes_nothing(self):
        assert with_field("---\ntags: [a]\n---\nText", "state", None) == "---\ntags: [a]\n---\nText"
        assert with_field("Text", "state", None) == "Text"

    def test_a_field_whose_name_starts_like_another_is_left_alone(self):
        assert with_field("---\nstates: 3\n---\nText", "state", "solid") == "---\nstates: 3\nstate: solid\n---\nText"

    def test_a_value_yaml_would_read_as_something_else_is_quoted(self):
        assert with_field("Text", "state", "a: b") == '---\nstate: "a: b"\n---\nText'
        assert with_field("Text", "state", "true") == '---\nstate: "true"\n---\nText'
        assert with_field("Text", "state", "in progress") == "---\nstate: in progress\n---\nText"

    def test_windows_line_ends_are_kept(self):
        content = "---\r\ntags: [a]\r\nstate: shaky\r\n---\r\nText\r\n"
        assert with_field(content, "state", "solid") == "---\r\ntags: [a]\r\nstate: solid\r\n---\r\nText\r\n"
        assert with_field(content, "new", "x") == "---\r\ntags: [a]\r\nstate: shaky\r\nnew: x\r\n---\r\nText\r\n"

    def test_every_line_keeps_its_own_line_end(self):
        content = "---\r\ntags: [a]\nstate: shaky\r\n---\nText\r\n"
        assert with_field(content, "state", "solid") == "---\r\ntags: [a]\nstate: solid\r\n---\nText\r\n"
        assert with_field(content, "tags", None) == "---\r\nstate: shaky\r\n---\nText\r\n"

    def test_blank_lines_and_comments_inside_the_front_matter_are_kept(self):
        content = "---\n\n# how well I know it\nstate: shaky\n\ntags: [a]\n---\nText"
        assert with_field(content, "state", "solid") == "---\n\n# how well I know it\nstate: solid\n\ntags: [a]\n---\nText"

    def test_a_byte_order_mark_stays_at_the_start(self):
        assert with_field("\ufeff---\nstate: shaky\n---\nText", "state", "solid") == "\ufeff---\nstate: solid\n---\nText"
        assert with_field("\ufeffText", "state", "solid") == "\ufeff---\nstate: solid\n---\nText"

    def test_a_field_written_twice_is_refused(self):
        with pytest.raises(ValueError, match="its field 'state' is written twice"):
            with_field("---\nstate: shaky\nstate: solid\n---\nText", "state", "new")

    def test_a_field_whose_name_is_quoted_is_refused(self):
        with pytest.raises(ValueError, match="its field 'state' is not written on a line of its own"):
            with_field('---\n"state": shaky\n---\nText', "state", "solid")

    def test_a_field_with_a_comment_on_its_line_is_refused(self):
        with pytest.raises(ValueError, match="its field 'state' has a comment on its line"):
            with_field("---\nstate: shaky # for now\n---\nText", "state", "solid")

    def test_a_name_yaml_would_not_read_as_that_text_is_refused(self):
        for name in ("a: b", "#x", "true", "- x"):
            with pytest.raises(ValueError, match="cannot be written as a field's name"):
                with_field("Text", name, "solid")

    def test_a_change_that_would_change_another_field_is_refused(self):
        with pytest.raises(ValueError, match="would change more than that field"):
            with_field("---\nbase: &shared shaky\nstate: *shared\n---\nText", "base", "solid")

    def test_windows_line_ends_are_used_for_new_front_matter_and_kept_when_the_last_field_goes(self):
        assert with_field("Text\r\nMore\r\n", "state", "solid") == "---\r\nstate: solid\r\n---\r\nText\r\nMore\r\n"
        assert with_field("---\r\nstate: shaky\r\n---\r\nText\r\n", "state", None) == "---\r\n\r\n---\r\nText\r\n"

    def test_a_quoted_field_without_a_value_is_refused_rather_than_written_twice(self):
        with pytest.raises(ValueError, match="its field 'state' is not written on a line of its own"):
            with_field('---\n"state":\n---\nText', "state", "solid")

    def test_a_value_yaml_cannot_build_is_written_quoted(self):
        assert with_field("Text", "state", "2001-02-30") == '---\nstate: "2001-02-30"\n---\nText'
        assert with_field("Text", "state", "!!timestamp x") == '---\nstate: "!!timestamp x"\n---\nText'

    def test_a_field_written_over_several_lines_is_refused(self):
        with pytest.raises(ValueError, match="its field 'tags' spans several lines"):
            with_field("---\ntags:\n  - a\n---\nText", "tags", "b")
        with pytest.raises(ValueError, match="its field 'summary' spans several lines"):
            with_field("---\nsummary: |\n  long\n---\nText", "summary", "short")

    def test_front_matter_that_is_not_valid_yaml_is_refused(self):
        with pytest.raises(ValueError, match="its front matter is not valid YAML"):
            with_field("---\ntags: [a\n---\nText", "state", "solid")

    def test_front_matter_that_is_never_closed_is_refused(self):
        with pytest.raises(ValueError, match="its front matter is never closed"):
            with_field("---\nstate: shaky\nText", "state", "solid")


class TestSetField:
    def test_the_note_is_written_back_with_the_field_and_its_former_value_is_returned(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_bytes("---\nstate: shaky\n---\n\nText ž\n".encode("utf-8"))
        assert set_field(note, "state", "solid") == "shaky"
        assert note.read_bytes() == "---\nstate: solid\n---\n\nText ž\n".encode("utf-8")
        assert [file.name for file in tmp_path.iterdir()] == ["CAN.md"]

    def test_a_field_the_note_did_not_set_was_none_before(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_text("Text", encoding="utf-8")
        assert set_field(note, "state", "solid") is None

    def test_a_former_value_that_is_not_text_is_returned_as_its_text(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_text("---\nyear: 2024\n---\nText", encoding="utf-8")
        assert set_field(note, "year", "2025") == "2024"

    def test_the_note_keeps_its_permissions(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_text("Text", encoding="utf-8")
        note.chmod(0o640)
        set_field(note, "state", "solid")
        assert stat.S_IMODE(note.stat().st_mode) == 0o640

    def test_a_link_to_a_note_stays_a_link_and_the_note_it_names_is_changed(self, tmp_path):
        note, link = tmp_path / "CAN.md", tmp_path / "link.md"
        note.write_text("Text", encoding="utf-8")
        os.symlink(note, link)
        set_field(link, "state", "solid")
        assert link.is_symlink()
        assert note.read_text(encoding="utf-8") == "---\nstate: solid\n---\nText"

    def test_a_file_beside_the_note_named_like_a_temporary_copy_is_left_alone(self, tmp_path):
        note, other = tmp_path / "CAN.md", tmp_path / "CAN.md.tmp"
        note.write_text("Text", encoding="utf-8")
        other.write_text("mine", encoding="utf-8")
        set_field(note, "state", "solid")
        assert other.read_text(encoding="utf-8") == "mine"

    def test_a_note_that_cannot_be_changed_is_refused_by_name_and_left_as_it_was(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_text("---\ntags:\n  - a\n---\nText", encoding="utf-8")
        with pytest.raises(VaultError, match=r"Cannot change CAN.md: its field 'tags' spans several lines\."):
            set_field(note, "tags", "b")
        assert note.read_text(encoding="utf-8") == "---\ntags:\n  - a\n---\nText"

    def test_a_read_only_note_is_refused_and_left_as_it_was(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_text("Text", encoding="utf-8")
        note.chmod(0o444)
        with pytest.raises(VaultError, match=r"Cannot write CAN.md: the note is read-only\."):
            set_field(note, "state", "solid")
        assert note.read_text(encoding="utf-8") == "Text"

    def test_a_note_that_is_not_utf8_text_is_refused(self, tmp_path):
        note = tmp_path / "CAN.md"
        note.write_bytes(b"\xff\xfe")
        with pytest.raises(VaultError, match=r"Cannot change CAN.md: it is not UTF-8 text\."):
            set_field(note, "state", "solid")
