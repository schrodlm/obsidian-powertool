"""Telling which language a note is written in, by the small words every text of a language is full of."""

import re
from collections import Counter

from obsidian_powertool.query.words import words_of

# The commonest small words of each language, written without accents as `words_of` gives them. Related languages
# share many of them, so a text is told by all of them and confirmed by those only its language has.
_SMALL_WORDS = {
    'English': frozenset("a i the and of to in is that it for with as was are this be on not by or from have an at which but they do".split()),
    'Czech': frozenset("a i v s k z o u to do je se na ze pro jako jak ktery ktera ktere jsou nebo ale tak pri byt jeho by take pokud neni muze jsem bude co coz tedy".split()),
    'Slovak': frozenset("a i v s k z o u to do je sa na ze pre ako ktory ktora ktore su alebo ale tak pri byt jeho by tiez ak nie moze som bude co teda".split()),
    'German': frozenset("der die das und ist nicht ein eine mit von zu den auf fur im dem sich des auch als wird sind oder wie".split()),
    'French': frozenset("le la les des et est un une que pour dans qui pas sur au avec ce sont par plus ou du ne".split()),
    'Spanish': frozenset("el la los las de que en un una es por con para no se del al como mas pero sus su lo".split()),
    'Italian': frozenset("il la di che un una per non con del della sono le si da come piu ma anche nel alla lo gli".split()),
    'Polish': frozenset("a i w z o u to do jest sie na nie ze jak ktory ktora ktore sa lub ale tak przy byc jego przez tez oraz dla".split()),
    'Portuguese': frozenset("os as de que em um uma para com nao por se do da como mais mas ao dos das no na".split()),
    'Dutch': frozenset("de het een en van is dat niet in op te met voor zijn als ook aan er maar om door naar bij of".split()),
}
_IN_ONE_LANGUAGE_ONLY = {
    language: frozenset(word for word in words if not any(word in others for other, others in _SMALL_WORDS.items() if other != language))
    for language, words in _SMALL_WORDS.items()
}
# A text with fewer small words of any language than this is too short to tell.
_FEWEST_SMALL_WORDS = 5
# English 'to do', or 'de' in a web address, are small words of other languages; a text of a language also holds
# some that no other language has.
_FEWEST_OF_ITS_OWN = 2
# Code and web addresses are written in no language.
_NOT_WRITING = re.compile(r'```.*?```|~~~.*?~~~|`[^`\n]*`|\bhttps?://\S+', re.DOTALL)


def language_of(text: str) -> str | None:
    """
    The language most of the text's small words belong to; None when the text has too few of them, when two
    languages have as many, or when hardly any of them are that language's alone.

    Example: 'Proces, ktery si vsimne, ze koordinator mlci, se prohlasi za kandidata, nebo je pomaly.' -> 'Czech'
    """
    words = Counter(words_of(_NOT_WRITING.sub(' ', text)))
    counts = Counter({language: sum(words[word] for word in small) for language, small in _SMALL_WORDS.items()})
    (language, most), (_, second) = counts.most_common(2)
    if most < _FEWEST_SMALL_WORDS or most == second:
        return None
    if sum(words[word] for word in _IN_ONE_LANGUAGE_ONLY[language]) < _FEWEST_OF_ITS_OWN:
        return None
    return language
