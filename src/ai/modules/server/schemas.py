import re

from pydantic import BaseModel, Field, field_validator
from typing import List, Literal, Optional, Dict, Any
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key into a localized string.

    Args:
        key: The localization key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.schemas.{key}", **kwargs)


MAX_IMAGES_PER_MESSAGE = 4
MAX_IMAGE_BYTES = 10 * 1024 * 1024
_IMAGE_DATA_URL = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=\s]+$")


class ChatMessage(BaseModel):
    """
    Represents a single message within a chat conversation.

    Attributes:
        role (str): The role of the sender (e.g., 'user', 'assistant').
        content (str): The textual content of the message.
        images (Optional[List[str]]): Image data URLs (png, jpeg, webp, gif). Only the last
            user message's images reach the model.
    """
    role: str
    content: str
    images: Optional[List[str]] = None

    @field_validator("images")
    @classmethod
    def _check_images(cls, images):
        """
        Validates the list of images against predefined limits (count and size).

        Args:
            images: The list of image data URLs.

        Returns:
            The validated list of images, or None if the input was empty.

        Raises:
            ValueError: If the image count exceeds MAX_IMAGES_PER_MESSAGE or if any image URL is invalid or too large.
        """
        if not images:
            return None
        if len(images) > MAX_IMAGES_PER_MESSAGE:
            raise ValueError(_t("error.image_count_exceeded", MAX_IMAGES_PER_MESSAGE=MAX_IMAGES_PER_MESSAGE))
        for image in images:
            if not _IMAGE_DATA_URL.match(image):
                raise ValueError(_t("error.invalid_image_url"))
            if (len(image) - image.index(",") - 1) * 3 // 4 > MAX_IMAGE_BYTES:
                raise ValueError(_t("error.image_size_exceeded", MAX_IMAGE_BYTES=MAX_IMAGE_BYTES // (1024 * 1024)))
        return images

class ChatCompletionRequest(BaseModel):
    """
    Defines the structure for a request to generate a chat completion.

    Attributes:
        messages (List[ChatMessage]): The sequence of messages in the conversation history.
        model (Optional[str]): The name of the AI model to use.
        model_config_data (Optional[Dict[str, Any]]): Optional configuration data for the model.
        system_prompt (Optional[str]): A general system instruction prompt.
        system_prompt_filename (Optional[str]): Filename path for a system prompt.
        system_prompt_content (Optional[str]): Direct content for the system prompt.
        stream (Optional[bool]): If True, the response will be streamed.
        temperature, top_p, top_k, max_tokens: Optional sampling settings for this request only.
            They override the model config; a field left out keeps the config value.
        session_folder (Optional[str]): Directory path for session storage.
        session_id (Optional[str]): Unique identifier for the current session.
        session_title (Optional[str]): Title assigned to the current session.
    """
    messages: List[ChatMessage]
    model: Optional[str] = None
    model_config_data: Optional[Dict[str, Any]] = None
    system_prompt: Optional[str] = None
    system_prompt_filename: Optional[str] = None
    system_prompt_content: Optional[str] = None
    stream: Optional[bool] = False
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    top_p: Optional[float] = Field(None, gt=0.0, le=1.0)
    top_k: Optional[int] = Field(None, ge=0)
    max_tokens: Optional[int] = Field(None, ge=1)
    session_folder: Optional[str] = None
    session_id: Optional[str] = None
    # If the request needs another model while the loaded one is in use: "wait" (default),
    # "fail" (409) or "force" (cancel the current work; only on an explicit user request).
    on_busy: Optional[Literal["wait", "fail", "force"]] = None
    session_title: Optional[str] = None
    # Who sends it, for the server's activity line (ai ps, System page): the client machine's
    # host name and what it is doing ({"host": "think", "activity": "agent: thinking"}).
    client: Optional[Dict[str, str]] = None

class LoadModelRequest(BaseModel):
    """
    Defines the structure for requesting the loading of a specific AI model.

    Attributes:
        model (str): The configuration key of the model to load.
        on_busy (Literal["wait", "fail", "force"]): Defines the behavior if the target model is currently in use. Defaults to "wait".
    """
    model: str
    on_busy: Literal["wait", "fail", "force"] = "wait"


class UnloadModelRequest(BaseModel):
    """
    Defines the structure for requesting the unloading of an AI model or all loaded models.

    Attributes:
        model (Optional[str]): The specific model to unload. If None, all loaded models are unloaded.
    """
    model: Optional[str] = None


class UpdateSessionRequest(BaseModel):
    """
    Defines the structure for updating an existing chat session.

    Attributes:
        session_title (Optional[str]): The new title for the session (required by the /title route).
        session_content: Content to update the session with. This can be the entire session object (a dict containing a 'messages' list) or just a bare message list to replace only the 'messages'.
    """
    session_title: Optional[str] = None
    session_content: Optional[Any] = None


# --- Prompt Management Schemas ---

class Prompt(BaseModel):
    """
    Represents metadata for a stored prompt file.

    Attributes:
        filename (str): The name or path of the prompt file.
        last_updated (float): A timestamp indicating when the prompt was last modified.
    """
    filename: str
    last_updated: float

class PromptData(Prompt):
    """
    Represents the complete data structure for a prompt, including its content.

    Attributes:
        filename (str): The name or path of the prompt file.
        last_updated (float): A timestamp indicating when the prompt was last modified.
        content (str): The actual text content of the prompt.
    """
    content: str

class PromptUpdateRequest(BaseModel):
    """
    Defines the structure for updating the content of an existing prompt.

    Attributes:
        content (str): The new content to set for the prompt.
    """
    content: str

class PromptCreateRequest(BaseModel):
    """
    Defines the structure for creating a new prompt file.

    Attributes:
        prompt_path (str): The file path where the new prompt should be saved.
        content (str): The initial content for the new prompt.
    """
    prompt_path: str
    content: str