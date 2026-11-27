## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Relay Mode Helpers** | [modules/server/relay.py](/modules/server/relay.py) |

This component provides utility functions necessary for implementing a relay mode when the agent communicates with a remote "Brain Server." Its primary responsibility is to normalize the connection URL and determine if a connection attempt should be blocked because the relay URL points back to the local machine, which would cause an infinite request loop.

This code functions as a low-level networking utility layer, supporting the core service functionality described in the relay mode documentation. It is used by the server process to validate connection endpoints before initiating inference calls to the [Brain Server](/modules/server/brainhub.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `normalize_relay_url` | Function | Takes an optional URL string, strips whitespace and trailing slashes, ensures it has a scheme (defaulting to http:// if missing), and returns the normalized URL or None if the input is empty. |
| `is_self_relay` | Function | Checks if the provided `relay_url` points to the same host and port as the current process. It gathers local hostnames and IPs to accurately determine if a request would loop back to itself. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `normalize_relay_url` performs string manipulation and basic URL parsing. `is_self_relay` parses the URL to extract the port and hostname, then uses `socket` functions (`gethostname`, `getfqdn`, `gethostbyname_ex`) to build a set of known local addresses against which the relay hostname is checked.
- **Side Effects:** Interacts with the network stack via `socket.gethostname()`, `socket.getfqdn()`, and `socket.gethostbyname_ex()` to resolve local machine identifiers.
- **Error Handling:** `is_self_relay` uses a `try...except ValueError` block during URL parsing and a `try...except OSError` block during socket operations to gracefully handle malformed URLs or system errors during hostname resolution.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `socket`, `typing`, `urllib.parse`
- **Internal:** None