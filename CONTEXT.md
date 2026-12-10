# obsidian-powertool

Publishes chosen folders of an Obsidian vault to a static site: it turns
Obsidian's own syntax into what the site understands, and checks the notes
before anything is published. It also answers queries about the vault, for an
AI agent that works with the vault's owner, and lets that agent add to the
vault without taking anything away.

## Language

### Source

**Vault**:
The Obsidian folder the notes are written in. The single source of everything
the site shows.
_Avoid_: repository, notes folder

**Note**:
One Markdown file in the vault.
_Avoid_: document, file, post (for a note in general)

**Mapping**:
A site folder and the vault folders whose notes are published into it. A note
belongs to the most specific mapped vault folder that holds it, so mapping
`uni` and `uni/master/courses` publishes each course once.
_Avoid_: route, source mapping

### Publishing

**Published note**:
A note in a mapped folder that no never-publish rule holds back and that is no
placeholder.

**Never-publish rule**:
A line of the config that holds notes back from the site: every note below a
vault folder, or every note whose front matter says a value in a field. It
also says what a published note's link to such a note becomes: plain text, or
an error that stops the run. Several rules can hold one note back; an error
then wins over plain text.
_Avoid_: exclusion, blacklist, filter, private note

**Held-back note**:
A note a never-publish rule keeps off the site, mapped or not.
_Avoid_: secret note, hidden note, excluded note

**Forbidden link**:
A place where a published note names a held-back note whose rule makes links
an error: a link of any kind, or the note's file name written out.
_Avoid_: leak, private link, broken link

**Draft**:
A note marked `draft: true`. It is held back by the one never-publish rule
every vault has, and links to it become plain text.
_Avoid_: unpublished note, work in progress

**Placeholder**:
A note with nothing below its front matter, usually created by following a link
to a note not written yet. It is not published.
_Avoid_: empty page, stub

**Unwritten note**:
A note that a link names but that does not exist yet. A link to it becomes plain
text.
_Avoid_: broken link, missing note

**Page**:
What a published note becomes on the site: one file in the site folder of its
mapping.
_Avoid_: output file, converted note

**Slug**:
The URL-safe name of a page, made from the note's name in lowercase ASCII words
joined by hyphens.
_Avoid_: filename, permalink

**Address**:
The URL a site serves a page at, which links point at. It is made of its site
folder's start, the page's path below its vault folder, and its site's shape:
`/courses/` + `nswi035-principy-distribuovanych-systemu` + `.html`.
_Avoid_: permalink, URL format

**Title**:
The name a page shows, kept in its front matter: the note's name, such as
`ABA problém`, unless the note's front matter already gives one. Every page has
one, because its slug loses the note's name.
_Avoid_: page name, heading

**Clash**:
Two published notes whose pages would have the same slug in the same folder.
It fails the run.
_Avoid_: collision, duplicate

### Links

**Link**:
A reference from one note to another, written `[[note]]` or `[[note|text]]`.
_Avoid_: wikilink (except when contrasting with Markdown links), reference

**Heading link**:
A link to one heading of a note, written `[[note#Heading]]`. On the site it
points at that heading's anchor.
_Avoid_: section link, anchor link

**Anchor**:
The id a site gives a heading, which heading links point at.
_Avoid_: fragment, heading id

**Embed**:
A note or image shown inside another note, written `![[...]]`.
_Avoid_: transclusion, include

### Running

**Run**:
One conversion of the vault into the site. It either completes and replaces the
site's published folders, or changes nothing.
_Avoid_: sync, build

**Validation**:
The checks a run makes before writing anything. Run on their own, they are what
the pre-commit hook does.
_Avoid_: linting, verification

**Check**:
One kind of problem, and how validation finds it. Its name, such as
`missing-heading`, is printed with every problem it finds.
_Avoid_: rule, lint

**Problem**:
One thing a check found, with its note, line and severity. An error leaves no
sensible page to write and stops the run. A warning still leaves one, and never
stops it.
_Avoid_: issue, diagnostic

**Export**:
One named destination in the config: a site, the processor its pages are written for, and the folders published to it. A run writes one export.
_Avoid_: target, output (for the destination)

**Processor**:
How one kind of site, such as Jekyll or normalized Markdown, expects a run's
pages to be written. The core resolves every note, heading and image, and asks
the processor only where sites differ: a page's path and address, its heading
anchors, the front matter fields the site needs (such as a Jekyll layout), and
the Markdown text of structures such as images. It never reads the vault.
_Avoid_: target, converter, renderer, exporter

### Asking

**Query**:
One question asked of the vault, such as which notes are about a topic. It
reads every note of the vault, published or not, and writes nothing. Changing
a field, adding text to a note and creating a note are commands of their own,
not queries.
_Avoid_: search (for a query in general), lookup, command

**Field**:
One `key: value` of a note's front matter. A query compares and counts what a
field says without knowing what it means.
_Avoid_: property, attribute, metadata

**Tag**:
A word a note files itself under, given in its front matter or as `#tag` in
its text. A nested tag, `#area/topic`, is also filed under `area`.
_Avoid_: label, category

**Topic**:
The words a search or a gathering is about, as typed. The words of a question
around them, such as "what do I know about", are not part of it.
_Avoid_: query (a query is the whole question), keywords, search term

**Wording**:
The topic said one way. A search or a gathering may be given several, in
other words or in the language the notes are written in, and matches a note
by the wording it holds most of.
_Avoid_: synonym (a wording may be a translation), alias (an alias names a note), variant

**Section**:
A heading of a note with everything below it, up to the next heading of its
level or above. The text above a note's first heading is a section without a
heading.
_Avoid_: chapter, chunk

**Block**:
A paragraph or list item a note marks with `^id`, so a link can name it.
_Avoid_: paragraph, anchor

**Part**:
What follows the `#` when a note is named: its sections with that heading,
or one block.
_Avoid_: fragment, anchor

**Gathering**:
The text of the best matches for a topic, put together up to a number of
words. Each note in it gives one **contribution**: the whole note, or what
one of its sections says itself.
_Avoid_: context, digest, bundle

**Orphan**:
A note that no other note links to.
_Avoid_: unlinked note, isolated note

**Changed**:
When a note's file was last written, as the file system says.
_Avoid_: modified, updated, edited

**Task**:
A list item of a note that starts with a pair of brackets, `- [ ] text`. It
is open while the brackets hold a space; any other character is a status,
`x` for done.
_Avoid_: todo, checkbox, action item

**Summary**:
A query's count of the whole vault: its notes by folder, by tag and by what
chosen fields say.
_Avoid_: overview, map, index

**About note**:
The note a vault's settings name to describe the vault or its owner. The
summary prints its text below the vault's counts.
_Avoid_: profile, readme

**Normalized Markdown**:
The processor-neutral form of a page that any site can build on, defined by a
versioned specification.
_Avoid_: plain Markdown, neutral markdown, generic output
