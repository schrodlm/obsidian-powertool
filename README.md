# obsidian-powertool

[![Tests](https://github.com/schrodlm/obsidian-powertool/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/schrodlm/obsidian-powertool/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/schrodlm/obsidian-powertool)](https://github.com/schrodlm/obsidian-powertool/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/obsidian-powertool)](https://pypi.org/project/obsidian-powertool/)

Your Obsidian vault, for your AI agent and for your website. An agent is an
AI program, such as Claude, that can use tools on your computer.

- **Ask.** The agent answers from your notes, reading only the ones that
  matter.
- **Add.** It can add to your notes, and cannot delete or rewrite their
  text. Off by default.
- **Publish.** Chosen folders become pages for any static site generator. A
  link to a note that is not there is caught first.

You keep writing in Obsidian. No plugin, no account, and the app need not be
running. The tool sends nothing anywhere; the agent sees only what it asks
for.

## Start here

| You use | Needs | Do this |
|---|---|---|
| Claude Desktop | nothing | Download `obsidian-powertool.mcpb` from the [latest release](https://github.com/schrodlm/obsidian-powertool/releases/latest), double-click it, choose your vault's folder |
| Claude Code | [uv](https://docs.astral.sh/uv/) | `claude mcp add vault -- uvx obsidian-powertool mcp` |
| Another agent | [uv](https://docs.astral.sh/uv/) | Add `uvx obsidian-powertool mcp` to its MCP servers: [how](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#as-an-mcp-server) |
| The command line | Python 3.10 or newer | `pip install obsidian-powertool`, then `obsidian-powertool summary` |

Then ask the agent something your notes answer.

- With one vault on the computer there is nothing to set: it is found
  through Obsidian. With several, see [Which vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#which-vault).
- Added in one of the first three ways, the agent can only read your notes.
  [Letting it add](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#as-an-mcp-server) is one option.

## What the agent gets

One call instead of opening notes one by one:

```
$ obsidian-powertool find leader election --limit 2
notes/Leader election.md  [distributed_system]  state=shaky  152 words  found in: name, text
    A process that notices the coordinator is silent sends ELECTION to every process with a higher id.
notes/RAFT.md  [distributed_system]  state=solid  1090 words  found in: heading, text
    under 'Leader election' (64 words): A follower that hears no heartbeat becomes a candidate.
... and 19 more; raise the limit to see them.
```

Every line names a note, its tags, its length and the front matter fields
you choose to show (here `state`), so the agent knows what reading it will
cost.

| Command | Answers |
|---|---|
| `summary` | Whose vault is this, and what does it cover? |
| `gather WORD...` | What do the notes say about this topic, in at most so many words? |
| `find WORD...` | Which notes are about this topic, and which are linked with them? |
| `notes` | Which notes have this tag, sit in this folder, or changed this week? |
| `show NOTE` | What does this note, or one section of it, say and link to? |
| `unwritten` | Which notes are linked and not written yet? |
| `tasks` | What is still open? |

Three more write: `set` one front matter field, `append` text to the end of
a note or section, `create` a note that is not there. Every command is a
tool of the MCP server under the same name, the three that write only when
it is started with `--write`. [Asking the vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md) describes
them all.

## Publishing

Needs the command-line install from above.

1. Write `.obsidian-powertool.yaml` in the vault's root:

   ```yaml
   paths:
     obsidian_root: "."
     output_root: "../my-site/src/content"
   source_mappings:
     - source: "notes"                # a folder in your vault
       destination: "notes"           # where its pages go, below output_root
   images:
     source_dir: "assets/images"      # inside the vault
     destination_dir: "assets/img"    # inside output_root
   processor:
     type: markdown                   # or jekyll
   ```

2. Check the notes from the vault's root; this writes nothing:
   `obsidian-powertool check`
3. Publish: `obsidian-powertool publish`. The first time add `--force`,
   which creates the site's folders.

Problems are printed with their note and line, and the site changes only
when the whole run succeeds. More: [Publishing a vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/publishing.md).

## Documentation

- [Asking the vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md): every command, choosing notes, the MCP
  server, settings.
- [Publishing a vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/publishing.md): mappings, site formats, checks,
  automation.
- [Reference](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/reference.md): every option and config key, and what
  changed for those who used `obsidian-md-converter`.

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
- [CONTEXT.md](https://github.com/schrodlm/obsidian-powertool/blob/master/CONTEXT.md): the project's vocabulary, such as note, mapping,
  page and processor.
- [docs/adr/](https://github.com/schrodlm/obsidian-powertool/tree/master/docs/adr): the decisions behind the design, one file each.
- [docs/normalized-markdown.md](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/normalized-markdown.md): the format the
  `markdown` processor writes.
