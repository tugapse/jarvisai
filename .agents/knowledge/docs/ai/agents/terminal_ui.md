# TerminalUI (`src/ai/agents/terminal_ui.py`)

This file manages all high-fidelity terminal output, handling theme loading from environment variables or specific configuration files, and providing standardized methods for displaying headers, status updates, and logging.

## Look here to
- How do I change the default color scheme used in the terminal UI?
- Where is the logic to load theme variables from `~/.source/colors.bashrc`?
- How can I modify the visual representation of an agent's current task status?
- What controls the default icons used in the terminal output?
- How do I display a specific authorization request prompt to the user?

## Not here
- The core logic for agent execution or task definition is handled elsewhere.
- The definition of specific color codes (e.g., `Color.BOLD`) is in [ai/color.md](/ai/color.md).
- The underlying output mechanism (`func.out`) is defined in [ai/functions.md](/ai/functions.md).

## How it works
### Loading Theme Variables
1. `TerminalUI._get_var` first checks `os.getenv(env_name)` for the variable.
2. If not found in the environment, it checks for `~/.source/colors.bashrc`.
3. If the config file exists, it parses it for `COLOR_THEME` to find the theme name.
4. It constructs the path to the theme file (`~/.source/themes/{theme_name}.bashrc`).
5. If the theme file exists, it iterates through lines, searching for `env_name` and extracting the value if it matches the pattern `="value"`.
6. If all checks fail, it returns the hardcoded `fallback` value.

### Displaying a Header
1. `TerminalUI.header` calls `func.out` to print the secondary divider line using `TerminalUI.SECONDARY`.
2. It prints the primary title using `TerminalUI.PRIMARY` and `TerminalUI.ICON_ROCKET`.
3. If a subtitle is provided, it prints it using `TerminalUI.TEXT`.
4. It prints the secondary divider line again.

### Displaying Agent Status
1. `TerminalUI.status` determines the prefix: `\r\033[K` if `is_updating` is True, otherwise empty.
2. It truncates the `task` string to 80 characters if necessary.
3. It calls `func.out` with the constructed message, ensuring `flush=True` for immediate display.

### Logging a Step
1. `TerminalUI.log_step` selects `TerminalUI.OK` or `TerminalUI.FAIL` based on the `status` string.
2. It selects `TerminalUI.ICON_SUCCESS` or `TerminalUI.ICON_AGENT` based on the `status` string.
3. It calls `func.out` to print the formatted step name.

## Changing it
### Changing the Default Color Scheme
1. Modify the hardcoded fallback values within `TerminalUI._get_var` calls (e.g., changing `"\033[38;5;214m"` for `PRIMARY`).
2. Alternatively, update the environment variables (`THEME_PRIMARY`, etc.) or the theme files located in `~/.source/themes/`.

### Customizing Agent Status Display
1. Modify the `TerminalUI.status` method to change how `prefix` is calculated or how the message is constructed.
2. If changing the visual appearance, ensure the new color codes are compatible with the defined `TerminalUI` constants.

## Contracts & pitfalls
- The `_get_var` method relies on specific file paths: `~/.source/colors.bashrc` and `~/.source/themes/`.
- The theme parsing regex `r'COLOR_THEME=["\'](.+?)["\']'` must match the expected format in `colors.bashrc`.
- The `status` method relies on `func.out` being called with `flush=True` for correct in-place updates.
- The `RESET` constant (`\033[0m`) must be used consistently after applying any color to prevent color bleed.

## Configuration
No configuration.
