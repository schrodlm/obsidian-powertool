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
Obsidian. With several, see [Which vault](docs/asking.md#which-vault).

## Contents

- [Asking the vault](docs/asking.md)
- [Publishing a vault](docs/publishing.md)
- [Reference](docs/reference.md)
- [Development](#development)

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
