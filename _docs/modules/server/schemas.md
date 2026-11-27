## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **schemas.py** | [/modules/server/schemas.py](/modules/server/schemas.py) |

This component defines the strict data structures (schemas) used for communication between the client and the AI server backend. It leverages Pydantic models to enforce data validation, ensuring that incoming requests and outgoing data conform to expected formats for chat interactions, session management, and prompt handling.

These schemas serve as the foundational data contracts for the API layer. They dictate the structure of inputs like [ChatCompletionRequest](/modules/server/schemas.md) and outputs, providing type safety and validation logic directly within the application's data models.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatMessage` | Class | Represents a single message in a chat conversation, including role, content, and optional image data URLs. |
| `ChatCompletionRequest` | Class | Defines the complete structure for a request to generate a chat completion, encompassing messages, model selection, and various configuration parameters. |
| `UpdateSessionRequest` | Class | Defines the structure used to update an existing chat session, allowing for title changes or content replacement. |
| `Prompt` | Class | Represents metadata for a stored prompt file, tracking its filename and last update timestamp. |
| `PromptData` | Class | Represents the complete data structure for a prompt, combining metadata (`Prompt`) with the actual text content. |
| `PromptUpdateRequest` | Class | Defines the structure for updating the content of an existing prompt file. |
| `PromptCreateRequest` | Class | Defines the structure required to create a new prompt file, specifying its path and initial content. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `ChatMessage` model includes a `@field_validator` that enforces constraints on the `images` field. This validation checks the maximum number of images (`MAX_IMAGES_PER_MESSAGE`), verifies that image strings match the expected data URL pattern (`_IMAGE_DATA_URL`), and calculates the byte size to ensure no single image exceeds `MAX_IMAGE_BYTES`.
- **Side Effects:** None. The code performs data validation and structure definition; it does not interact with the filesystem or network.
- **Error Handling:** The `_check_images` validator raises a `ValueError` if the image count exceeds the limit, if the format is incorrect, or if the image size exceeds the defined byte limit.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `pydantic`, `typing`
- **Internal:** None