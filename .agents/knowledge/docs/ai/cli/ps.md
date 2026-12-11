# ai/cli/ps.py (`ai/cli/ps.py`)

This file provides the command-line interface logic for listing all currently running JARVIS instances (sessions, agents, servers) on the machine.

## Look here to
- How do I list all running JARVIS instances using `ai ps`?
- Where is the logic to determine the current working directory (`cwd`) for a running process?
- How can I output the list of running instances in JSON format?
- What is the flow for rendering the instance list into an aligned table?
- How is the uptime string formatted from a start timestamp?

## Not here
- The definition of what constitutes a "JARVIS instance" (mode, registration) is handled by the services ([ai/services/directory_manager.md](/ai/services/directory_manager.md) and [ai/services/process_manager.md](/ai/services/process_manager.md)).
- The command registration mechanism is handled by the base CLI structure ([ai/cli/base.md](/ai/cli/base.md)).
- Color definitions used in rendering are imported from ([ai/color.md](/ai/color.md)).

## How it works
### Listing running instances (ai ps / ai sessions running)
1. `list_running` is called, checking if `list_running` is true via `args`.
2. `running_instances` is called, which uses `DirectoryManager().get_pid_directory()` to find process directories.
3. `ProcessManager.list_instances` retrieves the raw list of instances.
4. The list is filtered to exclude the PID of the current process (`os.getpid()`).
5. For instances lacking a `cwd`, the code attempts to read the actual path from `/proc/{pid}/cwd` using `os.readlink`.
6. If `ps_json` is true, `json.dumps` is used to print the list and exit.
7. Otherwise, `shutil.get_terminal_size` determines the terminal width.
8. `render_table` is called with the instances and width to generate the formatted string.
9. The resulting table string is written to `sys.stdout` and the program exits.

### Rendering the table
1. `rows` iterates over instances, calling `_home` to normalize paths and `format_uptime` to calculate duration.
2. `render_table` calculates necessary column widths based on the data in `rows`.
3. It constructs the header line using `COLUMNS`.
4. It iterates through instances again, calling `line` to format each row, and then appends a detail line below the row if `command` or `session` exists.

## Changing it
### Modifying the terminal width used for rendering
1. Change the default width passed to `render_table` in `list_running` if you want a hardcoded fallback instead of relying on `shutil.get_terminal_size`.
2. If you need to change the default width used when `shutil.get_terminal_size` fails, modify the default argument in `render_table`.

### Altering how the uptime is calculated
1. Modify the logic inside `format_uptime` to change the time unit calculation (e.g., changing how days are calculated).
2. Ensure the input `started` string format (`"%Y-%m-%d %H:%M:%S"`) matches the data provided by the instance registry.

## Contracts & pitfalls
- The `running_instances` function relies on the OS structure `/proc/{pid}/cwd` being present and readable for accurate `cwd` retrieval on Linux.
- `format_uptime` expects the `started` field in the instance dictionary to be a string matching the format `"%Y-%m-%d %H:%M:%S"`.
- The `render_table` function enforces maximum widths for the "FOLDER" (40 chars) and "MODEL" (24 chars) columns, which limits how much information can be displayed in those cells.
- The `activity_text` function assumes that if `waiting` is present and `mode` is not "server", the prefix should be constructed as specified.

## Configuration
No configuration.
