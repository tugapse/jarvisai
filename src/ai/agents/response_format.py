"""
Which output format an agent answers in, and the parser and rules that go with it.

* ``plain`` (default): the ``____@`` token stream, syntax in ``system/inject/agent-out-plain.md``.
* ``xml``: ``<response>...</response>``, syntax in ``system/inject/agent-out.md``.

Both start with ``system/inject/agent-rules.md``, the rules they share (protocols, reasoning, tools,
ending a turn), where ``{{F_TARGET}}`` and the like become the format's field names.

The format is chosen per agent (``"response_format"`` in the agent), per pipeline (the same key
at the pipeline's top level) or for everything (the AGENT_RESPONSE_FORMAT setting); the most
specific wins. Both parsers return the same dict: status, thought, notes, manifest,
action (tool_name, tool_parameters, agent_target, message_to_target) and response_to_user.
"""

from typing import Any, Dict, Optional

import ai.functions as func

XML, PLAIN = "xml", "plain"
FORMATS = (XML, PLAIN)
DEFAULT_FORMAT = PLAIN

# The agent output rules: one text common to both formats (reasoning, tools, ending a turn), with
# {{F_...}} placeholders for the fields, followed by the format's own syntax and examples.
COMMON_RULES_FILE = "agent-rules.md"
RULES_FILES = {XML: "agent-out.md", PLAIN: "agent-out-plain.md"}

# How each format names its fields, for the common rules and for runtime messages to the agent.
FIELDS = {
    XML: {"thought": "<thought>", "target": "<agent_target>", "response": "<response_to_user>",
          "message": "<message_to_target>", "no_tool": "<tool_name>null</tool_name>"},
    PLAIN: {"thought": "____@thought", "target": "____@TARGET", "response": "____@response",
            "message": "____@message", "no_tool": "no ____@tool section"},
}

# Appended to a parsing failure so the model knows what to rewrite into.
FORMAT_REMINDERS = {
    XML: "Answer with one <response>...</response> block as the output rules show, with free text in CDATA.",
    PLAIN: ("Answer with the ____@ token stream as the output rules show: ____@thought, ____@manifest, "
            "____@notes, ____@TARGET, ____@response, then at most one ____@tool: block. No XML, no code fences."),
}


def normalize(value: Any) -> Optional[str]:
    """``xml`` / ``plain`` from a setting value, or None when unset or unknown (with an error)."""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().lower()
    if text in FORMATS:
        return text
    func.error(f"Unknown agent response format '{value}'; use one of: {', '.join(FORMATS)}.")
    return None


def resolve(agent_config: Optional[Dict[str, Any]], pipeline_config: Optional[Dict[str, Any]],
            setting: Any = None) -> str:
    """The format an agent answers in: agent, then pipeline, then AGENT_RESPONSE_FORMAT, then plain."""
    for source in ((agent_config or {}).get("response_format"),
                   (pipeline_config or {}).get("response_format"),
                   setting):
        fmt = normalize(source)
        if fmt:
            return fmt
    return DEFAULT_FORMAT


def setting_value() -> Any:
    """The AGENT_RESPONSE_FORMAT setting (None when there is no config, e.g. in some tests)."""
    try:
        from ai.config import ProgramConfig, ProgramSetting
        return ProgramConfig.get_current().get(ProgramSetting.AGENT_RESPONSE_FORMAT)
    except Exception:
        return None


def field(fmt: str, name: str) -> str:
    """How ``fmt`` names a field (thought, target, response, message, no_tool)."""
    return FIELDS.get(fmt, FIELDS[DEFAULT_FORMAT])[name]


def fill_fields(text: str, fmt: str) -> str:
    """Replaces the ``{{F_<NAME>}}`` placeholders of the common rules with ``fmt``'s field names."""
    for name, value in FIELDS.get(fmt, FIELDS[DEFAULT_FORMAT]).items():
        text = text.replace("{{F_" + name.upper() + "}}", f"`{value}`")
    return text


def rules_text(system_dir: str, fmt: str) -> str:
    """
    The output rules for ``fmt``: the common rules (fields filled in) and then the format's file.
    Either part is left out when its file is missing; both missing gives "".
    """
    import os
    parts = []
    for name in (COMMON_RULES_FILE, RULES_FILES.get(fmt, RULES_FILES[DEFAULT_FORMAT])):
        path = os.path.join(system_dir, "inject", name)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                parts.append(f.read().strip())
    return fill_fields("\n\n".join(parts), fmt)


def rules_paths(system_dir: str, fmt: str) -> list:
    import os
    return [os.path.join(system_dir, "inject", n) for n in (COMMON_RULES_FILE, RULES_FILES.get(fmt, RULES_FILES[DEFAULT_FORMAT]))]


def make_parser(fmt: str):
    """A parser with ``parse(raw) -> dict`` for the format."""
    if fmt == PLAIN:
        from ai.agents.response_parser import PlainAgentParser
        return PlainAgentParser()
    from ai.agents.xml_response_parser import ResponseParser
    return ResponseParser()


def looks_xml_only(prompt_text: str) -> bool:
    """A system prompt that embeds the XML schema itself (it would contradict the plain rules)."""
    text = prompt_text or ""
    return "<response>" in text or "MANDATORY XML FORMAT" in text or "XML Schema" in text
