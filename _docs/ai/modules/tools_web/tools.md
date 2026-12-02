## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Web Tools | /ai/modules/tools_web/tools.py |

This component provides utilities for interacting with the web, specifically enabling web search via DuckDuckGo and reading the content of arbitrary URLs. It abstracts away the complexities of HTTP requests and HTML parsing, allowing other parts of the system to retrieve information from the live internet without needing a full browser environment.

This module serves as a critical external service layer within the application architecture. It implements two primary functions: `web_search`, which interfaces with the [ai/tools/base.md] tool interface to perform searches, and `web_read`, which fetches and cleans content from a given URL. These tools are designed to augment the AI's knowledge base with real-time, external data.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `web_search` | Function | Searches the web using DuckDuckGo, returning a list of results containing title, URL, and snippet. Accepts `query`, `max_results`, and `region`. |
| `web_read` | Function | Downloads a web page from a specified URL, extracts its title and clean text content, and returns metadata like truncation status. Accepts `url` and `max_chars`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module uses `_DuckDuckGoParser` to parse search results from raw HTML, extracting titles, URLs, and snippets. For reading, `_TextExtractor` parses HTML, intelligently stripping out scripts, navigation chrome, and focusing on main content blocks (`<main>`, `<article>`) to produce clean, readable text.
- **Side Effects:** The code performs network I/O via HTTP requests to external endpoints (`SEARCH_URL`) and reads/writes data to the network stream.
- **Error Handling:** `web_search` handles request failures, HTTP status codes, and specific block detection phrases in the response body. `web_read` handles HTTP status codes (4xx/5xx) and attempts to decode content based on detected or inferred character sets.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `re`, `html`, `urllib.parse`, `requests` (lazy import)
- **Internal:** [ai/tools/base.md]
