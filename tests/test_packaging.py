"""What is shipped beside the package agrees with the package: the Claude Desktop extension's manifest."""

import json
import re
from pathlib import Path

from obsidian_powertool.query.mcp_server import TOOLS

REPOSITORY = Path(__file__).parent.parent
MANIFEST = json.loads((REPOSITORY / "mcpb" / "manifest.json").read_text(encoding="utf-8"))


class TestExtensionManifest:
    def test_the_extension_has_the_version_of_the_package(self):
        declared = re.search(r'^version = "(.+)"$', (REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE)
        assert MANIFEST["version"] == declared.group(1)

    def test_the_extension_lists_the_tools_a_server_that_only_reads_has(self):
        assert [tool["name"] for tool in MANIFEST["tools"]] == [tool.name for tool in TOOLS if not tool.writes]

    def test_the_extension_starts_the_server_without_the_option_to_write(self):
        arguments = MANIFEST["server"]["mcp_config"]["args"]
        assert arguments[-4:] == ["obsidian-powertool", "mcp", "--vault", "${user_config.vault}"]
        assert "--write" not in arguments
