## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools** | [ai/modules/tools_notify/tools.py](/ai/modules/tools_notify/tools.py) |

This component provides functionality to display desktop notifications to the user, allowing an autonomous agent to signal completion or require attention when the user is engaged in other tasks. Its primary responsibility is abstracting platform-specific notification mechanisms (like `notify-send` on Linux or `osascript` on macOS) into a unified interface.

This module functions as a specialized utility service within the broader application architecture. It is designed to be called by other agents or controllers, such as those defined in [ai/tools/base.md], to provide asynchronous feedback to the human operator.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `send_notification` | Function | Shows a desktop notification. Accepts `message`, `title` (default 'JARVIS'), and `urgency` ('low', 'normal', 'critical', default 'normal'). Returns a dictionary indicating success/failure and the method used. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `send_notification` function first validates the input message. It then calls `_notify_command` to determine the correct platform-specific command arguments. If a notifier is found, it executes the command using `subprocess.run`. If no notifier is found, it falls back to writing the ASCII bell character (`\a`) to standard output.
- **Side Effects:** Interacts with the operating system by executing external commands (`notify-send`, `osascript`) via `subprocess.run`. It also writes to `sys.__stdout__` as a fallback.
- **Error Handling:** Catches general exceptions during subprocess execution, returning a "FAILED" status with the error. It also checks the return code of the executed process to report failures.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `shutil`, `subprocess`, `sys`, `typing`
- **Internal:** [ai/tools/base.md]
