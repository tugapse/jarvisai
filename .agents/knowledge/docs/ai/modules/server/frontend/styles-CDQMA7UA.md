# styles-CDQMA7UA.css (`ai/modules/server/frontend/styles-CDQMA7UA.css`)

This file defines CSS custom properties (variables) that control the visual theme, colors, spacing, and typography for the frontend interface across different states (default, disconnected, light theme).

## Look here to
- How to change the default dark mode color palette (e.g., `--bg-base`, `--text-main`).
- Where to adjust the sidebar width or chat input height.
- How to modify the appearance when the application is in a disconnected state (`body.disconnected`).
- Where to define the primary accent colors (e.g., `--accent-cyan`, `--rgb-accent-red`).

## Not here
- Application routing logic: handled elsewhere.
- Core AI module functionality: handled in `ai/__init__.py`.

## How it works
### Default Theme Definition
The `:root` selector sets the baseline CSS variables for the default dark theme, defining colors like `--bg-base` and `--text-main`, as well as font families and transition timings.
### Disconnected Theme Override
The `body.disconnected` selector overrides specific variables when the application is offline, changing colors to reflect a warning state (e.g., `--bg-base` changes to `#2a1a1a` and `--accent-cyan` changes to `#e54b4b`).
### Light Theme Override
The `body.light-theme` selector overrides variables for a light mode, setting backgrounds to lighter values (e.g., `--bg-base` to `#f4f5f7`) and changing text colors.
### Light Theme Disconnected Override
The `body.light-theme.disconnected` selector applies specific overrides when the application is in light mode and disconnected, using red tones for visual feedback.

## Changing it
### Adjusting Default Dark Mode Colors
1. Locate the `:root` block in `ai/modules/server/frontend/styles-CDQMA7UA.css`.
2. Modify the desired color variables (e.g., change `--bg-base` from `#0d0e14` to a new hex code).
3. If the color relies on RGB values, update the corresponding `--rgb-bg-base` definition as well.
### Implementing a New Accent Color
1. Define the new color in the `:root` block using a new variable name (e.g., `--accent-new-color`).
2. Define its RGB components in the corresponding `--rgb-accent-new-color` variable.
3. Apply the new variable where needed in the CSS rules.

## Contracts & pitfalls
- The application relies on the presence of `body` classes (`disconnected`, `light-theme`) being correctly applied by the rendering layer.
- Color definitions rely on the structure of `--rgb-*` variables to correctly calculate RGBA values for hover states.
- Changes to font families must ensure the specified fonts ("Roboto", "Fira Code") are available in the deployment environment.

## Configuration
No configuration.
