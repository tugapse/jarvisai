# 7. Server (Brain Server)

The Brain Server lets one machine — usually the one with the GPU — run the models, the agents and
the web UI for every other device: another computer's terminal, a phone, a tablet.

- [Why a server](#why-a-server)
- [Starting it](#starting-it)
- [Three ways to use it](#three-ways-to-use-it)
- [Relay mode](#relay-mode)
- [Security](#security)
- [The web UI](#the-web-ui)
- [Agents from the web](#agents-from-the-web)
- [VS Code](#vs-code)
- [Several models](#several-models)
- [Keeping it running](#keeping-it-running)
- [Docker](#docker)
- [API overview](#api-overview)
- [Settings](#settings)
- [Code map](#code-map)

---

## Why a server

Big models need a big GPU, and loading one takes time and memory. The server loads the model
**once** and keeps it, and everything else connects to it:

```
   phone / tablet ──(web UI)──┐
                              │
   laptop ──(jarvis model)────┼──►  Brain Server (GPU box)
                              │       model · agents · tools · web UI
   laptop ──(relay mode)──────┘
```

## Starting it

```bash
./run.sh install            # once: pick "Neural Hub (Main PC Server)" (FastAPI, uvicorn)
./run.sh server             # listens on SERVER_HOST:SERVER_PORT (default 0.0.0.0:9999)
```

The model it loads first is the usual default (`MODEL_CONFIG_NAME` / `--model`); requests can ask
for another model config, which loads beside it (up to `SERVER_MAX_LOADED_MODELS`, default 2) or
takes the place of the one used least recently (see [Several models](#several-models)).
Without `--model` it can start empty and load on the first request. After
`SERVER_IDLE_UNLOAD_MINUTES` (default 10) without use it unloads each model to free the GPU.

Open `http://<server-ip>:9999` in a browser for the web UI.

## Three ways to use it

| From | How | What runs where |
|------|-----|-----------------|
| **Browser** (phone, tablet, PC) | Open the server's address; pair the device once. | Everything on the server. |
| **Another machine's CLI** | A model config with `"model_type": "jarvis"` (e.g. `models/jarvis-remote.json`), then `./run.sh --model jarvis-remote ...` | Chat/agents/tools run locally; only model calls go to the server. See [Models › jarvis](06-models.md#jarvis-brain-server). |
| **Another server** | `./run.sh server --relay http://gpu-box:9999` | A second server (web UI, agents, tools) on this machine; only inference goes to the Brain Server. |

## Relay mode

```bash
./run.sh server --relay http://gpu-box:9999      # or set SERVER_RELAY_URL and run: ai server
```

The machine running the relay serves its own web UI, runs agents **with its own files and tools**,
and sends only the model calls to the Brain Server. The web UI lists the Brain Server's models.

Use it when the GPU is on one machine but the files you want agents to work on are on another.
A relay pointing at itself is detected and refused.

Embeddings (long-term memory, knowledge search) also come from the Brain Server
(`POST /api/v1/embeddings`), so the relay machine never loads the embedding model; the memory
database itself stays on the relay machine.

### Fallback when the Brain Server is down

A relay can answer with a model of its own machine while the Brain Server cannot be reached. It is
**off by default**: keep it off on a machine without a GPU, where loading a model is slow.

```bash
ai server fallback                       # status: on/off, model, calls answered locally, last one
ai server fallback on agents/gemma4-gguf # turn it on with a local model config
ai server fallback model small           # choose another local model
ai server fallback off
```

The web client's **System** page has the same switch and model choice (paired devices). Both apply
to the running relay at once and save `RELAY_FALLBACK_ENABLED` / `RELAY_FALLBACK_MODEL` in
`config.json`; with no relay running, the command only writes `config.json`.

When it is on, every model call first asks the Brain Server (`/api/health`, 2 s to connect).
Only a server that cannot be reached at all (connection refused, no route, connect timeout, a
gateway's 502/504) sends the call to the local model; a server that is busy or slow is waited for
as before. A connection lost *during* an answer is an error, not a fallback, so no text is
repeated. The next call asks the Brain Server again: the relay goes back to it as soon as it is up.

The local model loads on the first call that needs it and is unloaded after
`SERVER_IDLE_UNLOAD_MINUTES` without use. While the Brain Server cannot list its models, the
web UI lists the fallback model.

- **Notice.** A chat answered locally gets a `notice` (`{relay, model, reason, host, trimmed,
  text}`): an SSE event `data: {"notice": …}` before the text, or a `notice` field in a
  non-streaming answer; the web chat shows it under the reply. An agent run logs an `info` event
  (at most once a minute while it lasts). A `jarvis` client passes a server's notice on, so it
  reaches the end of a chain (CLI → relay → local model); a CLI prints it.
- **Context.** The local model usually has a smaller window: the oldest messages are left out
  (system prompts and the last message stay) and the notice says how many.
- **Embeddings.** With the fallback on, embeddings are computed on this machine while their
  server cannot be reached, with the same model, so the vectors stay compatible.
- **Images** are refused unless the local model reads them.
- The same fallback without a server: `fallback_model` in a `jarvis` model config
  (see [Models › jarvis](06-models.md#jarvis-brain-server)).

## Security

The server is meant for your home network (and Tailscale), not the open internet.

**Trusted networks.** The server only answers requests from `SERVER_TRUSTED_NETWORKS`
(default: localhost, private LAN ranges `10/8`, `172.16/12`, `192.168/16`, and `100.64.0.0/10` for
Tailscale).

**Listen address.** `SERVER_HOST` defaults to `0.0.0.0`: the server listens on every network
interface, so phones and tablets on the LAN can reach it. The trusted-network check above is what
keeps other networks out. If you only use it from the same machine, set `"SERVER_HOST":
"127.0.0.1"`; to listen on one interface only, set it to that interface's address (for example
your Tailscale IP).

**Device pairing.** A device pairs once:
1. the device asks to pair;
2. the server prints a **6-digit code in its own terminal** (valid 2 minutes, 5 attempts);
3. you type the code on the device.

The device then gets a random token (the server keeps only its hash) as an HttpOnly cookie, or as a
Bearer token for non-browser clients. Tokens last 30 days, renewed while used. Paired devices are
stored in `user/server/devices.json` (readable only by the server's user); you can list and revoke
them from the API/web UI.

**This machine doesn't pair.** A browser on the server's own machine (`http://localhost:9999`) is
trusted without pairing and acts as the device `local`. It only counts as local when the request
comes from a loopback address, names a loopback host (`localhost`, `127.0.0.1`, `[::1]`, so a remote
page that resolves its name to 127.0.0.1 gets no pass) and carries no proxy headers
(`X-Forwarded-For`, `Forwarded`, `X-Real-IP`, `X-Forwarded-Host`). Changes still need the
`X-Jarvis-Client` header. Any user account on the machine can use it this way; on a shared machine,
or behind a reverse proxy that doesn't add forwarding headers, set `"SERVER_TRUST_LOCALHOST": false`.

Other protections: browser requests that change state must carry an `X-Jarvis-Client` header (a
cross-site form can't send it), failed attempts are rate limited per IP, and security events are
logged.

**Authenticator codes (TOTP).** For the most dangerous agent tools started from the web, approval
can require a 6-digit code from an authenticator app:

```bash
./run.sh server totp-setup      # run on the server's terminal; shows the secret to add to your app
```

Then set `"SERVER_TOTP_ENABLED": true`. The tools that need a code are `SERVER_TOTP_TOOLS` (default
`execute_command`, `delete_file`). The secret can only be created from the server's terminal, so a
web client can never read or replace it.

**What's protected and what isn't:**

Every route — API and web UI — only answers requests from `SERVER_TRUSTED_NETWORKS`. On top of
that:

| Needs a paired device | Open to any device on a trusted network |
|-----------------------|-----------------------------------------|
| Agent runs, pipelines, workspace and file browsing (`/api/v1/agent/*`) | Chat completions (`/api/v1/chat`, `/api/v1/chat/completions`), used by `jarvis` clients and relays |
| Knowledge API (`/api/v1/knowledge/*`) | Reading prompts (`GET /api/v1/prompts`) |
| Seeing **all** saved chat sessions | Seeing the chat sessions **this browser** created (see below) |
| Changing/deleting sessions and prompts | Model configs, health and stats |
| Unload model, shutdown | |

**Chat sessions per browser.** Every browser gets a random `jarvis_client` cookie (not a login,
just an id). Chat sessions it creates are tagged with a hash of that id. Until the browser is
paired it only lists, reads and continues **its own** sessions; once paired it sees all of them.
Clients without the cookie (the `jarvis` CLI provider, relays) chat as before but list nothing.

Don't expose the port to the internet.

## The web UI

The web UI (jarvis-web) is a separate project; the server ships a build of it as
`frontend.tar.gz` and serves it at `/`.

Which build is served, first match wins:
1. `SERVER_FRONTEND_DIR` — a folder with a build (for frontend development);
2. `SERVER_FRONTEND_VERSION` — a version already in the cache (`<root>/system/frontend/<version>`);
3. the bundled `frontend.tar.gz`, extracted into the cache;
4. none — the server runs the API only.

```bash
./run.sh server frontend list               # cached versions
./run.sh server frontend use 0.1.0          # pin a version (roll back)
./run.sh server frontend use bundled        # back to the bundled one
```

### Web UI languages

The web UI's texts come from `GET /api/v1/locale?lang=pt-PT` (API level 11, no pairing needed):
`{locale, default_locale, available_locales, translations}`. The catalogs are jarvis-web's own
`.lang` files (`public/locales/<lang>/…`), shipped inside the build and read from
`<frontend>/locales`, so each frontend version brings the keys it uses. While developing the web
UI, point `SERVER_WEB_LOCALES_DIR` at `jarvis-web/public/locales`.

The language, first match wins: `?lang=` (the browser's choice), the browser's
`Accept-Language`, the server's own language, en-EN. Missing keys fall back to en-EN.

### The language of each answer

Error details and the other texts the server writes into a response come in the language of
the request's `Accept-Language` when the server has catalogs for it (`pt-BR` takes `pt-PT`),
else in the server's own language. The web UI sends the language chosen in its picker on every
call; the CLI (`ai knowledge sync`, `ai image`, `ai server` commands) sends its own language; a
relay passes the language on to the Brain Server it forwards to. Clients that send no
`Accept-Language` (scripts, `curl`) get the server's language, as before. Server logs stay in the
server's language only for texts written outside a request.

## Agents from the web

The web UI runs the same pipelines, tasks and tools as `ai agent`:

- **Several runs at once** (`SERVER_AGENT_MAX_RUNS`, default 2), each in its own folder, with its
  own tools, session and memory. Runs on the same model share it, so their model calls take turns:
  a run is not faster, but a question never has to wait for a long run to finish. A run on another
  model loads it beside the others when there is room; when that would unload a model runs are
  using, it is refused (409) unless it forces it, which cancels those runs. The same session can't
  have two runs at once. Chats on a model no run is using go on while runs work.
- Runs are **detached**: closing the browser doesn't stop a run; reconnecting replays its events.
  Only a cancel (or a forced unload of its model) stops it.
- Runs work in a folder you pick; the default is `SERVER_AGENT_WORKDIR` (or
  `<root>/system/workspace`). File tools stay inside it.
- Approvals for `HIL_TOOLS` are asked in the browser. If nobody answers within **10 minutes**, the
  tool is denied, so nothing gated runs unattended.
- Pipelines can be listed, created and edited from the UI (validated before saving).
- `POST /api/v1/agent/runs` takes an optional `system_prompt`: extra instructions (a client's
  persona) appended to every agent's system prompt of that run.
- Besides the raw `token` events, a run streams `answer_token` events: the text of the agent's
  answer (the plain format's `____@response` section) as it is written, without thoughts or tool
  calls. A new model call starts the answer again; the `message` event stays the final text.
- Chat sessions from the web are stored in `<root>/sessions/server/`.

### Terminal sessions in the web UI

An `ai agent` chat started on the server's machine is **shared with the server**. The web UI's
agent page lists it under *Running in a terminal*: open it to watch the turn live, send the next
message, answer approvals or cancel the turn. The terminal still runs every turn, and you can keep
typing there too. Messages sent from the web show up in the terminal as "from the web UI".

- One side runs a session at a time. While the terminal has it, `POST /runs` with that
  `session_id` is refused (409).
- Close the terminal and the web UI continues the same session on the server. `ai agent --resume`
  later picks up what was done on the web. Both sides save sessions in the same place, per folder.
- The CLI talks to the server with the local token (below), so this works only on the server's
  machine. Approvals sent from the web follow `SERVER_TOTP_*` like a web run's.
- A terminal that stops answering for 30 s drops out of the list.
- Opt out with `ai agent --no-share` or `"AGENT_SHARE_SESSION": false`.

## VS Code

The jarvis-vscode extension uses the same API as the web UI (user side:
[Interfaces → VS Code](01-interfaces.md#vs-code)). Agents work on the files of the machine the
server runs on, so the extension is meant to talk to a **relay on the VS Code machine**
(`jarvis.serverUrl = http://localhost:9999`); the relay runs the agents and tools there and sends
only inference to the Brain Server. Pointed at a remote Brain, the extension still chats, with its
own read-only tools.

| Extension feature | Server side |
|---|---|
| Status bar, model list | `GET /api/health` (`api_level`, `relay`, `models` and `max_loaded_models` from API level 12), `GET /api/v1/model-configs?folder=agents` (only the agent models); on a relay it asks the Brain which models are loaded |
| Pairing | `pair/start` → code printed by the server → `pair/finish` with `return_token: true`; then `Authorization: Bearer` |
| Chat mode (local server, paired) | `POST /api/v1/agent/runs` with `pipeline: "chat"`, `cwd` = the workspace, `system_prompt` = the persona, `session_id` to continue; the answer comes from `answer_token` events, tool results become steps |
| Chat mode (otherwise) | `POST /api/v1/chat/completions` (stream), the persona as `system_prompt_content`; sessions in `vscode/` |
| Agent mode | `POST /api/v1/agent/runs` with the server's default pipeline; `runs/{id}/permission`, `runs/{id}/cancel` |
| `/compact` | `POST /api/v1/agent/runs` with `action: "compact"` and the conversation's `session_id` (API level 7): the context is compressed and memory consolidated, as the TUI's `/compact`; the run ends with a `message` saying what was done and `done` reason `compacted` |
| `/plan`, `/knowledge`… | `GET /api/v1/agent/pipelines`: each pipeline with a `command` (as in the TUI) becomes a slash command that switches the conversation to it, with its own session |
| Commit message | the `commit` task, sessions in `vscode/tasks/commit` |

The `chat` pipeline needs API level 5 (v3.29). From API level 6 (v3.30) a chat run goes beside an
agent run instead of waiting for it; a 409 then means `SERVER_AGENT_MAX_RUNS` are busy, another
model was asked for, or that conversation's run is still going, and the extension shows it instead
of falling back (the plain chat route is refused too while agent runs go).

## Several models

The server keeps up to `SERVER_MAX_LOADED_MODELS` chat models loaded at once (default 2; `1` swaps
one model for another as older versions did; `0` keeps as many as fit in memory). Every chat
generation, agent run and knowledge build holds the model it asked for, so a chat on one model
runs while an agent works on another.

When a request needs a model that is not loaded:

1. While there is room, it loads beside the others. Models already loaded keep answering
   meanwhile.
2. At the limit, the model used least recently that nothing is using is unloaded first.
3. If the new model does not fit in the free GPU memory, idle models are unloaded (least recently
   used first) and the load tried again. Only when nothing else is loaded does it load partly on
   the GPU (down to CPU only), so the server is never left without the model.

When the model that must go is in use, the request's `on_busy` decides:

| Policy | What happens |
|--------|--------------|
| `wait` | The load waits until that model's work finishes. |
| `fail` | The load is refused (409). |
| `force` | That model's work is cancelled (its agent runs only), then it is unloaded — only on an explicit request. |

Running work is never unloaded from under itself by default. An image model never shares the GPU
with chat models: it unloads them all first, and the next chat unloads it (see
[Images](11-images.md)). `POST /api/v1/model/load` (`{"model": KEY, "on_busy": "wait"|"fail"|"force"}`)
loads a config now and answers which models are loaded and which were `evicted`;
`POST /api/v1/model/unload` frees one model (`{"model": KEY}`) or all of them (no body). From the
terminal: `ai models status` (every loaded model and the limit), `ai models load NAME`,
`ai models unload [NAME]`.

### The local CLI token

`ai models load|unload` use protected routes without pairing. At start the server writes a random
token to `<pid>.token` in the process registry folder (`$XDG_RUNTIME_DIR/jarvis/pids/`, mode 600,
so only the same user can read it), and accepts it as the device `local-cli`, only from a loopback
address and only as a Bearer token (never as a cookie). The file is removed when the server exits;
one left behind by a crash is removed at the next start. The audit log records these requests
with `"device_id": "local-cli"`.

### The CLI uses a running server automatically

JARVIS instances share a process registry, so the chat, `ai agent` and `ai knowledge` find a server
running on the same machine (`ai server` or `ai service`). When the model to load is a local engine
(`gguf`, `causal_lm`, `seq2seq_lm`), they send it to the server instead of loading a second copy:

| The server | What the CLI does |
|------------|-------------------|
| Has this model loaded, among the models it keeps (same config, or a config for the same model file), idle or answering chats | Uses it. |
| Has no model, or another model and is idle | Uses it, and the server loads this model (`on_busy: wait`). |
| Is busy with another model, or running an agent (it refuses chats meanwhile) | Loads the model here as usual. |
| Doesn't know the config, doesn't answer, or is a relay | Loads the model here as usual. |

The CLI prints `[ * ] Using the JARVIS server at http://127.0.0.1:9999 (default).` when it does.
Only inference moves: tools, files and sessions stay in the CLI. The server keeps the history of these requests in
`sessions/cli/`, one file per CLI run, apart from the web sessions so they never show up in the web client. The server's model config decides the sampling, the
context window and vision. Gemini, OpenAI, Ollama and `jarvis` configs never use it.

To load the model in the CLI process anyway: `--local` on one run (`ai --local`, `ai agent --local`,
`ai knowledge build --local`), or `"USE_LOCAL_SERVER": "never"` in `config.json`.

When a model doesn't fit in the GPU, the CLI can also offer the running server (see
[Models](06-models.md#when-the-model-doesnt-fit-in-the-gpu)).

## Keeping it running

`ai service` runs the Brain Server in the background: started with your session (or at boot),
restarted after a crash. It always starts in **standby, with no model loaded**; the first request
that needs a model loads it, and `SERVER_IDLE_UNLOAD_MINUTES` without use unloads it again (each
model on its own).

```bash
./run.sh service install          # install, turn on autostart, start it now
./run.sh service status           # installed? running? and what the server answers
./run.sh service logs -f          # its output
./run.sh service restart          # after changing config.json (host, port, relay...)
./run.sh service disable          # stop it and turn autostart off (stays installed)
./run.sh service enable           # turn autostart back on and start it
./run.sh service uninstall        # stop it and remove it
```

| | Linux | Windows |
|---|---|---|
| What | A systemd **user** service, `~/.config/systemd/user/jarvis.service` | A Task Scheduler task, `JARVIS`, that runs as you |
| Admin / root | No | No (only `--boot`) |
| Starts | At login. `--boot`: at boot (turns on lingering, `loginctl enable-linger`) | At logon. `--boot`: at startup, from an elevated terminal |
| After a crash | systemd restarts it (`Restart=on-failure`) | `ai service run` (the task) is a supervisor that restarts it, and gives up after 5 crashes in 2 minutes |
| Output | The journal (`journalctl --user -u jarvis`) | `<AI>/system/logs/service.log` (one old copy kept as `.log.1`) |

Other options:
- `install --no-start` installs without starting it.
- `install --force` reinstalls. Run it after moving JARVIS, its venv or the AI folder.
- `install --print` shows the unit or task and changes nothing.

`status` exits 0 when the service is running and 3 when it isn't.

What the service runs:
- `ai service run`, with the Python of the install, or `ai.exe` itself for the Windows build.
  It sets up the service environment, then runs `ai server`.
- If `AI_ASSISTANT_DIRECTORY` is set when you install, the service uses that AI folder
  (`--root`). Otherwise it uses `~/Ai`.
- Paths such as `PATH`, `LD_LIBRARY_PATH` and `HF_HOME` are copied into the unit. Credentials
  are not: put `GEMINI_API_KEY`, `HF_TOKEN` and the like in `<AI>/user/config/service.env`
  (`KEY=VALUE` lines). `install` warns about the ones it sees in your shell.

`install` won't start the service if something already answers on `SERVER_PORT`, for example
an `ai server` you started by hand. Stop that one first.

Without a service manager (a Linux without systemd), `scripts/server/jarvis.sh` is a small
watchdog: it runs `$AI_ENGINE server` and restarts it after a crash or a clean stop. `Ctrl+C` ends it.

```bash
export AI_ENGINE="$HOME/Code/ai/run.sh"
scripts/server/jarvis.sh
```

## Docker

Instead of `run.sh install` and `ai service`, the server can run in a container. It is the same
`ai server` (web UI, pairing, relay, fallback, idle unload), with `restart: unless-stopped` in
place of the service. Two images, from `docker/Dockerfile`:

| Image | For | Has |
|-------|-----|-----|
| `relay` (`docker/compose.relay.yml`) | A machine without a GPU | No model engines: agents and tools run here, inference and embeddings go to `JARVIS_RELAY_URL` |
| `gpu` (`docker/compose.gpu.yml`) | The Brain Server (NVIDIA GPU) | llama.cpp with CUDA (GGUF), embeddings on CUDA torch, transformers, Gemini and, unless `JARVIS_WITH_IMAGES=0`, stable-diffusion.cpp with CUDA (`ai image`) |

```bash
cp docker/env.example docker/.env      # JARVIS_UID, JARVIS_GID, JARVIS_HOME (and JARVIS_RELAY_URL for relay)
docker compose -f docker/compose.relay.yml up -d --build
docker compose -f docker/compose.relay.yml logs -f
docker compose -f docker/compose.relay.yml exec jarvis ai server totp-setup   # any other ai command
docker compose -f docker/compose.relay.yml down
```

How it fits the host:

- **It runs as you** (`JARVIS_UID`/`JARVIS_GID`), so what it writes stays yours.
- **Your home folder is mounted at the same path** (`JARVIS_HOME`), so the AI folder (`~/Ai`, or
  `JARVIS_AI_DIR`), the Hugging Face cache with the models, the files agents work on and every
  path in `config.json` and the model configs are the same as with a host install. A host install
  and the container can share one AI folder, but only one of them may run at a time.
- **The host's network** (`network_mode: host`): `SERVER_HOST`/`SERVER_PORT` in `config.json`
  apply as they are, clients keep their own address (trusted networks, pairing) and the local CLI
  token on 127.0.0.1 keeps working: an `ai` on the host uses the server in the container.
- **Health**: Docker marks the container healthy when `/api/health` answers on `SERVER_PORT`.
- **Updating**: pull the repo, then `up -d --build` again. Settings, sessions, memory and pairing
  live in the AI folder, outside the image.

The `gpu` image needs the NVIDIA Container Toolkit on the host (Arch: `nvidia-container-toolkit`,
Debian/Ubuntu: NVIDIA's apt repository), then `sudo nvidia-ctk runtime configure --runtime=docker`
and a Docker restart. Check it with
`docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi`. Its build arguments:
`JARVIS_CUDA_ARCHITECTURES` (the GPU's `compute_cap` without the dot, default `89`) for
stable-diffusion.cpp, and in the Dockerfile `CUDA_VERSION`, `LLAMA_CPP_INDEX` and `TORCH_INDEX`.
The CUDA 12.6 image runs with any driver from the 560 series on.

To try the container beside a running host install, give it its own AI folder (`JARVIS_AI_DIR`) and
port: `config.json` holds absolute paths (`ROOT_DIRECTORY`, `PATHS_LOGS`, `PATHS_WORKSPACES`,
`VECTOR_DB_PATH`) that still point at the host's folder in a copied file, so set them too.

Before starting the container, stop the host service (`ai service disable`) or move one of them to
another port: both would want `SERVER_PORT`. Docker installed as a snap cannot read hidden folders
in your home: keep `docker/.env` in the repo, as above.

## API overview

All under `http://<server>:9999`. "🔒" = needs a paired device.

| Area | Endpoints |
|------|-----------|
| Health | `GET /api/health` (`model`: the model used last, `models`: every loaded model, most recent first, `max_loaded_models`; API level 12), `GET /api/v1/stats` (`?model=` for one loaded model) |
| Chat | `POST /api/v1/chat/completions` (OpenAI-style), `POST /api/v1/chat` — with images and per-request sampling |
| Embeddings | `POST /api/v1/embeddings` (OpenAI-style, `all-MiniLM-L6-v2` only; a relay forwards to its Brain Server) |
| Images | `POST /api/v1/images/generations` (OpenAI-style, `b64_json`; also `steps`, `cfg_scale`, `seed`, `negative_prompt`, `on_busy`), `GET /api/v1/images/models`. A relay forwards both to its Brain Server. See [Images](11-images.md#http-api). |
| Model | 🔒 `POST /api/v1/model/load` (answers `models` and `evicted`), 🔒 `POST /api/v1/model/unload` (`{"model": KEY}` for one model, no body for all; 404 when it is not loaded), 🔒 `POST /api/v1/shutdown`, `GET /api/v1/model-configs` |
| Auth | `POST /api/v1/auth/pair/start`, `POST /api/v1/auth/pair/finish`, 🔒 `GET /me`, 🔒 `POST /logout`, 🔒 `GET /devices`, 🔒 `DELETE /devices/{id}` |
| Sessions | `GET /api/v1/sessions`, `GET /api/v1/sessions/{path}`, 🔒 `PUT .../title`, 🔒 `PUT`, 🔒 `DELETE` |
| Prompts | `GET /api/v1/prompts`, `GET /api/v1/prompts/{path}`, 🔒 `POST`, 🔒 `PUT`, 🔒 `DELETE` |
| Agent 🔒 | `/api/v1/agent/`: `pipelines` (CRUD), `tools`, `tasks`, `sessions`, `workspace`, `fs/list`, `fs/mkdir`, `runs` (start; `action: "compact"` compacts `session_id` instead of running a turn; `GET`: runs in progress and recently finished), `runs/{id}/events` (SSE), `runs/current`, `runs/{id}/permission`, `runs/{id}/cancel`, `attached` (terminal sessions: list, `{id}/events` SSE, `{id}/message`, `{id}/permission`, `{id}/cancel`; the CLI side `POST`, `PATCH`, `DELETE`, `{id}/events`, `{id}/inbox` takes only the local token) |
| Knowledge 🔒 | `/api/v1/knowledge/`: `sources`, `search`, `component`, `status`, `build`, `build/{id}`, `build/{id}/cancel`, `sync/*` (`ai knowledge sync`) |
| Instances 🔒 | `GET /api/v1/instances`: the JARVIS instances running on the server's machine (what `ai ps` shows), with `uptime`, `activity_text`, `self`, and the server's `slot` (`{generating, queued}`). The web UI's System page. A server's activity says who its generations are for: `busy: 1 generating · for think: agent: thinking` (a `jarvis` client sends `client: {host, activity}` with each request; a browser shows its paired device's name or its address). |
| Brain | `GET /api/v1/brain` (no pairing): `{relay, brain, error}`, `brain` = the machine that runs inference: `host`, `model`, `models` (each loaded model: `key`, `busy`, `generations`, `agent_runs`, `slot`, `idle_seconds`, `clients`), `max_loaded_models`, `activity` (its server's activity line), `slot`, `gpus`, `instances`. |
| Brain unload 🔒 | `POST /api/v1/brain/unload`: frees one model (`{"model": KEY}`) or all models of the machine that runs inference (a relay sends it to its Brain Server with its pairing token); 409 while what it would free is in use. The System page's Unload button. |
| Relay fallback 🔒 | `GET /api/v1/brain/fallback`: `{relay, enabled, model, models, loaded, calls, last}` (409 when not a relay). `PUT` with `{enabled?, model?}` turns it on/off or picks the local model (400 for a model that is not a local config); saved in `config.json`. Same as `ai server fallback`. |

FastAPI also serves interactive docs at `/docs` (OpenAPI).

## Settings

| Setting | Default | Description |
|---------|---------|-------------|
| `SERVER_HOST` | `0.0.0.0` | Listen address. |
| `SERVER_PORT` | `9999` | Port. |
| `SERVER_TRUSTED_NETWORKS` | localhost, LAN, Tailscale | CIDRs allowed to use the server at all. |
| `SERVER_TRUST_LOCALHOST` | `true` | Browsers on the server's own machine need no pairing. |
| `SERVER_ALLOWED_ORIGINS` | `http://localhost:4200` | CORS origins (the frontend dev server). |
| `SERVER_RELAY_URL` | — | Relay mode target. |
| `RELAY_FALLBACK_ENABLED` | `false` | Relay mode: answer with `RELAY_FALLBACK_MODEL` while the Brain Server is down (`ai server fallback`). |
| `RELAY_FALLBACK_MODEL` | — | Local model config of the relay fallback. |
| `SERVER_AGENT_WORKDIR` | `<root>/system/workspace` | Default folder for web agent runs. |
| `SERVER_IDLE_UNLOAD_MINUTES` | `10` | Unload each model after this many minutes without a request, freeing the GPU; the next request loads it again. `0` = never. Ignored in relay mode. Written to `config.json` with the default when the server starts and it is missing. |
| `SERVER_MAX_LOADED_MODELS` | `2` | Chat models kept loaded at once; the one used least recently and idle makes room for a new one. `1` = one at a time (swap); `0` = as many as fit in memory. No limit in relay mode (its models are clients of the Brain Server). Written to `config.json` with the default when missing. |
| `SERVER_FRONTEND_DIR` / `SERVER_FRONTEND_VERSION` | — / bundled | Which web UI build to serve. |
| `SERVER_WEB_LOCALES_DIR` | `<frontend>/locales` | Web UI catalogs (development: `jarvis-web/public/locales`). |
| `USE_LOCAL_SERVER` | `auto` | CLI side: `auto` sends local models to a server running on this machine; `never` always loads them in the CLI (same as `--local`). |
| `AGENT_SHARE_SESSION` | `true` | CLI side: an `ai agent` chat is shared with a server running on this machine, so the web UI can watch and drive it; `false` = same as `--no-share`. |
| `SERVER_TOTP_ENABLED` | `false` | Require authenticator codes. |
| `SERVER_TOTP_TOOLS` | `execute_command`, `delete_file` | Tools that need a code. |

---

## Code map

| File (`src/ai/modules/server/`) | Role |
|---------------------------------|------|
| `server_module.py` | Starts uvicorn with the app. |
| `app.py` | FastAPI app: chat, health, stats, unload, shutdown, routers, frontend. |
| `brain_hub.py` | The loaded models: leases, loading, eviction, safe swaps, relay mode. |
| `model_pool.py` | Bookkeeping of the loaded models (use order, leases per model) and the `SERVER_MAX_LOADED_MODELS` parser. |
| `relay.py` | Relay URL helpers. |
| `routers/` | `agent`, `auth`, `instances`, `knowledge`, `prompts`, `sessions`. |
| `services/auth.py` | Pairing, devices, trusted networks, rate limits. |
| `services/totp.py` | Authenticator codes. |
| `services/agent_runs.py` | Web agent runs (detached, SSE, approvals). |
| `services/chat.py` | Chat completions. |
| `services/model_control.py` | Unloading one model or all for `/api/v1/model/unload` and `/api/v1/brain/unload`. |
| `services/frontend.py` | Which web UI build to serve, version cache. |
| `services/pipelines.py` | Pipeline validation for the editor. |
| `services/knowledge_builds.py` | Background knowledge builds. |
| `services/session_manager.py`, `prompt_manager.py` | Chat sessions and prompt files. |
| `src/ai/system_service/` | `ai service`: systemd and Task Scheduler backends, the launch command, the Windows supervisor. |
| `scripts/server/jarvis.sh` (repo) | Watchdog without a service manager. |
| `src/ai/services/local_server.py` | CLI side: finds a server running on this machine and decides whether it runs the model. |
