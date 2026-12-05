# Web Tools Module (`ai/modules/tools_web/tools.py`)

This file provides two primary web interaction tools: `web_search` for querying DuckDuckGo and `web_read` for downloading and extracting clean text from a given URL.

## Look here to
- How to change the DuckDuckGo search URL or User-Agent string for `web_search`
- Where to modify the character limits for text extraction in `web_read`
- How to adjust the HTML parsing logic in `_TextExtractor` to handle different content structures
- What to do if `web_search` returns a "blocked" error status
- How to ensure `web_read` correctly handles non-HTML content types like JSON or XML
- Where to find the definition of the `@tool` decorator used on `web_search` and `web_read`

## Not here
- The definition of the `tool` decorator itself: found in [ai/tools/base.md](/ai/tools/base.md).
- The logic for handling redirects or complex JavaScript interactions: this module explicitly defers to the playwright tool.
- The specific implementation details of the `requests` library: it is imported lazily within `_requests()`.

## How it works
### Web Search Flow (`web_search`)
1. Input query and optional region are validated.
2. A POST request is sent to `SEARCH_URL` using `_requests()` with the specified `User-Agent` and `TIMEOUT`.
3. If the HTTP status code is not 200, the request fails immediately.
4. `parse_search_results` processes the HTML response using `_DuckDuckGoParser` to extract titles, URLs, and snippets.
5. If results are found, they are returned; otherwise, a check for block indicators ("anomaly", "captcha") is performed before returning an empty list.

### Web Reading Flow (`web_read`)
1. The input `url` is sanitized, ensuring it starts with `http(s)://` or prepending `https://` if it appears to be a domain.
2. A GET request is made to the `url` using `_requests()`, respecting `TIMEOUT` and `MAX_DOWNLOAD_BYTES`.
3. If the status code is 400 or higher, it returns a failure, noting potential blocking.
4. The content is streamed and decoded based on `Content-Type` headers or by inspecting meta tags.
5. If the content type suggests HTML, `html_to_text` is called, which uses `_TextExtractor` to parse and clean the content, prioritizing the `<main>` or `<article>` sections.
6. The final result includes the truncated content, total character count, and a `truncated` flag if the content exceeded `max_chars`.

## Changing it
### Adjusting Search Parameters
1. Modify `SEARCH_URL` or `USER_AGENT` constants at the top of the file to change the target endpoint or identity.
2. Update the logic inside `web_search` if different query parameters (beyond `query` or `region`) need to be sent to DuckDuckGo.

### Modifying Text Extraction Rules
1. To change which HTML tags are ignored during content extraction, modify the sets `SKIP_TAGS`, `SKIP_ROLES`, or `SKIP_CLASS_HINTS` within `_TextExtractor`.
2. To change the logic for prioritizing main content, adjust `MAIN_TAGS` or the condition checking `self._main_span` in `handle_starttag`.

### Changing Download Limits
1. Update `TIMEOUT` or `MAX_DOWNLOAD_BYTES` constants to change network request constraints for both search and read operations.

## Contracts & pitfalls
- `web_search` relies on the specific HTML structure of DuckDuckGo results; changes to the search engine's front-end will break `_DuckDuckGoParser`.
- `web_read` assumes that if `Content-Type` is not text/html, the body is plain text, JSON, or XML, otherwise it fails.
- `_TextExtractor` prioritizes content within `<main>` or `<article>` tags; if the primary content resides outside these tags, the extraction might be incomplete.
- If `web_read` encounters a 403/429, it signals that the site blocks automated requests, requiring the use of the playwright tool.

## Configuration
No configuration.
