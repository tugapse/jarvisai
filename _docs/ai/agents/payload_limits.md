## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| payload_limits | [ai/agents/payload_limits.py](/ai/agents/payload_limits.py) |

This component is responsible for enforcing size constraints on data passed into an agent payload, specifically handling large tool results. Its primary responsibility is to prevent context overflow in smaller language models by truncating oversized results while preserving the full data in long-term memory for later retrieval.

It functions as a critical utility layer within the application's data handling pipeline. It sits between the execution of external tools and the input mechanism of the agent, ensuring that only manageable previews are passed to the model while maintaining traceability to the complete source data, potentially referencing components like [ai/agents/payload_limits.md](/ai/agents/payload_limits.md) for related logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `cap_tool_result` | Function | Takes a result (Any) and an optional maximum character limit. Returns the original result if small enough, or a truncated copy containing a note on how to retrieve the full content if it exceeds the limit. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `cap_tool_result` function first attempts to serialize the input result to JSON. If the serialized length exceeds `max_chars`, it checks if the result is a dictionary containing file data. If so, it iterates over files, using the private `_truncate_text` helper to cut content based on a calculated budget. If it's not file data, it creates a summary dictionary containing a preview and a truncation note.
- **Side Effects:** None. The function performs data serialization, string manipulation, and dictionary construction in memory.
- **Error Handling:** It uses a `try...except` block around `json.dumps` to fall back to `str(result)` if JSON serialization fails.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `typing`
- **Internal:** [ai/agents/payload_limits.py](/ai/agents/payload_limits.py)
