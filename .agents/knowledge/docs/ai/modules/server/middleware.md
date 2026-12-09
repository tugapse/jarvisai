# MIMETypeFixerMiddleware (`src/ai/modules/server/middleware.py`)

This middleware intercepts HTTP requests to ensure that static assets like JavaScript, CSS, and images have the correct `Content-Type` header set before being passed to the next application layer.

## Look here to
- How to force a specific MIME type for a file extension (e.g., change '.js' to something else).
- Where to modify the list of file extensions this middleware inspects for static assets.
- How to change the default MIME type returned when an extension is not recognized.
- How to ensure the middleware runs before other processing layers in the ASGI stack.

## Not here
- The core ASGI application logic: handled by the `app` passed during initialization.
- The definition of the ASGI scope structure: defined by the ASGI specification.
- Logging or debugging utility functions: provided by `ai.functions` ([ai/functions.md](/ai/functions.md)).

## How it works
### Processing a Static Asset Request
1. The `__call__` method receives the ASGI `scope`, `receive`, and `send`.
2. It checks if `scope['type']` is `'http'` AND if `scope['path']` ends with one of the recognized static extensions (`.js`, `.css`, `.png`, `.jpg`, `.svg`).
3. If true, `_determine_mime_type` is called to find the correct MIME type based on the path.
4. The middleware checks if a `Content-Type` header already exists in `scope['headers']`.
5. If no header exists, the header is appended to `scope['headers']` with the determined MIME type, and `func.debug` is called.
6. Control is passed to `self.app(scope, receive, send)`.
7. If the request is not a recognized static asset, control is passed directly to `self.app(scope, receive, send)` without modification.

## Changing it
### Adding support for a new static file type (e.g., '.woff2')
1. Modify the list of extensions checked in `__call__` to include `.woff2`.
2. Implement a new `elif` block within `_determine_mime_type` to map `.woff2` to its correct MIME type (e.g., `'font/woff2'`).

### Changing the default MIME type fallback
1. Locate the final `else` block in `_determine_mime_type`.
2. Change the returned string from `'application/octet-stream'` to the desired default type.

## Contracts & pitfalls
- The middleware assumes the incoming `scope` dictionary adheres to the ASGI specification for HTTP requests.
- It explicitly checks for the existence of the `Content-Type` header before appending, preventing header duplication.
- The `_determine_mime_type` function relies solely on the file extension suffix; it does not perform file system lookups.
- The middleware relies on `ai.functions` for logging; changes to that utility may affect debug output.

## Configuration
No configuration.
