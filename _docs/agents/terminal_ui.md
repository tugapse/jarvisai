## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| TerminalUI | [agents/terminal_ui.py](/agents/terminal_ui.py) |

This component is responsible for managing all high-fidelity formatting and presentation logic within the terminal interface. Its primary responsibility is to abstract terminal styling, allowing other parts of the application to display information—such as headers, status updates, and authorization prompts—using consistent, theme-driven visual cues.

It acts as a dedicated UI utility layer, sitting between the core logic components and the standard output stream. It relies on environment variables and configuration files to dynamically load theme variables, ensuring the application adapts its appearance based on the user's setup, while also providing specific methods for logging and user interaction prompts.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TerminalUI.header(title: str, subtitle: str = "")` | Method | Displays a formatted header section, including a divider line and the primary/secondary colors. |
| `TerminalUI.status(agent_name: str, task: str, is_updating: bool = True)` | Method | Displays the current working status of an agent, supporting in-place updates via carriage return. |
| `TerminalUI.auth_request(tool_name: str, target: str, command: str = "")` | Method | Prints a structured, boxed prompt requesting user authorization for a specific tool and target. |
| `TerminalUI.message(agent_name: str, text: str, color: str = Color.GREEN)` | Method | Prints a general message from an agent, applying a specified color code. |
| `TerminalUI.log_step(step_name: str, status: str = "SUCCESS")` | Method | Logs the completion of a specific task step, colored based on the provided success status. |
| `TerminalUI.agent_step(status: str = "SUCCESS")` | Method | Logs a general activity step performed by an agent. |
| `TerminalUI.clear_line()` | Method | Clears the current line in the terminal output using ANSI escape codes. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `_get_var` static method implements a multi-stage configuration resolution: first checking the system environment (`os.getenv`), then searching a specific configuration file (`~/.source/colors.bashrc`) for a theme name, and finally reading the corresponding theme file to find the required variable. Theme colors and glyphs are initialized by calling this method for various constants.
- **Side Effects:** The code heavily interacts with the filesystem (reading `~/.source/colors.bashrc` and theme files) and the standard output stream via `func.out()`.
- **Error Handling:** The `_get_var` method uses a hardcoded fallback value if environment variables or theme file parsing fails, ensuring that the application always initializes with a defined color/value.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `THEME_PRIMARY` — Determines the primary color used in the UI, defaulting to a specific ANSI color code.
- `THEME_SECONDARY` — Determines the secondary color used in the UI, defaulting to a specific ANSI color code.
- `THEME_ACCENT` — Determines the accent color used in the UI, defaulting to a specific ANSI color code.
- `THEME_TEXT` — Determines the default text color used in the UI, defaulting to a specific ANSI color code.
- `THEME_OK` — Determines the color used for successful step logging, defaulting to a specific ANSI color code.
- `THEME_WARN` — Determines the color used for warning status messages, defaulting to a specific ANSI color code.
- `THEME_FAIL` — Determines the color used for failure status logging, defaulting to a specific ANSI color code.
- `ICON_PROMPT` — Allows setting a custom icon for the agent prompt via the environment.
- `ICON_SECTION` — Allows setting a custom icon for section headers via the environment.
- `ICON_SUCCESS` — Allows setting a custom icon for successful logs via the environment.
- `ICON_ERROR` — Allows setting a custom icon for error logs via the environment.
- `GLYPH_H_LINE` — Allows setting a custom character used to construct the UI divider line.

**Module Dependencies:**
- **Standard/External:** `os`, `re`
- **Internal:** [ai.functions](/ai/functions.py), [ai.color](/ai/color.py)