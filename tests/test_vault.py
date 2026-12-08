"""The vault as a query sees it: which notes it reads, what it knows of each, and where their links lead."""

import datetime
import os
from pathlib import Path, PurePosixPath

import pytest

from obsidian_powertool.errors import VaultError
from obsidian_powertool.query.vault import LinkedNotes, Vault


def paths(notes) -> list[str]:
    return [str(note.path) for note in notes]


class TestReading:
    def test_every_note_of_every_folder_is_read_in_path_order(self, read_vault):
        vault = read_vault({"notes/b.md": "B", "notes/A.md": "A", "logs/2024/day.md": "D", "root.md": "R"})
        assert paths(vault.notes) == ["logs/2024/day.md", "notes/A.md", "notes/b.md", "root.md"]

    def test_only_markdown_files_are_notes(self, read_vault):
        vault = read_vault({"notes/a.md": "A", "notes/b.MD": "B", "notes/c.txt": "C", "assets/flow.png": b"\x89PNG"})
        assert paths(vault.notes) == ["notes/a.md", "notes/b.MD"]

    def test_folders_starting_with_a_dot_are_skipped(self, read_vault):
        vault = read_vault({"notes/a.md": "A", ".obsidian/plugins/readme.md": "P", "notes/.trash/old.md": "O"})
        assert paths(vault.notes) == ["notes/a.md"]

    def test_excluded_folders_and_notes_are_skipped(self, read_vault):
        vault = read_vault(
            {"notes/a.md": "A", "notes/b.md": "B", "templates/t.md": "T", "templates/deep/u.md": "U"},
            excluded=(PurePosixPath("templates"), PurePosixPath("notes/b.md")),
        )
        assert paths(vault.notes) == ["notes/a.md"]

    def test_a_note_that_is_not_utf8_is_reported_and_left_out(self, read_vault):
        vault = read_vault({"notes/a.md": "A", "notes/bad.md": b"\xff\xfe\x00"})
        assert paths(vault.notes) == ["notes/a.md"]
        assert list(vault.unreadable) == [PurePosixPath("notes/bad.md")]

    def test_text_is_the_note_as_written_and_body_the_part_below_the_front_matter(self, read_vault):
        vault = read_vault({"notes/a.md": "---\nstate: shaky\n---\nBody\n"})
        assert vault.text(vault.notes[0]) == "---\nstate: shaky\n---\nBody\n"
        assert vault.body(vault.notes[0]) == "Body\n"

    def test_a_byte_order_mark_is_not_part_of_the_note(self, read_vault):
        vault = read_vault({"a.md": "\ufeff---\ntags: [x]\n---\nBody\n".encode("utf-8")})
        assert vault.notes[0].tags == ("x",)
        assert vault.text(vault.notes[0]).startswith("---")


class TestNote:
    def test_name_is_the_file_name_without_its_extension(self, read_vault):
        assert read_vault({"notes/ABA problém.md": "x"}).notes[0].name == "ABA problém"

    def test_front_matter_fields_are_read(self, read_vault):
        note = read_vault({"a.md": "---\nstate: shaky\nyear: 2024\n---\nBody"}).notes[0]
        assert note.front_matter == {"state": "shaky", "year": 2024}
        assert note.front_matter_error is None

    def test_a_date_that_does_not_exist_is_invalid_front_matter(self, read_vault):
        note = read_vault({"a.md": "---\ndate: 2024-02-30\n---\nBody"}).notes[0]
        assert note.front_matter == {}
        assert note.front_matter_error == "day is out of range for month"

    def test_invalid_front_matter_leaves_no_fields_and_says_why(self, read_vault):
        note = read_vault({"a.md": "---\ntags: [a\n---\nBody #inline"}).notes[0]
        assert note.front_matter == {}
        assert "line 2" in note.front_matter_error
        assert note.tags == ("inline",)

    def test_values_of_a_field_are_its_text_one_per_item(self, read_vault):
        note = read_vault({"a.md": "---\nstate: shaky\nauthors: [Ann, Bob]\ndraft: true\nyear: 2024\ndate: 2024-12-20\nempty:\n---\nBody"}).notes[0]
        assert note.values_of("state") == ("shaky",)
        assert note.values_of("authors") == ("Ann", "Bob")
        assert note.values_of("draft") == ("true",)
        assert note.values_of("year") == ("2024",)
        assert note.values_of("date") == ("2024-12-20",)
        assert note.values_of("empty") == ()
        assert note.values_of("missing") == ()

    def test_an_alias_keeps_its_hash_and_slashes(self, read_vault):
        assert read_vault({"a.md": "---\naliases: ['#1 protocol', a/b]\n---\nBody"}).notes[0].aliases == ("#1 protocol", "a/b")

    def test_a_note_knows_when_its_file_last_changed(self, write_vault):
        root = write_vault({"a.md": "x"})
        os.utime(root / "a.md", (0, datetime.datetime(2026, 12, 1, 9, 30).timestamp()))
        assert Vault.read(root, ()).notes[0].changed == datetime.datetime(2026, 12, 1, 9, 30)

    def test_a_note_whose_file_time_no_calendar_holds_is_unreadable(self, write_vault, monkeypatch):
        root = write_vault({"a.md": "x", "b.md": "x"})
        real_stat = Path.stat

        # Some file systems keep no time that far ahead and store their latest one instead, so the time is given
        # here and not written to the file.
        def stat_with_a_time_in_year_33658(path, **options):
            result = real_stat(path, **options)
            if path.name != "a.md":
                return result
            return os.stat_result((*result[:8], 10 ** 12, result[9]))

        monkeypatch.setattr(Path, "stat", stat_with_a_time_in_year_33658)
        vault = Vault.read(root, ())
        assert paths(vault.notes) == ["b.md"]
        assert list(vault.unreadable) == [PurePosixPath("a.md")]

    def test_words_count_the_text_below_the_front_matter(self, read_vault):
        assert read_vault({"a.md": "---\nstate: shaky\n---\nThree short words\n"}).notes[0].word_count == 3

    def test_headings_are_kept_in_order(self, read_vault):
        assert read_vault({"a.md": "# One\ntext\n## Two\n"}).notes[0].headings == ("One", "Two")

    def test_a_draft_and_a_placeholder_are_marked(self, read_vault):
        vault = read_vault({"draft.md": "---\ndraft: true\n---\nText", "empty.md": "---\ntags: [a]\n---\n\n", "full.md": "Text"})
        marks = {note.name: (note.is_draft, note.is_placeholder) for note in vault.notes}
        assert marks == {"draft": (True, False), "empty": (False, True), "full": (False, False)}


class TestTags:
    def test_tags_come_from_the_front_matter_list(self, read_vault):
        assert read_vault({"a.md": "---\ntags:\n  - embedded\n  - stm32\n---\nBody"}).notes[0].tags == ("embedded", "stm32")

    def test_tags_written_as_one_text_are_split_on_commas_and_spaces(self, read_vault):
        assert read_vault({"a.md": "---\ntags: embedded, stm32 bus\n---\nBody"}).notes[0].tags == ("embedded", "stm32", "bus")

    def test_a_hash_before_a_front_matter_tag_is_dropped(self, read_vault):
        assert read_vault({"a.md": "---\ntags: ['#embedded']\n---\nBody"}).notes[0].tags == ("embedded",)

    def test_tags_in_the_text_are_added_after_the_front_matter_ones(self, read_vault):
        assert read_vault({"a.md": "---\ntags: [embedded]\n---\nSee #bus and #area/topic.\n"}).notes[0].tags == ("embedded", "bus", "area/topic")

    def test_a_tag_is_kept_once_whatever_its_case(self, read_vault):
        assert read_vault({"a.md": "---\ntags: [Embedded]\n---\n#embedded #EMBEDDED\n"}).notes[0].tags == ("Embedded",)

    def test_front_matter_tags_that_are_not_texts_are_left_out(self, read_vault):
        note = read_vault({"a.md": "---\ntags: [[x, y], {k: v}, real, 2024]\naliases: {k: v}\n---\nBody"}).notes[0]
        assert note.tags == ("real", "2024")
        assert note.aliases == ()

    def test_a_note_has_a_tag_in_any_case_and_the_tags_above_a_nested_one(self, read_vault):
        note = read_vault({"a.md": "---\ntags: [Area/Topic]\n---\nBody"}).notes[0]
        assert note.has_tag("area/topic")
        assert note.has_tag("area")
        assert note.has_tag("#AREA")
        assert not note.has_tag("are")
        assert not note.has_tag("topic")


class TestUnwritten:
    def test_notes_linked_and_not_written_come_most_linked_first_with_who_links_them(self, read_vault):
        vault = read_vault({"a.md": "[[Zab]] [[FLP]] [[a]]", "b.md": "[[Paxos]]", "c.md": "[[paxos]]"})
        unwritten = vault.unwritten(vault.notes)
        assert [(note.name, paths(note.linked_from)) for note in unwritten] == [
            ("Paxos", ["b.md", "c.md"]), ("FLP", ["a.md"]), ("Zab", ["a.md"]),
        ]

    def test_links_with_a_folder_or_the_extension_mean_the_same_unwritten_note(self, read_vault):
        vault = read_vault({"a.md": "[[Paxos]] [[paxos.md]] [[n/Paxos]]", "b.md": "[[n/paxos]]"})
        assert [(note.name, paths(note.linked_from)) for note in vault.unwritten(vault.notes)] == [("Paxos", ["a.md", "b.md"])]

    def test_a_link_to_a_file_that_is_no_note_is_not_unwritten(self, read_vault):
        vault = read_vault({"a.md": "[[sheet.xlsx]] [[gone.pdf]]", "sheet.xlsx": ""})
        assert vault.unwritten(vault.notes) == []

    def test_only_the_links_of_the_notes_given_count(self, read_vault):
        vault = read_vault({"notes/a.md": "[[Paxos]]", "logs/b.md": "[[Paxos]] [[Zab]]"})
        chosen = [note for note in vault.notes if note.path.parts[0] == "notes"]
        assert [(note.name, paths(note.linked_from)) for note in vault.unwritten(chosen)] == [("Paxos", ["notes/a.md"])]

    def test_a_vault_whose_links_all_lead_somewhere_has_none(self, read_vault):
        vault = read_vault({"a.md": "[[b]]", "b.md": "x"})
        assert vault.unwritten(vault.notes) == []


class TestLinks:
    def test_a_link_leads_to_the_note_it_names_in_any_case(self, read_vault):
        vault = read_vault({"notes/a.md": "See [[raft]] and [[RAFT|the paper]].", "notes/RAFT.md": "R"})
        a = vault.named("a")
        assert paths(vault.links_of(a).notes) == ["notes/RAFT.md"]
        assert vault.links_of(a).unwritten == ()

    def test_a_link_to_a_note_that_does_not_exist_is_unwritten(self, read_vault):
        vault = read_vault({"a.md": "See [[FLP impossibility]] and [[flp impossibility#Proof]]."})
        assert vault.links_of(vault.notes[0]).unwritten == ("FLP impossibility",)

    def test_a_note_in_the_linking_notes_folder_wins_over_one_elsewhere(self, read_vault):
        vault = read_vault({"cards/CAN.md": "cards", "notes/CAN.md": "note", "cards/a.md": "[[CAN]]", "notes/b.md": "[[CAN]]"})
        assert paths(vault.links_of(vault.named("cards/a")).notes) == ["cards/CAN.md"]
        assert paths(vault.links_of(vault.named("notes/b")).notes) == ["notes/CAN.md"]

    def test_of_several_notes_with_the_name_the_one_nearest_the_root_wins(self, read_vault):
        vault = read_vault({"deep/down/CAN.md": "x", "notes/CAN.md": "y", "logs/day.md": "[[CAN]]"})
        assert paths(vault.links_of(vault.named("day")).notes) == ["notes/CAN.md"]

    def test_a_link_with_a_folder_is_a_path_from_the_root_or_the_end_of_one(self, read_vault):
        vault = read_vault({
            "uni/courses/NSWI035.md": "x", "notes/NSWI035.md": "y",
            "logs/day.md": "[[uni/courses/NSWI035]] [[courses/NSWI035.md]]",
        })
        assert paths(vault.links_of(vault.named("day")).notes) == ["uni/courses/NSWI035.md"]

    def test_a_link_to_a_heading_or_with_text_leads_to_its_note(self, read_vault):
        vault = read_vault({"a.md": "[[b#Votes|the votes]] and ![[b]]", "b.md": "# Votes"})
        assert paths(vault.links_of(vault.named("a")).notes) == ["b.md"]

    def test_a_link_to_the_note_itself_or_to_a_file_is_not_a_link_to_a_note(self, read_vault):
        vault = read_vault({"a.md": "[[#Heading]] [[a#Heading]] [[paper.pdf]] ![[flow.png]]"})
        assert vault.links_of(vault.notes[0]) == LinkedNotes(notes=(), unwritten=())

    def test_a_link_to_a_file_the_vault_has_is_not_an_unwritten_note(self, read_vault):
        vault = read_vault({"a.md": "[[data.csv]] [[board.canvas]] [[gone.csv]]", "files/data.csv": "1", "board.canvas": "{}"})
        assert vault.links_of(vault.notes[0]).unwritten == ("gone.csv",)

    def test_a_link_inside_code_is_not_a_link(self, read_vault):
        vault = read_vault({"a.md": "`[[b]]`\n```\n[[b]]\n```\n", "b.md": "B"})
        assert vault.links_of(vault.named("a")).notes == ()

    def test_a_markdown_link_to_a_note_counts_and_any_other_is_ignored(self, read_vault):
        vault = read_vault({
            "notes/a.md": '[raft](RAFT.md) [two](../notes/Two%20phase.md#Votes "title") [web](https://x.org/a.md) '
                          "[gone](missing.md) [file](setup.py) [here](#top)",
            "notes/RAFT.md": "R", "notes/Two phase.md": "T",
        })
        links = vault.links_of(vault.named("a"))
        assert paths(links.notes) == ["notes/RAFT.md", "notes/Two phase.md"]
        assert links.unwritten == ()

    def test_notes_linking_to_a_note_are_found_from_the_other_side(self, read_vault):
        vault = read_vault({"a.md": "[[c]]", "b.md": "[[c]] [[c]]", "c.md": "[[a]]"})
        assert paths(vault.linking_to(vault.named("c"))) == ["a.md", "b.md"]
        assert paths(vault.linking_to(vault.named("b"))) == []


class TestNamed:
    def test_a_note_is_named_by_its_path_with_or_without_the_extension(self, read_vault):
        vault = read_vault({"notes/2PC.md": "x"})
        assert vault.named("notes/2PC.md").name == "2PC"
        assert vault.named("notes/2pc").name == "2PC"

    def test_of_two_paths_differing_only_in_case_the_one_written_is_meant(self, read_vault):
        vault = read_vault({"notes/Case.md": "upper", "notes/case.md": "lower", "a.md": "[[notes/case]]"})
        assert str(vault.named("notes/case.md").path) == "notes/case.md"
        assert str(vault.named("notes/Case").path) == "notes/Case.md"
        assert [str(note.path) for note in vault.links_of(vault.named("a")).notes] == ["notes/case.md"]
        with pytest.raises(VaultError, match="Several notes are named 'notes/CASE'"):
            vault.named("notes/CASE")

    def test_a_note_that_could_not_be_read_says_so_rather_than_that_it_is_missing(self, read_vault):
        vault = read_vault({"notes/bad.md": b"\xff\xfe"})
        with pytest.raises(VaultError, match=r"The note notes/bad.md cannot be read"):
            vault.named("bad")

    def test_a_note_is_named_by_its_name_in_any_case(self, read_vault):
        assert read_vault({"notes/2PC.md": "x"}).named("2pc").name == "2PC"

    def test_a_note_is_named_by_an_alias(self, read_vault):
        vault = read_vault({"notes/2PC.md": "---\naliases: [Two-phase commit]\n---\nx"})
        assert vault.named("two-phase commit").name == "2PC"

    def test_a_name_wins_over_another_notes_alias(self, read_vault):
        vault = read_vault({"a/RAFT.md": "x", "b/other.md": "---\naliases: [RAFT]\n---\ny"})
        assert str(vault.named("RAFT").path) == "a/RAFT.md"

    def test_a_name_several_notes_share_asks_for_the_path(self, read_vault):
        vault = read_vault({"cards/CAN.md": "x", "notes/CAN.md": "y"})
        with pytest.raises(VaultError, match="Several notes are named 'CAN': cards/CAN.md, notes/CAN.md"):
            vault.named("CAN")

    def test_a_missing_note_offers_the_notes_with_the_nearest_names(self, read_vault):
        vault = read_vault({"notes/volba koordinátora (leader election).md": "x", "notes/leader-based.md": "y", "notes/CAN.md": "z"})
        with pytest.raises(VaultError) as error:
            vault.named("leader electio")
        assert str(error.value) == (
            "No note is named 'leader electio'. Did you mean: notes/volba koordinátora (leader election).md, "
            "notes/leader-based.md?"
        )

    def test_a_missing_note_with_no_near_name_offers_nothing(self, read_vault):
        with pytest.raises(VaultError, match=r"^No note is named 'zzz'\.$"):
            read_vault({"notes/CAN.md": "z"}).named("zzz")


class TestShown:
    def test_a_shown_note_carries_its_links_both_ways_and_its_text(self, read_vault):
        vault = read_vault({"a.md": "[[b]] [[gone]]", "b.md": "[[a]]"})
        shown = vault.shown(vault.named("a"), with_text=True, part=None, with_outline=False)
        assert paths(shown.links.notes) == ["b.md"]
        assert shown.links.unwritten == ("gone",)
        assert paths(shown.linked_from) == ["b.md"]
        assert shown.text == "[[b]] [[gone]]"

    def test_without_its_text_the_note_is_not_read_again(self, read_vault):
        vault = read_vault({"a.md": "x"})
        (vault.root / "a.md").unlink()
        assert vault.shown(vault.notes[0], with_text=False, part=None, with_outline=False).text is None

    def test_a_part_narrows_the_text_and_is_named_as_the_note_writes_it(self, read_vault):
        vault = read_vault({"a.md": "Lead.\n\n## Leader election\nTimeouts.\n\n## Log\nEntries.\n"})
        shown = vault.shown(vault.named("a"), with_text=True, part="leader", with_outline=False)
        assert (shown.part, shown.text) == ("Leader election", "## Leader election\nTimeouts.\n\n")

    def test_a_part_the_note_lacks_is_refused_with_or_without_the_text(self, read_vault):
        vault = read_vault({"a.md": "## Log\nEntries.\n"})
        for with_text in (True, False):
            with pytest.raises(VaultError, match=r"a.md has no part 'Votes'. Its outline lists its headings\."):
                vault.shown(vault.named("a"), with_text=with_text, part="Votes", with_outline=False)

    def test_the_outline_lists_every_section_of_the_note_even_beside_a_part(self, read_vault):
        vault = read_vault({"a.md": "Lead.\n\n## Log\nEntries.\n"})
        shown = vault.shown(vault.named("a"), with_text=False, part="Log", with_outline=True)
        assert [section.heading for section in shown.outline] == [None, "Log"]


class TestNamedWithPart:
    def test_what_follows_the_hash_names_the_part(self, read_vault):
        vault = read_vault({"RAFT.md": "x"})
        note, part = vault.named_with_part("RAFT#Leader election")
        assert (note.name, part) == ("RAFT", "Leader election")

    def test_a_hash_in_the_name_of_a_note_stays_in_the_name(self, read_vault):
        vault = read_vault({"C# basics.md": "x"})
        note, part = vault.named_with_part("C# basics")
        assert (note.name, part) == ("C# basics", None)

    def test_a_part_follows_the_last_hash_of_such_a_name(self, read_vault):
        vault = read_vault({"C# basics.md": "x"})
        note, part = vault.named_with_part("C# basics#Types")
        assert (note.name, part) == ("C# basics", "Types")

    def test_a_path_of_headings_stays_whole_as_the_part(self, read_vault):
        vault = read_vault({"RAFT.md": "x"})
        assert vault.named_with_part("RAFT#Leader election#Votes")[1] == "Leader election#Votes"

    def test_nothing_after_the_hash_names_no_part(self, read_vault):
        vault = read_vault({"RAFT.md": "x"})
        assert vault.named_with_part("RAFT#")[1] is None

    def test_a_note_the_vault_lacks_is_refused_by_its_name_without_the_part(self, read_vault):
        with pytest.raises(VaultError, match=r"^No note is named 'Paxos'\.$"):
            read_vault({"RAFT.md": "x"}).named_with_part("Paxos#Phases")
