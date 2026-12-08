"""What the MCP server answers a client: the tools it lists, what a call returns, and what it refuses."""

import io
import json
import os
import shutil
import subprocess
import sys

import pytest

from obsidian_powertool.query.mcp_server import Server, serve

NOTES = {
    ".obsidian/app.json": "{}",
    ".obsidian-powertool.yaml": "query:\n  fields: [state]\n",
    "notes/RAFT.md": "---\ntags: [distributed]\nstate: shaky\n---\nRaft elects a leader. See [[Consensus]].\n\n## Log\n\nEntries are ordered.\n",
    "notes/Consensus.md": "---\ntags: [distributed]\n---\nAgreeing on one value. See [[Paxos]].\n",
    "notes/Leaders.md": "A leader is one process the others follow, and a leader can fail.\n",
    "journal/Today.md": "- [ ] Read the Raft paper\n- [x] Read about a leader\n",
}

STATELESS_META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientCapabilities": {},
}


@pytest.fixture
def root(write_vault):
    return write_vault(NOTES)


@pytest.fixture
def server(root):
    return Server(root, read_only=False, version="1.2.3")


def answered(server: Server, method: str, params: dict | None = None) -> dict:
    """The server's whole answer to one request."""
    request = {"jsonrpc": "2.0", "id": 7, "method": method}
    if params is not None:
        request["params"] = params
    return json.loads(server.reply(json.dumps(request)))


def result_of(server: Server, method: str, params: dict | None = None) -> dict:
    return answered(server, method, params)["result"]


def called(server: Server, tool: str, arguments: dict) -> dict:
    """The result of calling one tool, as a client after a handshake calls it."""
    return result_of(server, "tools/call", {"name": tool, "arguments": arguments})


def text_of(result: dict) -> str:
    assert not result["isError"], result
    return result["content"][0]["text"]


def refusal_of(result: dict) -> str:
    assert result["isError"], result
    return result["content"][0]["text"]


class TestHandshake:
    def test_the_version_a_client_asks_for_is_the_version_it_gets(self, server):
        result = result_of(server, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        assert result["protocolVersion"] == "2025-06-18"
        assert result["capabilities"] == {"tools": {}}
        assert result["serverInfo"] == {"name": "obsidian-powertool", "version": "1.2.3"}

    def test_a_version_the_server_does_not_know_gets_the_newest_it_knows(self, server):
        assert result_of(server, "initialize", {"protocolVersion": "1999-01-01"})["protocolVersion"] == "2025-11-25"
        assert result_of(server, "initialize", {"protocolVersion": ["2025-06-18"]})["protocolVersion"] == "2025-11-25"

    def test_the_instructions_say_how_to_read_and_when_to_write(self, server):
        instructions = result_of(server, "initialize", {"protocolVersion": "2025-06-18"})["instructions"]
        assert "Call `summary` first" in instructions
        assert "`append` and `create` add to the vault" in instructions

    def test_the_instructions_of_a_read_only_server_name_no_tool_that_writes(self, root):
        read_only = Server(root, read_only=True, version="1.2.3")
        instructions = result_of(read_only, "initialize", {"protocolVersion": "2025-06-18"})["instructions"]
        assert "Call `summary` first" in instructions
        assert "append" not in instructions

    def test_a_request_that_names_no_version_gets_only_what_the_handshake_revisions_define(self, server):
        assert set(result_of(server, "tools/list")) == {"tools"}
        assert set(called(server, "summary", {})) == {"content", "isError"}
        assert result_of(server, "ping") == {}


class TestStatelessRevision:
    def test_discovery_names_the_version_the_capabilities_and_the_server(self, server):
        result = result_of(server, "server/discover", {"_meta": STATELESS_META})
        assert result["resultType"] == "complete"
        assert result["supportedVersions"] == ["2026-07-28"]
        assert result["capabilities"] == {"tools": {}}
        assert result["_meta"] == {"io.modelcontextprotocol/serverInfo": {"name": "obsidian-powertool", "version": "1.2.3"}}
        assert result["ttlMs"] > 0
        assert result["cacheScope"] == "public"

    def test_the_list_of_tools_says_how_long_it_stays_fresh(self, server):
        result = result_of(server, "tools/list", {"_meta": STATELESS_META})
        assert result["resultType"] == "complete"
        assert result["ttlMs"] > 0
        assert result["cacheScope"] == "public"

    def test_a_call_is_marked_complete_and_is_not_to_be_kept(self, server):
        result = result_of(server, "tools/call", {"_meta": STATELESS_META, "name": "summary", "arguments": {}})
        assert set(result) == {"resultType", "content", "isError"}
        assert result["resultType"] == "complete"
        assert "4 notes" in text_of(result)

    def test_another_version_is_refused_with_the_one_supported(self, server):
        meta = {**STATELESS_META, "io.modelcontextprotocol/protocolVersion": "2030-01-01"}
        assert answered(server, "tools/list", {"_meta": meta})["error"] == {
            "code": -32022,
            "message": "Unsupported protocol version",
            "data": {"supported": ["2026-07-28"], "requested": "2030-01-01"},
        }

    def test_a_request_without_its_clients_capabilities_is_refused(self, server):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        assert answered(server, "tools/list", {"_meta": meta})["error"]["code"] == -32602

    def test_discovery_that_names_no_version_is_refused(self, server):
        assert answered(server, "server/discover")["error"]["code"] == -32602


class TestTools:
    def test_every_command_that_asks_or_writes_is_a_tool(self, server):
        names = [tool["name"] for tool in result_of(server, "tools/list")["tools"]]
        assert names == ["summary", "gather", "find", "show", "notes", "unwritten", "tasks", "set", "append", "create"]

    def test_a_tool_is_described_by_a_schema_that_takes_no_other_argument(self, server):
        find = next(tool for tool in result_of(server, "tools/list")["tools"] if tool["name"] == "find")
        assert find["inputSchema"]["type"] == "object"
        assert find["inputSchema"]["required"] == ["topic"]
        assert find["inputSchema"]["additionalProperties"] is False
        assert find["inputSchema"]["properties"]["limit"] == {
            "type": "integer", "minimum": 1, "description": "How many notes to list (10 without it).",
        }

    def test_a_tool_that_reads_says_so_and_only_set_can_take_something_away(self, server):
        hints = {tool["name"]: tool["annotations"] for tool in result_of(server, "tools/list")["tools"]}
        assert [name for name, hint in hints.items() if hint["destructiveHint"]] == ["set"]
        assert [name for name, hint in hints.items() if not hint["readOnlyHint"]] == ["set", "append", "create"]
        assert hints["find"] == {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
        assert hints["append"] == {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
        assert hints["create"] == hints["append"]
        assert hints["set"] == {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False}

    def test_a_read_only_server_has_no_tool_that_writes(self, root):
        read_only = Server(root, read_only=True, version="1.2.3")
        names = [tool["name"] for tool in result_of(read_only, "tools/list")["tools"]]
        assert names == ["summary", "gather", "find", "show", "notes", "unwritten", "tasks"]
        assert answered(read_only, "tools/call", {"name": "append", "arguments": {"note": "RAFT", "text": "x"}})["error"] == {
            "code": -32602, "message": "Unknown tool: append",
        }


class TestCalls:
    def test_a_call_returns_what_the_command_prints(self, server):
        assert text_of(called(server, "notes", {"tags": ["distributed"], "where": ["state=shaky"]})) == (
            "notes/RAFT.md  [distributed]  state=shaky  11 words"
        )

    def test_the_summary_counts_the_vault(self, server):
        assert "4 notes" in text_of(called(server, "summary", {}))

    def test_notes_are_chosen_by_folder_by_time_and_by_having_no_links_to_them(self, server, root):
        long_ago = 946684800
        os.utime(root / "notes" / "Consensus.md", (long_ago, long_ago))
        assert text_of(called(server, "notes", {"folder": "journal"})).startswith("journal/Today.md")
        changed = text_of(called(server, "notes", {"folder": "notes", "changed": "7d"}))
        assert "notes/RAFT.md" in changed and "notes/Consensus.md" not in changed
        orphans = text_of(called(server, "notes", {"orphans": True}))
        assert "notes/RAFT.md" in orphans and "notes/Consensus.md" not in orphans

    def test_the_newest_note_comes_first_when_asked(self, server, root):
        long_ago = 946684800
        for name in ("Consensus", "Leaders"):
            os.utime(root / "notes" / f"{name}.md", (long_ago, long_ago))
        assert text_of(called(server, "notes", {"folder": "notes"})).startswith("notes/Consensus.md")
        assert text_of(called(server, "notes", {"folder": "notes", "newest": True})).startswith("notes/RAFT.md")

    def test_the_words_of_a_question_around_a_topic_are_not_searched(self, server):
        assert text_of(called(server, "find", {"topic": "what do I know about raft"})).startswith("notes/RAFT.md")

    def test_a_search_lists_no_more_notes_than_the_limit(self, server):
        every = text_of(called(server, "find", {"topic": "leader"}))
        one = text_of(called(server, "find", {"topic": "leader", "limit": 1}))
        assert "notes/Leaders.md" in every and "notes/RAFT.md  " in every
        assert "... and 2 more; raise the limit to see them." in one

    def test_a_gathering_stops_at_the_words_asked_for(self, server):
        every = text_of(called(server, "gather", {"topic": "leader"}))
        few = text_of(called(server, "gather", {"topic": "leader", "max_words": 12}))
        assert "Raft elects a leader." in every and "one process the others follow" in every
        assert "one process the others follow" in few and "Raft elects a leader." not in few

    def test_a_gathering_takes_the_topic_in_other_wordings(self, server):
        assert "Raft elects a leader." in text_of(called(server, "gather", {"topic": "viewstamped", "also": ["leader"]}))

    def test_a_search_takes_the_topic_in_other_wordings(self, server):
        assert "found in:" in text_of(called(server, "find", {"topic": "viewstamped", "also": ["leader"]}))

    def test_wordings_not_given_as_a_list_are_an_error_the_agent_reads(self, server):
        assert "also" in refusal_of(called(server, "gather", {"topic": "viewstamped", "also": "leader"}))

    def test_a_section_is_shown_by_the_notes_name_and_its_heading(self, server):
        shown = text_of(called(server, "show", {"note": "RAFT#Log"}))
        assert "Entries are ordered." in shown
        assert "Raft elects a leader." not in shown

    def test_a_note_is_shown_without_its_text_and_with_its_outline(self, server):
        shown = text_of(called(server, "show", {"note": "RAFT", "text": False, "outline": True}))
        assert "Raft elects a leader." not in shown
        assert "Log" in shown
        assert "Log" not in text_of(called(server, "show", {"note": "RAFT", "text": False}))

    def test_unwritten_notes_are_listed(self, server):
        assert "Paxos" in text_of(called(server, "unwritten", {}))
        assert "Paxos" not in text_of(called(server, "unwritten", {"folder": "journal"}))

    def test_open_tasks_are_listed_and_the_others_when_asked(self, server):
        assert "Read about a leader" not in text_of(called(server, "tasks", {}))
        listed = text_of(called(server, "tasks", {"all": True}))
        assert "Read the Raft paper" in listed and "Read about a leader" in listed

    def test_a_field_is_set_in_the_note(self, server, root):
        assert text_of(called(server, "set", {"note": "RAFT", "field": "state", "value": "solid"})) == (
            "notes/RAFT.md: state: shaky -> solid"
        )
        assert "state: solid\n" in (root / "notes" / "RAFT.md").read_text(encoding="utf-8")

    @pytest.mark.parametrize("field", ["", "  ", "a=b", "=x"])
    def test_a_field_that_is_no_name_is_refused(self, server, root, field):
        assert refusal_of(called(server, "set", {"note": "RAFT", "field": field, "value": "y"})) == (
            f"Give the field's name alone, such as 'state': '{field}'"
        )
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8") == NOTES["notes/RAFT.md"]

    def test_an_empty_value_removes_the_field(self, server, root):
        text_of(called(server, "set", {"note": "RAFT", "field": "state", "value": ""}))
        assert "state" not in (root / "notes" / "RAFT.md").read_text(encoding="utf-8")

    def test_text_is_added_under_a_heading(self, server, root):
        text_of(called(server, "append", {"note": "RAFT#Log", "text": "They are never rewritten."}))
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8").endswith(
            "Entries are ordered.\n\nThey are never rewritten.\n"
        )

    def test_a_text_of_one_dash_is_that_text_and_no_input_is_read(self, server, root, monkeypatch):
        monkeypatch.setattr("sys.stdin", None)
        text_of(called(server, "append", {"note": "Consensus", "text": "-"}))
        text_of(called(server, "create", {"path": "Dash", "text": "-"}))
        assert (root / "notes" / "Consensus.md").read_text(encoding="utf-8").endswith("\n-\n")
        assert (root / "Dash.md").read_text(encoding="utf-8") == "-\n"

    def test_a_note_is_created_with_its_tags_and_fields(self, server, root):
        created = text_of(called(server, "create", {
            "path": "notes/Paxos", "text": "Another protocol.", "tags": ["distributed"], "fields": ["state=new"],
        }))
        assert created == "notes/Paxos.md: created, 2 words; linked from 1 note: notes/Consensus.md"
        assert (root / "notes" / "Paxos.md").read_text(encoding="utf-8") == (
            "---\ntags: [distributed]\nstate: new\n---\nAnother protocol.\n"
        )

    def test_a_note_created_without_text_is_a_placeholder(self, server, root):
        text_of(called(server, "create", {"path": "notes/Paxos"}))
        assert (root / "notes" / "Paxos.md").read_text(encoding="utf-8") == ""

    def test_a_call_sees_what_changed_in_the_vault_since_the_last(self, server, root):
        (root / "notes" / "Zab.md").write_text("Atomic broadcast.\n", encoding="utf-8")
        assert "notes/Zab.md" in text_of(called(server, "notes", {}))

    def test_an_argument_given_as_null_is_an_argument_left_out(self, server):
        assert text_of(called(server, "notes", {"folder": None, "tags": ["distributed"], "newest": None})) == (
            text_of(called(server, "notes", {"tags": ["distributed"]}))
        )
        assert "4 notes" in text_of(result_of(server, "tools/call", {"name": "summary", "arguments": None}))
        assert "4 notes" in text_of(result_of(server, "tools/call", {"name": "summary"}))


class TestRefusals:
    def test_what_the_vault_cannot_answer_is_an_error_the_agent_reads(self, server):
        assert refusal_of(called(server, "append", {"note": "RAFT#Snapshots", "text": "x"})) == (
            "Cannot add to RAFT.md: it has no heading 'Snapshots'."
        )

    def test_settings_that_are_not_valid_are_an_error_the_agent_reads(self, server, root):
        (root / ".obsidian-powertool.yaml").write_text("query: [\n", encoding="utf-8")
        assert ".obsidian-powertool.yaml" in refusal_of(called(server, "summary", {}))

    def test_a_vault_that_is_gone_is_an_error_and_is_not_made_anew(self, server, root):
        shutil.rmtree(root)
        assert refusal_of(called(server, "summary", {})) == f"The vault is not there any more: {root}"
        assert refusal_of(called(server, "create", {"path": "New", "text": "x"})) == f"The vault is not there any more: {root}"
        assert not root.exists()

    def test_a_vault_that_cannot_be_read_is_an_error_the_agent_reads(self, server, monkeypatch):
        def fail(*_):
            raise PermissionError(13, "Permission denied", "notes")

        monkeypatch.setattr("obsidian_powertool.query.mcp_server.Vault.read", fail)
        assert refusal_of(called(server, "summary", {})) == "Permission denied: notes"

    @pytest.mark.parametrize("arguments, refusal", [
        ({}, "'find' needs the argument 'topic'."),
        ({"topic": "raft", "max": 3}, "'find' takes no argument 'max'. It takes: topic, also, limit, tags, where, folder, changed, orphans."),
        ({"topic": 3}, "The argument 'topic' of 'find' has to be a text, without control characters."),
        ({"topic": "raft", "limit": 0}, "The argument 'limit' of 'find' has to be a whole number, at least 1."),
        ({"topic": "raft", "limit": True}, "The argument 'limit' of 'find' has to be a whole number, at least 1."),
        ({"topic": "raft", "limit": 2.5}, "The argument 'limit' of 'find' has to be a whole number, at least 1."),
        ({"topic": "raft", "orphans": "yes"}, "The argument 'orphans' of 'find' has to be true or false."),
        ({"topic": "raft", "tags": "distributed"}, "The argument 'tags' of 'find' has to be a list of texts, without control characters."),
        ({"topic": "raft", "tags": [1]}, "The argument 'tags' of 'find' has to be a list of texts, without control characters."),
    ])
    def test_arguments_a_tool_does_not_take_are_an_error_the_agent_reads(self, server, arguments, refusal):
        assert refusal_of(called(server, "find", arguments)) == refusal

    @pytest.mark.parametrize("text", ["a\x00b", "\ud800", "bell\x07"])
    def test_text_that_no_note_can_hold_is_refused_before_anything_is_written(self, server, root, text):
        assert "without control characters" in refusal_of(called(server, "append", {"note": "RAFT", "text": text}))
        assert "without control characters" in refusal_of(called(server, "create", {"path": text}))
        assert "without control characters" in refusal_of(called(server, "create", {"path": "New", "tags": [text]}))
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8") == NOTES["notes/RAFT.md"]
        assert not (root / "New.md").exists()

    def test_text_of_several_lines_with_tabs_is_taken(self, server, root):
        text_of(called(server, "append", {"note": "RAFT", "text": "One.\r\n\tTwo."}))
        assert "\tTwo." in (root / "notes" / "RAFT.md").read_text(encoding="utf-8")

    def test_an_unknown_tool_is_refused_by_the_protocol(self, server):
        assert answered(server, "tools/call", {"name": "delete", "arguments": {}})["error"] == {
            "code": -32602, "message": "Unknown tool: delete",
        }
        assert answered(server, "tools/call", {"name": ["find"]})["error"]["code"] == -32602

    def test_arguments_that_are_no_object_are_refused_by_the_protocol(self, server):
        assert answered(server, "tools/call", {"name": "summary", "arguments": []})["error"]["code"] == -32602

    def test_params_that_are_no_object_are_refused(self, server):
        assert json.loads(server.reply('{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": []}'))["error"]["code"] == -32602

    def test_an_unknown_method_is_refused(self, server):
        assert answered(server, "resources/list")["error"] == {
            "code": -32601, "message": "The server has no method 'resources/list'.",
        }

    def test_a_failure_of_the_server_itself_is_an_error_and_the_next_request_is_answered(self, server, monkeypatch, capsys):
        def fail(*_):
            raise RuntimeError("broken")

        monkeypatch.setattr("obsidian_powertool.query.mcp_server.Vault.read", fail)
        assert answered(server, "tools/call", {"name": "summary"})["error"]["code"] == -32603
        assert "RuntimeError: broken" in capsys.readouterr().err
        assert result_of(server, "ping") == {}


class TestMessages:
    def test_a_ping_that_names_its_version_is_answered_as_complete(self, server):
        assert result_of(server, "ping", {"_meta": STATELESS_META}) == {"resultType": "complete"}

    def test_params_given_as_null_are_params_left_out(self, server):
        assert json.loads(server.reply('{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": null}'))["result"] == {}

    def test_a_notification_gets_no_answer(self, server):
        assert server.reply('{"jsonrpc": "2.0", "method": "notifications/initialized"}') is None

    def test_an_answer_from_the_client_gets_no_answer(self, server):
        assert server.reply('{"jsonrpc": "2.0", "id": 3, "result": {}}') is None

    @pytest.mark.parametrize("line", ["{not json", "[" * 100_000, '{"jsonrpc": "2.0", "id": NaN, "method": "ping"}',
                                      '{"jsonrpc": "2.0", "id": 1e999, "method": "ping"}'])
    def test_a_line_that_is_not_json_is_refused_without_an_id(self, server, line):
        assert json.loads(server.reply(line)) == {
            "jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "The line is not JSON."},
        }

    def test_a_message_that_is_no_request_is_refused(self, server):
        assert json.loads(server.reply("[]"))["error"]["code"] == -32600
        assert json.loads(server.reply('{"jsonrpc": "2.0", "id": 3}'))["error"]["code"] == -32600

    def test_an_id_comes_back_as_it_was_sent(self, server):
        for request_id in ("a", 7, 1.5, None):
            line = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": "ping"})
            assert json.loads(server.reply(line))["id"] == request_id


class TestServing:
    def test_each_request_is_answered_on_one_line_in_the_order_it_came(self, server):
        answers = io.BytesIO()
        serve(server, [
            b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\r\n',
            b"\n",
            b'{"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}\n',
            b'{"jsonrpc": "2.0", "id": "b", "method": "tools/call", "params": {"name": "show", "arguments": {"note": "RAFT"}}}\n',
        ], answers)
        first, second = answers.getvalue().decode("ascii").splitlines()
        assert json.loads(first) == {"jsonrpc": "2.0", "id": 1, "result": {}}
        assert json.loads(second)["id"] == "b"
        assert "Entries are ordered." in text_of(json.loads(second)["result"])

    def test_a_line_that_is_not_utf_8_is_refused_and_nothing_of_it_is_written(self, server, root):
        answers = io.BytesIO()
        line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "append", "arguments": {"note": "RAFT", "text": "caf?"}}})
        serve(server, [line.encode("ascii").replace(b"?", b"\xe9") + b"\n"], answers)
        assert json.loads(answers.getvalue())["error"] == {"code": -32700, "message": "The line is not UTF-8."}
        assert (root / "notes" / "RAFT.md").read_text(encoding="utf-8") == NOTES["notes/RAFT.md"]

    def test_the_command_serves_the_vault_until_the_input_closes_and_prints_nothing_but_answers(self, root):
        (root / "notes" / "Čas.md").write_text("Logický čas.\n", encoding="utf-8")
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "show", "arguments": {"note": "Čas"}}},
        ]
        served = subprocess.run(
            [sys.executable, "-m", "obsidian_powertool.cli", "mcp", "--vault", str(root)],
            input="".join(json.dumps(request, ensure_ascii=False) + "\n" for request in requests).encode("utf-8"),
            capture_output=True, timeout=30, check=True,
        )
        first, second = (json.loads(line) for line in served.stdout.decode("utf-8").splitlines())
        assert first["result"]["serverInfo"]["name"] == "obsidian-powertool"
        assert "Logický čas." in text_of(second["result"])

    def test_the_command_serves_the_tools_that_write_only_when_asked(self, root):
        def tools_served(*options: str) -> list[str]:
            served = subprocess.run(
                [sys.executable, "-m", "obsidian_powertool.cli", "mcp", "--vault", str(root), *options],
                input=b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}\n', capture_output=True, timeout=30, check=True,
            )
            return [tool["name"] for tool in json.loads(served.stdout)["result"]["tools"]]

        assert tools_served() == ["summary", "gather", "find", "show", "notes", "unwritten", "tasks"]
        assert tools_served("--write")[-3:] == ["set", "append", "create"]

    def test_without_a_vault_the_command_fails_before_it_serves(self, tmp_path):
        served = subprocess.run(
            [sys.executable, "-m", "obsidian_powertool.cli", "mcp", "--vault", str(tmp_path / "none")],
            input=b"", capture_output=True, timeout=30,
        )
        assert served.returncode == 1
        assert served.stdout == b""
        assert b"is not a folder" in served.stderr
