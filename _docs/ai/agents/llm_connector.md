## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| LLMConnector | [ai/agents/llm_connector.py](/ai/agents/llm_connector.py) |

This component serves as the primary interface for managing all interactions with a Language Model (LLM). Its core responsibility is to abstract the complexities of LLM communication, handling tasks such as loading system prompts from external files, injecting dynamic agent constraints (like available tools), executing the actual API calls, and parsing the resulting output based on the required format (XML or plain text).

The `LLMConnector` acts as a high-level service layer within the application architecture. It orchestrates several lower-level components: it utilizes `ai/core/llms/base_llm.py` for the core LLM object, relies on `ai/services/directory_manager.py` for file path resolution, and employs `ai/agents/xml_response_parser.py` to interpret structured responses. It bridges the gap between the agent's decision-making logic and the external LLM service.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LLMConnector` | Class | Manages the connection and communication interface with a Language Model (LLM). |
| `get_context_limit()` | Method | Retrieves the maximum context window size supported by the LLM. Returns the maximum context window size as an integer. |
| `get_max_tokens()` | Method | Retrieves the maximum number of tokens the LLM can generate in a single response. Returns the maximum output token count as an integer. |
| `send_request()` | Method | Sends a structured request to the LLM, typically expecting an XML response. Loads the system prompt, injects agent constraints, and returns a parsed result dictionary. |
| `send_raw_request()` | Method | Bypasses structured parsing for raw code/text generation. Sends a direct instruction and context to the LLM and returns the raw string response. |
| `send_request()` | Method | Sends a structured request to the LLM, typically expecting an XML response. The system prompt is loaded from a file, and agent constraints (tools, targets) are dynamically injected into the system prompt if provided in agent_config. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The primary flow involves loading a system prompt from a file, optionally injecting tool descriptions and target rules based on `agent_config`. It then constructs a message list using `ai/core/llms/base_llm.py` and `ai/chat/chat.py` roles. The request is executed via `ai/direct.py`'s `ask` function, which handles retries for transient stream interruptions. Finally, the raw output is passed to either `ResponseParser` or a format-specific parser for structured interpretation.
- **Side Effects:** Reads from the filesystem (to load system prompts and inject agent output rules via `ai/services/directory_manager.py`). Writes to the filesystem (to save the raw LLM output via `ai/direct.py`'s `ask` function).
- **Error Handling:** Catches `LLMAPIError` during execution, implementing partial stream retries up to `PARTIAL_STREAM_RETRIES`. It also catches general exceptions during file reading and logs errors via `ai/functions.py`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:**
    - [ai/functions.py](/ai/functions.py)
    - [ai/agents/response_format.py](/ai/agents/response_format.py)
    - [ai/agents/xml_response_parser.py](/ai/agents/xml_response_parser.py)
    - [ai/core/llms/base_llm.py](/ai/core/llms/base_llm.py)
    - [ai/chat/chat.py](/ai/chat/chat.py)
    - [ai/direct.py](/ai/direct.py)
    - [ai/services/directory_manager.py](/ai/services/directory_manager.py)
    - [ai/core/llms/api_retry.py](/ai/core/llms/api_retry.py)
