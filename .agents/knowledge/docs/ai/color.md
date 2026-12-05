# Color (`src/ai/color.py`)

This file defines constants for ANSI escape codes to control terminal text coloring and styling, and provides utility functions to apply these codes to strings.

## Look here to
- How do I apply multiple colors and effects to a string?
- Where are the constants for bold, underline, and specific foreground/background colors?
- What is the difference between `Color.PURPLE` and `Color.NORMAL_MAGENTA`?
- Which function should I use to print formatted text directly to stdout?

## Not here
- Logic for how colors are interpreted by the terminal: Handled by the terminal emulator itself.
- Configuration for color schemes: No configuration is read by this module.

## How it works
### Formatting a string with colors
1. The `format_text` function accepts the target `text` and a variable number of color/effect constants (`*colors_and_effects`).
2. It concatenates all provided `colors_and_effects` into `applied_codes`.
3. It returns a new string by prepending `applied_codes` and appending `Color.RESET` to the `text`.

### Printing formatted text directly
1. The `pformat_text` function accepts the `text`, color/effect constants, and optional keyword arguments (`**kargs`).
2. It concatenates the styles into `applied_codes`.
3. It calls the built-in `print` function, passing the formatted string and any provided `**kargs`.

## Changing it
### Adding a new ANSI color constant
1. Define a new constant at the class level, ensuring it uses the correct ANSI escape sequence (e.g., `NEW_COLOR = '\033[XXXm'`).
2. Decide if it should be a foreground, background, or effect constant.
3. If it's a new color, ensure it is documented relative to existing color groups (e.g., standard vs. bright).

### Modifying text formatting logic
1. If you need to change how multiple codes are combined, modify the string concatenation within `format_text` or `pformat_text`.
2. If you need to change the final output behavior, modify the `print` call within `pformat_text` to pass different `**kargs`.

## Contracts & pitfalls
- All color constants must be terminated by `Color.RESET` when used in `format_text` to prevent subsequent terminal output from being colored.
- `pformat_text` relies on the caller providing correct `**kargs` if they want to direct output away from the default stdout.
- Some effects like `BLINK` and `STRIKETHROUGH` may not function correctly across all terminal environments.

## Configuration
No configuration.
