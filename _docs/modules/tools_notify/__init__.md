## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_notify** | [modules/tools_notify/__init__.py](/modules/tools_notify/__init__.py) |

This component provides the interface for desktop notification functionality within the agent system. Its primary responsibility is to expose a collection of notification tools that allow the agent to signal external events, such as task completion, to the user interface.

This module acts as a service provider, aggregating specific notification tools into a cohesive module definition. It integrates with the core module structure defined in [ai.modules.base_module](/ai/modules/base_module.md) to register itself as a functional toolset available to the agent execution environment.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Constructs and returns a fully configured `ToolModule` instance for the notification tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes by importing the `send_notification` function from its local tools submodule. It then constructs a `ToolModule` instance, passing the list of available tools (`TOOLS`) and defining metadata such as the category ("notify") and a descriptive summary.
- **Side Effects:** None directly within this file; the side effects are encapsulated within the imported `send_notification` tool.
- **Error Handling:** None explicitly implemented in this file.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_NOTIFY_ENABLED` — Controls whether the notification toolset is active; defaults to enabled if not set to `false` in `config.json`.

**Module Dependencies:**
- **Standard/External:** None
- **Internal:** [ai.modules.base_module](/ai/modules/base_module.md)