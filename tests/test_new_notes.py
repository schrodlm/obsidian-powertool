"""Writing a note the vault does not have yet, and never one that is there."""

from pathlib import PurePosixPath

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.new_notes import create_note, new_note_content, new_note_path
from obsidian_powertool.query.vault import Vault

NOTES = {
    "notes/RAFT.md": "See [[Paxos]] and [[notes/Zab]].\n",
    "notes/Consensus.md": "See [[paxos]].\n",
    "templates/Daily.md": "x",
}
EXCLUDED = (PurePosixPath("templates"),)


@pytest.fixture
def root(write_vault):
    return write_vault(NOTES)


def create(root, asked: str, text: str = "A protocol.", tags=(), fields=()):
    return create_note(Vault.read(root, EXCLUDED), EXCLUDED, asked, tags, fields, text)


def paths(notes) -> list[str]:
    return [str(note.path) for note in notes]


class TestCreateNote:
    def test_the_note_is_written_with_the_folders_above_it(self, root):
        created = create(root, "notes/new/Zab", "A protocol ž.", tags=("distributed",))
        assert (root / "notes" / "new" / "Zab.md").read_bytes() == "---\ntags: [distributed]\n---\nA protocol ž.\n".encode("utf-8")
        assert (str(created.note.path), created.note.word_count, created.note.tags) == ("notes/new/Zab.md", 3, ("distributed",))

    def test_the_notes_that_linked_it_before_are_told(self, root):
        assert paths(create(root, "notes/Paxos").linked_from) == ["notes/Consensus.md", "notes/RAFT.md"]

    def test_a_link_that_gives_a_folder_counts_for_a_note_in_that_folder(self, root):
        assert paths(create(root, "notes/Zab").linked_from) == ["notes/RAFT.md"]

    def test_a_link_that_gives_a_folder_does_not_count_for_a_note_elsewhere(self, root):
        assert paths(create(root, "other/Zab").linked_from) == []

    def test_a_name_another_note_has_is_refused_so_that_no_link_changes_where_it_leads(self, root):
        with pytest.raises(VaultError, match="Cannot create raft.md: notes/RAFT.md has that name, and links to it would no"):
            create(root, "raft")
        assert not (root / "raft.md").exists()

    def test_a_note_that_is_written_is_never_replaced(self, root):
        with pytest.raises(VaultError, match=r"^notes/RAFT.md is written already; 'append' adds to it\.$"):
            create(root, "notes/RAFT", "Mine now.")
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8") == NOTES["notes/RAFT.md"]

    def test_a_note_whose_name_differs_only_in_case_is_in_the_way(self, root):
        with pytest.raises(VaultError, match="Cannot create notes/raft.md: notes/RAFT.md is there, and differs only in the case"):
            create(root, "notes/raft")

    def test_a_folder_whose_name_differs_only_in_case_is_in_the_way(self, root):
        with pytest.raises(VaultError, match="Cannot create Notes/Zab.md: notes is there, and differs only in the case"):
            create(root, "Notes/Zab")
        assert not (root / "Notes").exists()

    def test_a_note_the_settings_leave_out_is_in_the_way_too(self, root):
        with pytest.raises(VaultError, match="Cannot create templates/New.md: the vault's settings leave that folder out."):
            create(root, "templates/New")

    def test_a_folder_that_is_a_link_out_of_the_vault_is_refused(self, root, tmp_path):
        (tmp_path / "elsewhere").mkdir()
        (root / "out").symlink_to(tmp_path / "elsewhere")
        with pytest.raises(VaultError, match="Cannot create out/Zab.md: its folder is a link to another place."):
            create(root, "out/Zab")
        assert list((tmp_path / "elsewhere").iterdir()) == []

    def test_a_folder_that_is_a_link_inside_the_vault_is_refused_too(self, root):
        (root / "linked").symlink_to(root / "notes")
        with pytest.raises(VaultError, match="Cannot create linked/Zab.md: its folder is a link to another place."):
            create(root, "linked/Zab")
        assert not (root / "notes" / "Zab.md").exists()

    def test_a_name_that_a_note_the_settings_leave_out_has_is_refused(self, root):
        with pytest.raises(VaultError, match="Cannot create notes/Daily.md: templates/Daily.md has that name"):
            create(root, "notes/Daily")

    def test_a_name_stored_with_its_accents_apart_is_the_same_name(self, root):
        (root / "notes" / "C\u030caj.md").write_text("x", encoding="utf-8")
        with pytest.raises(VaultError, match="is there, and differs only in the case of its letters"):
            create_note(Vault.read(root, ()), (), "notes/\u010daj", (), (), "x")

    def test_front_matter_that_cannot_be_written_is_refused_by_the_notes_path_and_nothing_is_created(self, root):
        with pytest.raises(VaultError, match=r"^Cannot create notes/new/Zab.md: the field 'state' is given twice\.$"):
            create(root, "notes/new/Zab", fields=(("state", "new"), ("state", "old")))
        assert not (root / "notes" / "new").exists()


class TestNewNotePath:
    def test_a_name_gets_the_extension_of_a_note(self):
        assert new_note_path("Paxos") == PurePosixPath("Paxos.md")

    def test_a_dot_inside_the_name_is_no_extension(self):
        assert new_note_path("v1.2 notes") == PurePosixPath("v1.2 notes.md")

    def test_a_path_keeps_its_folders_and_an_extension_it_has(self):
        assert new_note_path("/notes/Paxos.md") == PurePosixPath("notes/Paxos.md")
        assert new_note_path("notes/Paxos.MD") == PurePosixPath("notes/Paxos.MD")

    def test_a_path_out_of_the_vault_or_into_a_hidden_folder_is_refused(self):
        for asked in ("../Paxos", "notes/../../Paxos", ".obsidian/Paxos", "notes/.trash/Paxos"):
            with pytest.raises(VaultError, match="inside the vault and outside its hidden folders"):
                new_note_path(asked)

    def test_a_name_a_link_could_not_be_written_to_is_refused_in_a_folder_too(self):
        for asked in ("C# basics", "a|b", "x^y/Paxos", "what?", "[x]", "two\nlines"):
            with pytest.raises(VaultError, match="A note's path cannot hold any of"):
                new_note_path(asked)

    def test_a_name_that_ends_with_a_dot_or_a_space_is_refused(self):
        for asked in ("trail.", "notes /Paxos", "notes/ Paxos", "notes./Paxos", "Foo .MD"):
            with pytest.raises(VaultError, match="cannot start or end with a space, nor end with a dot"):
                new_note_path(asked)

    def test_letters_of_any_script_and_joined_emoji_are_a_name(self):
        joined_emoji = "\U0001F9D1\u200D\U0001F4BB"
        assert new_note_path(f"notes/\u010caj {joined_emoji}") == PurePosixPath(f"notes/\u010caj {joined_emoji}.md")

    def test_no_name_is_refused(self):
        for asked in ("", " / "):
            with pytest.raises(VaultError, match="Give the note a name"):
                new_note_path(asked)


class TestNewNoteContent:
    def test_text_alone_is_the_whole_note(self):
        assert new_note_content((), (), "A protocol.\r\nIn two lines.\n\n") == "A protocol.\nIn two lines.\n"

    def test_tags_and_fields_are_its_front_matter_in_the_order_given(self):
        assert new_note_content(("distributed", "a b"), (("state", "new"), ("since", "2026-01-01")), "A protocol.") == (
            '---\ntags: [distributed, a b]\nstate: new\nsince: "2026-01-01"\n---\nA protocol.\n'
        )

    def test_without_text_the_note_is_its_front_matter_alone(self):
        assert new_note_content(("a",), (), "") == "---\ntags: [a]\n---\n"

    def test_without_anything_the_note_is_empty(self):
        assert new_note_content((), (), "") == ""

    def test_text_that_brings_its_own_front_matter_is_the_whole_note(self):
        assert new_note_content((), (), "---\nstate: new\n---\nText") == "---\nstate: new\n---\nText\n"

    def test_text_with_front_matter_beside_tags_or_fields_is_refused(self):
        with pytest.raises(ValueError, match="the text has front matter of its own"):
            new_note_content(("a",), (), "---\nstate: new\n---\nText")

    def test_a_value_yaml_would_read_as_something_else_is_written_quoted(self):
        assert new_note_content((), (("note", "a: b\n---"),), "x") == '---\nnote: "a: b\\n---"\n---\nx\n'

    def test_a_tag_that_would_be_read_as_two_is_refused(self):
        with pytest.raises(ValueError, match="cannot be written as front matter that reads back as given"):
            new_note_content(("a]", "b"), (), "x")

    def test_an_empty_tag_is_refused(self):
        with pytest.raises(ValueError, match="a tag is empty"):
            new_note_content(("a", " "), (), "x")

    def test_a_field_given_twice_is_refused(self):
        with pytest.raises(ValueError, match="the field 'state' is given twice"):
            new_note_content((), (("state", "new"), ("state", "old")), "x")

    def test_tags_given_both_as_tags_and_as_a_field_are_refused(self):
        with pytest.raises(ValueError, match="the field 'tags' is given twice"):
            new_note_content(("a",), (("tags", "b"),), "x")

    def test_a_name_yaml_would_not_read_as_a_field_is_refused(self):
        with pytest.raises(ValueError, match="'a: b' cannot be written as a field's name"):
            new_note_content((), (("a: b", "x"),), "x")
