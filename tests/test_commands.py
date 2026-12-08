"""What each query prints, as lines and as JSON, and what the commands that write change."""

import datetime
import io
import json
import os

import pytest

from obsidian_powertool.cli import program_parser
from obsidian_powertool.errors import ConfigError, VaultError
from obsidian_powertool.query.commands import answer, run

NOTES = {
    ".obsidian/app.json": "{}",
    ".obsidian-powertool.yaml": "query:\n  about: About me\n  fields: [state]\n  exclude: [templates]\n",
    "About me.md": "I write firmware. `state` is how well I recall a note.\n",
    "notes/RAFT.md": "---\ntags: [distributed]\nstate: solid\n---\nRaft elects a leader. See [[Consensus]] and [[FLP]].\n",
    "notes/Consensus.md": "---\ntags: [distributed]\n---\nAgreeing on one value.\n",
    "notes/CAN.md": "---\ntags: [embedded]\nstate: shaky\ndraft: true\n---\nA bus.\n",
    "notes/empty.md": "",
    "templates/note.md": "---\ntags: [{{tag}}\n---\n",
}


@pytest.fixture
def root(write_vault):
    return write_vault(NOTES)


@pytest.fixture
def ask(root):
    """Return a function that runs one command line against the vault holding NOTES and returns what it prints."""

    def ask(*command: str, working_directory=root) -> str:
        return answer(program_parser().parse_args(list(command)), {}, working_directory)

    return ask


class TestSummary:
    def test_the_summary_counts_the_vault_and_opens_with_the_about_note(self, ask, root):
        assert ask("summary") == "\n".join([
            f"Vault vault at {root}: 5 notes (1 placeholder, 1 draft)",
            "state: shaky 1, solid 1, (unset) 3",
            "",
            "About, from About me.md:",
            "I write firmware. `state` is how well I recall a note.",
            "",
            "Folders",
            "  notes   4  state: shaky 1, solid 1, (unset) 2",
            "  (root)  1",
            "",
            "Tags",
            "  (no tag)     2",
            "  distributed  2  state: solid 1, (unset) 1",
            "  embedded     1  state: shaky 1",
        ])

    def test_the_summary_as_json_holds_the_same_counts(self, ask, root):
        summary = json.loads(ask("summary", "--json"))
        assert summary["notes"] == 5
        assert summary["root"] == str(root)
        assert summary["fields"] == {"state": {"shaky": 1, "solid": 1, "(unset)": 3}}
        assert summary["about"] == {"path": "About me.md", "text": "I write firmware. `state` is how well I recall a note."}
        assert summary["tags"][1] == {"name": "distributed", "notes": 2, "fields": {"state": {"solid": 1, "(unset)": 1}}}

    def test_notes_with_unreadable_front_matter_are_listed(self, ask, root):
        (root / "notes" / "broken.md").write_text("---\ntags: [a\n---\nText", encoding="utf-8")
        assert ask("summary").endswith(
            "Front matter that is not valid YAML, so its fields and tags are not read:\n  notes/broken.md"
        )


class TestNotes:
    def test_each_note_is_one_line_with_its_tags_chosen_fields_and_length(self, ask):
        assert ask("notes").splitlines() == [
            "About me.md  11 words",
            "notes/CAN.md  [embedded]  state=shaky  2 words  draft",
            "notes/Consensus.md  [distributed]  4 words",
            "notes/empty.md  placeholder",
            "notes/RAFT.md  [distributed]  state=solid  8 words",
        ]

    def test_the_selection_options_narrow_the_list(self, ask):
        assert ask("notes", "--tag", "distributed", "--where", "state=").splitlines() == [
            "notes/Consensus.md  [distributed]  4 words",
        ]
        assert ask("notes", "--folder", "notes/", "--where", "state").splitlines() == [
            "notes/CAN.md  [embedded]  state=shaky  2 words  draft",
            "notes/RAFT.md  [distributed]  state=solid  8 words",
        ]

    def test_no_match_says_so(self, ask):
        assert ask("notes", "--tag", "nothing") == "No notes match."

    def test_notes_as_json_carry_their_whole_front_matter(self, ask, root):
        changed = datetime.datetime(2026, 12, 1, 9, 30).timestamp()
        os.utime(root / "notes" / "CAN.md", (changed, changed))
        notes = json.loads(ask("notes", "--tag", "embedded", "--json"))
        assert notes == [{
            "path": "notes/CAN.md", "name": "CAN", "tags": ["embedded"], "aliases": [],
            "front_matter": {"tags": ["embedded"], "state": "shaky", "draft": True}, "front_matter_error": None,
            "words": 2, "changed": "2026-12-01T09:30:00", "placeholder": False, "draft": True,
        }]

    def test_front_matter_json_cannot_hold_is_still_printed(self, ask, root):
        (root / "notes" / "odd.md").write_text("---\ndate: 2024-12-20\n2024-01-01: x\nn: .nan\n---\nText", encoding="utf-8")
        odd = json.loads(ask("notes", "--where", "date", "--json"))
        assert odd[0]["front_matter"] == {"date": "2024-12-20", "2024-01-01": "x", "n": "nan"}


class TestFind:
    def test_matches_say_where_the_words_were_found_and_show_a_line(self, ask):
        assert ask("find", "raft", "leader").splitlines() == [
            "notes/RAFT.md  [distributed]  state=solid  8 words  found in: name, text",
            "    Raft elects a leader. See [[Consensus]] and [[FLP]].",
            "",
            "Linked with these:",
            "notes/Consensus.md  [distributed]  4 words  linked with: RAFT",
        ]

    def test_a_cut_list_says_how_many_more_there_are(self, ask):
        lines = ask("find", "distributed", "--limit", "1").splitlines()
        assert "... and 1 more; raise the limit to see them." in lines

    def test_no_match_says_so(self, ask):
        assert ask("find", "paxos").startswith("No notes match. The search compares words, not meanings")

    def test_another_wording_of_the_topic_finds_the_notes_that_use_it(self, ask):
        assert ask("find", "paxos", "--also", "raft").splitlines()[0].startswith("notes/RAFT.md")

    def test_a_search_as_json_lists_the_matches_and_the_linked_notes(self, ask):
        result = json.loads(ask("find", "raft", "--json"))
        assert result["total"] == 1
        assert result["matches"][0]["path"] == "notes/RAFT.md"
        assert result["matches"][0]["found"] == ["raft"]
        assert result["matches"][0]["found_in"] == ["name", "text"]
        assert result["matches"][0]["excerpt"] == "Raft elects a leader. See [[Consensus]] and [[FLP]]."
        assert [(note["path"], note["linked_with"]) for note in result["linked"]] == [("notes/Consensus.md", ["notes/RAFT.md"])]

    def test_a_limit_below_one_is_refused(self, ask, capsys):
        with pytest.raises(SystemExit):
            ask("find", "raft", "--limit", "0")
        assert "must be at least 1" in capsys.readouterr().err


SECTIONED = {
    ".obsidian/app.json": "{}",
    "notes/RAFT.md": (
        "---\ntags: [distributed]\n---\nA protocol.\n\n## Leader election\nRandom timeouts decide. ^timeouts\n\n"
        "### Votes\nOne per term.\n\n## Log\nAppend only.\n"
    ),
    "notes/Consensus.md": "Raft and its leader election are one answer.\n",
}


@pytest.fixture
def sectioned_root(write_vault):
    return write_vault(SECTIONED)


@pytest.fixture
def ask_sectioned(sectioned_root):
    """Return a function that runs one command line against a vault whose RAFT note has sections."""

    def ask(*command: str) -> str:
        return answer(program_parser().parse_args(list(command)), {}, sectioned_root)

    return ask


class TestFindSection:
    def test_a_match_names_its_best_section_and_how_long_it_is(self, ask_sectioned):
        assert ask_sectioned("find", "election", "--limit", "1").splitlines()[:2] == [
            "notes/RAFT.md  [distributed]  18 words  found in: heading, text",
            "    under 'Leader election' (12 words)",
        ]
        match = json.loads(ask_sectioned("find", "election", "--limit", "1", "--json"))["matches"][0]
        assert match["section"] == {"heading": "Leader election", "level": 2, "words": 12}


class TestShow:
    def test_a_note_is_shown_with_its_links_both_ways_and_its_text(self, ask):
        assert ask("show", "consensus") == "\n".join([
            "notes/Consensus.md  [distributed]  4 words",
            "Linked from: notes/RAFT.md",
            "",
            "---\ntags: [distributed]\n---\nAgreeing on one value.\n",
        ])

    def test_links_to_notes_not_written_yet_are_named(self, ask):
        assert ask("show", "notes/RAFT.md", "--no-text").splitlines() == [
            "notes/RAFT.md  [distributed]  state=solid  8 words",
            "Links to: notes/Consensus.md",
            "Links to notes not written yet: FLP",
        ]

    def test_a_shown_note_as_json_carries_its_links_and_text(self, ask):
        shown = json.loads(ask("show", "RAFT", "--json"))
        assert shown["links_to"] == ["notes/Consensus.md"]
        assert shown["unwritten"] == ["FLP"]
        assert shown["linked_from"] == []
        assert shown["text"].endswith("See [[Consensus]] and [[FLP]].\n")

    def test_without_the_text_the_json_has_no_text(self, ask):
        assert "text" not in json.loads(ask("show", "RAFT", "--json", "--no-text"))

    def test_a_note_the_vault_does_not_have_is_refused(self, ask):
        with pytest.raises(VaultError, match="No note is named 'Paxos'"):
            ask("show", "Paxos")


class TestParts:
    def test_an_outline_lists_the_sections_with_their_lengths(self, ask_sectioned):
        assert ask_sectioned("show", "RAFT", "--no-text", "--outline").splitlines() == [
            "notes/RAFT.md  [distributed]  18 words",
            "Sections:",
            "  (above the first heading)  2 words",
            "    ## Leader election  12 words",
            "      ### Votes  5 words",
            "    ## Log  4 words",
        ]

    def test_a_heading_after_the_notes_name_shows_that_section_only(self, ask_sectioned):
        assert ask_sectioned("show", "RAFT#leader election") == "\n".join([
            "notes/RAFT.md  [distributed]  18 words",
            "",
            "Leader election, 12 words:",
            "",
            "## Leader election\nRandom timeouts decide. ^timeouts\n\n### Votes\nOne per term.\n\n",
        ])

    def test_a_block_id_after_the_notes_name_shows_that_block_only(self, ask_sectioned):
        assert ask_sectioned("show", "RAFT#^timeouts").endswith("^timeouts, 3 words:\n\nRandom timeouts decide.")

    def test_a_part_the_note_lacks_is_refused(self, ask_sectioned):
        with pytest.raises(VaultError, match=r"notes/RAFT.md has no part 'Snapshots'. Its outline lists its headings\."):
            ask_sectioned("show", "RAFT#Snapshots")

    def test_a_block_the_note_does_not_mark_is_refused_even_without_the_text(self, ask_sectioned):
        with pytest.raises(VaultError, match=r"notes/RAFT.md has no part '\^gone'"):
            ask_sectioned("show", "RAFT#^gone", "--no-text")

    def test_the_json_names_the_part_and_lists_the_sections(self, ask_sectioned):
        shown = json.loads(ask_sectioned("show", "RAFT#Log", "--outline", "--json"))
        assert shown["part"] == "Log"
        assert shown["text"] == "## Log\nAppend only.\n"
        assert shown["sections"][1] == {"heading": "Leader election", "level": 2, "words": 12}
        assert shown["sections"][0] == {"heading": None, "level": 0, "words": 2}

class TestGather:
    def test_the_text_of_the_best_notes_is_printed_under_a_line_naming_each(self, ask_sectioned):
        assert ask_sectioned("gather", "consensus") == "\n".join([
            "=== notes/Consensus.md  8 words  the whole note",
            "",
            "Raft and its leader election are one answer.",
        ])

    def test_notes_that_did_not_fit_are_listed_below(self, ask_sectioned):
        lines = ask_sectioned("gather", "leader election", "--max-words", "10").splitlines()
        assert lines[0] == "=== notes/RAFT.md  [distributed]  18 words  the whole note"
        assert lines[-3:] == ["", "=== Not gathered, 1 more note on the topic:", "notes/Consensus.md  8 words"]

    def test_no_match_says_so(self, ask_sectioned):
        assert ask_sectioned("gather", "paxos").startswith("No notes match. The search compares words, not meanings")

    def test_another_wording_of_the_topic_gathers_the_notes_that_use_it(self, ask_sectioned):
        lines = ask_sectioned("gather", "paxos", "--also", "append only").splitlines()
        assert lines[0] == "=== notes/RAFT.md  [distributed]  18 words  the whole note"

    def test_contributions_as_json_carry_their_text_and_the_words_in_all(self, ask_sectioned):
        gathered = json.loads(ask_sectioned("gather", "consensus", "--json"))
        assert gathered["words"] == 8
        assert gathered["contributions"] == [{
            "path": "notes/Consensus.md", "whole_note": True, "heading": None, "words": 8,
            "text": "Raft and its leader election are one answer.\n",
        }]
        assert gathered["left_out"] == []


LINKED = {
    ".obsidian/app.json": "{}",
    "notes/RAFT.md": "See [[Paxos]] and [[Consensus]].\n\n## Next\n- [ ] Read the paper\n- [x] Draw the log\n",
    "notes/Consensus.md": "See [[paxos]].\n",
    "journal/today.md": "- [/] Review [[RAFT]]\n",
}


@pytest.fixture
def linked_root(write_vault):
    root = write_vault(LINKED)
    changed = {
        "notes/Consensus.md": datetime.datetime(2026, 11, 1, 9),
        "notes/RAFT.md": datetime.datetime(2026, 12, 1, 9),
        "journal/today.md": datetime.datetime(2026, 12, 5, 9),
    }
    for path, moment in changed.items():
        os.utime(root / path, (moment.timestamp(), moment.timestamp()))
    return root


@pytest.fixture
def ask_linked(linked_root):
    """Return a function that runs one command line against a vault with links to an unwritten note, and tasks."""

    def ask(*command: str) -> str:
        return answer(program_parser().parse_args(list(command)), {}, linked_root)

    return ask


class TestUnwritten:
    def test_unwritten_notes_are_listed_with_the_notes_that_link_them(self, ask_linked):
        assert ask_linked("unwritten") == "paxos  linked from 2 notes: notes/Consensus.md, notes/RAFT.md"

    def test_the_selection_narrows_the_notes_whose_links_count(self, ask_linked):
        assert ask_linked("unwritten", "--folder", "journal") == "Every linked note is written."

    def test_unwritten_notes_as_json_name_their_linking_notes(self, ask_linked):
        assert json.loads(ask_linked("unwritten", "--json")) == [
            {"name": "paxos", "linked_from": ["notes/Consensus.md", "notes/RAFT.md"]},
        ]


class TestTasks:
    def test_open_tasks_are_listed_with_their_note_line_and_heading(self, ask_linked):
        assert ask_linked("tasks") == "notes/RAFT.md:4  [ ] Read the paper  (under 'Next')"

    def test_all_asks_for_tasks_of_every_status(self, ask_linked):
        assert ask_linked("tasks", "--all").splitlines() == [
            "journal/today.md:1  [/] Review [[RAFT]]",
            "notes/RAFT.md:4  [ ] Read the paper  (under 'Next')",
            "notes/RAFT.md:5  [x] Draw the log  (under 'Next')",
        ]

    def test_a_status_other_than_open_is_left_out_and_said_so(self, ask_linked):
        assert ask_linked("tasks", "--folder", "journal") == "No open tasks."

    def test_no_task_of_any_status_says_so(self, ask_linked):
        assert ask_linked("tasks", "--all", "--where", "state=solid") == "No tasks."

    def test_tasks_as_json_say_whether_each_is_open(self, ask_linked):
        assert json.loads(ask_linked("tasks", "--all", "--folder", "journal", "--json")) == [
            {"path": "journal/today.md", "line": 1, "status": "/", "open": False, "text": "Review [[RAFT]]", "heading": None},
        ]


class TestNotesChanged:
    def test_changed_narrows_the_notes_to_those_changed_since_a_day(self, ask_linked):
        lines = ask_linked("notes", "--changed", "2026-11-15").splitlines()
        assert [line.split("  ")[0] for line in lines] == ["journal/today.md", "notes/RAFT.md"]

    def test_changed_takes_a_span_that_reaches_back_from_now(self, ask_linked, linked_root):
        hour_ago = (datetime.datetime.now() - datetime.timedelta(hours=1)).timestamp()
        month_ago = (datetime.datetime.now() - datetime.timedelta(days=30)).timestamp()
        os.utime(linked_root / "notes" / "RAFT.md", (hour_ago, hour_ago))
        os.utime(linked_root / "journal" / "today.md", (month_ago, month_ago))
        assert [line.split("  ")[0] for line in ask_linked("notes", "--changed", "7d").splitlines()] == ["notes/RAFT.md"]

    def test_notes_chosen_by_when_they_changed_end_with_the_day(self, ask_linked):
        assert ask_linked("notes", "--changed", "2026-10-01", "--folder", "notes").splitlines() == [
            "notes/Consensus.md  2 words  changed 2026-11-01",
            "notes/RAFT.md  17 words  changed 2026-12-01",
        ]

    def test_newest_puts_the_most_recently_changed_note_first(self, ask_linked):
        assert [line.split("  ")[0] for line in ask_linked("notes", "--newest").splitlines()] == [
            "journal/today.md", "notes/RAFT.md", "notes/Consensus.md",
        ]

    def test_newest_orders_the_json_too(self, ask_linked):
        notes = json.loads(ask_linked("notes", "--newest", "--folder", "notes", "--json"))
        assert [(note["path"], note["changed"]) for note in notes] == [
            ("notes/RAFT.md", "2026-12-01T09:00:00"), ("notes/Consensus.md", "2026-11-01T09:00:00"),
        ]

    def test_a_span_that_is_not_one_is_refused(self, ask_linked):
        with pytest.raises(VaultError, match="Give a span of time"):
            ask_linked("notes", "--changed", "lately")

    def test_find_and_gather_take_the_same_choice(self, ask_linked):
        assert ask_linked("find", "paxos", "--changed", "2026-11-15").splitlines()[0].startswith("notes/RAFT.md")
        assert ask_linked("gather", "paxos", "--changed", "2026-11-15").splitlines()[0].startswith("=== notes/RAFT.md")


class TestNotesOrphans:
    def test_orphans_narrows_the_notes_to_those_no_other_note_links_to(self, ask_linked):
        assert ask_linked("notes", "--orphans") == "journal/today.md  4 words"


class TestSet:
    def test_a_field_is_changed_in_the_note_and_the_change_is_printed(self, ask, root):
        assert ask("set", "raft", "state=shaky") == "notes/RAFT.md: state: solid -> shaky"
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8") == (
            "---\ntags: [distributed]\nstate: shaky\n---\nRaft elects a leader. See [[Consensus]] and [[FLP]].\n"
        )

    def test_a_field_is_added_and_removed(self, ask, root):
        assert ask("set", "consensus", "state = in progress") == "notes/Consensus.md: state: (unset) -> in progress"
        assert ask("set", "consensus", "state=") == "notes/Consensus.md: state: in progress -> (unset)"
        assert (root / "notes" / "Consensus.md").read_text(encoding="utf-8") == NOTES["notes/Consensus.md"]

    def test_the_change_as_json_names_the_note_and_both_values(self, ask):
        assert json.loads(ask("set", "raft", "state=shaky", "--json")) == {
            "path": "notes/RAFT.md", "field": "state", "before": "solid", "after": "shaky",
        }

    def test_a_note_that_cannot_be_changed_is_refused_by_its_path(self, ask):
        with pytest.raises(VaultError, match=r"Cannot change empty.md: 'a: b' cannot be written as a field's name"):
            ask("set", "empty", "a: b=x")

    def test_a_field_without_a_value_sign_is_refused(self, ask):
        with pytest.raises(VaultError, match="Give the field and its value as 'state=solid'"):
            ask("set", "raft", "state")


class TestAppend:
    def test_text_is_added_at_the_end_of_the_note_and_where_it_went_is_printed(self, ask_sectioned, sectioned_root):
        assert ask_sectioned("append", "raft", "Entries are never rewritten.") == (
            "notes/RAFT.md: added 4 words at its end, from line 15"
        )
        assert (sectioned_root / "notes" / "RAFT.md").read_text(encoding="utf-8") == (
            SECTIONED["notes/RAFT.md"] + "\nEntries are never rewritten.\n"
        )

    def test_a_heading_after_the_notes_name_takes_the_text_under_it(self, ask_sectioned, sectioned_root):
        assert ask_sectioned("append", "RAFT#leader election", "A term has one leader.") == (
            "notes/RAFT.md: added 5 words under 'Leader election', from line 9"
        )
        assert "Random timeouts decide. ^timeouts\n\nA term has one leader.\n\n### Votes" in (
            (sectioned_root / "notes" / "RAFT.md").read_text(encoding="utf-8")
        )

    def test_a_dash_takes_the_text_from_the_input(self, ask_sectioned, sectioned_root, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("One line.\nAnother.\n"))
        assert ask_sectioned("append", "Consensus", "-") == "notes/Consensus.md: added 3 words at its end, from line 3"
        assert (sectioned_root / "notes" / "Consensus.md").read_text(encoding="utf-8").endswith("\n\nOne line.\nAnother.\n")

    def test_what_was_added_as_json_names_the_note_the_heading_and_the_line(self, ask_sectioned):
        assert json.loads(ask_sectioned("append", "RAFT#Log", "More.", "--json")) == {
            "path": "notes/RAFT.md", "heading": "Log", "line": 15, "words": 1,
        }

    def test_an_input_without_text_is_refused(self, ask_sectioned, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
        with pytest.raises(VaultError, match="The input held no text."):
            ask_sectioned("append", "Consensus", "-")

    def test_what_was_added_at_the_end_has_no_heading_in_the_json(self, ask_sectioned):
        assert json.loads(ask_sectioned("append", "Consensus", "More.", "--json"))["heading"] is None

    def test_text_that_cannot_be_added_is_refused_by_the_notes_name(self, ask_sectioned):
        with pytest.raises(VaultError, match=r"Cannot add to RAFT.md: it has no heading 'Snapshots'\."):
            ask_sectioned("append", "RAFT#Snapshots", "x")


class TestCreate:
    def test_a_note_is_written_and_the_notes_that_linked_it_already_are_named(self, ask_linked, linked_root):
        assert ask_linked("create", "notes/Paxos", "Another protocol.", "--tag", "distributed", "--field", "state=new") == (
            "notes/Paxos.md: created, 2 words; linked from 2 notes: notes/Consensus.md, notes/RAFT.md"
        )
        assert (linked_root / "notes" / "Paxos.md").read_text(encoding="utf-8") == (
            "---\ntags: [distributed]\nstate: new\n---\nAnother protocol.\n"
        )

    def test_a_note_nothing_linked_is_only_named(self, ask_linked):
        assert ask_linked("create", "Zab", "A protocol.") == "Zab.md: created, 2 words"

    def test_without_text_the_note_is_a_placeholder(self, ask_linked):
        assert ask_linked("create", "notes/Zab", "--tag", "distributed") == "notes/Zab.md: created, 0 words"
        assert ask_linked("notes", "--tag", "distributed") == "notes/Zab.md  [distributed]  placeholder"

    def test_a_dash_takes_the_text_from_the_input(self, ask_linked, linked_root, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("From the input.\n"))
        ask_linked("create", "Zab", "-")
        assert (linked_root / "Zab.md").read_text(encoding="utf-8") == "From the input.\n"

    def test_a_note_that_is_written_is_never_replaced(self, ask_linked, linked_root):
        with pytest.raises(VaultError, match=r"notes/RAFT.md is written already; 'append' adds to it\."):
            ask_linked("create", "notes/RAFT", "Mine now.")
        assert (linked_root / "notes" / "RAFT.md").read_text(encoding="utf-8") == LINKED["notes/RAFT.md"]

    def test_a_path_out_of_the_vault_is_refused(self, ask_linked, linked_root):
        with pytest.raises(VaultError, match="inside the vault and outside its hidden folders"):
            ask_linked("create", "../Zab", "x")
        assert not (linked_root.parent / "Zab.md").exists()

    def test_a_field_without_a_value_is_refused(self, ask_linked):
        with pytest.raises(VaultError, match="Give a new note's field a value, as 'state=new': 'state='"):
            ask_linked("create", "Zab", "x", "--field", "state=")
        with pytest.raises(VaultError, match="Give a new note's field a value, as 'state=new': 'state'"):
            ask_linked("create", "Zab", "x", "--field", "state")

    def test_the_created_note_as_json_names_its_path_and_who_linked_it(self, ask_linked):
        assert json.loads(ask_linked("create", "notes/Paxos", "x", "--json")) == {
            "path": "notes/Paxos.md", "words": 1, "linked_from": ["notes/Consensus.md", "notes/RAFT.md"],
        }


class TestWhichVault:
    def test_the_vault_the_command_runs_inside_is_asked(self, ask, root):
        assert ask("notes", "--tag", "embedded", working_directory=root / "notes") == (
            "notes/CAN.md  [embedded]  state=shaky  2 words  draft"
        )

    def test_a_named_vault_is_asked_from_anywhere(self, ask, root, tmp_path):
        assert ask("notes", "--tag", "embedded", "--vault", str(root), working_directory=tmp_path).startswith("notes/CAN.md")

    def test_excluded_folders_are_not_asked(self, ask):
        assert "templates" not in ask("notes")

    def test_settings_that_are_not_valid_are_refused(self, ask, root):
        (root / ".obsidian-powertool.yaml").write_text("query:\n  feilds: [state]\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="Unknown setting"):
            ask("notes")


class TestRun:
    def test_an_answer_is_printed_and_the_exit_code_is_zero(self, root, capsys, monkeypatch):
        monkeypatch.chdir(root)
        assert run(program_parser().parse_args(["notes", "--tag", "embedded"])) == 0
        assert capsys.readouterr().out == "notes/CAN.md  [embedded]  state=shaky  2 words  draft\n"

    def test_a_query_that_cannot_be_answered_prints_why_and_exits_with_one(self, root, capsys, monkeypatch):
        monkeypatch.chdir(root)
        assert run(program_parser().parse_args(["show", "Paxos"])) == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err == "error: No note is named 'Paxos'.\n"

    def test_a_write_that_is_refused_prints_why_and_exits_with_one(self, root, capsys, monkeypatch):
        monkeypatch.chdir(root)
        assert run(program_parser().parse_args(["create", "notes/RAFT", "Mine now."])) == 1
        assert capsys.readouterr().err == "error: notes/RAFT.md is written already; 'append' adds to it.\n"

    def test_a_note_that_cannot_be_read_is_one_line_of_error(self, root, capsys, monkeypatch):
        (root / "notes" / "bad.md").write_bytes(b"\xff\xfe")
        monkeypatch.chdir(root)
        assert run(program_parser().parse_args(["show", "bad"])) == 1
        error = capsys.readouterr().err
        assert error.startswith("error: The note notes/bad.md cannot be read: ")
        assert error.count("\n") == 1
