# 5. A query reads the whole vault and knows no site

Status: accepted (2026-12-07), amended the same day with how words are weighed; the commands that write are
now those of [ADR 0006](0006-writing-adds-and-never-replaces.md)

## Context

An AI agent that works with a vault's owner needs to learn what the vault says
about a topic without reading every note: which notes exist, how they are
tagged, what their front matter says and how they link. The tool already reads
front matter and finds links exactly, so it can answer. But everything it
knows about notes is built for a run: the index holds only published notes of
mapped folders, names them through a processor, and resolves a link by the
note's name alone, which is enough inside the few folders a site publishes.
A question about the vault concerns every note, including drafts, placeholders
and folders no site maps, and across a whole vault two notes often share a
name.

Adding options to the publishing command was considered. Its command line is
a set of flags around one action, a run, and its config must name a site, so a
vault that is never published could not be asked at all. A search index built
ahead of time, and matching by meaning with embeddings, were considered too.
Both add state that goes stale or a dependency on a model, for a vault of a
few hundred notes that is read whole in a fraction of a second.

## Decision

The tool becomes one program with a command per action: `publish` and `check`
are the run, and `summary`, `notes`, `find` and `show` are queries. With two
jobs the name `obsidian-md-converter` no longer fits, so the tool is renamed
`obsidian-powertool`; the former command stays, with the options it had, as a
way to run a publish or a check.

A query reads every note below the vault's root on each invocation, keeps no
cache, and never writes. It reuses the scanner and the front matter reader, so
a link or a tag means the same in a query as on a page, and it needs no
mapping, no processor and no site. It finds its settings in the config file in
the vault's root, under a section of its own, and ignores the rest of the file.

One command writes: `set` changes the line of one front matter field in one
note and passes every other character through, the scanner's rule applied to
front matter. It exists so that a tool recording something about a note, such
as how well its owner recalled it, does not edit the note's YAML by its own
means.

Its links are resolved as Obsidian resolves them: a path from the linking
note's folder, then from the vault's root, then the end of any note's path, in
any case. When several notes end that way, the one nearest the root wins.

A query attaches no meaning to front matter. How well its owner knows a note,
or how finished it is, is an ordinary field the owner names in the vault's
settings; a query filters and counts by it like by any other.

Finding notes for a topic compares words: those of the note's name, aliases,
tags, headings and text, without case or accents, weighted in that order.
A word few notes hold weighs more than one most of them hold, by the square
of the logarithm that search engines use for this, so that a question typed
whole is decided by its telling words. Rarity cannot recognise the words of
an English question in a vault written in another language, where they are
rare too, so a short fixed list of them is left out of every topic. I
measured this on my own vault, a few hundred notes in two languages, with 50
topics typed as an agent types them: the expected note came first for 38 of
them instead of 23. The vault is private, so the repository cannot repeat
the measurement.

Comparing words finds no note that says the topic in other words or in
another language, which matching by meaning would. An agent is a language
model and has those words already, so it gives them: `find` and `gather`
take the topic in several wordings and match a note by the wording it holds
most of, and the summary counts the notes by the language they are written
in, told by their small words, so the agent knows which language to add.
This keeps the tool without a model, an index or a download. Its cost is
that the agent has to think of the words, and a note it does not think to
ask for in its own words stays unfound.

A query has to know which vault it asks, and most people have one. When
nothing names a vault, neither `--vault`, nor the folder the command runs
in, nor `OBSIDIAN_VAULT`, the vault is taken from the list Obsidian keeps of
the vaults it has opened, when exactly one of them is still there. That file
is Obsidian's own and its form is not promised, so a list that cannot be read
as expected counts as no list, and the command asks for the vault to be
named. With several vaults it lists them and chooses none: a guess here
could lead a command that writes to the wrong notes.

## Consequences

- A vault that publishes nothing can be asked, and a published vault is asked
  about all of its notes, not only its pages.
- A query and a run can disagree about one link: the run resolves it by name
  among published notes, the query by path among all notes. Giving the run the
  query's resolution is a separate change.
- The tool stays general. Anything specific to one owner's use of the vault
  lives in that vault's notes and settings.
- Every query reads the whole vault. That is fast for hundreds of notes and
  would need an index for tens of thousands.
- A search finds a note only by words it contains. A topic written in another
  language, or in other terms, is found through its tags and links, or not at
  all.
