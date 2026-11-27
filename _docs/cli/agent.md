## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **agent** | [cli/agent.py](/cli/agent.py) |

This component defines the command-line interface (CLI) entry point for interacting with the AI agent pipeline. Its primary responsibility is to parse various command-line arguments—such as interactive mode, one-shot tasks, session resumption, and pipeline selection—and configure the agent's execution context accordingly. It serves as the primary dispatcher for user interaction with the agent system.

Architecturally, this file acts as a high-level controller within the CLI layer. It utilizes functions from [ai.cli.base](/ai/cli/base.md) to register the main command, setting up the argument parsing structure. It manages the configuration defaults (`DEFAULTS`) and maps legacy flags to modern CLI syntax, ensuring backward compatibility with the application's user interface layer.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `_add_options` | Function | Configures argument groups for the agent parser, handling options like `--resume`, `--pipeline`, and `--knowledge`. |
| `register` | Function | Registers the main "agent" command with the provided subparsers, setting up the command structure and default values. |
| `add_legacy` | Function | Adds deprecated command-line arguments to a parser, primarily for backward compatibility. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component relies on `add_command` from [ai.cli.base](/ai/cli/base.md) to define the command structure. The `register` function sets the default `agent=True` flag. The `_add_options` function dynamically adds specific arguments to the parser group, using a helper lambda (`h`) to conditionally suppress help text for hidden flags.
- **Side Effects:** The code interacts with the command-line argument parsing mechanism, which involves reading input from the environment/CLI arguments.
- **Error Handling:** No explicit exception handling is present in the provided scope; argument parsing errors are delegated to the underlying CLI framework.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [ai.cli.base](/ai/cli/base.md)