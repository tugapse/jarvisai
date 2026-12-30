# Changelog

## [v3.57.1] - 2026-12-29

### Features
- feat(frontend): Bundled jarvis-web v0.20.0: the JARVIS 3D head runs on Omega Engine instead of Three.js, with new hologram effects (scanlines, glitch, projector beam, particles) and a dark background in the light theme

## [v3.57.0] - 2026-12-28

### Features
- feat(mesh3d): `remove_bg` and `guidance_scale` for 3D jobs in the Studio API
- feat(frontend): Bundled jarvis-web v0.19.0: advanced image and 3D generation parameters in the Studio

### Fixes
- fix(studio): Image assets also record the `sample_method`, `raw_prompt` and `vae_tiling` they were made with

## [v3.56.1] - 2026-12-28

### Fixes
- fix(frontend): Bundled jarvis-web v0.18.5: 3D viewer lighting, and clay shading for models without texture

## [v3.56.0] - 2026-12-28

### Features
- feat(images): Image generation is an optional module: `ai image` only appears with the `sd_cpp` engine installed; without it the server lists no image models and Studio image jobs answer with how to install it

### Fixes
- fix(install): Engine names no longer break the columns of the installer menu

### Breaking Changes / Removals
- refactor(images): Move `ai.core.images` to `ai.modules.images`

## [v3.55.0] - 2026-12-28

### Features
- feat(mesh3d): "3D Mesh generation (Hunyuan3D)" in the engine installer, in its own venv (`~/.local/share/jarvis-3d`, or `JARVIS_3D_HOME`) so its dependencies never clash with the others
- feat(mesh3d): 3D generation is an optional module: `ai 3d` only appears with the `mesh3d` engine installed
- feat(frontend): Bundled jarvis-web v0.18.4: hides the Studio's 3D tab and button when the engine is not installed

### Breaking Changes / Removals
- refactor(mesh3d): Move `ai.core.mesh3d` to `ai.modules.mesh3d`

## [v3.54.2] - 2026-12-28

### Fixes
- fix(frontend): Bundled jarvis-web v0.18.3: horizontal panning in the 3D viewer (omega-game-engine 9.12.1)

## [v3.54.1] - 2026-12-28

### Features
- feat(mesh3d): Export 3D models to COLLADA (`dae`, a `.dae.zip`), in `ai 3d` and the Studio
- feat(frontend): Bundled jarvis-web v0.18.2: COLLADA in the Studio's export menu

## [v3.54.0] - 2026-12-28

### Features
- feat(mesh3d): Export 3D models to FBX, binary (`fbx`) or ASCII (`fbx-ascii`), in `ai 3d` and the Studio
- feat(frontend): Bundled jarvis-web v0.18.1: FBX in the Studio's export menu

## [v3.53.0] - 2026-12-28

### Features
- feat(mesh3d): `ai 3d`: generate a 3D model on the Brain Server from a prompt or an image (`--ref`) and save it; `--export ASSET_ID` saves an existing one, `--list` shows the models
- feat(mesh3d): Export to GLB, OBJ, STL, PLY or glTF: `ai 3d --format` and `GET /api/v1/studio/assets/{id}/export?format=`; relayed
- feat(frontend): Bundled jarvis-web v0.18.0: export format selector in the Studio's 3D viewer

## [v3.52.3] - 2026-12-28

### Features
- feat(frontend): Bundled jarvis-web v0.17.3: Studio job status in the header, and a button to unload the model in the System page

## [v3.52.2] - 2026-12-28

### Fixes
- fix(mesh3d): Loading of the Hunyuan3D 2.1 checkpoint
- fix(frontend): Bundled jarvis-web v0.17.1: zooming in the 3D viewer no longer scrolls the page

## [v3.52.1] - 2026-12-28

### Fixes
- fix(frontend): The bundled jarvis-web v0.17.0 was missing its `version.json`

## [v3.52.0] - 2026-12-28

### Features
- feat(mesh3d): 3D model generation in the Studio, from a prompt or a reference image, with Hunyuan3D 2mini (the default), 2.0 or 2.1, with or without texture (`model3d` jobs, `GET /api/v1/studio/3d/models`)
- feat(frontend): Bundled jarvis-web v0.17.0: 3D mode and 3D viewer in the Studio

## [v3.51.2] - 2026-12-27

### Fixes
- fix(images): Detect CUDA out-of-memory in the image worker stderr and return a clear GPU memory error (and include stderr context on `NULL pointer access` failures) instead of a cryptic wrapper error
- chore(images): Remove shipped `images/qwen-image-edit-2511` config (its smallest Q2_K quant exceeds 8 GB VRAM; `llm_vision_path`/`qwen_image_zero_cond_t` support stays available for custom configs on larger GPUs)

## [v3.51.1] - 2026-12-27

### Fixes
- fix(images): Pass `flow_shift` to `StableDiffusion.generate_image()` via job defaults instead of `StableDiffusion.__init__()` so `images/qwen-image-edit-2511` loads and generates cleanly

## [v3.51.0] - 2026-12-27

### Features
- feat(images): Support `llm_vision_path`, `clip_vision_path`, `qwen_image_zero_cond_t`, `flash_attn`, and `enable_mmap` in `sd_cpp` image configs
- feat(images): Add four new reference-capable `sd_cpp` image model configs: `images/flux1-kontext-dev` (FLUX.1 Kontext [dev] Q3_K_M), `images/flux2-klein-base-4b` (FLUX.2 klein base 4B Q8_0), `images/flux2-klein-base-9b` (FLUX.2 klein base 9B Q3_K_M), and `images/qwen-image-edit-2511` (Qwen-Image-Edit-2511 Q2_K + Lightning 4-step LoRA + Qwen2.5-VL-7B + mmproj)
- feat(frontend): Bundled jarvis-web v0.16.0: Studio simplified to image generation only, plus a thumbnail strip and pager in the asset viewer for multi-image generations (with per-image reference selection)

### Breaking Changes / Removals
- refactor(images): Remove sprite and skeleton rig functionality across CLI (`ai sprite`), agent tools (`make_sprite`), agent chat (`/sprite`), Studio server routes (`/api/v1/studio/rig-actions*`, sprite jobs), templates (`sprite-walk`, `sprite-2x2`), locales, tests, and docs

## [v3.50.0] - 2026-12-24

### Features
- feat(images): Add four new shipped `sd_cpp` image model configs: `images/pixel-art-z` (Z-Image-Turbo + `tarn59/pixel_art_style_lora_z_image_turbo`), `images/pixel-art-xl` (SDXL 1.0 Q8_0 + `sdxl-vae-fp16-fix` + `nerijs/pixel-art-xl`), `images/sprite-2x2` (FLUX.2-klein-4B + `fal/flux-2-klein-4b-spritesheet-lora` with explicit 4-angle turnaround templates), and `images/flux2-klein-9b` (FLUX.2-klein-9B Q3_K_M + Qwen3-8B with `keep_clip_on_cpu` and `vae_tiling` for 8 GB GPUs)
- feat(sprites): Add `--base-model` to `ai sprite` (and `SpriteSpec.base_model`) so `--table` and `--rig` can draw a high-detail base character (e.g. `images/pixel-art-z`) before animating frames
- docs(images): Update `README.md`, `guide/11-images.md`, and `guide/06-models.md` with the new image models, model selection table, `--base-model` workflow, and 8 GB VRAM notes

### Fixes
- fix(sprites): Improve `--table` animation consistency: share one seed per action across its 4 frames, replace contradictory frame prompts with purely positive phrasing and 4 distinct poses per action (`idle`, `walk`, `jump`, `attack`), and anchor frames horizontally on the torso band instead of the legs

## [v3.49.3] - 2026-12-23

### Fixes
- fix(frontend): Bundled jarvis-web v0.15.3: share markdown code panel styles and copy button handler with visual feedback across all pages (including Agent and Prompts)

## [v3.49.2] - 2026-12-23

### Fixes
- fix(frontend): Bundled jarvis-web v0.15.2: ignore `answer_token` events in the agent runner log so streamed tokens stay merged instead of creating a step and answer block per token

## [v3.49.1] - 2026-12-23

### Fixes
- fix(sprites): Skeleton arms: elbows always bend the human way (back when the hand is low, forward-up when it is raised); many built-in poses bent them forward. The elbow side in action files is ignored and gone from the built-in files and the editor
- fix(frontend): Bundled jarvis-web v0.15.1: no elbow buttons in the action editor

## [v3.49.0] - 2026-12-23

### Features
- feat(sprites): Skeleton action editing on the Brain Server: `GET`/`PUT`/`DELETE /api/v1/studio/rig-actions/{name}` (the user's files; a built-in name is replaced, and deleting brings it back) and `POST /api/v1/studio/rig-actions/preview` (a draft's frames, on a skeleton sprite's character if asked); relayed; API level 16
- feat(frontend): Bundled jarvis-web v0.15.0: the Studio's action editor (pick a frame, pose it with sliders, live preview, save, copy, restore)

### Fixes
- fix(sprites): The example action's note is a `_comment`, not its description

## [v3.48.1] - 2026-12-23

### Features
- feat(sprites): The user's actions folder (`<user>/sprites/actions`) is created the first time with a README and an example (`wave.json.example`)
- feat(sprites): `--list-actions` and `GET /api/v1/studio/rig-actions` (`weapon_frames`) show frames per weapon (an archer's attack has 6, a punch 4)
- feat(frontend): Bundled jarvis-web v0.14.1: the Studio's action hints show frames per weapon

## [v3.48.0] - 2026-12-23

### Features
- feat(sprites): Skeleton animation actions are JSON files: the built-in ones in the package, your own in `<user>/sprites/actions/` (add an action, or replace a built-in one by name; read on every job, a broken file is skipped and reported)
- feat(sprites): `ai sprite --list-actions`; each action keeps its own frame time in the sheet's JSON
- feat(server): `GET /api/v1/studio/rig-actions` (relayed); API level 15
- feat(frontend): Bundled jarvis-web v0.14.0: the Studio's rig mode lists the Brain Server's actions, with a hint each

## [v3.47.2] - 2026-12-23

### Fixes
- fix(frontend): Bundled jarvis-web v0.13.1: the Studio's animation player reads the sheet's own JSON (a skeleton sprite's `-look.json` came first and the preview stayed empty)
- fix(sprites): Rig colours: skin is a skin tone (a red beard or a bandana no longer is), the outfit and pants never take skin (bare arms), a helmet without armour is metal, colour words `steel`, `iron`, `metal`, `bronze`, `ginger`; a long beard (or a dwarf's) hangs over the chest

## [v3.47.1] - 2026-12-23

### Fixes
- fix(sprites): Rig colours come from the body's own columns (a held bow doesn't count) and skip straps, belts and shadows: an archer's green tunic no longer turns brown, the hair no longer takes the bandana's shadow, a helmet takes the armour's colour instead of its highlight, an armoured knight's shield is metal; bare arms show skin with a bracer
- fix(sprites): Rig animations: a clearer idle breath, the weapon kept by the body in the jump, and a hurt that flashes and recoils

## [v3.47.0] - 2026-12-23

### Features
- feat(sprites): Skeleton animation, `ai sprite --rig` (Studio mode "Skeleton animation", `make_sprite` mode `rig`, `/sprite rig`): the model draws the character once (or `--ref` gives it), the description gives its parts (weapon bow/sword/staff, shield, hood/hat/helmet/bandana, robe/armor/tunic, elf ears, beard) and the drawing its colours, and every frame is posed from the same parts on a skeleton: the character never changes, and the attack fits the weapon (a bow is drawn and loosed, a sword swung, a staff casts). Actions idle, walk, run, attack, jump, hurt; 64x64 frames; `BASE-look.json` lists the parts and colours (`core/images/rig/`)
- feat(sprites): Tables also remove the background shut in by the character (inside a bow and its string, between the legs), which the flood fill from the border can't reach; thin light details such as a blade's highlight stay
- feat(frontend): Bundled jarvis-web v0.13.0: the Studio's "Skeleton animation" mode, with its actions (API level 14)

## [v3.46.3] - 2026-12-23

### Fixes
- fix(sprites): Table prompts no longer name a shield or a sword: since v3.46.0 a character without a shield (an archer, a wizard) got one drawn in many frames. The prompts now say "the same items as in the image" and "whatever it holds in the image"

## [v3.46.2] - 2026-12-23

### Fixes
- fix(sprites): The attack wind-up keeps the shield and the hairstyle (it used to raise both arms and drop the shield), and the last run frame swings the weapon arm back behind the body

## [v3.46.1] - 2026-12-23

### Fixes
- fix(sprites): Table frames keep each item in the same hand and on the same side of the body (the last run frame used to bring the sword in front of the shield), and the attack poses are stronger: a wind-up behind the head, a wide downward slash, a full lunge that keeps the shield, then the recovery

## [v3.46.0] - 2026-12-23

### Features
- feat(sprites): Tables keep the same items: every frame prompt repeats the character's description and requires the same weapon and shield in the same hands, nothing added or removed, in a strict side profile (the shield used to vanish and the sword to turn into a dagger or a staff between frames)
- feat(sprites): Cleaner pixels: the light fringe the background leaves around limbs is trimmed before pixelation, colour speckle (a pixel no neighbour shares, close to the colour most of them share) takes its neighbours' colour, and stray islands of a few pixels are removed, on tables, walk sheets and single sprites (`core/images/sprite_cleanup.py`)
- feat(sprites): Steadier animations: a per-frame size correction when the model draws a pose smaller or bigger (from the body's area and height, at most -15%/+20%), jump frames lifted into an arc, sharper run poses, frames downscaled to an exact size (no doubled or dropped rows)
- feat(sprites): The walk-right row of a walk sheet is always the walk-left row mirrored (the LoRA often drew it facing left), and the GIF preview plays pingpong tags as the Studio player does

### Fixes
- fix(tests): `test_smart_search_root_through_a_link` created its tree without parent folders

## [v3.45.0] - 2026-12-23

### Features
- feat(studio): The Studio on the Brain Server: `POST /api/v1/studio/jobs` draws images and pixel-art sprites as background jobs (progress per image, cancel between images, one at a time), and keeps every result as an asset in `user/studio/<id>/` (`GET/DELETE /api/v1/studio/assets`, uploads, files, main image). A relay forwards every Studio route, so all machines share the Brain Server's gallery (API level 13)
- feat(frontend): Bundled jarvis-web v0.12.0: the Studio page (`#/studio`): image, walk sheet, single sprite and animation table modes, references by drop, paste, file or from the gallery, live progress and cancel, a viewer with pixel-sharp zoom and an animation player for the sprite's Aseprite tags, file downloads, "Draw again" and delete
- feat(images): Reference images everywhere: an image config declares `supports_ref_images` (Z-Image-Turbo `false`, the FLUX.2 klein ones `true`) and `/api/v1/images/models` returns it; references for a model that refuses them get a 400; a request with references and no model uses `images/flux2-klein-4b` on the server; `asset:<id>` names a Studio asset as a reference
- feat(agents): Image tools `generate_image` and `make_sprite` (category `images`, `TOOLS_IMAGES_ENABLED`, in the default pipeline): files saved in the project, references read from it; `IMAGES_SERVER` picks the server (default the relay's Brain Server, else the local one)
- feat(agents): `/image` and `/sprite` in the agent chat draw in the background, `@image.png` is a reference, tool lines list the files written; an `@mentioned` image is described to the agent instead of pasted as text
- feat(sprites): The sprite pipeline moved into `core/images/sprite_jobs.py`, shared by `ai sprite`, the agent tools and the Studio; walk sheets also get a GIF preview

### Docs
- docs(images): Reference images, the agent tools and chat commands, the Studio and its API in the [Images](guide/11-images.md) guide; `TOOLS_IMAGES_ENABLED` and `IMAGES_SERVER` in the configuration guide

## [v3.44.0] - 2026-12-21

### Features
- feat(image): Add repeatable `--ref IMAGE` option to `ai image` to pass up to 4 reference images (PNG/JPEG/WebP), automatically defaulting to `images/flux2-klein-4b` when `--model` is not specified.

## [v3.43.0] - 2026-12-18

### Features
- feat(mcp): Support remote Streamable HTTP MCP servers (`url` + `headers` with `${ENV_VAR}` expansion, masking secrets in `ai mcp list` / `list_mcp_servers`) alongside `stdio` servers.
- feat(mcp): Add OAuth 2.1 + PKCE (`S256`) authentication for remote HTTP MCP servers (`"auth": "oauth"`), with `0600` per-server token storage (`user/config/mcp_tokens/`), ephemeral loopback callback server, and `ai mcp login <NAME>` / `ai mcp logout <NAME>` CLI commands.

## [v3.42.0] - 2026-12-13

### Features
- feat(frontend): Bundled jarvis-web v0.11.0: on a relay, the Models page edits this machine's own model configs (the ones its CLI uses) and lists the Brain Server's models beside them, with a picker for a jarvis config's `server_model`; behind a reverse proxy that serves the page under a path and marks it with `<meta name="proxy-prefix">`, the web client calls the API under that path instead of `<host>:9999`

### Fixes
- fix(server): A relay reads and writes its own model configs instead of forwarding the edits to the Brain Server; its listing shows the Brain Server's models first and then its own files, and a Brain Server refuses to save jarvis client configs, which could hide a server model of the same name

## [v3.41.0] - 2026-12-12

### Features
- feat(frontend): Bundled jarvis-web v0.10.0: the System page's Brain panel lists every loaded model with what uses it (agent runs, chats, generating and queued, for whom) or how long it has been idle, the server's limit, and an Unload button for each idle model; an older server's one model is shown as before

## [v3.40.0] - 2026-12-12

### Features
- feat(server): The Brain Server keeps several chat models loaded at once (`SERVER_MAX_LOADED_MODELS`, default 2; `1` swaps as before; `0` keeps as many as fit). A new model loads beside the others, or takes the place of the one used least recently that nothing is using; a model that does not fit in the free GPU memory unloads idle models first. Chats, agent runs and knowledge builds each hold their own model, so a chat runs on one model while an agent works on another, and loading a model no longer holds up the models already loaded. Idle unload works per model
- feat(server): API level 12: `/api/health` and `/api/v1/brain` list every loaded model and the limit, `/api/v1/stats?model=` reads one model, `/api/v1/model/load` says which models were unloaded to make room, and both unload routes free one model (`{"model": KEY}`) or all
- feat(models): `agents/default` keeps 40 of its 43 layers on the GPU (was all): it fits beside `chat/default` on an 8 GB GPU (7.3 GB together, 64k context), and runs on GPUs with less VRAM; alone it generates ~28% slower (43.9 vs 60.7 tok/s on an RTX 4060 Laptop). Set `n_gpu_layers` to `-1` in `user/models/agents/default.json` for full speed on a larger GPU
- feat(cli): `ai models status` lists every model the server has loaded and its limit, `ai models unload [NAME]` frees one model or all, and the CLI uses a running server that has the model among several it keeps loaded

### Fixes
- fix(gguf): Each GGUF model has its own engine lock and generation slot, so two loaded models generate at the same time instead of one after the other, and a load no longer waits for another model's generation (loads still run one at a time)
- fix(server): The activity line always opens with `idle` / `busy:` in English: on a server in Portuguese it said `ocupado:`, and `ai ps` and the CLI's server finder took a busy model for an agent run

### Docs
- docs(readme): The README brought up to date: several models on the Brain Server, `ai service` and the Docker images, the interface in English and Portuguese and `ai localize`, the web and VS Code clients, the current commands, and the Images and Localization guide pages
- docs(guide): Several loaded models in the Models, Interfaces and Server pages (`ai models status`, `ai models unload [NAME]`, the VS Code extension's health fields), and how to keep two models on a small GPU with `n_gpu_layers`
- docs(guide): The [Localization](guide/12-localization.md) page rewritten as a full guide: quick start, concepts (catalogs, namespaces, helper, state and statuses), the day-to-day, release and first-run workflows, every command and option, how to read the `check` report, every profile field, other projects and languages, troubleshooting and a code map

## [v3.39.0] - 2026-12-12

### Features
- feat(localize): `ai localize export` writes the catalogs as JSON for a project that reads its texts some other way: one file per language or one with them all (`--single`), flat full keys or nested by their dots (`--nested`, the shape i18next and ngx-translate read), missing keys filled with the source text on request (`--fallback`), placeholders kept as `{name}`
- feat(server): Each request is answered in the language its `Accept-Language` asks for (error details and every other text written while it is served), else in the server's language. The CLI sends its own language and relays pass it on to the Brain Server, so a client in Portuguese gets Portuguese errors from a server set to English
- feat(docker): The Brain Server in a container, an alternative to `run.sh install` and `ai service`: a `relay` image for machines without a GPU and a `gpu` image (llama.cpp and stable-diffusion.cpp with CUDA, embeddings), with compose files that run it as the user, with the home folder at the same path and the host's network (see the Server guide)
- feat(localize): `ai localize check` is easier to act on: one line of totals, then what to fix grouped by file, each group ending with the `ignore`/`revert`/`extract`/`translate` command that fixes it, texts cut to the terminal, and the extraction rejections last as information

### Fixes
- fix(localize): Texts already injected are no longer rejected when a file is extracted again, so `check` stops listing them
- fix(localize): Only texts that open like a model prompt ("You are a…", "You will be given…") are flagged as suspicious, not every UI text that starts with "You"
- fix(localize): A component split into several files keeps the keys its parts still use and extracts into the namespace its lookups resolve in; a key another text holds is asked for again before it gets a suffix; a translate batch the model fails whole is split and retried
- fix(images): The image worker no longer quits at start when the server is PID 1, as it is in a container: it checks the pid the server recorded instead of PID 1

## [v3.38.0] - 2026-12-11

### Features
- feat(i18n): The interface in the user's language (en-EN, pt-PT): CLI help and messages, agents, services and the web UI. The language is `JARVIS_LOCALE`, else the `LOCALE` setting, else the machine's language; a key missing in a language shows in `en-EN`. Catalogs in `assets/locales/<lang>/`, one `.lang` file per source file
- feat(localize): `ai localize` keeps catalogs and code in step for any project with a profile (`.agents/locale.json`): `extract` (a model picks the user-facing strings, checked against the code), `translate` (with glossary, language notes and words to avoid), `inject` (lookups put in the code, the project's build run after each file), `check`, `ignore`, `revert` and `status`. Python, C-like languages (Rust, TypeScript, C#…) and Angular templates, inline ones included
- feat(server): `GET /api/v1/locale` serves the web UI's texts in one language (`?lang=`, else the browser's, else the server's), from the bundled frontend's `locales/` or `SERVER_WEB_LOCALES_DIR` (API level 11)
- feat(frontend): Bundled jarvis-web v0.9.0: the web UI in en-EN and pt-PT with a language picker in the header, and the holographic 3D head panel beside the chat
- docs: New guide page [Localization](guide/12-localization.md), with what another project needs to use `ai localize`

## [v3.37.0] - 2026-12-07

### Features
- feat(images): Image generation on the Brain Server with stable-diffusion.cpp (`model_type: sd_cpp`): `POST /api/v1/images/generations` (OpenAI-style, `b64_json`) and `GET /api/v1/images/models`, forwarded by relays (API level 10). Shipped configs: `images/z-image-turbo` (default), `images/flux2-klein-4b`, `images/pixel-art`, `images/sprite-walk`
- feat(images): The image model and the chat model never share the GPU: an image request unloads the chat model (wait / fail / force when busy), the next chat request swaps back, idle unload frees both; the model runs in a child process that dies with the server
- feat(images): VAE tiling `auto`: decodes in tiles when the GPU has less than 7500 MB free (e.g. a speech-to-text model loaded)
- feat(images): LoRAs, prompt templates and reference images (`ref_images`) in image configs and requests
- feat(cli): `ai image PROMPT` saves images generated on the local server or `--server URL`
- feat(cli): `ai sprite` makes pixel-art sprites: 4-direction walk sheets, single sprites (`--single`) and side-view tables of animations (`--table`: idle, walk, run, attack, jump, hurt, die; `--mirror`), with real pixels, transparent background, a reduced palette, Aseprite JSON and a GIF preview
- feat(install): `ai install` → Image generation builds stable-diffusion-cpp-python with CUDA for this GPU, patching it for CUDA 13.x toolkits
- docs: New guide page [Images](guide/11-images.md)

## [v3.36.0] - 2026-12-07

### Features
- feat(agents): Tool results up to 100000 characters in an agent payload (was 25000), up to 60% of the model's prompt room (was half); results of earlier steps keep 20000 characters (was 8000); sizes count characters as the model reads them (an accented letter is one, not a `\u` escape)

## [v3.35.1] - 2026-12-07

### Bug Fixes
- fix(cli): `ai server fallback` runs as a maintenance command: it no longer loads the default model first (and failed when that model config was missing)

## [v3.35.0] - 2026-12-07

### Features
- feat(server): Relay fallback: while the Brain Server cannot be reached, a relay answers with a local model (off by default; `RELAY_FALLBACK_ENABLED` / `RELAY_FALLBACK_MODEL`). Each call probes the Brain Server first (busy is not down), the local model loads on first use and unloads when idle, the history is cut to its context, and embeddings are computed locally with the same model. Turned on/off with `ai server fallback` or the web System page (`GET/PUT /api/v1/brain/fallback`, API level 9)
- feat(server): Answers from the local fallback model carry a notice: an SSE `notice` event (or `notice` field) in chats, an `info` event in agent runs, printed by the CLI; `jarvis` clients pass a server's notice on
- feat(models): A `jarvis` model config may set `fallback_model` to answer locally while its server is down
- feat(server): The server's activity line names who each generation is for (`busy: 1 generating · for think: agent: …`); `jarvis` clients send `client {host, activity}`, browsers show the paired device or address; `/api/v1/brain` returns the brain machine's activity
- feat(server): `POST /api/v1/brain/unload` frees the brain machine's model (a relay forwards it to its Brain Server); 409 while in use
- feat(install): Detect AMD GPUs and install llama.cpp with Vulkan
- feat(frontend): jarvis-web v0.8.0: System page fallback switch and model choice, brain activity line and Unload button; the chat shows the fallback notice under a reply

### Bug Fixes
- fix(process): Remove the PID file on Windows exit
- fix(agents): Keep the chat's console handle on Windows across model loads

## [v3.34.0] - 2026-12-07

### Features
- feat(agents): Older tool results keep up to 8000 characters in the agent payload (was 1500), and the Context Sentinel and `/compact` only distill results larger than 8000 characters (was 2000)

## [v3.33.0] - 2026-12-07

### Features
- feat(agents): Tool results up to 25000 characters in an agent payload (was 12000), capped at half of the model's prompt room (was a quarter); execute_command keeps the last 25000 characters of stdout and stderr (was 2000), fetch_url returns 25000 by default (was 12000) and MCP non-text content is cut at 25000 (was 2000)

## [v3.32.0] - 2026-12-06

### Features
- feat(server): Prompts and pipelines saved from the web go to `user/`, so they survive restarts (`system/` is rewritten from the shipped templates on every start): saving a built-in file makes a user copy that overrides it, deleting that copy reverts to the default, and a built-in-only file can't be deleted (409); listings carry `source` and `has_default`
- feat(server): Model configs can be read, saved, created and deleted from the web (`/api/v1/model-configs/{key}`, user folder, same rules); a relay server forwards these calls to its Brain Server with its pairing token (API level 8)
- feat(frontend): jarvis-web v0.7.0: Models page; built-in vs edited files and "Reset to default" in the prompt and pipeline editors

## [v3.31.1] - 2026-12-06

### Bug Fixes
- fix(knowledge): A server run sees only its own project's knowledge: sources registered for another project, loaded into the same store by an earlier run, are left out (a run in one project answered from another project's knowledge)

## [v3.31.0] - 2026-12-06

### Features
- feat(server): Agent runs can compact a session (`action: "compact"` with `session_id`), as the TUI's /compact: context compressed, memory consolidated, a message says what was done (API level 7)
- feat(server): GET /api/v1/agent/pipelines returns each pipeline's slash `command` (/plan, /knowledge) for clients

### Bug Fixes
- fix(cli): No abbreviated top-level options, so `ai knowledge build --mode` is not read as `--model`
- fix(agents): The read-only chat agent answers with the file instead of calling write_file: its prompt says so, and an unauthorized write tool gets that hint

### Documentation
- docs: VS Code section in the server guide

## [v3.30.0] - 2026-12-06

### Features
- feat(server): Several agent runs at once (SERVER_AGENT_MAX_RUNS, default 2), each in its own folder with its own tools, session and memory, sharing the model; GET /api/v1/agent/runs lists them (API level 6)

### Bug Fixes
- fix(agents): Concurrent model calls no longer share the engine's system prompt, the output file or the stop signal; cancelling a run stops only its own generation

## [v3.29.1] - 2026-12-06

### Bug Fixes
- fix(agents): The `chat` pipeline lists its tools in full (pipelines may set `tool_categories`), and a client persona can no longer break the output protocol

## [v3.29.0] - 2026-12-06

### Features
- feat(agents): Add the `chat` pipeline: one read-only agent that answers in an editor chat and proposes changes as SEARCH/REPLACE patches
- feat(server): Agent runs take `system_prompt` (a client's persona) and stream the answer as it is written (`answer_token` events); API level 5

## [v3.28.0] - 2026-12-06

### Features
- feat(knowledge): Readable `ai knowledge list` (settings card, coverage bars, sources) and `ai knowledge list all` (one line per project)

### Bug Fixes
- fix(knowledge): `ai knowledge sync` includes files from older builds without a recorded source sha, and never copies identical files

## [v3.27.0] - 2026-12-06

### Features
- feat(knowledge): Add `ai knowledge sync HOST` to exchange a project's knowledge with another server, file by file (the version built from the current source wins); the CLI pairs with remote servers and keeps their tokens

## [v3.26.0] - 2026-12-06

### Features
- feat(server): Browsers on the server's own machine need no pairing (SERVER_TRUST_LOCALHOST, default on; loopback address and host, no proxy headers)
- feat(server): Add POST /api/v1/embeddings; relay machines compute memory and knowledge embeddings on their Brain Server (VECTOR_EMBEDDING_URL) instead of loading the model

### Maintenance
- chore(frontend): jarvis-web v0.6.0 (page kept in the URL, "Local" device indicator)

## [v3.25.0] - 2026-12-06

### Features
- feat(server): Add GET /api/v1/brain with the brain machine's GPUs, queue and instance counts (API level 4)

### Maintenance
- chore(frontend): jarvis-web v0.5.0

## [v3.24.0] - 2026-12-06

### Bug Fixes
- fix(tools): List the knowledge and memory tools in the pipeline editor's tool list
- fix(tools): Leave out only a tool whose name clashes with another category instead of the whole category
- fix(agents): Keep the user's request in pruned history and transcripts

### Maintenance
- refactor(models): Update agent model configurations
- chore(frontend): jarvis-web v0.4.0

## [v3.23.0] - 2026-12-06

### Features
- feat(server): Add GET /api/v1/instances listing the running JARVIS instances for paired devices
- feat(server): Show which generation holds the engine slot and which requests are queued
- feat(cli): Add ai ps (and ai sessions running) to list the running JARVIS instances
- feat(registry): Record the folder, command, agent session and knowledge build progress of each instance

### Maintenance
- refactor(tools): Move every tool category into its own folder under src/ai/tools
- chore(frontend): jarvis-web v0.3.0

## [v3.22.0] - 2026-12-05

### Features
- feat(knowledge): Add a session estimate from the time between calls to the build progress
- feat(knowledge): Show a spinner while the knowledge build starts and scans files

### Performance
- perf(memory): Load the embedding model on first use instead of at start

### Maintenance
- chore(models): Log the local server notice instead of printing it
- docs(knowledge): Add the exported project knowledge under .agents/knowledge

## [v3.21.0] - 2026-12-05

### Features
- feat(knowledge): Copy the built knowledge into the project with --export
- feat(knowledge): Let builds pick several kinds from the CLI, the API and update_knowledge
- feat(models): Add the gemma4-kb config for knowledge builds of large files
- feat(knowledge): Rewrite the docs prompt as a guide for coding assistants
- feat(knowledge): Add a symbols build step that describes every class and function
- feat(knowledge): Add a JSON repair module for malformed model output

### Bug Fixes
- fix(gguf): Drop the hardcoded User: stop strings and let the model config set its own
- fix(knowledge): Read the build reply straight from the model so quoted <think> tags don't drop output
- fix(knowledge): Turn tool interception off while building so quoted tokens don't cut the output
- fix(knowledge): Pin the symbols source_path to the built file and allow empty symbol lists

### Maintenance
- docs(knowledge): Document the symbols step and the new per-file guide
- chore(docs): Remove old docs and knowledge

## [v3.20.0] - 2026-12-04

### Features
- feat(voice): Route each spoken request to the chat or the agent (WAKE_TARGET=router)
- feat(voice): Honour 'agente, ...' on the chat target too
- feat(voice): Show the agent's runs in 'ai voice' with the chat UI's renderer

### Bug Fixes
- fix(voice): Silence Triton FP-fusion warning printed mid-answer by the TTS
- fix(voice): Let Ctrl+C stop 'ai voice' while an answer is being spoken
- fix(agent): Skip modules without get_instance (the voice module) when registering tools

### Maintenance
- docs(voice): Document the voice router and 'ai voice --target'
- docs(agents): Say the Librarian can read files but has no shell or web tools

## [v3.19.0] - 2026-12-04

### Features
- feat(voice): Talk to the chat with 'ai voice' (wake word + speech to text) — say "hey jarvis", the text goes to the plain chat and the answer is spoken; 8 s follow-up without the wake word; the wake word comes from the jarvis-wake package, the text from a jarvis-stt service (VOICE_INPUT_*, WAKE_* settings)
- feat(install): Add the Voice Input engine (jarvis-wake)

### Bug Fixes
- fix(chat): Keep accents and other non-ASCII text in streamed answers
- fix(agent): End the turn as done when the answer to the user asks nothing
- fix(knowledge): Keep files that share a name without extension apart in the store
- fix(models): Pass GGUF sampling penalties to llama.cpp when the config sets them

### Maintenance
- ci: publish to the package index on every push to master
- refactor(voice): Remove the unused microphone and the command executor stub
- docs(voice): Document 'ai voice', its engine and settings
- docs: Point links to the renamed tugapse/jarvisai repository

## [v3.18.1] - 2026-12-04

### Bug Fixes
- chore(frontend): jarvis-web v0.2.1 — a session open in a terminal is listed once, titled with its first request; the agent's raw plain output (`____@` sections) is replaced by its message instead of shown as text

## [v3.18.0] - 2026-12-04

### Features
- feat(agent): Share ai agent chats with the local server so the web UI can follow and drive them — the web UI's agent page lists the `ai agent` chats running on the server's machine and opens one live (turn in progress, approvals, cancel, next message); the terminal still runs every turn; `POST /runs` refuses a session open in a terminal (409); `/api/v1/agent/attached` routes; `ai agent --no-share` / `AGENT_SHARE_SESSION`

### Maintenance
- chore(frontend): jarvis-web v0.2.0 — follow and drive terminal sessions from the agent page
- chore(models): Raise default n_ctx to 42000
- docs: Regenerate docs data

## [v3.17.1] - 2026-12-03

###  Bug Fixes
- fix(agent): Run MCP commands called as tools through their server; strip @ROOT from web_read URLs — `browser_find` & co. called directly now run via `playwright(action='execute', ...)` with a hint for next time; `list_tools` shows how to run a command; `web_read` drops a leading `@ROOT/` and names the bad URL in its error

## [v3.17.0] - 2026-12-03

### Features
- feat(memory): Consolidate similar memories; ai memory and /memory — groups of similar memories are rewritten by the model as the statements true now (newer wins, the user's word over reflections) on /compact and after a run that reflected; `ai memory list|search|show|forget|restore|conflicts|consolidate` and `/memory` in the agent chat; reflections no longer store repeats or supersede user facts
- feat(memory): Memories about changed files and unused memories go stale — distilled observations and episodes keep file fingerprints and are flagged "may be outdated" (and left out of the injected memory) when a file changes; lifetimes per kind counted from the last recall (`LTM_EXPIRE_DAYS`)
- feat(memory): Newer facts supersede the memories they update — `remember` checks similar memories with the model (same / updates / unrelated), marks the outdated ones superseded (kept, never deleted), accepts `replaces`; recalled memories show their date and id
- feat(agent): Pipeline shortcuts in the agent chat; /knowledge and /plan — a pipeline file with `"command": "/name"` gets a chat command; new `plan` pipeline to polish an idea into a plan without changing anything
- feat(chat): Run the chat on the alternate screen with the new header
- feat(agent): Full-screen agent chat with pinned header and approval panel — alternate screen restored on exit, animated header, input and status bar pinned, scrollable transcript, clearer approval panel (`TUI_FULLSCREEN`)
- feat(agent): Introduce session compaction and memory reflection (`/compact`)
- feat(server): Implement server control interface
- feat(chat_ui): Add model switching capability and CLI session separation

### Bug Fixes
- fix(agent): Guide truncated file reads; ignore a nameless ____@tool — the truncation note names the exact next part to read
- fix(llm): remove unused print_mode parameter in LLMProvider

### Refactors
- refactor(gpu_advisor): Update logging mechanism in server interaction

### Maintenance
- docs(config): Update idle unload timeout defaults
- docs(cli): Update model commands and server interaction documentation
- test(brain_hub): Update idle unload loop condition
- chore: update version to 3.16.0 in pyproject.toml

## [v3.16.0] - 2026-12-02

### Features
- feat(knowledge): knowledge build shows the files it will touch and asks y/n
- feat(config): Write every module's *_ENABLED key to config.json
- feat(agents): Plain is the default agent response format
- feat(agents): Plain response format for agents (AGENT_RESPONSE_FORMAT xml|plain)
- feat(tools): Tools declare in code that they need approval (@tool(hil=True))
- feat(models): Use a JARVIS server running on this machine for local models

### Bug Fixes
- fix(gguf): Apply enable_thinking and chat_template_kwargs to the chat template

### Refactors
- refactor(voice): Move the microphone into the voice module; PyAudio only when voice runs
- refactor(agents): Remove direct event propagation between Agent and Orchestrator

### Maintenance
- Merge tag 'v3.15.0' into develop

## [v3.15.0] - 2026-12-01

### Features
- feat(knowledge): ai knowledge query, a knowledge agent over all projects: only the knowledge and memory tools, over every project in the knowledge registry and every project's long-term memory, from any folder (chat, or one question)

## [v3.14.0] - 2026-11-30

### Features
- feat(service): Run the Brain Server as a background service (ai service): install / status / start / stop / restart / enable / disable / logs / uninstall, always with no model loaded. Linux uses a systemd user service; Windows uses a Task Scheduler task with a supervisor that restarts the server after a crash

### Bug Fixes
- fix(cli): python src/ai/main.py runs without PYTHONPATH

### Maintenance
- docs(service): Document ai service in the server and development guides

## [v3.13.0] - 2026-11-27

###  Features
- feat(hf): Local-first resolution for Hugging Face model loading: cached models load without contacting the Hub, and HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE are respected
- feat(vector_memory): Embedding models load from a local path when available
- feat(knowledge): Knowledge Graph, a 3D viewer for the knowledge base (docs/)

###  Maintenance
- docs(knowledge): Document the Knowledge Graph viewer in the README and guide
- chore: Remove old files

## [v3.12.1] - 2026-11-19

###  Bug Fixes
- fix(cli): An interrupted command exits 130 (Ctrl+C) or 143 (SIGTERM); a stopped server still exits 0

## [v3.12.0] - 2026-11-19

###  Features
- feat(agent): Add --full-access/--yes: tools run without asking for that run (enabling an MCP server still asks)
- feat(agent): One-shot agent runs exit 1 on error

###  Bug Fixes
- fix(cli): -i works with every engine, including jarvis clients; a missing image is an error
- fix(cli): A missing -s/-sf system prompt is an error instead of being ignored
- fix(cli): An unknown -t task is reported without a Python traceback
- fix(cli): --session-id outside ai agent warns that it is ignored
- fix(models): models generate has templates for every type and keeps an existing config unless --force

###  Maintenance
- test(cli): CLI integration tests run against a stub Brain Server instead of a model (no GPU)
- test(cli): Agent mode tests with scripted agent turns
- test(cli): Tests for models generate, tools create and config reset

## [v3.11.0] - 2026-11-18

###  Features
- feat(server): Unload the model after SERVER_IDLE_UNLOAD_MINUTES without use

## [v3.10.1] - 2026-11-16

###  Bug Fixes
- fix(tools): User tools load again on every agent run of the server

## [v3.10.0] - 2026-11-16

###  Features
- feat(knowledge): Document every text file when no extensions are given

###  Bug Fixes
- fix(models): Qwen 3.5 sampling and no thinking in the qwen3 chat config

###  Maintenance
- chore(models): Recommended sampling and sane output limits in model templates
- chore(models): Add the qwen3 chat model
- docs(tools): Point to my own user tools in jarvis-user-tools

## [v3.9.1] - 2026-11-15

###  Bug Fixes
- fix(install): Pin llama-cpp-python to 0.3.36

## [v3.9.0] - 2026-11-15

###  Features
- feat(agents): Reply to agent questions in one-shot runs
- feat(agents): Agent-friendly sampling, English command output, clearer failures
- feat(agents): oneshot_hil_tools pipeline key and release task fixes
- feat(templates): Make the release task project-agnostic
- feat(templates): Add a full git-flow release task (everything except push)
- feat(agent-chat): cleaner transcript, Markdown answers and @ completion fixes
- feat: CLI sub-commands, layered docs and a round of stability fixes
- feat(agents): knowledge base, long-term memory, tool categories and edit safety
- feat(server): Relay mode, agents run here and inference on the Brain Server

###  Bug Fixes
- fix(tools): Coerce tool params to their types and guard write_file

###  Maintenance
- chore(gemini): Add lite model configuration
- chore: Keep FINDINGS.md and DOCUMENTATION_PLAN.md as local notes
- build: declare prompt_toolkit as a dependency
- update prompts
- (chore) Add knowledge
- update knowledge
- chore(release): Bump version to 3.9.0

## [v3.8.1] - 2026-11-14

###  Bug Fixes
- fix(gguf): Stop the CUDA abort on long prompts when the GPU fills up

###  Maintenance
- chore(release): Bump version to 3.8.1

## [v3.8.0] - 2026-11-13

###  Features
- feat(cli): Offer alternatives when the model does not fit in the GPU

###  Maintenance
- chore(release): Bump version to 3.8.0

## [v3.7.0] - 2026-11-13

###  Features
- feat(server): Never swap the model out from under running work
- feat(core): Shared process registry with what each instance is doing

###  Bug Fixes
- fix(cli): Do not hang on a stdin pipe nobody writes to
- fix(jarvis): Show the server's error reason, set server_model, keep run.sh exit code

###  Maintenance
- chore: Update templates
- chore(release): Bump version to 3.7.0

## [v3.6.0] - 2026-11-13

###  Features
- feat(server): Agent sessions, detached runs, any-folder workdir and pipeline editor API
- feat(server): Serve a versioned frontend from a bundled tar.gz
- feat(agent): Browse and create folders in the agent workspace
- feat(server): Ship the first release with TOTP approvals off
- feat(server): Pair devices and protect routes that change state
- feat(server): Accept images in chat and run agents over the API
- feat(server): Add stats, unload, shutdown and per-request sampling
- feat(jarvis): Send the server's config key as the model name
- feat(agent): Render one-shot --agent runs with the chat UI renderer

###  Bug Fixes
- fix(agent): Keep web agent tools inside the run's workdir
- fix(server): Notice dropped agent streams and expose the current run
- fix(server): Load the model each request names and swap it safely
- fix(gguf): Unload models safely and stop the crash on the second free
- fix(agent): Show the resume hint after an API error in one-shot runs
- fix(jarvis): Raise LLMAPIError on network and server errors
- fix(llm): Return the text from chat(stream=False) in GGUF and Ollama
- fix(agent): Send the full system prompt and keep non-ASCII text

###  Maintenance
- chore(frontend): jarvis-web v0.1.0
- docs: Remove SERVER_AGENT.md
- test(mcp): Move live Playwright fixtures to module level
- chore(release): Bump version to 3.6.0

## [v3.5.0] - 2026-11-12

###  Features
- feat(agent): Split built-in tools into modules and add SELF target
- feat(agent): Recover agent responses missing the <response> wrapper
- feat(agent): Add --resume flag with interactive session picker
- feat(agent): Add interactive prompt_toolkit agent chat

###  Bug Fixes
- fix(llm): Retry transient API errors and stop treating them as bad output
- fix(mcp): Harden MCPBridge and add tests that drive it like the agent
- fix(agent): Make human-in-the-loop and interrupts work with the chat UI
- fix(ai): Improve MCP tool response error handling and content formatting
- fix(ai): Support both input_schema and inputSchema for MCP tools

###  Maintenance
- docs(templates): Refine agent prompts and task templates
- chore(tools): Remove the unused tcp_client_tool
- chore(release): Bump version to 3.5.0

## [v3.1.3] - 2026-11-11

###  Features
- feat(api): Initialize session and prompt management routers
- feat(memory.rag_engine): Add RAG engine with ingest and retrieve

###  Bug Fixes
- fix tests
- Fix help message formatting for 'run-tests.sh' script

###  Maintenance
- Refactor CLI integration test model configuration: update model name and properties for gemma4
- Refactor device handling in HuggingFaceModel and T5Model: improve GPU input management by checking model device attribute
- Refactor ProgramSetting to inherit from Enum and update usage in Program class
- Refactor chat header printing into a separate method and clean up console handling in the run method
- Refactor model loading and shutdown processes, enhance argument descriptions, and update test script comments
- Refactor test scripts and remove deprecated files
- Enhance test scripts to increment TEST_CASES on successful verifications
- Refactor JARVIS model integration and update system prompt handling across modules
- Remove system prompt template and update schemas for prompt handling
- Refactor CLI argument handling and remove remote connector module
- Add JARVIS model support and refactor engine manager for model instantiation
- Add windows e2e Tests
- Add load_llm_params into base class
- chore(config): Update configuration loading and argument handling
- refactor(config, direct): Update config loading and refine file writing logic
- perf(chat): Improve command execution simulation logic
- Update docs phase 1
- test(e2e): Add comprehensive end-to-end tests and utilities

## [v3.4.0] - 2026-11-04

###  Features
- Update operational protocols, add new model configurations for Gemini and Gemma, and enhance XML response parsing
- Add initial templates for action plan and thought process; update gemma4 model configuration
- Enhance operational protocols and add new model configuration for Gemini and Gemma
- Add automated release preparation task following Gitflow conventions
- Add clear_pycache.sh script and update DirectoryManager instantiation in tests
- Introduce multi-agent orchestration system with defined roles
- Introduce DirectoryManager and ProcessManager; enhance process handling and directory management
- Update AI engine configuration and enhance timeout settings in JarvisAiModel
- Refactor session management; replace SessionVault with AgentSessionManager and update related components
- Introduce AgentOrchestrator and enhance MCP server integration; add TCP client tool and update response parser
- Update README and scripts; enhance build process and dependency management
- Add .gitattributes and update .gitignore; enhance Windows CLI integration tests and error handling
- Add compile and launcher scripts; update .gitignore and README for new build process

###  Bug Fixes
- Simplify root directory retrieval and update fallback path handling
- Update default location parameter in GeminiAPIModel constructor to 'global'
- Fix windows scripts and error output

###  Maintenance
- Refactor AI Tools Documentation and Enhance LLM Connector
- Update docs draft
- Enhance documentation across services and tools
- Improve dependency installer and engine management; enhance GPU detection and update Gemini API integration
- Update docs
- Enhance agent orchestration and session management
- Rename memory module to vector_memory
- Rename hydrate method to get_session in SessionVault; update related references in MessageOrchestrator
- Reorganize MDs
- Update script shebang and improve UI functions; add documentation for tools and modules

## v3.3.0

- Refactor CLI integration test model configuration: update model name and properties for gemma4
- Refactor device handling in HuggingFaceModel and T5Model: improve GPU input management by checking model device attribute
- Refactor Hugging Face model integration: streamline class structure, enhance parameter extraction, and improve message handling
- Refactor ProgramSetting to inherit from Enum and update usage in Program class
- Refactor chat header printing into a separate method and clean up console handling in the run method
- Refactor model loading and shutdown processes, enhance argument descriptions, and update test script comments
- Fix help message formatting for 'run-tests.sh' script
- Refactor test scripts and remove deprecated files
- Enhance test scripts to increment TEST_CASES on successful verifications
- Refactor JARVIS model integration and update system prompt handling across modules
- Remove system prompt template and update schemas for prompt handling
- Refactor CLI argument handling and remove remote connector module
- Add JARVIS model support and refactor engine manager for model instantiation
- Add windows e2e Tests
- Add load_llm_params into base class
- feat(api): Initialize session and prompt management routers
- chore(config): Update configuration loading and argument handling
- refactor(config, direct): Update config loading and refine file writing logic
- perf(chat): Improve command execution simulation logic
- Update docs phase 1
- feat(memory.rag_engine): Add RAG engine with ingest and retrieve
- test(e2e): Add comprehensive end-to-end tests and utilities

## v3.2.0

### [Added]
- feat(assets/templates/task/create-code-documentation.md, src/ai/cli_args.py, tests/test_category_2_single_turn.sh, tests/test_category_4_config_state.sh): Update task directory structure and references
- feat(ai): Add resolve_path_and_get_content and extend tests
- feat(run): Set TQDM_DISABLE and PYTHONPATH env vars
- feat(ai): Refactor and simplify session hydration logic
- feat(cli): Expand autocompletion options and pipeline config lookup
- Add small script files and update args

### [Changed]
- Refactor(cli_args): Improve task/template handling and input routing
- refactor(main): Move load_args() to start of run to initialize parser and args
- refactor(ai-package): Migrate imports to ai.* and adjust references
- refactor(imports): Standardize internal imports to ai.* package paths
- chore(setup): Add initial package.json
- refactor(llm): Enhance type hinting and tool parsing robustness
- refactor: Increase command execution timeout to 180 seconds
- build(setup): Automatically create virtualenv and install dependencies

### [Fixed]
- fix(docs): update references to ProgramConfig in multiple files

### [Documentation]
- docs(readme): Update version badge and documentation references

## v3.1.3

### [Added]
- feat(ai-project-documentation): Add script to generate project documentation.
- feat(knowledge_graph): Integrate KnowledgeGraph with orchestrator surface.
- feat(tools): Add dynamic user tool loader and tool skeleton generation.
- feat(server): Add model-configs endpoint to list model configurations.
- feat(prompt_manager): Add aliases for prompt management (read, create, update).
- feat: Enhance chat service with improved session routing and system prompt handling.
- feat: Add prompt management endpoints and schemas.
- feat: Implement agent architecture with event handling and agent mode in chat.
- test(tests): Add extensive test suite, tooling, and fixtures.
- Add base CSS styles for dark and light themes.

### [Changed]
- refactor(tests): Align imports to the new ai.* package layout.
- refactor(ai): Rename `ensure_list` and update call sites.
- Make prefix command completion consider leading slash.

## v3.1.1

### [Fixed]
- fix(engine): Update vertex AI parameter retrieval in Gemini model instantiation

### [Changed]
- Refactor(config): Remove config.json and update ProgramSetting for improved clarity and organization
- Refactor(core/config): Centralize CLI config handling and lazy LLM init

### [Added]
- add FE build to be served by the fast api server

## v3.1.0

### [Added]
- feat(server): Improve shutdown flow and add frontend assets.
- feat(core,server,kg): Implement knowledge graph and structured LLM output.
- feat(server): Implement comprehensive session management API.
- feat(server): Introduce server watchdog and dynamic sessions.
- feat(llm-server): Implement robust model unloading and server architecture.

### [Changed]
- feat(llm_connector): Use ResponseParser for LLM responses.
- refactor(core): Enhance persistence and model configuration, including session state hydration and support for larger context windows.
- Changed default application path.

## v3.0.0

### [Added]
- feat(agent): Implement advanced file search and local LLM caching
- feat: Introduce `SpeechBridge` for enhanced voice output and agent personas
- Implement VibeVoiceEngine for real-time text-to-speech generation and playback.
- Integrate VibeVoiceEngine into the main program for streaming audio output.
- Add VOICE_ENGINE to EngineType enum and engine registry.

### [Changed]
- Refactor LLMConnector to use XML for structured agent communication.
- Implement tolerant XML parsing with auto-repair for LLM responses.
- Update `_execute_llm_call` to use unique temporary files for output capture.
- Standardize agent prompt templates to enforce XML output format.
- refactor(voice): Decouple voice engine into modular base and VibeVoice
- Update install_engines.py to support VibeVoice installation with specific notes.
- Enhance program startup with _load_modules for optional engine initialization.
- Improve KeyboardInterrupt handling to abort active voice output.
- Refactor shared dependency uninstallation logic in install_engines.py.
- Add vertex_ai property to gemini-25-pro model configuration.

### [Documentation]
- docs(llms): Update direct.py description and Gemini model config
- update docs
- add documentation

## v2.2.0

- and update logic * Renamed `CLEAR_CONSOLE` to `ALLOW_CLEAR_CONSOLE` for clarity and consistency with new configuration semantics. * Updated all references to use the new variable name, aligning behavior with argument-based control logic. * This change centralizes console-clearing decision-making through `func.ALLOW_CLEAR_CONSOLE`, improving configurability.
- refactor: Remove --model-name requirement for --generate-config and introduce model-type-specific config defaults - Updated `cli_args.py` to remove validation for --model-name when using --generate-config. - Removed --model-name argument from `main.py`'s config group, as it's no longer required. - Refactored `model_config_manager.py` to generate model-specific default configs based on type (OLLAMA, CAUSAL_LM, GGUF) instead of a unified default. - Eliminated the command-line interface for generating configs, now handled via model-type-driven logic. - Simplified config creation by replacing generic defaults with per-model-type tailored properties.
- feat: Enhance Direct AI Module with Session Management and Handler Integration
- chore: Update documentation and code to improve clarity and consistency.
- feat: Add GPU acceleration support and enhance logging Support Vulkan and CUDA configurations with environment variables and device detection. Added GPU-specific methods for cache management and refined log file naming sanitation. This enables hardware-accelerated inference while improving system reliability.
- Merge branch 'develop' of https://github.com/tugapse/ai into develop
- feat: Add GPU inference support and parameter configuration across models
- feat: Add GPU inference support and parameter configuration across models
- Merge branch 'develop' of https://github.com/tugapse/ai into develop
- Merge tag 'hotfix-20250715' into develop
- Merge branch 'hotfix/hotfix-20250717'
- fix windows paths
- fix: Add ERROR level logging and fix token buffer return in think parser
- Merge tag 'release-20250713' into develop

## v2.1.0

- orrected function name from get_formated_text to get_formatted_text in functions.py. Added short aliases -pl and -pdb for --print-log and --print-debug in main.py. Modified output handling to include newline after \r and stripped whitespace from token buffer in think_parser.py.
- refactor: Use shared formatted text function for logging and update command-line arg default Move color-coding logic to helper function for consistent formatting across log, debug, and out. Add get_formated_text() to centralize styling based on level. Update --msg argument default to None for configuration flexibility. * Refactored log(), debug(), and out() to use get_formated_text() for consistent color-coding. * Added get_formated_text() to handle COLOR-based formatting per level (ERROR, WARNING, DEBUG). * Changed --msg argument default from "hello :)" to None to allow optional input. * Improved maintainability by centralizing styling logic. * Ensures logging and output respects PRINT_LOG/PRINT_DEBUG settings.
- feat: Add functions module and update logging utility fix: Change logging level from CRITICAL to ERROR refactor: Update thinking animation handler docs: Add .vscode/* to .gitignore and delete launch.json
- feat: Add ProgramSetting import and remove log level parameters
- feat: Add configuration support and improve logging consistency
- Merge tag 'hotfix-20250713_1' into develop
- Merge branch 'hotfix/hotfix-20250713_1'
- chore: Bump version to 2.0.1
- fix: Handle Windows path escaping and safe default for template injections This change addresses two issues: * Escapes backslashes in paths to ensure compatibility with Windows systems by replacing "\\\\" with "\\\\\\\\". * Adds a default empty list for "INJECT_TEMPLATES" to prevent AttributeError when the key is missing. Both updates improve reliability and cross-platform functionality.
- perf: Ensure pip is up-to-date before installing dependencies
- Merge tag 'hotfix-20250712_1' into develop
- Merge tag 'release-20250712_1' into develop

## v2.0.0

- Merge branch 'hotfix/hotfix-20250712_1'
- refactor: Remove empty lines after method definitions for cleaner code structure
- Merge branch 'release/release-20250712_1'
- feat: Add frequency_penalty parameter and update model parameter handling
- feat: Update configuration and logging settings for enhanced debug and print options
- Move files around
- move code into src/ai folder
- feat: Add build script and dependency installer for LLM models
- added tests
- feat: Update Qwen3-HF model configuration parameters
- Merge branch 'master' of https://github.com/tugapse/ai into develop
- Merge tag 'hotfix-20250711' into develop
- Merge tag 'release-20250711_1' into develop

## v1.5.0

- nditional logic based on the JSON config
- Add new readme.md
- Fix: Ensure alternating roles in chat messages
- remove unused file
- Below is an explanation of what this patch does:
- changed bash ans cmd files
- temp
- The provided code snippets show changes made to a Python project that interacts with an AI language model (OllamaModel). Here's a summary of the modifications:
- Below is an overview of whats been changed and why:
- remove cache
- huggingface working, kind of....
- Add model Params to program file
- add image parameter
- Extract logic to base class from ollama model
- test in windows
- temp commit
- renamed init to main and added .gitignore
- renamed init to main and added .gitignore
- changed bash ans cmd files
- changed bash ans cmd files
- Merge tag 'hoyfix-20250612' into develop
- **cli_args.py:** 1. Imports have been updated to include `ProgramSetting`. 2. The order of some checks has been slightly rearranged. 3. Hard-coded paths in the code have been replaced with references to `ProgramConfig.get_current().config` and `ProgramSetting` constants.
- updated templates
- fix system templates key
- fix if no user config is provided
- Merge user config insted of replace
- add strip
- add terminal pipe
- fix config paths
- Add --no-log, --no-out
- fix output filename argument
- fix images
- fix images in direct ask
- revert to default config and Ollama impl
- huggingface working, kind of....
- update model settings
- add union typing
- Add model Params to program file
- add image parameter
- Extract logic to base class from ollama model
- add image|images to cli argument and load filename into chat images
- change ollama default endpoint
- rename sh file
- fix load files
- test in windows
- temp commit
- update requirements.txt
- temp
- feat: Add control role and improve thinking animation handler
- The provided code snippets show changes made to a Python project that interacts with an AI language model (OllamaModel). Here's a summary of the modifications:
