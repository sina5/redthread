"""Redthread CLI: init, run, log, artifact, summary, handoff, backend, resume, sync."""

import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from redthread import __version__, constants, hostconfig
from redthread.mcp import tools as mcp_tools
from redthread.mcp.server import main as run_mcp_server
from redthread.models import Handoff
from redthread.paths import PathsMap
from redthread.resume import resume as resume_run
from redthread.resume import resume_worktree as resume_worktree_run
from redthread.store import LocalStore, StoreError, gitio
from redthread.sync import run_daemon

# Store content (memory notes, handoffs, summaries) is UTF-8 and often has
# non-ASCII text; the default console stdout encoding on Windows is not
# UTF-8, so printing it there would otherwise mangle or replace characters.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

app = typer.Typer(no_args_is_help=True, add_completion=False)

StoreOpt = Annotated[Path, typer.Option("--store", help="Path to the Redthread store")]


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show the installed Redthread version and exit",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Portable, git-backed memory for AI agents and multi-phase workflows."""


def _progress(message: str) -> None:
    """Print a long-running operation's heartbeat to stderr.

    stderr, not stdout: several commands have machine-readable stdout (an id,
    a JSON document) that a caller may be piping, and progress chatter has no
    business in it.
    """
    typer.secho(message, fg=typer.colors.BRIGHT_BLACK, err=True)


def _open(store: Path) -> LocalStore:
    try:
        return LocalStore(store)
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e


def _fail(e: Exception) -> None:
    typer.secho(str(e), fg=typer.colors.RED, err=True)
    raise typer.Exit(1) from e


@app.command()
def init(
    project_id: str,
    phases: Annotated[
        str, typer.Option(help="Comma-separated phase pipeline")
    ] = "build,test,present",
    store: StoreOpt = Path("./redthread-store"),
    name: str | None = None,
    worktree_repo: Annotated[
        Path | None,
        typer.Option(
            help="Create the store as an orphan-branch worktree of this repo "
            "instead of its own repo — the repo's checked-out branch is never touched"
        ),
    ] = None,
    branch: Annotated[
        str, typer.Option(help="Orphan branch name, used only with --worktree-repo")
    ] = "redthread-store",
    host_repo: Annotated[
        Path | None,
        typer.Option(
            help="Repo-mode only (ignored with --worktree-repo, which always records its "
            "own host repo): also write .redthread.yaml here, so `redthread attach` or "
            "an MCP server launched from this repo can find the store later"
        ),
    ] = None,
    commit_marker: Annotated[
        bool,
        typer.Option(
            help="Gitignore the store directory and commit .redthread.yaml to the host "
            "repo's current branch, so a future clone can find the store"
        ),
    ] = True,
    publish: Annotated[
        bool | None,
        typer.Option(
            "--publish/--no-publish",
            help="Whether memory may be pushed to the store's remote (default: yes). "
            "A --worktree-repo store pushes to the host repo's own remote, so pass "
            "--no-publish if memory must not go where the project's code goes",
        ),
    ] = None,
) -> None:
    """Create a new Redthread store with a declared phase pipeline.

    With --worktree-repo, the host repo is `git init`-ed if it isn't a repo
    yet — so a project you started a minute ago can host memory without any
    git setup of its own.

    The store's scaffolding is committed as it is created, so its branch is
    a real ref from the start rather than an unborn one whose contents are
    untracked.
    """
    phase_list = [p.strip() for p in phases.split(",") if p.strip()]
    try:
        if worktree_repo:
            created = LocalStore.init_worktree(
                worktree_repo,
                store,
                branch,
                project_id=project_id,
                phases=phase_list,
                name=name,
                publish_marker=commit_marker,
                publish=publish,
            )
        else:
            created = LocalStore.init(
                store,
                project_id=project_id,
                phases=phase_list,
                name=name,
                host_repo=host_repo,
                publish_marker=commit_marker,
                publish=publish,
            )
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    typer.echo(f"initialized store at {store} (phases: {', '.join(phase_list)})")
    _report_init_commit(created.init_commit)
    _report_marker(created.marker_status)
    policy = created.publish_policy()
    typer.echo(f"publishes: {'yes' if policy.allowed else 'no'} — {policy.reason}")


def _report_init_commit(status: dict[str, str] | None) -> None:
    """Say whether the store's first commit landed. A failure here (usually
    no git identity on this machine) leaves the branch unborn and everything
    untracked, which is exactly the state that is hard to diagnose later."""
    if status is None:
        return
    if status["status"] == "failed":
        typer.secho(
            f"the store's initial commit failed: {status.get('detail')}\nthe store works, "
            "but nothing in it is tracked yet — fix the cause and run `redthread sync`",
            fg=typer.colors.YELLOW,
            err=True,
        )
    else:
        typer.echo("committed the store's scaffolding")


def _report_marker(status: dict[str, object] | None) -> None:
    """Say what happened to the host repo's marker commit. A failure here is
    a warning, not an exit code: the store itself is already usable."""
    if status is None:
        return
    if status.get("detail"):
        typer.secho(
            f"store created, but committing {hostconfig.MARKER_FILENAME} to the host repo "
            f"failed: {status['detail']}\ncommit it yourself so other clones can find the "
            "store",
            fg=typer.colors.YELLOW,
            err=True,
        )
        return
    if status.get("committed"):
        ignored = " (and gitignored the store directory)" if status.get("ignored") else ""
        typer.echo(f"committed {hostconfig.MARKER_FILENAME} to the host repo{ignored}")


project_app = typer.Typer(no_args_is_help=True, help="Manage a project's declared pipeline")
app.add_typer(project_app, name="project")


@project_app.command("add-phase")
def project_add_phase(
    phase: str,
    store: StoreOpt = Path("./redthread-store"),
    backfill: Annotated[
        bool,
        typer.Option(help="Add the phase as 'pending' to runs that aren't done/failed yet"),
    ] = True,
) -> None:
    """Add a new phase to the project's pipeline, e.g. as requirements grow."""
    s = _open(store)
    try:
        manifest = s.add_phase(phase, backfill_open_runs=backfill)
    except StoreError as e:
        _fail(e)
    typer.echo(f"phases: {', '.join(manifest.phases)}")


run_app = typer.Typer(no_args_is_help=True, help="Manage runs")
app.add_typer(run_app, name="run")


@run_app.command("start")
def run_start(store: StoreOpt = Path("./redthread-store")) -> None:
    record = _open(store).start_run()
    typer.echo(record.run_id)


@run_app.command("list")
def run_list(store: StoreOpt = Path("./redthread-store")) -> None:
    for run_id in _open(store).list_runs():
        typer.echo(run_id)


@app.command()
def log(
    run_id: str,
    phase: str,
    type: str,
    payload: Annotated[str, typer.Argument(help="JSON object")] = "{}",
    tags: Annotated[str, typer.Option(help="Comma-separated tags")] = "",
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Append a context entry."""
    s = _open(store)
    try:
        parsed_payload = json.loads(payload)
    except json.JSONDecodeError as e:
        typer.secho(f"payload is not valid JSON: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    try:
        entry = s.log(run_id, phase, type, payload=parsed_payload, tags=tag_list)
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    typer.echo(entry.entry_id)


@app.command()
def read(
    run_id: str,
    phase: Annotated[str | None, typer.Option(help="Filter to one phase")] = None,
    type: Annotated[str | None, typer.Option(help="Filter to one entry type")] = None,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Read context entries for a run, newest-safe (creation order)."""
    s = _open(store)
    try:
        entries = s.read_entries(run_id, phase=phase, type=type)
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    for entry in entries:
        typer.echo(entry.model_dump_json())


artifact_app = typer.Typer(no_args_is_help=True, help="Manage artifacts")
app.add_typer(artifact_app, name="artifact")


@artifact_app.command("add")
def artifact_add(
    run_id: str,
    phase: str,
    source: Path,
    kind: str,
    artifact_id: Annotated[str | None, typer.Option()] = None,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    s = _open(store)
    try:
        artifact = s.add_artifact(run_id, phase, source, kind, artifact_id=artifact_id)
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    typer.echo(artifact.artifact_id)


@artifact_app.command("add-blob")
def artifact_add_blob(
    run_id: str,
    phase: str,
    source: Path,
    kind: str,
    backend: Annotated[str, typer.Option(help="Logical backend name (see `redthread backend`)")],
    artifact_id: Annotated[str | None, typer.Option()] = None,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Register a large artifact via a content-addressed blob backend."""
    s = _open(store)
    try:
        blob_backend = PathsMap().open_backend(backend)
        artifact = s.add_blob_artifact(
            run_id, phase, source, kind, backend, blob_backend, artifact_id=artifact_id
        )
    except (StoreError, KeyError) as e:
        _fail(e)
    typer.echo(artifact.artifact_id)


@artifact_app.command("get")
def artifact_get(
    run_id: str,
    artifact_id: str,
    dest: Annotated[Path | None, typer.Option(help="Where to copy blob-backed artifacts")] = None,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Resolve any artifact (inline or blob-backed) to a local, verified path."""
    s = _open(store)
    try:
        index = s.get_artifact_index(run_id)
        pointer = index.artifacts.get(artifact_id)
        backends = {}
        if pointer and pointer.backend != "inline":
            name = pointer.uri.split("://", 1)[1].split("/", 1)[0]
            backends[name] = PathsMap().open_backend(name)
        _, path = s.resolve_artifact(run_id, artifact_id, backends=backends, dest=dest)
    except (StoreError, KeyError) as e:
        _fail(e)
    typer.echo(str(path))


summary_app = typer.Typer(no_args_is_help=True, help="Manage rolling phase summaries")
app.add_typer(summary_app, name="summary")


@summary_app.command("set")
def summary_set(
    run_id: str,
    phase: str,
    file: Annotated[Path, typer.Argument(help="Markdown file to use as the summary")],
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    s = _open(store)
    try:
        s.set_summary(run_id, phase, file.read_text(encoding="utf-8-sig"))
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e


@summary_app.command("get")
def summary_get(run_id: str, phase: str, store: StoreOpt = Path("./redthread-store")) -> None:
    text = _open(store).get_summary(run_id, phase)
    if text is None:
        raise typer.Exit(1)
    typer.echo(text)


handoff_app = typer.Typer(no_args_is_help=True, help="Publish/read curated phase handoffs")
app.add_typer(handoff_app, name="handoff")


@handoff_app.command("publish")
def handoff_publish(
    run_id: str,
    phase: str,
    file: Annotated[Path, typer.Argument(help="JSON file matching the Handoff schema")],
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    s = _open(store)
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        data.setdefault("run_id", run_id)
        data.setdefault("from_phase", phase)
        handoff = Handoff.model_validate(data)
        s.publish_handoff(handoff)
    except (json.JSONDecodeError, StoreError, ValueError) as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e


@handoff_app.command("get")
def handoff_get(run_id: str, phase: str, store: StoreOpt = Path("./redthread-store")) -> None:
    s = _open(store)
    try:
        handoff = s.get_handoff(run_id, phase)
    except StoreError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e
    typer.echo(handoff.model_dump_json(indent=2))


backend_app = typer.Typer(no_args_is_help=True, help="Configure per-machine blob backend paths")
app.add_typer(backend_app, name="backend")


@backend_app.command("set")
def backend_set(name: str, path: Path) -> None:
    """Map a logical backend name to a local/mounted directory on this machine."""
    PathsMap().set(name, path)
    typer.echo(f"backend {name!r} -> {path}")


@backend_app.command("list")
def backend_list() -> None:
    for name, path in PathsMap().list().items():
        typer.echo(f"{name}\t{path}")


memory_app = typer.Typer(no_args_is_help=True, help="Read/write portable long-term agent memory")
app.add_typer(memory_app, name="memory")


@memory_app.command("write")
def memory_write(
    namespace: str,
    key: str,
    file: Annotated[Path, typer.Argument(help="File whose content becomes the memory entry")],
    description: Annotated[
        str | None,
        typer.Option(help="One-line summary, stored as frontmatter and shown by `memory list`"),
    ] = None,
    tags: Annotated[str, typer.Option(help="Comma-separated tags")] = "",
    push: Annotated[
        bool,
        typer.Option(
            help="Publish to the store's remote after writing (a local commit happens either way)"
        ),
    ] = True,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Write a memory entry, commit it, and unless --no-push publish it."""
    s = _open(store)
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    try:
        s.memory_write(
            namespace,
            key,
            file.read_text(encoding="utf-8-sig"),
            description=description,
            tags=tag_list,
        )
    except (StoreError, ValueError) as e:
        _fail(e)
    # The entry is already on disk, so a git failure is a reportable warning,
    # not a reason to exit nonzero as if the write itself had failed.
    _report_write(s, f"redthread: memory {namespace}/{key}", push)


def _report_write(store: LocalStore, message: str, push: bool) -> None:
    """Commit the store, push if asked and allowed, and say what happened.

    Silence is what let an unpushed — worse, uncommitted — write survive a
    whole session unnoticed: "written, committed, pushed" and "written and
    nothing else" looked identical from the terminal. One line, every time.
    """
    root = store.layout.root
    policy = store.publish_policy()
    if not push or not policy.allowed:
        report = gitio.commit_report(root, message)
        why = "push skipped" if not push else f"not published: {policy.reason}"
    else:
        report = gitio.sync_report(root, message, budget=constants.CLI_PUSH_BUDGET_SECONDS)
        # Where it went, not just that it went: a store can inherit a remote
        # nobody picked for memory (see PublishPolicy).
        why = report.get("detail") or (
            f"remote: {report['remote']}" if report.get("remote") else ""
        )
    if report["status"] == "failed":
        typer.secho(
            f"written, but git failed: {report.get('detail')}", fg=typer.colors.YELLOW, err=True
        )
        return
    suffix = f" — {why}" if why else ""
    typer.echo(f"written ({report['status']}){suffix}")


@memory_app.command("import")
def memory_import(
    source: Annotated[Path, typer.Argument(help="File or directory of memory files to port in")],
    namespace: Annotated[str, typer.Option(help="Namespace to import into")] = "imported",
    recursive: Annotated[bool, typer.Option(help="Descend into subdirectories")] = True,
    overwrite: Annotated[bool, typer.Option(help="Replace existing keys that differ")] = False,
    tags: Annotated[str, typer.Option(help="Comma-separated tags for every imported entry")] = "",
    push: Annotated[
        bool,
        typer.Option(
            help="Publish to the store's remote after importing (a local commit happens either way)"
        ),
    ] = True,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Port existing memory files into this store, one entry per file.

    Copies, never moves. Existing keys are skipped unless --overwrite, and
    identical content is skipped either way, so re-running is safe."""
    s = _open(store)
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    try:
        report = mcp_tools.memory_import(
            s,
            source,
            namespace=namespace,
            recursive=recursive,
            overwrite=overwrite,
            tags=tag_list,
            push=push,
        )
    except StoreError as e:
        _fail(e)
    for key in report["imported"]:
        typer.echo(f"imported\t{namespace}/{key}")
    for item in report["skipped"]:
        typer.echo(f"skipped ({item['reason']})\t{namespace}/{item['key']}")
    for item in report["failed"]:
        typer.secho(f"failed\t{item['path']}: {item['error']}", fg=typer.colors.YELLOW, err=True)
    counts = report["counts"]
    typer.echo(
        f"{counts['imported']} imported, {counts['skipped']} skipped, {counts['failed']} failed"
    )
    sync_report = report["sync"]
    if sync_report["status"] == "failed":
        typer.secho(f"git failed: {sync_report.get('detail')}", fg=typer.colors.YELLOW, err=True)
    else:
        detail = sync_report.get("detail")
        typer.echo(f"store {sync_report['status']}{f' — {detail}' if detail else ''}")


@memory_app.command("read")
def memory_read(namespace: str, key: str, store: StoreOpt = Path("./redthread-store")) -> None:
    s = _open(store)
    try:
        content = s.memory_read(namespace, key)
    except ValueError as e:
        _fail(e)
    if content is None:
        raise typer.Exit(1)
    typer.echo(content)


@memory_app.command("list")
def memory_list(
    namespace: Annotated[str | None, typer.Argument(help="Omit to span every namespace")] = None,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """List memory entries with their one-line descriptions.

    An entry marked `*` is uncommitted — it exists only as a file in the
    working tree, so it is not durable and cannot sync anywhere.
    """
    s = _open(store)
    try:
        index = s.memory_index(namespace)
    except ValueError as e:
        _fail(e)
    uncommitted = s.uncommitted_memory_keys()
    for item in index:
        entry = f"{item['namespace']}/{item['key']}"
        mark = "*" if entry in uncommitted else " "
        typer.echo(f"{mark} {entry}\t{item['description'] or ''}")
    if uncommitted:
        typer.secho(
            f"* {len(uncommitted)} entr{'y is' if len(uncommitted) == 1 else 'ies are'} "
            "uncommitted — run `redthread sync --store <store>` to make them durable",
            fg=typer.colors.YELLOW,
            err=True,
        )


@memory_app.command("search")
def memory_search(
    query: str,
    namespace: Annotated[str | None, typer.Option(help="Limit to one namespace")] = None,
    limit: Annotated[int, typer.Option(help="Maximum hits to return")] = 20,
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Search memory keys, descriptions, tags, and bodies for a substring."""
    s = _open(store)
    try:
        hits = s.memory_search(query, namespace=namespace, limit=limit)
    except ValueError as e:
        _fail(e)
    for hit in hits:
        typer.echo(f"{hit['namespace']}/{hit['key']}\t{hit['match'] or hit['description'] or ''}")


@app.command()
def bootstrap(store: StoreOpt = Path("./redthread-store")) -> None:
    """Print the same orientation payload the MCP `context_bootstrap` tool
    returns: pipeline, recent runs, handoffs, and the memory index."""
    s = _open(store)
    try:
        payload = mcp_tools.context_bootstrap(s)
    except StoreError as e:
        _fail(e)
    typer.echo(json.dumps(payload, indent=2))


@app.command()
def resume(
    run_id: str,
    store: StoreOpt = Path("./redthread-store"),
    remote: Annotated[
        str | None, typer.Option(help="Clone from this URL if store is missing")
    ] = None,
    worktree_repo: Annotated[
        Path | None,
        typer.Option(help="Attach as an orphan-branch worktree of this (already-cloned) repo"),
    ] = None,
    branch: Annotated[
        str, typer.Option(help="Orphan branch name, used only with --worktree-repo")
    ] = "redthread-store",
) -> None:
    """Pick up a run on this machine: clone if needed, extend node lineage."""
    try:
        if worktree_repo:
            record = resume_worktree_run(worktree_repo, store, branch, run_id)
        else:
            record = resume_run(store, run_id, remote=remote, on_progress=_progress)
    except StoreError as e:
        _fail(e)
    typer.echo(f"resumed {record.run_id} on this node ({len(record.nodes)} node stints total)")


@app.command()
def attach(
    store: StoreOpt = Path("./redthread-store"),
    host_repo: Annotated[
        Path, typer.Option(help="Repo holding .redthread.yaml (defaults to the current directory)")
    ] = Path("."),
    allow_clone: Annotated[
        bool,
        typer.Option(help="Repo-mode only: clone the store from the url recorded in the marker"),
    ] = False,
) -> None:
    """Make the store at --store exist, per .redthread.yaml in --host-repo —
    attaching a worktree branch, cloning a store repo (with --allow-clone),
    or syncing the marker's url once a repo-mode store has a remote."""
    try:
        config = hostconfig.attach(host_repo, store, allow_clone=allow_clone, on_progress=_progress)
    except StoreError as e:
        _fail(e)
    typer.echo(f"attached {store} ({config.store.mode} mode)")


@app.command()
def sync(
    store: StoreOpt = Path("./redthread-store"),
    message: str = "redthread sync",
) -> None:
    """One-shot commit, then pull --rebase + push if this store publishes."""
    s = _open(store)
    policy = s.publish_policy()
    try:
        if not policy.allowed:
            report = gitio.commit_report(Path(store), message)
            typer.echo(f"synced ({report['status']}, not published: {policy.reason})")
            return
        pushed = gitio.sync(Path(store), message)
    except StoreError as e:
        _fail(e)
    if pushed and policy.remote_url:
        typer.echo(f"synced (pushed to {policy.remote_url})")
    else:
        typer.echo("synced (pushed)" if pushed else "synced (nothing to push)")


@app.command()
def status(store: StoreOpt = Path("./redthread-store")) -> None:
    """Whether this store's content is actually safe: branch, commits,
    uncommitted entries, remote, and whether memory is published."""
    s = _open(store)
    git_status = gitio.store_status(Path(store))
    policy = s.publish_policy()
    typer.echo(f"store\t{git_status['path']} ({s.manifest.project_id})")
    worktree = " [worktree]" if git_status["worktree"] else ""
    typer.echo(f"branch\t{git_status['branch'] or '(none)'}{worktree}")
    if not git_status["has_commits"]:
        typer.secho(
            "commits\tnone — the branch has no ref yet, so everything here is untracked; "
            "`redthread sync` creates the first commit",
            fg=typer.colors.YELLOW,
        )
    else:
        typer.echo("commits\tyes")
    typer.echo(f"remote\t{policy.remote_url or '(none)'}")
    typer.echo(f"publishes\t{'yes' if policy.allowed else 'no'} — {policy.reason}")
    ahead = git_status["unpushed_commits"]
    typer.echo(f"unpushed\t{'unknown' if ahead is None else ahead} commit(s)")
    uncommitted = s.uncommitted_memory_keys()
    if uncommitted:
        typer.secho(
            f"uncommitted\t{len(uncommitted)} memory entr"
            f"{'y' if len(uncommitted) == 1 else 'ies'}: {', '.join(sorted(uncommitted))}",
            fg=typer.colors.YELLOW,
        )
    elif git_status["dirty"]:
        typer.secho("uncommitted\tchanges outside memory/", fg=typer.colors.YELLOW)
    else:
        typer.echo("uncommitted\tnothing")


@app.command()
def publish(
    store: StoreOpt = Path("./redthread-store"),
    enable: Annotated[
        bool | None,
        typer.Option(
            "--enable/--disable",
            help="Turn publishing on or off for this store; omit to report the current setting",
        ),
    ] = None,
    default: Annotated[
        bool, typer.Option(help="Clear the setting and fall back to this store's default")
    ] = False,
) -> None:
    """Show or set whether memory in this store may be pushed to its remote.

    Every store publishes by default. A worktree store's remote is its host
    repo's own, so `--disable` is how to keep memory off wherever the
    project's code goes.
    """
    s = _open(store)
    if enable is not None or default:
        s.set_publish(None if default else enable)
        report = gitio.commit_report(Path(store), "redthread: publish setting")
        if report["status"] == "failed":
            typer.secho(
                f"setting saved, but committing it failed: {report.get('detail')}",
                fg=typer.colors.YELLOW,
                err=True,
            )
    policy = s.publish_policy()
    typer.echo(f"publishes: {'yes' if policy.allowed else 'no'} — {policy.reason}")


daemon_app = typer.Typer(no_args_is_help=True, help="Run the auto-commit sync daemon")
app.add_typer(daemon_app, name="daemon")


@daemon_app.command("run")
def daemon_run(
    store: StoreOpt = Path("./redthread-store"),
    interval: Annotated[float, typer.Option(help="Seconds between sync cycles")] = 10.0,
    message: str = "redthread auto-commit",
) -> None:
    """Foreground loop: sync the store on a debounce interval until interrupted."""
    run_daemon(Path(store), interval=interval, message=message)


@app.command()
def present(
    run_id: str,
    output_dir: Path,
    phase: str = "present",
    store: StoreOpt = Path("./redthread-store"),
) -> None:
    """Render report.md, deck.pptx, and a docs/ tree from upstream handoffs."""
    # Imported here, not at module top: the deck renderer pulls in pptx/lxml
    # (native DLLs a hardened Windows can refuse to load), and a broken or
    # missing presentation stack must not take down every other command —
    # mcp-serve especially.
    from redthread.adapters.present import run_present

    s = _open(store)
    try:
        handoff = run_present(s, run_id, output_dir, phase=phase)
    except StoreError as e:
        _fail(e)
    typer.echo(handoff.model_dump_json(indent=2))


@app.command("mcp-serve")
def mcp_serve(
    store: Annotated[
        Path | None,
        typer.Option(
            "--store",
            help="Path to the Redthread store to serve. Omit to run in discovery mode, "
            "where each call is served the store named by its own workspace's "
            ".redthread.yaml — use that when one MCP registration is shared by every "
            "project (Grok Build, Windsurf, VS Code)",
        ),
    ] = None,
    host_repo: Annotated[
        Path,
        typer.Option(
            help="Project directory to resolve the store from when a call names no "
            "workspace (defaults to the current directory, which is normally the "
            "project root)"
        ),
    ] = Path("."),
    allow_clone: Annotated[
        bool,
        typer.Option(
            help="Repo-mode only: allow auto-attach to `git clone` the store from the "
            "url recorded in .redthread.yaml if it isn't present locally"
        ),
    ] = False,
) -> None:
    """Run the MCP server (stdio) exposing a store as agent memory."""
    run_mcp_server(
        Path(store) if store else None, host_repo=Path(host_repo), allow_clone=allow_clone
    )


if __name__ == "__main__":
    app()
