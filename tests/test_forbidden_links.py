"""Where a note names a held-back note that may not be linked, found in the note's text however it is written."""

from pathlib import Path, PurePosixPath

import pytest

from obsidian_powertool.forbidden_links import UnlinkableNotes

VAULT = Path("/vault")
PLAN = PurePosixPath("private/Secret plan.md")


def links_in(content: str, *held_back: str) -> list[tuple[int, str, bool]]:
    """Each forbidden link of a note as (line, held-back note, named without its folder)."""
    notes = UnlinkableNotes(VAULT, [VAULT / note for note in held_back or (str(PLAN),)])
    return [(link.line, str(link.note), link.by_name_alone) for link in notes.links_in(content)]


class TestWikilinks:
    def test_a_link_by_name_is_found_on_its_line(self):
        assert links_in("Intro\n\nSee [[Secret plan]].\n") == [(3, "private/Secret plan.md", True)]

    @pytest.mark.parametrize("link", [
        "[[secret PLAN]]", "[[Secret plan|the plan]]", "[[Secret plan#Budget]]", "[[Secret plan#^abc123]]",
        "![[Secret plan]]", "[[Secret plan.md]]", "[[./Secret plan]]",
    ])
    def test_a_link_by_name_is_found_in_every_form(self, link):
        assert links_in(f"See {link}.\n") == [(1, "private/Secret plan.md", True)]

    @pytest.mark.parametrize("link", ["[[private/Secret plan]]", "[[/private/Secret plan.md|the plan]]", "[[PRIVATE\\\\Secret plan]]"])
    def test_a_link_that_gives_the_notes_folder_is_not_by_name_alone(self, link):
        assert links_in(f"See {link}.\n") == [(1, "private/Secret plan.md", False)]

    def test_a_link_in_the_front_matter_or_in_code_is_found(self):
        assert links_in('---\nrelated: "[[Secret plan]]"\n---\n`[[Secret plan]]`\n') == [
            (2, "private/Secret plan.md", True), (4, "private/Secret plan.md", True),
        ]

    def test_a_name_spelt_with_composed_or_decomposed_accents_is_the_same_name(self):
        assert links_in("See [[Pl\u00e1n]].\n", "private/Pla\u0301n.md") == [(1, "private/Pla\u0301n.md", True)]

    def test_a_name_written_with_another_kind_of_space_is_the_same_name(self):
        assert links_in("See [[Secret\u00a0plan]].\n") == [(1, "private/Secret plan.md", True)]

    @pytest.mark.parametrize("link", ["[[Secret plan#my\nheading]]", "[[Secret\nplan]]", "[[Secret plan|a [b] c]]", "[[Secret plan\\|in a table]]"])
    def test_a_link_broken_over_two_lines_or_with_brackets_in_its_text_is_found(self, link):
        assert links_in(f"See {link}.\n") == [(1, "private/Secret plan.md", True)]

    def test_links_to_other_notes_are_not_found(self):
        assert links_in("[[Unwritten]] [[#Intro]] [[Secret plans]] [[A secret plan]]\n") == []


class TestFileNames:
    @pytest.mark.parametrize("written", [
        "[the plan](../private/Secret%20plan.md)",
        "[the plan](<../private/Secret plan.md>)",
        '[the plan](../private/Secret%20plan.md "A title")',
        "[](../private/Secret%20plan.md)",
        "[![chart](chart.png)](../private/Secret%20plan.md)",
        "[a [b] c](../private/Secret%20plan.md#Budget)",
        "[the plan](../private/Secret%20plan.md?raw=1)",
        "[the plan](..\\\\private\\\\Secret%20plan.md)",
        "[r]: ../private/Secret%20plan.md",
        '<a href="../private/Secret%20plan.md">the plan</a>',
        "[the plan](../PRIVATE/secret%20PLAN.MD)",
    ])
    def test_the_notes_file_with_its_folder_is_found_however_the_link_is_written(self, written):
        assert links_in(f"See {written}\n") == [(1, "private/Secret plan.md", False)]

    def test_the_notes_name_behind_its_folder_is_found_without_its_extension(self):
        assert links_in("See [the plan](../private/Secret%20plan) and [it](../private/Secret%20plan#Budget).\n") == [
            (1, "private/Secret plan.md", False),
        ]
        assert links_in("See private/Secret plan. And [y](../private/Secret%20plan.html).\n") == [(1, "private/Secret plan.md", False)]
        assert links_in("See [x](../private/Secret%20plans) and [y](../private/Secret%20plan-b.md).\n") == []

    @pytest.mark.parametrize("written", [
        "[the plan](Secret%20plan)", "[the plan](<Secret plan>)", "[the plan](Secret%20plan#Budget)",
        "[r]: Secret%20plan", '<a href="Secret%20plan">the plan</a>',
    ])
    def test_a_link_by_the_notes_name_alone_is_found_without_its_extension(self, written):
        assert links_in(f"{written}\n") == [(1, "private/Secret plan.md", True)]

    def test_a_name_whose_characters_markdown_escapes_is_the_same_name(self):
        assert links_in("See Secret\\_plan.md here.\n", "private/Secret_plan.md") == [(1, "private/Secret_plan.md", True)]

    def test_on_a_line_that_names_the_note_with_and_without_its_folder_the_folder_counts(self):
        assert links_in("[[Secret plan]] and [it](../private/Secret%20plan.md)\n") == [(1, "private/Secret plan.md", False)]

    def test_the_notes_file_without_its_folder_is_by_name_alone(self):
        assert links_in("See [the plan](Secret%20plan.md).\n") == [(1, "private/Secret plan.md", True)]

    def test_a_name_with_brackets_is_found(self):
        assert links_in("See [x](../private/Plan%20(v2).md)\n", "private/Plan (v2).md") == [(1, "private/Plan (v2).md", False)]

    def test_a_longer_file_name_that_ends_with_the_notes_is_another_file(self):
        assert links_in("[a](Floorplan.md) [b](my-plan.md) [c](plan.mdx)\n", "private/Plan.md") == []

    @pytest.mark.parametrize("written", [
        "[x](https://example.com/Plan.md)", "see `panel/scripts/Plan.md`", "[[docs/Plan]]", "[x](../docs/Plan.md)",
    ])
    def test_the_name_behind_another_folder_is_another_file(self, written):
        assert links_in(f"{written}\n", "private/Plan.md") == []

    @pytest.mark.parametrize("written", ["[x](./Plan.md)", "[x](../../Plan.md)", "see `Plan.md`", "path=Plan.md"])
    def test_the_name_behind_no_folder_of_its_own_is_by_name_alone(self, written):
        assert links_in(f"{written}\n", "private/Plan.md") == [(1, "private/Plan.md", True)]

    def test_a_note_at_the_top_of_the_vault_is_named_only_without_a_folder(self):
        assert links_in("[[Plan]] and [x](docs/Plan.md)\n", "Plan.md") == [(1, "Plan.md", True)]

    def test_one_place_is_reported_once(self):
        assert links_in("[[Secret plan.md]]\n") == [(1, "private/Secret plan.md", True)]


class TestSeveralNotes:
    def test_the_note_whose_folder_is_written_is_the_one_named(self):
        held_back = ("private/Plan.md", "work/Plan.md")
        assert links_in("[[work/Plan]]\n", *held_back) == [(1, "work/Plan.md", False)]
        assert links_in("[x](../work/Plan.md)\n", *held_back) == [(1, "work/Plan.md", False)]

    def test_without_notes_nothing_is_found(self):
        assert UnlinkableNotes(VAULT, []).links_in("[[Plan]] [x](Plan.md)\n") == []
