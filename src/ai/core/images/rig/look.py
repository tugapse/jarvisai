"""
What the rigged character looks like: its parts (from the description) and its colours (from a
drawing of it, then from colour words in the description, then defaults).
"""

import re
from dataclasses import dataclass, fields, replace
from typing import Dict, Optional, Tuple

import numpy as np

RGB = Tuple[int, int, int]

WEAPONS = ("none", "sword", "bow", "staff")
HEADWEAR = ("none", "bandana", "hood", "hat", "helmet")
OUTFITS = ("tunic", "robe", "armor")


@dataclass
class CharacterLook:
    weapon: str = "none"
    shield: bool = False
    headwear: str = "none"
    outfit: str = "tunic"
    ears: str = "round"            # round | pointed
    beard: bool = False
    long_hair: bool = False
    skin: RGB = (236, 182, 140)
    hair: RGB = (112, 62, 34)
    headwear_colour: RGB = (180, 42, 40)
    outfit_colour: RGB = (92, 134, 62)
    vest: RGB = (124, 74, 42)
    pants: RGB = (74, 84, 60)
    boots: RGB = (98, 58, 36)
    beard_colour: RGB = (226, 226, 220)
    weapon_colour: RGB = (150, 96, 52)
    metal: RGB = (184, 188, 196)
    shield_colour: RGB = (122, 64, 36)

    def to_dict(self) -> dict:
        return {f.name: (list(getattr(self, f.name)) if isinstance(getattr(self, f.name), tuple) else getattr(self, f.name))
                for f in fields(self)}


COLOURS: Dict[str, RGB] = {
    "red": (180, 42, 40), "crimson": (160, 30, 44), "blue": (52, 84, 176), "navy": (36, 48, 110),
    "green": (82, 132, 60), "yellow": (222, 186, 60), "gold": (214, 172, 64), "golden": (214, 172, 64),
    "orange": (214, 120, 48), "purple": (112, 64, 150), "violet": (130, 80, 170), "pink": (226, 128, 160),
    "black": (46, 42, 48), "white": (232, 232, 226), "grey": (128, 130, 136), "gray": (128, 130, 136),
    "silver": (184, 188, 196), "brown": (112, 70, 40), "wooden": (150, 96, 52), "teal": (48, 140, 140),
    "blonde": (230, 200, 110), "blond": (230, 200, 110),
}

# Which slot a noun after a colour word paints.
NOUNS = {
    "hood": "headwear_colour", "hooded": "headwear_colour", "hat": "headwear_colour", "bandana": "headwear_colour",
    "headband": "headwear_colour", "helmet": "headwear_colour", "cap": "headwear_colour",
    "robe": "outfit_colour", "cloak": "outfit_colour", "tunic": "outfit_colour", "dress": "outfit_colour",
    "shirt": "outfit_colour", "coat": "outfit_colour", "armor": "outfit_colour", "armour": "outfit_colour",
    "vest": "vest", "jacket": "vest",
    "hair": "hair", "haired": "hair", "beard": "beard_colour", "bearded": "beard_colour",
    "pants": "pants", "trousers": "pants", "boots": "boots", "shield": "shield_colour",
    "staff": "weapon_colour", "bow": "weapon_colour", "longbow": "weapon_colour", "sword": "metal",
}


def _has(text: str, *words: str) -> bool:
    return any(re.search(rf"\b{w}", text) for w in words)


def look_from_description(text: str) -> CharacterLook:
    """The parts and any named colours ("a red hood", "a long blue robe") of a description."""
    t = (text or "").lower()
    look = CharacterLook()
    if _has(t, "bow", "longbow", "archer", "arrow"):
        look.weapon = "bow"
    elif _has(t, "staff", "wand", "wizard", "mage", "sorcer", "witch", "warlock", "druid"):
        look.weapon = "staff"
    elif _has(t, "sword", "blade", "katana", "sabre", "saber", "knight", "axe", "dagger", "warrior", "swordsman"):
        look.weapon = "sword"
    look.shield = _has(t, "shield")
    if _has(t, "hood", "hooded"):
        look.headwear = "hood"
    elif _has(t, "wizard", "witch", "hat"):
        look.headwear = "hat"
    elif _has(t, "helmet", "helm", "knight"):
        look.headwear = "helmet"
    elif _has(t, "bandana", "headband"):
        look.headwear = "bandana"
    if _has(t, "robe", "gown", "dress", "wizard", "witch", "monk", "priest"):
        look.outfit = "robe"
    elif _has(t, "armor", "armour", "plate", "knight", "paladin"):
        look.outfit = "armor"
    look.ears = "pointed" if _has(t, "elf", "elven", "elvish") else "round"
    look.beard = _has(t, "beard", "dwarf")
    look.long_hair = _has(t, "long hair", "long-haired", "ponytail", "braid")
    if look.outfit == "armor":
        look.outfit_colour, look.vest, look.headwear_colour = (168, 172, 180), (124, 128, 138), (168, 172, 180)
    if look.outfit == "robe":
        look.vest = look.outfit_colour
    named_headwear = False
    words = re.findall(r"[a-z]+", t)
    for i, word in enumerate(words):
        colour = COLOURS.get(word)
        if colour is None:
            continue
        for noun in words[i + 1:i + 4]:  # "a long blue robe", "red-hooded"
            slot = NOUNS.get(noun)
            if slot:
                setattr(look, slot, colour)
                named_headwear |= slot == "headwear_colour"
                if slot == "outfit_colour" and look.outfit == "robe":
                    look.vest = colour
                break
    if look.headwear in ("hat", "hood") and not named_headwear:
        look.headwear_colour = look.outfit_colour  # a wizard's hat, a monk's hood: the robe's colour
    return look


def _dominant(pixels: np.ndarray, count: int = 1, exclude=()) -> list:
    """The most common colours of an (N, 3) array, coarsely binned; colours near ``exclude`` skipped."""
    pixels = pixels[pixels.max(1) >= 48] if len(pixels) else pixels  # not the outline
    if len(pixels) == 0:
        return []
    keys = (pixels // 24).astype(np.int32)
    codes = keys[:, 0] * 10000 + keys[:, 1] * 100 + keys[:, 2]
    values, counts = np.unique(codes, return_counts=True)
    out = []
    for code in values[np.argsort(-counts)]:
        colour = tuple(int(c) for c in pixels[codes == code].mean(0))
        if any(sum((a - b) ** 2 for a, b in zip(colour, other)) < 40 ** 2 for other in list(exclude) + out):
            continue
        out.append(colour)
        if len(out) == count:
            break
    return out


def _skin_like(c) -> bool:
    r, g, b = c
    return r > 150 and r > g > b and r - b > 40


def sample_colours(look: CharacterLook, image, keep: Optional[set] = None) -> CharacterLook:
    """
    ``look`` with colours taken from a drawing of the character (RGBA, transparent background,
    standing, side view), by body band: head top -> hair or headwear, head -> skin, middle -> outfit
    and vest, legs -> pants, feet -> boots. Slots in ``keep`` (named in the description) stay.
    """
    keep = keep or set()
    pixels = np.asarray(image.convert("RGBA"))
    ys, xs = np.nonzero(pixels[..., 3] > 0)
    if len(ys) < 50:
        return look
    top, bottom = ys.min(), ys.max()
    height = bottom - top + 1

    def band(a, b):
        rows = pixels[top + int(a * height):top + int(b * height)]
        return rows[rows[..., 3] > 0][:, :3].astype(np.int32)

    out = {}
    head = band(0.0, 0.24)
    skins = [c for c in _dominant(head, 6) if _skin_like(c)]
    if skins:
        out["skin"] = skins[0]
    crown = _dominant(band(0.0, 0.07), 1, exclude=list(out.values()))
    if crown:
        out["headwear_colour" if look.headwear != "none" else "hair"] = crown[0]
    if look.headwear != "none":
        hair = _dominant(head, 1, exclude=[out.get("skin", look.skin), crown[0] if crown else look.headwear_colour])
        if hair:
            out["hair"] = hair[0]
    middle = _dominant(band(0.32, 0.56), 2, exclude=[out.get("skin", look.skin)])
    if middle:
        out["outfit_colour"] = middle[0]
        out["vest"] = middle[1] if len(middle) > 1 and look.outfit != "robe" else middle[0]
    legs = _dominant(band(0.64, 0.84), 1, exclude=[out.get("skin", look.skin)])
    if legs and look.outfit != "robe":
        out["pants"] = legs[0]
    feet = _dominant(band(0.92, 1.0), 1)
    if feet:
        out["boots"] = feet[0]
    if look.beard:
        beard = _dominant(band(0.14, 0.3), 1, exclude=[out.get("skin", look.skin), out.get("hair", look.hair)])
        if beard:
            out["beard_colour"] = beard[0]
    return replace(look, **{k: v for k, v in out.items() if k not in keep})


def named_slots(text: str) -> set:
    """The colour slots a description names (they win over colours sampled from a drawing)."""
    named = look_from_description(text)
    default = look_from_description(re.sub(r"\b(" + "|".join(COLOURS) + r")\b", "", (text or "").lower()))
    return {f.name for f in fields(CharacterLook) if getattr(named, f.name) != getattr(default, f.name)}
