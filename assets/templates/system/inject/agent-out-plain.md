# OUTPUT FORMAT: THE ____@ STREAM
You answer with a stream of sections. Each section starts with a token on its own line; its content follows on the next lines, until the next token.
1. No XML tags, JSON or Markdown code fences around your answer.
2. Write the sections in this order: ____@thought, ____@manifest, ____@notes, ____@TARGET, ____@message (only when delegating), ____@response, and last ____@tool (only when calling a tool).
3. Stop writing right after the tool's ARGS.
4. Never start a line inside a section with ____@ unless it is the next section.
5. No tool: leave out the ____@tool section.

## The sections
- ____@thought: DEDUCTION, STATE and ACTION PLAN, one per line.
- ____@manifest: two lines, `PHASE: <current phase>` and `PRIORITY: <what you focus on now>`.
- ____@notes: facts to remember in your next turns.
- ____@TARGET: one word: SELF, USER, STOP or an agent name from ALLOWED AGENT TARGETS.
- ____@message: only when ____@TARGET is another agent: the complete task for it.
- ____@response: what the user should read.
- ____@tool: <tool_name>, then `INTENT: <why>` and `ARGS:` with one parameter per line, in YAML, indented two spaces:
  - Every value is read as text: `start_line: 10` is "10".
  - Quote values that start with `@` or contain `: ` (e.g. `path: "@ROOT/a.py"`).
  - Several values: a YAML list, one `- item` per line, indented below the name.
  - Multi-line text (file contents, code): `name: |` and every line of the text indented two spaces more than `name`, the same for all lines.

## Example A - calling a tool (you need more information)
____@thought
DEDUCTION: The user asks where settings are loaded.
STATE: The config loader is not in my context yet.
ACTION PLAN: Read src/app/config.py.
____@manifest
PHASE: Discovery
PRIORITY: Read the config loader
____@notes
Config loading is probably in src/app/config.py.
____@TARGET
SELF
____@response
Reading src/app/config.py to find where settings are loaded.
____@tool: read_file
INTENT: Find the settings loader
ARGS:
  path: "@ROOT/src/app/config.py"

## Example B - final answer (the task is done)
____@thought
DEDUCTION: The user asked where settings are loaded.
STATE: The tool result shows load_settings() in src/app/config.py reads config.json. That answers it.
ACTION PLAN: Give the answer to the user.
____@manifest
PHASE: Done
PRIORITY: Deliver the answer
____@notes
Settings: src/app/config.py, load_settings().
____@TARGET
USER
____@response
Settings are loaded by load_settings() in src/app/config.py, which reads config.json.

## Example C - delegating to another agent (only when it is listed in ALLOWED AGENT TARGETS)
____@thought
DEDUCTION: Two files must be read and compared.
STATE: The SECRETARY does the reading.
ACTION PLAN: Give it the complete task.
____@manifest
PHASE: Delegation
PRIORITY: SECRETARY reads the two loaders
____@notes
Waiting for the SECRETARY report on config.py and settings.py.
____@TARGET
SECRETARY
____@message
Read @ROOT/src/app/config.py and @ROOT/src/app/settings.py. Report which settings each one loads and from where. Do not change files.
____@response
Asked the SECRETARY to read config.py and settings.py.

## Example D - two more tool calls (each one is the end of its own answer)
Writing a file:
____@tool: write_file
INTENT: Save the parser
ARGS:
  path: "@ROOT/src/parser.py"
  content: |
    def parse(text):
        return text.split()

Opening tool categories:
____@tool: open_tools
INTENT: I need to read files and search the knowledge
ARGS:
  category:
    - filesystem
    - knowledge
