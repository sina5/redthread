---
title: FAQ — Redthread agent memory and pipeline context
description: Frequently asked questions about Redthread. How it compares to local agent memory folders, which MCP clients it supports, what occurs when two machines write at the same time, how it keeps large files, and which operating systems it supports.
---

# FAQ

## How is Redthread different from the local memory folder of my agent?

A `.claude/` or `.agent/` folder stays in one directory on one machine. A
Redthread store is a git repo. When you clone it on a different machine,
the agent sees the same memory.

## Must I operate a server?

No. The hub is a git remote, for example GitHub, GitLab, or a bare repo.
The MCP server is a local process that your agent starts.
`redthread daemon run` is optional. It only commits and pushes at an
interval.

## Which AI tools can I use?

You can use all MCP clients that support stdio servers.
[Connect your agent](usage.md#connect-your-agent) gives the configuration
for Claude Code, Claude Desktop, Grok Build, Windsurf, VS Code (GitHub
Copilot), Codex CLI, Gemini CLI, and the Claude Agent SDK. You can also use
the CLI with no agent.

## What occurs if two machines write at the same time?

- **Context entries** never conflict. Each entry is a new file with a
  unique ULID name. If a different machine pushed first, `sync` rebases and
  tries the push again.
- **Memory entries** can conflict if two machines change the same key
  before they sync. Then `sync` stops with a git rebase conflict. Both
  versions stay in git, but you must resolve the conflict with git in the
  store directory. To prevent this, write to different keys, for example
  one `sessions` entry for each session.

## How does Redthread keep large files?

Redthread commits small artifacts into the store repo. For large files,
use a **blob backend**. The data goes to a content-addressed directory,
and git keeps only a pointer with a sha256 hash. Each machine maps the name
of the backend to its own local or mounted path. Refer to
[Large artifacts](usage.md#large-artifacts-blob-backends).

## Can I keep the store in my code repo?

Yes. This is the default for `store_init`. The store is an orphan branch
of your code repo, checked out in a separate directory. Your active branch
does not change, and you do not need a second remote. The store pushes to
the same remote as your code.

Use a separate store repo if the memory must have its own access control,
or if it must not go where your code goes.

## How does a new machine find the store?

The `.redthread.yaml` file in your code repo tells it. `store_init` and
`redthread init --worktree-repo` commit this file. It records the mode,
the path, and the branch (or the URL of the store repo).

On a new machine, clone the code repo and register the same MCP command.
The server attaches the store on the first tool call. You can also run
`redthread attach`.

A store in a separate repo is cloned automatically only if you give
`--allow-clone`. This is because Redthread then runs `git clone` on a URL
from a committed file.

## I registered the server one time, and all my repos use the same memory. Why?

The registration has a `--store` flag. `--store` binds the server to one
store. Clients such as Grok Build, Windsurf, and the user-level
configuration of VS Code use one registration for all project windows.
Thus, all repos write to that one store.

Remove `--store` from the registration. Then the server finds the store
for each call from the `.redthread.yaml` file of the workspace. Refer to
[One registration, many
projects](usage.md#one-registration-many-projects-discovery-mode).

## Can I add a phase after a project starts?

Yes. Run `redthread project add-phase <name>`. By default, the command
also adds the phase as `pending` to each run that is not `done` or
`failed`. To change only new runs, add `--no-backfill`.

## Is Redthread only for machine-learning pipelines?

No. Each project declares its own phase names. `build,test,present` and
`train,eval,present` use the same core. A test makes sure that the core
modules contain no domain-specific words.

## Does Redthread operate on Windows and macOS?

Yes. CI runs the full test suite on Windows, macOS, and Ubuntu. The store
keeps only relative POSIX paths, so you can move a store between operating
systems.

## What is the license?

MIT. The source is at
[github.com/sina5/redthread](https://github.com/sina5/redthread).
