## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| docs_loader | /modules/knowledge/docs_loader.py |

This component is responsible for parsing raw Markdown documentation files into structured, searchable data chunks. Its primary function is to segment large documents based on Markdown headings (H1-H3) and then further break down those sections into smaller, overlapping word chunks suitable for semantic search indexing. It also extracts metadata, such as internal links and the source file key, from the document content.

It serves as a critical data ingestion layer within the knowledge base pipeline. It takes unstructured Markdown text and transforms it into the `ParsedDoc` structure, which is then used by downstream indexing services. It relies on `ai.modules.knowledge.schema` for path key resolution when processing internal links.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| DocChunk | Class | Represents a single, word-chunked segment of text extracted from a document section. |
| ParsedDoc | Class | Aggregates the entire parsed document, containing the title, list of `DocChunk`s, internal `links`, and the `source_file_key`. |
| chunk_text(text: str, chunk_size: int = SECTION_WORDS, overlap: int = SECTION_OVERLAP) -> List[str] | Function | Splits a given string of text into a list of overlapping word chunks based on specified size and overlap parameters. |
| parse_markdown(text: str, doc_key: str = "") -> ParsedDoc | Function | Parses a complete Markdown string, generating a `ParsedDoc` object containing all structured data, chunks, and metadata. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The parsing process iterates over lines, using regex to detect headings (`_HEADING_RE`) and fences (`_FENCE_RE`). When a heading is found, the preceding buffered lines are treated as a section. The body text of each section is then passed to `chunk_text`, which performs word-based splitting with overlap. Internal links are extracted using `_LINK_RE` and resolved using `path_key`. The `_overview_source` helper specifically scans for an "Overview" table structure to extract a `source_file_key`.
- **Side Effects:** None. The component is purely computational, performing string manipulation, regex matching, and data structure construction.
- **Error Handling:** The `chunk_text` function handles empty input text by returning an empty list. The `parse_markdown` function provides fallback logic for the document `title` if it cannot be determined from the headings or `doc_key`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `dataclasses`, `typing`
- **Internal:** [ai.modules.knowledge.schema](/ai/modules/knowledge/schema.py)