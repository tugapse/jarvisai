# index.html (`src/ai/modules/server/frontend/index.html`)

This file serves as the primary HTML entry point for the Jarvis.ai frontend application, defining the structure, styling variables, and loading the main JavaScript module.

## Look here to
- Where is the main application component mounted in the DOM?
- How are the global CSS variables defined for styling?
- Which JavaScript module is responsible for bootstrapping the application?
- How can I modify the base title of the application?

## Not here
- Application logic or routing definitions: handled by the loaded JavaScript module (`main-RQLDVIUK.js`).
- Backend API interaction: handled by the loaded JavaScript module.

## How it works
### Application Bootstrapping
1. The browser loads the HTML document.
2. The `<style>` block defines CSS variables (e.g., `--bg-base`, `--accent-cyan`) and applies base styles to `html` and `body`.
3. The application root element `<app-root></app-root>` is present in the body.
4. The script `<script src="main-RQLDVIUK.js" type="module"></script>` is loaded, which initiates the application logic.

## Changing it
### Changing the application title
1. Modify the content within the `<title>` tag: `<title>Jarvis.ai</title>`.

### Modifying CSS theme variables
1. Edit the values assigned to CSS custom properties within the `<style>` block (e.g., change `--bg-base:#0d0e14;`).

## Contracts & pitfalls
- The application relies on the presence of `styles-CDQMA7UA.css` for styling, which is loaded conditionally.
- The application expects the main logic to be initialized via `main-RQLDVIUK.js`.

## Configuration
No configuration.
