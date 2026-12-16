---
title: AGENTS.md example — set up Redthread as your project's agent memory
description: An AGENTS.md (or CLAUDE.md) section that you can copy. It tells your coding agent to use Redthread as the project memory, and to ask you to install Redthread when it is missing.
---

# AGENTS.md example

Registering the MCP server gives the agent the *tools*. This section in
`AGENTS.md` (or `CLAUDE.md`) tells the agent *when* to use them.

You do not have to copy it manually. Tell the agent to call
`agents_md_bootstrap`. The tool writes this section. If the store already
exists, the tool also puts in your `project_id`. If the section is already
in the file, the tool does nothing.

## The section

To copy it manually, put it near the top of the file and replace
`<project_id>` with the `project_id` of your store.

````markdown
## Agent memory (Redthread)

This project's long-term memory is a Redthread store (MCP server `redthread`).
Every session, machine, and agent on this project shares it. Use no other memory.

**If Redthread is missing** (no `redthread` MCP tools and no `redthread` command),
STOP and ask the user to install it before you continue. Do not fall back to
another memory. Suggest these commands, then starting a new session:

```bash
uv tool install redthread    # or: pip install redthread
claude mcp add --scope user redthread -- redthread mcp-serve
```

Other clients: https://sina5.github.io/redthread/usage/#connect-your-agent

If only the MCP tools are missing, suggest the `claude mcp add` line, and
until then use the CLI from the repo root: `redthread bootstrap`,
`redthread memory list|search|read|write`.

**Each session:**

1. Call `context_bootstrap` first, with this repo's absolute path as `workspace`.
   Then `memory_read` the entries that apply to the task.
2. If `project.project_id` is not `<project_id>`, or `store.binding` is not `ok`,
   STOP: the server has another project's store. Tell the user. Do not write.
3. If this repo has no store yet, ask the user, then call `store_init`.

**Writing memory:**

- After each non-trivial task, without being asked, call `memory_write`:
  namespace `sessions`, key `YYYY-MM-DD_short-slug`, a one-line `description`,
  and a body with what changed, why, how you validated it, and what is left.
- Put durable rules and decisions in `notes`. Call `memory_search` first and
  update the existing entry instead of adding a near-duplicate.
- If the returned `sync` field says `failed`, tell the user.
- Never write memory anywhere else (`~/.claude/projects/**/memory/`, scratch
  notes files). Never store secrets: the store is a git repo with a remote.
- Never check out the `redthread-store` branch here. Use the tools.
- Subagents do not read this file. Tell them to call `context_bootstrap`.
````

## Why the section has this structure

- **The install check comes first.** On a new machine, the agent cannot
  know if Redthread is installed. The section tells it to stop and ask
  you. It does not install software without your permission.
- **The section prohibits other memory locations.** Memory in the local
  folder of a harness stays on one machine.
- **The CLI is the fallback.** If the MCP server is not connected, the
  agent uses the CLI on the same store.
- **The section tells the agent when and where to write.** It gives the
  namespace, the key format, and the content of each note.
- **The project id check stops writes to the wrong store.** If the server
  has the store of a different project, the agent stops.

If the store is not at `./redthread-store`, `agents_md_bootstrap` adds the
correct `--store` value to the CLI line. If you copy the section manually,
add `--store <path>` yourself.

!!! danger "Do not store secrets"
    The store is a git repo, and usually you push it to a shared remote.
    Git keeps all that you write in its history.
