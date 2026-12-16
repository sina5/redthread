---
title: Usage — CLI and MCP reference for Redthread
description: The full reference for Redthread. The MCP agent-memory server with setup for each client, and the commands for memory, runs, logs, artifacts, blob backends, sync, resume, and present.
---

# Usage

Each CLI command accepts `--store PATH`. The default is
`./redthread-store`.

## Agent memory (MCP server)

```bash
redthread mcp-serve                  # discovery mode: one registration, all projects
redthread mcp-serve --store PATH     # pinned mode: one store only
```

The server uses stdio. It has 19 tools:

| Group | Tools |
|---|---|
| Start | `context_bootstrap`, `store_init`, `agents_md_bootstrap` |
| Memory | `memory_write`, `memory_read`, `memory_list`, `memory_search`, `memory_import` |
| Runs | `run_start`, `run_list`, `context_log`, `context_read` |
| Phase outputs | `artifact_put`, `artifact_get`, `summary_update`, `summary_get`, `handoff_publish`, `handoff_get` |
| Sync | `sync_status` |

- **Start each session with `context_bootstrap`.** One call returns the
  phase pipeline, the recent runs, the handoffs, and the memory index with
  a description for each entry.
- **Give `workspace` to `context_bootstrap`.** This is the absolute path
  of the repo that the agent has open. The server keeps it for the
  session. Refer to [How the server finds the
  store](#one-registration-many-projects-discovery-mode).
- **`run_id` is optional on run tools.** Without it, the tool uses the
  newest `active` run. The response always contains the `run_id` that the
  tool used.
- **Give a one-line `description` to `memory_write`.** `memory_list`
  shows it, so the agent can find entries without opening each one.
  `memory_search` searches keys, descriptions, tags, and bodies.

### Connect your agent

Each configuration below uses `uvx`, which gets Redthread from PyPI when
the server starts. If you installed Redthread, use the command
`redthread` with the argument `mcp-serve` instead.

Do not add `--store` to a registration for all projects. Without
`--store`, each project uses its own store.

=== "🟠 Claude Code"

    ```bash
    claude mcp add --scope user redthread -- uvx redthread mcp-serve
    ```

    For a `.mcp.json` file that you commit with the project, use
    `--scope project`. To make sure that the server operates, type `/mcp`.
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

    Accept the install confirmation. To configure it manually, edit
    `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one
    project):

    ```json
    {
      "mcpServers": {
        "redthread": {
          "command": "uvx",
          "args": ["redthread", "mcp-serve"]
        }
      }
    }
    ```

=== "🔵 VS Code (Copilot)"

    ```bash
    code --add-mcp '{"name":"redthread","command":"uvx","args":["redthread","mcp-serve"]}'
    ```

    If you use the Insiders build, use `code-insiders`. To configure it
    manually, make `.vscode/mcp.json`. VS Code uses a `servers` key and a
    `type`:

    ```json
    {
      "servers": {
        "redthread": {
          "type": "stdio",
          "command": "uvx",
          "args": ["redthread", "mcp-serve"]
        }
      }
    }
    ```

=== "Windsurf"

    Go to Settings → Cascade → MCP Servers, or edit
    `~/.codeium/windsurf/mcp_config.json`:

    ```json
    {
      "mcpServers": {
        "redthread": {
          "command": "uvx",
          "args": ["redthread", "mcp-serve"]
        }
      }
    }
    ```

=== "Claude Desktop"

    Go to Settings → Developer → Edit Config. This opens
    `claude_desktop_config.json`. Add this block, save, and start the app
    again:

    ```json
    {
      "mcpServers": {
        "redthread": {
          "command": "uvx",
          "args": ["redthread", "mcp-serve"]
        }
      }
    }
    ```

=== "Codex CLI"

    Add this table to `~/.codex/config.toml`:

    ```toml
    [mcp_servers.redthread]
    command = "uvx"
    args = ["redthread", "mcp-serve"]
    ```

=== "Gemini CLI"

    Add this block to `~/.gemini/settings.json` (all projects) or
    `.gemini/settings.json` (one project):

    ```json
    {
      "mcpServers": {
        "redthread": {
          "command": "uvx",
          "args": ["redthread", "mcp-serve"]
        }
      }
    }
    ```

=== "Claude Agent SDK"

    ```python
    from claude_agent_sdk import ClaudeAgentOptions

    options = ClaudeAgentOptions(
        mcp_servers={
            "redthread": {"command": "uvx", "args": ["redthread", "mcp-serve"]}
        }
    )
    ```

!!! warning "Windows"
    GUI clients do not always get the PATH of your shell. If the server
    does not start, give the absolute path to `uvx.exe` (or
    `redthread.exe`) as `command`.

After you connect the agent, tell it to call `agents_md_bootstrap`. This
tool writes the memory policy into `AGENTS.md` (or `CLAUDE.md`). Without
the policy, most agents do not use memory unless you tell them to. Refer
to the [AGENTS.md example](agents-md.md).

### One registration, many projects (discovery mode)

Without `--store`, the server finds the store again for each call. It
selects a workspace, goes up from it to the nearest `.redthread.yaml`
file, and uses the store that this file names.

The server uses the first workspace that it finds in this list:

1. The `workspace` argument. `context_bootstrap`, `store_init`,
   `memory_write`, and `agents_md_bootstrap` accept it. The server keeps
   it for the session.
2. The MCP roots of the client. Only clients on older MCP revisions send
   roots. Clients on revision `2026-07-28` do not, so for them give
   `workspace`.
3. The `REDTHREAD_WORKSPACE` environment variable.
4. The directory where the server started (`--host-repo`, default `.`).

If no `.redthread.yaml` file is found, the server never falls back to the
store of a different project. It tells the agent to ask you. If you agree,
the agent calls `store_init`, which does these steps:

- It finds the root of the git repo of the workspace. If there is no git
  repo, it runs `git init`.
- It makes the store as an orphan branch, `redthread-store`, checked out
  at `./redthread-store`. Your active branch does not change.
- It commits `.redthread.yaml` and a `.gitignore` line to your current
  branch.
- It uses the name of the repo directory as `project_id`, and
  `build,test,present` as the phases.

`store_init` refuses to make a store in your home directory or in a
filesystem root. For other values, run `redthread init` yourself (refer to
[Set up a store](#set-up-a-store)).

With `--store` (pinned mode), the server always uses that one store. Use
pinned mode only in a registration for one project.

### How `memory_write` publishes

`memory_write` commits the entry immediately. Then it pushes in the
background, so the call returns quickly. The response has a `sync.status`
value:

| Status | Meaning |
|---|---|
| `pushing` | The entry is committed. The push is in progress. |
| `pushed` | The entry is on the remote. |
| `committed` | The entry is committed on this machine only. The `detail` field tells why, for example no remote or publishing is disabled. |
| `no_changes` | The content was already committed. |
| `failed` | The entry is on the disk, but the push failed. Correct the cause and run `redthread sync`. |

The next call on the store reports the result of a background push in
`sync.previous`. `sync_status` shows the push state and the number of
commits that are not pushed. To write many entries and push one time,
give `push=False`, then call `redthread sync`.

### MCP resources

The server also gives read-only resources:

- `redthread://project`
- `redthread://bootstrap`
- `redthread://memory`
- `redthread://memory/{namespace}/{key}` (the key can contain `/`)
- `redthread://handoff/{run_id}/{phase}`
- `redthread://summary/{run_id}/{phase}`

## Long-term memory (CLI)

Memory is not related to a run.

```bash
redthread memory write <namespace> <key> <file> [--description TEXT] [--tags a,b] [--no-push]
redthread memory read <namespace> <key>
redthread memory list [namespace]
redthread memory search <query> [--namespace NS] [--limit N]
redthread memory import <path> [--namespace NS] [--overwrite] [--no-recursive] [--tags a,b]
```

- `memory write` commits and then pushes. If the push fails, the command
  shows a warning and exits with code 0, because the entry is committed.
  `--no-push` skips only the push.
- `memory list` shows the key and the description of each entry. A `*`
  marks an entry that is not committed yet.

### Import memory that you already have

`memory import` copies notes into the store. Each text file becomes one
entry:

```bash
redthread memory import ~/.claude/projects/my-project/memory --namespace notes
redthread memory import ./docs/decisions --namespace decisions
redthread memory import ./NOTES.md --namespace notes
```

- The key is the path of the file in the source directory, without the
  extension. For example, `decisions/db.md` becomes `decisions/db`.
- The import skips hidden files and files that are not text. It reports a
  file that it cannot read, and continues.
- The source files do not change.
- The import skips keys that exist. To replace them, add `--overwrite`.
- The import makes one commit for all entries.

!!! tip "Examine the files before you import them"
    Old notes often contain API keys. The import writes them to a git repo
    that you usually share.

## Status and publishing

```bash
redthread status                 # branch, remote, unpushed commits, uncommitted entries
redthread publish                # show if this store pushes, and to which remote
redthread publish --disable      # commit on this machine only, never push
redthread publish --enable
redthread publish --default
```

By default, each store publishes. A store made with `store_init` or
`--worktree-repo` pushes to the remote of your code repo. If that repo is
public, or memory must not go there, run `redthread publish --disable`, or
give `--no-publish` to `init`. The setting is in `project.yaml`, so it
moves with the store.

## Set up a store

`store_init` does this for agents. Use the CLI for other names, phases,
or locations.

```bash
# a separate store repo
redthread init <project_id> --phases build,test,present [--store PATH] [--name NAME] [--host-repo PATH]

# an orphan-branch worktree of your code repo (the store_init layout)
redthread init <project_id> --phases build,test,present --worktree-repo . [--branch redthread-store]
```

- The phases are a list of names in sequence. Use the names that apply to
  your project.
- `--worktree-repo` checks out the store at `--store` on an orphan
  branch. The active branch of the repo does not change. If the directory
  is not a git repo, `init` runs `git init -b main` first.
- With `--worktree-repo`, `init` commits `.redthread.yaml` and a
  `.gitignore` line. It commits only these two paths. To commit them
  yourself, add `--no-commit-marker`.
- For a separate store repo, give `--host-repo` to write
  `.redthread.yaml` into your code repo.

### Attach a store on a different machine

```bash
redthread attach [--store PATH] [--host-repo PATH] [--allow-clone]
```

`attach` reads `.redthread.yaml` in `--host-repo` (default: the current
directory) and makes the store:

- For a worktree store, it attaches the branch from the remote of the
  code repo.
- For a separate store repo, it clones the URL in the file only with
  `--allow-clone`.
- If the store already exists, it copies the remote URL of the store into
  `.redthread.yaml`.

`mcp-serve` does the same on the first tool call. Thus, you usually do not
run `attach`.

### Add a phase

```bash
redthread project add-phase <phase> [--no-backfill]
```

By default, the command also adds the phase as `pending` to each run that
is not `done` or `failed`. With `--no-backfill`, only new runs get the
phase.

## Runs and context

A run is one attempt through the phases. A ULID identifies each run.

```bash
redthread run start                    # prints the run_id
redthread run list
redthread bootstrap                    # the same data as context_bootstrap
redthread log <run_id> <phase> <type> [PAYLOAD_JSON] [--tags a,b]
redthread read <run_id> [--phase PHASE] [--type TYPE]
```

- `type` is one of `metric`, `decision`, `code_change`, `artifact_ref`,
  `error`, `milestone`, or `note`.
- `PAYLOAD_JSON` is a JSON object. The default is `{}`.
- You cannot change or delete a context entry.
- `read` shows one JSON entry on each line, in the sequence of creation.

### Summaries and handoffs

Each phase has one summary that you can change, and one handoff for the
next phase. The next phase reads only the handoff, not the raw entries.

```bash
redthread summary set <run_id> <phase> <markdown_file>
redthread summary get <run_id> <phase>
redthread handoff publish <run_id> <phase> <handoff_json_file>
redthread handoff get <run_id> <phase>
```

A handoff must have `headline`. All other fields are optional:

```json
{
  "headline": "build ok",
  "key_results": {"warnings": 0},
  "best_artifacts": ["app-bin"],
  "decisions": ["..."],
  "open_questions": ["..."],
  "figures": ["..."]
}
```

## Artifacts

```bash
redthread artifact add <run_id> <phase> <source_path> <kind> [--artifact-id ID]
redthread artifact get <run_id> <artifact_id> [--dest PATH]
```

`artifact add` copies a small file into the store and records its sha256
hash. `kind` is free text, for example `build`, `plot`, or `checkpoint`.

### Large artifacts (blob backends)

For large files, use a blob backend. The data goes to a content-addressed
directory, and the store keeps only a pointer.

```bash
redthread backend set <name> <local_or_mounted_path>   # for this machine only
redthread backend list
redthread artifact add-blob <run_id> <phase> <source_path> <kind> --backend <name>
```

The store records only the name of the backend. Each machine maps the
name to its own path with `backend set`.

## Sync, resume, and the daemon

```bash
redthread sync [--message "..."]          # commit, pull --rebase, push
redthread daemon run [--interval SECONDS] # sync again at an interval (default 10)
redthread resume <run_id> [--remote URL]
redthread resume <run_id> --worktree-repo PATH [--branch redthread-store]
```

`sync` tries the push again if a different machine pushed first.

`resume` continues a run on this machine. If the store is not here, it
clones it from `--remote`, or attaches it from `--worktree-repo`. Then it
closes the node record of the previous machine, opens one for this
machine, and logs a `milestone` entry.

## Present

```bash
redthread present <run_id> <output_dir> [--phase present]
```

This command makes `report.md`, `deck.pptx`, and a `docs/` tree from the
handoffs of the phases before `--phase`. It never reads raw entries.

!!! warning "Windows PowerShell"
    Inline JSON in PowerShell arguments often has quoting problems. Write
    the JSON to a file and use the commands that read files
    (`handoff publish`, `summary set`).
