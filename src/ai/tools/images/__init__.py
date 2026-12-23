"""
Image tools: draw images and pixel-art sprites on the Brain Server and save them in the project.

Enabled by default; disable with "TOOLS_IMAGES_ENABLED": false in config.json. IMAGES_SERVER picks
the server that draws (default: the relay's Brain Server, else the local server).
"""

from ai.tools.images.tools import generate_image, make_sprite

CATEGORY = "images"
DESCRIPTION = "Draw images and pixel-art game sprites (sheets, animations) and save them in the project."
ORDER = 45
TOOLS = [generate_image, make_sprite]
