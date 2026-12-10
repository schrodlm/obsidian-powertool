# 8. A rule holds notes back, and says what links to them become

Status: accepted (2026-12-10)

## Context

Only mapped folders are published, and in them every note but a draft and a
placeholder. A vault can also hold notes that must never reach the site, such
as notes about its owner's work. Keeping them in a folder that is not mapped
was the only way, and it rests on nobody ever mapping that folder or moving a
note out of it.

Marking such a note `draft: true` does not fit. A draft is a note that will be
published, so a link to it becomes its plain text, and the site then shows the
name of the note. For a note that will be published that is harmless. For one
that never may be, the name alone can say too much.

One more front matter field, `secret: true`, would have been the smallest
change. It would also have fixed one way of marking notes for every vault.
Vaults already sort their notes by folders, by tags and by fields of their own.

## Decision

The config lists rules under `never_publish`. A rule names a vault folder, or
one front matter field and its value, and every note it matches is held back
from the site. The field `tags` counts a tag nested below the rule's and a
`#tag` anywhere in the note's text, also where Obsidian shows none, such as
in code. A rule that holds notes back should err towards holding back.

Each rule also says what a published note's link to such a note becomes.
`text` is what a draft gets. `error` stops the run before the site is touched
and names the place. The notes of an `error` rule are looked for in the whole
vault, since the notes that matter most are the ones in no mapped folder.

A link is looked for in the note's text, not in what the scanner makes of it.
The scanner reads the links a page rewrites, and leaves the rest as written:
a Markdown link with a title, a reference-style link, a link inside HTML or
code, a link in the front matter. All of those reach the page. So a published
note is searched for every wikilink and every other link's target, wherever
they stand, and for the file name of every such note, or its name behind its
folder, however it is written.

A draft is one of these rules, with `text`, and every vault has it. The
config's rules are added to it and cannot remove it. When several rules hold
one note back, `error` wins.

A rule's folder must exist, and a mapping of that folder or of one below it
is refused, both when the config is read.

## Consequences

- A check can be wrong in the safe direction. `Plan.md` written in a sentence
  about some other project is an error when the vault holds back a note
  `Plan`. Behind a folder that is not the note's own, as in `docs/Plan.md` or
  a web address, the name is another file's and is let through: a vault with
  a held-back `README` would otherwise stop at every `README.md` it mentions.
- A name alone, `[[Plan]]` or `Plan.md`, means the published note of that name
  when there is one, as it always did. Written with the held-back note's
  folder, it is an error all the same.
- The note's name in plain words is not found. Nothing can tell a sentence
  that mentions a plan from one that gives a note away.
- A run with an `error` rule reads every note of the vault, not only those in
  mapped folders. A run without one reads what it read before.
- A rule by tag or field protects only the notes that carry the mark, and a
  mapped note without it is published. A folder rule needs no mark. The guide
  says to use both.
- A field rule compares exactly. `Secret: true` or `secret: 'true'` is not
  `secret: true`, and such a note is published.
- A note outside every mapping whose front matter cannot be read is matched by
  no field rule. In a mapped folder such a note already stops the run.
- A draft is now read as every rule's field is. `draft: [true]`, a draft whose
  front matter is indented with tabs, and a draft behind a byte order mark
  were published before and are held back now.
- The search costs time with the number of such notes: every line of every
  published note is tried against all their names. Hundreds of notes add a
  second or two; thousands against a large site, minutes.
- The queries know nothing of these rules. They read the whole vault and know
  no site, and still mark only drafts.
