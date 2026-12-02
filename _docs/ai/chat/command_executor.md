## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| CommandExecutor | /ai/chat/command_executor.py |

This module provides the foundational classes for executing system commands, offering both abstract and asynchronous execution patterns. Its primary responsibility is to encapsulate the command string, manage the execution lifecycle, and notify external components upon completion via a callback mechanism.

This component serves as a core service layer within the application architecture. `CommandExecutor` defines the abstract interface for command execution, while `AsyncExecutor` provides a concrete implementation that leverages Python's `threading` module to run commands concurrently. It interacts with the application flow by invoking the `finished_callback` upon completion.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ExecutorResult` | Class | Represents the outcome of a command execution, holding the result data and any associated error. |
| `CommandExecutor` | Class | Base class defining the contract for command execution, including methods like `run()` and `output_requested()`. |
| `AsyncExecutor` | Class | Subclass of `CommandExecutor` that executes commands in a separate thread, providing asynchronous behavior. |
| `AsyncExecutor.run()` | Method | Executes the command, optionally starting the thread automatically and allowing for blocking waits. |
| `AsyncExecutor.terminate()` | Method | Stops the associated thread object. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `CommandExecutor` defines the structure, requiring subclasses to implement `run()` and `output_requested()`. `AsyncExecutor` overrides `run()` to instantiate and manage a `threading.Thread`. The internal `_run_thread` method simulates command execution by constructing a success message and then calls `_trigger_callback` to pass the result to the registered callback.
- **Side Effects:** The `AsyncExecutor` class spawns a new thread (`threading.Thread`) to execute the command logic, which constitutes a side effect.
- **Error Handling:** `AsyncExecutor._run_thread` uses a `try...except Exception as e` block to catch any execution errors and ensures that the `_trigger_callback` is called with the error object if an exception occurs.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`
- **Internal:** None
