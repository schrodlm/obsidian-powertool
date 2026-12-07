"""The words a query compares, without case or accents."""

from obsidian_powertool.query.words import share, topic_words, words_of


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

    def test_a_typed_plural_finds_its_singular(self):
        assert share("timers", "timer") == 0.9

    def test_a_word_that_only_ends_like_a_plural_finds_no_shorter_word(self):
        assert share("class", "clas") == 0.0
        assert share("status", "statu") == 0.0
        assert share("thesis", "thesi") == 0.0
        assert share("bus", "bu") == 0.0

    def test_a_typed_plural_does_not_find_words_that_start_like_its_singular(self):
        assert share("mass", "master") == 0.0
        assert share("trees", "treetop") == 0.0


class TestTopicWords:
    def test_the_words_of_a_question_around_the_topic_are_left_out(self):
        assert topic_words("What do I know about hashing?") == ("hashing",)
        assert topic_words("how does RAFT elect a leader") == ("raft", "elect", "leader")

    def test_each_word_is_kept_once(self):
        assert topic_words("raft RAFT Raft log") == ("raft", "log")

    def test_a_topic_of_question_words_only_keeps_them(self):
        assert topic_words("what is this") == ("what", "is", "this")
