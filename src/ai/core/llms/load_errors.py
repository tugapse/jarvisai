"""Errors raised while loading a local model, kept free of engine imports."""

from typing import Optional


class GpuMemoryError(RuntimeError):
    """
    Raised when the model fails to load because it exceeds the available GPU memory.

    This exception encapsulates details about the failed loading attempt,
    including the model path, the requested GPU layer offload, and diagnostic logs.

    Attributes:
        model_path: The path to the model file that could not be loaded.
        n_gpu_layers: The number of layers requested to be offloaded to the GPU (-1 means all layers).
        log_tail: The final lines of the engine's log output for debugging purposes.
    """

    def __init__(self, message: str, model_path: str = "", n_gpu_layers: Optional[int] = None, log_tail: str = ""):
        super().__init__(message)
        self.model_path = model_path
        self.n_gpu_layers = n_gpu_layers
        self.log_tail = log_tail