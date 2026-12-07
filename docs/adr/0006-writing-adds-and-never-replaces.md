# 6. Writing adds and never replaces

Status: accepted (2026-12-07)

## Context

An agent that reads a vault soon wants to write to it: to put what was just
learned under a heading, to add a line to a journal, to write the note other
notes link and nobody wrote. Without a command for it, the agent edits the
note by its own means. That is where vaults get damaged: a note rewritten
whole from what the agent remembers of it, text put under the wrong heading
because the heading was matched as plain text, front matter reformatted on
the way.

A command that replaces a section, or a note, with new text was considered.
It is what most tools of this kind offer, and it is the one operation that
can lose what the owner wrote: the old text is gone unless the vault is under
version control, and the command cannot know whether it is. Moving and
renaming notes with their links rewritten was considered too; it changes many
notes at once and is a separate decision.

## Decision

Besides `set`, which changes one line of front matter, two commands write.
`append` adds text at the end of a note or of what one section says itself,
and `create` writes a note where the vault has none. Neither takes away or
changes a character that is there.

`append` finds its place with the scanner, as `show` finds a section, so a
heading inside code is no heading. The heading is given whole: the start of
a heading, which is enough to read a section, would make the place depend on
which other headings the note happens to have, and a heading the note has
twice is refused instead of guessed. Before writing, the note with the text
in it is scanned again, and it is written only when every heading and link
outside the text is read as before and the text itself is not read as code.
This is the rule of `set`, that a change is read back before it is made,
applied to the body: everything the scanner finds outside the text has to
stand where it stood. Text that opens code, a comment or a formula without
closing it is refused before that, since the scanner sees some of those only
once they are closed.

Adding must not change where a link leads either. Text that brings a heading
or a block id the note has already is refused, because a link to that
heading would then have two places to lead to, and so is a heading that
would end the section the text goes into and take its deeper sections along.

`create` refuses a path where anything is, a path that differs from an
existing one only in the case of its letters, a path that leaves the vault,
passes through a folder that is a link, or enters a hidden folder or one the
settings leave out, and a name that a link could not be written to. It also
refuses a name another note has, in a folder left out or not: links
are resolved by name, the note nearest the root winning, so a second note of
that name could take over links that led to the first, which changes what
existing notes say without touching them.

`append` writes as `set` does: the new content beside the note, then moved
into place, and only if the note still holds what was read. The last look
and the move happen under a lock on the note's folder, so two runs of the
tool cannot lose each other's text. Obsidian knows nothing of the lock: text
the owner saves is kept unless the save falls into the instant between the
look and the move. `create` opens its path so that the check for a file and
its creation are one step, and removes the file and the folders made for it
if writing fails.

## Consequences

- The worst an agent can do with these commands is add text that is not
  wanted, which the owner sees and deletes. It cannot lose text.
- Correcting or shortening a note stays with the owner, or with an agent that
  edits the note directly and answers for it.
- A note that leaves code open cannot be appended to until it is closed.
- Two notes of one name in different folders, which Obsidian allows, cannot
  be made with `create`.
- A write that loses the race with the owner's own save, or with another
  run of the tool, is refused and has to be asked for again.
- What Obsidian reads and the scanner does not, such as HTML and link
  reference definitions, can still be changed in meaning by text that is
  added: the promise holds for what the scanner knows.
- On Windows there is no lock, so two runs writing one note at the same
  moment are not kept apart there.
- The text is added as given. Whether it is true, or written the way the
  owner writes, is not something the tool can judge.
