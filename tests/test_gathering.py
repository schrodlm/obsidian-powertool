"""Gathering what the vault says about a topic into one answer of a chosen length."""

from obsidian_powertool.query.gathering import gather

LONG = " ".join(["filler"] * 320)


def contributions(gathered) -> list[tuple[str, str | None]]:
    return [
        (contribution.note.name, None if contribution.section is None else contribution.section.heading)
        for contribution in gathered.contributions
    ]


class TestGather:
    def test_a_short_note_is_gathered_whole_without_its_front_matter(self, read_vault):
        vault = read_vault({"raft.md": "---\ntags: [a]\n---\n# RAFT\nA protocol.\n"})
        gathered = gather(vault, vault.notes, "raft", 100)
        assert contributions(gathered) == [("raft", None)]
        assert gathered.contributions[0].text == "# RAFT\nA protocol.\n"

    def test_a_short_note_further_down_that_does_not_fit_whole_contributes_its_best_section(self, read_vault):
        vault = read_vault({
            "raft.md": "Raft is a protocol.\n",
            "consensus.md": "# Consensus\nSeveral protocols.\n\n## Raft\nRaft elects a leader by votes.\n\n## Others\n"
                            + " ".join(["filler"] * 30) + "\n",
        })
        assert contributions(gather(vault, vault.notes, "raft", 100)) == [("raft", None), ("consensus", None)]
        assert contributions(gather(vault, vault.notes, "raft", 20)) == [("raft", None), ("consensus", "Raft")]

    def test_the_best_match_is_gathered_whole_when_it_is_short_and_longer_than_the_budget(self, read_vault):
        vault = read_vault({"consensus.md": "# Consensus\n\n## Raft\nRaft elects a leader by votes.\n\n## Others\nfiller filler\n"})
        assert contributions(gather(vault, vault.notes, "raft", 3)) == [("consensus", None)]

    def test_a_short_note_whose_best_section_is_a_heading_alone_is_left_out_when_it_does_not_fit(self, read_vault):
        vault = read_vault({
            "raft.md": "Raft is a protocol.\n",
            "history.md": "# Raft history\n\n## Early\n" + " ".join(["filler"] * 30) + "\n",
        })
        gathered = gather(vault, vault.notes, "raft", 20)
        assert contributions(gathered) == [("raft", None)]
        assert [note.name for note in gathered.left_out] == ["history"]

    def test_a_long_note_contributes_what_its_best_section_says_itself(self, read_vault):
        vault = read_vault({
            "consensus.md": f"# Consensus\n{LONG}\n\n## Raft\nRaft elects a leader.\n\n### Votes\n{LONG}\n\n## Other\n{LONG}\n",
        })
        gathered = gather(vault, vault.notes, "raft", 100)
        assert contributions(gathered) == [("consensus", "Raft")]
        assert gathered.contributions[0].text == "## Raft\nRaft elects a leader.\n\n"

    def test_a_long_note_named_for_the_topic_is_gathered_whole_when_it_fits(self, read_vault):
        vault = read_vault({"raft.md": f"# About\n{LONG}\n\n## Raft\nRaft elects a leader.\n"})
        assert contributions(gather(vault, vault.notes, "raft", 1000)) == [("raft", None)]
        assert contributions(gather(vault, vault.notes, "raft", 100)) == [("raft", "Raft")]

    def test_a_long_note_found_by_its_name_alone_contributes_its_opening(self, read_vault):
        vault = read_vault({"raft.md": f"A protocol.\n\n## Details\n{LONG}\n"})
        gathered = gather(vault, vault.notes, "raft", 100)
        assert contributions(gathered) == [("raft", None)]
        assert gathered.contributions[0].section.heading is None
        assert gathered.contributions[0].text == "A protocol.\n\n"

    def test_a_long_note_without_headings_is_gathered_whole(self, read_vault):
        vault = read_vault({"notes.md": f"raft {LONG}"})
        gathered = gather(vault, vault.notes, "raft", 100)
        assert gathered.contributions[0].section is not None and gathered.contributions[0].word_count == 321

    def test_contributions_are_gathered_best_first_until_the_words_run_out(self, read_vault):
        vault = read_vault({
            "raft.md": "Raft is a protocol of ten words, more or less.",
            "one.md": "raft raft raft and nine more words to fill it",
            "two.md": "raft raft with nine more words to fill the note",
        })
        gathered = gather(vault, vault.notes, "raft", 20)
        assert contributions(gathered) == [("raft", None), ("one", None)]
        assert [note.name for note in gathered.left_out] == ["two"]

    def test_a_smaller_contribution_further_down_is_still_taken(self, read_vault):
        vault = read_vault({
            "raft.md": "Raft.",
            "big.md": "raft raft raft raft " + " ".join(["filler"] * 28),
            "small.md": "raft once",
        })
        gathered = gather(vault, vault.notes, "raft", 10)
        assert contributions(gathered) == [("raft", None), ("small", None)]
        assert [note.name for note in gathered.left_out] == ["big"]

    def test_the_best_contribution_is_taken_even_when_it_is_longer_than_asked(self, read_vault):
        vault = read_vault({"raft.md": "Raft is a protocol of ten words, more or less."})
        assert contributions(gather(vault, vault.notes, "raft", 3)) == [("raft", None)]

    def test_a_note_without_text_contributes_nothing_and_does_not_count_as_the_best(self, read_vault):
        vault = read_vault({"raft.md": "---\ntags: [a]\n---\n", "log.md": "The raft log, in more than three words."})
        gathered = gather(vault, vault.notes, "raft", 3)
        assert contributions(gathered) == [("log", None)]
        assert gathered.left_out == []

    def test_a_note_holding_only_the_common_word_of_the_topic_is_beside_it(self, read_vault):
        vault = read_vault({
            "raft.md": "Raft holds elections.",
            "a.md": "Elections in general.", "b.md": "More elections.", "c.md": "Elections again.",
        })
        gathered = gather(vault, vault.notes, "raft elections", 1000)
        assert contributions(gathered) == [("raft", None)]
        assert gathered.left_out == []

    def test_nothing_is_gathered_on_a_topic_no_note_holds(self, read_vault):
        vault = read_vault({"raft.md": "A protocol."})
        gathered = gather(vault, vault.notes, "paxos", 100)
        assert gathered.contributions == [] and gathered.left_out == []

    def test_a_note_in_another_language_is_gathered_by_the_topic_in_its_own_words(self, read_vault):
        vault = read_vault({"volba.md": "Volba koordinatora: proces s nejvyssim id.\n", "election.md": "Leader election by votes.\n"})
        assert contributions(gather(vault, vault.notes, "leader election", 100)) == [("election", None)]
        # Typed as one topic, each note holds half of its words or less and may be left out as beside it.
        gathered = gather(vault, vault.notes, "leader election", 100, ["volba koordinatora"])
        assert sorted(contributions(gathered)) == [("election", None), ("volba", None)]

    def test_a_wording_a_note_holds_in_part_does_not_leave_out_the_note_another_wording_finds_whole(self, read_vault):
        vault = read_vault({"Elections.md": "Volby rozhoduje vetsina.\n", "Raft.md": "Raft elections.\n"})
        gathered = gather(vault, vault.notes, "volby", 100, ["raft elections"])
        assert sorted(contributions(gathered)) == [("Elections", None), ("Raft", None)]
