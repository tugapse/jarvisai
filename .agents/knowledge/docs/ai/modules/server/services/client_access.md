# Client Access (`ai/modules/server/services/client_access.py`)

This file determines the viewing and writing permissions for a client accessing chat sessions based on whether the client is paired or identified via a cookie.

## Look here to
- determine if a client can see a specific chat session based on pairing status
- find the client ID used for session identification from request cookies or state
- understand how the `Viewer` object is constructed from a request
- check the conditions under which a client can write to an existing session

## Not here
- The definition of `CLIENT_HEADER`, `CLIENT_ID_COOKIE`, `COOKIE_NAME`, or `owner_key` (See `ai/modules/server/services/auth.md`).
- The mechanism for generating or setting the `jarvis_client` cookie (See `ai/modules/server/services/auth.md`).

## How it works
### Constructing the Viewer
1. `viewer(request)` is called to create a `Viewer` object.
2. It retrieves the authentication state (`auth`) from `request.app.state`.
3. If `auth` exists, it calls `auth.peek_device` using the `COOKIE_NAME` cookie and the `authorization` header to determine the `device`.
4. The `Viewer` is instantiated: `paired` is set to `device is not None`, and `owner` is set by calling `owner_key(client_id(request))`.
5. `client_id(request)` retrieves the client ID by first checking `request.cookies` for `CLIENT_ID_COOKIE`, then checking `request.state.client_id`, and finally checking `request.headers` for `CLIENT_HEADER`.

### Checking Visibility (`Viewer.can_see`)
1. `can_see(session_owner)` checks if the viewer is `paired`.
2. If not paired, it checks if the viewer has an `owner` and if that owner matches the `session_owner`.

### Checking Write Access (`Viewer.can_write`)
1. `can_write(session_owner, exists)` returns `True` if the viewer is `paired` or if the session does not `exists`.
2. If the viewer is not paired and the session exists, it returns `True` if the viewer's `owner` is `None` (CLI/relay clients).
3. Otherwise, it returns `True` only if `session_owner` matches the viewer's `owner`.

## Changing it
### Modifying visibility rules for unpaired clients
1. Change the logic within `Viewer.can_see` to alter how `session_owner` is compared when `self.paired` is false.
2. If the logic relies on the `owner` being set, ensure `client_id(request)` correctly populates `request.state.client_id` before calling `viewer(request)`.

### Altering write permissions for CLI clients
1. Modify the condition `if self.owner is None: return True` inside `Viewer.can_write` to restrict write access for cookie-less clients.
2. If the restriction requires knowing the session owner, ensure the calling context provides the correct `session_owner`.

## Contracts & pitfalls
- The `Viewer` object's `owner` relies on `client_id(request)` successfully retrieving a value from cookies, state, or headers.
- `Viewer.can_write` assumes that if `self.owner is None`, the client is a CLI/relay client that should bypass owner checks for writing.
- The `viewer` function depends on `request.app.state` containing an `auth` object populated correctly by middleware.

## Configuration
No configuration.
