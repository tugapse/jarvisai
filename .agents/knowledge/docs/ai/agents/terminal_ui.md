# TerminalUI (`src/ai/agents/terminal_ui.py`)

This file manages all high-fidelity terminal formatting, including loading theme variables from environment variables or specific theme files.

## Look here to
- How do I change the default color scheme or theme used in the terminal output?
- Where is the logic to determine if a variable should come from the OS environment or a custom theme file?
- How can I modify the visual elements like the agent icon or separator line?
- How do I display a structured authorization request prompt to the user?
- What is the correct way to log a step completion with a specific success or failure status?

## Not here
- The core logic for agent execution or task definition is handled elsewhere.
- The definition of specific color codes (like `Color.BOLD`) is in [ai/color.md](/ai/color.md).
- The primary output function (`func.out`) is defined in [ai/functions.md](/ai/functions.md).

## How it works
### Loading Theme Variables
1. `TerminalUI._get_var` checks `os.getenv(env_name)` for the variable.
2. If not found, it checks for `~/.source/colors.bashrc` to find `COLOR_THEME`.
3. If a theme is found, it constructs the path to the specific theme file (`~/.source/themes/{theme}.bashrc`).
4. It reads the theme file line-by-line, searching for `env_name` and extracting the value if found.
5. If all checks fail, it returns the hardcoded `fallback` value.

### Displaying a Header
1. `TerminalUI.header` prints a separator line using `TerminalUI.SECONDARY` and `TerminalUI.DIVIDER`.
2. It prints the main title using `TerminalUI.PRIMARY` and `TerminalUI.ICON_ROCKET`.
3. If a subtitle is provided, it prints it using `TerminalUI.TEXT`.
4. It prints a closing separator line.

### Displaying Agent Status
1. `TerminalUI.status` determines the prefix: `\r\033[K` if `is_updating` is True, otherwise empty.
2. It truncates the `task` string to 80 characters if necessary.
3. It outputs the message using `TerminalUI.ACCENT` for the agent name and `TerminalUI.WARN` for the task description, ensuring `flush=True`.

### Logging a Step
1. `TerminalUI.log_step` checks the `status` string.
2. It selects `TerminalUI.OK` or `TerminalUI.FAIL` based on the status.
3. It selects `TerminalUI.ICON_SUCCESS` or `TerminalUI.ICON_AGENT` based on the status.
4. It prints the result prefixed by the chosen color and icon.

## Changing it
### Changing the Default Color Palette
1. Modify the hardcoded values assigned to `TerminalUI.PRIMARY`, `TerminalUI.SECONDARY`, `TerminalUI.ACCENT`, etc., within `src/ai/agents/terminal_ui.py`.
2. Alternatively, modify the default values provided in the `_get_var` calls (e.g., changing `"\033[38;5;214m"`).

### Changing Theme Loading Paths
1. Modify the hardcoded paths used in `TerminalUI._get_var`: `os.path.expanduser("~/.source/colors.bashrc")` and `os.path.expanduser("~/.source/themes")`.

### Changing Agent Icons/Glyphs
1. Update the environment variable checks for `ICON_AGENT`, `ICON_ROCKET`, `ICON_SUCCESS`, `ICON_ERROR`, or `GLYPH_H_LINE` in `src/ai/agents/terminal_ui.py`.

## Contracts & pitfalls
- The `_get_var` function relies on the specific structure of `~/.source/colors.bashrc` containing `COLOR_THEME=["\'](.+?)["\']`.
- The theme file reading logic assumes that the desired variable is present on a line containing `=` and that the value is quoted (`=["\'](.+?)["\']`).
- The `status` method truncates tasks at 80 characters; longer tasks will be silently cut off.
- The `status` method uses `\r\033[K` for in-place updates, which requires the terminal to support ANSI escape codes correctly.

## Configuration
No configuration.
