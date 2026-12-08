# Asking the vault

A vault is a knowledge base, but only for someone who can open Obsidian. An AI
agent sees a folder of files: to learn what you know about a topic it has to
list folders, guess file names and read whole notes, which is slow and fills
its context with text it did not need. These commands give it the short
answer instead, on lines it can act on:

```
$ obsidian-powertool find leader election --limit 2
notes/Leader election.md  [distributed_system]  state=shaky  152 words  found in: name, text
    A process that notices the coordinator is silent sends ELECTION to every process with a higher id.
notes/RAFT.md  [distributed_system]  state=solid  1090 words  found in: heading, text
    under 'Leader election' (64 words): A follower that hears no heartbeat becomes a candidate.
... and 19 more; raise the limit to see them.

Linked with these:
notes/Consensus.md  [distributed_system]  799 words  linked with: Leader election, RAFT
```

Every line names one note: its path, its tags, the front matter fields you
chose to show, and its length, so the agent knows what reading it will cost.
Under a match stands the section that says most about the topic, so of a
long note the agent can read those 64 words and leave the other thousand.

| Command | Prints | An agent uses it to |
|---|---|---|
| `summary` | the vault's notes counted by folder, by tag and by language, below a note about you | learn who it is working with and what the vault covers, once per session |
| `find WORD...` | the notes about a topic, best first, then notes linked with them | see what you already wrote before it explains or builds on a topic |
| `notes` | the notes with a tag, in a folder, with a field set, or changed lately | list an area, every note in some state, or what you worked on this week |
| `gather WORD...` | the text of the best notes and sections on a topic, up to a number of words | get what you wrote about a topic in one call, at a cost it chooses |
| `show NOTE` | one note: what it links to, what links to it, and its text | read a note, or with `--no-text` follow links from note to note |
| `show NOTE#Heading` | one section of a note, or with `#^id` one block | read the part that matters; `--outline` lists the sections first |
| `unwritten` | the notes that are linked but not written yet, the most linked first | tell you what your notes point at and never explain |
| `tasks` | the open tasks, `- [ ] text`, with their note, line and heading | see what you still mean to do |
| `set NOTE FIELD=VALUE` | the change it made | record something about a note, such as how well you recalled it |
| `append NOTE[#HEADING] TEXT` | where the text went | add to a note, or to one section of it |
| `create PATH [TEXT]` | the new note, and the notes that linked it already | write a note the vault does not have yet |

Three commands write. `set` changes one line of one note's front matter, or
gives a note without front matter one holding that field. `append` and
`create` only add: text at the end of a note or of a section, and a note
where none is. Neither can replace or remove a character that is there.

## Which vault

The vault named by `--vault`, else the vault the command runs inside (the
nearest folder with `.obsidian` in it), else the one the `OBSIDIAN_VAULT`
environment variable names, else the vault Obsidian has opened on this
computer when it is the only one. So with one vault there is nothing to set.
With several, set the variable once, and the commands work from any folder,
which is where an agent usually is.

## Telling your agent

An agent uses the commands once it knows they exist. One paragraph in its
instructions is enough, for example in a `CLAUDE.md`:

```markdown
My notes are an Obsidian vault, and it is the record of what I know. Before
you explain a topic to me or build on one, run `obsidian-powertool gather
<topic>` to read what I wrote about it. `obsidian-powertool find <topic>`
lists the notes and the section of each that says most, and
`obsidian-powertool show "<note>#<heading>"` prints one section.
`obsidian-powertool summary` says who I am and what the vault covers, and
which languages my notes are written in. The search compares words: when I
ask in another language than a note's, or in other words, add the topic in
those words with `--also "<wording>"`.
```

## As an MCP server

Many programs give their agent tools through servers of the Model Context
Protocol (MCP), and for an agent without a shell, such as one in a desktop
chat application, that is the only way to a vault. `obsidian-powertool mcp`
is such a server: the program the agent runs in starts it, and every query
of this chapter becomes a tool the agent can call, named as the command, with
arguments named after its options.

[Start here](../README.md#start-here) shows how to add the server to Claude.
Most other programs keep a list of servers in a JSON file, where this one is:

```json
{"mcpServers": {"vault": {"command": "uvx", "args": ["obsidian-powertool", "mcp"]}}}
```

`uvx` fetches `obsidian-powertool` the first time and runs it, so nothing has
to be installed first but [uv](https://docs.astral.sh/uv/) itself. Where it is installed already, `"command":
"obsidian-powertool", "args": ["mcp"]` starts the same server.

With several vaults on the computer, add `--vault` and the folder: `"args":
["obsidian-powertool", "mcp", "--vault", "/home/me/vault"]`.

A desktop application may not look for commands where your shell does. If it
cannot start the server, give it the whole path that `which uvx` prints.

The Claude Desktop extension holds the program's code, has the application
fetch what it depends on, and serves only the tools that read. Its first
start needs an internet connection.

A tool returns the lines its command prints. The server also sends
instructions on when to use which tool; a program that passes them on to its
agent needs no paragraph like the one in "Telling your agent". The vault is
read anew for every call: what you write in Obsidian while the agent works is
in its next answer.

The server only reads. Started with `--write` it also has `set`, `append` and
`create`, so the agent can add to your notes; the program you use still
decides whether the agent may call a tool unasked, and the server marks which
tools only read.

The server depends on nothing beyond `obsidian-powertool` itself. It
speaks the protocol as programs spoke it until 2025, opening with a
handshake, and as revision 2026-07-28 defines it, without one.

## Choosing notes

`notes`, `find`, `gather`, `unwritten` and `tasks` take the same options, and
a note must pass all of them:

```sh
obsidian-powertool notes --tag embedded          # the tag, or one nested below it
obsidian-powertool notes --where state=shaky     # a front matter field says so
obsidian-powertool notes --where state=          # the field is not set
obsidian-powertool notes --where state           # the field is set to anything
obsidian-powertool notes --changed 7d            # changed in the last week; also 24h, 2w, 2026-12-01
obsidian-powertool notes --orphans               # no other note links to it
obsidian-powertool find raft --folder notes --tag distributed_system
```

Tags come from the front matter and from `#tags` in the text. A field is any
key of your front matter. The tool doesn't know what `state` means; it
compares what the note says, and your about note can tell the agent what you
mean by it.

## What is recent, unwritten and open

```sh
obsidian-powertool notes --changed 7d --newest   # what you worked on this week, newest first
obsidian-powertool unwritten --tag distributed   # what those notes link to and nobody wrote
obsidian-powertool tasks --folder projects       # what is still open there
```

An agent that starts a session with the first line knows what you are in the
middle of; with `--changed` or `--newest` each line ends with the day the
note changed. The second lists the unwritten notes: every `[[link]]` to a
note that does not exist, with the notes that link it. Its options choose
the notes whose links are read, and a link to another kind of file, such as
a PDF, is not counted. `tasks` prints open tasks, also those inside quotes
and callouts; `--all` adds the done ones and those with a status of your
own, such as `- [/]`.

The moment a note changed is its file's modification time, so a vault
freshly cloned from Git says every note changed at the moment of the clone.

## Adding to the vault

```sh
obsidian-powertool append "RAFT#Log" "Entries are never rewritten."
obsidian-powertool append Journal - < today.md                       # the text comes from the input
obsidian-powertool create notes/Paxos "A protocol." --tag distributed --field state=new
```

`append` puts the text at the end of the note, or with `#HEADING` at the end
of what that section says itself, above its deeper sections. It leaves a
blank line above the text, except that a list item continues the list above
it and text right below a heading follows it directly. The heading is given
whole, in any case: its start, which is enough for `show`, is not enough to
write by, and a heading the note has twice is refused, as the place would be
a guess. Text may bring headings of its own, deeper than the section it goes
into and not ones the note has already, so that every link to a heading
keeps leading where it led.

Before the note is written, it is read back with the text in it: unless
every heading and link outside the text is read as before, nothing is
written. That refuses text that opens code, a comment or a formula and never
closes it, and text added to a note that leaves code open. A note that
changed between being read and being written, because you saved it in
Obsidian meanwhile, is not written either, and two agents adding to one note
at the same moment each get their text in or are told to ask again.

`create` takes the note's path in the vault, with or without `.md`, and makes
the folders above it. A note that is there is never replaced. A path that
differs from an existing one only in the case of its letters is refused, and
so is a name another note has anywhere in the vault, because a link by that
name could then lead to the new note instead. When other notes link the new one already, it says
which, so `unwritten` followed by `create` is how an agent fills what your
notes point at. Without text the note is a placeholder, and text that starts
with front matter of its own is taken as the whole note.

## Finding

A searched word counts most in a note's name or alias, then in its tags, its
headings and its text. Case and accents don't matter, and a word of three
letters or more also matches the start of a longer one: `problem` finds
`ABA problém`, and `replic` finds `replication`. A note that holds only some
of the words keeps that share of its score. Below the matches come the notes
linked with most of them, which are often the ones a topic rests on.

A word that few notes hold counts for more than one that most of them hold,
so an agent can ask the way it thinks: in `how does the watchdog reset the
chip`, the words `watchdog`, `reset` and `chip` decide. The usual English
words of a question (`what`, `how`, `do`, `about`, `notes`...) are not
searched, unless the topic is nothing else, and a typed plural also finds
its singular.

The search compares words, not meanings: a note written in Czech is not
found by an English word it does not hold. An agent knows the other words, so
`find` and `gather` take the topic in other wordings as well:

```sh
obsidian-powertool gather leader election --also "volba koordinátora" --also "bully algorithm"
```

Each wording is searched for on its own, and a note is found by the one it
holds most of, so the Czech note is not held to the English words too. So
that the agent knows which words to add, the summary says which languages
the notes are written in:

```
written in: Czech 40, English 25
```

A note's language is told by the small words every text is full of, such as
`the` and `and`, for the languages the tool knows; a note too short to tell
is not counted, and neither is code.

## Reading less

A long note rarely matters whole. These read only the part that does:

```sh
obsidian-powertool show RAFT --no-text --outline    # its sections and how long each is
obsidian-powertool show "RAFT#Leader election"      # one section, with the deeper sections inside it
obsidian-powertool show "RAFT#^votes"               # one block, marked ^votes in the note
obsidian-powertool gather leader election --max-words 800
```

`show` takes a heading in any case, or only its start when no other heading
of the note starts that way. Sections that share the heading are printed one
after the other.

`gather` is the search and the reading in one call. It takes the best
matches in order: a short note whole, a long one as what its best section
says itself, without the deeper sections, and a long note named for the
topic whole when it fits. It prints up to the number of words you give, 1500
without `--max-words`: a short note that no longer fits whole gives its best
section instead, a match still too long for what is left is skipped and
listed below as not gathered, and shorter ones after it are still taken. The
best match is printed even when it alone is longer. Notes that hold only the
common words of the topic are left out.

Links are resolved the way Obsidian resolves them, across the whole vault: a
note in the linking note's folder first, then a path from the vault's root,
then any note whose path ends that way.

## Settings

Settings are optional, and live under `query` in the vault's
`.obsidian-powertool.yaml`, the same file that configures publishing.

```yaml
query:
  about: "About me"        # a note printed in the summary, about the vault or you
  fields: [state]          # fields shown beside every note and counted in the summary
  exclude: [templates]     # folders and notes that these commands leave out
```

The about note is where you describe yourself and your vault to an agent, in
your own words. With `fields: [state]`, every line shows the note's state, and
the summary counts each folder's and tag's notes by it:

```
Tags
  distributed_system  75  state: shaky 12, solid 4, (unset) 59
  embedded            11  state: shaky 1, (unset) 10
```

`--json` prints any answer as JSON, for a program.
