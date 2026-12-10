# Reference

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

## Command line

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
obsidian-powertool find WORD... [--also WORDING]... [--limit N] [SELECTION]
obsidian-powertool gather WORD... [--also WORDING]... [--max-words N] [SELECTION]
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
| `--also WORDING` | on `find` and `gather`, the topic in other words, or in the language the notes are written in; repeat for several |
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

## Config file

| Key | Means |
|---|---|
| `paths.obsidian_root` | the vault; relative paths start at the config file |
| `paths.output_root` | where the site's pages go |
| `source_mappings` | the mappings: `source` or `sources`, `destination`, and an optional `url` where their URLs start |
| `never_publish` | rules that hold notes back from the site: `folder`, or `front_matter` with one field and its value, and `links`, `text` or `error`, for what a link to such a note becomes |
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

[config.yaml](../config.yaml) is a commented example.
