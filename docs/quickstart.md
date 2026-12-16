---
title: Quickstart — give your AI agent portable memory in one minute
description: Install Redthread, connect it to Claude Code or a different MCP client, and let your agent keep its memory in a git-backed store. Or use the CLI to record a multi-phase pipeline.
---

# Quickstart

## 1. Install

```bash
pip install redthread          # or: uv tool install redthread
```

If you register the server with `uvx` (step 2), you can skip this step.
`uvx` gets Redthread from PyPI when the server starts.

## 2. Connect your agent

Register the server one time. Do not give a `--store` path. Without it,
each project gets the store that its own `.redthread.yaml` file names.

=== "🟠 Claude Code"

    ```bash
    claude mcp add --scope user redthread -- uvx redthread mcp-serve
    ```

    To make sure that the server operates, type `/mcp` in Claude Code.
    The `redthread` server shows as connected with 19 tools.

=== "⚫ Grok Build"

    This command makes the install deeplink and opens it:

    ```bash
    python -c "
    import base64, json, webbrowser
    config = {'command': 'uvx', 'args': ['redthread', 'mcp-serve']}
    encoded = base64.b64encode(json.dumps(config).encode()).decode()
    webbrowser.open(f'cursor://anysphere.cursor-deeplink/mcp/install?name=redthread&config={encoded}')
    "
    ```

    Accept the install confirmation.

=== "🔵 VS Code (Copilot)"

    ```bash
    code --add-mcp '{"name":"redthread","command":"uvx","args":["redthread","mcp-serve"]}'
    ```

    If you use the Insiders build, use `code-insiders` instead of `code`.

If you installed Redthread in step 1, you can use `redthread mcp-serve`
instead of `uvx redthread mcp-serve`. For other clients, refer to
[Connect your agent](usage.md#connect-your-agent).

## 3. Set up memory for a repo

Open the repo with your agent and tell it:

> Call `agents_md_bootstrap`.

This tool writes a short memory policy into `AGENTS.md` (or `CLAUDE.md`).
The policy tells the agent to read memory at the start of each session
and to write a note after each task. For the text and the reasons for it,
refer to the [AGENTS.md example](agents-md.md).

If the repo has no store yet, the agent asks you. Then it calls
`store_init`, which does these steps:

- It makes the store as an orphan branch, `redthread-store`, checked out
  at `./redthread-store`. Your active branch does not change.
- It commits `.redthread.yaml` and a `.gitignore` line to your current
  branch.

## 4. Use the same memory on a different machine

The store pushes to the remote of your repo. On the different machine:

1. Clone the repo.
2. Register the same MCP command (step 2).

The server reads `.redthread.yaml` and attaches the store automatically
on the first tool call.

!!! warning "Know where the memory goes"
    The store pushes to the same remote as your code. If the repo is
    public, run `redthread publish --disable` in the repo to keep memory
    on this machine only. Never write secrets to memory.

## Use the CLI without an agent

The same store records the runs of a multi-phase pipeline. First make a
store. Then record a run:

```bash
# make a store with your own phase names
redthread init demo --phases build,test,present --store ./my-store

# a run is one attempt through the phases
run_id=$(redthread run start --store ./my-store)

# add context entries while a phase works
redthread log "$run_id" build note '{"msg": "build started"}' --store ./my-store

# publish the handoff of the build phase for the next phase
echo '{"headline": "build ok", "key_results": {"warnings": 0}}' > handoff.json
redthread handoff publish "$run_id" build handoff.json --store ./my-store

# the test phase reads only the handoff
redthread handoff get "$run_id" build --store ./my-store

# the full history, one JSON entry for each line
redthread read "$run_id" --store ./my-store
```

To share this store, add a remote and sync:

```bash
git -C ./my-store remote add origin git@github.com:you/my-store.git
redthread sync --store ./my-store
```

For artifacts, large files, `resume`, and `present`, refer to
[Usage](usage.md).
