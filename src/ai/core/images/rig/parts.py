"""
Body parts and items, each drawn on its own layer from the body origin ``o``: (x of the body's
centre line, y of the top of the head's box). A standing body is 41 pixels tall: head 5..17,
shoulders 19, hips 31, feet 46 (all relative to ``o``'s y).
"""

import math

from ai.core.images.rig.canvas import Frame, Layer, Point, darker
from ai.core.images.rig.look import CharacterLook
from ai.core.images.rig.skeleton import ELBOW_SIDE, FOREARM, SHIN, THIGH, UPPER_ARM, fk, ik

GLOW = (150, 220, 255)
STAFF_TOP = 21  # from the grip to the staff's head
SLASH = (236, 240, 248)


def leg(frame: Frame, look: CharacterLook, hip: Point, thigh: float, bend: float, far: bool) -> Point:
    """Thigh (pants), shin and boot; returns the ankle."""
    knee = fk(hip, thigh, THIGH)
    ankle = fk(knee, thigh + bend, SHIN)
    layer = frame.layer()
    pants = darker(look.pants, 0.8) if far else look.pants
    boots = darker(look.boots, 0.8) if far else look.boots
    layer.line(hip, knee, 4, pants)
    layer.line(knee, ankle, 3, boots)
    for dx in range(4):
        layer.px(ankle[0] + dx, ankle[1], boots)
        layer.px(ankle[0] + dx - 1, ankle[1] + 1, boots)
    frame.add(layer)
    return ankle


def ankle_of(hip: Point, thigh: float, bend: float) -> Point:
    return fk(fk(hip, thigh, THIGH), thigh + bend, SHIN)


def arm(frame: Frame, look: CharacterLook, shoulder: Point, target: Point, bend: int, far: bool,
        draw: bool = True) -> Point:
    """
    Sleeve, bracer and hand reaching for ``target``; returns the hand. ``draw=False`` only solves.
    ``bend`` is ignored: the elbow always bends the human way (``ELBOW_SIDE``).
    """
    elbow, hand = ik(shoulder, target, UPPER_ARM, FOREARM, ELBOW_SIDE)
    if draw:
        layer = frame.layer()
        sleeve = look.outfit_colour
        bracer = look.outfit_colour if look.outfit == "robe" else look.vest
        if far:
            sleeve, bracer = darker(sleeve, 0.8), darker(bracer, 0.8)
        layer.line(shoulder, elbow, 3, sleeve)
        if look.bare_arms:
            skin = darker(look.skin, 0.85) if far else look.skin
            layer.line(elbow, hand, 3, skin)
            cuff = (elbow[0] + (hand[0] - elbow[0]) * 0.45, elbow[1] + (hand[1] - elbow[1]) * 0.45)
            layer.line(cuff, (elbow[0] + (hand[0] - elbow[0]) * 0.85, elbow[1] + (hand[1] - elbow[1]) * 0.85), 3, bracer)
        else:
            layer.line(elbow, hand, 3, bracer)
        layer.stamp(hand[0], hand[1], 2, darker(look.skin, 0.85) if far else look.skin)
        frame.add(layer)
    return hand


def hand(frame: Frame, look: CharacterLook, at: Point, far: bool = False) -> None:
    """A hand drawn over what it holds."""
    layer = frame.layer()
    layer.stamp(at[0], at[1], 2, darker(look.skin, 0.85) if far else look.skin)
    frame.add(layer, shade=False)


def torso(frame: Frame, look: CharacterLook, o: Point) -> None:
    x, y = o
    layer = frame.layer()
    for yy in range(17, 27):
        for xx in range(-3, 4):
            layer.px(x + xx, y + yy, look.vest)
    if look.outfit != "robe":
        for yy in range(17, 22):  # the shirt showing at the chest
            layer.px(x + 3, y + yy, look.outfit_colour)
    bottom = 41 if look.outfit == "robe" else 32
    for yy in range(26, bottom):
        spread = (yy - 26) // 2
        for xx in range(-4 - spread, 5 + spread):
            layer.px(x + xx, y + yy, look.outfit_colour)
    belt = darker(look.vest, 0.55)
    for xx in range(-4, 5):
        layer.px(x + xx, y + 26, belt)
    layer.px(x + 2, y + 26, (214, 180, 90))
    if look.outfit == "armor":  # a pauldron on the near shoulder
        layer.ellipse(x + 1.5, y + 19.5, 3, 2.2, look.metal)
    frame.add(layer)


def behind_head(frame: Frame, look: CharacterLook, o: Point, flutter: int) -> None:
    """What hangs behind: a hood's drape, long hair, a quiver."""
    x, y = o
    cx, cy = x + 0.5, y + 11
    if look.headwear == "hood":
        layer = frame.layer()
        layer.polygon([(cx - 6, cy - 2), (cx - 1, cy + 4), (cx + 1, cy + 9), (cx - 4, cy + 12), (cx - 8 - flutter, cy + 9)],
                      darker(look.headwear_colour, 0.85))
        frame.add(layer)
    elif look.long_hair:
        layer = frame.layer()
        layer.polygon([(cx - 6, cy - 3), (cx - 2, cy), (cx - 3, cy + 10), (cx - 7 - flutter, cy + 9)], look.hair)
        frame.add(layer)
    if look.weapon == "bow":
        layer = frame.layer()
        layer.line((x - 4, y + 15), (x - 6, y + 27), 3, darker(look.vest, 0.75))
        for dx, dy, colour in [(-4, 13, (196, 52, 48)), (-3, 12, (196, 52, 48)), (-5, 12, (232, 226, 210)),
                               (-4, 11, (196, 52, 48)), (-6, 13, (196, 52, 48)), (-6, 12, (232, 226, 210))]:
            layer.px(x + dx, y + dy, colour)
        frame.add(layer)


def head(frame: Frame, look: CharacterLook, o: Point, flutter: int) -> None:
    x, y = o
    cx, cy = x + 0.5, y + 11
    layer = frame.layer()
    layer.ellipse(cx, cy, 6.2, 6.0, look.skin)
    size = layer.size
    for yy in range(size):  # hair: the top and the back of the head
        for xx in range(size):
            if layer.mask[yy, xx] and (yy < cy - 2 or xx < cx - 2.5):
                layer.rgb[yy, xx] = look.hair
    for dy in range(-2, 4):
        layer.px(cx - 6, cy + dy, look.hair)
    layer.px(cx - 5, cy + 4, look.hair)
    if look.ears == "pointed":
        for dx, dy in [(-2, 1), (-3, 0), (-4, -1)]:
            layer.px(cx + dx, cy + dy, look.skin)
    else:
        layer.px(cx - 2, cy + 1, look.skin)
    eye = (30, 28, 40)
    layer.px(cx + 2, cy, eye)
    layer.px(cx + 2, cy + 1, eye)
    layer.px(cx + 5, cy + 3, darker(look.skin, 0.85))
    if look.beard:
        # Below the eye and the nose: the jaw and the chin, then the beard hanging on the chest.
        drop = 5 if look.long_beard else 0  # a long beard hangs over the chest
        layer.polygon([(cx - 2, cy + 3), (cx + 6, cy + 3), (cx + 5, cy + 7 + drop), (cx + 2, cy + 10 + drop),
                       (cx - 2, cy + 6 + drop // 2)], look.beard_colour)
        layer.px(cx + 4, cy + 4, darker(look.beard_colour, 0.6))  # mouth
    headwear(layer, look, cx, cy, flutter)
    frame.add(layer)


def headwear(layer: Layer, look: CharacterLook, cx: float, cy: float, flutter: int) -> None:
    colour = look.headwear_colour
    if look.headwear == "bandana":
        for xx in range(int(cx - 6), int(cx + 6)):
            layer.px(xx, cy - 3, colour)
            layer.px(xx, cy - 2, colour)
        for dx, dy in [(-7, -3), (-8, -2 + flutter), (-9, -2 + flutter), (-10, -1 + flutter)]:
            layer.px(cx + dx, cy + dy, colour)
    elif look.headwear == "hood":
        for yy in range(int(cy - 8), int(cy + 7)):
            for xx in range(int(cx - 8), int(cx + 8)):
                inside = ((xx + 0.5 - cx) / 7.2) ** 2 + ((yy + 0.5 - cy + 0.5) / 7.0) ** 2 <= 1
                face = ((xx + 0.5 - cx - 2.2) / 4.4) ** 2 + ((yy + 0.5 - cy - 1.2) / 4.6) ** 2 <= 1
                if inside and not face:
                    layer.px(xx, yy, colour)
    elif look.headwear == "hat":
        for xx in range(int(cx - 8), int(cx + 8)):
            layer.px(xx, cy - 3, colour)
            layer.px(xx, cy - 4, colour)
        layer.polygon([(cx - 5, cy - 4), (cx + 5, cy - 4), (cx - 1, cy - 11), (cx - 5 - flutter, cy - 13)], colour)
    elif look.headwear == "helmet":
        for yy in range(int(cy - 7), int(cy)):
            for xx in range(int(cx - 7), int(cx + 7)):
                if ((xx + 0.5 - cx) / 6.8) ** 2 + ((yy + 0.5 - cy) / 6.8) ** 2 <= 1:
                    layer.px(xx, yy, colour)
        for yy in range(int(cy), int(cy + 5)):
            layer.px(cx - 5, yy, colour)
            layer.px(cx - 4, yy, colour)
        layer.px(cx + 4, cy - 1, colour)
        layer.px(cx + 5, cy - 1, colour)


def sword(frame: Frame, look: CharacterLook, grip: Point, angle: float) -> None:
    a = math.radians(angle)
    ux, uy = math.sin(a), -math.cos(a)
    layer = frame.layer()
    layer.thin((grip[0] - ux * 2, grip[1] - uy * 2), grip, darker(look.vest, 0.6))
    guard = (grip[0] + ux, grip[1] + uy)
    layer.thin((guard[0] - uy * 2, guard[1] + ux * 2), (guard[0] + uy * 2, guard[1] - ux * 2), (214, 180, 90))
    tip = (grip[0] + ux * 13, grip[1] + uy * 13)
    layer.line((grip[0] + ux * 2, grip[1] + uy * 2), tip, 2, look.metal)
    frame.add(layer, shade=False)


def staff(frame: Frame, look: CharacterLook, grip: Point, angle: float, glow: bool) -> None:
    a = math.radians(angle)
    ux, uy = math.sin(a), -math.cos(a)
    layer = frame.layer()
    top = (grip[0] + ux * STAFF_TOP, grip[1] + uy * STAFF_TOP)
    layer.line((grip[0] - ux * 8, grip[1] - uy * 8), top, 2, look.weapon_colour)
    layer.stamp(top[0], top[1], 3, GLOW if glow else look.metal)
    frame.add(layer, shade=False)


def bow(frame: Frame, look: CharacterLook, grip: Point, angle: float, nock=None) -> None:
    """A bow held at ``grip``, tilted ``angle`` (0 = upright), its string pulled to ``nock``."""
    a = math.radians(angle)
    ax, ay = math.sin(a), -math.cos(a)
    nx, ny = math.cos(a), math.sin(a)

    def at(t, bulge):
        return grip[0] + ax * t + nx * bulge, grip[1] + ay * t + ny * bulge

    string = frame.layer()
    top, bottom = at(12, -1), at(-12, -1)
    if nock is None:
        string.thin(top, bottom, (232, 226, 210))
    else:
        string.thin(top, nock, (232, 226, 210))
        string.thin(nock, bottom, (232, 226, 210))
    frame.add(string, outline=False, shade=False)
    wood = frame.layer()
    previous = None
    for i in range(-24, 25):
        t = i / 2
        point = at(t, 3.2 * (1 - (t / 12) ** 2) - 1)
        if previous:
            wood.thin(previous, point, look.weapon_colour)
        previous = point
    frame.add(wood, shade=False)


def arrow(frame: Frame, tail: Point, tip: Point) -> None:
    layer = frame.layer()
    layer.thin(tail, tip, (150, 96, 52))
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    steel = (176, 180, 186)
    for k in (1, 2):
        layer.px(tip[0] + ux * k, tip[1] + uy * k, steel)
    layer.px(tip[0] - uy, tip[1] + ux, steel)
    layer.px(tip[0] + uy, tip[1] - ux, steel)
    layer.px(tail[0] - uy, tail[1] + ux, (196, 52, 48))
    layer.px(tail[0] + uy, tail[1] - ux, (196, 52, 48))
    frame.add(layer, shade=False)


def shield(frame: Frame, look: CharacterLook, at: Point) -> None:
    layer = frame.layer()
    layer.ellipse(at[0] + 1, at[1], 4.2, 6.0, look.shield_colour)
    layer.stamp(at[0] + 1.5, at[1], 2, look.metal)
    frame.add(layer)


def slash(frame: Frame, centre: Point, start: float, end: float, radius: float = 13) -> None:
    """A light arc of a swing, angles in degrees (0 = up, 90 = forward)."""
    layer = frame.layer()
    steps = 24
    for i in range(steps + 1):
        a = math.radians(start + (end - start) * i / steps)
        for r in (radius, radius - 1):
            layer.px(centre[0] + math.sin(a) * r, centre[1] - math.cos(a) * r, SLASH)
    frame.add(layer, outline=False, shade=False)


def spark(frame: Frame, at: Point, size: int = 3) -> None:
    layer = frame.layer()
    for d in range(-size, size + 1):
        layer.px(at[0] + d, at[1], GLOW)
        layer.px(at[0], at[1] + d, GLOW)
    layer.stamp(at[0], at[1], 2, (255, 255, 255))
    frame.add(layer, outline=False, shade=False)
