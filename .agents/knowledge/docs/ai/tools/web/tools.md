# Web Tools (`src/ai/tools/web/tools.py`)

This file provides concrete implementations for searching the web via DuckDuckGo and reading the content of specific URLs, abstracting away browser interaction for simple text extraction.

## Look here to
- How to modify the DuckDuckGo search parameters (e.g., `region` or `max_results`) in `web_search`.
- Where to adjust the timeout or maximum download size for web requests.
- How to change the HTML parsing logic in `_TextExtractor` to filter out different types of content.
- What to do if `web_search` returns a "blocked" status, suggesting a switch to the browser tool.
- How to ensure the URL passed to `web_read` is correctly formatted (e.g., adding `https://`).

## Not here
- The definition of the base `tool` class: found in [ai/tools/base.md](/ai/tools/base.md).
- The logic for calling the web tools from an agent: this is handled by the agent orchestration layer.
- The specific implementation of the `requests` library: it is imported lazily within `_requests()`.

## How it works
### Web Search Flow
1. `web_search` receives `query` and optional `max_results`/`region`.
2. It constructs a payload dictionary, setting `kl` if `region` is provided.
3. It calls `_requests().post` to send a POST request to `SEARCH_URL` using `USER_AGENT` and `TIMEOUT`.
4. If the status code is not 200, it returns a failure status.
5. `parse_search_results` processes the response text using `_DuckDuckGoParser`.
6. `_DuckDuckGoParser` parses the HTML, extracting title, URL, and snippet, while filtering out ads and cleaning URLs via `_clean_result_url`.
7. The results are deduplicated and truncated to `max_results`.
8. If no results are found, it checks the response text for block indicators ("anomaly", "captcha") before returning success with an empty list.

### Web Read Flow
1. `web_read` receives a `url` and optional `max_chars`.
2. It sanitizes the `url`, ensuring it starts with `http://` or `https://` by prepending `https://` if it matches a domain pattern.
3. It performs a GET request using `_requests().get` with `allow_redirects=True` and streams content up to `MAX_DOWNLOAD_BYTES`.
4. If the status code is 400 or higher, it returns a failure status, noting potential blocking.
5. It checks the `Content-Type` header to ensure the body is text-like (text/, json, xml, javascript).
6. It attempts to determine the correct encoding from headers or by inspecting meta tags, falling back to `utf-8`.
7. If the content type is HTML, `html_to_text` is called, which uses `_TextExtractor` to strip markup and extract the main content based on `<main>` or `<article>` tags.
8. The final result is returned, including `truncated` status if the content exceeded `max_chars`.

## Changing it
### Adjusting Search Parameters
1. Modify `SEARCH_URL`, `USER_AGENT`, or `TIMEOUT` constants at the top of the file.
2. If changing the default `max_results`, update the default value in `web_search` or the `max(1, min(20, ...))` logic.
3. If changing the default region handling, modify how `data["kl"]` is set in `web_search`.

### Changing HTML Extraction Logic
1. Modify the `SKIP_TAGS`, `SKIP_ROLES`, or `SKIP_CLASS_HINTS` sets within `_TextExtractor`.
2. If you need to prioritize content from a different tag, modify `MAIN_TAGS` or the logic checking for `role="main"` in `handle_starttag`.
3. If you want to change how text is cleaned, modify the `_tidy` static method in `_TextExtractor`.

## Contracts & pitfalls
- The `web_search` tool relies on the DuckDuckGo endpoint structure remaining stable; changes to the site's HTML will break `_DuckDuckGoParser`.
- `web_read` assumes that if the content type is text-like, the encoding can be reliably determined from headers or meta tags, otherwise it defaults to `utf-8`.
- The `_TextExtractor` prioritizes content within `<main>` or `<article>` tags; content outside these tags will be included only if the main span is not found.
- If `web_read` receives a 403/429, it explicitly advises using the browser tool, indicating a known limitation of this non-browser implementation.

## Configuration
No configuration.
