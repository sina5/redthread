"""Which store does this tool call belong to?

A stdio MCP server is launched once with one ``--store`` and serves it for
its whole life. That is exactly right for a client that registers servers
per project (Claude Code's ``.mcp.json``), and exactly wrong for one that
keeps a single global registration and reuses it for every window it opens
(Grok Build, Windsurf, VS Code): every repo then talks to the first repo's
store, and ``hostconfig.check_binding`` can only report the damage after
the fact.

Discovery mode fixes that by deciding the store per call instead of per
process: a workspace directory comes in (from the tool argument, the
client's declared roots, ``REDTHREAD_WORKSPACE``, or the launch cwd), the
nearest ancestor holding a ``.redthread.yaml`` marker is the workspace
root, and the store that marker names is the one served. One global
registration, the right store in every repo.
"""

import os
import threading
import warnings
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from mcp import MCPDeprecationWarning
from mcp.types import ClientCapabilities, RootsCapability

from redthread import constants, hostconfig
from redthread.store import LocalStore, gitio
from redthread.store.errors import StoreError


@dataclass(frozen=True)
class ResolvedStore:
    """The store a call resolved to, and the workspace it was resolved for."""

    store: LocalStore
    workspace: Path


class WorkspaceLocator:
    """Finds the workspace root that declares a store: the nearest ancestor
    of a starting directory (itself included) holding a marker file.

    Walking up matters because the directory an agent reports is often a
    subdirectory of the repo — the file it happens to be editing, or a
    package inside a monorepo — while the marker is committed at the root.
    """

    def __init__(self, marker_filename: str = constants.MARKER_FILENAME) -> None:
        self._marker_filename = marker_filename

    def locate(self, start: Path) -> Path | None:
        """The nearest ancestor of ``start`` holding the marker, or None."""
        start = Path(start).resolve()
        for candidate in (start, *start.parents):
            if (candidate / self._marker_filename).exists():
                return candidate
        return None


class StoreRouter:
    """Resolves and opens the store for a workspace, once per store.

    Two modes, decided at construction:

    - **pinned** (``fixed_store`` given) — every call gets that one store,
      the historical single-``--store`` behaviour. The workspace still
      travels with the result so bootstrap can check the binding.
    - **discovery** (``fixed_store`` is None) — the store comes from the
      workspace's marker, so one registration serves every repo.

    The workspace of the first explicitly addressed call sticks, so tools
    that take no workspace argument keep resolving to the same store for
    the rest of the session.

    Thread-safe: the MCP SDK runs synchronous tool handlers on worker
    threads, so two calls can resolve at the same time. One lock guards the
    router's own state, and :meth:`write_lock` hands out one lock per store
    so writes to the same git working tree never overlap.
    """

    def __init__(
        self,
        fixed_store: Path | None = None,
        default_workspace: Path | None = None,
        allow_clone: bool = False,
        locator: WorkspaceLocator | None = None,
        environ: dict[str, str] | None = None,
    ) -> None:
        self._fixed_store = Path(fixed_store) if fixed_store else None
        self._default_workspace = Path(default_workspace) if default_workspace else Path.cwd()
        self._allow_clone = allow_clone
        self._locator = locator or WorkspaceLocator()
        self._environ = environ if environ is not None else dict(os.environ)
        self._bound_workspace: Path | None = None
        self._open_stores: dict[Path, LocalStore] = {}
        self._state_lock = threading.RLock()
        self._write_locks: dict[Path, threading.RLock] = {}

    @property
    def discovering(self) -> bool:
        """True when the store is chosen per workspace rather than pinned."""
        return self._fixed_store is None

    def locate(
        self, workspace: str | Path | None = None, *, bind: bool = False
    ) -> tuple[Path, Path]:
        """The workspace root and store path a call applies to, without
        opening (or requiring) the store — what ``store_init`` needs.

        Raises StoreError if discovery mode can find no marker: refusing to
        serve is the point, since the alternative is writing this project's
        memory into whichever store the server happened to start with.
        """
        with self._state_lock:
            hint = self._workspace_hint(workspace)
            if self._fixed_store is not None:
                root, store_path = hint, self._fixed_store.resolve()
            else:
                located = self._locator.locate(hint)
                config = hostconfig.read_host_config(located) if located else None
                if located is None or config is None:
                    raise StoreError(self._no_marker_message(hint))
                root, store_path = located, (located / config.store.path).resolve()
            if bind:
                self._bound_workspace = root
            return root, store_path

    def resolve(self, workspace: str | Path | None = None, *, bind: bool = False) -> ResolvedStore:
        """Open the store for ``workspace`` (or the current best guess)."""
        root, store_path = self.locate(workspace, bind=bind)
        return ResolvedStore(self._open(root, store_path), root)

    def store_path_for(self, workspace: str | Path | None = None) -> Path:
        """Where this workspace's store lives, whether or not it exists."""
        return self.locate(workspace)[1]

    def ensure_attached(self, workspace: str | Path | None = None) -> tuple[Path, Path]:
        """Locate this workspace's store and materialize it from the marker
        if another machine already created it. Returns the workspace root and
        the store path, which may still not exist — that is the genuinely
        new project that `store_init` goes on to create."""
        root, store_path = self.locate(workspace)
        with self._state_lock:
            self._attach_if_needed(root, store_path)
        return root, store_path

    def plan_new_store(self, workspace: str | Path | None = None) -> tuple[Path, Path] | None:
        """Where a brand-new store goes for a workspace that declares none:
        the repo root it sits in, with the store as the conventional
        ``redthread-store`` orphan-branch worktree beside the code.

        Returns None when a store is already declared (pinned mode, or a
        marker exists) — the normal path applies then. This is what lets one
        flagless registration set up any repo without a prior CLI step.

        Raises StoreError for a directory that is clearly not a project (the
        home directory or a filesystem root), so a client that launched the
        server from ``~`` cannot turn the user's home into a git repo.
        """
        if self._fixed_store is not None:
            return None
        with self._state_lock:
            hint = self._workspace_hint(workspace)
        if self._locator.locate(hint) is not None:
            return None
        root = gitio.toplevel(hint) if hint.is_dir() else None
        root = root or hint
        if root == Path.home().resolve() or root == Path(root.anchor):
            raise StoreError(
                f"refusing to create a Redthread store in {root}: it is not a project "
                "directory. Pass the absolute path of the project you are working in as "
                "`workspace`."
            )
        return root, (root / constants.DEFAULT_STORE_DIRNAME).resolve()

    def workspace_for(self, workspace: str | Path | None = None) -> Path:
        """The project directory this call applies to."""
        return self.locate(workspace)[0]

    def forget(self, store_path: Path) -> None:
        """Drop a cached store, so the next call re-reads its manifest."""
        with self._state_lock:
            self._open_stores.pop(Path(store_path).resolve(), None)

    def write_lock(self, store_path: Path) -> threading.RLock:
        """The lock that serializes writes to one store.

        Two handlers that commit to the same git working tree at once can
        race on its index, so every mutating tool holds this lock. Reads do
        not need it.
        """
        key = Path(store_path).resolve()
        with self._state_lock:
            lock = self._write_locks.get(key)
            if lock is None:
                lock = self._write_locks[key] = threading.RLock()
            return lock

    # ---- internals -------------------------------------------------------

    def _workspace_hint(self, workspace: str | Path | None) -> Path:
        """Where to start looking: the caller's answer, else the last one
        that stuck, else the environment, else where the server was
        launched."""
        if workspace:
            return Path(workspace).expanduser().resolve()
        if self._bound_workspace is not None:
            return self._bound_workspace
        from_env = self._environ.get(constants.WORKSPACE_ENV_VAR)
        if from_env:
            return Path(from_env).expanduser().resolve()
        return self._default_workspace.resolve()

    def _open(self, workspace: Path, store_path: Path) -> LocalStore:
        store_path = Path(store_path).resolve()
        with self._state_lock:
            cached = self._open_stores.get(store_path)
            if cached is not None:
                return cached
            self._attach_if_needed(workspace, store_path)
            store = LocalStore(store_path)
            self._open_stores[store_path] = store
            return store

    def _attach_if_needed(self, workspace: Path, store_path: Path) -> None:
        # A marker but no store yet means another machine already set this
        # project up — attach automatically instead of erroring. No marker
        # at all is a genuinely fresh project; store_init creates one.
        if (store_path / constants.PROJECT_FILENAME).exists():
            return
        if hostconfig.read_host_config(workspace):
            hostconfig.attach(workspace, store_path, allow_clone=self._allow_clone)

    def _no_marker_message(self, hint: Path) -> str:
        return (
            f"no {constants.MARKER_FILENAME} found in {hint} or any parent directory, so this "
            f"project has no Redthread memory yet. If {hint} is not the project you are "
            f"working in, retry with that project's absolute path as `workspace`. Otherwise "
            f"ask the user whether to set up Redthread memory for this repo; if they agree, "
            f"call store_init with workspace={str(hint)!r} (project_id and phases are "
            f"optional). That creates the store as an orphan-branch worktree at "
            f"./{constants.DEFAULT_STORE_DIRNAME} — the checked-out branch is never touched — "
            f"and commits {constants.MARKER_FILENAME} plus a .gitignore line, so every later "
            f"session and every clone finds it automatically. To use a store that already "
            f"exists elsewhere instead, the user runs "
            f"`redthread attach --store <path> --host-repo .`."
        )


class ClientRootsProbe:
    """Asks the MCP client which directories are open, when it will say.

    The roots capability is the protocol's own answer to "which project is
    this?", so it is tried before falling back to environment or cwd
    guesses. Clients that don't implement it simply error the request, which
    is not a failure worth surfacing — it just means the next fallback wins.

    Spec revision 2026-07-28 deprecates roots (SEP-2577) and has no
    server-initiated requests, so on such a connection the request raises
    ``NoBackChannelError``. That is the same "no answer" case. The SDK's
    ``Resolve(ListRoots)`` dependency is deliberately not used: it fails the
    whole tool call when the client lacks the roots capability, where this
    probe falls back quietly.
    """

    def __init__(self, locator: WorkspaceLocator | None = None) -> None:
        self._locator = locator or WorkspaceLocator()

    async def probe(self, session: object) -> Path | None:
        """The best workspace the client's roots offer, or None."""
        try:
            if not self._client_declares_roots(session):
                return None
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", MCPDeprecationWarning)
                result = await session.list_roots()  # type: ignore[attr-defined]
            roots = list(result.roots)
        except Exception:  # noqa: BLE001 - any client that won't answer is a no-op here
            return None
        return self.choose(self._to_paths(roots))

    @staticmethod
    def _client_declares_roots(session: object) -> bool:
        """False only when the session can say the client lacks roots.

        A session object without the check (a test double, an older SDK)
        gets the benefit of the doubt; the request itself then decides.
        """
        check = getattr(session, "check_client_capability", None)
        if check is None:
            return True
        return bool(check(ClientCapabilities(roots=RootsCapability())))

    def choose(self, candidates: list[Path]) -> Path | None:
        """Prefer a root that actually declares a store; else the first one."""
        for candidate in candidates:
            if self._locator.locate(candidate) is not None:
                return candidate
        return candidates[0] if candidates else None

    @staticmethod
    def _to_paths(roots: list[object]) -> list[Path]:
        paths: list[Path] = []
        for root in roots:
            uri = str(getattr(root, "uri", "") or "")
            if not uri.startswith("file:"):
                continue
            parsed = urlparse(uri)
            with suppress(ValueError, OSError):
                paths.append(Path(url2pathname(unquote(parsed.path))))
        return paths
