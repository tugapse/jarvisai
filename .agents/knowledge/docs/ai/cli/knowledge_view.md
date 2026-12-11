# Knowledge View (`src/ai/cli/knowledge_view.py`)

This file is responsible for rendering various terminal user interface (TUI) components related to the knowledge build process, including summaries, progress indicators, and project listings.

## Look here to
- How to display the status of a knowledge build summary card (`render_summary`).
- What the different status labels mean for a file's kind (e.g., "new", "changed", "failed before").
- How to show the overall status of multiple projects (`render_projects`).
- How to manage the animated status indicator during a build (`Busy` class).
- What the ETA calculation logic is for ongoing model calls (`Eta` class).

## Not here
- The core logic for building or updating knowledge is not in this file; it relies on data structures passed to rendering functions.
- The definition of the `TerminalUI` constants is in [ai/agents/terminal_ui.py](/ai/agents/terminal_ui.md).
- The rendering of the card structure itself is handled by `R.render_card` from [ai/agents/chat_ui/renderer.py](/ai/agents/chat_ui/renderer.md).

## How it works
### Busy Status Animation Flow
1. An instance of `Busy` is created.
2. `start(text)` is called, which checks if the stream is a TTY. If so, it starts a daemon thread running `_spin`.
3. `_spin` loops, acquiring a lock, writing the current spinner frame and text to the stream using ANSI escape codes (`\r\033[2K`), and flushing.
4. The loop waits for `self._stop.wait(self.interval)`.
5. `stop()` is called (registered via `atexit`), which sets the stop event, clears the line using ANSI codes, and joins the thread.

### Knowledge Build Summary Flow (`render_summary`)
1. The function calculates the available inner width based on terminal size or provided width.
2. It constructs the header rows using `_tail` and `_home` to format project, source, and output paths.
3. It calls `R.render_card` to create the main summary card.
4. It calls `_render_orphans` to append a line about removed outputs if orphans exist.
5. It iterates through `preview["files"]`, calculating kind counts and using `_reason` to determine the status label for each file, appending these to the lines list.
6. It appends a summary line showing the total files and model calls if files exist or orphans are present.
7. It returns the joined lines.

### Project Listing Flow (`render_projects`)
1. If no projects are provided, a default message is returned.
2. It determines the necessary widths for project names and paths based on the input data.
3. It constructs a header row defining columns (PROJECT, PATH, FILES, KIND_ORDER, UPDATED).
4. It iterates through the `projects` list:
    a. If the project has a `status`, it calculates coverage bars using `coverage_bar` for each kind in `KIND_ORDER`, formats the status, and appends the update time using `_ago`.
    b. If no status exists, it shows a placeholder indicating the number of sources.
5. It returns the joined lines, concluding with a hint to view details in the project folder.

## Changing it
### Adjusting the maximum number of files shown in summary
1. Modify the `MAX_LISTED` constant at the top of the file.
2. If the change affects layout, verify the calculation of `name_width` within `render_summary`.

### Changing the status label mapping
1. Modify the `STATUS_LABEL` dictionary to change how build statuses map to displayed labels (e.g., changing "new" to "pending").
2. Ensure `_reason` correctly handles the new label logic.

### Modifying the ETA calculation logic
1. Adjust the time calculation within the `Eta.finish` method.
2. If changing the time unit (e.g., from minutes to hours), update the division factors (e.g., `/ 60`).

## Contracts & pitfalls
- The `Busy` class relies on `sys.stdout` or a provided stream being a TTY for its animation to function correctly.
- `render_summary` assumes `preview` contains keys like `"source_root"`, `"output"`, `"files"`, and `"calls"`.
- `render_projects` relies on `status` containing `"source_files"` and the `KIND_ORDER` tuple for consistent column ordering.
- `_home` relies on `os.path.expanduser("~")` being the correct user home directory for path resolution.

## Configuration
No configuration.
