## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **cli/base.py** | [cli/base.py](/cli/base.py) |

This component establishes the foundational structure for the command-line interface (CLI) of the application. It defines shared configuration defaults, common command-line options, and utility classes necessary for parsing arguments across various sub-commands (like chat, one-shot, and agent execution). Its primary responsibility is to centralize argument parsing logic to ensure consistency across the entire CLI experience.

It functions as a core utility layer within the application's CLI architecture. It provides the necessary scaffolding—such as `JarvisHelpFormatter` and `add_common_options`—that other CLI entry points rely upon to correctly interpret user input and populate the global `DEFAULTS` dictionary before execution proceeds to command-specific logic, such as that found in [ai/cli/agent.md](/ai/cli/agent.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisHelpFormatter` | Class | Inherits from `argparse.RawDescriptionHelpFormatter`. Customizes help output by setting specific width and position constraints. |
| `title` | Function | Takes a string and wraps it with cyan color formatting using `ai.color.Color`. |
| `add_common_options` | Function | Registers a predefined set of shared command-line arguments (like `--msg`, `--model`, `--file`) onto a given `argparse.ArgumentParser` instance. |
| `common_parent` | Function | Creates and configures a parent `argparse.ArgumentParser` that includes all common options, designed to be used by sub-commands. |
| `add_command` | Function | Registers a new sub-command parser onto a main parser, applying the `JarvisHelpFormatter` and suppressing default values. |
| `add_actions` | Function | Registers nested sub-parsers (actions) onto a parser, typically used for commands that require a specific action keyword (e.g., `knowledge build`). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component defines a global dictionary, `DEFAULTS`, which acts as the canonical source for configuration values after argument parsing. Functions like `add_common_options` systematically build the argument structure using `argparse` groups to logically separate options (e.g., "MESSAGE & MODEL", "FILES & CONTEXT").
- **Side Effects:** The code itself does not perform I/O or network operations. It configures the `argparse` object, which is responsible for reading command-line arguments from the operating system environment.
- **Error Handling:** No explicit exception handling is present; it relies on the underlying `argparse` library for standard parsing errors.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `argparse`
- **Internal:** [ai.color](/ai/color.md)