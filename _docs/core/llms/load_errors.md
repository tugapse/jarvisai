## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GpuMemoryError | /core/llms/load_errors.py |

This component defines custom exception classes specifically designed to signal failures encountered during the loading process of local machine learning models. Its primary responsibility is to encapsulate detailed diagnostic information related to these loading failures, ensuring that the calling code receives actionable context rather than a generic runtime error.

This module serves as a dedicated error handling layer within the core LLM loading service. By defining specific exceptions like `GpuMemoryError`, it allows higher-level components, such as the model loading service, to differentiate between various failure modes when interacting with the underlying engine, potentially triggering specific recovery or logging paths defined in services like [LLM Service](/ai/core/llms/llm_service.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| GpuMemoryError | Class | Raised when the model fails to fit within the available GPU memory. Stores diagnostic details including the model path, requested layer offload, and engine logs. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `GpuMemoryError` class inherits from `RuntimeError` and implements an `__init__` method to capture and store specific attributes (`model_path`, `n_gpu_layers`, `log_tail`) alongside the standard exception message.
- **Side Effects:** None.
- **Error Handling:** Defines a specific exception (`GpuMemoryError`) to be raised when GPU memory allocation fails during model loading.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** None