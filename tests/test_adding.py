"""Adding text to a note without changing anything that is there."""

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from obsidian_powertool.query.adding import add_text, with_text_added
from obsidian_powertool.errors import VaultError

NOTE = "---\ntags: [a]\n---\nA protocol.\n\n## Log\nEntries.\n\n### Deeper\nx\n\n## Votes\n- one\n"


def added(content: str, heading: str | None, text: str) -> str:
    return with_text_added(content, heading, text)[0]


class TestWithTextAdded:
    def test_text_goes_to_the_end_of_the_note_below_a_blank_line(self):
        assert added("Text\n", None, "More.") == "Text\n\nMore.\n"

    def test_a_note_without_a_last_line_end_gets_one_below_the_text(self):
        assert added("Text", None, "More.") == "Text\n\nMore.\n"

    def test_the_blank_lines_a_note_ends_with_stay_below_the_text(self):
        assert added("Text\n\n\n", None, "More.") == "Text\n\nMore.\n\n\n"

    def test_an_empty_note_gets_the_text_alone(self):
        assert added("", None, "First.") == "First.\n"

    def test_a_note_that_is_only_front_matter_gets_the_text_below_it(self):
        assert added("---\ntags: [a]\n---\n", None, "First.") == "---\ntags: [a]\n---\nFirst.\n"

    def test_a_note_of_blank_lines_keeps_them_above_the_text(self):
        assert added("\n\n", None, "First.") == "\n\nFirst.\n"
        assert added("    ", None, "# First") == "    \n# First\n"

    def test_under_a_heading_the_text_ends_what_the_section_says_itself(self):
        assert added(NOTE, "Log", "Append only.") == NOTE.replace("Entries.\n", "Entries.\n\nAppend only.\n")

    def test_a_heading_is_named_in_any_case(self):
        assert added(NOTE, "log", "x") == added(NOTE, "Log", "x")

    def test_the_start_of_a_heading_does_not_name_a_place_to_write_to(self):
        with pytest.raises(ValueError, match="it has no heading 'Lo'"):
            added(NOTE, "Lo", "x")

    def test_a_path_of_headings_does_not_name_a_place_to_write_to(self):
        with pytest.raises(ValueError, match="it has no heading 'Log#Deeper'"):
            added(NOTE, "Log#Deeper", "x")

    def test_a_heading_inside_code_is_no_place_to_write_to(self):
        with pytest.raises(ValueError, match="it has no heading 'Log'"):
            added("```\n## Log\n```\n", "Log", "x")

    def test_text_right_below_its_heading_follows_it_directly(self):
        assert added("## Log\n\n## Votes\n", "Log", "First.") == "## Log\nFirst.\n\n## Votes\n"

    def test_a_list_item_below_a_list_item_continues_the_list(self):
        assert added(NOTE, "Votes", "- two") == NOTE + "- two\n"

    def test_a_paragraph_below_a_list_is_parted_from_it(self):
        assert added(NOTE, "Votes", "Done.") == NOTE + "\nDone.\n"

    def test_the_spaces_that_end_the_line_above_stay_on_it(self):
        assert added("Text  \nMore  \n", None, "x") == "Text  \nMore  \n\nx\n"

    def test_the_text_takes_the_line_ends_of_the_note(self):
        assert added("Text\r\nMore\r\n", None, "one\ntwo") == "Text\r\nMore\r\n\r\none\r\ntwo\r\n"

    def test_the_line_ends_around_the_text_are_not_added_twice(self):
        assert added("Text\n", None, "\n\nMore.\n\n") == "Text\n\nMore.\n"

    def test_the_mark_at_the_start_of_the_file_stays(self):
        assert added("\ufeffText\n", None, "More.") == "\ufeffText\n\nMore.\n"

    def test_where_the_text_went_is_told(self):
        where = with_text_added(NOTE.replace("\n", "\r\n"), "log", "Append only,\nalways.")[1]
        assert (where.heading, where.line, where.text) == ("Log", 9, "Append only,\r\nalways.")

    def test_the_end_of_the_note_has_no_heading(self):
        where = with_text_added("Text\n", None, "More.")[1]
        assert (where.heading, where.line) == (None, 3)

    def test_no_text_is_refused(self):
        with pytest.raises(ValueError, match="there is no text to add"):
            added(NOTE, None, " \n\n")

    def test_a_heading_the_note_lacks_is_refused(self):
        with pytest.raises(ValueError, match="it has no heading 'Snapshots'"):
            added(NOTE, "Snapshots", "x")

    def test_a_block_is_no_place_to_add_to(self):
        with pytest.raises(ValueError, match="a block cannot be added to; name a heading"):
            added("## votes\nFinal. ^votes\n", "^votes", "x")

    def test_a_heading_the_note_has_twice_is_refused(self):
        with pytest.raises(ValueError, match="it has 2 sections under 'Log'"):
            added("## Log\na\n## Log\nb\n", "Log", "x")

    def test_text_that_opens_code_without_closing_it_is_refused(self):
        for heading in ("Log", None):
            with pytest.raises(ValueError, match="the text opens code, a comment or a formula that it does not close"):
                added(NOTE, heading, "```\ncode")

    def test_code_is_closed_only_by_a_fence_of_its_kind_and_length(self):
        for text in ("````\ncode\n```", "```\ncode\n~~~", "```\ncode\n```python"):
            with pytest.raises(ValueError, match="the text opens code, a comment or a formula that it does not close"):
                added(NOTE, "Log", text)

    def test_text_that_opens_an_html_comment_or_a_formula_without_closing_it_is_refused(self):
        for text in ("<!-- a remark", "$$\nx = 1"):
            with pytest.raises(ValueError, match="the text opens code, a comment or a formula that it does not close"):
                added(NOTE, "Log", text)

    def test_text_with_code_it_closes_is_added(self):
        assert added("Text\n", None, "```\n# no heading\n```") == "Text\n\n```\n# no heading\n```\n"

    def test_text_that_opens_an_obsidian_comment_without_closing_it_is_refused(self):
        with pytest.raises(ValueError, match="the text opens code, a comment or a formula that it does not close"):
            added("## A\nx\n\n## B\ny\n", "A", "%% opened")

    def test_text_that_would_make_the_scanner_read_what_follows_differently_is_refused(self):
        with pytest.raises(ValueError, match="would change how the rest of the note is read"):
            added("## A\nx\n## B\na `#tag` c\n", "A", "an open ` tick")

    def test_text_that_would_land_inside_code_the_note_leaves_open_is_refused(self):
        with pytest.raises(ValueError, match="the note leaves code open above that place"):
            added("```\nnever closed\n", None, "x")

    def test_text_that_would_be_read_as_front_matter_is_refused(self):
        with pytest.raises(ValueError, match="with the text in it, the note's front matter would be read differently"):
            added("", None, "---\nstate: new\n---\nText")

    def test_text_goes_below_front_matter_that_is_followed_by_blanks_only(self):
        assert added("---\na: 1\n---\n   ", None, "```\ncode\n```") == "---\na: 1\n---\n   \n```\ncode\n```\n"

    def test_a_heading_the_note_has_already_is_not_added_again(self):
        with pytest.raises(ValueError, match="the note has a heading 'votes' already, and a link to it would no longer be certain"):
            added(NOTE, "Log", "### votes\nnew")

    def test_a_heading_that_would_end_the_section_is_refused(self):
        with pytest.raises(ValueError, match="the heading 'Later' would end the section the text is added to; give it more than ##"):
            added(NOTE, "Log", "## Later\nnew")

    def test_at_the_end_of_the_note_a_heading_of_any_level_is_added(self):
        assert added(NOTE, None, "# Later\nnew") == NOTE + "\n# Later\nnew\n"

    def test_a_block_id_the_note_marks_already_is_not_added_again(self):
        with pytest.raises(ValueError, match=r"the note marks a block '\^Final' already"):
            added("Votes are final. ^final\n", None, "So is this. ^Final")

    def test_a_heading_typed_as_the_note_writes_it_is_told_from_one_that_only_compares_alike(self):
        note = "## C\none\n## C++\ntwo\n"
        assert added(note, "C++", "x") == "## C\none\n## C++\ntwo\n\nx\n"
        assert added(note, "c", "x") == "## C\none\n\nx\n## C++\ntwo\n"

    def test_text_with_headings_and_links_of_its_own_is_added(self):
        assert added(NOTE, "Log", "### Later\nSee [[Paxos]].") == NOTE.replace(
            "Entries.\n", "Entries.\n\n### Later\nSee [[Paxos]].\n"
        )

    def test_every_character_that_was_there_stays_in_its_order(self):
        notes = [
            NOTE, NOTE.replace("\n", "\r\n"), "\ufeff" + NOTE, "No end", "", "\n\n", "---\na: 1\n---", "> quote\n\n",
            "## Log\n", "## Log\n\n\n## Votes", "- a\n- b", "Text  \n\t\n", "## Log\n```\n## Log\n```\n%% [[x]] %%\n",
        ]
        texts = ["One line.", "- item", "Two\nlines.\n", "\n### Heading\n\ntext [[link]]\n", "```\ncode\n```"]
        for note in notes:
            for heading in (None, "Log"):
                for text in texts:
                    try:
                        changed, where = with_text_added(note, heading, text)
                    except ValueError:
                        continue
                    start = changed.index(where.text)
                    assert changed[:start].count("\n") + 1 == where.line, (note, heading, text)
                    around = changed[:start].rstrip("\r\n") + changed[start + len(where.text):]
                    assert around.replace("\r", "").replace("\n", "") == note.replace("\r", "").replace("\n", "")
                    assert note.startswith(changed[:start].rstrip("\r\n")), (note, heading, text)


class TestAddText:
    def test_the_note_is_written_back_with_the_text_and_nothing_else_changed(self, tmp_path):
        note = tmp_path / "RAFT.md"
        note.write_bytes("A protocol ž.\r\n".encode("utf-8"))
        assert add_text(note, None, "More.").line == 3
        assert note.read_bytes() == "A protocol ž.\r\n\r\nMore.\r\n".encode("utf-8")
        assert [file.name for file in tmp_path.iterdir()] == ["RAFT.md"]

    def test_text_that_cannot_be_added_leaves_the_note_as_it_was(self, tmp_path):
        note = tmp_path / "RAFT.md"
        note.write_text("A protocol.\n", encoding="utf-8")
        with pytest.raises(VaultError, match=r"^Cannot add to RAFT.md: it has no heading 'Log'\.$"):
            add_text(note, "Log", "x")
        assert note.read_text(encoding="utf-8") == "A protocol.\n"

    def test_text_is_not_added_to_a_note_that_was_saved_since_it_was_read(self, tmp_path, monkeypatch):
        note = tmp_path / "RAFT.md"
        note.write_text("A protocol.\n", encoding="utf-8")

        def read_then_the_owner_saves(note_file):
            content = note_file.read_text(encoding="utf-8")
            note_file.write_text("A protocol, rewritten.\n", encoding="utf-8")
            return content

        monkeypatch.setattr("obsidian_powertool.note_files.read", read_then_the_owner_saves)
        with pytest.raises(VaultError, match="the note changed while it was read; nothing was written"):
            add_text(note, None, "More.")
        assert note.read_text(encoding="utf-8") == "A protocol, rewritten.\n"

    def test_runs_adding_to_one_note_at_once_lose_nothing(self, tmp_path):
        note = tmp_path / "RAFT.md"
        note.write_text("Start.\n", encoding="utf-8")

        def add_five(worker: int):
            for number in range(5):
                while True:
                    try:
                        add_text(note, None, f"worker {worker} line {number}")
                        break
                    except VaultError:
                        continue

        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(add_five, range(6)))
        text = note.read_text(encoding="utf-8")
        assert all(f"worker {worker} line {number}\n" in text for worker in range(6) for number in range(5))

    def test_a_link_to_a_note_stays_a_link_and_the_note_it_names_gets_the_text(self, tmp_path):
        note, link = tmp_path / "RAFT.md", tmp_path / "link.md"
        note.write_text("A protocol.\n", encoding="utf-8")
        os.symlink(note, link)
        add_text(link, None, "More.")
        assert link.is_symlink()
        assert note.read_text(encoding="utf-8") == "A protocol.\n\nMore.\n"
