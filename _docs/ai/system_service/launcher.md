## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **launcher** | [ai/system_service/launcher.py](/ai/system_service/launcher.py) |

This component is responsible for determining the correct execution command and environment setup required to launch the AI service. It encapsulates the logic for distinguishing between frozen and standard Python environments, handling platform-specific executable paths (like using `pythonw.exe` on Windows for windowless operation), and constructing the final command list.

It acts as a critical bootstrapping utility within the application architecture. It interfaces with the core application logic by pointing to the main entry point, [ai/main.py](/ai/main.md), and prepares the necessary `Launch` object, which dictates how the service should run, potentially inheriting environment variables defined in [ai/system_service/launcher.py](/ai/system_service/launcher.md) itself.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Launch` | Class | Data structure holding the executable, arguments, working directory, root path, and environment dictionary for a service launch. |
| `main_script()` | Function | Returns the absolute path to the `main.py` file associated with the current installation. |
| `is_frozen()` | Function | Checks if the current Python interpreter is running in a frozen executable state. |
| `interpreter()` | Function | Determines the correct Python executable path, adjusting for windowless execution on Windows if not frozen. |
| `base_command()` | Function | Constructs the fundamental command list required to start the JARVIS process, incorporating the interpreter and main script path. |
| `service_launch()` | Function | Generates a `Launch` object based on service run parameters, including environment variable filtering and root path resolution. |
| `server_command()` | Function | Constructs the specific command list used to start the standalone AI server instance. |
| `missing_env_vars()` | Function | Filters and returns a list of credential environment variables that are present in the current shell environment but are not automatically inherited by the service. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system determines the launch command by first checking if the interpreter is frozen. If not frozen, it uses `interpreter()` to find the correct Python executable. `base_command()` then combines this executable with the path to `main_script()`. `service_launch()` further refines this by reading `AI_ASSISTANT_DIRECTORY` from the environment or arguments and filtering environment variables based on `ENV_PASSTHROUGH`.
- **Side Effects:** The code reads from `os.environ` to determine environment variables and uses `pathlib.Path` operations which involve filesystem interaction (resolving paths).
- **Error Handling:** No explicit exception handling is shown; the functions rely on standard Python behavior for path resolution and environment access.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_ASSISTANT_DIRECTORY` — Used as a fallback root directory if not explicitly provided during service launch.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `dataclasses`, `pathlib`, `typing`.
- **Internal:** [ai/main.py](/ai/main.md)
