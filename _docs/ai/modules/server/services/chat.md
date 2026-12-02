## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ChatService | /ai/modules/server/services/chat.py |

This component serves as the high-level orchestration layer for all chat interactions within the application. Its primary responsibility is managing the entire lifecycle of a user's chat turn, which includes determining the correct session context, resolving the necessary language model (brain), formatting the input messages, and executing the inference via either a streaming or non-streaming API call.

It acts as the central controller for chat functionality, integrating several other core services. It relies on [ChatSessionRouter](/ai/modules/server/services/chat.md) to manage session state, [ChatMessageFormatter](/ai/modules/server/services/chat.md) to standardize message formats, and [ChatResponseHandler](/ai/modules/server/services/chat.md) to manage the actual LLM communication. It interfaces heavily with the state management provided by [BrainHub](/ai/modules/server/brain_hub.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatSessionRouter` | Class | Manages the routing and identification of chat sessions, determining file paths based on request parameters. |
| `ChatSessionRouter.build_session_path` | Method | Determines the full path and ID for the target session based on the input request. |
| `ChatSessionRouter.route_memory` | Method | Routes the memory context to the specified session file within the BrainHub. |
| `ChatMessageFormatter` | Class | Utility class for formatting raw message objects into a standardized list suitable for LLM API calls. |
| `ChatMessageFormatter.format_messages` | Method | Converts a list of message objects into a list of dictionaries and extracts the last user message content. |
| `ChatResponseHandler` | Class | Handles the execution and formatting of the LLM response, supporting both streaming and non-streaming modes. |
| `ChatResponseHandler._ensure_llm_available` | Method | Checks if the LLM component within the BrainHub orchestrator is initialized, raising an HTTP exception if not. |
| `ChatResponseHandler.stream_response` | Method | Generates a streaming HTTP response by calling the LLM in streaming mode, yielding SSE chunks. |
| `ChatResponseHandler.non_stream_response` | Method | Generates a standard, non-streaming HTTP response by calling the LLM synchronously. |
| `ChatService` | Class | High-level chat orchestration service managing the entire chat interaction lifecycle. |
| `ChatService.chat_completion` | Method | Main entry point for handling chat completion requests, orchestrating memory routing, brain resolution, and response handling. |
| `ChatService._resolve_system_prompt` | Method | Resolves the system prompt content, attempting to load it from a template or file via [PromptLoader](/ai/services/prompt_loader.md). |
| `ChatService._ensure_no_agent_run` | Method | Checks the BrainHub state to ensure no other agent run is currently in progress, raising a conflict error if one is. |
| `ChatService._resolve_brain` | Method | Resolves the brain/model for the chat session by acquiring a `ModelLease` from the BrainHub, handling model availability and configuration. |
| `ChatService._decode_images` | Method | Converts base64 encoded image URLs into PIL Image objects, validating model support for vision. |
| `ChatService.generation_options` | Method | Converts request-specific sampling settings into engine options, overriding model defaults. |
| `ChatService._complete` | Method | Executes the chat turn on the model held by the acquired `ModelLease`, dispatching to the appropriate response handler. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `ChatService` orchestrates the flow: Session Path Resolution $\rightarrow$ Memory Routing $\rightarrow$ Brain Acquisition (via `ModelLease`) $\rightarrow$ Message Formatting $\rightarrow$ Inference Execution (Streaming or Blocking). The `ChatResponseHandler` manages the asynchronous iteration of LLM chunks for streaming or gathers the full result for synchronous responses.
- **Side Effects:** The code interacts with the filesystem via `Path` operations (creating directories, reading session JSON files) and communicates with external/internal services (LLM inference via `BrainHub`). It also uses `asyncio.to_thread` to offload blocking I/O and model generation calls from the event loop.
- **Error Handling:** Explicitly handles `ModelNotFoundError`, `ModelBusyError`, and `ModelLoadError` during brain acquisition, translating them into appropriate HTTP exceptions (404, 409, 500). It also handles `asyncio.CancelledError` during streaming to ensure the model lease is managed correctly.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `pathlib`, `asyncio`, `os`, `json`, `threading`, `typing`, `fastapi`, `PIL` (imported internally).
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md), [ai/modules/server/exceptions.md](/ai/modules/server/exceptions.md), [ai/modules/server/schemas.md](/ai/modules/server/schemas.md), [ai/services/prompt_loader.md](/ai/services/prompt_loader.md), [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).
