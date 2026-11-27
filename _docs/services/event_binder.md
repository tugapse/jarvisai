## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **EventBinder** | [services/event_binder.py](/services/event_binder.py) |

This component is responsible for centralizing and managing the subscription of event listeners across the application's core services, specifically the `Chat` and `BaseModel` (LLM) instances. Its primary function is to act as a wiring mechanism, connecting specific application lifecycle events—such as a chat message being sent or an LLM stream completing—to predefined callback functions.

It serves as a critical service layer component within the application architecture. By abstracting event subscription logic, it decouples the event sources (`Chat` and `BaseModel`) from the event handlers, allowing different parts of the system to react to state changes without needing direct references to each other.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `EventBinder.bind_core_events` | Static Method | Binds core application events to their respective listeners. Takes the `Chat` instance, `BaseModel` instance, and three callback functions (`start_chat_callback`, `output_requested_callback`, `llm_stream_finished_callback`) to register listeners for `chat.EVENT_CHAT_SENT`, `chat.EVENT_OUTPUT_REQUESTED`, and `BaseModel.STREAMING_FINISHED_EVENT`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `bind_core_events` method iterates through the provided instances (`chat` and `llm`) and calls the `add_event` method on each, mapping specific event constants (`chat.EVENT_CHAT_SENT`, etc.) to the provided callback functions. It includes a conditional check to ensure the `llm` instance is not None before attempting to register its event.
- **Side Effects:** Mutates the internal state of the `Chat` and `BaseModel` instances by registering new event listeners via their `add_event` methods.
- **Error Handling:** Includes a check (`if llm:`) to prevent a runtime error if the `llm` object passed to the method is null or falsy.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.py), [ai.chat.chat.Chat](/ai/chat/chat.py)