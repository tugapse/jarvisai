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
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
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
    """
    Normalizes a configuration value into a recognized response format string ('xml' or 'plain').

    If the value is None or empty, returns None. If it matches a known format, returns the
    lowercase format string. Otherwise, it raises an error via func.error.

    Args:
        value: The raw value from a configuration setting.

    Returns:
        The normalized format string ('xml' or 'plain'), or None if the input was empty.

    Raises:
        func.error: If the input value is not recognized as a valid format.
    """
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().lower()
    if text in FORMATS:
        return text
    func.error(_t("error.unknown_response_format", value1=value, FORMATS=', '.join(FORMATS)))
    return None


def resolve(agent_config: Optional[Dict[str, Any]], pipeline_config: Optional[Dict[str, Any]],
            setting: Any = None) -> str:
    """
    Determines the active response format by checking configuration precedence.

    The format is checked in the following order: agent_config -> pipeline_config -> setting (AGENT_RESPONSE_FORMAT).
    The first valid format found is returned; otherwise, the DEFAULT_FORMAT is used.

    Args:
        agent_config: Configuration dictionary for the specific agent.
        pipeline_config: Configuration dictionary for the pipeline.
        setting: The global AGENT_RESPONSE_FORMAT setting.

    Returns:
        The resolved response format string ('xml' or 'plain').
    """
    for source in ((agent_config or {}).get("response_format"),
                   (pipeline_config or {}).get("response_format"),
                   setting):
        fmt = normalize(source)
        if fmt:
            return fmt
    return DEFAULT_FORMAT


def setting_value() -> Any:
    """
    Retrieves the global AGENT_RESPONSE_FORMAT setting.

    Returns None if configuration loading fails or if the setting is not present.

    Returns:
        Any: The value of AGENT_RESPONSE_FORMAT, or None.
    """
    try:
        from ai.config import ProgramConfig, ProgramSetting
        return ProgramConfig.get_current().get(ProgramSetting.AGENT_RESPONSE_FORMAT)
    except Exception:
        return None


def make_parser(fmt: str):
    """
    Creates and returns the appropriate response parser instance based on the format string.

    Args:
        fmt: The response format string ('xml' or 'plain').

    Returns:
        An initialized parser object (either PlainAgentParser or ResponseParser).
    """
    if fmt == PLAIN:
        from ai.agents.response_parser import PlainAgentParser
        return PlainAgentParser()
    from ai.agents.xml_response_parser import ResponseParser
    return ResponseParser()


def looks_xml_only(prompt_text: str) -> bool:
    """
    Checks if the provided prompt text strongly suggests that the output must be in XML format.

    This is used to detect system prompts that explicitly mandate XML structure, overriding
    the default plain format.

    Args:
        prompt_text: The text content of the prompt.

    Returns:
        True if the prompt contains XML indicators, False otherwise.
    """
    text = prompt_text or ""
    return "<response>" in text or "MANDATORY XML FORMAT" in text or "XML Schema" in text