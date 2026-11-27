## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ClientAccess | /modules/server/services/client_access.py |

This component is responsible for determining the access rights and identity of a client interacting with the server, specifically concerning visibility into open chat sessions. It encapsulates the logic to differentiate between paired devices (which have broad access) and unpaired browsers, which are restricted based on a client-specific cookie.

It functions as a critical service layer component, mediating between the raw HTTP request context and the application's authorization logic. It relies on data provided by the [auth](/modules/server/services/auth.md) service to establish the client's viewing capabilities, which is then used to enforce session visibility rules.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Viewer` | Class | Represents a client's viewing and writing permissions. Contains `can_see` and `can_write` methods. |
| `can_see(session_owner: Optional[str]) -> bool` | Method | Determines if the `Viewer` can see a session owned by `session_owner`. |
| `can_write(session_owner: Optional[str], exists: bool) -> bool` | Method | Determines if the `Viewer` can write into a session, considering if the session already exists. |
| `client_id(request) -> Optional[str]` | Function | Extracts the client's unique identifier from the request cookies or request state. |
| `viewer(request) -> Viewer` | Function | Creates and returns a `Viewer` instance by analyzing the request context, including device pairing and client ID. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `Viewer` class implements access control logic: `can_see` grants access if the client is paired or if the session owner matches the client's recorded owner. `can_write` grants access if the client is paired, if the session does not exist, or if the client is a CLI/relay client (owner is None). The `client_id` function prioritizes the cookie value, falling back to the request state if the `CLIENT_HEADER` is present. The `viewer` function orchestrates this by calling `client_id` and using `owner_key` to construct the `Viewer` object based on device status retrieved from the `auth` state.
- **Side Effects:** Reads from the incoming HTTP request object (`request.cookies`, `request.headers`, `request.state`).
- **Error Handling:** The code uses `getattr` to safely access nested state (`request.app.state.auth`) and handles `None` values gracefully when determining device status or client IDs.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `dataclasses`, `typing`
- **Internal:** [ai.modules.server.services.auth.CLIENT_HEADER](/modules/server/services/auth.md), [ai.modules.server.services.auth.CLIENT_ID_COOKIE](/modules/server/services/auth.md), [ai.modules.server.services.auth.COOKIE_NAME](/modules/server/services/auth.md), [ai.modules.server.services.auth.owner_key](/modules/server/services/auth.md)