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


class TestCreate:
    def test_the_note_is_written_with_the_folders_above_it(self, tmp_path):
        note_files.create(tmp_path / "notes" / "new" / "Paxos.md", "A protocol ž.\n")
        assert (tmp_path / "notes" / "new" / "Paxos.md").read_bytes() == "A protocol ž.\n".encode("utf-8")

    def test_a_file_that_is_there_is_never_written_over(self, note):
        with pytest.raises(VaultError, match="Cannot create CAN.md: a note is there already."):
            note_files.create(note, "Yours.")
        assert note.read_bytes() == "Text ž\r\n".encode("utf-8")

    def test_a_link_that_leads_nowhere_is_not_written_through(self, tmp_path):
        os.symlink(tmp_path / "elsewhere.md", tmp_path / "Paxos.md")
        with pytest.raises(VaultError, match="Cannot create Paxos.md: a note is there already."):
            note_files.create(tmp_path / "Paxos.md", "x")
        assert not (tmp_path / "elsewhere.md").exists()

    def test_a_folder_that_cannot_be_made_is_named_as_the_reason(self, note):
        with pytest.raises(VaultError, match="Cannot create the folder of Paxos.md: "):
            note_files.create(note / "Paxos.md", "x")

    def test_a_note_that_cannot_be_written_whole_is_not_left_behind_nor_are_its_new_folders(self, tmp_path, monkeypatch):
        class FullDisk:
            def __init__(self, path, mode):
                self.file = open(path, mode)

            def __enter__(self):
                return self

            def write(self, data):
                self.file.write(data[:3])

            def __exit__(self, *error):
                self.file.close()
                raise OSError("disk full")

        monkeypatch.setattr(note_files, "open", FullDisk, raising=False)
        (tmp_path / "notes").mkdir()
        with pytest.raises(VaultError, match="Cannot write Paxos.md: disk full"):
            note_files.create(tmp_path / "notes" / "new" / "deep" / "Paxos.md", "A protocol.")
        assert [path.name for path in tmp_path.rglob("*")] == ["notes"]

    def test_a_name_too_long_to_store_leaves_no_new_folder(self, tmp_path):
        with pytest.raises(VaultError, match="Cannot create "):
            note_files.create(tmp_path / "new" / ("x" * 300 + ".md"), "x")
        assert list(tmp_path.iterdir()) == []

    def test_text_that_utf8_cannot_write_leaves_no_note(self, tmp_path):
        with pytest.raises(VaultError, match="Cannot write Paxos.md: the text given is not valid Unicode."):
            note_files.create(tmp_path / "Paxos.md", "bad \udcff")
        assert list(tmp_path.iterdir()) == []
