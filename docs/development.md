# Development

```sh
pip install -e ".[test]"
pytest
```

To release a version, I set it in `pyproject.toml` and in
`mcpb/manifest.json`, commit, and push a tag of that version, such as
`v0.6.1`. The release workflow runs the tests, publishes the package to PyPI
and makes a GitHub release with the Claude Desktop extension attached. PyPI
accepts the upload because the project there names this repository's release
workflow, and its environment `pypi`, as its trusted publisher; no password
is kept anywhere.

The design is written down in the repository:
- [CONTEXT.md](../CONTEXT.md): the project's vocabulary, such as note, mapping,
  page and processor.
- [docs/adr/](adr/): the decisions behind the design, one file each.
- [docs/normalized-markdown.md](normalized-markdown.md): the format the
  `markdown` processor writes.
