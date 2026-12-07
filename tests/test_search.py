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

    def test_the_excerpt_is_the_first_line_of_the_text_holding_a_word(self, read_vault):
        vault = read_vault({"a.md": "---\ntags: [x]\n---\nIntro.\n\n  Raft   elects a leader.\nRaft again.\n"})
        assert find(vault, "raft").matches[0].excerpt == "Raft elects a leader."

    def test_a_long_excerpt_is_cut(self, read_vault):
        vault = read_vault({"a.md": "raft " + "word " * 80})
        excerpt = find(vault, "raft").matches[0].excerpt
        assert len(excerpt) == 160
        assert excerpt.endswith("...")

    def test_a_note_found_by_its_name_alone_has_no_excerpt(self, read_vault):
        assert find(read_vault({"raft.md": "A protocol."}), "raft").matches[0].excerpt is None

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
