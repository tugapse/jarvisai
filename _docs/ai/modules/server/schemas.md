## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Schemas | [src/ai/modules/server/schemas.py](/src/ai/modules/server/schemas.py) |

This component defines the strict data structures (schemas) used for all incoming requests and outgoing data representations within the AI service. It leverages Pydantic models to enforce data validation, ensuring that inputs like chat history, model parameters, and session updates conform to expected formats before processing.

It serves as the primary data contract layer for the server endpoints. It is responsible for structuring communication between the API layer and the core AI processing logic, particularly for handling conversational turns via [ChatMessage](/ai/modules/server/schemas.md) and managing session state via [ChatCompletionRequest](/ai/modules/server/schemas.md) and [UpdateSessionRequest](/ai/modules/server/schemas.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatMessage` | Class | Represents a single message within a chat conversation. Includes validation for image data URLs and size limits. |
| `ChatCompletionRequest` | Class | Defines the structure for a request to generate a chat completion, including messages, model selection, and sampling parameters. |
| `UpdateSessionRequest` | Class | Defines the structure for updating an existing chat session, allowing for title changes or full content replacement. |
| `Prompt` | Class | Represents metadata for a stored prompt file, including its filename and last update timestamp. |
| `PromptData` | Class | Represents the complete data structure for a prompt, including its content, filename, and timestamp. |
| `PromptUpdateRequest` | Class | Defines the structure for updating the content of an existing prompt. |
| `PromptCreateRequest` | Class | Defines the structure for creating a new prompt file, specifying its path and initial content. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component primarily uses Pydantic's `@field_validator` decorator on `ChatMessage` to enforce business rules. This includes checking the maximum number of images (4) and validating that image data URLs match the expected base64 format and do not exceed a defined byte limit (10MB).
- **Side Effects:** None. The component is purely for data modeling and validation.
- **Error Handling:** Raises `ValueError` within the `_check_images` validator if image count exceeds the limit or if an image URL format/size constraint is violated.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `pydantic`, `typing`
- **Internal:** [ai/modules/server/schemas.md](/ai/modules/server/schemas.md)
