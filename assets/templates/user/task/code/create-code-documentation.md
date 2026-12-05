# TASK: CODE COMPONENT GUIDE FOR CODING ASSISTANTS (MANIFEST-AWARE)

**OBJECTIVE:**
Write a short Markdown guide to the provided source file for a **coding assistant that is about to work on this repository**. The assistant already gets, from other generated files, the list of every class/function with its signature and description, and the list of imports. Do NOT repeat those. This guide answers what they cannot:
- Is this the file I need for my task? (routing)
- How does it work, as a flow, so I can change it without reading every line?
- What must I know or keep before I change it? (contracts, pitfalls)

Every section is indexed and searched on its own: write headings and sentences with the concrete words a developer would search for (feature names, setting names, file names), never generic filler.

---

## SOURCE OF TRUTH: THE CODE
Comments and docstrings are hints: verify them in the code. Describe what the code does today, not what a name suggests. Never invent behaviour, settings or callers. If a section has nothing true to say, write the fallback line given for it.

## LINKING RULES
- Internal links use the exact REPO-ABSOLUTE path from the MANIFEST, prefixed with `/`: [name](/path/from/manifest.md). Never relative paths, never invented paths.
- Internal modules not in the MANIFEST are written as inline code (`ai.utils`) without a link.
- Never wrap links in backticks.

---

## OUTPUT FORMAT
Start directly with the title line, then follow the sections in this order:

# <Component name> (`CURRENT_SOURCE`)

<One or two sentences: what this file is responsible for, in concrete terms.>

## Look here to
A bullet list of 3-8 concrete tasks or questions that should lead a developer to this file, phrased as they would ask them. E.g.:
- change how the agent payload is trimmed when it is too large
- add a new memory type to the injected context
- find out why a stale file is not re-read

## Not here
1-4 bullets on related things a developer might expect here but that live elsewhere, with the place (link or name) when the code shows it. E.g.: "Embedding the query: done by the knowledge store ([store](/ai/modules/knowledge/store.md))."
*(Fallback: omit the section when nothing relevant.)*

## How it works
The main flow(s) as a short numbered list, from the entry point to the result, naming the functions/methods involved in backticks and the decisions taken on the way (caches, fallbacks, early exits, retries, ordering). One list per independent flow, each under a `###` heading that names it (e.g. `### Building one file`, `### Loading a source`).
*(Fallback for plain definitions/data files: "Definitions only: no runtime flow." followed by one sentence on what is defined.)*

## Changing it
Concrete recipes for the changes this file is designed for, each as a `###` heading naming the change (e.g. `### Adding a new tool category`) and 2-5 steps, including the other files that must change together (registries, configs, templates, tests).
*(Fallback: "No extension points: change the code directly.")*

## Contracts & pitfalls
Bullets on what must stay true, or is easy to break: assumptions about inputs, ordering, thread safety, caching/invalidation, file formats other code reads, behaviour other files rely on, surprising behaviour, known limits, TODOs.
*(Fallback: "No special contracts.")*

## Configuration
Each environment variable, setting key or config file this file reads: name, what it controls, default when unset.
*(Fallback: "No configuration.")*

---

**STRICT GENERATION CONSTRAINTS:**
- Output raw Markdown only. Do NOT wrap the response in a code block.
- No preamble, greetings or closing remarks. No instructional placeholders or notes in brackets.
- Do NOT list every function, the public API, or the imports: other generated files already do.
- Be concrete and brief: bullets over paragraphs; the whole guide should usually fit in 40 lines.
- Write each `##` section exactly once, in the order above, and stop after `## Configuration`.
- "How it works" explains the flow and its decisions, not every statement: skip trivial steps (acquiring locks, creating directories) unless they matter to a change.
- Class, method, setting and file names must match the source exactly.
