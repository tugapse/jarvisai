## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ai.cli** | [/ai/cli/__init__.py](/ai/cli/__init__.py) |

This component serves as the central entry point and command-line interface (CLI) dispatcher for the JARVIS application. Its primary responsibility is to parse command-line arguments, build the argument parser structure, and manage the execution flow by routing commands to the appropriate sub-modules. It orchestrates the loading of default settings and handles the execution of pre-model and post-model maintenance hooks.

Architecturally, this module acts as the top-level controller for the CLI experience. It aggregates command definitions from various functional modules—such as [ai/cli/agent.py](/ai/cli/agent.md), [ai/cli/knowledge.py](/ai/cli/knowledge.md), and [ai/cli/server.py](/ai/cli/server.md)—into a unified structure. It relies on [ai/cli/base.py](/ai/cli/base.md) for core definitions and [ai/color.py](/ai/color.md) for presentation formatting.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `all_defaults()` | Function | Aggregates and returns a dictionary containing all default arguments defined across all registered command modules. |
| `legacy_flags()` | Function | Aggregates and returns a dictionary containing all legacy top-level flags defined across all registered command modules. |
| `build_parser(version: str = "", description: str = "")` | Function | Constructs and returns the main `argparse.ArgumentParser` instance, configured with custom formatting and command groups. |
| `_legacy_used(argv: Sequence[str], command: Optional[str])` | Function | Determines which legacy top-level flags were present in the provided argument list before the specified command. |
| `warn_legacy(used: List[str], stream=None)` | Function | Prints a warning message to the specified stream if any legacy flags were detected in the command line arguments. |
| `parse_args(argv: Optional[Sequence[str]] = None, version: str = "", description: str = "", warn: bool = True)` | Function | Parses the command line arguments (either from `sys.argv` or a provided list) using the built parser, applies global defaults, and issues legacy warnings if configured. |
| `run_maintenance(prog, args, directory_manager)` | Function | Iterates through all registered modules and executes any defined `MAINTENANCE` handlers that run before the model is loaded. |
| `run_after_model(prog, args, directory_manager)` | Function | Iterates through all registered modules and executes any defined `AFTER_MODEL` handlers that run after the model has been successfully loaded. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component initializes the main argument parser using `JarvisHelpFormatter` from [ai/cli/base.py](/ai/cli/base.md). It iterates through `COMMAND_MODULES` to register sub-commands using `module.register()`. It then processes arguments, merging global defaults (`all_defaults()`) into the parsed namespace. Execution flow is managed via `run_maintenance` and `run_after_model` hooks, which iterate over module-specific handlers.
- **Side Effects:** Interacts with `sys.argv` for argument parsing. Writes output to `sys.stderr` when issuing legacy flag warnings via `warn_legacy`.
- **Error Handling:** The `_legacy_used` function uses a `try...except ValueError` block to safely locate the command token within the argument list.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `argparse`, `copy`, `sys`, `typing`
- **Internal:** [ai/cli/agent.py](/ai/cli/agent.md), [ai/cli/sessions.py](/ai/cli/sessions.md), [ai/cli/knowledge.py](/ai/cli/knowledge.md), [ai/cli/models.py](/ai/cli/models.md), [ai/cli/tools.py](/ai/cli/tools.md), [ai/cli/mcp.py](/ai/cli/mcp.md), [ai/cli/server.py](/ai/cli/server.md), [ai/cli/service.py](/ai/cli/service.md), [ai/cli/setup.py](/ai/cli/setup.md), [ai/cli/base.py](/ai/cli/base.md), [ai/color.py](/ai/color.md)
