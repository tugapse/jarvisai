## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| TerminalUI | [/ai/agents/terminal_ui.py](/ai/agents/terminal_ui.py) |

This component is responsible for managing all high-fidelity terminal output and presentation within the application. Its primary responsibility is to abstract the complexities of terminal formatting, including color coding, layout structuring (headers, dividers), and dynamic status updates, ensuring a consistent and professional user experience.

It functions as a presentation layer utility, sitting above the core logic components. It relies on configuration values derived from the operating system environment or specific theme files, which are loaded via its internal methods, and it interfaces with [ai/functions.md](/ai/functions.md) for actual output streaming and [ai/color.md](/ai/color.md) for color definitions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TerminalUI.header` | Static Method | Displays a formatted header section, accepting a main title and an optional subtitle. |
| `TerminalUI.status` | Static Method | Displays the current working status of an agent, supporting in-place updates via carriage return. |
| `TerminalUI.auth_request` | Static Method | Prints a structured, boxed prompt requesting user authorization for a specific tool and target. |
| `TerminalUI.message` | Static Method | Prints a general message from an agent, allowing specification of a color from [ai/color.md](/ai/color.md). |
| `TerminalUI.log_step` | Static Method | Logs the completion of a specific process step, indicating success or failure via color and icon. |
| `TerminalUI.agent_step` | Static Method | Logs a general activity step performed by an agent. |
| `TerminalUI.clear_line` | Static Method | Clears the current line in the terminal output buffer. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class uses static methods to encapsulate UI rendering logic. A private static method, `_get_var`, handles theme resolution by first checking environment variables (`os.getenv`), then searching a specific configuration file (`~/.source/colors.bashrc`) for a theme name, and finally reading the corresponding theme file to extract the required variable.
- **Side Effects:** The code explicitly interacts with the filesystem (reading `~/.source/colors.bashrc` and theme files) and reads environment variables (`os.getenv`). It also writes directly to standard output via `func.out`.
- **Error Handling:** The theme loading mechanism includes fallbacks: if environment variables are missing, it checks the configuration file; if the configuration file is missing, it falls back to hardcoded default color/glyph values.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `THEME_PRIMARY` — Used to define the primary color for UI elements. Defaults to a specific ANSI color code.
- `THEME_SECONDARY` — Used to define the secondary color for UI elements. Defaults to a specific ANSI color code.
- `THEME_ACCENT` — Used to define the accent color for UI elements. Defaults to a specific ANSI color code.
- `THEME_TEXT` — Used to define the standard text color. Defaults to a specific ANSI color code.
- `THEME_OK` — Used to define the success color. Defaults to a specific ANSI color code.
- `THEME_WARN` — Used to define the warning color. Defaults to a specific ANSI color code.
- `THEME_FAIL` — Used to define the failure color. Defaults to a specific ANSI color code.
- `ICON_PROMPT` — Used to define a custom icon for the agent prompt. Defaults to an empty string.
- `ICON_SECTION` — Used to define a custom icon for section headers. Defaults to an empty string.
- `ICON_SUCCESS` — Used to define a custom icon for successful steps. Defaults to an empty string.
- `ICON_ERROR` — Used to define a custom icon for error steps. Defaults to an empty string.
- `GLYPH_H_LINE` — Used to define the character used for drawing horizontal dividers. Defaults to an empty string.

**Module Dependencies:**
- **Standard/External:** `os`, `re`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/color.md](/ai/color.md)
