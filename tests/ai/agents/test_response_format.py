"""Agent response formats: plain (default) or xml (____@ tokens), per agent, pipeline or setting."""

from types import SimpleNamespace

import pytest

from ai.agents import response_format
from ai.agents.llm_connector import LLMConnector
from ai.agents.response_parser import PlainAgentParser, ResponseParser

TOOL_CALL = """____@thought
I need the config.
____@manifest
PHASE: Discovery
PRIORITY: Read config
____@notes
none
____@TARGET
SELF
____@response
Reading it.
____@tool: read_file
INTENT: see settings
ARGS:
  path: "@ROOT/src/app/config.py"
"""


# --- resolve --------------------------------------------------------------------------------

def test_default_is_plain():
    assert response_format.resolve({}, {}, None) == "plain"


def test_most_specific_wins():
    assert response_format.resolve({}, {}, "plain") == "plain"
    assert response_format.resolve({}, {"response_format": "plain"}, "xml") == "plain"
    assert response_format.resolve({"response_format": "xml"}, {"response_format": "plain"}, "plain") == "xml"
    assert response_format.resolve({"response_format": "PLAIN"}, {}, None) == "plain"


def test_unknown_value_falls_through(monkeypatch):
    errors = []
    monkeypatch.setattr("ai.agents.response_format.func.error", lambda msg, *a, **k: errors.append(msg))
    assert response_format.resolve({"response_format": "yaml"}, {}, "plain") == "plain"
    assert "yaml" in errors[0]


def test_parsers():
    assert isinstance(response_format.make_parser("plain"), PlainAgentParser)
    assert type(response_format.make_parser("xml")).__module__ == "ai.agents.xml_response_parser"


# --- plain parser ---------------------------------------------------------------------------

def test_plain_tool_call_has_the_xml_shape():
    r = PlainAgentParser().parse(TOOL_CALL)
    assert r["status"] == "SUCCESS"
    assert r["action"]["tool_name"] == "read_file" and r["action"]["agent_target"] == "SELF"
    assert r["action"]["tool_parameters"] == {"path": "@ROOT/src/app/config.py"}
    assert r["manifest"] == {"phase": "Discovery", "current_priority": "Read config"}
    assert r["response_to_user"] == "Reading it."


def test_plain_delegation_carries_the_message():
    r = PlainAgentParser().parse("____@TARGET\nSECRETARY\n____@message\nRead a.py.\n____@response\nAsked.")
    assert r["action"]["agent_target"] == "SECRETARY" and r["action"]["message_to_target"] == "Read a.py."


def test_plain_without_tokens_fails_so_the_model_retries():
    r = PlainAgentParser().parse("Sure! Here is the answer.")
    assert r["status"] == "FAILED" and r["response_to_user"] == "Sure! Here is the answer."


def test_plain_without_instruction_fails():
    assert PlainAgentParser().parse("____@thought\nhmm\n____@notes\nx")["status"] == "FAILED"


def test_plain_missing_target_is_left_to_the_orchestrator():
    # The chat's base parser reads a missing target as STOP; an agent must not stop by accident.
    r = PlainAgentParser().parse("____@response\nHere it is.")
    assert r["status"] == "SUCCESS" and r["action"]["agent_target"] == ""
    assert ResponseParser().parse("____@response\nHere it is.")["action"]["agent_target"] == "STOP"


def test_plain_inline_tool_name_fences_and_think_blocks():
    text = "<think>hidden</think>```\n____@TARGET\nSELF\n____@tool:list_dir\nARGS:\n  path: \"@ROOT\"\n```"
    r = PlainAgentParser().parse(text)
    assert r["action"]["tool_name"] == "list_dir" and r["action"]["tool_parameters"] == {"path": "@ROOT"}


def test_plain_lists_and_multiline_values():
    text = ("____@TARGET\nSELF\n____@tool: open_tools\nARGS:\n  category:\n    - filesystem\n    - knowledge\n")
    r = PlainAgentParser().parse(text)
    assert r["action"]["tool_parameters"] == {"category": ["filesystem", "knowledge"]}


def test_plain_malformed_args_fail():
    r = PlainAgentParser().parse("____@TARGET\nSELF\n____@tool: write_file\nARGS:\n  path: [unclosed\n")
    assert r["status"] == "FAILED" and "ARGS" in r["error"]


# --- connector ------------------------------------------------------------------------------

@pytest.fixture
def system_dir(tmp_path, monkeypatch):
    inject = tmp_path / "system" / "inject"
    inject.mkdir(parents=True)
    (inject / "agent-out.md").write_text("XML RULES", encoding="utf-8")
    (inject / "agent-out-plain.md").write_text("PLAIN RULES", encoding="utf-8")
    monkeypatch.setattr("ai.agents.llm_connector.DirectoryManager.get_system_dir", lambda self: str(tmp_path / "system"))
    prompt = tmp_path / "agent.md"
    prompt.write_text("ROLE\n{{AGENT_OUTPUT_RULES}}", encoding="utf-8")
    return prompt


def test_connector_plain_injects_plain_rules_and_parses_tokens(system_dir, monkeypatch):
    connector = LLMConnector(SimpleNamespace(system_prompt=""))
    sent = []
    monkeypatch.setattr(connector, "_execute_llm_call", lambda messages: sent.append(messages) or TOOL_CALL)
    result = connector.send_request({}, str(system_dir), agent_config={"tools": [], "allowed_targets": ["SELF"]},
                                    response_format="plain")
    assert "PLAIN RULES" in sent[0][0]["content"] and "XML RULES" not in sent[0][0]["content"]
    assert result["status"] == "SUCCESS" and result["action"]["tool_name"] == "read_file"


def test_connector_xml_on_request(system_dir, monkeypatch):
    connector = LLMConnector(SimpleNamespace(system_prompt=""))
    sent = []
    monkeypatch.setattr(connector, "_execute_llm_call", lambda messages: sent.append(messages) or "<response></response>")
    connector.send_request({}, str(system_dir), agent_config={"tools": [], "allowed_targets": ["STOP"]},
                           response_format="xml")
    assert "XML RULES" in sent[0][0]["content"] and "PLAIN RULES" not in sent[0][0]["content"]


def test_agent_calls_never_use_the_chat_tool_interception(monkeypatch, tmp_path):
    llm = SimpleNamespace(intercept_tools=True)
    seen = []
    monkeypatch.setattr("ai.agents.llm_connector.ask", lambda llm, *a, **k: seen.append(llm.intercept_tools))
    connector = LLMConnector(llm)
    monkeypatch.setattr(connector.directory_manager, "get_system_logs_directory", lambda: str(tmp_path))
    connector._execute_llm_call([{"role": "user", "content": "x"}])
    assert seen == [False] and llm.intercept_tools is True  # restored for the chat


def test_sentinel_passes_text_through_when_off():
    from ai.core.llms.base_llm import BaseModel
    llm = BaseModel.__new__(BaseModel)
    llm.intercept_tools = False
    assert llm.handle_sentinel("____@thought\n", False, "") == ("____@thought\n", "", False, False)
    llm.intercept_tools = True
    assert llm.handle_sentinel("____@thought\n", False, "")[2] is True


# --- orchestrator ---------------------------------------------------------------------------

def test_orchestrator_sends_the_agents_format_and_a_matching_reminder(monkeypatch):
    from test_agent_chat import make_orchestrator, PIPELINE  # noqa: F401
    pipeline = {**PIPELINE, "response_format": "plain"}
    orch, conn, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}], pipeline=pipeline)
    formats = []
    original = conn.send_request
    conn.send_request = lambda payload, path, agent_config, response_format="xml": (
        formats.append(response_format) or original(payload, path, agent_config))
    orch.run_loop("hi", "s-fmt")
    assert formats == ["plain"]

    added = []
    monkeypatch.setattr(orch.memory, "add_message_to_agent", lambda agent, msg: added.append(msg["message"]))
    orch._handle_format_error("MASTER", "No ____@ tokens found.", "plain")
    assert "____@ token stream" in added[0]


@pytest.mark.parametrize("name", ["none", "None", "null", "N/A"])
def test_no_tool_spellings_end_the_turn_without_a_tool(name):
    from test_agent_chat import make_orchestrator
    orch, _, reg = make_orchestrator([
        {"response_to_user": "add(a, b)", "action": {"tool_name": name, "agent_target": "USER"}},
    ])
    result = orch.run_loop("hi", f"s-none-{name.replace('/', '')}")
    assert reg.executed == [] and result.reason in ("done", "awaiting_user")


@pytest.mark.parametrize("tool_block", [
    "____@tool:\nINTENT: None",             # no name: the next line is not a tool
    "____@tool: None\nINTENT: nothing to run",
    "____@tool: none",
    "____@tool:\n",
])
def test_plain_tool_token_without_a_real_name_is_no_tool_call(tool_block):
    text = "____@thought\nAsk the user.\n____@TARGET\nUSER\n____@response\nWhich approach should I take?\n" + tool_block
    r = PlainAgentParser().parse(text)
    assert r["status"] == "SUCCESS"
    assert r["action"]["tool_name"] == "" and r["action"]["agent_target"] == "USER"
    assert r["response_to_user"] == "Which approach should I take?"
