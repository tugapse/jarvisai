## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Payload Limits** | [ai/agents/payload_limits.py](/ai/agents/payload_limits.py) |

This component establishes and enforces size constraints on data passed within an agent's payload, particularly for tool results. Its primary responsibility is to prevent excessively large outputs—such as large file contents or extensive command outputs—from overwhelming the context window of smaller language models. When a result exceeds the defined character limit, it is truncated, and a specific note is added to guide the user on how to retrieve the full content.

This module functions as a critical utility layer within the agent execution pipeline. It acts as a safeguard, ensuring that the data presented to the core reasoning engine remains manageable while preserving the ability for the system to access the complete data via other mechanisms, such as those managed by [Sentinel / long-term memory].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `_truncate_text` | Function | Truncates a string based on a character budget, preserving line structure and appending a truncation note. |
| `cap_tool_result` | Function | Checks if a given result object fits within `max_chars`. If it exceeds the limit, it either truncates the entire payload or selectively truncates file contents within a dictionary structure. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `cap_tool_result` function first attempts to serialize the input `result` using `json.dumps`. If the serialized length exceeds `max_chars`, it checks if the result is a dictionary containing file data. If so, it iterates over files, using `_truncate_text` to cap individual file contents based on a calculated budget. If it's not a file-heavy dictionary, it creates a summary object containing a `preview` and a comprehensive `note`.
- **Side Effects:** None. The function operates purely on the input data structure and returns a modified copy.
- **Error Handling:** It catches generic `Exception` during `json.dumps` and falls back to using `str(result)` as the text representation.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `typing`
- **Internal:** None