# Publishing a vault

## Quick start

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

### Holding notes back

A draft will be published one day. For notes that never may be, such as notes
about your work, add rules under `never_publish`:

```yaml
never_publish:
  - folder: "private"              # every note below this vault folder
    links: error
  - front_matter: { tags: work }   # every note tagged work
    links: error
  - front_matter: { status: wip }  # every note whose status says wip
    links: text
```

- **A rule names a folder, or one front matter field and its value.** A field
  that lists several values says each of them. Write one rule per field.
- **`tags` is read generously.** A tag written in the note's text counts,
  `#work` as much as `tags: [work]`, and so does a nested tag, `work/printer`,
  in any case. Even `#work` inside code or a comment counts, where Obsidian
  shows no tag: better one note too many held back. Any other field must say
  exactly the rule's value: `status: WIP` is not `wip`.
- **`links` says what happens when a published note links the note.** With
  `text` the link becomes its plain text, as for a draft. That still puts the
  note's name on your site. With `error` the run stops and names the place, so
  nothing is published until you remove it.
- **With `error`, every way of naming the note counts:** `[[Plan]]`,
  `[[private/Plan]]`, `![[Plan]]`, a Markdown or HTML link, and the file name
  `Plan.md` or the path `private/Plan` written anywhere in a published note,
  in code and front matter too. The error shows the line. Behind another
  folder, as in `docs/Plan.md`, the name is another file's and is fine. The note is found wherever it is in the vault, mapped or not. When a
  published note has the same name, `[[Plan]]` means that one and is fine;
  naming the held-back note's folder is still an error.
- **The rules add to the draft rule,** which every vault has. When several
  rules hold one note back, `error` wins.
- **A held-back folder must exist and can't be mapped.** A misspelt folder
  would hold nothing back, so it stops the run. A mapping of a folder above
  it is fine: the notes below the held-back folder are left out.

A tag only protects the notes that carry it. To be sure, keep such notes in a
folder you never map, and hold that folder back as well.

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
[docs/normalized-markdown.md](normalized-markdown.md), so you can build a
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
| a link to, or the file name of, a note held back with `links: error` | an error; nothing is published |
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
| `forbidden-link` | error | a note names a note that a `never_publish` rule with `links: error` holds back |
| `dataview-query` | warning | a Dataview query was left out, since only Obsidian can run it |

`obsidian-powertool check` runs every check and writes nothing. That makes it
a good pre-commit hook.

## Running it automatically

**As a pre-commit hook** in your vault, so a broken note can't even be
committed. In the vault's `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/schrodlm/obsidian-powertool
    rev: v0.6.0
    hooks:
      - id: obsidian-validate
```

**In CI**, install the tool and run it with your config whenever the vault
changes, then commit the converted pages to your site's repository.
