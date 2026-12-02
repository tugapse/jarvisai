## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Relay Mode Helpers | /ai/modules/server/relay.py |

This component provides utility functions necessary for implementing "relay mode" when running the agent alongside a Brain Server. Its primary responsibility is to correctly parse, normalize, and validate the target URL for model inference when the agent needs to communicate with a remote server.

This module acts as a low-level utility layer within the server infrastructure. It supports the core functionality of the application by determining if the intended target server is local to prevent infinite request loops, which is crucial for stable operation alongside components like [ai/__init__.md](/ai/__init__.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `normalize_relay_url` | Function | Normalizes a provided URL string for the Brain Server in relay mode, ensuring it has a scheme and no trailing slash. Returns `None` if the input is empty. |
| `is_self_relay` | Function | Checks if the provided `relay_url` points to the same host and port as the current process, preventing self-referential request loops. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `normalize_relay_url` strips whitespace and trailing slashes, prepending "http://" if no scheme is present. `is_self_relay` parses the URL to extract the port and hostname. It then gathers the current machine's local hostnames and IPs using `socket` functions to compare against the parsed relay hostname.
- **Side Effects:** Reads system information (hostname, IP addresses) via `socket.gethostname()`, `socket.getfqdn()`, and `socket.gethostbyname_ex()`.
- **Error Handling:** `is_self_relay` uses a `try...except ValueError` block during URL parsing to safely handle malformed URLs.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `socket`, `typing`, `urllib.parse`
- **Internal:** [ai/__init__.md](/ai/__init__.md)
