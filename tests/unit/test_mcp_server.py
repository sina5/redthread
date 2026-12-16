"""Exercises the server through the real MCP client protocol (not just the
plain tools.py functions), proving the MCPServer wiring itself works.

Every test runs twice: once on the default 2026-07-28 handshake and once on
the legacy 2025-era ``initialize`` handshake, because real clients use both.
"""

import asyncio
import json
import subprocess
from pathlib import Path

import pytest
from mcp.client import Client

from redthread import constants, hostconfig
from redthread.mcp import tools
from redthread.mcp.server import build_server
from redthread.store import LocalStore, gitio

_MODE = "auto"


@pytest.fixture(autouse=True, params=["auto", "legacy"])
def client_mode(request, monkeypatch):
    """Run each test against both protocol eras."""
    monkeypatch.setattr(f"{__name__}._MODE", request.param)
    return request.param


def _client(server, **kwargs) -> Client:
    return Client(server, mode=_MODE, **kwargs)


def _call(store_path: Path, tool: str, host_repo: Path | None = None, **kwargs):
    async def _run():
        # Never let host_repo fall back to Path.cwd(): a developer checkout
        # has its own untracked .redthread.yaml, which would otherwise make
        # these tests attach to that real store instead of the tmp_path one.
        server = build_server(store_path, host_repo=host_repo or store_path.parent)
        async with _client(server) as session:
            return await session.call_tool(tool, kwargs)

    return asyncio.run(_run())


def _host_repo(path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    gitio.configure_identity(path, "Test", "test@example.com")
    (path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=path, check=True)
    return path


def test_all_tools_are_registered(tmp_path):
    async def _run():
        server = build_server(tmp_path / "store", host_repo=tmp_path)
        async with _client(server) as session:
            return await session.list_tools()

    result = asyncio.run(_run())
    names = {t.name for t in result.tools}
    assert names == {
        "context_bootstrap",
        "store_init",
        "run_start",
        "run_list",
        "context_log",
        "context_read",
        "artifact_put",
        "artifact_get",
        "summary_update",
        "summary_get",
        "handoff_publish",
        "handoff_get",
        "memory_write",
        "sync_status",
        "memory_read",
        "memory_list",
        "memory_search",
        "memory_import",
        "agents_md_bootstrap",
    }


def test_static_resources_are_registered(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    async def _run():
        server = build_server(store_path, host_repo=tmp_path)
        async with _client(server) as session:
            return await session.list_resources(), await session.list_resource_templates()

    resources, templates = asyncio.run(_run())
    assert {str(r.uri) for r in resources.resources} == {
        "redthread://project",
        "redthread://memory",
        "redthread://bootstrap",
    }
    assert {t.uri_template for t in templates.resource_templates} == {
        "redthread://memory/{namespace}/{+key}",
        "redthread://handoff/{run_id}/{phase}",
        "redthread://summary/{run_id}/{phase}",
    }


def _read_resource(store_path: Path, uri: str, host_repo: Path):
    async def _run():
        server = build_server(store_path, host_repo=host_repo)
        async with _client(server) as session:
            return await session.read_resource(uri)

    return asyncio.run(_run())


def test_project_and_memory_resources_return_store_content(tmp_path):
    store_path = tmp_path / "store"
    store = LocalStore.init(store_path, project_id="demo", phases=["build"])
    store.memory_write("notes", "uv.md", "Use uv.\n", description="Toolchain choice")

    project = _read_resource(store_path, "redthread://project", tmp_path)
    assert json.loads(project.contents[0].text)["project_id"] == "demo"

    index = _read_resource(store_path, "redthread://memory", tmp_path)
    entries = json.loads(index.contents[0].text)
    assert entries[0]["key"] == "uv.md"
    assert entries[0]["description"] == "Toolchain choice"

    entry = _read_resource(store_path, "redthread://memory/notes/uv.md", tmp_path)
    assert "Use uv." in entry.contents[0].text


def test_handoff_and_summary_resources_return_phase_content(tmp_path):
    store_path = tmp_path / "store"
    store = LocalStore.init(store_path, project_id="demo", phases=["build"])
    run_id = store.start_run().run_id
    store.set_summary(run_id, "build", "# built\n")
    tools.handoff_publish(store, "build", headline="build ok", run_id=run_id)

    handoff = _read_resource(store_path, f"redthread://handoff/{run_id}/build", tmp_path)
    assert json.loads(handoff.contents[0].text)["headline"] == "build ok"

    summary = _read_resource(store_path, f"redthread://summary/{run_id}/build", tmp_path)
    assert summary.contents[0].text == "# built\n"


def test_bootstrap_resource_matches_the_tool_payload(tmp_path):
    store_path = tmp_path / "store"
    store = LocalStore.init(store_path, project_id="demo", phases=["build"])
    store.start_run()

    resource = _read_resource(store_path, "redthread://bootstrap", tmp_path)
    payload = json.loads(resource.contents[0].text)
    assert payload["current_run"] == tools.context_bootstrap(store)["current_run"]
    assert payload["project"]["phases"] == ["build"]


def test_store_init_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    result = _call(store_path, "store_init", project_id="demo", phases=["build", "test"])
    assert not result.is_error
    assert LocalStore(store_path).manifest.project_id == "demo"


def test_run_and_context_roundtrip_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    async def _run():
        server = build_server(store_path, host_repo=tmp_path)
        async with _client(server) as session:
            run_result = await session.call_tool("run_start", {})
            run_id = run_result.structured_content["run_id"]

            log_result = await session.call_tool(
                "context_log",
                {"run_id": run_id, "phase": "build", "type": "note", "payload": {"msg": "hi"}},
            )
            entry_id = log_result.structured_content["entry_id"]

            read_result = await session.call_tool(
                "context_read", {"run_id": run_id, "phase": "build"}
            )
            return entry_id, read_result

    entry_id, read_result = asyncio.run(_run())
    entries = read_result.structured_content["entries"]
    assert entries[0]["entry_id"] == entry_id
    assert entries[0]["payload"] == {"msg": "hi"}


def test_run_id_can_be_omitted_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    async def _run():
        server = build_server(store_path, host_repo=tmp_path)
        async with _client(server) as session:
            run_id = (await session.call_tool("run_start", {})).structured_content["run_id"]
            logged = await session.call_tool("context_log", {"phase": "build", "type": "note"})
            return run_id, logged

    run_id, logged = asyncio.run(_run())
    assert not logged.is_error
    assert logged.structured_content["run_id"] == run_id


def test_context_bootstrap_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    result = _call(store_path, "context_bootstrap")
    assert not result.is_error
    assert result.structured_content["project"]["phases"] == ["build"]
    assert result.structured_content["_next"]


def test_memory_roundtrip_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    write_result = _call(
        store_path, "memory_write", namespace="agent", key="notes.md", content="remember this"
    )
    assert not write_result.is_error

    read_result = _call(store_path, "memory_read", namespace="agent", key="notes.md")
    assert read_result.structured_content["result"] == "remember this"


def test_error_propagates_as_tool_error(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    result = _call(store_path, "context_log", run_id="no-such-run", phase="build", type="note")
    assert result.is_error


def test_agents_md_bootstrap_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])
    project_dir = tmp_path / "project"
    project_dir.mkdir()

    result = _call(store_path, "agents_md_bootstrap", project_dir=str(project_dir))
    assert not result.is_error
    assert result.structured_content["status"] == "created"
    assert (project_dir / "AGENTS.md").exists()


def test_memory_import_through_call_tool(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])
    source = tmp_path / "old-memory"
    source.mkdir()
    (source / "decision.md").write_text("# Chose SQLite\n", encoding="utf-8")

    result = _call(store_path, "memory_import", source=str(source), namespace="ported")
    assert not result.is_error
    assert result.structured_content["imported"] == ["decision"]
    assert tools.memory_read(LocalStore(store_path), "ported", "decision") == "# Chose SQLite\n"


def test_tool_call_auto_attaches_worktree_store_from_marker(tmp_path):
    host = _host_repo(tmp_path / "host")
    hostconfig.write_host_config(
        host,
        hostconfig.HostConfig(
            store=hostconfig.StoreRef(mode="worktree", path="store-wt", branch="redthread-store")
        ),
    )
    store_path = tmp_path / "store-wt"
    assert not store_path.exists()

    result = _call(
        store_path,
        "store_init",
        host_repo=host,
        project_id="demo",
        phases=["build"],
    )
    assert not result.is_error
    assert gitio.current_branch(store_path) == "redthread-store"
    assert LocalStore(store_path).manifest.project_id == "demo"


def test_tool_call_without_marker_gives_normal_missing_store_error(tmp_path):
    host = _host_repo(tmp_path / "host")
    store_path = tmp_path / "store"

    result = _call(store_path, "run_list", host_repo=host)
    assert result.is_error


# ---- discovery mode: one registration, many projects -----------------------


def _discovery_call(default_workspace: Path, tool: str, **kwargs):
    """A server started with no --store, the way a globally-registered
    client launches it."""

    async def _run():
        server = build_server(None, host_repo=default_workspace)
        async with _client(server) as session:
            return await session.call_tool(tool, kwargs)

    return asyncio.run(_run())


def _marked_project(root: Path, project_id: str) -> Path:
    root.mkdir(parents=True)
    LocalStore.init(
        root.parent / f"{project_id}-store",
        project_id=project_id,
        phases=["build"],
        host_repo=root,
    )
    return root


def test_discovery_serves_each_workspace_its_own_store(tmp_path):
    alpha = _marked_project(tmp_path / "alpha", "alpha")
    beta = _marked_project(tmp_path / "beta", "beta")

    for workspace, expected in ((alpha, "alpha"), (beta, "beta")):
        result = _discovery_call(tmp_path, "context_bootstrap", workspace=str(workspace))
        assert not result.is_error
        payload = result.structured_content
        assert payload["project"]["project_id"] == expected
        assert payload["store"]["binding"] == "ok"
        assert "warning" not in payload


def test_discovery_workspace_sticks_across_calls(tmp_path):
    alpha = _marked_project(tmp_path / "alpha", "alpha")
    _marked_project(tmp_path / "beta", "beta")

    async def _run():
        server = build_server(None, host_repo=tmp_path / "beta")
        async with _client(server) as session:
            await session.call_tool("context_bootstrap", {"workspace": str(alpha)})
            return await session.call_tool(
                "memory_write",
                {"namespace": "notes", "key": "n", "content": "hi", "push": False},
            )

    result = asyncio.run(_run())
    assert not result.is_error
    assert tools.memory_read(LocalStore(tmp_path / "alpha-store"), "notes", "n") == "hi"
    assert tools.memory_read(LocalStore(tmp_path / "beta-store"), "notes", "n") is None


def test_discovery_refuses_an_unmarked_workspace(tmp_path):
    _marked_project(tmp_path / "alpha", "alpha")
    plain = tmp_path / "plain"
    plain.mkdir()

    result = _discovery_call(tmp_path / "alpha", "context_bootstrap", workspace=str(plain))
    assert result.is_error
    message = result.content[0].text
    assert ".redthread.yaml" in message
    assert "store_init" in message
    assert "ask the user" in message


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=path, check=True)
    (path / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=path, check=True)
    return path


def test_discovery_store_init_creates_a_worktree_store_without_flags(tmp_path):
    repo = _git_repo(tmp_path / "myapp")
    nested = repo / "src"
    nested.mkdir()

    async def _run():
        server = build_server(None, host_repo=tmp_path)
        async with _client(server) as session:
            init = await session.call_tool("store_init", {"workspace": str(nested)})
            write = await session.call_tool(
                "memory_write",
                {"namespace": "notes", "key": "n", "content": "hi", "push": False},
            )
            return init, write

    init, write = asyncio.run(_run())
    assert not init.is_error, init.content
    payload = init.structured_content
    assert payload["project_id"] == "myapp"
    assert payload["phases"] == ["build", "test", "present"]
    assert payload["created"]["mode"] == "worktree"
    assert not write.is_error, write.content

    store = repo / constants.DEFAULT_STORE_DIRNAME
    assert tools.memory_read(LocalStore(store), "notes", "n") == "hi"
    assert (repo / constants.MARKER_FILENAME).exists()
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=repo, capture_output=True, text=True, check=True
    )
    assert branch.stdout.strip() == "main"


def test_discovery_store_init_refuses_the_home_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    result = _discovery_call(tmp_path, "store_init", workspace=str(tmp_path))
    assert result.is_error
    assert "not a project directory" in result.content[0].text
    assert not (tmp_path / ".git").exists()


# ---- SDK 2.x / spec 2026-07-28 behavior ------------------------------------


def test_bootstrap_without_workspace_falls_back_when_roots_never_arrive(tmp_path):
    """A 2026-era client never answers a roots request; the server must fall
    back to the launch directory instead of failing the call."""
    alpha = _marked_project(tmp_path / "alpha", "alpha")

    result = _discovery_call(alpha, "context_bootstrap")
    assert not result.is_error
    assert result.structured_content["project"]["project_id"] == "alpha"


def test_legacy_client_roots_select_the_marked_workspace(tmp_path, client_mode):
    if client_mode != "legacy":
        pytest.skip("only 2025-era connections carry server-initiated roots requests")
    from mcp.types import ListRootsResult, Root

    _marked_project(tmp_path / "alpha", "alpha")
    beta = _marked_project(tmp_path / "beta", "beta")
    plain = tmp_path / "plain"
    plain.mkdir()

    async def list_roots(_context):
        return ListRootsResult(roots=[Root(uri=plain.as_uri()), Root(uri=beta.as_uri())])

    async def _run():
        server = build_server(None, host_repo=tmp_path / "alpha")
        async with _client(server, list_roots_callback=list_roots) as session:
            return await session.call_tool("context_bootstrap", {})

    result = asyncio.run(_run())
    assert not result.is_error
    assert result.structured_content["project"]["project_id"] == "beta"


def test_missing_memory_resource_is_a_not_found_error(tmp_path):
    from mcp import MCPError

    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    async def _run():
        server = build_server(store_path, host_repo=tmp_path)
        async with _client(server) as session:
            try:
                await session.read_resource("redthread://memory/notes/absent.md")
            except MCPError as exc:
                return exc
        return None

    error = asyncio.run(_run())
    assert error is not None
    assert error.error.code == -32602
    assert "memory_list" in error.error.message


def test_concurrent_memory_writes_all_commit(tmp_path):
    """SDK 2.x runs sync handlers on worker threads, so writes can overlap."""
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    async def _run():
        server = build_server(store_path, host_repo=tmp_path)
        async with _client(server) as session:
            return await asyncio.gather(
                *(
                    session.call_tool(
                        "memory_write",
                        {
                            "namespace": "notes",
                            "key": f"n{i}",
                            "content": f"entry {i}",
                            "push": False,
                        },
                    )
                    for i in range(8)
                )
            )

    results = asyncio.run(_run())
    assert not any(r.is_error for r in results)
    store = LocalStore(store_path)
    assert {e["key"] for e in tools.memory_list(store, "notes")} == {f"n{i}" for i in range(8)}
    assert not any(e.get("uncommitted") for e in tools.memory_list(store, "notes"))


def _resource_error(store_path: Path, uri: str, host_repo: Path):
    from mcp import MCPError

    async def _run():
        server = build_server(store_path, host_repo=host_repo)
        async with _client(server) as session:
            try:
                await session.read_resource(uri)
            except MCPError as exc:
                return exc.error
        return None

    return asyncio.run(_run())


def test_resource_without_a_store_explains_why(tmp_path):
    error = _resource_error(tmp_path / "absent-store", "redthread://project", tmp_path)
    assert error is not None
    assert error.message != "Error reading resource redthread://project"
    assert "store" in error.message.lower()


def test_resource_for_an_unknown_run_explains_why(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    error = _resource_error(store_path, "redthread://handoff/no-such-run/build", tmp_path)
    assert error is not None
    assert "no-such-run" in error.message


def test_memory_resource_reads_a_key_with_slashes(tmp_path):
    store_path = tmp_path / "store"
    store = LocalStore.init(store_path, project_id="demo", phases=["build"])
    store.memory_write("ported", "team/decisions/sqlite", "Chose SQLite.\n")

    entry = _read_resource(store_path, "redthread://memory/ported/team/decisions/sqlite", tmp_path)
    assert "Chose SQLite." in entry.contents[0].text


def test_memory_resource_still_rejects_traversal(tmp_path):
    store_path = tmp_path / "store"
    LocalStore.init(store_path, project_id="demo", phases=["build"])

    error = _resource_error(store_path, "redthread://memory/notes/../../etc/passwd", tmp_path)
    assert error is not None
    assert error.code == -32602
