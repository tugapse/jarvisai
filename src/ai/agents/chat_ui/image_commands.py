"""
``/image`` and ``/sprite``: draw on the Brain Server from the agent chat, without asking the agent.

They run the agent tools (``generate_image``, ``make_sprite``) in a background thread, so the chat
stays usable, and print the same tool line an agent's call would. ``@file.png`` in the text is a
reference image (the character to keep, the picture to change).
"""

import os
import re
import threading
from typing import TYPE_CHECKING, Callable, List, Tuple

from ai.agents.chat_ui.renderer import GREY, RED, RESET, render_tool_line
from ai.services.locale_service import LocaleService

if TYPE_CHECKING:
    from ai.agents.chat_ui.app import AgentChatApp


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"agents.chat_ui.image_commands.{key}", **kwargs)


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
SPRITE_MODES = ("walk", "single", "table", "rig")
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


def parse_sprite(arg: str) -> dict:
    """``"table idle,run mirror a knight @hero.png"`` -> make_sprite's arguments."""
    words = arg.split()
    params: dict = {}
    if words and words[0].lower() in SPRITE_MODES:
        params["mode"] = words.pop(0).lower()
    if params.get("mode") in ("table", "rig"):
        if params["mode"] == "rig":
            from ai.core.images.rig import available
            ACTIONS = list(available())
        else:
            from ai.core.images.sprites import ACTIONS
        if words and all(a in ACTIONS for a in words[0].lower().split(",") if a):
            params["actions"] = words.pop(0).lower()
        if words and words[0].lower() == "mirror":
            params["mirror"] = True
            words.pop(0)
    description, refs = split_refs(" ".join(words))
    params["description"] = description
    if refs:
        params["ref_image"] = refs[0]
    return params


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


def sprite_command(app: "AgentChatApp", arg: str) -> None:
    params = parse_sprite(arg.strip())
    if not params.get("description"):
        app.write(_t("status.sprite_usage", GREY=GREY, RESET=RESET))
        return
    from ai.core.images.sprite_jobs import SpriteSpec
    try:
        SpriteSpec(prompt=params["description"], mode=params.get("mode", "walk"),
                   actions=params.get("actions")).check()
    except ValueError as e:
        app.write(f"{RED}{e}{RESET}")
        return
    from ai.tools.images.tools import make_sprite
    _run(app, "make_sprite", lambda: make_sprite(**params), params)
