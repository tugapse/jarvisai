## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **exceptions** | [/modules/server/exceptions.py](/modules/server/exceptions.py) |

This component defines a hierarchy of custom exceptions used throughout the server infrastructure to categorize and signal specific operational failures. It separates errors related to session management from errors related to model loading and selection, allowing calling code to handle distinct failure modes gracefully.

This file serves as a foundational error contract for the server services. It is utilized by various service layers, such as the session handler or the model manager, to propagate domain-specific errors up the call stack, ensuring that higher-level components can react appropriately without needing to parse low-level system errors.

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
- **Core Logic:** The component consists entirely of class definitions inheriting from Python's base `Exception` class, establishing inheritance chains to create a structured error hierarchy.
- **Side Effects:** None.
- **Error Handling:** Defines the structure for raising specific, predictable exceptions that external code must catch.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `Exception`
- **Internal:** None