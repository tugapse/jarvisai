## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MIMETypeFixerMiddleware | /modules/server/middleware.py |

This component solves the problem of inconsistent or missing `Content-Type` headers for static assets served via an ASGI application. Its primary responsibility is to intercept HTTP requests targeting common file extensions (like `.js`, `.css`, `.png`) and programmatically inject the correct MIME type into the request scope's headers if it is not already present.

This middleware functions as a critical layer within the application's request pipeline. It sits between the raw network transport and the core application logic, ensuring that static content is served correctly for browser interpretation. It interacts with the next layer in the stack, which could be a router or another piece of middleware, as defined by the `self.app` dependency.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MIMETypeFixerMiddleware` | Class | Middleware responsible for inspecting and correcting Content-Type headers for static assets. |
| `__init__` | Method | Initializes the middleware, storing a reference to the next application in the stack. |
| `__call__` | Method | The ASGI entry point. It checks the request scope, determines if the path matches a static asset, sets the MIME type if necessary, and passes control to the next layer. |
| `_determine_mime_type` | Method | A private helper method that maps file extensions found in the path to their corresponding standard MIME type strings. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The middleware checks the ASGI scope type and path suffix. If a match is found, it calls `_determine_mime_type` to get the correct type. It then checks the existing headers in the scope; if 'Content-Type' is absent, it appends the correct header tuple to the scope's headers list before calling `self.app`.
- **Side Effects:** Mutates the `scope` dictionary passed into the ASGI callable by appending to `scope['headers']`. It also calls `func.debug` for logging purposes.
- **Error Handling:** If the path does not match a known static asset extension, or if the Content-Type header is already present, the middleware passes control to `self.app` without modification. If `_determine_mime_type` cannot match an extension, it defaults to `'application/octet-stream'`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai.functions](/ai/functions.py)