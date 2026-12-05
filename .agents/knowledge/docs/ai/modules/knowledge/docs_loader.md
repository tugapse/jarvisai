# Markdown documentation loader (`src/ai/modules/knowledge/docs_loader.py`)

This file is responsible for parsing raw Markdown documents, splitting them into semantically searchable chunks based on headings, and extracting metadata like internal link keys and the document's source file key.

## Look here to
- How to split a document into overlapping word chunks for semantic search?
- Where is the logic to extract the `source_file_key` from an 'Overview' table in Markdown?
- How to parse Markdown headings and structure the document into sections?
- How are internal links extracted and converted to path keys?

## Not here
- The definition of `file_key` or `path_key`: found in [ai/modules/knowledge/schema.md](/ai/modules/knowledge/schema.md).
- The structure of `DocChunk` or `ParsedDoc`: defined in this file, but their usage context is elsewhere.
- The overall repository structure or agent execution flow: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Parsing Markdown Structure
1. The function `parse_markdown` iterates over lines of the input `text`.
2. It uses `_FENCE_RE` to track if it is inside a code fence block.
3. If a line matches `_HEADING_RE` and is not in a fence, it finalizes the previous section (if content exists) and starts a new section, capturing the heading, level, and body lines.
4. After iterating, the final buffered section is appended.
5. The title is determined: first from the first level-1 heading, or falling back to the `doc_key`.
6. The document body is then processed by iterating through the collected sections.
7. For each section, `chunk_text` is called on the joined body text to generate overlapping word chunks.
8. Finally, `_LINK_RE` scans the entire text to find all internal links, which are converted to keys using `file_key` and collected into `links`.
9. `_overview_source` is called to extract the `source_file_key` from the first 'Overview' table found.

### Chunking Text
1. The `chunk_text` function takes the full text, splits it into words, and checks for edge cases (empty text, chunk size <= overlap).
2. If standard chunking is required, it iterates, appending a chunk of `chunk_size` words, and then advances the index by `chunk_size - overlap` to create overlap.

## Changing it
### Adjusting Chunk Size and Overlap
1. Modify the global constants `SECTION_WORDS` or `SECTION_OVERLAP` at the top of the file.
2. If you need dynamic chunking behavior, modify the logic inside `chunk_text`.
3. Ensure that any downstream consumers expecting chunks adhere to the new size/overlap parameters.

### Modifying Link Extraction Logic
1. Change the regex in `_LINK_RE` if the expected Markdown link format changes.
2. If the logic for determining if a link should be included (e.g., excluding the document's own key) needs refinement, modify the conditional check within the link extraction loop in `parse_markdown`.

## Contracts & pitfalls
- The `_overview_source` function assumes the 'Overview' table is structured with the second cell containing the relevant key, and that the first row is the target.
- The title fallback logic relies on `doc_key` being correctly formatted or the first section having a level-1 heading.
- `file_key(target)` handles matching links with or without file extensions; changes to `ai/modules/knowledge/schema.py` could break this assumption.
- The `chunk_text` function handles blank text by returning an empty list, but if the input text is non-empty but results in no words, it returns `[""]`.

## Configuration
No configuration.
