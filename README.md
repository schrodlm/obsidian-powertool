# obsidian-powertool

Two things for an Obsidian vault, in one command:

- **Publish** chosen folders to a static site, with any site generator you
  like. Your notes are checked first, so a link to a note that is not there
  never reaches the site.
- **Ask** the vault what its notes say, from the command line. This is made for
  AI agents: an agent that works with you can find what you have written about
  a topic in one call, and read only the notes that matter. It can also add
  to your notes, by commands that cannot take away what you wrote. An agent
  without a shell gets the same as tools of an MCP server.

You keep writing in Obsidian. Nothing here needs the Obsidian app running.

## Start here

**In Claude Desktop.** Download `obsidian-powertool.mcpb` from the
[latest release](https://github.com/schrodlm/obsidian-powertool/releases/latest),
double-click it, and choose the folder of your vault when asked. Then ask
Claude something your notes answer. Installed this way, Claude can read your
notes and cannot change them. The first start needs an internet connection.

**In Claude Code**, with [uv](https://docs.astral.sh/uv/) installed:

```sh
claude mcp add vault -- uvx obsidian-powertool mcp
```

**In any other program that takes MCP servers**, add this to its list of
servers:

```json
{"mcpServers": {"vault": {"command": "uvx", "args": ["obsidian-powertool", "mcp"]}}}
```

**On the command line**, to publish a vault or to ask it yourself:

```sh
pip install obsidian-powertool
obsidian-powertool summary
```

With one vault on the computer there is nothing to set: it is found through
Obsidian. With several, see [Which vault](#which-vault).

## Contents

- [Install](#install)
- [Asking the vault](#asking-the-vault)
- [Publishing: quick start](#publishing-quick-start)
- [Choosing what to publish](#choosing-what-to-publish)
- [Choosing the site format](#choosing-the-site-format)
- [What happens to your notes](#what-happens-to-your-notes)
- [Checks](#checks)
- [Running it automatically](#running-it-automatically)
- [Reference](#reference)
- [Development](#development)

## Install

You need Python 3.10 or newer.

```sh
pip install obsidian-powertool
```

This installs the `obsidian-powertool` command. With
[uv](https://docs.astral.sh/uv/), `uv tool install obsidian-powertool` does
the same and keeps it apart from your other Python packages, and `uvx
obsidian-powertool` runs it without installing anything first.

The tool was called `obsidian-md-converter` before version 0.4.0. That command
still works, with the options it had, and tells you its new name. When you
move to the new one: `--validate` became the `check` command, a run without it
became `publish`, and both read `.obsidian-powertool.yaml` from the folder you
run them in, so a config file with that name in the vault's root needs no
`--config`. The pre-commit hook runs `check`; keep its `args` only while your
config file has another name.

## Asking the vault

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
| `summary` | the vault's notes counted by folder and by tag, below a note about you | learn who it is working with and what the vault covers, once per session |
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

### Which vault

The vault named by `--vault`, else the vault the command runs inside (the
nearest folder with `.obsidian` in it), else the one the `OBSIDIAN_VAULT`
environment variable names, else the vault Obsidian has opened on this
computer when it is the only one. So with one vault there is nothing to set.
With several, set the variable once, and the commands work from any folder,
which is where an agent usually is.

### Telling your agent

An agent uses the commands once it knows they exist. One paragraph in its
instructions is enough, for example in a `CLAUDE.md`:

```markdown
My notes are an Obsidian vault, and it is the record of what I know. Before
you explain a topic to me or build on one, run `obsidian-powertool gather
<topic>` to read what I wrote about it. `obsidian-powertool find <topic>`
lists the notes and the section of each that says most, and
`obsidian-powertool show "<note>#<heading>"` prints one section.
`obsidian-powertool summary` says who I am and what the vault covers.
```

### As an MCP server

Many programs give their agent tools through servers of the Model Context
Protocol (MCP), and for an agent without a shell, such as one in a desktop
chat application, that is the only way to a vault. `obsidian-powertool mcp`
is such a server: the program the agent runs in starts it, and every query
of this chapter becomes a tool the agent can call, named as the command, with
arguments named after its options.

[Start here](#start-here) shows how to add the server to a program. `uvx`
fetches `obsidian-powertool` the first time and runs it, so nothing has to be
installed first but uv itself. Where it is installed already, `"command":
"obsidian-powertool", "args": ["mcp"]` starts the same server.

With several vaults on the computer, add `--vault` and the folder: `"args":
["obsidian-powertool", "mcp", "--vault", "/home/me/vault"]`.

A desktop application may not look for commands where your shell does. If it
cannot start the server, give it the whole path that `which uvx` prints.

The Claude Desktop extension holds the program's code, has the application
fetch what it depends on, and serves only the tools that read.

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

### Choosing notes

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

### What is recent, unwritten and open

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

### Adding to the vault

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

### Finding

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

The search compares words, not meanings. A note written in Czech is not
found by an English word it does not hold; give such a note an alias in the
other language, or let the agent search in the note's language.

### Reading less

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

### Settings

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

## Publishing: quick start

1. **Write a config file** named `.obsidian-powertool.yaml` in your vault's
   root:

   ```yaml
   paths:
     obsidian_root: "."              # the vault; relative paths start at this file
     output_root: "../my-site/src/content"

   source_mappings:
     - source: "notes"              # a folder in your vault
       destination: "notes"         # where its pages go, below output_root

   images:
     source_dir: "assets/images"    # inside the vault
     destination_dir: "assets/img"  # inside output_root

   processor:
     type: markdown                 # plain Markdown for any site
   ```

2. **Check your notes** without writing anything, from the vault's root:

   ```sh
   obsidian-powertool check
   ```

3. **Publish:**

   ```sh
   obsidian-powertool publish --force
   ```

   The config file is found in the folder you run the command in. From
   anywhere else, name it with `--config <file>`.

   `--force` creates the site folders the first time. Without it, a missing
   site folder is an error, which protects you from a typo in a path.

Every problem is printed with its note and line, like a compiler:

```
notes/2PC.md:3: warning: Missing image: flow.png; writing its alt text instead [missing-image]
Transfer completed: 0 error(s), 1 warning(s), 212 files processed
```

**Your site only ever changes when the whole run succeeds.** Pages are written
to a staging folder first and swapped in at the end. If anything fails, the
site stays as it was. Your vault is never changed, unless you ask for `--fix`.

## Choosing what to publish

Only the folders you map are published. Each mapping sends one or more vault
folders into one site folder:

```yaml
source_mappings:
  - source: "notes"
    destination: "notes"
  - sources: ["uni/master/courses", "uni/bachelor/courses"]
    destination: "courses"          # both folders' notes end up here
  - source: "uni"
    destination: "uni"
```

- **Subfolders are kept.** `notes/databases/2PC.md` becomes
  `notes/databases/2pc.md`.
- **The most specific folder wins.** Above, `uni` and `uni/master/courses`
  are both mapped. A course note is published once, into `courses`, and the
  walk of `uni` skips it.
- **One mapping per site folder.** List several vault folders under one
  `sources:` instead of writing two mappings with the same `destination`.
- **Some notes are never published:** notes with `draft: true` in their front
  matter, and empty notes (nothing below the front matter, as when you
  follow a link to a note you haven't written yet). Links to them become plain
  text.

## Choosing the site format

The `processor` section says which kind of site the pages are written for.

### `markdown`: plain Markdown for any site

```yaml
processor:
  type: markdown
```

Generic Markdown that follows no generator's conventions. Links point at the
linked page's file, relative to the linking page, so they work wherever you put
the converted folder, and even on GitHub. Your site turns file links into its
URLs. The full format is written down in
[docs/normalized-markdown.md](docs/normalized-markdown.md), so you can build a
site on it without reading this tool's code.

What your site needs:
- a Markdown renderer with GitHub tables, footnotes, math (`$…$`) and
  Obsidian-style callouts (`> [!note]`);
- a way to turn links to `.md` files into URLs. MkDocs and VitePress do this
  already; Hugo, Jekyll and Eleventy need a setting or a plugin;
- the image folder served at the same path, as a static folder;
- heading ids in GitHub's style, which most renderers use by default.

**If your site serves each page at `/<folder>/<page>/`,** as Astro, Hugo and
Eleventy sites usually do, let the converter write URLs instead, and your site
needs no link plugin:

```yaml
processor:
  type: markdown
  links: urls        # [tmux](/notes/tmux/) instead of [tmux](../notes/tmux.md)
```

A mapping's `url:` changes where its URLs start, as for Jekyll below.

### `jekyll`: a Jekyll site

```yaml
processor:
  type: jekyll
  default_layout: note      # optional: the layout a page gets when it names none
  permalink: pretty         # optional: set it when your _config.yml does
```

Pages are written the way Jekyll expects:
- links point at final URLs, such as `/notes/2pc.html` (or `/notes/2pc/` with
  `permalink: pretty`);
- a post (`layout: post` and a `date:`) is named with its date, as in
  `2024-12-20-turing-machine.md`;
- image sizes are written in kramdown's syntax, `{:width="200"}`.

A site folder named `_courses` is linked as `/courses/…`, as Jekyll does by
default. If your site serves it elsewhere, add `url:` to its mapping:

```yaml
  - source: "uni/courses"
    destination: "_courses"
    url: "/study"           # links become /study/<page>.html
```

## What happens to your notes

| In your note | On the page |
|---|---|
| `[[Other note]]` | a link to its page |
| `[[Other note\|my text]]` | the same, showing `my text` |
| `[[Other note#Heading]]` | a link to that heading, shown as `Other note > Heading` |
| `[[#Heading]]` | a link to a heading in the same page |
| a link to a draft, an empty note, or a note that doesn't exist | its plain text |
| `![[flow.png\|Data flow\|200x100]]` | an image, with its alt text and, for Jekyll, its size |
| `![Figure](flow.png)` | the same image, copied from the vault |
| an image missing from the vault | its alt text, with a warning |
| `%%a comment%%` | removed |
| `==a highlight==` | `**a highlight**`, bold |
| `![[Other note]]`, a note shown inline | a link to that note |
| `[[note#^abc123]]`, a link to one paragraph | a link to the note |
| a ` ```dataview ` query | removed, with a warning |
| anything inside code | left exactly as written |

**File names** become lowercase ASCII words joined by hyphens:
`NSWI035 - Principy distribuovaných systémů.md` becomes
`nswi035-principy-distribuovanych-systemu.md`.

**Front matter** is kept as you wrote it. Every page also gets a `title`, your
note's name with its capitals and accents, unless you gave it one, because the
file name loses them. Tabs in front matter, which YAML doesn't allow, are
read as spaces.

## Checks

Every run checks all notes before writing anything. An **error** stops the
run, and your site isn't touched. A **warning** still publishes, with a
sensible fallback.

| Name | Kind | Means |
|---|---|---|
| `missing-folder` | warning | a mapped vault folder doesn't exist |
| `missing-output-folder` | error | a site folder doesn't exist; run with `--force` to create it |
| `unreadable-note` | error | a note isn't valid UTF-8 text |
| `unusable-name` | error | a note's name has no letters or digits to build a file name from |
| `clash` | error | two notes would be written to the same file |
| `tabs-in-front-matter` | warning | front matter indented with tabs; `--fix` rewrites them as spaces in your vault |
| `invalid-front-matter` | error | front matter that isn't valid YAML |
| `unnamable-page` | error | the site can't name the page, such as a Jekyll post without a `date:` |
| `missing-image` | warning | an image the note shows isn't in the vault; the page shows its alt text |
| `missing-heading` | warning | a link names a heading its note doesn't have; it points at the page |
| `dataview-query` | warning | a Dataview query was left out, since only Obsidian can run it |

`obsidian-powertool check` runs every check and writes nothing. That makes it
a good pre-commit hook.

## Running it automatically

**As a pre-commit hook** in your vault, so a broken note can't even be
committed. In the vault's `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/schrodlm/obsidian-powertool
    rev: v0.4.0
    hooks:
      - id: obsidian-validate
```

**In CI**, install the tool and run it with your config whenever the vault
changes, then commit the converted pages to your site's repository.

## Reference

### Command line

```
obsidian-powertool publish [--config FILE] [--force] [--fix]
                           [--obsidian-root DIR] [--output-root DIR]
                           [--obsidian-image-dir DIR] [--output-image-dir DIR]
obsidian-powertool check   [--config FILE] [--fix] [the same four overrides]
```

| Option | Does |
|---|---|
| `--config FILE` | the config file; without it, `.obsidian-powertool.yaml` in the folder you run the command in |
| `--force` | create missing site folders |
| `--fix` | fix what can be fixed in the vault itself (tabs in front matter) |
| `--obsidian-root`, `--output-root` | override the config's roots; relative to where you run the command |
| `--obsidian-image-dir`, `--output-image-dir` | override the image folders |

Both exit with `1` when there is an error, so scripts and CI notice.

```
obsidian-powertool summary
obsidian-powertool notes [--newest] [SELECTION]
obsidian-powertool unwritten [SELECTION]
obsidian-powertool tasks [--all] [SELECTION]
obsidian-powertool find WORD... [--limit N] [SELECTION]
obsidian-powertool gather WORD... [--max-words N] [SELECTION]
obsidian-powertool show NOTE[#HEADING|#^BLOCK] [--no-text] [--outline]
obsidian-powertool set NOTE FIELD=VALUE
obsidian-powertool append NOTE[#HEADING] TEXT
obsidian-powertool create PATH [TEXT] [--tag TAG]... [--field FIELD=VALUE]...
obsidian-powertool mcp [--vault DIR] [--write]
```

`SELECTION` is any of `--tag TAG`, `--where FIELD[=VALUE]`, `--folder DIR`,
`--changed SINCE` and `--orphans`. Each command also takes `--vault DIR`, and
each but `mcp` takes `--json`.

| Option | Does |
|---|---|
| `--vault DIR` | the vault to ask; without it, the vault the command runs in, else `$OBSIDIAN_VAULT`, else the only vault Obsidian has opened |
| `--json` | print the answer as JSON |
| `--tag TAG` | only notes with the tag or one nested below it; repeat to require several |
| `--where FIELD=VALUE` | only notes whose field says so; `FIELD=` for unset, `FIELD` for set to anything |
| `--folder DIR` | only notes in this folder of the vault |
| `--changed SINCE` | only notes changed within `24h`, `7d` or `2w`, or since a day such as `2026-12-01` |
| `--orphans` | only notes that no other note links to |
| `--newest` | `notes` puts the most recently changed note first |
| `--all` | `tasks` also prints tasks that are not open |
| `--limit N` | how many notes `find` shows; 10 without it |
| `--max-words N` | how many words of text `gather` prints; 1500 without it |
| `--no-text` | `show` leaves the note's text out |
| `--outline` | `show` lists the note's sections and how long each is |
| `--tag TAG`, `--field FIELD=VALUE` | on `create`, a tag and a field of the new note's front matter |
| `--write` | `mcp` also serves the tools that write: `set`, `append` and `create` |

`NOTE` is a note's path, name or alias. When several notes share the name,
give the path. `set NOTE FIELD=` removes the field. A field whose value spans
several lines, such as a list written one item per line, is not changed.
`TEXT` given as `-` is read from the input, which is how text of several
lines is passed. The
commands exit with `1` when they cannot answer: there is no vault, the note is
not there, or the settings are not valid.

### Config file

| Key | Means |
|---|---|
| `paths.obsidian_root` | the vault; relative paths start at the config file |
| `paths.output_root` | where the site's pages go |
| `source_mappings` | the mappings: `source` or `sources`, `destination`, and an optional `url` where their URLs start |
| `images.source_dir` | the vault's image folder, inside `obsidian_root` |
| `images.destination_dir` | where images are copied, inside `output_root` |
| `processor.type` | `markdown` or `jekyll` |
| `processor.links` | Markdown only: `files` (default) or `urls` |
| `processor.default_layout` | Jekyll only: the layout a page gets when it names none |
| `processor.permalink` | Jekyll only: `pretty` for addresses ending in `/` |
| `runtime.validate_only`, `runtime.force_create`, `runtime.fix_source` | defaults for `check`, `--force` and `--fix` |
| `query.about` | the note printed in the summary, below the vault's counts |
| `query.fields` | the front matter fields shown beside every note and counted in the summary |
| `query.exclude` | folders and notes that the asking commands and `set` leave out |

[config.yaml](config.yaml) is a commented example.

## Development

```sh
pip install -e ".[test]"
pytest
```

To release a version, I set it in `pyproject.toml` and in
`mcpb/manifest.json`, commit, and push a tag of that version, such as
`v0.5.0`. The release workflow runs the tests, publishes the package to PyPI
and makes a GitHub release with the Claude Desktop extension attached. PyPI
accepts the upload because the project there names this repository's release
workflow, and its environment `pypi`, as its trusted publisher; no password
is kept anywhere.

The design is written down in the repository:
- [CONTEXT.md](CONTEXT.md): the project's vocabulary, such as note, mapping,
  page and processor.
- [docs/adr/](docs/adr/): the decisions behind the design, one file each.
- [docs/normalized-markdown.md](docs/normalized-markdown.md): the format the
  `markdown` processor writes.
