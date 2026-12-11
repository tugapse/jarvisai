# sprite (`src/ai/cli/sprite.py`)

This file handles the command-line interface for generating pixel-art sprite sheets and single sprites using the Brain Server's image models.

## Look here to
- How to generate a 4-direction walk sheet from a text prompt?
- How to generate a single sprite from a text prompt or a reference image?
- How to specify a custom action set (idle, walk, attack, etc.) for a sprite table?
- Where to find the default values for sprite generation parameters like palette size or cell size?
- How to use a reference image (`--ref`) for generating a sprite table or single sprite?

## Not here
- The specific image models used for generation (e.g., `WALK_MODEL`, `SINGLE_MODEL`).
- The definition of available actions for sprite tables (found in `ai.core.images.sprites.ACTIONS`).
- The low-level network communication details with the server (handled by `ai.cli.image.py`).

## How it works
### Generating a Sprite Table (Walk Sheet)
1. The `sprite_command` function checks for `--table`.
2. If present, `table_actions` validates the requested actions against known actions.
3. `run_table` is called, which first calls the server via `_call` to generate the base character image (if no `--ref` is provided), storing its base64 data.
4. It then iterates through each requested action and each pose within that action, calling the server for each frame, using the base image as a reference (`ref_b64`).
5. `write_table` assembles the resulting frames and base image using `sprites.assemble_table` and `sprites.mirror_rows` (if `--mirror` is set).
6. It saves the PNG sheet, the Aseprite JSON, and optionally a preview image and GIF.

### Generating a Single Sprite
1. The `sprite_command` function checks for `--single`.
2. If present, it calls the server via `_call` using `build_request` to generate the single image.
3. The resulting base64 image is decoded and opened as a PIL Image.
4. Based on `--single` or lack thereof, the appropriate layout (`sprites.SINGLE` or `sprites.WALK4`) is selected.
5. `sprites.make_sheet` processes the single image into a sheet format using the specified parameters.
6. The sheet, raw image, and JSON are saved, with optional preview scaling applied.

## Changing it
### Modifying default sprite generation parameters
1. Update the `DEFAULTS` dictionary in `src/ai/cli/sprite.py` to change the default values for parameters like `sprite_palette` or `sprite_tolerance`.
2. If changing a default affects logic, ensure the corresponding check in `sprite_command` (e.g., `if args.sprite_tolerance == DEFAULTS["sprite_tolerance"]`) is updated or removed.

### Changing the table generation flow
1. Modify `run_table` to alter how the base image is generated or how frames are iterated.
2. If changing the base prompt, update `TABLE_BASE_PROMPT` in `src/ai/cli/sprite.py`.
3. If changing frame prompts, update `TABLE_FRAME_PROMPT` in `src/ai/cli/sprite.py`.
4. Ensure `table_actions` correctly interfaces with `ai.core.images.sprites.ACTIONS` if new actions are introduced.

## Contracts & pitfalls
- The server endpoint URL is derived from `server_endpoint(args.sprite_server)` and must be reachable for generation to succeed.
- When generating a table, if `--ref` is not provided, the first image generation call implicitly loads the model and sets the base reference for all subsequent frames.
- If `--palette` is set to the default value (24), the code overrides it to 32 for table generation (`sprite_command`), which must be accounted for if custom palette logic is needed.
- The `slug` function dictates the output filename base; modifications to its logic will change how outputs are named.

## Configuration
- `sprite_server`: Controls the server to use (PORT|URL). Default is derived from `server_endpoint` logic if not provided.
- `sprite_palette`: Controls the maximum number of colors (default 24).
- `sprite_preview`: Controls the number of times the sheet is enlarged for preview (default 4).
- `sprite_tolerance`: Controls how close a pixel must be to the background color to be considered transparent (default 48.0).
- `sprite_seed`: Controls the seed for repeatable results (default None).
- `sprite_steps`: Controls the sampling steps (default the model's value).
- `sprite_force`: Controls whether to force generation instead of waiting for the chat model (default False).
