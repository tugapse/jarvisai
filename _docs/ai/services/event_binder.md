## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| EventBinder | [ai/services/event_binder.py](/ai/services/event_binder.py) |

This component is responsible for centralizing and managing the subscription of event listeners across the application's core services, specifically the chat interface and the underlying LLM model. Its primary responsibility is to act as an event broker configuration layer, ensuring that specific actions within the system trigger predefined callback functions.

It serves as a critical integration point within the application architecture. It connects the high-level interaction layer (the `Chat` component, documented in [ai/chat/chat.md](/ai/chat/chat.md)) with the operational layer (the `BaseModel` LLM, documented in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md)). This decoupling allows business logic to react to system events without needing direct knowledge of the event source.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| EventBinder.bind_core_events | Static Method | Binds core application events (`EVENT_CHAT_SENT`, `EVENT_OUTPUT_REQUESTED`, `STREAMING_FINISHED_EVENT`) to provided callback functions for the Chat and LLM instances. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The static method iterates through the provided `Chat` and `BaseModel` instances, calling `add_event` on both. It conditionally adds the LLM stream finished event only if the `llm` object is not null.
- **Side Effects:** None (It configures internal event systems but does not perform I/O or network operations itself).
- **Error Handling:** It includes a check (`if llm:`) to prevent an error if the `llm` object passed to the binding method is None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai/core/llms/base_llm.py](/ai/core/llms/base_llm.py), [ai/chat/chat.py](/ai/chat/chat.md)
