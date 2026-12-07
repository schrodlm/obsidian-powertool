"""The parts of one note: its sections, and the blocks it marks with an id."""

from obsidian_powertool.query.sections import block_with_id, part_named, sections_named, sections_of

NOTE = "Lead text.\n\n# RAFT\nA protocol.\n\n## Leader election\nRandom timeouts.\n\n### Votes\nOne per term.\n\n## Log\nAppend only.\n"


def headings(body: str) -> list[tuple[int, str | None]]:
    return [(section.level, section.heading) for section in sections_of(body)]


class TestSectionsOf:
    def test_sections_come_in_the_order_written_with_the_text_above_the_first_heading_first(self):
        assert headings(NOTE) == [(0, None), (1, "RAFT"), (2, "Leader election"), (3, "Votes"), (2, "Log")]

    def test_a_section_holds_the_deeper_sections_below_it(self):
        election = sections_of(NOTE)[2]
        assert election.text == "## Leader election\nRandom timeouts.\n\n### Votes\nOne per term.\n\n"
        assert election.own_text == "## Leader election\nRandom timeouts.\n\n"
        assert election.word_count == 10

    def test_the_last_section_runs_to_the_end_of_the_note(self):
        assert sections_of(NOTE)[-1].text == "## Log\nAppend only.\n"

    def test_blank_text_above_the_first_heading_is_no_section(self):
        assert headings("\n\n# A\ntext") == [(1, "A")]

    def test_a_note_without_headings_is_one_section_without_a_heading(self):
        assert headings("Just text.") == [(0, None)]

    def test_an_empty_note_has_no_section(self):
        assert headings("") == []

    def test_a_heading_inside_code_opens_no_section(self):
        assert headings("# A\n```\n# not a heading\n```\n") == [(1, "A")]

    def test_a_link_in_a_heading_is_shown_by_its_text(self):
        assert headings("## Like [[Maekawa's algorithm|Maekawa]]\n") == [(2, "Like Maekawa")]

    def test_a_section_knows_where_in_the_body_it_starts(self):
        body = "Lead.\n\n# A\none\n## B\ntwo\n"
        assert [body[section.start:].splitlines()[0] for section in sections_of(body)] == ["Lead.", "# A", "## B"]


class TestSectionsNamed:
    def test_a_section_is_named_by_its_heading_in_any_case(self):
        assert [section.heading for section in sections_named(NOTE, "leader ELECTION")] == ["Leader election"]

    def test_punctuation_in_the_heading_does_not_matter(self):
        found = sections_named("## 3. Read/Write quorum (Dynamo)\nx", "3 Read Write quorum Dynamo")
        assert [section.heading for section in found] == ["3. Read/Write quorum (Dynamo)"]

    def test_the_start_of_one_heading_names_it(self):
        assert [section.heading for section in sections_named(NOTE, "Leader")] == ["Leader election"]

    def test_the_start_of_several_headings_names_none(self):
        assert sections_named("## Log one\nx\n## Log two\ny", "Log") == []

    def test_every_section_with_the_heading_is_named(self):
        found = sections_named("## Log\nfirst\n# Other\n## Log\nsecond", "Log")
        assert [section.text for section in found] == ["## Log\nfirst\n", "## Log\nsecond"]

    def test_a_heading_the_note_lacks_names_none(self):
        assert sections_named(NOTE, "Snapshots") == []

    def test_no_name_names_none(self):
        assert sections_named(NOTE, "") == []


class TestPartNamed:
    def test_a_heading_names_its_section_under_the_heading_as_written(self):
        part = part_named(NOTE, "leader")
        assert part.name == "Leader election"
        assert part.text == "## Leader election\nRandom timeouts.\n\n### Votes\nOne per term.\n\n"

    def test_sections_sharing_the_heading_come_one_after_the_other(self):
        assert part_named("## Log\nfirst\n# Other\n## Log\nsecond", "Log").text == "## Log\nfirst\n\n## Log\nsecond"

    def test_of_a_path_of_headings_the_last_names_the_part(self):
        assert part_named(NOTE, "RAFT#Leader election#Votes").name == "Votes"

    def test_a_caret_names_a_block(self):
        part = part_named("Votes are final. ^votes\n", "^votes")
        assert (part.name, part.text) == ("^votes", "Votes are final.")

    def test_a_part_the_note_lacks_is_none(self):
        assert part_named(NOTE, "Snapshots") is None
        assert part_named(NOTE, "^gone") is None


class TestBlockWithId:
    def test_a_paragraph_ending_with_the_mark_is_the_block_without_the_mark(self):
        assert block_with_id("Before.\n\nVotes are final,\nonce cast. ^votes\n\nAfter.", "votes") == "Votes are final,\nonce cast."

    def test_a_mark_on_its_own_line_names_the_block_above_it(self):
        assert block_with_id("| a | b |\n| - | - |\n\n^table\n", "table") == "| a | b |\n| - | - |"

    def test_a_list_item_ending_with_the_mark_is_the_block(self):
        assert block_with_id("- one\n- two ^second\n- three", "second") == "- two"

    def test_a_heading_above_the_paragraph_is_not_part_of_the_block(self):
        assert block_with_id("## Votes\nOne per term. ^votes", "votes") == "One per term."

    def test_the_id_is_compared_in_any_case(self):
        assert block_with_id("Text. ^Votes", "votes") == "Text."

    def test_an_id_the_note_does_not_mark_names_no_block(self):
        assert block_with_id("Text. ^votes", "vote") is None

    def test_a_caret_inside_a_word_is_no_mark(self):
        assert block_with_id("x^2 and y^votes", "votes") is None

    def test_a_mark_inside_code_is_no_mark(self):
        assert block_with_id("```\ncode ^votes\n```\n\nReal. ^votes", "votes") == "Real."
