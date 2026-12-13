import os
import gc
import threading
from typing import Callable, Optional, List, Dict, Any
from ai.config import ProgramConfig, ProgramSetting
from ai import functions
from ai.entities.model_enums import InferenceBackend
from ai.tools.tool_registry import ToolRegistry
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation based on a key.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"core.llms.base_llm.{key}", **kwargs)


class TokenCountInfo:
    """Tracks and calculates real-time token tracking metadata for inference context tracking."""

    def __init__(self) -> None:
        """Initializes token tracking counters to zero."""
        self.prompt_count = 0
        self.max_context_window = 0
        self.max_output_tokens = 0
        self.total_prompt_count = 0
        self.printed_tokens_count = 0

    def get_log_string(self) -> str:
        """
        Calculates context window usage percentages and prints a formatted log metric string.

        Returns:
            str: A formatted string detailing token counts and usage percentage.
        """
        free_tokens = self.max_context_window - self.max_output_tokens
        usage = (
            (
                self.total_prompt_count
                / (free_tokens if free_tokens > 0 else 1)
                * 100
            )
            if self.max_context_window > 0
            else 0
        )
        return (
            _t("status.token_usage_log", prompt_count=self.prompt_count, total_prompt_count=self.total_prompt_count, printed_tokens_count=self.printed_tokens_count, max_context_window=self.max_context_window-self.max_output_tokens, usage=usage)
        )


class ModelParams:
    """Encapsulates execution parameters, generation configurations, and sampler constraints for LLM requests."""

    def __init__(self, **kargs) -> None:
        """
        Initializes model parameters using keyword arguments.

        Args:
            **kargs: Configuration parameters for the LLM generation process.
        """
        self.num_ctx = kargs.get("num_ctx") or BaseModel.CONTEXT_WINDOW_LARGE
        self.max_new_tokens = kargs.get("max_new_tokens", 2048)
        self.max_length = kargs.get("max_length", 4096)
        self.do_sample = kargs.get("do_sample", True)
        self.top_k = kargs.get("top_k", 50)
        self.top_p = kargs.get("top_p", 0.95)
        self.temperature = kargs.get("temperature", 0.5)
        self.quantization_bits = kargs.get("quantization_bits", 0)
        self.enable_thinking = kargs.get("enable_thinking", True)
        self.presence_penalty = kargs.get("presence_penalty", 1.0)
        self.frequency_penalty = kargs.get("frequency_penalty", 1.0)
        self.use_system_prompt = kargs.get("use_system_prompt", True)
        self.format = kargs.get("format", None)

    def to_dict(self) -> Dict[str, Any]:
        """
        Filters out uninitialized parameters and maps configurations to a standard dictionary format.

        Returns:
            Dict[str, Any]: A dictionary containing only initialized parameters.
        """
        return {k: v for k, v in self.__dict__.items() if v is not None}


class BaseModel:
    """
    Abstract base class handling state management, context building, and tool interception logic for inference models.
    """

    # A GenerationSlot when the engine runs one generation at a time (see generation_slot.py).
    generation_slot = None

    CONTEXT_WINDOW_SMALL = 2048
    CONTEXT_WINDOW_MEDIUM = 4096
    CONTEXT_WINDOW_LARGE = 8192
    CONTEXT_WINDOW_XLARGE = 16384
    CONTEXT_WINDOW_HUGE = 32768
    CONTEXT_WINDOW_GIANT = 65536
    CONTEXT_WINDOW_128K = 128748
    CONTEXT_WINDOW_256K = 262144
    CONTEXT_WINDOW_1M = 1048576
    CONTEXT_WINDOW_2M = 2097152

    STREAMING_FINISHED_EVENT = "streaming_finished"
    HIL_TOOLS:list[str]

    def __init__(self, model_name: str, system_prompt: str = "", **kargs) -> None:
        """
        Initializes the base model state.

        Args:
            model_name: The name identifier for the model being loaded.
            system_prompt: The initial system-level instruction prompt.
            **kargs: Additional configuration arguments passed to the model instance.
        """
        self.model_name = model_name
        self.system_prompt = system_prompt
        self.listeners = {}
        self.options = {}
        self.tokenizer = None
        self.override_system_by_user_template = kargs.get(
            "override_system_by_user_template", False
        )

        self.stop_generation_event = threading.Event()
        self._generation_thread = None
        self.inference_device = InferenceBackend.CPU
        self.token_info_count = TokenCountInfo()
        # True when chat(images=...) reaches the model (Gemini, GGUF with a vision projector).
        self.supports_vision = False
        self.tool_registry: Optional[ToolRegistry] = kargs.get("tool_registry")
        self.HIL_TOOLS = ProgramConfig.get_current().get(ProgramSetting.HIL_TOOLS)
        # The chat's tool interception (handle_sentinel). Off for agent calls (their answer is parsed
        # whole: a '____' in it must not cut the stream) and on a Brain Server (inference only).
        self.intercept_tools = True
        
    
    def _load_llm_params(self, **kwargs) -> None:
        """
        Loads and sets token tracking metadata based on current model options.

        Args:
            **kwargs: Arguments potentially containing context window and token limits.
        """
        # A value the backend already set (e.g. GGUF's n_ctx model property) is kept: options only
        # carry n_ctx for some backends, and the 2048 default made the context look tiny.
        info = self.token_info_count
        info.max_context_window = self.options.get("n_ctx") or info.max_context_window or 2048
        info.max_output_tokens = self.options.get("max_new_tokens") or info.max_output_tokens or 2048


    def handle_sentinel(self, content: str, is_intercepting: bool, sentinel_buffer: str):
        """
        Monitors and intercepts streaming chunks matching syntax blocks to extract raw agent tool calls.

        Args:
            content: The current chunk of streamed content.
            is_intercepting: Boolean indicating if the interceptor is currently active.
            sentinel_buffer: The accumulated buffer from previous chunks.

        Returns:
            tuple[Optional[Any], str, bool, bool]: A tuple containing the parsed action (if any), 
            the new sentinel buffer, and flags indicating interception status changes.
        """
        TRIGGER_PREFIXES = ["____", "<|"]
        if not getattr(self, "intercept_tools", True):
            return content, "", False, False
        
        if not is_intercepting:
            if any(p in content for p in TRIGGER_PREFIXES) or \
               any(p in (sentinel_buffer + content) for p in TRIGGER_PREFIXES):
                return None, sentinel_buffer + content, True, False
            
            # Retain a short tail to capture syntax markers split across chunk frames
            new_tail = (sentinel_buffer + content)[-3:]
            return content, new_tail, False, False
        else:
            new_buffer = sentinel_buffer + content
            action = ToolRegistry.parse_manual_tags(new_buffer)
            
            if action:
                return action, "", False, True
            
            return None, new_buffer, True, False

    def init_pytorch_cuda(self) -> None:
        """
        Validates hardware capabilities and switches execution backend if PyTorch CUDA is present.
        Logs the detected or assumed inference device.
        """
        try:
            import torch

            if torch.cuda.is_available():
                self.inference_device = InferenceBackend.GPU_CUDA
                functions.log(_t("status.cuda_available"))
            else:
                functions.log(_t("status.cuda_unavailable"))
        except ImportError:
            functions.log(_t("status.pytorch_not_found"))

    def _prepare_input(self, messages: List[Dict[str, Any]]):
        """
        Converts conversations into raw string formats or explicit tokens using templates or legacy text logic.

        Args:
            messages: A list of message dictionaries representing the conversation history.

        Returns:
            pt.Tensor: The tokenized input tensor ready for model inference.

        Raises:
            ValueError: If the tokenizer has not been defined.
        """
        if not self.tokenizer:
            raise ValueError(_t("error.tokenizer_not_defined"))
        
        if self.system_prompt and not any(m["role"] == "system" for m in messages):
            messages.insert(0, BaseModel.create_message("system", self.system_prompt))

        if (
            hasattr(self.tokenizer, "apply_chat_template")
            and self.tokenizer.apply_chat_template
        ):
            input_string = self.tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            return self.tokenizer(input_string, return_tensors="pt")
        else:
            input_text = ""
            for msg in messages:
                role = msg.get("role", "user").capitalize()
                input_text += f"{role}: {msg.get('content', '')}\n"
            input_text += "Jarvis Ai:"
            return self.tokenizer(input_text, return_tensors="pt")

    def add_event(self, event_name: str, listener: Callable) -> None:
        """
        Registers callback functions to hook into specific model execution lifecycle steps.

        Args:
            event_name: The string identifier for the lifecycle event.
            listener: The callable function to execute when the event is triggered.
        """
        if event_name not in self.listeners:
            self.listeners[event_name] = []
        self.listeners[event_name].append(listener)

    def trigger(self, event_name: str, data: Any = None) -> None:
        """
        Executes all registered listener callbacks tied to a specific system event string.

        Args:
            event_name: The string identifier of the event to trigger.
            data: Optional data payload to pass to the listeners.
        """
        if event_name in self.listeners:
            for listener in self.listeners[event_name]:
                listener(data)

    @staticmethod
    def create_message(role: str, content: str) -> Dict[str, str]:
        """
        Constructs a structured message dictionary mapping role types to text payloads.

        Args:
            role: The role of the message (e.g., 'user', 'system').
            content: The text content of the message.

        Returns:
            Dict[str, str]: A dictionary representing the structured message.
        """
        return {"role": role, "content": content}

    def get_system_info(self) -> str:
        """
        Fetches host environment specs to pass down real-time OS and time data to system prompts.

        Returns:
            str: A formatted string containing current system time and OS information.
        """
        system_info = functions.get_system_info_prompt_concise()
        current_time_str = system_info.get("time", "Unknown Time")
        os_info = system_info.get("os", "Unknown OS")
        return f"System Context: (Time: {current_time_str} | OS: {os_info})"

    def check_system_prompt(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Ensures system metadata context sits atop history arrays, altering roles to fit prompt setups.

        Args:
            messages: The list of conversation messages to be enriched and reordered.

        Returns:
            List[Dict[str, Any]]: The processed and ordered list of messages.
        """
        enriched_info = self.get_system_info()
        final_content = enriched_info
        if self.system_prompt:
            final_content += f"\n{self.system_prompt}"

        filtered = [
            msg
            for msg in messages
            if not (msg["role"] == "system" or msg.get("original_role") == "system")
        ]
        updated = [BaseModel.create_message("system", final_content)] + filtered

        if self.override_system_by_user_template:
            for msg in updated:
                if msg["role"] == "system":
                    msg["role"] = "user"
                    msg["original_role"] = "system"

        return updated

    def clean_cache(self) -> None:
        """
        Flushes residual memory buffers and invokes garbage collection routines to free hardware VRAM.
        """
        if self.is_gpu_available():
            try:
                import torch

                torch.cuda.empty_cache()
            except ImportError:
                pass
        gc.collect()

    def is_gpu_available(self) -> bool:
        """
        Checks if the internal inference state and driver setups permit hardware GPU computing.

        Returns:
            bool: True if GPU acceleration is available and configured, False otherwise.
        """
        if self.inference_device == InferenceBackend.GPU_CUDA:
            try:
                import torch

                return torch.cuda.is_available()
            except ImportError:
                return False
        return False

    def request_shutdown(self) -> None:
        """
        Halts running generation streams, signals execution exit, and cleans local memory allocations.
        """
        self.stop_generation_event.set()
        self.join_generation_thread(120)
        self.clean_cache()

    def join_generation_thread(self, timeout: float = 0.0) -> None:
        """
        Blocks execution until the background streaming generation thread fully unwinds or times out.

        Args:
            timeout: The maximum time in seconds to wait for the thread to finish.
        """
        if self._generation_thread is not None and self._generation_thread.is_alive():
            self._generation_thread.join(timeout=timeout)
        self.stop_generation_event.clear()

    # Image formats every engine and the server API accept as data URLs; others become PNG.
    DATA_URL_IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")

    @staticmethod
    def image_to_data_url(image) -> str:
        """A data URL for an image given as a data URL, a file path or a PIL image."""
        import base64
        import io
        import mimetypes

        if isinstance(image, str) and image.startswith("data:image/"):
            return image
        if isinstance(image, str):
            mime = mimetypes.guess_type(image)[0] or ""
            if mime in BaseModel.DATA_URL_IMAGE_TYPES:
                with open(image, "rb") as f:
                    return f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"
            from PIL import Image
            with Image.open(image) as opened:  # e.g. bmp/tiff: re-encoded below
                image = opened.copy()
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")
        return f"data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}"

    def chat(
        self,
        messages: list,
        images: list = [],
        stream: bool = True,
        options: object = {},
    ):
        """
        Abstract interface endpoint intended to process conversations and deliver textual streams.

        Args:
            messages: The list of messages forming the conversation history.
            images: A list of image data to be included in the prompt.
            stream: If True, returns a stream of responses; otherwise, returns the full response.
            options: A dictionary of generation options.

        Raises:
            NotImplementedError: If the subclass has not implemented this method.
        """
        raise NotImplementedError

    def generate_structured(
        self, messages: list, schema: object, images: list = [], options: object = {}
    ):
        """
        Abstract interface endpoint intended to force generation streams to follow rigid structural JSON parameters.

        Args:
            messages: The list of messages forming the conversation history.
            schema: The JSON schema object that the output must conform to.
            images: A list of image data to be included in the prompt.
            options: A dictionary of generation options.

        Raises:
            NotImplementedError: If the subclass has not implemented this method.
        """
        raise NotImplementedError

    def unload(self) -> None:
        """
        Frees the engine's hardware allocations. Local engines (GGUF, ...) override this;
        API clients hold no model memory, so by default it only stops a running stream.
        """
        self.stop_generation_event.set()
        self.join_generation_thread(5)
        functions.debug(_t("status.unload_message", __name__=type(self).__name__))