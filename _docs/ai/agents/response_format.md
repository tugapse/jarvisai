## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **response_format** | [/ai/agents/response_format.py](/ai/agents/response_format.py) |

This component defines and manages the supported output formats for agents, specifically supporting "xml" and "plain" text structures. Its primary responsibility is to determine which parsing mechanism should be used based on configuration precedence, ensuring that the agent's output adheres to a predictable structure for downstream processing.

This module acts as a configuration and routing layer within the agent execution pipeline. It resolves the desired format by checking agent-specific settings, pipeline settings, and a global configuration (`ai/config.md`), falling back to a default plain format. It interfaces with specific parsers, such as those found in [ai/agents/response_parser.md](/ai/agents/response_parser.md) and [ai/agents/xml_response_parser.md](/ai/agents/xml_response_parser.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `normalize(value: Any) -> Optional[str]` | Function | Converts an input value into a recognized format string ("xml" or "plain"), or returns None if unset or unknown. Raises an error for unknown formats. |
| `resolve(agent_config: Optional[Dict[str, Any]], pipeline_config: Optional[Dict[str, Any]], setting: Any = None) -> str` | Function | Determines the active response format by checking agent configuration, pipeline configuration, and an optional explicit setting, following a strict precedence order. |
| `setting_value() -> Any` | Function | Retrieves the global `AGENT_RESPONSE_FORMAT` setting from the current program configuration. |
| `make_parser(fmt: str)` | Function | Instantiates and returns the appropriate parser object (either `PlainAgentParser` or `ResponseParser`) based on the specified format string. |
| `looks_xml_only(prompt_text: str) -> bool` | Function | Checks if a given prompt text contains indicators suggesting that the output should strictly adhere to XML formatting. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `resolve` function implements a layered configuration lookup: agent $\rightarrow$ pipeline $\rightarrow$ global setting. The `normalize` function validates input against predefined format constants. The `make_parser` function uses conditional logic to instantiate the correct parser class based on the resolved format string.
- **Side Effects:** The `setting_value` function interacts with the application's configuration system (`ai/config.md`) to retrieve global settings. The `normalize` function calls `ai.functions.error` upon encountering an unknown format.
- **Error Handling:** `normalize` explicitly calls `func.error` if the input value does not match any defined format. `setting_value` uses a `try...except` block to safely handle cases where the configuration object is not available.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/config.md](/ai/config.md), [ai/agents/response_parser.md](/ai/agents/response_parser.md), [ai/agents/xml_response_parser.md](/ai/agents/xml_response_parser.md)
