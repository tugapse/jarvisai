## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **exceptions** | [ai/modules/server/exceptions.py](/ai/modules/server/exceptions.py) |

This component defines a hierarchy of custom exception classes used throughout the server module for robust error handling related to session management and model operations. It establishes specific failure modes, allowing calling code to catch precise errors rather than generic exceptions.

These exceptions serve as the foundational error contract for the server layer. They are raised by various services, such as those managing session state or model loading, providing a standardized way for higher-level components, like the main server loop, to react to operational failures.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SessionError` | Class | Base exception for session handling. |
| `SessionNotFoundError` | Class | Raised when a session file does not exist. |
| `InvalidPathError` | Class | Raised when a provided path would escape the root session directory. |
| `SessionAccessError` | Class | Raised on generic IO errors while handling sessions. |
| `ModelError` | Class | Base exception for model selection on the server. |
| `ModelNotFoundError` | Class | Raised when a requested model has no config file on the server. |
| `ModelLoadError` | Class | Raised when a model config exists but the engine failed to load it. |
| `ModelBusyError` | Class | Raised when a model swap is refused because the loaded model is still in use. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component consists of simple class definitions inheriting from Python's built-in `Exception` class, establishing inheritance hierarchies for session-related errors and model-related errors.
- **Side Effects:** None.
- **Error Handling:** Defines specific error types to be raised by other parts of the system.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** None
- **Internal:** None
