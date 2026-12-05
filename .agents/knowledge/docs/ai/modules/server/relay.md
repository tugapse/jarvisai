# Relay mode helpers (`ai/modules/server/relay.py`)

This file provides utility functions for handling and validating the Brain Server URL when operating in relay mode, ensuring correct URL formatting and preventing self-referential loops.

## Look here to
- how to ensure the Brain Server URL is correctly formatted for relay mode
- check if a provided `relay_url` points back to the current server instance
- determine the default port if a scheme is present but no port is specified in the URL
- implement logic to prevent request loops when relaying to self

## Not here
- The main execution logic for starting the server in relay mode (see the overall server entry point).
- The definition of the Brain Server itself.

## How it works
### Normalizing the Relay URL
1. `normalize_relay_url` takes an optional URL string.
2. It strips whitespace and removes any trailing slash.
3. If the string is empty, it returns `None`.
4. If the URL lacks a scheme (e.g., "example.com"), it prepends "http://".
5. The resulting normalized URL is returned.

### Checking for Self-Relay
1. `is_self_relay` parses the `relay_url` to extract the port and hostname.
2. It determines the expected port (80 or 443 if scheme is present, otherwise defaults to 80).
3. It compares the parsed port with the provided local `port`. If they differ, it returns `False`.
4. It gathers a set of known local hostnames (including `localhost`, `0.0.0.0`, and results from `socket.gethostname()` and `socket.getfqdn()`).
5. It checks if the parsed `relay_host` is in the local set or starts with "127.".

## Changing it
### Adjusting default port logic
1. Modify the port determination within `is_self_relay` if the default port for HTTP/HTTPS needs to change.
2. Ensure the calling context provides the correct `port` argument to `is_self_relay`.

## Contracts & pitfalls
- `normalize_relay_url` assumes that if a URL is provided, it is generally parsable, but it handles empty strings gracefully by returning `None`.
- `is_self_relay` relies on the system's `socket` functions (`gethostname`, `getfqdn`, `gethostbyname_ex`) to accurately determine local IPs; failures in these calls are caught, potentially leading to an incomplete local host list.
- The logic for determining the default port (443 for https, 80 otherwise) is hardcoded based on scheme presence.

## Configuration
No configuration.
