## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GpuMemoryError | [ai/core/llms/load_errors.py](/ai/core/llms/load_errors.py) |

This component defines custom exception classes specifically designed to handle errors encountered during the loading process of local machine learning models. Its primary responsibility is to encapsulate detailed failure states, such as memory constraints, allowing calling code to differentiate between various loading failures.

This module serves as a foundational error definition layer within the application's model loading pipeline. It provides specialized exceptions that can be raised by model loading routines, which are then caught by higher-level services, such as those found in [ai/core/llms/load_errors.md](/ai/core/llms/load_errors.md) or related components.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `GpuMemoryError` | Class | Represents failure when a model cannot fit into available GPU memory. Stores diagnostic information including the model path, requested layer offload, and engine log tail. |

## 3. Implementation Details & Side Effects
- **Core Logic:** Defines a custom exception inheriting from `RuntimeError`. The `__init__` method captures specific diagnostic attributes (`model_path`, `n_gpu_layers`, `log_tail`) alongside the standard error message.
- **Side Effects:** None.
- **Error Handling:** This class *is* an error handler, defining the structure for exceptions that will be raised by other parts of the system.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** None
