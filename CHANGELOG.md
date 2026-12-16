# Changelog

All notable changes to this project are documented in this file.

## [0.16.1] - 2026-12-16

### Fixed

- **Entry ids now always sort in creation order.** Two ULIDs made in the
  same millisecond could sort in the wrong order, because their random
  parts are not ordered. Entry logs are sorted by `entry_id`, so two
  entries written quickly could show in the wrong order. The release job
  for 0.16.0 failed on this problem, so 0.16.0 was not published. Each new
  id from a process is now larger than the id before it.
- **A memory key or namespace with `:` is refused.** On Windows, a key such
  as `C:notes` was joined as a path on drive `C:`, outside the store, and
  `name:stream` wrote an alternate data stream. Agents write memory keys
  in free form, so Redthread now refuses `:` on all operating systems.
- **A sync conflict no longer leaves the store in a stopped rebase.** When
  two machines changed the same memory entry, `git pull --rebase` stopped
  on a conflict and stayed stopped. The next write then committed on a
  detached HEAD, and the earlier commit of this machine fell out of the
  branch history without an error. Redthread now aborts the rebase and
  reports the conflict, so the commits of this machine stay on its branch.
  Redthread also refuses to commit while a rebase is stopped.
- **The status line for a store with no remote is clear.** `init`,
  `publish`, and `status` now say that there is no remote yet, and that
  memory is pushed after you add one.

### Changed

- **The README is shorter.** It now shows the install and quick start
  commands first, and the features after them.
- **The docs call Cursor by its new name, Grok Build.** The configuration
  paths (`~/.cursor/mcp.json`) and the install deeplink do not change.
- **The docs are shorter and correct.** The quickstart CLI procedure now
  makes the store first. The docs now give the correct `sync.status`
  values, the correct sync order (commit, pull with rebase, push), and the
  roots behavior of `2026-07-28` clients. They also describe the MCP
  server as `MCPServer` (SDK 2.x), and the blob backends that exist.
- **The version is written in one place.** `redthread.__version__` now
  reads the version of the installed package, so only `pyproject.toml`
  sets it. The README badge shows the version on PyPI.
- **The docs stay on MkDocs 1.x.** MkDocs 2.0 removes the plugin system
  that Material for MkDocs uses, so the `docs` group pins `mkdocs<2` and
  `mkdocs-material<10`.

## [0.16] - 2026-12-16

### Changed

- **The MCP server now runs on the MCP Python SDK 2.x.** The pin moves from
  `mcp>=1.28.1,<2` to `mcp>=2.3,<3`, and the server is built on `MCPServer`,
  which replaces `FastMCP` in SDK 2.x. The server supports spec revision
  `2026-07-28` and still serves clients that only speak 2025-era revisions.
  The server now reports its own version in `serverInfo`.

- **Pass `workspace` to `context_bootstrap`.** Spec `2026-07-28` deprecates
  roots and removes server-initiated requests, so clients on that revision
  never tell the server which directory is open. For those clients the
  `workspace` argument is the only reliable way to select the right store.
  Without it, the server falls back to `REDTHREAD_WORKSPACE` and then the
  launch directory, as before. The server asks for roots only when the
  client declares the capability.

### Fixed

- **Parallel tool calls can no longer collide on one store.** SDK 2.x runs
  synchronous tool handlers on worker threads, so two calls can run at the
  same time. Every tool that writes to a store now holds a lock for that
  store, and the store router guards its own state, so two commits never
  race on the same git index.

- **Error messages still reach the agent.** SDK 2.x replaces the text of an
  unexpected exception with a generic "Error executing tool" message. The
  server now passes Redthread's own errors (a missing store, an invalid
  key, an unknown entry type) through with their full message. This
  applies to both tools and resources.

- **A missing memory entry or summary is now a standard "not found"
  error.** Reading one returns JSON-RPC error `-32602` with the URI, so a
  client can tell it apart from other failures.

- **Memory keys that contain `/` can be read as resources.** `memory_import`
  makes keys such as `team/decisions/sqlite` from source subfolders. The
  `redthread://memory/{namespace}/{key}` template matched only one path
  segment, so those entries could not be read as resources. The template is
  now `redthread://memory/{namespace}/{+key}`. Keys that contain `..`
  segments or absolute paths are still rejected.

## [0.15] - 2026-11-18

### Changed

- **One flagless MCP registration now covers every project.** In
  discovery mode (`redthread mcp-serve` with no `--store`), `store_init`
  on a repo with no `.redthread.yaml` used to refuse and send you to the
  CLI. Now it creates the store itself: an orphan-branch worktree at
  `./redthread-store` in the repo root, with the marker and a `.gitignore`
  line committed to the current branch. `project_id` (defaults to the repo
  directory name) and `phases` (defaults to `build,test,present`) are now
  optional. It refuses to work in the home directory or a filesystem
  root. The no-marker error now tells the agent to ask the user before
  calling `store_init`.
- **The docs register the server once, without `--store`.** Claude Code
  uses `claude mcp add --scope user redthread -- uvx redthread mcp-serve`,
  and every other client's snippet drops `--store` too.
- **A tighter AGENTS.md section that asks to install Redthread.** The text
  `agents_md_bootstrap` writes (and the docs sample, now generated from
  it) is about half as long. It tells the agent to stop and ask the user
  to install Redthread when neither the MCP tools nor the CLI exist,
  instead of quietly working without memory. It no longer pins an
  absolute `--store` path, which was wrong on every other machine; the CLI
  line names a store only when it is not at `./redthread-store`.
- **Docs site: Cloudflare Web Analytics replaces Google Analytics.** It is
  cookieless, so the cookie-consent banner and its footer link are gone.

## [0.14] - 2026-09-23

### Changed

- **Worktree stores publish by default again.** 0.13 stopped them pushing
  until `redthread publish --enable`, so every existing worktree store
  quietly stopped syncing when it was upgraded. In the field, one had 10
  commits that never left the machine. Memory that stays on one machine
  isn't portable, so pushing is the default for every store once more. What
  0.13 got right is kept: the policy always names the remote a worktree
  store inherited, and `redthread publish --disable` (or
  `init --no-publish`) keeps a store local. Stores that set `publish`
  explicitly are unaffected.

### Fixed

- **A slow remote can no longer hold up the agent.** A `redthread memory
  write` from the CLI (the fallback when the MCP server isn't connected)
  pushed in the foreground with 60 seconds per git call across up to five
  retries, which could block for minutes. `sync` now takes a total time
  budget covering every pull, push, and backoff. The CLI write gets
  20 seconds and the background worker gets 120. Running out reports
  `committed` rather than `failed`, since the write is durable and only
  the publish is deferred. MCP shutdown now waits 10 seconds for an
  in-flight push instead of 30.

- **A failed push is no longer forgotten when the session ends.** A
  background push's outcome only reached the next write in the same
  process, so a failure on a session's last write was never reported, and
  its commits stayed unpushed until someone happened to run `sync`. Every
  push outcome is now recorded in the store's git directory (per machine,
  never committed). `context_bootstrap` checks for unpublished commits at
  the start of every session, reports them with the last push outcome
  under `sync`, and republishes them in the background. `sync_status`
  falls back to the recorded outcome too.

- **`init`/`attach`/`resume` refuse a store branch that isn't an orphan.**
  Attaching to an existing branch that shares history with the host's code
  (a name collision like `--branch dev`, or a legacy `memories` branch cut
  from `main`) would have put memory commits on top of the project's code.
  It now fails with an explanation. Creating a new branch is unchanged: it
  is always an orphan.

## [0.13] - 2026-08-31

Durability fixes, from a field report where four memory entries written
with `--no-push` sat untracked on an unborn branch for a whole session and
nothing said so.

### Fixed

- **`--no-push` no longer skips the commit.** `memory write --no-push` (and
  `memory import --no-push`, and `push=False` on the `memory_write` /
  `memory_import` MCP tools) declined committing as well as pushing, so an
  entry written that way existed only as an untracked file — one
  `git clean` from gone, and invisible to every other machine forever.
  Committing is about durability and has no consequences off this machine;
  pushing is about distribution. Only the second is optional now, and the
  help text says so.

- **A machine with no git identity no longer silently skips store commits.**
  `git commit` refuses outright where `user.name`/`user.email` were never
  configured — a fresh machine, a container, CI — which meant a new store's
  first commit never happened and everything in it stayed untracked, on
  exactly the machines least likely to notice. Store commits now fall back
  to a `Redthread <redthread@localhost>` identity, passed per invocation so
  nothing is written to the user's git config and a real identity always
  wins. The marker commit into the user's own code repo keeps the previous
  behaviour and still reports a failure instead of authoring a commit as
  somebody they never configured.

- **`init` no longer leaves the store's branch unborn.** `redthread init`
  (both modes) now commits the scaffolding it writes, so the branch is a
  real ref from the start. An unborn branch does not appear in
  `git branch -a`, makes `git log` fail outright, and leaves every file in
  the store untracked — indistinguishable, by inspection, from a setup that
  failed. The command reports whether that first commit landed.

- **`memory write` says what happened.** It printed nothing at all on
  success, so "written, committed, pushed" and "written and nothing else"
  looked identical from the terminal. That silence is what let the bug
  above survive four writes. It now prints one line — the status from
  `sync_report`/`commit_report`, plus the remote it pushed to or the reason
  it did not. `memory import` reports its sync outcome too.

- **`memory list` can tell written from durable.** It reads the working
  tree, so it happily listed entries that were not committed — while being
  the natural way to check that a write worked. Uncommitted entries are now
  marked `*` in the CLI (with a note on stderr) and carry
  `uncommitted: true` in the `memory_list` MCP tool.

### Added

- **A worktree store no longer publishes to the host repo's remote by
  default.** A git worktree shares its parent repository's remotes, so a
  `--worktree-repo` store — presented as separate from the project, on its
  own orphan branch, gitignored in the host repo — was pushing memory to
  the project's own origin, in the reported case a public GitHub repo
  holding network topology and firewall notes. Such a store now commits
  locally and publishes only once told to. New `redthread publish` reports
  or sets that per store (`--enable` / `--disable` / `--default`), and
  `redthread init` takes `--publish` / `--no-publish`; the choice is stored
  in `project.yaml`, so it travels with the store. A store with its own
  repo is unaffected and still publishes by default.

- **`redthread status`**: whether this store's content is actually safe —
  branch, whether it has commits, remote, whether it publishes and why,
  unpushed commit count, and any uncommitted memory entry. The `sync_status`
  MCP tool reports the same publishing state.

- `sync_report` now names the remote it pushed to, so a caller can see
  where memory went rather than only that it went.

## [0.12] - 2026-08-26

### Added

- **Discovery mode: one MCP registration, the right store in every repo.**
  `redthread mcp-serve` with no `--store` now resolves the store per call
  instead of pinning one for the life of the process. Each call walks up
  from its workspace to the nearest committed `.redthread.yaml` and serves
  the store that marker names. This is the fix for clients that keep a
  single global MCP registration and reuse it for every project window
  (Cursor's `~/.cursor/mcp.json`, Windsurf, VS Code's user-level
  `mcp.json`), where one `--store` meant every repo wrote into the first
  repo's store.

  The workspace comes from the first source that answers: the new
  `workspace` argument on `context_bootstrap` (also on `store_init`,
  `memory_write`, and `agents_md_bootstrap`), which sticks for the rest of
  the session; the client's declared MCP roots, asked for automatically;
  the `REDTHREAD_WORKSPACE` environment variable; or the launch directory.
  A workspace with no marker is refused, naming the `redthread init` /
  `redthread attach` command that fixes it — never silently served another
  project's store.

- **`agents_md_bootstrap` now tells agents to pass `workspace`** on their
  first `context_bootstrap` call, so a globally-registered server lands on
  the right store without the user configuring anything per project.

### Changed

- `--store` is now optional on `mcp-serve`. Passing it keeps the previous
  behaviour exactly, including the `store.binding` mismatch warning.

## [0.11] - 2026-08-25

### Fixed

- **A broken presentation stack no longer takes down the whole CLI.** The
  CLI imported the `present` adapter (→ `python-pptx` → `lxml`, a native
  DLL) at module import time, so an environment where that DLL cannot load
  (observed: Windows Application Control blocking a freshly-installed
  `lxml`) crashed *every* command — `mcp-serve` included. The import now
  happens inside the `present` command, the only place that needs it.

### Changed

- **`memory_write` no longer blocks on the network.** The MCP tools
  `memory_write` and `memory_import` used to run the full
  commit → pull --rebase → push sequence synchronously inside the tool
  call, so every write paid two network round trips while an agent (and a
  human) waited — long enough on a slow link that users interrupted it.
  The commit stays synchronous (it is what makes the write durable, and a
  durability failure is still reported immediately); the pull+push now
  runs on a per-store background worker (`redthread.sync.background`),
  and the tool returns at local-disk speed with `sync.status: "pushing"`.
  - At most one push per store is in flight; commits that land mid-push
    set a rerun flag on the same worker, so bursts of writes coalesce and
    nothing committed after a push started is left behind.
  - A failed background push is not swallowed: the next `memory_write` on
    the store attaches it under `sync.previous` and calls it out in
    `_next`, and the new `sync_status` MCP tool reports in-flight state,
    the last push outcome, and the count of unpublished commits on demand.
  - Process exit drains in-flight pushes for up to
    `BACKGROUND_SYNC_DRAIN_SECONDS` (30s); a push cut off by a hard kill
    costs nothing but latency, since the commit is local and any later
    sync republishes it.
  - Stores without a remote keep the old fully-synchronous (and fully
    local) `committed` report; the `redthread` CLI and the auto-commit
    daemon are unchanged.

## [0.10] - 2026-08-17

### Fixed

- **Git operations can no longer hang waiting for a human.** Every git
  invocation in the package funnels through `store.gitio._run`, which ran
  `subprocess.run` with no timeout, with stdout and stderr on pipes, and
  with the parent's stdin inherited. When git decided to ask for
  credentials it blocked forever on a prompt nobody could see — a single
  `memory_write` blocked a session for ~30 minutes with no output and no
  error, even though the commit had already been made and pushed. `_run`
  now:
  - redirects stdin to `DEVNULL`;
  - sets `GIT_TERMINAL_PROMPT=0` and `GCM_INTERACTIVE=never` over a copy of
    the environment, so a GUI credential helper cannot open a dialog that
    sits unnoticed behind another window;
  - carries a `GIT_TIMEOUT_SECONDS = 60` budget (`clone` is the documented
    exception, below);
  - converts `subprocess.TimeoutExpired` into `GitError` *regardless of the
    `check` argument*, since `push` and `pull_rebase` pass `check=False`
    and would otherwise swallow the stall silently.

  This is what makes `sync_report`'s existing design hold: a stalled push is
  now reported as `{"status": "failed"}` with the entry safely committed on
  disk, instead of never returning. It also stops `sync`'s 5-attempt retry
  loop from multiplying one stall across ten blocking network calls.

  Trade-off: first-time authentication no longer prompts. A machine with no
  stored credentials must run `git push` once by hand to establish them —
  the right trade for a tool that runs headless inside an MCP server.

- **A timed-out git call now kills its transport helper too.** Terminating
  the `git` process alone left `git-remote-https` — a child, not the process
  we hold a handle to — running with the connection and its file handles
  into the repo still open. `_run` tears down the whole process tree
  (`taskkill /T` on Windows, `killpg` on POSIX, where git is now started in
  its own process group).

- **`clone` no longer has a wall-clock timeout, and reports progress
  instead.** A 600s cap punished the honest case — a large store is
  legitimately slow to clone — while silence made a slow clone
  indistinguishable from a hang. Clone now runs unbounded in elapsed time
  and reports every `CLONE_PROGRESS_INTERVAL_SECONDS` (5s), passing either
  git's own newest progress line or a bare "still running" plus elapsed
  time. What bounds it instead is git's own throughput floor: the clone runs
  under `http.lowSpeedLimit`/`http.lowSpeedTime`, so a transfer that has
  effectively stopped still aborts rather than hanging forever. `clone`,
  `resume`, and `hostconfig.attach` take an `on_progress` callback; the CLI
  prints it to stderr, keeping machine-readable stdout clean.

- **A failed clone cleans up after itself and says what to do next.** Git
  creates the destination and starts filling it immediately, so a clone that
  died partway left a directory that was neither absent nor usable: the
  obvious retry hit "destination path already exists and is not an empty
  directory", and `hostconfig.attach` — which probes for the path — mistook
  the wreckage for a real store. The partial directory is now removed (never
  a directory that already existed), and the `GitError` names the manual
  `git clone` command, since the usual cause is a credential prompt this
  module deliberately refuses to show.

### Added

- **`redthread mcp` checks PyPI for a newer release.** The MCP server is
  long-lived and launched by an agent client, so its user never sees a
  release note — which is how a machine ends up two versions behind without
  anyone noticing. When a newer version is published, the notice arrives
  both on the server's stderr at startup and as an `update_available` field
  on `context_bootstrap`, the latter being what actually reaches the user
  via the agent. It names the upgrade command
  (`uv pip install --upgrade redthread`, `pip install --upgrade redthread`,
  or `uv tool install --reinstall redthread`).

  Best-effort by construction: a 3s timeout, throttled to once a day, and
  every failure path — no network, PyPI down, malformed response, corrupt
  cache, unparseable version — resolves to no message rather than an error.
  Versions compare numerically, so `0.9.0` correctly reads as older than
  `0.10.0`. Set `REDTHREAD_NO_UPDATE_CHECK=1` to disable it entirely; the
  test suite does, so no test reaches the network.

### Changed

- **Every tunable default now lives in `redthread.constants`.** Timeouts,
  retry budgets, poll intervals, batch sizes, well-known filenames, and the
  domain vocabularies (`RUN_STATUSES`, `ENTRY_TYPES`, `ARTIFACT_BACKENDS`,
  `TEXT_SUFFIXES`) were literals scattered across a dozen modules, so
  changing one meant knowing which file it happened to live in. Modules now
  import from `constants`; a few re-export under their existing names, so
  `gitio.DEFAULT_TIMEOUT_SECONDS` and `hostconfig.MARKER_FILENAME` keep
  working.

## [0.9] - 2026-08-06

### Added

- **Wrong-store detection.** `context_bootstrap` now checks the store it is
  serving against the workspace it was launched for and reports the result
  as `store.binding`: `ok`, `unverified` (nothing ties the store to this
  workspace), or `mismatch` (this repo's `.redthread.yaml` names a
  different store). Anything but `ok` adds a `warning` field and replaces
  `_next` with a stop instruction. MCP clients that register a server once
  and reuse that registration for every workspace (Cursor, Windsurf, VS
  Code) otherwise serve the same store to every project an agent opens —
  and nothing in a store's contents reveals that it belongs to a different
  project, so an agent reads a real pipeline and a populated memory index
  and files this project's work into another project's history.
  - `redthread.hostconfig.check_binding(host_repo, store_path)` exposes the
    same check as a pure function.
  - `memory_write` returns the `project_id` it actually wrote to, so a
    session that skipped `context_bootstrap` still has a signal.
  - The MCP server instructions and the `context_bootstrap`/`memory_write`
    tool descriptions tell the agent to check `store.binding` before
    writing anything.
  - `agents_md_bootstrap` pins the expected `project_id` into the
    `AGENTS.md`/`CLAUDE.md` policy it writes. That file travels with the
    repo, so the check still works when the MCP server is registered
    globally and points somewhere else entirely.
- `redthread --version` (`-V`) prints the installed version.

## [0.8] - 2026-08-02

### Added

- **Port existing memory into a store.** New `memory_import` MCP tool and
  `redthread memory import <path>` command: point it at a file or a
  directory and each text file becomes one memory entry, keyed by its path
  under the source with the extension dropped, so nesting like
  `decisions/db.md` survives as `decisions/db`. Most projects meet
  Redthread with memory already written somewhere else — a harness's own
  memory directory (`~/.claude/projects/**/memory/`), a notes folder,
  another store's `memory/` tree — and asking people to re-type it by hand
  is how it stays where it is.
  - Entries are copied verbatim, so frontmatter the source already had
    (`description`, `tags`) keeps working in `memory_list` and
    `memory_search` with no conversion step.
  - It is a copy, never a move: source files are left untouched.
  - Existing keys are skipped rather than clobbered unless
    `overwrite=True` (`--overwrite`), and a key whose content already
    matches is skipped either way — re-running an import is cheap and
    non-destructive.
  - Unreadable or non-UTF-8 files are reported per-file in `failed`
    instead of aborting the batch, and the whole import commits and pushes
    in one commit rather than one per entry.
  - `--namespace` (default `imported`), `--tags`, `--recursive/--no-recursive`,
    and `--no-push` are available on both the tool and the CLI.
- `redthread.memory_port` — `discover` and `key_for` as pure path-walking
  and key-derivation functions, independent of any store. Hidden files and
  directories are skipped (a `.git` inside a notes folder is not memory),
  and a segment that reduces to nothing is dropped rather than emitted as a
  traversal.

## [0.7] - 2026-07-30

### Changed

- **Writing memory now publishes it.** `memory_write` (MCP tool and
  `redthread memory write`) commits and pushes the store by default,
  instead of leaving the entry uncommitted and telling the caller to run
  `redthread sync` — an agent that has to remember a second call sometimes
  won't, and unpushed memory is invisible to the next machine. The tool
  result gains a `sync` field (`pushed`, `committed`, `no_changes`, or
  `failed` with a `detail`); a failed push is reported there rather than
  raised, since the entry is already on disk. Pass `push=False`
  (`--no-push` on the CLI) to batch several writes and sync once.
- **`redthread init --worktree-repo` now finishes the setup.** It `git
  init`s the host repo if it isn't one yet, adds the store directory to the
  host repo's `.gitignore`, and commits `.redthread.yaml` to the branch
  you're on — the three manual steps the docs used to list after `init`. A
  brand-new project directory becomes a Redthread host in one command, and
  the marker is committed, which is the only state in which it can do its
  job of telling the *next* clone where the store is. The commit is a
  pathspec commit touching those two files only, so anything else you had
  staged is left alone; pass `--no-commit-marker` to opt out. A commit that
  fails (no git identity, say) is a warning, not a failed init.
- `agents_md_bootstrap`, the MCP server instructions, and
  `context_bootstrap`'s `_next` now say memory is pushed on write, so
  agents stop being told to sync separately.

### Added

- `gitio.sync_report` — `sync` as a reportable status dict rather than an
  exception, for callers whose own write already succeeded.
- `gitio.is_repo`, `gitio.ensure_repo`, `gitio.commit_paths`, and
  `hostconfig.ensure_ignored`/`hostconfig.publish_marker`.
- `LocalStore.marker_status`, recording what `init`/`init_worktree` did
  with the host repo's marker commit.

## [0.6] - 2026-07-30

### Added

- `context_bootstrap` MCP tool (and `redthread bootstrap` on the CLI) — one
  call returning the project's phase pipeline, recent runs with status,
  published handoffs, and the full memory index, plus a `_next` field
  saying what to do with it. Replaces the `run_list` → `memory_list` →
  `handoff_get` chain a cold agent had to guess its way through, and is now
  the documented first call of every session.
- Self-describing memory: `memory_write` takes `description` and `tags`,
  stored as YAML frontmatter (`redthread.memory_doc`), and `memory_list`
  returns a description per entry instead of bare keys — entries written
  without one fall back to their first meaningful line. New `memory_search`
  tool and `redthread memory search` command cover keys, descriptions,
  tags, and bodies, reporting the line that matched.
- Read-only MCP **resources** mirroring the read tools, for clients that
  can attach context without a tool round-trip: `redthread://project`,
  `redthread://memory`, `redthread://bootstrap`, and templated
  `redthread://memory/{namespace}/{key}`,
  `redthread://handoff/{run_id}/{phase}`,
  `redthread://summary/{run_id}/{phase}`.
- `LocalStore.current_run_id`, `memory_namespaces`, `memory_index`, and
  `memory_search`.

### Changed

- **Breaking (MCP tool surface):** run-scoped tools now take `run_id` last
  and optional. Omitted, it resolves to the store's newest `active` run,
  and the resolved id is echoed in the response — so an agent can't
  silently write to the wrong run. Pass it explicitly when several runs are
  in flight. Tools returning bare scalars now return objects to carry that
  id: `context_log` → `{entry_id, run_id, phase, type}`, `context_read` →
  `{run_id, count, entries}`, `summary_get` → `{run_id, phase, markdown}`,
  `summary_update` → `{run_id, phase, bytes}`.
- **Breaking (MCP tool surface):** `memory_list` returns
  `[{namespace, key, description, tags, size_bytes}]` instead of `[key]`,
  and its `namespace` argument is optional (spans every namespace when
  omitted). `memory_write` returns a result object rather than nothing.
  `LocalStore.memory_list` still returns bare keys; the descriptive form is
  `LocalStore.memory_index`.
- Store errors now name the call that fixes them — a missing store points
  at `store_init`, an unknown run at `run_list`, a phase outside the
  pipeline at `redthread project add-phase`, a missing handoff at
  `summary_get`/`context_read`, and an unknown artifact lists the ids that
  do exist.
- Server `instructions` and the `agents_md_bootstrap` policy now lead with
  `context_bootstrap` and note that subagents don't inherit the main
  agent's instructions, so they need to call it themselves.
- Docs site: Google Analytics, consent-gated so the tag only loads once a
  visitor accepts.

### Fixed

- Pin `mcp>=1.28.1,<2`. The MCP SDK's 2.0 release (implementing spec
  revision `2026-07-28`) removes `mcp.server.fastmcp`, which this server is
  built on, so an unbounded range broke every fresh dependency resolve —
  CI, and `uvx redthread` for anyone installing from PyPI. Verified against
  1.29.0, the newest release the pin allows. Migrating to the 2.0 SDK is
  tracked separately.
- MCP server tests no longer fall back to `Path.cwd()` for `host_repo`,
  which made them attach to the developer's own `.redthread.yaml` store
  instead of the temporary one under test.

## [0.5] - 2026-07-23

### Added

- `.redthread.yaml` — a small, git-committed marker in the host (code)
  repo recording how a project's store attaches (worktree branch, or repo
  URL), so a fresh clone can find it without a human remembering
  `--worktree-repo`/`--branch`/`--remote` flags. Written automatically by
  `redthread init --worktree-repo` (and by plain `redthread init
  --host-repo PATH`).
- `redthread attach [--store PATH] [--host-repo PATH] [--allow-clone]` —
  makes a store exist per its marker: attaches an existing or fresh
  worktree branch, clones a repo-mode store (with `--allow-clone`), or
  syncs a repo-mode marker's `url` from the store's actual remote once
  one has been added.
- `redthread mcp-serve` now reads `.redthread.yaml` (via `--host-repo`,
  defaulting to its working directory) and attaches the store
  automatically the first time a tool needs it — including `store_init`,
  which now returns the existing manifest instead of erroring if another
  machine already populated the store. Worktree mode attaches freely;
  repo mode requires `--allow-clone`, since auto-cloning a URL read from a
  committed file is a real trust boundary. Net effect: a second machine's
  setup is "clone the code repo, register the same MCP command" — no
  flags to remember, no manual `git clone` of the store.
- `redthread.hostconfig` module: `HostConfig`/`StoreRef` models and
  `read_host_config`/`write_host_config`/`attach` — the implementation
  behind all of the above, directly unit-tested.

## [0.4] - 2026-07-23

### Added

- `redthread project add-phase <phase>` (and `LocalStore.add_phase`) —
  extend a project's declared phase pipeline after `init`. By default
  backfills the new phase as `pending` into every run that isn't already
  `done`/`failed`; completed runs keep their original phase-status
  snapshot untouched. `--no-backfill` limits the change to future runs.
- `agents_md_bootstrap` MCP tool (15th tool on the server) — writes a
  short Redthread usage policy into the current project's `AGENTS.md`
  (or `CLAUDE.md`, whichever already exists) so agents use this store as
  memory automatically in future sessions, without being told each time.
  Idempotent — a no-op once the instructions are present — and documented
  as the first tool an agent should call on a new project.
- macOS added to the CI test matrix, alongside Windows and Ubuntu.

## [0.3] - 2026-07-16

### Added

- First PyPI release: `pip install redthread` (or `uv tool install
  redthread`); the MCP server runs checkout-free via `uvx redthread
  mcp-serve`.
- Documented how to register the MCP server with Claude Code (`claude mcp
  add`, scopes, `.mcp.json`, `/mcp` verification) in the usage guide.
- Documented MCP setup for other clients: Cursor, Windsurf, Claude
  Desktop, VS Code (GitHub Copilot), Codex CLI, Gemini CLI, and the
  Claude Agent SDK, including the config-format deviations (VS Code
  `servers` key, Codex TOML).

### Changed

- Added a release workflow that builds and publishes to PyPI when a
  `v*` tag is pushed.
- Synced `redthread.__version__` (previously stale at 0.1.0) with the
  package version.

## [0.2] - 2026-07-17

### Fixed

- Deploy docs via the native GitHub Actions Pages flow
  (`actions/upload-pages-artifact` + `actions/deploy-pages`) instead of
  `mkdocs gh-deploy` pushing to a `gh-pages` branch, which GitHub Pages
  ignores when the repository's Pages source is set to "GitHub Actions"
  rather than "Deploy from a branch".

## [0.1] - 2026-07-16

Add Redthread: portable, git-backed memory for multi-phase agentic workflows.

Redthread treats cross-phase context (train/eval, build/test, or any
declared pipeline) as an append-only, content-addressed memory whose
source of truth is a git remote — so context never depends on a hostname or
folder path. Any node can clone the store and continue a run; each phase
publishes a curated handoff to the next.

Core capabilities:

- Store core: versioned pydantic schemas, a LocalStore API, and a typer
  CLI (init/run/log/read/artifact/summary/handoff). Phase names are
  project-declared data, never a code enum.
- Portable sync: a git-remote hub with pull-rebase-retry, a
  content-addressed blob backend, an auto-commit daemon, and `redthread
  resume` for picking a run up on a new machine after the old one dies —
  proven across two clones with a shared blob fetched by content hash,
  never from the dead node's disk.
- Phase adapters: a generic PhaseAdapter lifecycle (batched metric
  logging, artifacts, summaries, handoffs) with two example pipelines (ML
  train/eval, app build/test) proving the core carries zero domain
  vocabulary — enforced by a static analysis guard test.
- Present layer: renders a markdown report, a slide deck, and a docs-site
  tree from a run's handoffs alone, never raw entries.
- Agent memory over MCP: a stdio MCP server exposing the store as
  portable agent memory, so a coding agent's memory is git-backed and
  visible on every machine that clones the store.
- Worktree mode: a store can live as an orphan-branch git worktree of an
  existing repo instead of needing its own, without ever touching that
  repo's checked-out branch.

125 tests, ruff-clean, docs published via MkDocs Material with a GitHub
Pages deploy workflow.
