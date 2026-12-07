"""The words a query compares, without case or accents."""

from obsidian_powertool.query.words import share, words_of


class TestWords:
    def test_words_are_lowercase_and_without_accents_or_punctuation(self):
        assert words_of("ABA problém (2)") == ["aba", "problem", "2"]

    def test_the_same_word_is_a_whole_match(self):
        assert share("raft", "raft") == 1.0

    def test_a_word_of_three_letters_or_more_matches_the_start_of_a_longer_one_for_less(self):
        assert 0 < share("replic", "replication") < 1

    def test_a_shorter_word_matches_whole_words_only(self):
        assert share("re", "replication") == 0.0

    def test_a_word_inside_or_at_the_end_of_another_does_not_match(self):
        assert share("cation", "replication") == 0.0
