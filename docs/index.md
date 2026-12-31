---
title: Redthread — portable, git-backed memory for AI agents (MCP)
description: Give your AI coding agent portable, git-backed memory over MCP. Redthread syncs agent memory, pipeline context, and artifacts between machines through a git remote. It operates with Claude Code, Grok Build, Windsurf, and other clients.
---

# Redthread

![Redthread — a red thread running through every phase of a pipeline](assets/redthread.png)

**Portable, git-backed memory for AI agents and multi-phase workflows.**

A coding agent usually keeps its memory in a local folder (`.claude/`,
`.agent/`) on one machine. Redthread replaces this folder with a
**git-backed memory store** that an MCP server gives to the agent. Your
agent sees the same memory on your laptop, on a dev server, and on each
machine that clones the store.

The same store also keeps the context of a multi-phase pipeline, for
example build → test or train → eval. Between the phases, it keeps a
curated handoff.

<div class="rt-term-window">
<div class="rt-term-bar"><span class="rt-term-dot"></span><span class="rt-term-dot"></span><span class="rt-term-dot"></span><span class="rt-term-title">redthread — one project, two machines</span><button class="rt-term-toggle" id="rt-term-toggle" type="button" hidden aria-pressed="false" aria-label="Pause the terminal demo"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 4h4v16H6V4zm8 0h4v16h-4V4z"/></svg><span>Pause</span></button></div>
<pre class="rt-term" tabindex="0" role="region" aria-label="Terminal transcript: make a Redthread store, write memory, and read the same memory on a second machine"><span class="rt-term-note"># One-time setup. The store is an orphan branch of this repo. A second remote is not necessary.</span><span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread init my-project --phases build,test,present --store ./redthread-store --worktree-repo .</span>
<span class="rt-term-out">initialized store at redthread-store (phases: build, test, present)</span>
<span class="rt-term-out">committed the store's scaffolding</span>
<span class="rt-term-out">committed .redthread.yaml to the host repo (and gitignored the store directory)</span>
<span class="rt-term-out">publishes: yes — there is no remote yet; memory is committed here and pushed after you add one (git remote add origin URL)</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">claude mcp add --scope user redthread -- redthread mcp-serve</span>
<span class="rt-term-out">Added stdio MCP server redthread with command: redthread mcp-serve to user config</span>
<span class="rt-term-note"># Memory syncs through the remote of this repo. To keep it local, use `publish --disable`.</span><span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread publish</span>
<span class="rt-term-out">publishes: yes — this store is a worktree of its host repo and pushes to</span>
<span class="rt-term-out">that repo's remote (git@github.com:acme/myproj.git)</span>
<span class="rt-term-note"># Your agent does the steps below over MCP: memory_write, memory_search, context_log.</span><span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread memory write notes db-choice notes.md --description "Why we picked Postgres"</span>
<span class="rt-term-out">written (pushed) — remote: git@github.com:acme/myproj.git</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread memory list</span>
<span class="rt-term-out">  notes/db-choice	Why we picked Postgres</span>
<span class="rt-term-out">  sessions/2026-09-22_add-eval-worker	Added the eval worker; 412 tests green</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread memory search postgres</span>
<span class="rt-term-out">notes/db-choice	Postgres over SQLite: the eval workers need concurrent writers.</span>
<span class="rt-term-note"># The same store keeps the pipeline context (build → test → present).</span><span class="rt-term-prompt">$</span> <span class="rt-term-cmd">run_id=$(redthread run start)</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread log $run_id build note '{"msg": "compiled 412 files in 31s"}'</span>
<span class="rt-term-out">01M34YFZ5K3T10D0CBJYDVW13P</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread handoff publish $run_id build handoff.json</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread sync</span>
<span class="rt-term-out">synced (pushed to git@github.com:acme/myproj.git)</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread status</span>
<span class="rt-term-out">store	~/code/myproj/redthread-store (my-project)</span>
<span class="rt-term-out">branch	redthread-store [worktree]</span>
<span class="rt-term-out">commits	yes</span>
<span class="rt-term-out">remote	git@github.com:acme/myproj.git</span>
<span class="rt-term-out">publishes	yes — this store is a worktree of its host repo and pushes to that repo's remote</span>
<span class="rt-term-out">unpushed	0 commit(s)</span>
<span class="rt-term-out">uncommitted	nothing</span>
<span class="rt-term-note rt-term-rule"># A different machine. It has only a git clone.</span><span class="rt-term-prompt">$</span> <span class="rt-term-cmd">git clone git@github.com:acme/myproj.git &amp;&amp; cd myproj</span>
<span class="rt-term-out">Cloning into 'myproj'...</span>
<span class="rt-term-out">done.</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread attach</span>
<span class="rt-term-out">attached redthread-store (worktree mode)</span>
<span class="rt-term-prompt">$</span> <span class="rt-term-cmd">redthread memory list</span>
<span class="rt-term-out">  notes/db-choice	Why we picked Postgres</span>
<span class="rt-term-out">  sessions/2026-09-22_add-eval-worker	Added the eval worker; 412 tests green</span></pre>
</div>

## Install

```bash
uv tool install redthread    # or: pip install redthread
```

## Quick start

1. Register the MCP server one time. The same registration serves all your
   projects, so do not give a `--store` path.

    ```bash
    claude mcp add --scope user redthread -- uvx redthread mcp-serve
    ```

    For Grok Build, VS Code, Windsurf, and other clients, refer to
    [Connect your agent](usage.md#connect-your-agent).

2. Open a repo with your agent. Tell the agent to call
   `agents_md_bootstrap`. This tool writes a short memory policy into the
   `AGENTS.md` (or `CLAUDE.md`) file of the project.

3. If the repo has no store yet, the agent asks you. Then it calls
   `store_init`. The store is an orphan branch of the same repo, checked
   out at `./redthread-store`. Your active branch does not change.

4. Commit and push the repo as usual. On a different machine, clone the
   repo and register the same MCP command. The server finds the store from
   the committed `.redthread.yaml` file.

For a step-by-step procedure, refer to the [Quickstart](quickstart.md).

!!! danger "Do not store secrets"
    The memory store is a git repo, and usually you push it to a shared
    remote. If you write API keys, tokens, or credentials to memory, git
    keeps them in the history. All persons with access to the remote can
    see them.

## Why use Redthread?

- **Memory moves with the project, not with the machine.** Each key is
  `project_id` / `run_id` / `phase` / `entry_id`, never a hostname or an
  absolute path.
- **You do not operate a server.** A git remote (GitHub, GitLab, or a bare
  repo) is the source of truth.
- **Two machines can write at the same time.** Each context entry is a
  new file with a unique ULID name, so git merges the writes without
  conflicts.
- **Phases hand off a small contract, not raw data.** Each phase publishes
  one validated handoff. `redthread present` makes a report, a slide deck,
  and a docs tree from these handoffs.
- **Phase names are data.** `build → test → present` and
  `train → eval → present` use the same core code.

## Where to go next

- [Quickstart](quickstart.md): Set up memory for an agent, or use the CLI.
- [Usage](usage.md): The full CLI and MCP reference.
- [AGENTS.md example](agents-md.md): The memory policy for your project.
- [FAQ](faq.md): Common questions.
- [Architecture](architecture.md): The data model and the sync design.
- [Store format](store-format.md): The on-disk schema.
