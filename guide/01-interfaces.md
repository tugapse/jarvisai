# 1. Interfaces

The ways to talk to JARVIS, and when to use each.

| Interface | Start it with | Best for |
|-----------|---------------|----------|
| [One-shot CLI](#one-shot-cli) | `./run.sh -m "..."`, `-f`, `-t`, pipes | Quick questions, scripts, tasks on files |
| [Chat](#chat) | `./run.sh` | A conversation with the model, no tools |
| [Agent chat](#agent-chat) | `./run.sh agent` | Work on a project: read, edit, run, search |
| [One-shot agent](#one-shot-agent) | `./run.sh agent -m "..."` | A single agent task from a script or another terminal |
| [Web UI](#web-ui) | `./run.sh server`, then a browser | Phone, tablet, or another PC |
| [VS Code](#vs-code) | the jarvis-vscode extension + a server | Chat and agents inside the editor, on the open workspace |
| [Voice](#voice) | `"VOICE_ENABLED": true` | Hearing the answers |
| [Talking to JARVIS](#talking-to-jarvis-ai-voice) | `./run.sh voice` | "Hey jarvis", hands-free |

All commands and options: [Command-line reference](#command-line-reference).

---

## One-shot CLI

Send one message, print the answer, exit.

```bash
./run.sh -m "What is the capital of Portugal?"
./run.sh -f notes.txt -m "Summarize this" -o summary.md
./run.sh -D ./src -e py -m "Review this code for bugs"
./run.sh -i photo.png -m "What's in this picture?"
./run.sh -f app.py -t create-comment -o app.commented.py
git diff --staged | ./run.sh -t commit
```

How the message is put together: the task (`-t` / `-tf`), then anything piped in, then `-m`.
Files (`-f`, `-D`) and images (`-i`) are added as context.

**Pipes.** JARVIS reads stdin only when something is actually piped in, and doesn't hang if a
parent process leaves stdin open without writing to it: with no other prompt it waits for the pipe;
with `-m` or `-t` it waits at most `AI_STDIN_WAIT` seconds (default 3) for the first byte.

**Output.** `-o FILE` writes the answer to a file; `-q` prints nothing; `-nta` turns off the
thinking animation (useful in scripts and logs).

## Chat

```bash
./run.sh
./run.sh --model chat/default --system-file my-persona.md
```

A conversation with the model, with streaming answers. It runs on the terminal's alternate
screen, under the JARVIS header; on exit the terminal is restored as it was and the last answer
is printed (`TUI_FULLSCREEN: false` keeps the old inline mode).

| Input | Action |
|-------|--------|
| `Enter` | Send |
| `Alt+Enter` | Toggle multi-line mode (then `Enter` adds lines; `Alt+Enter` again to finish) |
| `@path` | Stage a file; it's attached to your next message (Tab completes paths) |
| `/clear` | Clear the conversation |
| `/save NAME` | Save the conversation to `<AI folder>/sessions/chat/NAME.json` |
| `/load NAME` | Load a saved conversation (it's printed again) |
| `/list` | List the saved conversations |
| `/agent` | The next message is run as an agent task |
| `Ctrl+C` / `Ctrl+D` | Exit |

Chat mode is a plain conversation: the model isn't given the tool list. For tool use, use the
agent chat. If long-term memory is enabled, chat messages are stored as memories (`chat_turn`).

## Agent chat

```bash
./run.sh agent
./run.sh agent --resume
```

A multi-turn chat with the agent pipeline. It uses the whole terminal (its alternate screen):

- the **header** stays at the top: model, pipeline, session and folder, a small robot that reacts
  to what the agent does (thinking, waiting for approval, done, error) and a line from the bot
  (a greeting, tips, the current task);
- the **conversation** scrolls in the middle (`PgUp`/`PgDn`, `Shift+↑/↓`, the mouse wheel; with
  mouse support on, hold `Shift` to select text);
- the **input** and the status bar stay at the bottom.

While it works you see its status line, tool calls and results. You can keep typing: messages
sent while it's busy are queued. When a tool needs approval, the input is replaced by an
approval panel with the preview (command, new file, diff) and the answers: `y` allow, `a` always
(when the call has a scope), `n`/`Esc` deny, or `←`/`→` and `Enter`. Keys pressed in the first
moment after the panel opens don't approve anything, so a message being typed can't confirm it
by accident.

On exit the terminal is restored as it was, and the last answer and the resume command are
printed. `TUI_FULLSCREEN: false` in `config.json` keeps the old inline layout (output in the
terminal's scrollback).

Keys and commands:

| Key / command | Action |
|---------------|--------|
| `Enter` | Send (queued if busy) |
| `Ctrl+J` / `Alt+Enter` | New line |
| `Esc` | Interrupt the running turn |
| `Ctrl+C` | Interrupt; exit when idle |
| `Ctrl+D` | Exit on an empty line |
| `PgUp` / `PgDn`, `Shift+↑/↓` | Scroll the conversation (`Home`/`End` on an empty input: start/end) |
| `@path` | Attach a file (Tab completes) |
| `/help` | Commands and keys |
| `/model [config]` | Show or switch the model (same session) |
| `/clear` | Start a fresh session |
| `/compact` | Compress the session's context now and consolidate long-term memory (a reflection, then similar memories are merged) |
| `/memory [all\|search TEXT\|show ID\|forget ID\|restore ID\|conflicts]` | Long-term memory of this run (see [Managing it](05-knowledge-memory.md#long-term-memory)) |
| `/resume` | List or resume saved sessions |
| `/session` | Show the current session |
| `/pipeline [name]` | Show or switch the pipeline |
| `/knowledge [text]` | Switch to the `knowledge` pipeline (questions about all your projects); the text, if any, is sent as the first message |
| `/plan [text]` | Switch to the `plan` pipeline: polish an idea with the agent and get a plan; the text, if any, is sent as the first message |
| `/tools` | Tools available to each agent |
| `/thoughts` | Toggle showing the agents' reasoning |
| `/exit`, `/quit` | Quit |

Pipelines can declare their own shortcut (`"command": "/name"` in the pipeline file, see
[Agents › Pipelines](03-agents.md#pipelines)); `/help` lists them with their descriptions.

How agents work is in [Agents](03-agents.md).

## One-shot agent

```bash
./run.sh agent -m "Find the TODOs in src and list them by file"
./run.sh agent -t release/start
```

Runs one turn with the same renderer as the agent chat, then exits. If the agent asks you
something, the session is saved; continue it with `./run.sh agent --resume`. Approvals are still asked on
the terminal.

## Web UI

Start the Brain Server on the machine with the model, then open `http://<server-ip>:9999` on any
device on your network (pair it once with the code the server prints). It has chat, agent runs with
approvals, saved sessions, a pipeline editor and knowledge search. See [Server](07-server.md).

## VS Code

The **jarvis-vscode** extension (a separate project, like the web UI) is another client of the
server. It adds a chat panel to VS Code with the same reply for chat and agents: a live phase line,
the steps (tools used), the answer streamed as it is written, and approval cards. Code blocks get
*Apply* (a diff to accept or reject), and SEARCH/REPLACE patches are applied like `patch_file`.

Agents read and write files where the server runs, so the usual setup is a **relay on the
machine with VS Code** and the models on the GPU box:

```bash
./run.sh server --relay http://gpu-box:9999     # on the VS Code machine (or a service)
# VS Code setting: "jarvis.serverUrl": "http://localhost:9999"
# then "Jarvis: Pair Device" and type the code the relay prints
```

- **Chat mode** goes through the `chat` pipeline (one agent with read-only tools) when the server
  is on the same machine and the device is paired; otherwise the extension asks the model directly
  and runs its own read-only tools in the workspace.
- **Agent mode** runs any pipeline in the open folder, with approvals in the editor.
- Its conversations are server sessions in the `vscode` folder; it also writes commit messages with
  the `commit` task from the Source Control bar.

Setup, settings and troubleshooting are in the extension's own guide (`docs/guide.md` in
jarvis-vscode); what it uses on the server is in [Server → VS Code](07-server.md#vs-code).

## Voice

JARVIS can speak its answers with VibeVoice (Microsoft's realtime text-to-speech).

1. Install the engine: `./run.sh install` → *Voice Module (Realtime TTS)*. It needs PyTorch,
   `pyaudio` (on Linux usually `portaudio` from your package manager first), and works best with
   CUDA.
2. In `config.json`:
   ```json
   { "VOICE_ENABLED": true, "VOICE_FILE": "pt-Spk1_man" }
   ```
3. Chat as usual; answers are spoken as they stream. `Ctrl+C` stops the voice too.

**Voices** are `.pt` files in `assets/voices/` (in the repo), taken from Microsoft's VibeVoice demo
voices. Shipped: `pt-Spk1_man` (the default), `pt-Spk0_woman`, `en-Carter_man`, `en-Davis_man`,
`en-Frank_man`, `en-Mike_man`. More (German, French, Italian, Japanese, Korean, Dutch, Polish,
Spanish…) are in [microsoft/VibeVoice `demo/voices/streaming_model`](https://github.com/microsoft/VibeVoice/tree/main/demo/voices/streaming_model):
put the `.pt` file in `assets/voices/` and set `VOICE_FILE` to its name. If the chosen voice isn't
found, the first available one is used.

To talk to JARVIS as well, see the next section.

## Talking to JARVIS (`ai voice`)

The plain chat, by voice: say **"hey jarvis"**, then what you want. JARVIS answers out loud (with
the voice engine above) and in the terminal. For 8 seconds after an answer you can go on without
the wake word. `Ctrl+C` stops it.

```bash
./run.sh voice                     # Portuguese, default model, spoken answers
./run.sh voice -md gemma.json      # another model
./run.sh voice --language auto     # let speech-to-text detect the language
./run.sh voice --no-tts            # answers only printed
```

It takes two pieces that live outside JARVIS, so JARVIS itself carries no Whisper or CUDA:

- **jarvis-wake** (the *Voice Input* engine in `./run.sh install`): the microphone, the
  "hey jarvis" wake word ([openWakeWord](https://github.com/dscripka/openWakeWord), on the CPU)
  and the end of what you say (Silero VAD: 1 s of silence, 20 s at most). Light: onnxruntime,
  sounddevice, numpy. Its models are downloaded on first use; they are CC BY-NC-SA (personal use).
- **jarvis-stt**: the speech-to-text service (faster-whisper with a European Portuguese model). It
  has its own install, offered by `./run.sh install` after the engine:
  ```bash
  pipx install --pip-args="--extra-index-url https://tugapse.github.io/python-index/" "jarvis-stt[cuda]"
  jarvis-stt service install       # Linux: a systemd user service on port 8178
  ```
  It can run on another machine (`jarvis-stt service install --host 0.0.0.0 --token ...`); point
  `VOICE_INPUT_URL` (and `VOICE_INPUT_TOKEN`) at it.

How it behaves:

- A beep when it wakes up, another when it stops recording (`WAKE_BEEP`).
- While JARVIS speaks it doesn't listen, so it can't wake itself up. You can't interrupt it by
  voice yet: `Ctrl+C` stops `ai voice`.
- The wake word is the pretrained English "hey jarvis" model. It works best said the English way
  ("hey DJAR-vis"); a Portuguese "Jarvis" (with the *j* of *já*) often isn't recognized. If it
  wakes too often or too rarely, change `WAKE_THRESHOLD` (default 0.5).
- What you say goes to the plain chat (`WAKE_TARGET=chat`, the default), unless it starts with
  "agente, …": then the rest goes to the agent (the one with tools).

With the router (`ai voice --target router`, or `WAKE_TARGET=router`) each request goes either to
the chat or to the agent, the one with tools that can open, create, run and search things:

- Start with a routing word to choose yourself: "agente, cria um ficheiro notas.txt" goes to the
  agent, "conversa, o que achas de Python?" to the chat. The word itself isn't sent. (These words
  work on the `chat` target too; only the router asks the model when there's none.)
- Otherwise one short call to the model picks (it answers `agent` or `chat`; about half a second
  on a local model). If that call fails, the request goes to the chat. The choice is printed
  (`[ → ] agent`). On the JARVIS server these calls go to their own session (`voice-router`), so
  the chat's history stays clean.
- The agent prints its steps as usual and its final answer is spoken. If it asks you something,
  your next answer goes back to it without the wake word (inside the follow-up window).
- Tools that need approval still ask on the keyboard.

To check the wake word on its own: `jarvis-wake test` shows the live score as you speak.
Settings: [Configuration → Voice](08-configuration.md#voice).

---

## Command-line reference

Every command also has its own help: `ai COMMAND --help` (e.g. `ai knowledge build --help`).

```
ai [OPTIONS]                 chat, or one-shot with -m / -t / -f ...
ai COMMAND [OPTIONS]         agent, voice, sessions, knowledge, models, tools, server, install, config
ai COMMAND --help            help for one command
```

### Commands

| Command | What it does |
| :--- | :--- |
| `ai agent` | Agent chat; with `-m`/`-t`, one turn then exit. Options: `--resume [ID]` (`-r`), `--pipeline NAME` (`-ppl`), `--session-id ID`, `--knowledge PATH` (`-kb`, repeatable), `--full-access` / `--yes` (tools run without asking, see [Full access](03-agents.md#full-access---full-access---yes)). Takes the options below too. |
| `ai voice` | Talk to the chat: "hey jarvis", then speak; answers spoken and printed. Options: `--language pt\|en\|auto`, `--url URL`, `--threshold 0..1`, `--follow-up SECONDS`, `--device MIC`, `--no-beep`, `--no-tts`, `-md MODEL` (see [Talking to JARVIS](#talking-to-jarvis-ai-voice)). |
| `ai sessions list` | Saved agent sessions of this folder. |
| `ai ps` | JARVIS instances running on this machine, any folder: mode, folder, uptime, model, what each is doing, its command and agent session. `--json` for every field. Same as `ai sessions running`. |
| `ai knowledge build [SRC]` | Generate knowledge for this folder. Options: `--mode missing\|changed\|all\|diff[:branch]`, `--only docs,knowledge,symbols` (any of them, comma separated), `--ext`, `--files`, `--max`, `--force`, `-y/--yes`, `-md MODEL`. It first shows the files it will touch and asks y/n (the model loads only after a yes); without a terminal it needs `--yes`. |
| `ai knowledge list` | This folder's knowledge: build settings, coverage per kind, sources agents load. |
| `ai knowledge list all` | Every project with knowledge, one line each with its coverage. |
| `ai knowledge sync HOST` | Exchange this folder's knowledge with another JARVIS server. |
| `ai knowledge forget ID` | Stop loading a knowledge source for this folder. |
| `ai memory list\|search\|show\|forget\|restore\|conflicts\|consolidate` | Long-term memory of this folder: look at it, forget or restore memories, merge similar ones with the model (see [Managing it](05-knowledge-memory.md#long-term-memory)). |
| `ai knowledge query [QUESTION]` | Chat with the knowledge agent (knowledge + memory of all your projects, no other tools); with a question, answer once and exit. `-md MODEL`. |
| `ai models list` | Available model configs (user and system). |
| `ai models status` / `load NAME` / `unload [NAME]` | Every model the JARVIS server on this machine has loaded and its limit; load a config there now, beside the others or in place of the least used (`--no-wait`, `--force`); free one model, or all. `--server PORT` when several run. |
| `ai models generate NAME --type TYPE` | New model config in `user/models/`. Types: `ollama`, `causal_lm`, `seq2seq_lm`, `gguf`, `gemini`, `openai`, `jarvis`. An existing config is kept unless you add `--force`. |
| `ai image PROMPT` | Generate images on the Brain Server (a relay forwards it). Options: `-o FILE`, `--model NAME`, `--size WxH`, `--steps`, `--cfg`, `--seed`, `--negative`, `-n 1-4`, `--force`, `--list`, `--server PORT\|URL`. See [Images](11-images.md#ai-image). |
| `ai sprite DESCRIPTION` | Pixel-art sprites: a 4-direction walk sheet (default), one sprite (`--single`) or a side-view table of animations (`--table`, `--actions`, `--mirror`, `--cell`, `--height`). Options: `-o BASE`, `--ref IMAGE`, `--pixels`, `--palette`, `--preview`, `--tolerance`, `--seed`, `--steps`, `--model`, `--force`, `--server`. See [Images](11-images.md#ai-sprite). |
| `ai tools create NAME` | Skeleton for your own tool in `user/tools/`. |
| `ai mcp list` / `enable NAME` / `disable NAME` | MCP servers (browser, GitHub…): shipped disabled, turn on what you use. |
| `ai server` | Start the Brain Server. `--relay URL`: run here, inference on the Brain Server at URL. `--modules ...`: server sub-modules. |
| `ai server frontend list` / `use VERSION\|bundled` | Web UI versions. |
| `ai server totp-setup` | Authenticator secret for approving risky web agent tools. |
| `ai install` | Install or remove optional engines. |
| `ai config reset` | Reset `config.json` to the defaults and copy missing templates. |

### Options (chat, one-shot and `ai agent`)

| Option | Alias | Description |
| :--- | :--- | :--- |
| `--msg` | `-m` | Send one message and print the answer. |
| `--model` | `-md` | Model config to use. |
| `--local` | | Load the model here even if a JARVIS server on this machine could run it (see [Server](07-server.md#the-cli-uses-a-running-server-automatically)). |
| `--system` | `-s` | System prompt by name (inside `system/system-prompt/`). |
| `--system-file` | `-sf` | System prompt from a file. |
| `--task` | `-t` | Run a task (prompt template from `user/task/`). |
| `--task-file` | `-tf` | Run a task from a file. |
| `--output-file` | `-o` | Write the answer to a file. |
| `--file` | `-f` | Add a file to the context. |
| `--load-folder` | `-D` | Add a folder to the context. |
| `--ext` | `-e` | Only load files with these extensions. |
| `--image` | `-i` | Add an image (needs a vision model). |
| `--print-chat` | `-p` | Print a saved chat history. |
| `--print-log` | `-pl` | Show logs. |
| `--print-debug` | `-pdb` | Show debug logs. |
| `--no-out` | `-q` | Don't print to the terminal. |
| `--no-think-anim` | `-nta` | Disable the thinking animation. |
| `--debug-console` | `-dc` | Don't clear the screen. |
| `--version` | `-v` | Show the version. |
| `--show-logo` | | Show the banner. |

The old flags (`--agent`, `--server`, `--build-knowledge`, `--list-models`, `--install`…) still
work and print the new form to use.

---

## Code map

| File | Role |
|------|------|
| `src/ai/main.py` | Startup. |
| `src/ai/cli/` | The command line: sub-commands (`agent`, `server`, `knowledge`...), one file per group. |
| `src/ai/cli_args.py` | Dispatches the run: group handlers, server, agent, one-shot. |
| `src/ai/direct.py` | One-shot `ask()`. |
| `src/ai/stdin_reader.py` | Safe stdin reading. |
| `src/ai/chat/chat.py` | Chat prompt (prompt_toolkit), multi-line, `@file`, `/clear`, `/agent`. |
| `src/ai/agents/chat_ui/` | Agent chat: app, renderer, commands, session picker, one-shot runner. |
| `src/ai/modules/voice/` | VibeVoice module and the speech bridge. |
| `src/ai/services/stream_orchestrator.py` | Streams answers to the screen (and to the voice). |
