import logging
import os
import threading
import sys
import queue
import gc
import warnings

os.environ['BITSANDBYTES_NOWELCOME'] = '1'
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", category=FutureWarning, module="bitsandbytes")
os.environ["TRANSFORMERS_VERBOSITY"] = "error"

import torch
from transformers import TextIteratorStreamer
from huggingface_hub.errors import RepositoryNotFoundError, GatedRepoError
import requests.exceptions

import ai.functions as func
from ai.core.llms.api_retry import LLMAPIError
from ai.core.llms.base_llm import BaseModel, ModelParams
from ai.core.events import Events
from ai.color import Color
from ai.tools.tool_registry import ToolRegistry

from .hf import HFModelLoaderMixin, HFPipelineMixin, HFEngineMixin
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
    return LocaleService.get_instance().get(f"core.llms.huggingface_model.{key}", **kwargs)


PROVIDER = "HuggingFace"


class HuggingFaceModel(HFModelLoaderMixin, HFPipelineMixin, HFEngineMixin, BaseModel):
    """
    Integrates Hugging Face models as an LLM. Handles loading, quantization (AWQ & BNB), and streaming.
    Defaults to Google TurboQuant for KV Cache compression if the environment supports it.
    """

    def __init__(self, model_name: str, system_prompt="", quantization_bits: int = 0, use_turboquant: bool = True, model_params=None, **kargs):
        """
        Initializes the HuggingFaceModel instance.

        Args:
            model_name: The name of the model to load from Hugging Face Hub.
            system_prompt: The system prompt to be used with the model.
            quantization_bits: The number of bits for quantization (e.g., 4 for 4-bit).
            use_turboquant: Whether to attempt using TurboQuant for KV Cache compression.
            model_params: Optional ModelParams object containing configuration parameters.
            **kargs: Additional keyword arguments, including device_map, quantization_method, etc.
        
        Raises:
            SystemExit: If the model cannot be loaded due to repository errors, network issues, or critical initialization failures.
        """
        func.debug(f"HuggingFaceModel __init__ called for model: {model_name}")
        super().__init__(model_name, system_prompt, **kargs)

        self.tokenizer = None
        self.model = None
        self.quantization_bits = quantization_bits
        self.error_queue = queue.Queue()
        self.options = model_params or ModelParams().to_dict()
        self.tokenizer_override = kargs.get("tokenizer_kwargs",{})
        self.quantization_method = kargs.get("quantization_method","bitsandbytes")
        self.device_map = kargs.get("device_map", "auto")
        self.use_turboquant = use_turboquant
        self.turboquant_available = False
        
        if self.use_turboquant:
            try:
                import turboquant
                if torch.cuda.is_available():
                    self.turboquant_available = True
                    func.log("TurboQuant: Valid environment detected. 4-bit KV Cache enabled by default.")
                else:
                    func.log("TurboQuant: Library found, but no CUDA device detected. Defaulting to standard cache.")
            except ImportError:
                func.log("TurboQuant: Module not found. To enable, pip install turboquant. Defaulting to standard cache.")

        # Load failures raise (never sys.exit): ModelOrchestrator.load exits the CLI itself, and a
        # server reports ModelLoadError and keeps running with its current model.
        try:
            self._load_llm_params()
        except GatedRepoError as e:
            self.model = None
            self.tokenizer = None
            raise RuntimeError(_t("error.gated_repo_load_failed", model_name=self.model_name, e=e)) from e
        except RepositoryNotFoundError as e:
            self.model = None
            self.tokenizer = None
            raise RuntimeError(_t("error.model_not_found", model_name=self.model_name)) from e
        except requests.exceptions.HTTPError as e:
            self.model = None
            self.tokenizer = None
            raise RuntimeError(_t("error.download_failed", model_name=self.model_name, e=e)) from e
        except Exception as e:
            func.error(_t("error.model_init_critical", model_name=self.model_name, e=e))
            import traceback
            traceback.print_exc()
            self.model = None
            self.tokenizer = None
            raise

    def chat(self, messages: list, images: list[str] = [], stream: bool = True, options: object = {}):
        """
        Generates a response from the LLM based on the provided messages.

        If streaming is enabled, it yields tokens as they are generated. If not, it returns the full response.
        It handles tool calling detection via sentinel tokens during streaming.

        Args:
            messages: A list of message dictionaries representing the conversation history.
            images: A list of image paths to include in the prompt (currently unused in core logic).
            stream: If True, the response is streamed token by token.
            options: A dictionary containing generation parameters (e.g., temperature, max_new_tokens).

        Yields:
            The generated content (token string or structured action dict) as it is produced.
        """
        func.debug(f"HuggingFaceModel chat() called. Stream: {stream}")

        if self.model is None or self.tokenizer is None:
            yield _t("status.model_loading_failed")
            return

        self.stop_generation_event.clear()
        
        while not self.error_queue.empty():
            self.error_queue.get()

        func.debug("Chat method initialized, queues cleared.")

        safe_messages = [m.copy() for m in messages]
        processed_messages = self.check_system_prompt(safe_messages)

        processed_messages_log = processed_messages[-1]["content"][:50].replace("\n", "\\n") if processed_messages else "[No messages to process]"
        func.debug(f"Processed messages. Input for LLM will be based on: '{processed_messages_log}'...")

        if self.is_gpu_available():
            func.debug("Clearing CUDA cache before generation...")
            torch.cuda.empty_cache()
            gc.collect()

        input_data = self._prepare_input(processed_messages)
        func.debug(f"Input data prepared. Input IDs shape: {input_data['input_ids'].shape}")

        if hasattr(self.model, 'device'):
            inputs_on_device = {k: v.to(self.model.device) if hasattr(v, 'to') else v for k, v in input_data.items()}
        elif self.is_gpu_available() and self.device_map == "cuda":
            inputs_on_device = {k: v.to("cuda") if hasattr(v, 'to') else v for k, v in input_data.items()}
        else:
            inputs_on_device = input_data

        max_tokens, sample, tk, tp, temp, eos_id = self._extract_generation_params(options)
            
        text = _t("status.generation_options_info", max_tokens=max_tokens, sample=sample, tk=tk, tp=tp, temp=temp, eos_id=eos_id)
        func.debug(Color.GREEN + text)

        streamer = None
        if stream:
            streamer = TextIteratorStreamer(self.tokenizer, skip_prompt=True, skip_special_tokens=True)

        generation_kwargs = dict(
            inputs_on_device,
            max_new_tokens=max_tokens,
            do_sample=sample,
            top_k=tk,
            top_p=tp,
            temperature=temp,
            pad_token_id=eos_id,
            eos_token_id=eos_id,
            streamer=streamer if stream else None,
        )

        if self.turboquant_available:
            from turboquant import TurboQuantCache
            generation_kwargs["past_key_values"] = TurboQuantCache(bits=4)
            generation_kwargs["use_cache"] = True
            func.debug("TurboQuantCache injected into generation kwargs (4-bit mode).")

        if stream:
            func.debug("Entering streaming (threaded) generation path with TextIteratorStreamer.")
            self._generation_thread = threading.Thread(
                target=self._generate_in_thread,
                kwargs={
                    "model": self.model,
                    "tokenizer": self.tokenizer,
                    "generation_kwargs": generation_kwargs,
                    "error_queue": self.error_queue,
                    "streamer": streamer,
                    "stop_event": self.stop_generation_event,
                },
            )
            self._generation_thread.start()
            
            full_content = ""
            sentinel_buffer = ""
            is_intercepting = False

            try:
                for new_token in streamer:
                    if self.stop_generation_event.is_set():
                        break

                    out, sentinel_buffer, is_intercepting, should_stop = self.handle_sentinel(
                        new_token, is_intercepting, sentinel_buffer
                    )

                    if out:
                        if isinstance(out, dict) and out.get("type") == "function_call":
                            func.log(f"{Color.CYAN}[SENTINEL]: HF ACTION DETECTED -> {out['name']}{Color.RESET}")
                            self.trigger("tool_detected", out["name"])
                            self.stop_generation_event.set()
                            yield out
                            return
                        else:
                            full_content += out
                            yield out

                    if should_stop:
                        self.stop_generation_event.set()
                        break

                if is_intercepting and sentinel_buffer:
                    full_content += sentinel_buffer
                    yield sentinel_buffer

                func.debug("Streamer finished yielding all tokens.")

            except KeyboardInterrupt:
                func.log("\nInterrupted by user. Signaling thread to stop...")
                self.stop_generation_event.set()
                yield "\n[Generation stopped by user]"
                return
            finally:
                if self._generation_thread and self._generation_thread.is_alive():
                    func.debug("Waiting for generation thread to join...")
                    self._generation_thread.join(timeout=5.0)
                    if self._generation_thread.is_alive():
                        func.log("Warning: Generation thread did not join cleanly.")
                self.trigger(BaseModel.STREAMING_FINISHED_EVENT, full_content)
                func.debug("Chat method streaming block finished.")

            if not self.error_queue.empty():
                # The generation thread failed (it ends the streamer, so the loop above stopped):
                # raise, so the server reports it and the CLI shows it, instead of a silently
                # truncated reply.
                error_message = self.error_queue.get()
                func.log(f"ERROR: Error received from generation thread after streaming: {error_message}")
                summary = error_message.split("\nTraceback:")[0].strip()
                raise LLMAPIError(summary, provider=PROVIDER, partial=bool(full_content))

        else:
            func.debug("Entering non-streaming (synchronous) generation path.")
            try:
                response_text = self._generate_response(inputs_on_device, options)
                func.debug(f"Synchronous generation complete. Output length: {len(response_text)}. Yielding...")

                action = ToolRegistry.parse_manual_tags(response_text)
                
                if isinstance(self, Events):
                    func.debug("Triggering STREAMING_FINISHED_EVENT (synchronous path).")

                yield action if action else response_text

            except RuntimeError as e:
                error_message = (
                    _t("error.cuda_runtime_failure", e=e)
                )
                func.error(error_message)
                # Raised, not sys.exit: a server must answer this request with an error and keep
                # serving; the CLI reports LLMAPIError and keeps the chat alive.
                raise LLMAPIError(error_message, provider=PROVIDER) from e
            except Exception as e:
                func.error(_t("error.generation_unexpected_critical", e=e))
                import traceback
                traceback.print_exc()
                raise LLMAPIError(_t("error.generation_failed", e=e), provider=PROVIDER) from e