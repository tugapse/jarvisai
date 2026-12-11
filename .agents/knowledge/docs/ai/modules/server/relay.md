# Relay mode helpers (`ai/modules/server/relay.py`)

This file provides utility functions for managing and validating the Brain Server URL when the application runs in relay mode, determining if the relay points back to the local machine.

## Look here to
- How to ensure the Brain Server URL is correctly formatted for relay mode.
- How to check if the configured `relay_url` points to the current server instance to prevent infinite loops.
- What the default port assumptions are when parsing a URL in relay mode.

## Not here
- The main logic for running the website or agent, which is handled elsewhere.
- The definition of the Brain Server itself, which is external to this module.

## How it works
### Normalizing the Relay URL
1. `normalize_relay_url` takes an optional URL string.
2. It strips whitespace and trailing slashes from the input.
3. If the string is empty after stripping, it returns `None`.
4. If the URL lacks a scheme (e.g., "example.com"), it prepends "http://".
5. The resulting normalized URL is returned.

### Checking for Self-Relay
1. `is_self_relay` parses the `relay_url` to extract its port and hostname.
2. It determines the expected port from the URL or defaults to 443/80 if the scheme is present.
3. It compares the parsed port against the provided local `port`.
4. It gathers a set of local hostnames (including `localhost`, `0.0.0.0`, and IPs resolved via `socket.gethostname()` and `socket.getfqdn()`).
5. It returns `True` if the parsed `relay_host` is in the set of local hosts or starts with "127.".

## Changing it
### Modifying URL normalization behavior
1. Change the default scheme prepended in `normalize_relay_url` if HTTP is not the desired default.
2. Update the logic in `normalize_relay_url` if different stripping rules are required for the input URL.

### Adjusting self-relay detection criteria
1. Modify the set of local identifiers (`local`) within `is_self_relay` to include or exclude specific hostnames or IP patterns.
2. Change the port defaulting logic within `is_self_relay` if the standard 80/443 assumption needs alteration.

## Contracts & pitfalls
- `normalize_relay_url` assumes that if a scheme is missing, "http://" is the correct default.
- `is_self_relay` relies on `socket.gethostname()` and `socket.getfqdn()` succeeding; OSError handling is present but might mask configuration issues.
- The port defaulting logic in `is_self_relay` assumes standard HTTP/HTTPS ports (80/443) if the URL is parsed but lacks an explicit port.

## Configuration
No configuration.
