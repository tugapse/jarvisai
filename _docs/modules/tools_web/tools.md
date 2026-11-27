## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Web Tools Module** | [modules/tools_web/tools.py](/modules/tools_web/tools.py) |

This component provides functionality for interacting with the web without launching a full browser instance. It offers two primary capabilities: `web_search`, which queries DuckDuckGo to retrieve titles, URLs, and snippets for a given search query, and `web_read`, which downloads and extracts clean, readable text content from a specified URL.

This module acts as a service layer for external information retrieval. It sits between the core logic and the outside world, providing structured data (search results) or cleaned content (page text). It is intended to be used alongside other tools, such as the playwright tool, when more complex browser interaction is required.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `web_search` | Function | Searches the web using DuckDuckGo. Accepts `query` and optional `max_results` and `region`. Returns a dictionary containing the status and a list of results. |
| `web_read` | Function | Downloads a web page from a given URL and extracts its readable text. Accepts `url` and optional `max_chars`. Returns a dictionary containing the status, content, and metadata. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `web_search` uses `_DuckDuckGoParser` to parse the raw HTML response from DuckDuckGo, extracting structured result objects. `web_read` downloads the content, determines the appropriate encoding, and uses `_TextExtractor` to parse the HTML into a clean text format, prioritizing content within `<main>` or `<article>` tags.
- **Side Effects:** Interacts heavily with the network via HTTP requests to `SEARCH_URL` and arbitrary URLs provided to `web_read`.
- **Error Handling:** Both functions handle network exceptions, HTTP status code failures (e.g., 403/429), and content type mismatches. `web_search` specifically checks for signs of being blocked by the search provider.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `html`, `urllib.parse`, `requests` (imported lazily).
- **Internal:** [ai.tools.base.tool](/ai/tools/base.md)