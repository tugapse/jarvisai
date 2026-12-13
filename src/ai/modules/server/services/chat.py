from pathlib import Path
import asyncio
import contextvars
import functools
import os
import json
import threading
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

import ai.functions as func
from ai.modules.server.relay_fallback import fallback_notices, notice_text, set_fallback_notifier
from ai.modules.server.services.client_access import client_label
from ai.modules.server.brain_hub import BrainHub, ModelLease, ON_BUSY_WAIT
from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
from ai.modules.server.schemas import ChatCompletionRequest
from ai.services.prompt_loader import PromptLoader
from ai.tools.tool_registry import ToolRegistry
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.chat.{key}", **kwargs)


_END_OF_STREAM = object()  # next() default: the model's chunk generator is exhausted

# Requests from this machine's CLI (chat, agents, knowledge sent to the local server; see
# ai.services.local_server) use this session folder. Their history is kept apart, in
# ``<root>/sessions/cli/``, so it never shows up among the web client's sessions.
CLI_SESSION_FOLDER = "cli"


def cli_session_root(session_root_dir: Path) -> Path:
    """
    Determines the root directory for CLI chat sessions.

    This path is sibling to the main server session root directory.

    Args:
        session_root_dir: The root directory where server sessions are stored.

    Returns:
        The resolved Path object for the CLI session root.
    """
    return Path(session_root_dir).resolve().parent / CLI_SESSION_FOLDER


def move_legacy_cli_sessions(session_root_dir: Path) -> None:
    """
    Migrates older CLI session history from the legacy server session folder structure
    to the new, dedicated CLI session folder structure.

    Args:
        session_root_dir: The root directory of the server sessions.
    """
    old = Path(session_root_dir) / CLI_SESSION_FOLDER
    if not old.is_dir():
        return
    new = cli_session_root(session_root_dir)
    try:
        new.mkdir(parents=True, exist_ok=True)
        for item in old.iterdir():
            target = new / item.name
            if not target.exists():
                item.rename(target)
        if not any(old.iterdir()):
            old.rmdir()
    except OSError as e:
        func.log(f"Server: could not move CLI sessions from {old} to {new}: {e}", level="WARN")


def _close_quietly(chunks) -> None:
    """Closes an engine's chunk generator; one still running in a worker closes when it finishes."""
    close = getattr(chunks, "close", None)
    if close is None:
        return
    try:
        close()
    except ValueError:
        pass  # "generator already executing": its worker drops the last reference, which closes it
    except Exception as e:
        func.debug(f"Closing an abandoned model stream failed: {e}")


class ChatSessionRouter:
    """
    Manages the routing and identification of chat sessions.

    This class is responsible for determining the correct directory and file path
    for a given chat session based on the request parameters and global configuration.
    """
    def __init__(self, session_root_dir: Path, config: Dict[str, Any]):
        """
        Initializes the ChatSessionRouter.

        Args:
            session_root_dir: The root directory where all chat sessions are stored.
            config: Global configuration dictionary.
        """
        self.session_root_dir = Path(session_root_dir).resolve()
        self.cli_root_dir = cli_session_root(self.session_root_dir)
        self.config = config or {}

    def build_session_path(self, request: ChatCompletionRequest) -> tuple[Path, Path, str]:
        """
        Determines the full path and ID for the target session.

        Args:
            request: The ChatCompletionRequest containing session details.

        Returns:
            A tuple containing:
            - session_dir: The directory where the session file resides.
            - session_file: The full Path object to the session JSON file.
            - target_session_id: The determined ID of the session.
        """
        session_dir = self.session_root_dir
        if request.session_folder == CLI_SESSION_FOLDER:
            # Not under the web sessions root: the web client lists that folder recursively.
            session_dir = self.cli_root_dir
        elif request.session_folder:
            session_dir = session_dir / request.session_folder

        os.makedirs(session_dir, exist_ok=True)
        target_session_id = request.session_id or self.config.get(
            "ACTIVE_SESSION", "default"
        )
        session_file = session_dir / f"{target_session_id}.json"
        return session_dir, session_file, target_session_id

    def route_memory(
        self,
        brain_hub: BrainHub,
        request: ChatCompletionRequest,
        session_file: Path,
        target_session_id: str,
    ):
        """
        Routes the memory context to the specified session file within the BrainHub.

        Args:
            brain_hub: The BrainHub instance responsible for memory management.
            request: The chat request containing session metadata.
            session_file: The path to the session file.
            target_session_id: The ID of the session being routed to.
        """
        brain_hub.route_memory(
            str(session_file),
            session_title=getattr(request, "session_title", None),
            session_id=target_session_id,
            session_folder=getattr(request, "session_folder", None),
        )
        func.debug(
            f"BrainHub memory routed to session: {target_session_id} in {getattr(request, 'session_folder', 'root')}"
        )


class ChatMessageFormatter:
    """
    Utility class for formatting raw message objects into a standardized list
    suitable for LLM API calls.
    """
    @staticmethod
    def format_messages(messages: List[Any]) -> tuple[List[Dict[str, str]], str]:
        """
        Converts a list of message objects into a list of dictionaries and extracts the last user message content.

        Args:
            messages: A list of message objects (expected to have role and content attributes).

        Returns:
            A tuple containing:
            - formatted_messages: A list of dictionaries in the format [{"role": str, "content": str}].
            - last_user_message: The content string of the last message sent by the user.
        """
        formatted_messages = [{"role": m.role, "content": m.content} for m in messages]
        last_user_message = (
            formatted_messages[-1]["content"] if formatted_messages else "N/A"
        )
        return formatted_messages, last_user_message


class ChatResponseHandler:
    """
    Handles the execution and formatting of the LLM response, supporting both
    streaming and non-streaming modes.
    """
    def __init__(self, brain_hub: BrainHub):
        """
        Initializes the ChatResponseHandler.

        Args:
            brain_hub: The BrainHub instance used to interact with the LLM and manage history.
        """
        self.brain_hub = brain_hub

    def _llm_for(self, context: str, lease: Optional[ModelLease] = None):
        """
        The engine to generate with: the model ``lease`` holds (several models may be loaded),
        else the most recently used one.

        Args:
            context: A string describing the context (e.g., "streaming", "non-streaming").

        Raises:
            HTTPException: If no model is loaded, returning a 503 Service Unavailable.
        """
        llm = lease.llm if lease is not None and lease.llm is not None else self.brain_hub.orchestrator.llm
        if llm is None:
            func.error(_t("error.llm_not_initialized", context=context))
            raise HTTPException(status_code=503, detail=_t("error.llm_not_initialized_generic"))
        return llm

    async def stream_response(
        self, formatted_messages: List[Dict[str, str]], options: Optional[Dict[str, Any]] = None,
        images: Optional[list] = None, lease: Optional[ModelLease] = None,
    ) -> StreamingResponse:
        """
        Generates a streaming HTTP response by calling the LLM in streaming mode.

        The response yields Server-Sent Events (SSE) data chunks. After completion,
        it saves the full assistant response to the history.

        Args:
            formatted_messages: The list of messages to send to the LLM.
            options: Optional generation options (e.g., temperature, top_p).
            images: Optional list of PIL Image objects for multimodal input.
            lease: The model lease of this request; released when the stream ends or is dropped.

        Returns:
            A StreamingResponse object configured for text/event-stream.
        """
        func.debug("Initiating streaming response for chat completion.")
        llm = self._llm_for("streaming", lease)

        # Calls answered by the relay's local fallback model: sent to the client as "notice" events.
        notices: List[Dict[str, Any]] = []
        context = contextvars.copy_context()
        context.run(set_fallback_notifier, notices.append)

        async def in_context(fn, *args, **kwargs):
            # Like asyncio.to_thread, in the context that holds this stream's notice listener.
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, functools.partial(context.run, fn, *args, **kwargs))

        def notice_events():
            while notices:
                notice = notices.pop(0)
                notice.setdefault("text", notice_text(notice))
                yield f"data: {json.dumps({'notice': notice})}\n\n"

        async def event_generator():
            chunks, finished = None, False
            try:
                # The engine call and every next() block until the model produces (prompt
                # processing can take seconds): they run in a worker thread so the event loop keeps
                # serving other requests (health, stats, other chats) meanwhile.
                raw_output = await in_context(
                    llm.chat,
                    formatted_messages, images=images or None, stream=True, options=options or {}
                )
                func.debug("Streaming response generator started.")
                completed_response = ""

                # A whole reply (text, or an action dict) is one chunk; iterating a dict would send its keys.
                chunks = iter([raw_output]) if isinstance(raw_output, (str, dict)) else iter(raw_output)
                while True:
                    chunk = await in_context(next, chunks, _END_OF_STREAM)
                    for event in notice_events():
                        yield event
                    if chunk is _END_OF_STREAM:
                        finished = True
                        break
                    if chunk:
                        # An action dict (the engine caught a tool call) goes out as its tool call
                        # text, which the client parses back, not as a Python repr.
                        text = ToolRegistry.as_text(chunk)
                        completed_response += text
                        payload = {"choices": [{"delta": {"content": text}}]}
                        yield f"data: {json.dumps(payload)}\n\n"
                        func.debug(f"Streamed chunk: '{text[:50]}...'")

                func.debug("Streaming response completed.")
                self.brain_hub.add_history_message("assistant", completed_response)
                self.brain_hub.save_history_to_json(self.brain_hub.history_file)
                func.debug("Assistant response saved to history.")
                yield "data: [DONE]\n\n"

            except Exception as e:
                func.error(_t("error.streaming_error", e=e))
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
            finally:
                if chunks is not None and not finished:
                    # Client gone mid-stream: stop the generation (unless other work shares the
                    # model), and close the engine generator off the event loop (closing can block:
                    # HF joins its generation thread for up to 5 s).
                    if lease is not None:
                        self.brain_hub.stop_generation_for(lease)
                    threading.Thread(target=_close_quietly, args=(chunks,), daemon=True).start()
                if lease is not None:
                    lease.release()

        generator = event_generator()
        if lease is not None:
            BrainHub.release_with(generator, lease)  # a stream that never starts still frees the model
        return StreamingResponse(generator, media_type="text/event-stream")

    def non_stream_response(self, formatted_messages: List[Dict[str, str]], options: Optional[Dict[str, Any]] = None,
                            images: Optional[list] = None, lease: Optional[ModelLease] = None):
        """
        Generates a standard, non-streaming HTTP response by calling the LLM synchronously.

        The full response is returned immediately, and the assistant's reply is saved to history.

        Args:
            formatted_messages: The list of messages to send to the LLM.
            options: Optional generation options (e.g., temperature, top_p).
            images: Optional list of PIL Image objects for multimodal input.
            lease: The model lease of this request: it generates on that model.

        Returns:
            A dictionary representing the final chat completion response structure.
        """
        func.debug("Initiating non-streaming response for chat completion.")
        llm = self._llm_for("non-streaming", lease)

        notices: List[Dict[str, Any]] = []
        with fallback_notices(notices.append):
            raw_output = llm.chat(
                formatted_messages, images=images or None, stream=False, options=options or {}
            )
            # Engines return text, an action dict (a tool call they caught) or a generator of either.
            if isinstance(raw_output, (str, dict)):
                response_text = ToolRegistry.as_text(raw_output)
            else:
                response_text = "".join(ToolRegistry.as_text(chunk) for chunk in raw_output if chunk)

        func.debug(f"Non-streaming response received: '{response_text[:100]}...'")
        self.brain_hub.add_history_message("assistant", response_text)
        self.brain_hub.save_history_to_json(self.brain_hub.history_file)
        func.debug("Assistant response saved to history.")

        result = {"choices": [{"message": {"role": "assistant", "content": response_text}}]}
        if notices:
            # Calls answered by the relay's local fallback model (the last one says it all).
            result["notice"] = dict(notices[-1], text=notice_text(notices[-1]))
        return result


class ChatService:
    """
    High-level chat orchestration service.

    This service manages the entire lifecycle of a chat interaction:
    routing memory to the correct session, resolving the appropriate model and system prompt,
    feeding messages to the LLM, and handling the final streaming or synchronous response.
    """

    def __init__(
        self, brain_hub: BrainHub, session_root_dir: Path, config: Dict[str, Any]
    ):
        """
        Initializes the ChatService.

        Args:
            brain_hub: The BrainHub instance managing models and memory.
            session_root_dir: The root directory for session storage.
            config: Global configuration settings.
        """
        self.brain_hub = brain_hub
        self.session_router = ChatSessionRouter(session_root_dir, config)
        self.message_formatter = ChatMessageFormatter()
        self.response_handler = ChatResponseHandler(brain_hub)

    def _resolve_system_prompt(self, system_prompt: Optional[str]) -> Optional[str]:
        """
        Resolves the system prompt content, supporting both direct text and file/template references.

        If the prompt is empty, an empty string is returned. If it references a file or template,
        PromptLoader attempts to load it. If loading fails or the content is empty, the literal
        prompt text is used.

        Args:
            system_prompt: The raw system prompt string, which may contain references.

        Returns:
            The fully resolved system prompt content as a string, or None if the input was None.
        """
        if not system_prompt:
            return ""

        # Attempt file/template resolution for system prompt references.
        func.debug(f"Resolving system prompt reference: '{system_prompt}'")
        resolved_content = PromptLoader.load_system_prompt(
            self.brain_hub.config, system_prompt
        )
        if resolved_content and resolved_content.strip():
            func.debug(
                f"System prompt resolved successfully; content length={len(resolved_content)}"
            )
            return resolved_content

        func.debug(
            f"PromptLoader did not resolve '{system_prompt}' to a file; using literal prompt text."
        )
        return system_prompt

    def _agent_running_on(self, model_id: Optional[str]) -> bool:
        """
        Checks if an agent run is currently holding the specified model ID.

        Args:
            model_id: The ID of the model to check for active agent runs.

        Returns:
            True if an agent run is active on the model, False otherwise.
        """
        running_on = getattr(self.brain_hub, "agent_running_on", None)
        if callable(running_on):
            return bool(running_on(model_id))
        return bool(getattr(self.brain_hub, "agent_running", False))

    def _ensure_no_agent_run(self, model_id: Optional[str]):
        """
        Raises an HTTP exception if an agent run is already using the specified model.

        Args:
            model_id: The ID of the model to check.

        Raises:
            HTTPException: If an agent run is in progress on the model.
        """
        if self._agent_running_on(model_id):
            raise HTTPException(status_code=409, detail=_t("error.agent_run_in_progress"))

    def _resolve_brain(self, request: ChatCompletionRequest):
        """
        Resolves the brain/model for the chat session based on the request parameters.

        This method determines the model ID, resolves the system prompt, and instructs
        the BrainHub to load the necessary brain configuration before inference.

        Args:
            request: The ChatCompletionRequest containing model and prompt specifications.

        Returns:
            The ModelLease the caller must release when the generation ends.

        Blocks while a swap waits for the loaded model to be free: call it off the event loop.
        """

        requested_model_file: str | Any = (
            (getattr(request, "model", "default") or "default").strip().lower()
        )
        system_prompt: Any | str = getattr(request, "system_prompt_content", "")
        resolved_system_prompt: str | None = self._resolve_system_prompt(system_prompt)
        model_config_data = getattr(request, "model_config_data", None)

        try:
            lease = self.brain_hub.acquire(
                model_id=requested_model_file,
                system_prompt=resolved_system_prompt,
                model_config_data=model_config_data,
                on_busy=getattr(request, "on_busy", None) or ON_BUSY_WAIT,
                client=client_label(getattr(request, "client", None)),
            )
        except ModelNotFoundError as e:
            func.error(str(e))
            raise HTTPException(status_code=404, detail=str(e))
        except ModelBusyError as e:
            func.out(str(e))
            raise HTTPException(status_code=409, detail=str(e))
        except ModelLoadError as e:
            func.error(str(e))
            raise HTTPException(status_code=500, detail=str(e))
        if self._agent_running_on(lease.model_id):  # started while we waited for a swap
            lease.release()
            raise HTTPException(status_code=409, detail=_t("error.agent_run_in_progress"))
        return lease

    def _decode_images(self, image_urls: List[str], lease: Optional[ModelLease] = None) -> list:
        """
        Decodes base64 image URLs into PIL Image objects.

        Raises:
            HTTPException: If the model associated with the lease does not support vision,
                            or if any image fails to decode.

        Args:
            image_urls: A list of base64 data URLs.
            lease: The model lease to check for vision support.

        Returns:
            A list of PIL Image objects.
        """
        import base64
        import io

        if lease is not None and lease.llm is not None:
            llm, model_id = lease.llm, lease.model_id
        else:
            llm, model_id = self.brain_hub.orchestrator.llm, self.brain_hub.current_model_id
        if not getattr(llm, "supports_vision", False):
            raise HTTPException(status_code=400,
                                detail=_t("error.model_cannot_read_images", current_model_id=model_id))
        from PIL import Image

        images = []
        for url in image_urls:
            try:
                image = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
                image.load()
                images.append(image)
            except Exception as e:
                raise HTTPException(status_code=400, detail=_t("error.invalid_image", e=e))
        return images

    @staticmethod
    def generation_options(request) -> Dict[str, Any]:
        """
        Converts request sampling settings into engine-specific options.

        It sets both 'max_tokens' and 'max_new_tokens' to accommodate different engine requirements.

        Args:
            request: The ChatCompletionRequest object containing sampling parameters.

        Returns:
            A dictionary of options to pass to the LLM engine.
        """
        options: Dict[str, Any] = {}
        for field in ("temperature", "top_p", "top_k"):
            value = getattr(request, field, None)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                options[field] = value
        max_tokens = getattr(request, "max_tokens", None)
        if isinstance(max_tokens, int) and not isinstance(max_tokens, bool):
            options["max_tokens"] = options["max_new_tokens"] = max_tokens
        return options

    async def chat_completion(self, request: ChatCompletionRequest, viewer=None):
        """
        Main entry point for handling chat completion requests.

        This orchestrates the entire chat flow: memory routing, brain resolution,
        message formatting, and finally, calling the appropriate response handler
        (streaming or non-streaming).

        Args:
            request: The ChatCompletionRequest containing all necessary input data.
            viewer: An optional viewer object used for session permission checks.

        Returns:
            Either a StreamingResponse (if stream=True) or a dictionary (if stream=False).

        Raises:
            HTTPException: If the BrainHub or LLM is not initialized (503), or if
                            inference fails (500).
        """
        func.debug(
            f"Chat completion request received. Stream: {getattr(request, 'stream', False)}, Model: {getattr(request, 'model', 'default')}"
        )

        if self.brain_hub is None:
            func.error(_t("error.orchestrator_not_initialized"))
            raise HTTPException(status_code=503, detail=_t("error.orchestrator_not_initialized_generic"))

        self._ensure_no_agent_run(self._requested_model(request))
        _, session_file, target_session_id = self.session_router.build_session_path(
            request
        )
        exists = Path(session_file).is_file()
        if viewer is not None and not viewer.can_write(self._session_owner(session_file) if exists else None, exists):
            # An unpaired browser may only continue the sessions it created.
            raise HTTPException(status_code=403, detail=_t("error.session_not_paired"))
        self.session_router.route_memory(
            self.brain_hub, request, session_file, target_session_id
        )
        if viewer is not None and viewer.owner and not self.brain_hub.history.get("owner"):
            self.brain_hub.history["owner"] = viewer.owner   # saved with the next message

        # Off the event loop: a swap may wait for running generations, which the loop drives.
        lease = await asyncio.to_thread(self._resolve_brain, request)
        try:
            return await self._complete(request, lease)
        except BaseException:
            if not getattr(lease, "detached", False):
                lease.release()
            raise

    @staticmethod
    def _requested_model(request) -> str:
        """
        Determines the canonical model key requested by the client.

        Args:
            request: The ChatCompletionRequest object.

        Returns:
            The model key string used internally by BrainHub.
        """
        config = getattr(request, "model_config_data", None)
        if isinstance(config, dict) and config.get("model_name"):
            return BrainHub.model_key(config["model_name"])
        return BrainHub.model_key(getattr(request, "model", None) or "default")

    @staticmethod
    def _session_owner(session_file) -> Optional[str]:
        """
        Reads the owner ID from a session JSON file.

        Args:
            session_file: The path to the session JSON file.

        Returns:
            The owner ID string, or None if the file cannot be read or the owner is missing.
        """
        try:
            with open(session_file, "r", encoding="utf-8") as f:
                return (json.load(f) or {}).get("owner")
        except Exception:
            return None

    async def _complete(self, request: ChatCompletionRequest, lease: ModelLease):
        """
        Runs the chat turn on the model held by ``lease`` (released by the caller on error).

        This method handles message preparation, history logging, and delegates to the
        streaming or non-streaming response handler.

        Args:
            request: The ChatCompletionRequest containing all necessary input data.
            lease: The ModelLease acquired for this request, which must be released upon completion or error.

        Returns:
            The StreamingResponse or dictionary result from the response handler.
        """
        # Remember what this session used, so a client can restore it (saved with the next message).
        self.brain_hub.history["model"] = lease.model_id or self.brain_hub.current_model_id
        self.brain_hub.history["system_prompt"] = getattr(request, "system_prompt_content", None)

        messages = getattr(request, "messages", [])
        formatted_messages, last_user_message = self.message_formatter.format_messages(
            messages
        )
        last = messages[-1] if messages else None
        image_urls = list(getattr(last, "images", None) or []) if getattr(last, "role", "") == "user" else []
        images = self._decode_images(image_urls, lease) if image_urls else None

        func.debug(f"Adding user message to history: '{last_user_message[:100]}...'")
        self.brain_hub.add_history_message("user", last_user_message, images=image_urls or None)
        options = self.generation_options(request)
        if getattr(request, "stream", False):
            return await self.response_handler.stream_response(formatted_messages, options, images, lease=lease)

        def generate():
            # The worker thread owns the lease: it is released when the generation really ends,
            # even if this request is cancelled while waiting for it.
            with lease:
                return self.response_handler.non_stream_response(formatted_messages, options, images, lease=lease)

        try:
            # Off the event loop: generating takes seconds to minutes, and the loop must keep
            # serving other requests (health, stats, other chats) meanwhile.
            return await asyncio.shield(asyncio.ensure_future(asyncio.to_thread(generate)))
        except asyncio.CancelledError:
            lease.detached = True  # still held by generate(); the caller must not release it
            raise
        except HTTPException:
            raise
        except Exception as e:
            func.error(_t("error.inference_error", e=e))
            raise HTTPException(status_code=500, detail=str(e))