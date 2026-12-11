"""
Which output format an agent answers in, and the parser and rules that go with it.

* ``xml``: ``<response>...</response>``, rules in ``system/inject/agent-out.md``.
* ``plain`` (default): the ``____@`` token stream, rules in ``system/inject/agent-out-plain.md``. Meant
  for small models (~8B) that struggle to keep XML well formed.

The format is chosen per agent (``"response_format"`` in the agent), per pipeline (the same key
at the pipeline's top level) or for everything (the AGENT_RESPONSE_FORMAT setting); the most
specific wins. Both parsers return the same dict: status, thought, notes, manifest,
action (tool_name, tool_parameters, agent_target, message_to_target) and response_to_user.
"""

from typing import Any, Dict, Optional

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"agents.response_format.{key}", **kwargs)


XML, PLAIN = "xml", "plain"
FORMATS = (XML, PLAIN)
DEFAULT_FORMAT = PLAIN

RULES_FILES = {XML: "agent-out.md", PLAIN: "agent-out-plain.md"}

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
    func.error(_t("error.unknown_response_format", value1=value, FORMATS=', '.join(FORMATS)))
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
