# Sprite Sheet Generation (`src/ai/core/images/sprites.py`)

This file contains the core logic for transforming raw, fuzzy diffusion model outputs into structured, pixel-perfect sprite sheets suitable for game engines, including functions for pixelation, background removal, palette reduction, and JSON generation.

## Look here to
- How to convert raw diffusion output into a final sprite sheet using `make_sheet`.
- What the predefined `WALK4` and `SINGLE` `SheetLayout` structures represent.
- How to generate the Aseprite-compatible JSON metadata for a sprite sheet using `aseprite_json`.
- How to process a single frame into a transparent cutout using `cut_out`.
- How to assemble a complete character sprite table from multiple actions using `assemble_table`.
- How to generate a preview GIF from a finished sprite sheet using `preview_gif`.

## Not here
- The definition of the specific character actions available; these are listed in the `ACTIONS` dictionary within this file.
- The specific implementation details of the diffusion model output; this file only processes the resulting `Image.Image` object.
- The configuration for the sprite sheet generation; parameters like `block`, `colors`, and `tolerance` are passed into the main functions.

## How it works
### Creating a Sprite Sheet from Raw Image
1. Call `make_sheet(raw, layout, block, colors, tolerance)`:
    a. `raw` image is passed to `pixelate(raw, block)` to perform k-centroid downscaling.
    b. The resulting small image is split into individual frames using `frames_of(small, layout)`.
    c. Each frame is processed by `remove_background(frame, tolerance)` to make the background transparent.
    d. These frames are pasted onto a new transparent sheet canvas based on the `layout` grid.
    e. The final sheet is passed to `reduce_palette(sheet, colors)` to limit the color count.

### Assembling a Character Sprite Table
1. Call `assemble_table(actions, cell, height, colors, tolerance, ground)`:
    a. For every action in `actions`, each frame is processed by `cut_out(frame, tolerance)` to isolate the character.
    b. A reference frame is selected to determine the scaling factor (`scale`) based on the median height of the first action's frames.
    c. The sheet canvas is initialized based on the number of actions (rows) and the maximum number of frames per action (columns).
    d. For each frame, it is scaled using `_to_art(frame, scale)`.
    e. The frame is positioned on the sheet, ensuring the feet rest on the common ground line defined by `ground`.
    f. The resulting sheet is passed to `reduce_palette(sheet, colors)` and a `SheetLayout` is returned.

### Generating a Preview GIF
1. Call `preview_gif(sheet, layout, path, scale, duration_ms, background)`:
    a. The maximum animation length is determined from the `layout.tags`.
    b. For each time step, a new canvas is created, filled with the specified `background`.
    c. For every animation tag, the corresponding frame is selected based on the current step and pasted onto the canvas slot.
    d. The canvas is upscaled using `upscale(canvas, scale)` and saved as a GIF.

## Changing it
### Modifying the K-Centroid Downscaling Behavior
1. Modify the `pixelate` function to change the initial seeding strategy for centroids (currently darkest/brightest).
2. Adjust the `iterations` parameter in the call to `pixelate` within `make_sheet` if the convergence speed needs tuning.

### Changing the Character Ground Line in Assembly
1. Modify the `ground` parameter in `assemble_table` to adjust the vertical offset where character feet are placed on the sheet.
2. If the scaling logic needs to prioritize a different reference frame, modify how `reference` is determined inside `assemble_table`.

### Adding a New Action Type to the Sprite Table
1. Add a new entry (action name and list of prompts) to the `ACTIONS` dictionary.
2. Ensure the new action's frames are processed correctly by `assemble_table` (it should automatically adjust row count).
3. If the new action has a different frame count than existing actions, the `cols` calculation in `assemble_table` will automatically accommodate it.

## Contracts & pitfalls
- `pixelate` relies on the input image being convertible to "RGBA" to handle alpha correctly during centroid calculation.
- `remove_background` assumes the background color is consistently represented by the most common color found on the image border.
- `assemble_table` requires at least one non-background frame to exist; otherwise, it raises a `ValueError`.
- The positioning logic in `assemble_table` uses `_anchor_x` to center the character based on the lower 40% of the alpha channel, which is critical for consistent alignment.
- `mirror_rows` assumes the sheet is perfectly divisible by `layout.cols` and `layout.rows` for accurate cropping.

## Configuration
No configuration.
