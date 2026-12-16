"""Identity primitives: ULIDs for logical identity, a stable per-machine node id.

Logical identity (project/run/entry ids) must never depend on hostnames or
paths. The node id exists only for provenance metadata and is a persisted
random token, deliberately not derived from the hostname.
"""

import secrets
import threading
import time
from pathlib import Path

from ulid import ULID

from redthread import constants
from redthread.config_dir import default_config_dir

_NODE_ID_FILE = constants.NODE_ID_FILE

# Monotonic state: two ids made in the same millisecond must still sort in
# creation order, because entry logs are sorted by entry_id.
_ulid_lock = threading.Lock()
_last_ulid: int = 0
_RANDOM_BITS = 80


def new_ulid() -> str:
    """Mint a new ULID string (lexicographically sortable by creation time).

    Ids from this process are strictly increasing. In the same millisecond
    (or if the clock goes back), the new id is the previous id plus one.
    """
    global _last_ulid
    with _ulid_lock:
        value = (time.time_ns() // 1_000_000) << _RANDOM_BITS | secrets.randbits(_RANDOM_BITS)
        if value <= _last_ulid:
            value = _last_ulid + 1
        _last_ulid = value
        return str(ULID.from_int(value))


def get_node_id(config_dir: Path | None = None) -> str:
    """Return this machine's stable node id, creating it on first use.

    The id is random, not hostname-derived, so re-imaging or renaming a
    machine changes nothing about identity semantics.
    """
    base = config_dir if config_dir is not None else default_config_dir()
    path = base / _NODE_ID_FILE
    if path.exists():
        node_id = path.read_text(encoding="utf-8").strip()
        if node_id:
            return node_id
    node_id = f"node-{secrets.token_hex(6)}"
    base.mkdir(parents=True, exist_ok=True)
    path.write_text(node_id + "\n", encoding="utf-8")
    return node_id
