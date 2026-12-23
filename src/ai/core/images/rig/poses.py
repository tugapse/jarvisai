"""
The poses of every action, read from the action files (see ``actions``): the system's in this
package, the user's in ``<user>/sprites/actions``. ``ACTIONS`` and ``DEFAULT_ACTIONS`` are the
system's; ``available()`` adds the user's.
"""

from typing import Dict, List, Optional

from ai.core.images.rig.actions import Action, default_actions, load_actions
from ai.core.images.rig.skeleton import Pose

_SYSTEM = load_actions(user_folder=None)
ACTIONS = tuple(_SYSTEM)
DEFAULT_ACTIONS = tuple(default_actions(_SYSTEM))


def available(user_folder: Optional[str] = "auto") -> Dict[str, Action]:
    """Every action: the system's and the user's (a user file replaces a system action of its name)."""
    return load_actions(user_folder)


def poses(action: str, weapon: str, library: Optional[Dict[str, Action]] = None) -> List[Pose]:
    library = library if library is not None else available()
    return library[action].poses(weapon)


def durations(library: Optional[Dict[str, Action]] = None) -> Dict[str, int]:
    """Milliseconds per frame of each action."""
    library = library if library is not None else available()
    return {name: action.frame_ms for name, action in library.items()}
