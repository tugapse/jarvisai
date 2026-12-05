# MIMETypeFixerMiddleware (`src/ai/modules/server/middleware.py`)

This middleware inspects HTTP requests targeting static assets to ensure the `Content-Type` header is correctly set based on the file extension before passing the request to the next application layer.

## Look here to
- How do I ensure static assets like `.js` or `.css` always have the correct MIME type?
- Where should I modify the logic to support a new file extension (e.g., `.woff2`)?
- How can I prevent this middleware from running for non-HTTP requests?
- What is the default MIME type used if the file extension is unrecognized?

## Not here
- The core ASGI application stack structure: defined by the `app` argument in `__init__`.
- Detailed logging or debugging utilities: handled by `ai.functions` ([ai/functions.md](/ai/functions.md)).

## How it works
### Request Processing Flow
1. The `__call__` method receives the ASGI scope, receive, and send callables.
2. It checks if the scope type is `'http'` AND if the request path ends with `.js`, `.css`, `.png`, `.jpg`, `.svg`.
3. If the conditions are met, `_determine_mime_type` is called to get the appropriate MIME type string.
4. The middleware checks the existing request headers to see if `Content-Type` is already present.
5. If the header is missing, it appends `(b'Content-Type', mime_type.encode('utf-8'))` to the scope's headers.
6. In all cases (header set, header present, or not an asset request), `self.app(scope, receive, send)` is called to pass control down the stack.

### MIME Type Determination Flow
1. The `_determine_mime_type` method inspects the provided path string.
2. It checks sequentially for `.js`, `.css`, `.png`, `.jpg`/`.jpeg`, and `.svg`.
3. If a match is found, the corresponding MIME type string is returned.
4. If no extension matches, it returns `'application/octet-stream'` after logging a fallback message via `ai.functions`.

## Changing it
### Adding support for a new static asset type
1. Modify `_determine_mime_type` to include a new `elif` block checking for the desired file extension.
2. Return the correct MIME type string for the new extension in that block.
3. If the new extension is critical, ensure the path check in `__call__` includes the new extension suffix.

## Contracts & pitfalls
- The middleware assumes the ASGI scope dictionary structure is standard for HTTP requests.
- It explicitly checks for the existence of the `Content-Type` header to prevent header duplication; if the header is already present, it is not overwritten.
- The fallback MIME type is strictly `'application/octet-stream'` if `_determine_mime_type` cannot match an extension.

## Configuration
No configuration.
