import os
import sys
import threading
import queue
import gc
import ctypes
import collections
from typing import List, Dict, Any, NoReturn, Optional
from huggingface_hub import hf_hub_download
from llama_cpp import Llama, llama_log_set

import ai.functions as func
from ai.core.llms import gguf_probe
from ai.core.llms.generation_slot import GenerationSlot
from ai.core.llms.base_llm import BaseModel, ModelParams
from ai.core.llms.load_errors import GpuMemoryError
from ai.color import Color
from ai.tools.tool_registry import ToolRegistry
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key string.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"core.llms.gguf_model.{key}", **kwargs)


# llama.cpp logs go to a small ring buffer instead of the terminal: silent by default, but a
# failed load can still tell why (e.g. "cudaMalloc failed: out of memory").
_engine_log = collections.deque(maxlen=200)

def _null_log_callback(level, message, user_data):
    """
    Callback function for llama.cpp logging. Captures log lines into the internal ring buffer
    instead of printing them to stdout/stderr.

    Args:
        level: The log level (integer).
        message: The log message (bytes).
        user_data: User data associated with the log.
    """
    try:
        _engine_log.append(message.decode("utf-8", "replace") if message else "")
    except Exception:
        pass

_GPU_OOM_MARKERS = ("out of memory", "unable to allocate cuda", "failed to allocate cuda",
                    "unable to allocate vulkan", "erroroutofdevicememory", "failed to allocate rocm",
                    "unable to allocate metal")

def _gpu_oom_in(log_text: str) -> bool:
    """
    Checks if the provided log text contains markers indicating a GPU memory allocation failure.

    Args:
        log_text: The text content of the engine log.

    Returns:
        True if a GPU OOM marker is found, False otherwise.
    """
    text = log_text.lower()
    return any(marker in text for marker in _GPU_OOM_MARKERS)

_log_callback_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p)
_callback_ref = _log_callback_type(_null_log_callback)
llama_log_set(_callback_ref, ctypes.c_void_p())

class GGUFImageLLM(BaseModel):
    """
    JARVIS GGUF Engine - Inference only. Protocol injection handled externally by Orchestrator.

    This class implements the LLM interface using the llama-cpp bindings for GGUF models.
    It handles model loading, tokenization, streaming inference, and resource management.
    """
    # One load at a time in this process: _probe_gpu_fit reads the free GPU memory for this load.
    # Generations do not take it, so a model loads while another one generates.
    _load_lock = threading.Lock()
    _instance_guard = threading.Lock()  # creates each instance's lock and slot once

    @property
    def _mem_lock(self) -> threading.Lock:
        """
        Guards this instance's llama context (generation, tokenize, unload). One per model: the
        Brain Server keeps several models loaded and each generates on its own.

        Returns:
            The instance-specific memory lock.
        """
        lock = self.__dict__.get("_mem_lock_instance")
        if lock is None:
            with GGUFImageLLM._instance_guard:
                lock = self.__dict__.setdefault("_mem_lock_instance", threading.Lock())
        return lock

    @property
    def generation_slot(self) -> GenerationSlot:
        """
        The generations waiting for this model's lock and the one holding it (shown by the Brain Server).

        Returns:
            The instance-specific generation slot object.
        """
        slot = self.__dict__.get("_generation_slot_instance")
        if slot is None:
            with GGUFImageLLM._instance_guard:
                slot = self.__dict__.setdefault("_generation_slot_instance", GenerationSlot())
        return slot
    # Free GPU memory a load must leave: llama.cpp still allocates scratch memory while it generates
    # (it grows with the prompt), and a failed allocation then aborts the process. Measured: a 47k
    # token prompt on gemma4 E4B needed ~170 MB more with flash attention. Model property: gpu_headroom_mb.
    GPU_HEADROOM_MB = 384

    # Sampling penalties create_chat_completion accepts. Passed only when the model config (or the
    # request) sets them: ModelParams defaults them to 1.0, which would change every model that
    # leaves them out (llama.cpp uses 0.0 for presence/frequency and 1.0 for repeat).
    PENALTY_KEYS = ("presence_penalty", "frequency_penalty", "repeat_penalty")

    def __init__(
        self,
        model_name: str,
        gguf_filename: str,
        model_repo_id: str = "",
        system_prompt: str = "",
        n_ctx: int = 4000,
        model_params: dict = {},
        mmproj_filename: str = "",
        **kwargs,
    ):
        """
        Initializes the GGUF LLM engine.

        Args:
            model_name: The display name for the model.
            gguf_filename: The specific filename of the GGUF model to load.
            model_repo_id: The Hugging Face repository ID where the model is hosted.
            system_prompt: The initial system prompt context for the model.
            n_ctx: The maximum context window size for the model.
            model_params: Dictionary of parameters to pass to Llama initialization (e.g., temperature).
            mmproj_filename: Optional vision projector file in the same repo; enables image input.
            **kwargs: Additional keyword arguments passed to the base class.
        """
        super().__init__(model_name, system_prompt=system_prompt, **kwargs)
        func.log(f"Initializing GGUF: {model_name}")
        
        self.model_repo_id = model_repo_id
        self.gguf_filename = gguf_filename
        self.mmproj_filename = mmproj_filename or ""
        self.supports_vision = False  # set once the projector is loaded
        self._n_ctx = n_ctx
        self.llama_model = None
        self.error_queue = queue.Queue()
        self.token_info_count.max_context_window = self._n_ctx
        
        self.options = ModelParams(**model_params).to_dict() if model_params else {
            "max_new_tokens": 2048,
            "temperature": 0.7
        }

        func.debug(f"[GGUF Engine] Config loaded. Base max_new_tokens: {self.options.get('max_new_tokens')}, Context window (n_ctx): {self._n_ctx}")

        # The model properties arrive here as kwargs, so a penalty in kwargs is one the config set.
        self.penalties = self.config_penalties(kwargs)
        # Optional stop strings from the config. None by default: the chat template ends the turn,
        # and a fixed list cut any answer that quoted it (an old "User:" stop cut docs mid-sentence).
        self.stop = list(kwargs.pop("stop", None) or [])
        self._load_llm_params(**kwargs)

    @classmethod
    def config_penalties(cls, kwargs: dict) -> Dict[str, float]:
        """
        Takes the sampling penalties out of the model properties (they are not Llama arguments).

        Returns:
            The penalties the config sets, as floats ({} when it sets none).
        """
        return {k: float(kwargs.pop(k)) for k in cls.PENALTY_KEYS if kwargs.get(k) is not None}

    def request_penalties(self, options: dict) -> Dict[str, float]:
        """
        Combines the model's configured penalties with any penalties passed in the current request options.

        Args:
            options: The dictionary of generation options from the current request.

        Returns:
            A dictionary containing the final sampling penalties to be used for generation.
        """
        penalties = dict(getattr(self, "penalties", {}))
        penalties.update({k: float(options[k]) for k in self.PENALTY_KEYS if options.get(k) is not None})
        return penalties

    def _load_llm_params(self, **kwargs) -> None:
        """
        Handles the process of downloading the GGUF file and initializing the Llama model object.

        Args:
            **kwargs: Additional keyword arguments passed during initialization.
        """
        super()._load_llm_params(**kwargs)
        kwargs.pop('verbose', None)
        kwargs.pop('print_timings', None)
        # Flash attention by default: the attention scratch memory llama.cpp allocates while it
        # generates stays small (without it, it grows with the context and a long prompt can need
        # hundreds of MB more after the load; if the GPU is full by then, llama.cpp aborts the whole
        # process). It also lowers the memory the load reserves. A model can set "flash_attn": false.
        kwargs.setdefault('flash_attn', True)
        template_kwargs = self.template_kwargs(kwargs)
        headroom_mb = int(kwargs.pop('gpu_headroom_mb', self.GPU_HEADROOM_MB))
        
        model_path = ""
        oom_error = None
        try:
            func.debug(f"[GGUF Engine] Checking local cache for model...")
            
            try:
                model_path = hf_hub_download(
                    repo_id=self.model_repo_id,
                    filename=self.gguf_filename,
                    local_files_only=True
                )
                func.log(f"Found model in local cache: {model_path}")
            except Exception:
                func.log(f"Model not found locally. Downloading {self.gguf_filename} from {self.model_repo_id}...")
                model_path = hf_hub_download(
                    repo_id=self.model_repo_id,
                    filename=self.gguf_filename,
                    local_files_only=False
                )
                func.log(f"Download complete: {model_path}")

            chat_handler = self._load_vision_handler() if self.mmproj_filename else None
            if chat_handler is not None:
                kwargs["chat_handler"] = chat_handler

            func.debug(f"[GGUF Engine] Loading model into memory...")
            _engine_log.clear()
            
            with GGUFImageLLM._load_lock, self._mem_lock:
                self._probe_gpu_fit(model_path, kwargs, headroom_mb)
                self.llama_model = Llama(
                    model_path=model_path,
                    n_ctx=self._n_ctx,
                    verbose=False,
                    **kwargs
                )
                self._check_gpu_headroom(headroom_mb, kwargs, model_path)
            self._apply_template_kwargs(template_kwargs)
            self.supports_vision = chat_handler is not None
            func.log(f"GGUF model '{self.model_name}' ready.")
            
        except GpuMemoryError as e:
            oom_error = e  # the load fit but left no room to generate (see _check_gpu_headroom)
        except Exception as e:
            log_tail = "".join(list(_engine_log)[-40:])
            if not _gpu_oom_in(log_tail):
                func.error(_t("error.llm_load_failed", gguf_filename=self.gguf_filename, e=e))
                # A half-built engine answers "Model not loaded." forever; let the caller decide.
                raise RuntimeError(_t("error.llm_load_failed", gguf_filename=self.gguf_filename, e=e)) from e
            # Not a broken file: the GPU is full. The caller can offer alternatives.
            func.debug(f"[GGUF Engine] GPU out of memory loading {self.gguf_filename}:\n{log_tail}")
            oom_error = GpuMemoryError(
                _t("error.gpu_oom_memory_not_found", gguf_filename=self.gguf_filename), model_path=model_path, n_gpu_layers=kwargs.get("n_gpu_layers"), log_tail=log_tail)

        if oom_error is not None:
            # Raised outside the except block on purpose: the llama.cpp exception's traceback keeps
            # the half-built model alive, with the GPU buffers it did allocate. Dropping it (and
            # collecting) frees that memory before the caller retries with fewer GPU layers.
            gc.collect()
            raise oom_error

    @staticmethod
    def template_kwargs(kwargs: dict) -> Dict[str, Any]:
        """
        Takes the chat template variables out of the model properties (they are not Llama
        arguments): ``chat_template_kwargs``, plus ``enable_thinking`` when that dict lacks it.

        Args:
            kwargs: The dictionary of model parameters.

        Returns:
            The variables to render the chat template with ({} when the config sets none).
        """
        extra = kwargs.pop("chat_template_kwargs", None)
        extra = dict(extra) if isinstance(extra, dict) else {}
        if "enable_thinking" in kwargs:
            extra.setdefault("enable_thinking", bool(kwargs.pop("enable_thinking")))
        return extra

    def _apply_template_kwargs(self, extra: Dict[str, Any]) -> None:
        """
        Renders the chat template with ``extra`` (e.g. enable_thinking) on every request.

        create_chat_completion does not pass extra arguments to the chat handler, but the handlers
        built from the GGUF template (and the vision handlers) pass theirs on to the Jinja render.
        So the handler is wrapped: the vision handler when there is one, else the model's own
        template (even when llama.cpp guessed a built-in format, which ignores these variables).
        """
        if not extra or self.llama_model is None:
            return
        llama = self.llama_model
        base = llama.chat_handler or getattr(llama, "_chat_handlers", {}).get("chat_template.default")
        if base is None:
            func.out(_t("warn.no_chat_template", model_name=self.model_name, extra=', '.join(sorted(extra))), level="WARNING")
            return

        def handler(**request):
            return base(**{**extra, **request})

        llama.chat_handler = handler
        func.log(f"[GGUF Engine] Chat template variables: {extra}")

    def _check_gpu_headroom(self, headroom_mb: int, load_kwargs: dict, model_path: str = "") -> None:
        """
        Unloads the model and raises GpuMemoryError when the load left less than ``headroom_mb``
        of GPU memory free, so the caller retries with fewer GPU layers instead of crashing later.
        Skipped for CPU-only loads and when the free memory cannot be read (no NVIDIA or AMD GPU
        memory to read, see gpu_advisor.gpu_snapshot).

        Args:
            headroom_mb: The minimum required free GPU memory after loading.
            load_kwargs: The keyword arguments used during the Llama initialization.
            model_path: The path to the loaded model file.

        Raises:
            GpuMemoryError: If the remaining GPU memory is less than the required headroom.
        """
        if headroom_mb <= 0 or load_kwargs.get("n_gpu_layers", -1) == 0:
            return
        from ai.services.gpu_advisor import gpu_snapshot
        snapshot = gpu_snapshot()
        if snapshot is None or snapshot.free_mb >= headroom_mb:
            return
        func.debug(f"[GGUF Engine] Only {snapshot.free_mb} MB of GPU memory left after loading "
                   f"{self.gguf_filename}; {headroom_mb} MB are needed to generate safely.")
        self.llama_model = None
        gc.collect()
        raise GpuMemoryError(
            _t("error.gpu_oom_headroom_not_met", gguf_filename=self.gguf_filename, free_mb=snapshot.free_mb, headroom_mb=headroom_mb), model_path=model_path,
            n_gpu_layers=load_kwargs.get("n_gpu_layers"))

    def _probe_gpu_fit(self, model_path: str, load_kwargs: dict, headroom_mb: int) -> None:
        """
        On GPU backends that cannot recover from a failed load in the same process (Vulkan), loads
        the model in a child process first (see gguf_probe), so this process never makes a GPU load
        that fails: one failed Vulkan load breaks every later GPU load here.

        Args:
            model_path: The path to the GGUF model file.
            load_kwargs: The keyword arguments for loading the model.
            headroom_mb: The required headroom for generation.

        Raises:
            GpuMemoryError: If the test load does not fit.
            RuntimeError: If the test load fails for any other reason.
        """
        if not gguf_probe.needs_probe(model_path, load_kwargs):
            return
        from ai.services.gpu_advisor import gpu_snapshot
        layers = load_kwargs.get("n_gpu_layers", 0)
        func.debug(f"[GGUF Engine] Testing the load of {self.gguf_filename} ({layers} GPU layers) in a child process...")
        result = gguf_probe.check_fit(model_path, self._n_ctx, load_kwargs, headroom_mb if layers != 0 else 0,
                                      snapshot=gpu_snapshot, is_oom=_gpu_oom_in, cache_path=self._gpu_fit_cache_path())
        func.debug(f"[GGUF Engine] Test load: {result.status}{' (cached)' if result.cached else ''}"
                   f"{': ' + result.reason if result.reason else ''}")
        if result.status == gguf_probe.NO_FIT:
            raise GpuMemoryError(
                _t("error.gpu_oom_memory_not_found", gguf_filename=self.gguf_filename), model_path=model_path,
                n_gpu_layers=layers, log_tail=result.log_tail)
        if result.status == gguf_probe.FAILED:
            raise RuntimeError(result.reason or "the test load failed")

    @staticmethod
    def _gpu_fit_cache_path() -> Optional[str]:
        """
        Determines the path where the test load results are kept in the system's temporary directory.

        Returns:
            The cache path string, or None if the directory manager cannot be initialized.
        """
        try:
            from ai.services.directory_manager import DirectoryManager
            return os.path.join(DirectoryManager().get_system_temp_directory(), "gguf_gpu_fit.json")
        except Exception:
            return None

    def _generate_in_thread(self, messages: List[Dict[str, str]], gen_options: dict, output_queue: queue.Queue):
        """
        The target function for the generation thread. Performs streaming inference using Llama.

        Args:
            messages: The conversation history to send to the model.
            gen_options: Dictionary containing generation parameters (e.g., max_new_tokens, temperature).
            output_queue: Queue used to stream results back to the main thread.
        """
        func.debug("[GGUF Engine] Stream thread started.")
        output_token_count = 0
        sentinel_buffer = ""
        is_intercepting = False
        
        try:
            self.token_info_count.max_output_tokens = gen_options.get("max_new_tokens", 1024)
            with self.generation_slot.hold(self._mem_lock):
                stream_iter = self.llama_model.create_chat_completion(
                    messages=messages,
                    stream=True,
                    max_tokens=gen_options.get("max_new_tokens", 1024),
                    temperature=gen_options.get("temperature", 0.7),
                    top_p=gen_options.get("top_p", 0.95),
                    top_k=gen_options.get("top_k", 40),
                    stop=getattr(self, "stop", None) or None,
                    **gen_options.get("penalties", {}),
                )

                full_response = ""
                for chunk in stream_iter:
                    if self.stop_generation_event.is_set(): break
                    delta = chunk["choices"][0]["delta"]
                    
                    # Handle Reasoning (Gemma/DeepSeek style)
                    reasoning = delta.get("reasoning_content", "")
                    if reasoning:
                        output_queue.put(f"{Color.ITALIC}{Color.NORMAL_BLACK}[Thinking: {reasoning}]{Color.RESET}")
                        continue

                    content = delta.get("content", "")
                    if content:
                        full_response += content
                        
                        # --- CLEAN SENTINEL CALL ---
                        out, sentinel_buffer, is_intercepting, should_stop = self.handle_sentinel(
                            content, is_intercepting, sentinel_buffer
                        )
                        
                        if out:
                            output_queue.put(out)
                            if not isinstance(out, dict): # Only count tokens for actual text
                                output_token_count += 1
                        
                        if should_stop:
                            func.debug("[SENTINEL] Tool detected. Terminating stream.")
                            break
                        # ----------------------------
                        
                self.token_info_count.printed_tokens_count = output_token_count
                
                # Final flush
                if is_intercepting and sentinel_buffer:
                    output_queue.put(sentinel_buffer)
            
            self._update_token_metrics(messages, gen_options)
            output_queue.put(None)
            self.trigger(BaseModel.STREAMING_FINISHED_EVENT, full_response)
            
        except Exception as e:
            func.error(_t("error.llm_generation_error", e=e))
            output_queue.put(None)
        finally:
            self.stop_generation_event.clear()

    def _update_token_metrics(self, messages: List[Dict[str, str]], gen_options: dict):
        """
        Updates the internal token usage metrics based on the input messages and generation options.

        Args:
            messages: The list of messages used as input context.
            gen_options: The generation options dictionary.
        """
        self.token_info_count.max_context_window = self._n_ctx
        self.token_info_count.max_output_tokens = gen_options.get("max_new_tokens", 1024)
        current_prompt_count = self.get_message_tokens(messages)
        self.token_info_count.prompt_count = current_prompt_count
        self.token_info_count.total_prompt_count = int(current_prompt_count) + int(self.token_info_count.printed_tokens_count)
        func.debug(f"[GGUF Engine] Metrics Updated: {self.token_info_count.get_log_string()}")

    def get_message_tokens(self, messages: List[Dict[str, str]]) -> int:
        """
        Calculates the token count for a given list of messages by tokenizing the concatenated content.

        Args:
            messages: The list of message dictionaries.

        Returns:
            The estimated token count, or a fallback based on character length if tokenization fails.
        """
        try:
            full_content = ""
            for msg in messages:
                full_content += f"{msg['role']}\n{msg['content']}\n"
            
            with self._mem_lock:
                tokens = self.llama_model.tokenize(full_content.encode('utf-8'))
            return len(tokens)
        except Exception as e:
            func.debug(f"[GGUF Engine] Tokenization failed: {e}")
            return sum(len(m['content']) for m in messages) // 4
    
    def _download(self, filename: str) -> str:
        """
        Downloads a specific file from the Hugging Face repository if it is not found in the local cache.

        Args:
            filename: The name of the file to download.

        Returns:
            The local path to the downloaded file.
        """
        try:
            return hf_hub_download(repo_id=self.model_repo_id, filename=filename, local_files_only=True)
        except Exception:
            func.log(f"Downloading {filename} from {self.model_repo_id}...")
            return hf_hub_download(repo_id=self.model_repo_id, filename=filename, local_files_only=False)

    def _load_vision_handler(self):
        """
        Initializes and returns the appropriate llama.cpp chat handler for multimodal input.

        It checks if the model name suggests Gemma4 or uses the generic MTMDChatHandler based on the projector file.

        Returns:
            An initialized chat handler object, or None if no vision projector is specified.
        """
        from llama_cpp import llama_chat_format as formats

        clip_path = self._download(self.mmproj_filename)
        name = f"{self.model_repo_id} {self.gguf_filename}".lower().replace("-", "")
        handler_cls = formats.Gemma4ChatHandler if "gemma4" in name else formats.MTMDChatHandler
        func.log(f"[GGUF Engine] Vision enabled: {handler_cls.__name__} with {self.mmproj_filename}")
        return handler_cls(clip_model_path=clip_path, verbose=False)

    def load_images(self, images: list) -> dict:
        """
        Converts a list of image objects into the OpenAI-style content structure required for vision models.

        Args:
            images: A list of image objects.

        Returns:
            A dictionary containing the content structure with image URL parts.

        Raises:
            ValueError: If the model does not support vision.
        """
        if not self.supports_vision:
            raise ValueError(_t("error.vision_not_supported", model_name=self.model_name))
        return {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": self.image_to_data_url(img)}} for img in images]}

    def _attach_images(self, messages: list, images: list) -> list:
        """
        Modifies the last user message in the message history to include image parts alongside existing text content.

        Args:
            messages: The original list of message dictionaries.
            images: The list of image objects to attach.

        Returns:
            A new list of messages with the image parts integrated into the last user message.
        """
        parts = self.load_images(images)["content"]
        for i in reversed(range(len(messages))):
            if messages[i]["role"] == "user":
                text = messages[i].get("content") or ""
                messages[i]["content"] = parts + ([{"type": "text", "text": text}] if text else [])
                break
        return messages

    def chat(self, messages: list, images: list = None, stream: bool = True, options: dict = {}):
        """
        Initiates a chat session with the GGUF model.

        If streaming is True, it returns a token generator. If False, it returns the full response text or a parsed tool action.

        Args:
            messages: The conversation history.
            images: Optional list of images to include in the first user message.
            stream: If True, returns a generator; otherwise, returns the final result synchronously.
            options: Dictionary of generation parameters (e.g., temperature, max_new_tokens).

        Returns:
            A generator yielding tokens/actions if stream=True, or the final text/action if stream=False.

        Raises:
            RuntimeError: If the model failed to load.
        """
        with self._mem_lock:
            if not self.llama_model:
                func.error("[GGUF Engine] Attempted to chat but model is not loaded.")
                return iter([_t("error.llm_chat_not_loaded")]) if stream else _t("error.llm_chat_not_loaded")

        self.stop_generation_event.clear()

        # DEEP COPY: Protect history integrity
        safe_messages = [m.copy() for m in messages]

        # Refresh System Prompt context (Time, OS, etc.)
        safe_messages = self.check_system_prompt(safe_messages)
        self._update_token_metrics(safe_messages, options)

        if images:
            # After the token count, which tokenizes text content only.
            safe_messages = self._attach_images(safe_messages, images)

        current_options = self.options.copy()
        current_options.update(options)
        current_options["penalties"] = self.request_penalties(options)
        applied_max_new_tokens = current_options.get("max_new_tokens", 1024)

        raw_text_for_counting = "\n".join(
            m["content"] if isinstance(m.get("content"), str) else "" for m in safe_messages)
        try:
            with self._mem_lock:
                est_prompt_tokens = len(self.llama_model.tokenize(raw_text_for_counting.encode("utf-8")))
        except Exception:
            est_prompt_tokens = "Unknown"

        func.debug(f"{Color.GREEN}[GGUF Engine] Starting chat | Max Tokens: {applied_max_new_tokens} | Est. Prompt Tokens: {est_prompt_tokens}")

        if stream:
            return self._stream_chat(safe_messages, current_options)
        return self._sync_chat(safe_messages, current_options, applied_max_new_tokens)

    def _stream_chat(self, safe_messages: list, current_options: dict):
        """
        Yields tokens (or a function_call dict) produced by the generation thread.

        Args:
            safe_messages: The message history to use for generation.
            current_options: The generation options.

        Yields:
            The streamed content chunk (string or dict) or None when finished.
        """
        q = queue.Queue()
        self._generation_thread = threading.Thread(
            target=self._generate_in_thread,
            args=(safe_messages, current_options, q),
        )
        self._generation_thread.start()

        while True:
            try:
                token = q.get(timeout=0.1)
                if token is None: break

                if isinstance(token, dict) and token.get("type") == "function_call":
                    func.log(f"{Color.CYAN}[SENTINEL]: ACTION DETECTED -> {token['name']}{Color.RESET}")
                    self.trigger("tool_detected", token["name"])
                    yield token
                    return
                yield token
            except queue.Empty:
                # The thread always ends with a None sentinel; stop if it died without one.
                if self._generation_thread is None or not self._generation_thread.is_alive(): break
                continue

    def _sync_chat(self, safe_messages: list, current_options: dict, applied_max_new_tokens: int):
        """
        Runs a blocking completion and returns the text, or a parsed tool action.

        Args:
            safe_messages: The message history to use for generation.
            current_options: The generation options.
            applied_max_new_tokens: The maximum number of tokens allowed for completion.

        Returns:
            The parsed tool action if found, otherwise the generated text string.
        """
        func.debug("[GGUF Engine] Executing synchronous generation...")
        with self.generation_slot.hold(self._mem_lock):
            output = self.llama_model.create_chat_completion(
                messages=safe_messages,
                stream=False,
                max_tokens=applied_max_new_tokens,
                temperature=current_options.get("temperature", 0.7),
                top_p=current_options.get("top_p", 0.95),
                top_k=current_options.get("top_k", 40),
                stop=getattr(self, "stop", None) or None,
                **current_options.get("penalties", {}),
            )

        text = output["choices"][0]["message"]["content"]
        usage = output.get("usage", {})
        p_tokens = usage.get("prompt_tokens", "Unknown")
        c_tokens = usage.get("completion_tokens", "Unknown")

        func.debug(f"{Color.GREEN}[GGUF Engine] Sync Complete. Prompt: {p_tokens} | Output: {c_tokens}")

        action = ToolRegistry.parse_manual_tags(text)
        self.trigger(BaseModel.STREAMING_FINISHED_EVENT, text)
        return action if action else text

    def list(self) -> list:
        """
        Returns a list describing the model capabilities.

        Returns:
            A list of dictionaries describing the available models.
        """
        if self.llama_model:
            return [{"name": self.model_name, "type": "GGUF_STABLE"}]
        return []

    def request_shutdown(self):
        """
        Requests a full shutdown of the engine, ensuring the model is unloaded gracefully.
        """
        func.debug("[GGUF Engine] Full shutdown requested. Unloading model.")
        super().request_shutdown()
        self.unload()

    def unload(self):
        """
        Frees the llama.cpp model resources. This method is safe to call multiple times and from __del__.

        It first stops any running generation thread, then drops the Llama object under the shared lock,
        closes it, and attempts to clear the CUDA cache.
        """
        if getattr(self, "llama_model", None) is None:
            func.debug("[GGUF Engine] Unload called but model is already None.")
            return

        func.log(f"BrainHub: Unloading {self.model_name}...")
        self.stop_generation_event.set()

        thread = getattr(self, "_generation_thread", None)
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            func.debug("[GGUF Engine] Waiting for generation thread to finish...")
            thread.join(timeout=5.0)
            if thread.is_alive():
                func.error(_t("error.thread_timeout"))

        with self._mem_lock:
            model_to_unload = self.llama_model
            self.llama_model = None
            self._generation_thread = None

        if model_to_unload is not None:
            func.debug("[GGUF Engine] Closing Llama model...")
            try:
                model_to_unload.close()
            except Exception as e:
                func.debug(f"[GGUF Engine] Llama.close() failed: {e}")
            del model_to_unload
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    func.debug("[GGUF Engine] Clearing CUDA cache...")
                    torch.cuda.empty_cache()
            except ImportError:
                func.debug("[GGUF Engine] PyTorch not found, skipping CUDA cache clear.")
            except Exception as e:
                func.error(_t("error.cuda_cache_clear_failed", e=e))

        self.stop_generation_event.clear()
        func.log(f"BrainHub: Resources cleared for {self.model_name}.")

    def __del__(self, _is_finalizing=sys.is_finalizing):
        """
        Destructor method. Calls unload() unless the interpreter is in the finalization phase,
        to prevent potential crashes during shutdown.
        """
        # During interpreter shutdown llama_cpp may already be torn down; freeing then can crash.
        # Bound as a default: module globals (even ``sys``) can already be None by then.
        if _is_finalizing():
            return
        try:
            self.unload()
        except Exception:
            pass