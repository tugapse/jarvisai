## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ClientAccess | /ai/modules/server/services/client_access.py |

This component defines the logic for determining the access rights of a client viewing or interacting with open chat sessions. It encapsulates the rules governing visibility, differentiating between fully paired devices, browser clients identified by a cookie, and other clients like CLI tools. Its primary responsibility is to translate request context (cookies, headers) into a concrete `Viewer` object that dictates permissions.

This service acts as a critical access control layer within the application's service architecture. It relies on authentication context provided by [ai/modules/server/services/auth.md] to determine device pairing status. The resulting `Viewer` object is then used by higher-level components to enforce session access rules, ensuring that clients only interact with sessions they are authorized to see or modify.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Viewer` | Class | Represents a client's viewing and writing capabilities. `can_see` checks if the client can view a session based on pairing or ownership. `can_write` checks write permissions, allowing writes if paired, if the session doesn't exist, or if the client owns the session. |
| `client_id` | Function | Extracts the client's unique identifier. It prioritizes the `CLIENT_ID_COOKIE` from the request cookies, falling back to a client ID potentially set in the request state if the `CLIENT_HEADER` is present. |
| `viewer` | Function | Constructs and returns a `Viewer` instance for a given request. It retrieves authentication details from the request state to determine if the device is paired and uses `client_id` to determine the client's owner. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `Viewer` class implements access logic based on two primary states: `paired` (true/false) and `owner` (the client's unique ID). `can_see` grants access if the client is paired or if the session owner matches the client's owner. `can_write` has nuanced logic, allowing writes if the client is paired, if the session is new (`not exists`), or if the client is CLI-like (`owner is None`). The `viewer` function orchestrates this by first checking the request state for authentication before deriving the `Viewer` state.
- **Side Effects:** Reads from request objects (`request.cookies`, `request.headers`, `request.state`).
- **Error Handling:** Relies on `getattr` checks to safely access nested state (`request.app.state.auth`) before calling `auth.peek_device`, preventing immediate crashes if the authentication context is missing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `dataclasses`, `typing`
- **Internal:** [ai/modules/server/services/auth.md]
