## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_notify** | [modules/tools_notify/tools.py](/modules/tools_notify/tools.py) |

This component provides a standardized mechanism for displaying desktop notifications to the user when an automated process, such as an agent task, completes or requires attention. It abstracts the platform-specific details required to trigger these alerts, ensuring a consistent interface for calling notifications regardless of the operating system.

It functions as a utility service layer within the application architecture. It is intended to be called by higher-level components, such as the core agent logic, to provide asynchronous feedback to the user, rather than being a primary data handler or controller.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `send_notification` | Function | Shows a desktop notification. Accepts `message`, `title`, and `urgency`. Returns a dictionary indicating success/failure and the method used. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `send_notification` function first validates the input message. It then calls `_notify_command` to determine the correct system command based on `sys.platform`. If a platform-specific notifier is found, it executes the command using `subprocess.run`. If no notifier is available, it falls back to writing the ASCII bell character (`\a`) to standard output.
- **Side Effects:** Spawns external processes (`notify-send` on Linux, `osascript` on macOS) and writes to standard output (terminal bell fallback).
- **Error Handling:** Catches general exceptions during subprocess execution and checks the return code of the spawned process to report specific failures.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `shutil`, `subprocess`, `sys`, `typing`
- **Internal:** [ai.tools.base.tool](/ai/tools/base.md)