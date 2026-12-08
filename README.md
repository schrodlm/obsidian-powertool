# obsidian-powertool

[![Tests](https://github.com/schrodlm/obsidian-powertool/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/schrodlm/obsidian-powertool/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/schrodlm/obsidian-powertool)](https://github.com/schrodlm/obsidian-powertool/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/obsidian-powertool)](https://pypi.org/project/obsidian-powertool/)

obsidian-powertool makes an Obsidian vault useful outside Obsidian. It does
three things:

- **Gives AI agents the context of your notes.** An agent such as Claude
  reads what you wrote on a topic before it answers, and can add to your
  notes when you let it.
- **Publishes your notes.** Chosen folders become pages for a website, with
  any static site generator.
- **Is a command-line tool.** Everything above is one command, for you, your
  scripts and your agents: `obsidian-powertool find raft`.

The same question, asked without the vault and with it:

![The same question asked twice: first answered from nowhere, then from the vault's notes](https://raw.githubusercontent.com/schrodlm/obsidian-powertool/master/docs/media/ask.gif)

And the same notes, published as a website:

![A note as written in Obsidian turns into a page of a website](https://raw.githubusercontent.com/schrodlm/obsidian-powertool/master/docs/media/publish.gif)

## Start here

| You use | Needs | Do this |
|---|---|---|
| Claude Desktop | nothing | Download `obsidian-powertool.mcpb` from the [latest release](https://github.com/schrodlm/obsidian-powertool/releases/latest), double-click it, choose your vault's folder |
| Claude Code | [uv](https://docs.astral.sh/uv/) | `claude mcp add vault -- uvx obsidian-powertool mcp` |
| Another agent | [uv](https://docs.astral.sh/uv/) | Add `uvx obsidian-powertool mcp` to its MCP servers: [how](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#as-an-mcp-server) |
| The command line | Python 3.10 or newer | `pip install obsidian-powertool`, then `obsidian-powertool summary` |

Then ask the agent something your notes answer. It can only read them until
you [let it add](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#as-an-mcp-server). More than one vault on the
computer: [which one](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md#which-vault).

## What you can ask

| You say | You get |
|---|---|
| "Why are Raft's election timeouts random?" | an answer from what your notes say about it, best notes first |
| "What did I work on this week?" | the notes you changed, newest first |
| "What do I keep linking to and never wrote?" | the notes that are linked and not there, most linked first |
| "What is still open?" | every open task, with its note and heading |
| "Add that to my RAFT note, under Leader election." | the text at the end of that section, nothing else changed (once you let it add) |

## Why this one

- **It reads little.** One call returns the notes and sections that matter,
  not the whole vault, so the conversation stays short.
- **It cannot damage your notes.** Even when you let it add, it can add text
  and set front matter fields, and cannot delete or rewrite what you wrote.
- **Nothing to set up around it.** No plugin, no account, and Obsidian need
  not be running. The tool sends nothing anywhere.
- **It follows your links, aliases, tags and tasks** the way Obsidian does.

## Read on

- [Asking the vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/asking.md): everything an agent can ask, and the
  other ways to connect one.
- [Publishing a vault](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/publishing.md): from a config file to a site.
- For programmers: [Reference](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/reference.md) and
  [Development](https://github.com/schrodlm/obsidian-powertool/blob/master/docs/development.md).
