# Client Access Service (`src/ai/modules/server/services/client_access.py`)

This file determines the identity and permissions of the client accessing the server, distinguishing between paired and unpaired devices.

## Look here to
- determine if a client is paired or unpaired for session visibility checks
- find the client ID associated with a request, checking cookies first
- understand how the requester's name is derived for activity logs
- check the rules for writing to an existing session based on client pairing/ownership

## Not here
- The definition of `CLIENT_HEADER`, `CLIENT_ID_COOKIE`, `COOKIE_NAME`, or `owner_key` (see `ai/modules/server/services/auth.md`).
- The logic for determining if a request is local (see `ai/modules/server/services/auth.md`).

## How it works
### Determining Viewer Identity
1. `viewer(request)` is called to establish the client's `Viewer` object.
2. It first attempts to retrieve authentication state from `request.app.state.auth`.
3. If `auth` is missing, it defaults to an unpaired client using `owner_key(client_id(request))`.
4. If `auth` exists, it calls `auth.peek_device` using cookies and headers to determine if the device is paired.
5. It returns a `Viewer` object reflecting the paired status and the client's owner ID derived from `client_id(request)`.

### Determining Client ID
1. `client_id(request)` checks `request.cookies` for `CLIENT_ID_COOKIE`.
2. If found, it returns the cookie value.
3. If not found, it checks `request.state.client_id`.
4. If `request.state.client_id` exists and `CLIENT_HEADER` is present in headers, it returns the state value; otherwise, it returns `None`.

### Determining Requester Name
1. `requester_name(request)` retrieves the client's IP address.
2. It checks `request.app.state.auth` for authentication.
3. If `auth` exists, it attempts to determine if the request is local using `auth.is_local_request`.
4. It calls `auth.peek_device` to get device details.
5. If the device has a "name", it returns that name; otherwise, it falls back to the IP address or "unknown".

### Determining Client Label
1. `client_label(client)` takes a client dictionary (containing "host" and "activity").
2. It strips whitespace from "host" and "activity".
3. If "activity" starts with "busy: ", it strips the prefix.
4. It constructs a label as "host: activity" if both exist, otherwise returns the host or activity alone.

## Changing it
### Modifying Session Visibility Rules
1. Modify the `can_see` method within the `Viewer` dataclass to change the logic for when a client can view a session.
2. Modify the `can_write` method within the `Viewer` dataclass to change the conditions for writing to a session.

### Changing how Client ID is determined
1. Modify `client_id(request)` to check for alternative sources of the client ID instead of or in addition to cookies/state.

## Contracts & pitfalls
- `Viewer.can_see` relies on `self.paired` being accurate; if pairing status is wrong, visibility rules are incorrect.
- `Viewer.can_write` has specific behavior for `self.owner is None` (CLI clients) which is hardcoded to return `True` if `exists` is false.
- `requester_name` relies on `auth.is_local_request` succeeding without exception to return a device name.
- `client_label` assumes the structure of the `client` dictionary passed to it.

## Configuration
No configuration.
