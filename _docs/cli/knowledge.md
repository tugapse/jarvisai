## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **knowledge** | [cli/knowledge.py](/cli/knowledge.py) |

This component is responsible for building, listing, and managing the project knowledge base used by the AI agents. It orchestrates the process of generating structured knowledge—specifically one component JSON and one Markdown document per source file—based on the contents of the project directory. This knowledge is designed to be automatically loaded by agents when they operate within the managed folder.

It acts as a primary CLI interface for knowledge management, providing commands to initiate the knowledge build process, inspect what sources are registered, and explicitly remove (forget) registered knowledge sources. It integrates the knowledge generation workflow with the broader CLI structure, utilizing configuration and service layers to execute the build logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the `knowledge` command structure with the main command parser, setting up subcommands like `build`, `list`, and `forget`. |
| `add_legacy` | Function | Adds legacy command-line arguments to a parser, allowing backward compatibility with older CLI interfaces. |
| `registry_command` | Function | Handles the `ai knowledge list` and `ai knowledge forget` commands, interacting with the `KnowledgeRegistry` to display or remove registered knowledge sources for the current directory. |
| `build` | Function | Handles the `ai knowledge build` command, executing the knowledge generation process by calling the service layer with specified build parameters. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component defines command structures using `add_command` and `add_actions`. The `registry_command` retrieves and displays registered sources from `KnowledgeRegistry`, while `build` constructs a `build_config` via `service.build_config` and then executes the build via `service.build`, providing progress updates along the way.
- **Side Effects:** Reads/writes to the filesystem (implicitly via knowledge building and path resolution), interacts with the external LLM via `prog.llm`, and prints output to stdout/stderr.
- **Error Handling:** Catches general exceptions during the knowledge build process, exiting with an error code if failure occurs. The `registry_command` explicitly checks for the existence of registered sources before attempting to display them.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `time`.
- **Internal:** [ai.cli.base](/ai/cli/base.py), [ai.functions](/ai/functions.py), [ai.color](/ai/color.py), [ai.modules.knowledge.registry](/ai/modules/knowledge/registry.py), [ai.modules.knowledge.builder](/ai/modules/knowledge/builder.py).