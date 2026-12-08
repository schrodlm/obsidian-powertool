"""Finding the notes relevant to a topic, and the notes linked with them."""

from obsidian_powertool.query.search import search


def find(vault, topic: str, limit: int = 10):
    return search(vault, vault.notes, topic, limit)


def names(result) -> list[str]:
    return [match.note.name for match in result.matches]


class TestSearch:
    def test_a_note_named_for_the_topic_comes_before_one_that_mentions_it(self, read_vault):
        vault = read_vault({"notes/consensus.md": "raft raft raft raft raft raft", "notes/RAFT.md": "A protocol."})
        assert names(find(vault, "raft")) == ["RAFT", "consensus"]

    def test_a_word_is_found_in_the_name_an_alias_a_tag_a_heading_and_the_text(self, read_vault):
        vault = read_vault({
            "a/raft.md": "x",
            "b/alias.md": "---\naliases: [Raft protocol]\n---\nx",
            "c/tag.md": "---\ntags: [raft]\n---\nx",
            "d/heading.md": "## Raft\nx",
            "e/text.md": "About raft.",
            "f/none.md": "Nothing here.",
        })
        result = find(vault, "raft")
        assert {match.note.name: match.found_in for match in result.matches} == {
            "raft": ("name",), "alias": ("alias",), "tag": ("tag",), "heading": ("heading", "text"), "text": ("text",),
        }

    def test_case_and_accents_do_not_matter(self, read_vault):
        vault = read_vault({"notes/ABA problém.md": "x"})
        assert names(find(vault, "aba PROBLEM")) == ["ABA problém"]

    def test_a_word_matches_the_start_of_a_longer_one(self, read_vault):
        vault = read_vault({"notes/replikace.md": "x", "notes/other.md": "y"})
        assert names(find(vault, "replik")) == ["replikace"]

    def test_a_note_holding_only_some_of_the_words_keeps_that_share_of_its_score(self, read_vault):
        vault = read_vault({"notes/a.md": "leader leader leader", "notes/b.md": "leader election"})
        result = find(vault, "leader election")
        assert names(result) == ["b", "a"]
        assert result.matches[1].found == ("leader",)

    def test_the_whole_name_being_the_whole_search_comes_first(self, read_vault):
        vault = read_vault({"notes/leader election in rings.md": "x", "notes/leader election.md": "x"})
        assert names(find(vault, "Leader Election")) == ["leader election", "leader election in rings"]

    def test_the_front_matter_is_not_searched_as_text(self, read_vault):
        vault = read_vault({"a.md": "---\nlanguage: czech\n---\nBody"})
        assert find(vault, "czech").matches == []

    def test_a_word_few_notes_hold_decides_before_a_word_many_hold(self, read_vault):
        common = {f"n{number}.md": "protocol protocol protocol" for number in range(6)}
        vault = read_vault({**common, "rare.md": "It mentions a watchdog."})
        assert names(find(vault, "protocol watchdog"))[0] == "rare"

    def test_one_telling_word_outweighs_several_common_ones(self, read_vault):
        common = {f"n{number}.md": "reset chip timer" for number in range(8)}
        vault = read_vault({**common, "filler one.md": "nothing", "filler two.md": "nothing", "rare.md": "A watchdog."})
        assert names(find(vault, "reset chip timer watchdog"))[0] == "rare"

    def test_the_words_of_a_question_are_not_searched(self, read_vault):
        vault = read_vault({"what do I know.md": "about what I know", "hashing.md": "x"})
        result = find(vault, "What do I know about hashing?")
        assert names(result) == ["hashing"]
        assert result.matches[0].found == ("hashing",)

    def test_a_note_whose_whole_name_is_among_the_searched_words_is_named_for_the_topic(self, read_vault):
        vault = read_vault({"raft.md": "x", "raft log.md": "x", "raft elections in practice.md": "x"})
        named = {match.note.name: match.named_for_topic for match in find(vault, "raft log compaction").matches}
        assert named == {"raft": True, "raft log": True, "raft elections in practice": False}
        assert names(find(vault, "raft log compaction"))[0] == "raft log"

    def test_a_match_says_how_much_of_the_topic_it_holds(self, read_vault):
        vault = read_vault({"a.md": "raft and elections", "b.md": "elections", "c.md": "elections", "d.md": "elections"})
        shares = {match.note.name: match.share_of_topic for match in find(vault, "raft elections").matches}
        assert shares["a"] == 1.0
        assert 0 < shares["b"] < 0.5

    def test_the_section_that_says_most_about_the_topic_is_named(self, read_vault):
        vault = read_vault({"a.md": "Intro about raft.\n\n## Elections\nRaft raft raft.\n\n### Votes\nOne per term.\n\n## Log\nx\n"})
        match = find(vault, "raft").matches[0]
        assert match.section.heading == "Elections"
        assert match.section.word_count == 10

    def test_only_the_shown_matches_know_their_section(self, read_vault):
        vault = read_vault({"a.md": "## Raft\nraft raft", "b.md": "## Raft\nraft"})
        result = find(vault, "raft", limit=1)
        assert result.total == 2 and len(result.matches) == 1
        assert result.matches[0].section.heading == "Raft"

    def test_the_excerpt_is_the_first_line_of_that_section_holding_a_word_below_its_heading(self, read_vault):
        vault = read_vault({"a.md": "---\ntags: [x]\n---\n## Raft\nIntro.\n\n  Raft   elects a leader.\nRaft again.\n"})
        assert find(vault, "raft").matches[0].excerpt == "Raft elects a leader."

    def test_a_match_above_the_first_heading_has_a_section_without_a_heading_and_its_line_as_excerpt(self, read_vault):
        match = find(read_vault({"a.md": "About raft.\n\n## Other\nx"}), "raft").matches[0]
        assert match.section.heading is None
        assert match.excerpt == "About raft."

    def test_a_section_found_by_its_heading_alone_has_no_excerpt(self, read_vault):
        match = find(read_vault({"a.md": "## Raft\nA protocol.\n"}), "raft").matches[0]
        assert match.section.heading == "Raft"
        assert match.excerpt is None

    def test_a_long_excerpt_is_cut(self, read_vault):
        vault = read_vault({"a.md": "raft " + "word " * 80})
        excerpt = find(vault, "raft").matches[0].excerpt
        assert len(excerpt) == 160
        assert excerpt.endswith("...")

    def test_a_note_found_by_its_name_alone_has_no_section(self, read_vault):
        match = find(read_vault({"raft.md": "A protocol."}), "raft").matches[0]
        assert match.section is None and match.excerpt is None

    def test_the_limit_cuts_the_list_and_the_total_still_counts_every_match(self, read_vault):
        vault = read_vault({f"n{number}.md": "raft" for number in range(5)})
        result = find(vault, "raft", limit=2)
        assert len(result.matches) == 2
        assert result.total == 5

    def test_a_search_without_a_word_finds_nothing(self, read_vault):
        assert find(read_vault({"a.md": "x"}), "!!!").matches == []

    def test_only_the_notes_given_are_searched(self, read_vault):
        vault = read_vault({"notes/raft.md": "x", "logs/raft day.md": "x"})
        chosen = [note for note in vault.notes if note.path.parts[0] == "notes"]
        assert names(search(vault, chosen, "raft", 10)) == ["raft"]


class TestNeighbours:
    def test_notes_linked_to_or_from_the_matches_are_added_the_most_linked_first(self, read_vault):
        vault = read_vault({
            "a.md": "voting [[consensus]] [[smr]]",
            "b.md": "voting [[consensus]]",
            "consensus.md": "x",
            "smr.md": "x",
            "back.md": "See [[a]].",
            "alone.md": "x",
        })
        result = find(vault, "voting")
        assert [(neighbour.note.name, [match.name for match in neighbour.matches]) for neighbour in result.neighbours] == [
            ("consensus", ["a", "b"]), ("back", ["a"]), ("smr", ["a"]),
        ]

    def test_a_shown_match_is_not_its_own_neighbour(self, read_vault):
        vault = read_vault({"raft.md": "[[raft log]]", "raft log.md": "[[raft]]"})
        assert find(vault, "raft").neighbours == []

    def test_at_most_five_neighbours_are_listed(self, read_vault):
        linked = {f"n{number}.md": "x" for number in range(7)}
        vault = read_vault({"raft.md": " ".join(f"[[n{number}]]" for number in range(7)), **linked})
        assert len(find(vault, "raft").neighbours) == 5

    def test_neighbours_come_from_the_whole_vault_not_only_the_notes_searched(self, read_vault):
        vault = read_vault({"notes/raft.md": "[[day]]", "logs/day.md": "x"})
        chosen = [note for note in vault.notes if note.path.parts[0] == "notes"]
        assert [neighbour.note.name for neighbour in search(vault, chosen, "raft", 10).neighbours] == ["day"]


class TestOtherWordings:
    def test_a_note_found_by_one_wording_is_not_held_to_the_words_of_the_others(self, read_vault):
        vault = read_vault({"notes/volba.md": "volba koordinatora", "notes/election.md": "leader election"})
        assert names(find(vault, "leader election")) == ["election"]
        result = search(vault, vault.notes, "leader election", 10, ["volba koordinatora"])
        assert {match.note.name: match.share_of_topic for match in result.matches} == {"volba": 1.0, "election": 1.0}

    def test_a_note_that_holds_several_wordings_whole_is_listed_once_by_the_one_it_scores_more_with(self, read_vault):
        vault = read_vault({"notes/both.md": "Leader election, in Czech volba koordinatora.", "notes/other.md": "x"})
        result = search(vault, vault.notes, "election", 10, ["volba koordinatora", "election"])
        assert names(result) == ["both"]
        assert result.total == 1
        assert result.matches[0].found == ("volba", "koordinatora")

    def test_a_note_is_matched_by_the_wording_it_holds_whole_before_one_it_scores_more_with_in_part(self, read_vault):
        vault = read_vault({"notes/Elections.md": "Volby rozhoduje vetsina.", "notes/Raft.md": "Raft elections."})
        match = next(match for match in search(vault, vault.notes, "volby", 10, ["raft elections"]).matches if match.note.name == "Elections")
        assert match.found == ("volby",)
        assert match.share_of_topic == 1.0

    def test_the_excerpt_holds_the_words_of_the_wording_that_found_the_note(self, read_vault):
        vault = read_vault({"notes/a.md": "# A\nNothing on the topic.\n\n## Volba\nKoordinatora voli proces.\n"})
        match = search(vault, vault.notes, "leader election", 10, ["volba koordinatora"]).matches[0]
        assert match.section.heading == "Volba"
        assert match.excerpt == "Koordinatora voli proces."
