# RemoteServer (`src/ai/services/remote_server.py`)

This file manages communication with external JARVIS servers, handling token-based authentication and the initial pairing process for protected routes.

## Look here to
- How do I correctly format a server address like "server-x:9999" into a usable URL?
- Where is the token stored for a specific remote server URL?
- How can I trigger the pairing flow if a request returns a 401 Unauthorized error?
- What is the flow for making a protected request using a stored token?
- How do I change the default timeout for remote server requests?

## Not here
- The specific implementation of the underlying HTTP request mechanism: this uses `httpx.request` by default, but it can be injected.
- The logic for retrieving the user's home directory: this is delegated to `ai/services/directory_manager.py` ([ai/services/directory_manager.md]).
- The definition of the `RemoteServerError` exception: this is defined locally but represents a user-facing error from the server.

## How it works
### Normalizing a Server Address
1. `normalize_url(address)` is called to convert various input formats (e.g., "server-x:9999", "server-x") into a standardized `http://server-x:9999` format.
2. If the input is empty, it raises `RemoteServerError`.

### Making a Protected Request
1. `RemoteServer.call()` retrieves the token for the server's URL from the `TokenStore`.
2. `_send()` is called, passing the token in the `Authorization: Bearer <token>` header if one exists.
3. If the response status code is 401, the token is invalidated (`self.tokens.set(self.url, None)`), and `self.pair()` is called to initiate pairing.
4. The request is resent using the newly acquired token.
5. If the final status code is $\ge 400$, `RemoteServerError` is raised using `_detail(response)`.
6. Otherwise, the JSON response is returned.

### Pairing with a Remote Server
1. `RemoteServer.pair()` first calls `_send()` to POST to `/api/v1/auth/pair/start` to get a `pairing_id`.
2. The CLI prompts the user for a 6-digit code using `self.ask("Code: ")`.
3. A loop attempts to POST the `pairing_id` and the user-provided `code` to `/api/v1/auth/pair/finish`.
4. If the status code is 200, the token is extracted, stored via `self.tokens.set(self.url, token)`, and returned.
5. If the status code is 401, the loop continues to prompt for a new code; otherwise, it raises an error.

## Changing it
### Changing the Default Request Library
1. Modify the `__init__` method of `RemoteServer` to accept a custom request function instead of relying on the `httpx` import fallback.
2. Ensure the new request function signature matches `Callable[..., Any]` expected by `RemoteServer.__init__`.

### Customizing Token Storage Location
1. Modify `default_token_path()` to accept a custom directory path or use a different base directory manager instance.
2. Update `TokenStore.__init__` to accept and use this custom path.

## Contracts & pitfalls
- The pairing process relies on the server printing a 6-digit code to its *terminal* or *service log*, which the CLI must capture via `self.ask()`.
- If a token is refused (401), the existing token is explicitly dropped (`self.tokens.set(self.url, None)`), forcing a re-pair.
- `TokenStore.set()` ensures the token file is created with mode 600 and uses atomic replacement (`os.replace`) to prevent corruption during writes.
- `RemoteServerError` is used both for network failures and for server-reported errors (e.g., pairing refusal).

## Configuration
No configuration.
