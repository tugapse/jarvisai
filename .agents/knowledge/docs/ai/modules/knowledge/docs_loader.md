# Markdown documentation loader (`src/ai/modules/knowledge/docs_loader.py`)

This file is responsible for parsing raw Markdown documents, splitting the content into semantically meaningful chunks based on headings, and extracting metadata like internal links and source file keys.

## Look here to
- How to split a document into word-count chunks for semantic search?
- Where is the logic to extract the `source_file_key` from an 'Overview' table in Markdown?
- How to find all internal links (`path keys`) within a document's content?
- What is the default behavior for the document `title` if no H1 heading exists?

## Not here
- The definition of `file_key` or `path_key`: handled by [ai/modules/knowledge/schema.md](/ai/modules/knowledge/schema.md).
- The structure of the `DocChunk` or `ParsedDoc` objects: defined within this file.

## How it works
### Parsing Document Structure
1. The input `text` is split into `lines`.
2. The code iterates through lines, tracking state (`in_fence`) to handle code blocks.
3. When a line matches `_HEADING_RE`, the preceding buffered lines (`buf`) are saved as a section `(heading, level, [lines])`.
4. The `current_heading` and `current_level` are updated based on the heading match.
5. After iterating all lines, the final buffered section is appended.
6. The `title` is determined: first from the H1 heading, falling back to the last segment of `doc_key` if no title is found.
7. Each saved section is processed: the body text is passed to `chunk_text` to generate overlapping word chunks, creating `DocChunk` objects.
8. The entire text is scanned using `_LINK_RE` to find all internal links, which are then converted to `file_key`s and collected.
9. Finally, `_overview_source` is called on the original lines to extract the `source_file_key`.

### Chunking Text
1. `chunk_text` splits the input `text` by whitespace into `words`.
2. If text is empty, an empty list is returned.
3. If `chunk_size` is too small or text is short, the whole text is returned as one chunk.
4. Otherwise, chunks are created by taking slices of `words` of size `chunk_size`, advancing the start index by `chunk_size - overlap` for subsequent chunks.

## Changing it
### Adjusting Chunking Granularity
1. Modify `SECTION_WORDS` or `SECTION_OVERLAP` constants at the top of the file.
2. If the logic needs to change how word splitting occurs, modify `chunk_text`.

### Modifying Link Extraction Logic
1. Change the regex in `_LINK_RE` if different link patterns need to be captured.
2. Adjust the filtering logic within the link collection loop in `parse_markdown` to exclude specific `doc_key`s or link types.

## Contracts & pitfalls
- The `_overview_source` function relies on the 'Overview' heading being present and the source file key being in the second cell of the first data row following that heading.
- `file_key` conversion handles links with or without extensions, which is relied upon by the link extraction logic.
- The `title` fallback logic assumes that if no H1 exists, the first heading found is the primary title, or it defaults to the filename segment.
- The link collection explicitly excludes the document's own `doc_key` and its path key from being listed as internal links.

## Configuration
No configuration.
