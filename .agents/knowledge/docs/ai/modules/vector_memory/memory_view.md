# MemoryView (`src/ai/modules/vector_memory/memory_view.py`)

This file provides pure functions to render various views of long-term memory records from `VectorMemory`, returning ANSI formatted strings for display.

## Look here to
- How to display a list of memory records with status and staleness indicators?
- What is the structure of the output when showing memory consolidation results?
- How to render the detailed view of a single memory record?
- Where is the logic for grouping similar memories for conflict resolution?
- How to format the output when no memories or no consolidation groups exist?

## Not here
- The core logic for retrieving or modifying memory records: handled by `ai/modules/vector_memory/vector_memory.md`.
- The definition of memory status constants: found in `ai/modules/vector_memory/vector_memory.md` (e.g., `STATUS_ACTIVE`).
- The overall system initialization or routing: handled by `ai/__init__.md`.

## How it works
### Rendering a single memory row
1. `render_row` takes a `record` dictionary and formats it into a single line, prepending a short ID and date, followed by the content and tags (status, staleness).
2. It uses `_clip` to truncate the content if it exceeds the specified width.

### Rendering a list of memories
1. `render_list` checks if the input `records` list is empty; if so, it returns a "No memories" message.
2. Otherwise, it constructs a title line and then maps `render_row` over every record in the list.

### Rendering memory details
1. `render_detail` constructs a list of label-value pairs based on fields in the `record` (ID, type, status, dates, source).
2. It conditionally appends rows for `superseded_by` and `stale` fields.
3. Finally, it formats these rows and appends the full content as the last line.

### Rendering memory groups
1. `render_groups` checks for empty input; if so, it returns a message indicating no groups.
2. It iterates through the provided `groups` list, printing a header for each group.
3. For each group, it calls `render_row` on every record within that group.

### Rendering consolidation report
1. `render_consolidation` checks if the `report` contains groups or if no changes occurred.
2. If changes exist, it iterates through `report["details"]`, printing the "before" (red) and "after" (green) content for each change.
3. It conditionally appends a dry run message or a success summary based on the `dry_run` flag.

## Changing it
### Adjusting the display width for memory rows
1. Modify the `width` parameter in the call to `render_row` within `render_list` or `render_groups`.
2. If the truncation logic needs adjustment, modify the `width` parameter passed to `_clip` inside `render_row`.

### Changing the output of the consolidation report
1. Modify the logic within `render_consolidation` to change the summary text displayed when `dry_run` is false.
2. If the structure of `report` changes (e.g., adding a new field), update the iteration logic in `render_consolidation`.

## Contracts & pitfalls
- The functions rely on `record` dictionaries containing specific keys (`id`, `content`, `status`, `created_at`, etc.); missing keys will result in default or empty string outputs.
- `STATUS_ACTIVE` must be available from `ai/modules/vector_memory/vector_memory.md` for status rendering to function correctly.
- The `render_groups` function assumes the input `groups` list is ordered correctly (oldest first within each group).
- The `render_consolidation` function relies on `report["details"]` containing dictionaries with `before` and `after` lists of strings.

## Configuration
No configuration.
