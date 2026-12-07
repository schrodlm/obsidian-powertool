"""Reading a note's file and writing it without ever losing what it held."""

import os
import stat

import pytest

from obsidian_powertool import note_files
from obsidian_powertool.errors import VaultError


@pytest.fixture
def note(tmp_path):
    note = tmp_path / "CAN.md"
    note.write_bytes("Text ž\r\n".encode("utf-8"))
    return note


class TestRead:
    def test_the_content_keeps_its_line_ends(self, note):
        assert note_files.read(note) == "Text ž\r\n"

    def test_a_note_that_is_not_utf8_text_is_refused(self, note):
        note.write_bytes(b"\xff\xfe")
        with pytest.raises(VaultError, match=r"Cannot change CAN.md: it is not UTF-8 text\."):
            note_files.read(note)

    def test_a_note_that_is_not_there_is_refused(self, tmp_path):
        with pytest.raises(VaultError, match="Cannot read gone.md: "):
            note_files.read(tmp_path / "gone.md")


class TestReplace:
    def test_the_note_gets_the_new_content_and_nothing_is_left_beside_it(self, note):
        note_files.replace(note, "Text ž\r\n", "More ž\r\n")
        assert note.read_bytes() == "More ž\r\n".encode("utf-8")
        assert [file.name for file in note.parent.iterdir()] == ["CAN.md"]

    def test_the_note_keeps_its_permissions(self, note):
        note.chmod(0o640)
        note_files.replace(note, "Text ž\r\n", "More")
        assert stat.S_IMODE(note.stat().st_mode) == 0o640

    def test_a_link_to_a_note_stays_a_link_and_the_note_it_names_is_changed(self, note):
        link = note.parent / "link.md"
        os.symlink(note, link)
        note_files.replace(link, "Text ž\r\n", "More")
        assert link.is_symlink()
        assert note.read_text(encoding="utf-8") == "More"

    def test_a_note_changed_since_it_was_read_is_not_written_over(self, note):
        with pytest.raises(VaultError, match="Cannot write CAN.md: the note changed while it was read; nothing was written."):
            note_files.replace(note, "What I read\n", "More")
        assert note.read_bytes() == "Text ž\r\n".encode("utf-8")
        assert [file.name for file in note.parent.iterdir()] == ["CAN.md"]

    def test_a_read_only_note_is_refused_and_left_as_it_was(self, note):
        note.chmod(0o444)
        with pytest.raises(VaultError, match=r"Cannot write CAN.md: the note is read-only\."):
            note_files.replace(note, "Text ž\r\n", "More")
        assert note.read_bytes() == "Text ž\r\n".encode("utf-8")

    def test_a_write_that_fails_leaves_the_note_and_its_folder_as_they_were(self, note, monkeypatch):
        def fail(source, target):
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", fail)
        with pytest.raises(VaultError, match="Cannot write CAN.md: disk full"):
            note_files.replace(note, "Text ž\r\n", "More")
        assert note.read_bytes() == "Text ž\r\n".encode("utf-8")
        assert [file.name for file in note.parent.iterdir()] == ["CAN.md"]

    def test_text_that_utf8_cannot_write_is_refused(self, note):
        with pytest.raises(VaultError, match="Cannot write CAN.md: the text given is not valid Unicode."):
            note_files.replace(note, "Text ž\r\n", "bad \udcff")
        assert note.read_bytes() == "Text ž\r\n".encode("utf-8")
