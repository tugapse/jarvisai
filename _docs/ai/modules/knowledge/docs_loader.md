## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **docs_loader** | [ai/modules/knowledge/docs_loader.py](/ai/modules/knowledge/docs_loader.py) |

This component is responsible for parsing raw Markdown documentation files into structured, searchable data objects. Its primary function is to segment a document into meaningful sections based on Markdown headings (H1-H3) and subsequently break down those sections into smaller, overlapping word chunks suitable for semantic search indexing. Furthermore, it extracts metadata, specifically identifying internal links and the document's source file key from a dedicated "Overview" table.

This module serves as a critical data ingestion layer within the knowledge base system. It takes unstructured Markdown text and transforms it into the `ParsedDoc` structure, which is then used by downstream services. It relies on the `path_key` utility found in [ai/modules/knowledge/schema.md] to resolve internal references found within the document content.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `DocChunk` | Class | Represents a single, word-chunked piece of text extracted from a document section. Contains the heading, level, text content, and chunk index. |
| `ParsedDoc` | Class | The primary container object holding the parsed document. It stores the document title, a list of `DocChunk`s, a list of resolved internal link keys, and the source file key. |
| `chunk_text` | Function | Splits a given string of text into a list of overlapping word chunks based on specified size and overlap parameters. |
| `parse_markdown` | Function | The main entry point. Parses raw Markdown text, generating a `ParsedDoc` object containing all structured data, chunking, and metadata extraction. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The process involves sequential parsing: first, identifying sections using regex matching for headings (`_HEADING_RE`); second, iterating over these sections and applying the `chunk_text` function to break down the body text into overlapping units; third, scanning the entire text for internal Markdown links (`_LINK_RE`) and resolving them using `path_key`; and finally, attempting to extract the `source_file_key` by analyzing the structure of the first table under an "Overview" heading (`_overview_source`).
- **Side Effects:** None. The component is purely computational, operating on input strings and returning structured data objects.
- **Error Handling:** The `_overview_source` function handles cases where the "Overview" table structure is not found or invalid, returning `None` for the `source_file_key`. The `chunk_text` function handles empty input text by returning an empty list.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `dataclasses`, `typing`
- **Internal:** [ai/modules/knowledge/schema.py](/ai/modules/knowledge/schema.py)
