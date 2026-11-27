## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **approval_scope** | [agents/approval_scope.py](/agents/approval_scope.py) |

This component defines the logic for determining the scope of permissions granted by an "always" approval in an agent session. It translates high-level permission grants into concrete, savable rules that govern future tool usage. The system distinguishes between shell commands, file operations, and specific tools that require constant prompting, applying different scoping rules for each type.

This module acts as a core policy enforcement and rule generation service within the agent framework. It interfaces with tool execution contexts, using functions like `rule_for` to generate scope strings and `is_allowed` to validate subsequent actions against a set of established rules. It relies on standard library modules like `os` and `re` to parse paths and command structures.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `_path(params: Dict[str, Any]) -> Optional[str]` | Function | Normalizes and resolves a path provided in parameters, handling special root markers. |
| `command_prefix(command: Any) -> Optional[str]` | Function | Extracts a canonical prefix from a command string (e.g., "git status" from "git status -s"), returning None if shell operators are present. |
| `rule_for(tool: str, params: Dict[str, Any], never_remember: Iterable[str] = ()) -> Optional[str]` | Function | Generates the specific scope rule string for a given tool call, based on command or directory context. |
| `is_allowed(tool: str, params: Dict[str, Any], rules: Iterable[str]) -> bool` | Function | Checks if a specific tool call is permitted based on the provided set of stored rules. |
| `describe(rule: Optional[str]) -> str` | Function | Converts a stored scope rule string into a human-readable description of what the rule covers. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component uses regular expressions (`_SHELL_OPERATORS`, `_SUBCOMMAND`) to parse command strings and identify executable prefixes. Path resolution (`_path`) normalizes inputs using `os.path.abspath` and `os.path.normpath`. Rule generation (`rule_for`) maps tool types (`SHELL_TOOLS`, `FILE_TOOLS`) to specific rule formats (`tool|cmd:prefix` or `tool|dir:path`). Validation (`is_allowed`) checks for exact or prefix matches against the stored rules.
- **Side Effects:** The code interacts with the filesystem implicitly via `os.path.normpath` and `os.path.abspath` when resolving file paths, but it does not perform external I/O operations (reading/writing files) itself.
- **Error Handling:** `command_prefix` includes a `try...except ValueError` block to gracefully handle malformed command strings returned by `shlex.split`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `shlex`, `typing`
- **Internal:** None