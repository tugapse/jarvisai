# MemoryView (`src/ai/modules/vector_memory/memory_view.py`)

This file provides pure functions responsible for rendering various views of long-term memory records from `VectorMemory.list_memories`, including list views, detail views, conflict group views, and consolidation reports, outputting ANSI strings.

## Look here to
- how to display a list of memory records with status and staleness indicators
- what the structure of a memory record looks like when rendering details
- how to format and display groups of similar memories for consolidation
- how to generate the final report string for memory consolidation operations
- what the color codes are for different memory statuses (active, superseded, expired, forgotten)

## Not here
- the underlying logic for retrieving or modifying memory records (use [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md))
- the definition of memory statuses (use [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md) for `STATUS_ACTIVE`)
- the definition of `short_id` or `memory_date` formatting (use [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md))

## How it works
### Rendering a single memory row
1. `render_row` takes a `record` dictionary and a `width`.
2. It determines the status, defaulting to `STATUS_ACTIVE` if missing.
3. It constructs the header using `short_id` and `memory_date`.
4. It conditionally appends status tags and stale tags based on `show_status` or the record's status.
5. It calculates the available room width and uses `_clip` to truncate the content before assembling the final string.

### Rendering a list of memories
1. `render_list` checks if the input `records` list is empty; if so, it returns a "No memories" message.
2. If records exist, it initializes the output with a title and count.
3. It iterates over `records`, calling `render_row` for each item to generate the line strings.
4. It joins these lines with newlines to form the final output.

### Rendering memory details
1. `render_detail` constructs a list of label-value pairs based on fields like `id`, `type`, `status`, `created_at`, etc.
2. It conditionally adds entries for `superseded_by` and `stale` if they exist in the record.
3. It formats these pairs into labeled rows, followed by the raw content.

### Rendering memory groups
1. `render_groups` checks if the input `groups` list is empty; if so, it returns a "No groups" message.
2. It prints a header indicating the number of groups and notes on consolidation.
3. It iterates through the groups, calling `render_row` for every record within that group, prefixed by the group number.

### Rendering consolidation report
1. `render_consolidation` checks for the existence of `groups` and `changed` flags in the `report`.
2. If no groups exist, it returns a "No groups" message.
3. If no changes occurred, it returns a message stating everything holds.
4. If changes exist, it iterates through `report["details"]`, printing the "before" (red) and "after" (green) content for each detail, followed by a summary line indicating dry-run status or successful consolidation counts.

## Changing it
### Modifying the memory row display width
1. Adjust the `width` parameter in calls to `render_row` within `render_list` and `render_groups`.
2. If the content clipping logic needs adjustment, modify the `_clip` function.

### Changing the structure of the detail view
1. Modify the list of tuples within `render_detail` to include or exclude specific fields from the output.
2. If a new optional field needs display, add a corresponding check (`if record.get("new_field"):`) and append the new label/value pair to the `rows` list.

### Altering consolidation report output
1. Modify the logic within `render_consolidation` to change the summary text or the way "before" and "after" content is presented.
2. If a new type of change needs reporting, update the structure expected in the `report` dictionary and add corresponding rendering logic.

## Contracts & pitfalls
- `render_row` assumes `record` contains 'id', 'created_at', and 'content' if `show_status` is False or if status is active.
- `render_detail` relies on `short_id` and `memory_date` functions from the vector memory module to correctly format IDs and dates.
- `render_groups` assumes the input `groups` list is correctly structured as a list of lists of memory records.
- `render_consolidation` expects the `report` dictionary to contain 'groups', 'changed', 'details', 'stored', 'superseded', and 'groups' keys.

## Configuration
No configuration.
