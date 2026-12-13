import os
import gc
import json
import threading
from typing import Dict, List, Any, Optional, Union, Generator
import httpx

import ai.functions as func
from ai.core.llms.api_retry import LLMAPIError, RetryPolicy, call_with_retry, stream_with_retry, wrap_error
from ai.core.llms.base_llm import BaseModel
from ai.services.process_manager import ProcessManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation based on a key.

    Args:
        key: The translation key to look up.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"core.llms.jarvis.{key}", **kwargs)


PROVIDER = "Jarvis"


class JarvisAiModel(BaseModel):
    """
    A drop-in client interface tailored for the JARVIS custom FastAPI endpoint.
    
    Maintains identical structure and event signaling to seamlessly interface 
    with the existing Orchestrator and Sentinel protocols.
    """

    def __init__(self, model_name: Optional[str] = None, system_prompt: str = "", api_key: Optional[str] = None, **kargs: Any):
        """
        Initializes the custom API endpoint model interface.

        Args:
            model_name: The name of the LLM model to use (defaults to AI_MODEL_NAME, else "default").
            system_prompt: The initial system prompt to guide the model's behavior.
            api_key: Optional API key for authentication (though not explicitly used in this interface).
            **kargs: Additional keyword arguments for configuration (the model JSON's model_properties):
                base_url (else AI_API_BASE_URL), server_model (the server's model config file name,
                else AI_SERVER_MODEL, else model_name), session_id, timeout, etc.
        """
        model_name = model_name or os.environ.get("AI_MODEL_NAME", "default")
        super().__init__(model_name, system_prompt, **kargs)
        
        # Configuration routing pointing to the custom backend server
        self.base_url = kargs.get("base_url") or os.environ.get("AI_API_BASE_URL", "http://127.0.0.1:9999")
        self.endpoint = f"{self.base_url.rstrip('/')}/api/v1/chat/completions"
        # Which model config the server loads (its file name, e.g. "small"). model_name stays a display
        # name; it is only sent as the fallback for configs written before server_model existed.
        self.server_model = kargs.get("server_model") or os.environ.get("AI_SERVER_MODEL") or self.model_name
        # What the server does if server_model differs from its loaded model while that one is in
        # use: "wait", "fail" or "force" (None = the server's default, "wait").
        self.on_busy = kargs.get("on_busy")
        # Images are forwarded; the server checks whether its model reads them. A relay sets this
        # from the server's model list, a config can set "vision": false to refuse them locally.
        self.supports_vision = bool(kargs.get("vision", True))
        
        # Session state details used by ChatSessionRouter on the backend
        self.session_id = kargs.get("session_id")
        self.session_folder = kargs.get("session_folder")
        
        func.log(f"JARVIS: Connecting to Custom Backend Interface [{self.model_name} -> server model '{self.server_model}'] -> {self.endpoint}")
        
        # Match standard token info context structural tracking
        out_tokens = kargs.get('max_new_tokens', 2048)
        self.token_info_count.max_output_tokens = out_tokens
        self.token_info_count.max_context_window = kargs.get("n_ctx", BaseModel.CONTEXT_WINDOW_128K)
        self.time_out = kargs.get("timeout", 600.0)  # Default to 10 minutes for long-running tasks
        # Connection drops, timeouts and 5xx are retried; then they surface as LLMAPIError,
        # never as an empty "model output" that the agent would treat as malformed.
        self.retry_policy = RetryPolicy.from_config({"timeout": self.time_out}, kargs, kargs.get("model_params") or {})
        # A relay server sets a RelayFallback here: while the server cannot be reached, calls are
        # answered by a local model (see ai/modules/server/relay_fallback.py). None = no fallback.
        self.fallback = None
        fallback_model = str(kargs.get("fallback_model") or "").strip()
        if fallback_model:
            # A CLI config pointing at another machine: answer here with this model while it is down.
            from ai.config import ProgramConfig
            from ai.modules.server.relay_fallback import RelayFallback
            self.fallback = RelayFallback(ProgramConfig.get_current() or ProgramConfig({}), self.base_url,
                                          model=fallback_model)

    def chat(self, messages: List[Dict[str, str]], images=[], stream: bool = True, options={}) -> Union[str, Dict[str, Any], Generator[Union[str, Dict[str, Any]], None, None]]:
        """
        Sends the chat to the server, or to the local fallback model while the server cannot be
        reached (only when a relay set ``fallback`` and turned it on). See ``_chat_remote``.

        Args:
            messages: A list of message dictionaries containing conversation history.
            images: A list of images to be sent with the last user message.
            stream: If True, returns a generator for streaming responses; otherwise, returns the full response string.
            options: Additional options dictionary for request parameters.

        Returns:
            Union[str, Dict[str, Any], Generator[Union[str, Dict[str, Any]], None, None]]: 
            The final text response, a dictionary response, or a generator yielding chunks.
        """
        fallback = self.fallback
        if fallback is None:
            return self._chat_remote(messages, images, stream, options)
        reason = fallback.relay_down()
        if reason:
            return self._chat_locally(fallback, reason, messages, images, stream, options)
        original = [dict(m) for m in messages]  # _chat_remote adds the system prompt in place
        if not stream:
            try:
                return self._chat_remote(messages, images, stream, options)
            except LLMAPIError as e:
                if not self._falls_back(fallback, e):
                    raise
                return self._chat_locally(fallback, str(e), original, images, stream, options)
        return self._stream_with_fallback(fallback, self._chat_remote(messages, images, stream, options),
                                          original, images, options)

    @staticmethod
    def _falls_back(fallback, error: LLMAPIError) -> bool:
        """
        Determines if a fallback should be used after a remote call fails.

        Args:
            fallback: The RelayFallback instance.
            error: The LLMAPIError encountered during the remote call.

        Returns:
            bool: True if the fallback should be engaged.
        """
        from ai.modules.server.relay_fallback import connect_failure
        return not error.partial and fallback.enabled and bool(fallback.model) and connect_failure(error)

    def _stream_with_fallback(self, fallback, remote, original, images, options):
        """
        Handles streaming with fallback logic. Attempts remote stream, and if it fails,
        switches to local fallback stream.

        Args:
            fallback: The RelayFallback instance.
            remote: The generator yielding chunks from the remote server.
            original: The original messages list before potential remote modifications.
            images: The list of images provided.
            options: The request options.

        Yields:
            Union[str, Dict[str, Any]]: Chunks of text content.
        """
        try:
            yield from remote
        except LLMAPIError as e:
            if not self._falls_back(fallback, e):
                raise
            yield from self._chat_locally(fallback, str(e), original, images, True, options)

    def _chat_locally(self, fallback, reason: str, messages, images, stream: bool, options):
        """
        Answers with the relay's local fallback model; its events reach this model's listeners.

        Args:
            fallback: The RelayFallback instance.
            reason: The reason the fallback was triggered.
            messages: The messages to send to the local model.
            images: The images to send to the local model.
            stream: Whether the response should be streamed.
            options: The request options.

        Returns:
            Union[str, Dict[str, Any], Generator[Union[str, Dict[str, Any]], None, None]]: 
            The final text response, a dictionary response, or a generator yielding chunks.
        """
        try:
            local = fallback.local_model()
        except Exception as e:
            raise LLMAPIError(_t("error.fallback_load_failure", reason=reason, model=fallback.model, e=e), provider=PROVIDER) from e
        if images and not getattr(local, "supports_vision", False):
            raise LLMAPIError(_t("error.fallback_image_unsupported", reason=reason, model=fallback.model), provider=PROVIDER)
        local.listeners = self.listeners
        local.stop_generation_event = self.stop_generation_event
        local.system_prompt = self.system_prompt
        messages, trimmed = self._fit_local_context(local, messages)
        fallback.record(reason)
        import socket
        from ai.modules.server.relay_fallback import notify_fallback
        notify_fallback({"relay": fallback.relay_url, "model": fallback.loaded_key or fallback.model,
                         "reason": reason, "host": socket.gethostname(), "trimmed": trimmed})
        result = local.chat(messages, images or [], stream, options)
        if not stream or isinstance(result, (str, dict)):
            fallback.touch()
            return result

        def relay_tokens():
            try:
                yield from result
            finally:
                fallback.touch()
        return relay_tokens()

    @staticmethod
    def _fit_local_context(local, messages):
        """
        The messages cut to the local model's context (usually smaller than the server's).

        Args:
            local: The local LLM instance.
            messages: The list of messages to fit.

        Returns:
            tuple[List[Dict[str, str]], int]: A tuple containing the fitted messages and the count of dropped messages.
        """
        from ai.modules.server.relay_fallback import estimate_tokens, fit_messages
        info = getattr(local, "token_info_count", None)
        window = int(getattr(info, "max_context_window", 0) or 0)
        if window <= 0:
            return messages, 0
        options = getattr(local, "options", None) or {}
        reserve = int(options.get("max_new_tokens") or getattr(info, "max_output_tokens", 0) or 1024)
        counter = getattr(local, "get_message_tokens", None)

        def count(items):
            if callable(counter):
                try:
                    return int(counter(items))
                except Exception:
                    pass
            return estimate_tokens(items)
        fitted, dropped = fit_messages(messages, window - reserve, count)
        if dropped:
            func.out(_t("warn.context_trimmed", PROVIDER=PROVIDER, dropped=dropped, window=window), level="WARNING")
        return fitted, dropped

    def _chat_remote(self, messages: List[Dict[str, str]], images=[], stream: bool = True, options={}) -> Union[str, Dict[str, Any], Generator[Union[str, Dict[str, Any]], None, None]]:
        """
        Executes a chat completion request directly to the custom backend endpoint.

        Args:
            messages: A list of message dictionaries containing conversation history.
            images: Images for the last user message (PIL images, file paths or data URLs), sent
                as data URLs; the server answers 400 if its model cannot read images.
            stream: If True, returns a generator for streaming responses; otherwise, returns the full response string.
            options: Additional options dictionary passed to the backend.

        Returns:
            Union[str, Dict[str, Any], Generator[Union[str, Dict[str, Any]], None, None]]: 
            The final text response, a dictionary response, or a generator yielding chunks.
        """
        self.stop_generation_event.clear()
        
        # Dynamic system prompt override sync matching original behavior
        injected_system_prompt = False
        for m in messages:
            if m.get('role') == 'system':
                self.system_prompt = m.get('content')
                injected_system_prompt = True
                break
        
        if not injected_system_prompt and self.system_prompt:
            messages.insert(0, {"role": "system", "content": self.system_prompt})
        if images:
            messages = self._attach_images(messages, images)

        # Construct payload targeting the backend ChatCompletionRequest schema
        payload = {
            "model": self.server_model,
            "system_prompt_content": self.system_prompt,
            "stream": stream,
            "session_id": self.session_id,
            "session_folder": self.session_folder,
            "messages": messages
        }
        if self.on_busy:
            payload["on_busy"] = self.on_busy
        payload["client"] = self.client_info()
        payload.update(self.request_sampling(options))

        if stream:
            return self._run_streaming_chat(payload)
        return self._run_sync_chat(payload)

    @staticmethod
    def client_info() -> Dict[str, str]:
        """
        This machine and what this process is doing, shown in the server's activity line.

        Returns:
            Dict[str, str]: A dictionary containing host and activity information.
        """
        import socket
        info = {"host": socket.gethostname()}
        activity = ProcessManager.get_state("activity")
        if activity and activity not in ("starting", "ready", "online", "running"):
            info["activity"] = activity
        return info

    # Keys only a whole model config has (ModelParams.to_dict()), never a per-request override.
    _CONFIG_ONLY_KEYS = ("num_ctx", "max_length", "do_sample", "quantization_bits", "use_system_prompt")

    @classmethod
    def request_sampling(cls, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        This request's sampling settings as server fields (temperature, top_p, top_k, max_tokens);
        the server applies them over its model config for this request only.

        Args:
            options: A dictionary potentially holding sampling parameters.

        Returns:
            Dict[str, Any]: A dictionary containing request-specific sampling overrides.
        """
        if not options or any(key in options for key in cls._CONFIG_ONLY_KEYS):
            return {}
        fields = {key: options[key] for key in ("temperature", "top_p", "top_k")
                  if isinstance(options.get(key), (int, float)) and not isinstance(options.get(key), bool)}
        max_tokens = options.get("max_tokens", options.get("max_new_tokens"))
        if isinstance(max_tokens, int) and not isinstance(max_tokens, bool):
            fields["max_tokens"] = max_tokens
        return fields

    MAX_IMAGES = 4  # the server's per-message limit (schemas.MAX_IMAGES_PER_MESSAGE)

    def _attach_images(self, messages: List[Dict[str, Any]], images: list) -> List[Dict[str, Any]]:
        """
        A copy of ``messages`` whose last user message carries ``images`` as data URLs (the
        server reads images only from the last message, when it is the user's).

        Args:
            messages: The original list of message dictionaries.
            images: The list of image objects/paths to attach.

        Returns:
            List[Dict[str, Any]]: The modified list of messages with images attached.

        Raises:
            ValueError: If more images than the server accepts, or no user message to carry them.
        """
        if len(images) > self.MAX_IMAGES:
            raise ValueError(_t("error.image_limit_exceeded", MAX_IMAGES=self.MAX_IMAGES, images=len(images)))
        index = next((i for i in range(len(messages) - 1, -1, -1) if messages[i].get("role") == "user"), None)
        if index is None:
            raise ValueError(_t("error.no_user_message_for_images"))
        if index != len(messages) - 1:
            func.log(f"[{PROVIDER}] The last message is not the user's: the server will ignore its images.", level="WARN")
        messages = list(messages)
        messages[index] = {**messages[index], "images": [self.image_to_data_url(img) for img in images]}
        return messages

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        """
        Like ``raise_for_status``, but the message carries the server's reason (FastAPI ``detail``)
        instead of only "Client error '404 Not Found' for url ...". Still an HTTPStatusError, so
        retry decisions keep working from its status code.

        Args:
            response: The httpx.Response object from the server.

        Raises:
            httpx.HTTPStatusError: If the response status indicates an error.
        """
        if not response.is_error:
            return
        detail = None
        try:
            response.read()  # a streamed response has no body loaded yet
            body = response.json()
            detail = body.get("detail") if isinstance(body, dict) else None
        except Exception:
            pass
        if isinstance(detail, list):  # 422 validation errors
            detail = "; ".join(str(d.get("msg", d)) if isinstance(d, dict) else str(d) for d in detail)
        message = _t("error.http_status_base", status_code=response.status_code, reason_phrase=response.reason_phrase)
        if detail:
            message += f": {detail}"
            if response.status_code == 404 and "not found" in str(detail).lower() and "model" in str(detail).lower():
                message += (" " + _t("error.http_model_config_hint"))
        raise httpx.HTTPStatusError(message, request=response.request, response=response)

    def _timeout(self) -> httpx.Timeout:
        """
        Creates and returns an httpx.Timeout object based on the configured retry policy.

        Returns:
            httpx.Timeout: The configured timeout object.
        """
        return httpx.Timeout(self.retry_policy.timeout, connect=self.retry_policy.connect_timeout)

    def _run_sync_chat(self, payload: Dict[str, Any]) -> str:
        """
        Sends a non-streaming request and returns the full response text.

        Args:
            payload: The request payload containing chat parameters.

        Returns:
            str: The complete text response from the LLM.

        Raises:
            LLMAPIError: If the server cannot be reached or answers with an error.
        """
        def request():
            with httpx.Client(timeout=self._timeout()) as client:
                response = client.post(self.endpoint, json=payload)
                self._raise_for_status(response)
                return response.json()

        try:
            data = call_with_retry(request, self.retry_policy, PROVIDER, self.stop_generation_event)
            if isinstance(data, dict) and isinstance(data.get("notice"), dict):
                from ai.modules.server.relay_fallback import notify_fallback
                notify_fallback(data["notice"], log_unheard=True)
            final_text = data["choices"][0]["message"]["content"] or ""
        except LLMAPIError as e:
            func.error(f"[{PROVIDER}] {e.user_message()}")
            raise
        except (KeyError, IndexError, TypeError, ValueError) as e:
            err = LLMAPIError(_t("error.unexpected_response", endpoint=self.endpoint, e=e), provider=PROVIDER)
            func.error(f"[{PROVIDER}] {err.user_message()}")
            raise err from e
        finally:
            self.trigger(BaseModel.STREAMING_FINISHED_EVENT)

        self.trigger("token", final_text)
        return final_text

    def _open_stream(self, payload: Dict[str, Any]) -> Generator[str, None, None]:
        """
        One streaming request: yields content chunks from the server's SSE lines.

        Args:
            payload: The request payload containing chat parameters.

        Yields:
            str: A chunk of text content received from the stream.

        Raises:
            LLMAPIError: If the server reports an error in-band during streaming.
        """
        with httpx.stream("POST", self.endpoint, json=payload, timeout=self._timeout()) as response:
            self._raise_for_status(response)
            for line in response.iter_lines():
                if self.stop_generation_event.is_set():
                    return
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()  # Strip out 'data: ' prefix
                if data_str == "[DONE]":
                    return
                try:
                    chunk_data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                if isinstance(chunk_data, dict) and isinstance(chunk_data.get("notice"), dict):
                    # The server answered with its own fallback model: pass the notice on.
                    from ai.modules.server.relay_fallback import notify_fallback
                    notify_fallback(chunk_data["notice"], log_unheard=True)
                    continue
                if isinstance(chunk_data, dict) and chunk_data.get("error"):
                    # The server failed mid-generation and reports it in-band.
                    raise LLMAPIError(_t("error.server_stream_error", chunk_data=chunk_data['error']), provider=PROVIDER)
                try:
                    content = chunk_data["choices"][0]["delta"].get("content", "")
                except (KeyError, IndexError, TypeError, AttributeError):
                    continue
                if content:
                    yield content

    # Streams of this process sent but without a first token yet: queued on the server behind
    # another generation, or the server still reading the prompt. Shown by ``ai ps``.
    _waiting_lock = threading.Lock()
    _waiting = 0

    @classmethod
    def _set_waiting(cls, change: int) -> None:
        """
        Updates the internal counter tracking if the process is waiting for a server response.

        Args:
            change: The amount to increment or decrement the waiting count.
        """
        with cls._waiting_lock:
            cls._waiting = max(0, cls._waiting + change)
            waiting = cls._waiting
        try:
            ProcessManager.set_state("waiting", "server" if waiting else "")
        except Exception:
            pass

    def _run_streaming_chat(self, payload: Dict[str, Any]) -> Generator[str, None, None]:
        """
        Handles streaming lines from the custom FastAPI server.

        Args:
            payload: The request payload containing chat parameters.

        Yields:
            str: A chunk of text content as it is received from the stream.

        Raises:
            LLMAPIError: If the server cannot be reached, answers with an error status,
                or reports an error in the stream.
        """
        full_content = ""
        waiting = True
        self._set_waiting(1)
        try:
            for content in stream_with_retry(lambda: self._open_stream(payload), self.retry_policy,
                                             PROVIDER, self.stop_generation_event):
                if waiting:
                    waiting = False
                    self._set_waiting(-1)
                full_content += content
                self.trigger("token", content)
                yield content
        except LLMAPIError as e:
            e.partial = e.partial or bool(full_content)
            func.error(f"[{PROVIDER}] {e.user_message()}")
            raise
        except Exception as e:
            err = wrap_error(e, PROVIDER, attempts=1, partial=bool(full_content))
            func.error(f"[{PROVIDER}] {err.user_message()}")
            raise err from e
        finally:
            if waiting:
                self._set_waiting(-1)
            self.trigger(BaseModel.STREAMING_FINISHED_EVENT, full_content)

    def clean_cache(self) -> None:
        """
        Forces garbage collection to clear memory buffers.
        """
        gc.collect()