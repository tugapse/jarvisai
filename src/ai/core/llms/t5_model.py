import threading
from huggingface_hub.errors import RepositoryNotFoundError, GatedRepoError
import requests.exceptions
import gc

# DEFERRED IMPORTS
# import torch
# from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, BitsAndBytesConfig
import ai.functions as func
from ai.core.llms.api_retry import LLMAPIError
from ai.core.llms.base_llm import BaseModel
from ai.core.events import Events
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation based on a key.

    Args:
        key (str): The translation key to look up.
        **kwargs: Additional keyword arguments to pass to the localization service.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"core.llms.t5_model.{key}", **kwargs)


class T5Model(BaseModel):
    """
    Integrates T5-type (encoder-decoder / Seq2Seq) Hugging Face models.
    This model is typically used for tasks like summarization or translation,
    and handles chat by processing the full conversation context as a single input.
    """
    def __init__(self, model_name: str, system_prompt="", quantization_bits: int = 0, model_params=None, **kargs):
        """
        Initializes the T5Model instance.

        Args:
            model_name (str): The identifier of the Hugging Face T5 model.
            system_prompt (str, optional): A system prompt for the model. Defaults to None.
            quantization_bits (int, optional): Whether to load the model with X-bit quantization (0 for none). Defaults to 0.
            model_params (dict, optional): Dictionary containing generation defaults (e.g., temperature, top_p). Defaults to None.
            **kargs: Additional keyword arguments passed to the BaseModel constructor.
        
        Raises:
            RuntimeError: If the model cannot be loaded due to access restrictions, not found, or network issues.
        """
        super().__init__(model_name, system_prompt, **kargs)

        self.tokenizer = None
        self.model = None
        self.quantization_bits = quantization_bits
        # Generation defaults from the config's model_properties (temperature, top_p, ...).
        self.generation_defaults = {k: v for k, v in (model_params or {}).items() if v is not None}

        try:
            self._load_llm_params()
        except GatedRepoError as e:
            func.error(f"\n--- MODEL LOADING FAILED: Gated Model Access Required ---")
            func.error(_t("error.gated_model_access_required", model_name=self.model_name))
            func.error(_t("error.gated_model_access_required_url", url=e.url.replace('/resolve/main/', '/')))
            func.error(_t("error.gated_model_access_required_instruction_1"))
            func.error(("   " + _t("error.gated_model_access_required_instruction_2")))
            func.error(f"----------------------------------------------------\n")
            self.model = None
            self.tokenizer = None
            # Load failures raise (never sys.exit): ModelOrchestrator.load exits the CLI itself,
            # and a server reports ModelLoadError and keeps running with its current model.
            raise RuntimeError(f"Gated model '{self.model_name}': access required.") from e
        except RepositoryNotFoundError as e:
            self.model = None
            self.tokenizer = None
            raise RuntimeError(_t("error.gated_model_not_found", model_name=self.model_name)) from e
        except requests.exceptions.HTTPError as e:
            self.model = None
            self.tokenizer = None
            raise RuntimeError(_t("error.network_download_failed", model_name=self.model_name, e=e)) from e
        except Exception as e:
            func.error(_t("error.model_initialization_critical", model_name=self.model_name, e=e))
            import traceback
            func.log(traceback.format_exc(), level="ERROR")
            self.model = None
            self.tokenizer = None
            raise

    def _load_llm_params(self):
        """
        Loads the tokenizer and Seq2Seq model from Hugging Face, handling quantization and device placement.

        Raises:
            ImportError: If necessary libraries like bitsandbytes are missing.
            Exception: For general loading or configuration errors.
        """
        self.init_pytorch_cuda() # Check for GPU availability via torch
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, BitsAndBytesConfig
        from ai.core.hf_cache import load_pretrained

        func.log(f"Attempting to load model: {self.model_name}...")

        self.tokenizer = load_pretrained(AutoTokenizer.from_pretrained, self.model_name, trust_remote_code=True)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        load_kwargs = {"trust_remote_code": True}
        
        quantization_config = None
        if self.quantization_bits in [4, 8]:
            try:
                import bitsandbytes as bnb # noqa: F401
                if self.quantization_bits == 4:
                    quantization_config = BitsAndBytesConfig(
                        load_in_4bit=True,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_compute_dtype=torch.bfloat16,
                        bnb_4bit_use_double_quant=True,
                    )
                    func.log("INFO: Configured for 4-bit quantization using BitsAndBytesConfig.")
                elif self.quantization_bits == 8:
                    quantization_config = BitsAndBytesConfig(load_in_8bit=True)
                    func.log("INFO: Configured for 8-bit quantization using BitsAndBytesConfig.")
            except ImportError:
                func.log("WARNING: bitsandbytes not found. Quantization requires `pip install bitsandbytes accelerate` and a compatible CUDA setup.")
                func.log("Falling back to non-quantized loading.")
                self.quantization_bits = 0
            except Exception as e:
                func.error(_t("error.quantization_config_error", quantization_bits=self.quantization_bits, e=e))
                func.log("Falling back to non-quantized loading.")
                self.quantization_bits = 0

        if quantization_config:
            load_kwargs["quantization_config"] = quantization_config
            if self.is_gpu_available():
                load_kwargs["device_map"] = "auto"
            func.log(f"Attempting to load model: {self.model_name} with {self.quantization_bits}-bit quantization config.")
        else:
            func.log("INFO: Loading model without quantization (either not requested or bitsandbytes not available/failed).")
            if self.is_gpu_available():
                load_kwargs["torch_dtype"] = torch.bfloat16
                load_kwargs["device_map"] = "auto"

        self.model = load_pretrained(AutoModelForSeq2SeqLM.from_pretrained, self.model_name, **load_kwargs)
        func.log(f"Successfully loaded model: {self.model_name}")

    def chat(self, messages: list, images:list[str] = None, stream: bool = True, options: object = {}):
        """
        Generates a response from the T5 model. For T5, 'chat' means processing
        the entire context to generate a single output, typically summarization or response.
        Streaming will not yield token by token but return the full response at once.

        Args:
            messages (list): A list of message dictionaries representing the conversation history.
            images (list[str], optional): List of image paths (unused by T5 in this implementation). Defaults to None.
            stream (bool, optional): If True, yields the final response (though T5 returns it all at once). Defaults to True.
            options (object, optional): Dictionary containing generation parameters (e.g., max_new_tokens, temperature). Defaults to {}.
        Yields:
            str: The generated response text from the model.
        """
        if self.model is None or self.tokenizer is None:
            yield _t("status.model_loading_failed")
            return

        input_text = self._prepare_input(messages)

        if self.is_gpu_available():
            import torch  # lazy, like _load_llm_params: no module-level torch import here
            func.log("INFO: Clearing CUDA cache before generation...")
            torch.cuda.empty_cache()
            gc.collect()

        inputs = self.tokenizer(
            input_text,
            return_tensors="pt",
            max_length=self.tokenizer.model_max_length,
            truncation=True
        )

        if hasattr(self.model, 'device'):
            inputs_on_device = {k: v.to(self.model.device) if hasattr(v, 'to') else v for k, v in inputs.items()}
        elif self.is_gpu_available():
            inputs_on_device = {k: v.to('cuda') if hasattr(v, 'to') else v for k, v in inputs.items()}
        else:
            inputs_on_device = inputs

        gen_options = dict(self.generation_defaults)
        gen_options.update(options or {})

        func.log("INFO: T5Model does not support token-by-token streaming directly for chat. Returning full response.")
        
        try:
            response_text = self._generate_response(inputs_on_device, gen_options)
            
            if isinstance(self, Events):
                self.trigger(self.STREAMING_FINISHED_EVENT)
            
            yield response_text
        except KeyboardInterrupt:
            func.error(("\n" + _t("warn.generation_interrupted")))
            if isinstance(self, Events):
                self.trigger(self.STREAMING_FINISHED_EVENT)
        except Exception as e:
            func.error(("\n" + _t("error.generation_unexpected_error", e=e)))
            import traceback
            func.log(traceback.format_exc(), level="ERROR")
            raise LLMAPIError(_t("error.generation_failed", e=e), provider="T5") from e


    def _prepare_input(self, messages: list):
        """
        Prepares the input string for T5 models by concatenating conversation messages.
        T5 models often expect a single input string for tasks like summarization.

        Args:
            messages (list): The list of message dictionaries to be formatted.

        Returns:
            str: The conversation as one text ("System: ...", "User: ...", "Jarvis Ai: ...").
        """
        labels = {"system": "System", "user": "User", "assistant": "Jarvis Ai"}
        parts = []
        if self.system_prompt:
            parts.append(f"System: {self.system_prompt}")
        for msg in messages:
            role = str(msg.get('role', 'user')).lower()
            content = msg.get('content', '')
            if role in labels and content:
                parts.append(f"{labels[role]}: {content}")
        return "\n".join(parts) + "\n"

    def _generate_response(self, inputs_on_device, options: dict = {}):
        """Generates a complete response from the T5 model."""
        if self.model is None or self.tokenizer is None:
            return _t("error.model_not_loaded")

        max_new_tokens = options.get('max_new_tokens', 1024)
        do_sample = options.get('do_sample', True)
        top_k = options.get('top_k', 50)
        top_p = options.get('top_p', 0.95)
        temperature = options.get('temperature', 0.7)
        
        generation_output = self.model.generate(
            input_ids=inputs_on_device["input_ids"],
            attention_mask=inputs_on_device["attention_mask"],
            max_new_tokens=max_new_tokens,
            do_sample=do_sample,
            top_k=top_k,
            top_p=top_p,
            temperature=temperature,
        )
        response_text = self.tokenizer.decode(generation_output[0], skip_special_tokens=True)

        return response_text

    def list(self):
        """
        Logs information about Hugging Face models available for use.

        Returns:
            list: An empty list, as this method only logs information.
        """
        func.log("Hugging Face models are available on huggingface.co/models. You can search there for available models.")
        return []

    def pull(self, model_name, stream=True):
        """
        Simulates 'pulling' (downloading/loading) a Hugging Face model.

        Args:
            model_name (str): The name of the model to pull.
            stream (bool, optional): If True, yields a success message upon completion. Defaults to True.

        Yields:
            str: A success or failure message if stream is True.
        Returns:
            str or None: A success or failure message if stream is False.
        """
        func.log(f"Attempting to 'pull' (download/load) Hugging Face model: {model_name}")
        try:
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            from ai.core.hf_cache import load_pretrained
            _ = load_pretrained(AutoTokenizer.from_pretrained, model_name)
            _ = load_pretrained(AutoModelForSeq2SeqLM.from_pretrained, model_name)
            message = _t("status.model_pulled_success", model_name=model_name)
            func.log(message)
            if stream:
                yield message
            else:
                return message
        except Exception as e:
            message = _t("error.model_pulling_failed", model_name=model_name, e=e)
            func.error(message)
            if stream:
                yield message
            else:
                return message