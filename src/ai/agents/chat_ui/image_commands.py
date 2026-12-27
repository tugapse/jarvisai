"""
``/image``: draw on the Brain Server from the agent chat, without asking the agent.

Runs the agent tool (``generate_image``) in a background thread, so the chat stays usable, and
prints the same tool line an agent's call would. ``@file.png`` in the text is a reference image
(the character to keep, the picture to change).
"""

import os
import re
import threading
from typing import TYPE_CHECKING, Callable, List, Tuple

from ai.agents.chat_ui.renderer import GREY, RESET, render_tool_line
from ai.services.locale_service import LocaleService

if TYPE_CHECKING:
    from ai.agents.chat_ui.app import AgentChatApp


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"agents.chat_ui.image_commands.{key}", **kwargs)


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
_MENTION_RE = re.compile(r"(?<!\S)@(\S+)")


def split_refs(text: str) -> Tuple[str, List[str]]:
    """``"a fox @fox.png"`` -> ``("a fox", ["fox.png"])``: image files that exist become references."""
    refs: List[str] = []

    def take(match: re.Match) -> str:
        path = match.group(1).rstrip(".,;:!?)")
        if path.lower().endswith(IMAGE_EXTENSIONS) and os.path.isfile(path):
            refs.append(path)
            return ""
        return match.group(0)
    prompt = " ".join(_MENTION_RE.sub(take, text).split())
    return prompt, refs


def _run(app: "AgentChatApp", tool: str, call: Callable[[], dict], params: dict) -> None:
    """Runs ``call`` in a thread and writes its tool line when it ends."""
    app.write(f"  {GREY}{_t('status.drawing', tool=tool)}{RESET}")

    def work() -> None:
        try:
            result = call()
        except Exception as e:  # a tool returns FAILED itself; this is a bug or a broken install
            result = {"status": "FAILED", "error": str(e)}

        def finish() -> None:
            app.write(render_tool_line(tool, params, result, has_result=True))
            app.invalidate()
        loop = getattr(app, "loop", None)
        if loop is not None:
            try:
                loop.call_soon_threadsafe(finish)
                return
            except RuntimeError:
                pass
        finish()

    threading.Thread(target=work, daemon=True, name=f"chat-{tool}").start()


def image_command(app: "AgentChatApp", arg: str) -> None:
    prompt, refs = split_refs(arg.strip())
    if not prompt:
        app.write(_t("status.image_usage", GREY=GREY, RESET=RESET))
        return
    from ai.tools.images.tools import generate_image
    params = {"prompt": prompt, **({"ref_images": refs} if refs else {})}
    _run(app, "generate_image", lambda: generate_image(**params), params)
