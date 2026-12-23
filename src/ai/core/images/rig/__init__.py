"""
Skeleton-animated sprites: the character is built from parts (head, headwear, torso and outfit,
arms, legs, weapon, shield) and posed frame by frame with joint angles and two-bone IK, so it is the
same character in every frame and every action has real poses (a bow is drawn and loosed, a sword
swung, a staff casts). Its parts come from the description, its colours from one drawing of it.

  canvas    layers, outline and shading
  skeleton  joints (FK/IK) and the Pose
  look      the CharacterLook: parts from a description, colours from a drawing
  parts     drawing each part and item
  actions   actions as JSON files (the system's here, the user's in <user>/sprites/actions)
  poses     the poses of every action, attacks per weapon
  render    pose -> frame, actions -> sheet
"""

from ai.core.images.rig import look, poses  # noqa: F401  (modules reachable as rig.look, rig.poses)
from ai.core.images.rig.look import CharacterLook, look_from_description, named_slots, sample_colours
from ai.core.images.rig.actions import Action, ActionError, default_actions, load_actions
from ai.core.images.rig.poses import ACTIONS, DEFAULT_ACTIONS, available, durations
from ai.core.images.rig.render import CELL, render_actions, render_pose

__all__ = ["ACTIONS", "Action", "ActionError", "available", "default_actions", "load_actions", "CELL", "CharacterLook", "DEFAULT_ACTIONS", "durations", "look_from_description",
           "named_slots", "render_actions", "render_pose", "sample_colours"]
