# Redthread

Portable, git-backed memory for AI agents and multi-phase workflows.

[![CI](https://github.com/sina5/redthread/actions/workflows/ci.yml/badge.svg)](https://github.com/sina5/redthread/actions/workflows/ci.yml)
[![Docs](https://github.com/sina5/redthread/actions/workflows/docs.yml/badge.svg)](https://sina5.github.io/redthread/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/redthread.svg)](https://pypi.org/project/redthread/)

![Redthread — a red thread running through every phase of a pipeline](docs/assets/redthread.png)

Redthread replaces the local memory folder of a coding agent (`.claude/`,
`.agent/`) with a **git-backed store** that an MCP server gives to the
agent. Each machine that clones the store shows the same memory.

**[Read the docs →](https://sina5.github.io/redthread/)**

## Install

```bash
pip install redthread          # or: uv tool install redthread
```

## Quick start

1. Register the MCP server one time for all your projects. You do not
   give a `--store` path.

   ```bash
   # Claude Code
   claude mcp add --scope user redthread -- uvx redthread mcp-serve

   # VS Code (Copilot)
   code --add-mcp '{"name":"redthread","command":"uvx","args":["redthread","mcp-serve"]}'
   ```

   If `redthread` is already installed, remove `uvx`. For Grok Build, Windsurf,
   Claude Desktop, Codex CLI, and Gemini CLI, refer to
   [MCP client setup](https://sina5.github.io/redthread/usage/#connect-your-agent).

2. Open a repo with your agent and tell it to call `agents_md_bootstrap`.
   This tool writes the usage policy into the `AGENTS.md`/`CLAUDE.md` file
   of the project.

3. If the repo has no store yet, the agent asks you, then calls
   `store_init`. The store is an orphan-branch worktree of the same repo
   at `./redthread-store`. The active branch does not change.

To use Redthread without an agent, use the CLI:

```bash
redthread run start --store ./my-store
redthread log <run_id> build note '{"msg": "hello"}' --store ./my-store
redthread read <run_id> --store ./my-store
```

## Features

- **Agent memory over MCP** for Claude Code, Grok Build, Windsurf, VS Code,
  and other clients.
- **One registration for many projects**: each workspace gets the store
  that its committed `.redthread.yaml` file names.
- **Portable keys**: `project_id` / `run_id` / `phase` / `entry_id`, never
  a hostname or an absolute path. To continue a run on a different
  machine, use `redthread resume`.
- **Multi-phase pipelines**: each project declares its phases in
  `project.yaml` (for example build → test → present). Each phase
  publishes a small, validated **handoff** to the subsequent phase.
- **Content-addressed artifacts**: small files are committed inline. Large
  files go to a blob backend that you can replace.
- **Reports from handoffs**: `redthread present` makes a markdown report,
  a slide deck, and a docs-site tree from a run.
- **Automatic attach**: on a new clone, only `git clone` and the same MCP
  command are necessary.

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run --group docs mkdocs serve   # show the docs locally
```

For release notes, refer to [CHANGELOG.md](CHANGELOG.md).
