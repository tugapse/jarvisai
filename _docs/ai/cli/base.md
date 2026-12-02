## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **base** | [ai/cli/base.py](/ai/cli/base.py) |

This component centralizes the definition and management of common command-line interface (CLI) elements for the application. It provides standardized options, such as message input, model selection, file context loading, and various debugging flags, ensuring consistency across different sub-commands. It also defines a custom help formatter, `JarvisHelpFormatter`, to maintain a consistent aesthetic in the CLI output.

This file serves as a foundational utility layer within the CLI structure. It is responsible for setting up the argument parsing infrastructure, allowing higher-level components like those in [ai/cli/__init__.py](/ai/cli/__init__.md) to build complex command trees. It relies on [ai/color.py](/ai/color.md) for colored text output and defines the global `DEFAULTS` dictionary that subsequent command modules populate.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisHelpFormatter` | Class | Inherits from `argparse.RawDescriptionHelpFormatter` to enforce specific help formatting rules. |
| `title` | Function | Wraps input text with cyan coloring using `Color.CYAN` and `Color.RESET`. |
| `add_common_options` | Function | Adds a standardized group of common CLI arguments (message, model, file context, output flags) to a given `argparse.ArgumentParser`. |
| `common_parent` | Function | Creates and returns a parent `argparse.ArgumentParser` pre-loaded with all common options. |
| `add_command` | Function | Registers a new sub-command parser with the main parser, applying the `JarvisHelpFormatter` and suppressing default values. |
| `add_actions` | Function | Adds nested sub-parsers (actions) to an existing parser, typically used for commands like `ai knowledge build`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component defines a global dictionary, `DEFAULTS`, which acts as a schema for expected arguments across the application. Functions like `add_common_options` programmatically build the argument parser structure using `argparse`, grouping related options logically.
- **Side Effects:** None, other than the standard side effects inherent to `argparse` (parsing command-line arguments).
- **Error Handling:** None explicitly implemented; relies on standard `argparse` behavior for validation and error reporting.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `argparse`
- **Internal:** [ai/color.py](/ai/color.md)
