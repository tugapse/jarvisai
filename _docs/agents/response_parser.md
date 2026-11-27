## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ResponseParser | [agents/response_parser.py](/agents/response_parser.py) |

This component is responsible for parsing the proprietary JARVIS Plain Text Protocol used by the AI model to structure its output. Its primary responsibility is to robustly extract structured data—such as thought processes, user responses, manifest details, and tool call parameters—from a raw, unstructured text string, accommodating common formatting inconsistencies from large language models.

It functions as a critical parsing service within the application architecture. It consumes raw output and transforms it into a standardized Python dictionary structure, which is then consumed by higher-level components, such as the [Orchestrator](/ai/agents/orchestrator.md) (if present in the manifest).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ResponseParser` | Class | Manages the parsing logic for the JARVIS Plain Text Protocol. |
| `ResponseParser.parse` | Method | Main entry point. Takes a raw string and returns a standardized dictionary containing parsed components (thought, manifest, action, etc.). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The parser operates by first splitting the input string based on proprietary `y `____@` tokens. It then delegates parsing of specific sections: `_parse_key_value_block` handles simple `KEY: VALUE` pairs (like Manifest), while `_parse_tool_block` handles complex tool calls by extracting the name, intent, and sanitizing the YAML arguments. The `_sanitize_yaml` method specifically corrects common LLM formatting errors, such as unquoted variables and indentation drift, before YAML loading.
- **Side Effects:** It calls `func.log` when an error occurs during the parsing of the ARGS block within `_parse_tool_block`.
- **Error Handling:** The main `parse` method wraps all operations in a try/except block, returning a standardized `{"status": "FAILED", "error": ...}` dictionary upon any system exception.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `yaml`, `typing`
- **Internal:** [ai.functions](/ai/functions.py)