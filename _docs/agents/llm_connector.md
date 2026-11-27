## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **LLMConnector** | [agents/llm_connector.py](/agents/llm_connector.py) |

This component serves as the primary interface layer responsible for managing all communication protocols with an underlying Language Model (LLM). Its core responsibility is to abstract away the complexities of LLM interaction, handling everything from loading system prompts from files to executing the actual API calls, whether the request is structured (XML-based) or raw text-based.

It functions as a critical service within the application architecture, acting as a bridge between the agent logic and the LLM provider. It utilizes components like [ResponseParser](/ai/agents/xml_response_parser.md) for structured output validation and [DirectoryManager](/ai/services/directory_manager.md) for managing configuration paths, ensuring consistent interaction across different agent workflows.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LLMConnector` | Class | Manages the connection and communication interface with a Language Model (LLM). |
| `LLMConnector.get_context_limit` | Method | Retrieves the maximum context window size supported by the LLM. |
| `LLMConnector.get_max_tokens` | Method | Retrieves the maximum number of tokens the LLM can generate in a single response. |
| `LLMConnector.send_request` | Method | Sends a structured request to the LLM, typically expecting an XML response, handling prompt loading and parsing. |
| `LLMConnector.send_raw_request` | Method | Bypasses structured parsing for raw code/text generation, sending a direct instruction and context. |
| `LLMConnector.send_request` | Method | Sends a structured request to the LLM, typically expecting an XML response. |
| `LLMConnector.send_raw_request` | Method | Bypasses structured parsing for raw code/text generation. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `send_request` method first loads the base system prompt from a file, dynamically injects tool descriptions and agent constraints if `agent_config` is provided, and then loads agent-specific output rules from the filesystem. It then executes the LLM call within a retry loop to handle transient stream interruptions. The `send_raw_request` method constructs a simple message pair and executes the call without parsing.
- **Side Effects:** The code reads from the filesystem (for system prompts and agent output rules) and writes to the filesystem (via `_execute_llm_call` when calling `ask` to store the raw LLM output). It interacts with the network via the underlying `ask` function call.
- **Error Handling:** Catches `LLMAPIError` during LLM execution, implementing a retry mechanism for transient errors up to `PARTIAL_STREAM_RETRIES`. It also handles file reading exceptions during prompt loading and checks the return status from the `ResponseParser` for parsing failures.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.agents.xml_response_parser.ResponseParser](/ai/agents/xml_response_parser.md), [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.md), [ai.chat.chat.ChatRoles](/ai/chat/chat.md), [ai.direct.ask](/ai/direct.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.core.llms.api_retry.LLMAPIError](/ai/core/llms/api_retry.md)