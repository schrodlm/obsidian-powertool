"""Telling which language a note is written in."""

import pytest

from obsidian_powertool.query.languages import language_of

CZECH = "Proces, který si všimne, že koordinátor mlčí, se prohlásí za kandidáta, nebo je pomalý."
ENGLISH = "The leader is the one that the others agree on, and it sends the log to them."


class TestLanguageOf:
    @pytest.mark.parametrize("text, language", [
        (ENGLISH, "English"),
        (CZECH, "Czech"),
        ("Proces, ktorý si všimne, že koordinátor mlčí, sa vyhlási za kandidáta, alebo je pomalý ako ostatné.", "Slovak"),
        ("Der Prozess, der merkt, dass der Koordinator schweigt, ist nicht mehr ein Folger und wird Kandidat.", "German"),
        ("Le processus qui remarque que le coordinateur est muet ne reste pas un suiveur et se déclare candidat.", "French"),
    ])
    def test_a_text_is_told_by_its_small_words_whatever_their_accents(self, text, language):
        assert language_of(text) == language

    def test_a_text_with_too_few_small_words_is_not_told(self):
        assert language_of("RAFT: leader election, log replication, safety.") is None
        assert language_of("") is None

    def test_a_text_two_languages_claim_equally_is_not_told(self):
        assert language_of("je je je je je") is None

    def test_small_words_other_languages_share_do_not_tell_a_language_alone(self):
        assert language_of("In de facto standard is of note. Die size is in mm.") is None

    def test_code_and_web_addresses_are_not_counted(self):
        assert language_of(" ".join(["https://example.com/de/page"] * 8)) is None
        assert language_of("```\nthe and of to in is that it for with\n```\n`the and of to in is`") is None
