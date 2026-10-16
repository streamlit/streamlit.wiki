"""Prototype of a shared st.cache_data storage that many replicas can use at once.

Streamlit owns everything that affects correctness (entry envelope, expiry, key
layout, invalidation, leases, and a per-replica near cache). A storage backend
only needs to store bytes under string keys.
"""

from __future__ import annotations

import math
import os
import pickle
import secrets
import shutil
import struct
import threading
import time
import uuid
import zlib
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import starmap
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

FORMAT_VERSION: Final = 1
_PICKLE_PROTOCOL: Final = 5


class CacheStorage(Protocol):
    """Required storage methods.

    Implementations must be thread-safe, and safe to share between processes
    and hosts if the storage is shared between replicas.

    Optional methods, detected with ``getattr``:

    - ``get_many(keys) -> list[bytes | None]``: batched reads.
    - ``add(key, value, *, ttl_seconds) -> bool``: set only if absent. Enables
      cross-replica leases, so a cold key is computed once instead of once per
      replica.
    - ``delete_prefix(prefix) -> None``: reclaims space after clears.
    """

    def get(self, key: str) -> bytes | None: ...

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None: ...

    def delete(self, key: str) -> None: ...


# --------------------------------------------------------------- entry envelope

_ENVELOPE: Final = struct.Struct("<4sHddQI")
_MAGIC: Final = b"STCD"


@dataclass(frozen=True)
class Entry:
    # Wall-clock timestamps so every replica agrees on freshness and expiry.
    created_at: float
    expires_at: float
    payload: bytes


def encode_entry(entry: Entry) -> bytes:
    header = _ENVELOPE.pack(
        _MAGIC,
        FORMAT_VERSION,
        entry.created_at,
        entry.expires_at,
        len(entry.payload),
        zlib.crc32(entry.payload),
    )
    return header + entry.payload


def decode_entry(data: bytes) -> Entry | None:
    """Return the entry, or None if the bytes are corrupt or from another format."""
    if len(data) < _ENVELOPE.size:
        return None
    magic, version, created_at, expires_at, length, crc = _ENVELOPE.unpack_from(data)
    payload = data[_ENVELOPE.size :]
    if (
        magic != _MAGIC
        or version != FORMAT_VERSION
        or len(payload) != length
        or zlib.crc32(payload) != crc
    ):
        return None
    return Entry(created_at, expires_at, payload)


# ------------------------------------------------------------------ coordinator

_MISSING: Final = object()


def _new_token() -> str:
    return secrets.token_hex(8)


@dataclass
class _FunctionState:
    lock: threading.Lock = field(default_factory=threading.Lock)
    synced_at: float = -math.inf
    global_epoch: str = ""
    epoch: str = ""
    inval: str | None = None
    # Bumped on every local invalidation so in-flight writes can detect it.
    generation: int = 0
    near: OrderedDict[str, Entry] = field(default_factory=OrderedDict)

    def data_prefix(self, namespace: str, function_key: str) -> str:
        return (
            f"{namespace}/v{FORMAT_VERSION}/d/{self.global_epoch}/"
            f"{function_key}/{self.epoch}"
        )

    def drop_near(self) -> None:
        self.near.clear()
        self.generation += 1


@dataclass
class Stats:
    computes: int = 0
    near_hits: int = 0
    shared_hits: int = 0
    lease_waits: int = 0
    discarded_entries: int = 0
    failed_writes: int = 0
    storage_errors: int = 0


class SharedDataCache:
    """One replica's view of a storage shared by all replicas of an app.

    Hits on hot keys are served from the near cache without storage I/O. Each
    function's invalidation metadata is re-read at most once per
    ``sync_interval``, which bounds how long a clear on another replica can go
    unnoticed.
    """

    def __init__(
        self,
        storage: CacheStorage,
        *,
        namespace: str,
        sync_interval: float = 1.0,
        write_behind: bool = True,
        lease_seconds: float = 30.0,
        max_shared_value_size: int | None = None,
        wall_clock: Callable[[], float] = time.time,
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._storage = storage
        self._namespace = namespace
        self._sync_interval = sync_interval
        self._lease_seconds = lease_seconds
        self._max_shared_value_size = max_shared_value_size
        self._wall = wall_clock
        self._mono = monotonic_clock
        self._get_many = getattr(storage, "get_many", None)
        self._add = getattr(storage, "add", None)
        self._delete_prefix = getattr(storage, "delete_prefix", None)

        self._functions: dict[str, _FunctionState] = {}
        self._functions_lock = threading.Lock()
        self._compute_locks: dict[str, threading.Lock] = {}
        self._compute_locks_lock = threading.Lock()

        self._writer = ThreadPoolExecutor(2) if write_behind else None
        self._pending_writes: set[Future[None]] = set()
        self._pending_lock = threading.Lock()

        self._refresher = ThreadPoolExecutor(2)
        self._refresh_attempts: dict[str, float] = {}
        self._refresh_lock = threading.Lock()

        self.stats = Stats()
        self._stats_lock = threading.Lock()

    # ---------------------------------------------------------------- public

    def get_or_compute(
        self,
        function_key: str,
        value_key: str,
        compute: Callable[[], Any],
        *,
        ttl: float | None = None,
        max_entries: int | None = None,
        refresh_mode: str = "foreground",
    ) -> Any:
        state, prefix = self._sync(function_key)
        key = f"{prefix}/{value_key}"
        background = refresh_mode == "background" and ttl is not None
        hard_ttl = ttl * 2 if background and ttl is not None else ttl

        entry = self._lookup(state, key, max_entries)
        if entry is not None:
            value = self._unpickle(state, key, entry)
            if value is not _MISSING:
                if background and self._wall() - entry.created_at >= ttl:  # type: ignore[operator]
                    self._schedule_refresh(
                        function_key,
                        value_key,
                        compute,
                        ttl,
                        hard_ttl,
                        max_entries,
                        entry,
                    )
                return value
        return self._compute_once(state, key, compute, hard_ttl, max_entries)

    def clear_function(self, function_key: str) -> None:
        """Equivalent of ``my_func.clear()``."""
        state, old_prefix = self._sync(function_key)
        token = _new_token()
        self._storage.set(
            self._meta_keys(function_key)[1], token.encode(), ttl_seconds=None
        )
        with state.lock:
            state.epoch = token
            state.drop_near()
        self._cleanup(old_prefix)

    def clear_key(self, function_key: str, value_key: str) -> None:
        """Equivalent of ``my_func.clear(*args)``."""
        state, prefix = self._sync(function_key)
        key = f"{prefix}/{value_key}"
        self._storage.delete(key)
        token = _new_token()
        self._storage.set(
            self._meta_keys(function_key)[2], token.encode(), ttl_seconds=None
        )
        with state.lock:
            state.near.pop(key, None)
            state.generation += 1
            state.inval = token

    def clear_all(self) -> None:
        """Equivalent of ``st.cache_data.clear()``."""
        global_key = self._meta_keys("")[0]
        old = self._storage.get(global_key)
        token = _new_token()
        self._storage.set(global_key, token.encode(), ttl_seconds=None)
        with self._functions_lock:
            states = list(self._functions.values())
        for state in states:
            with state.lock:
                state.global_epoch = token
                state.drop_near()
        if old is not None:
            self._cleanup(f"{self._namespace}/v{FORMAT_VERSION}/d/{old.decode()}")

    def flush(self) -> None:
        """Wait for pending refresh and write-behind work (tests only)."""
        self._refresher.shutdown(wait=True)
        self._refresher = ThreadPoolExecutor(2)
        while True:
            with self._pending_lock:
                pending = list(self._pending_writes)
            if not pending:
                break
            for future in pending:
                future.result()

    # --------------------------------------------------------------- metadata

    def _meta_keys(self, function_key: str) -> tuple[str, str, str]:
        base = f"{self._namespace}/v{FORMAT_VERSION}/m"
        return (
            f"{base}/global",
            f"{base}/{function_key}/epoch",
            f"{base}/{function_key}/inval",
        )

    def _sync(self, function_key: str) -> tuple[_FunctionState, str]:
        with self._functions_lock:
            state = self._functions.setdefault(function_key, _FunctionState())
        with state.lock:
            now = self._mono()
            if now - state.synced_at >= self._sync_interval:
                keys = self._meta_keys(function_key)
                try:
                    raw = (
                        self._get_many(keys)
                        if self._get_many
                        else [self._storage.get(k) for k in keys]
                    )
                    global_epoch, epoch, inval = starmap(
                        self._ensure_token, zip(keys, raw, strict=True)
                    )
                except Exception:
                    # Storage unavailable: keep serving the near cache and retry
                    # after the next interval. Fresh random epochs on the first
                    # sync keep this replica away from entries it can't validate.
                    self._count("storage_errors")
                    state.global_epoch = state.global_epoch or _new_token()
                    state.epoch = state.epoch or _new_token()
                    state.synced_at = now
                    return state, state.data_prefix(self._namespace, function_key)
                if (global_epoch, epoch) != (state.global_epoch, state.epoch) or (
                    state.inval is not None and inval != state.inval
                ):
                    state.drop_near()
                state.global_epoch, state.epoch, state.inval = (
                    global_epoch,
                    epoch,
                    inval,
                )
                state.synced_at = now
            return state, state.data_prefix(self._namespace, function_key)

    def _ensure_token(self, key: str, raw: bytes | None) -> str:
        """Return the stored token, creating a new random one if it is missing.

        A missing token (never written, or evicted by the backend) must never map
        back to an old epoch, or cleared entries would become reachable again.
        """
        if raw is not None:
            return raw.decode()
        token = _new_token()
        if self._add is not None:
            if self._add(key, token.encode(), ttl_seconds=None):
                return token
            existing = self._storage.get(key)
            if existing is not None:
                return existing.decode()
        self._storage.set(key, token.encode(), ttl_seconds=None)
        return token

    # ------------------------------------------------------------- read path

    def _near_lookup(self, state: _FunctionState, key: str, now: float) -> Entry | None:
        with state.lock:
            entry = state.near.get(key)
            if entry is not None and entry.expires_at > now:
                state.near.move_to_end(key)
                self._count("near_hits")
                return entry
            state.near.pop(key, None)
            return None

    def _lookup(
        self, state: _FunctionState, key: str, max_entries: int | None
    ) -> Entry | None:
        now = self._wall()
        entry = self._near_lookup(state, key, now)
        if entry is not None:
            return entry

        raw = self._safe(None, self._storage.get, key)
        if raw is None:
            return None
        entry = decode_entry(raw)
        if entry is None:
            self._count("discarded_entries")
            return None
        if entry.expires_at <= now:
            return None
        self._count("shared_hits")
        self._near_put(state, key, entry, max_entries)
        return entry

    def _unpickle(self, state: _FunctionState, key: str, entry: Entry) -> Any:
        try:
            return pickle.loads(entry.payload)  # noqa: S301
        except Exception:
            # Written by an incompatible library or code version: recompute.
            self._count("discarded_entries")
            with state.lock:
                state.near.pop(key, None)
            self._safe(None, self._storage.delete, key)
            return _MISSING

    def _near_put(
        self, state: _FunctionState, key: str, entry: Entry, max_entries: int | None
    ) -> None:
        with state.lock:
            state.near[key] = entry
            state.near.move_to_end(key)
            while max_entries is not None and len(state.near) > max_entries:
                state.near.popitem(last=False)

    # ------------------------------------------------------------ write path

    def _compute_once(
        self,
        state: _FunctionState,
        key: str,
        compute: Callable[[], Any],
        hard_ttl: float | None,
        max_entries: int | None,
    ) -> Any:
        with self._compute_lock(key):
            # Only threads of this replica can have filled the key while we waited
            # for the lock; other replicas are coordinated by the lease below.
            entry = self._near_lookup(state, key, self._wall())
            if entry is not None:
                value = self._unpickle(state, key, entry)
                if value is not _MISSING:
                    return value

            owns_lease = self._try_lease(key)
            if owns_lease is False:
                value = self._wait_for_other_replica(state, key, max_entries)
                if value is not _MISSING:
                    return value
                owns_lease = self._try_lease(key)

            generation = state.generation
            try:
                value = compute()
                self._count("computes")
                self._store(
                    state,
                    key,
                    value,
                    hard_ttl,
                    max_entries,
                    generation=generation,
                    release_lease=owns_lease is True,
                )
                owns_lease = None
            finally:
                if owns_lease is True:
                    self._release_lease(key)
            return value

    def _store(
        self,
        state: _FunctionState,
        key: str,
        value: Any,
        hard_ttl: float | None,
        max_entries: int | None,
        *,
        generation: int,
        release_lease: bool,
    ) -> None:
        now = self._wall()
        expires_at = now + hard_ttl if hard_ttl is not None else math.inf
        entry = Entry(now, expires_at, pickle.dumps(value, protocol=_PICKLE_PROTOCOL))
        with state.lock:
            is_current = state.generation == generation
        if is_current:
            self._near_put(state, key, entry, max_entries)

        too_large = (
            self._max_shared_value_size is not None
            and len(entry.payload) > self._max_shared_value_size
        )

        def write() -> None:
            try:
                with state.lock:
                    still_current = state.generation == generation
                if still_current and not too_large:
                    self._storage.set(key, encode_entry(entry), ttl_seconds=hard_ttl)
            except Exception:
                # A failed shared write only costs a future miss.
                self._count("failed_writes")
            finally:
                if release_lease:
                    self._release_lease(key)

        if self._writer is None:
            write()
            return
        future = self._writer.submit(write)
        with self._pending_lock:
            self._pending_writes.add(future)
        future.add_done_callback(self._forget_write)

    def _forget_write(self, future: Future[None]) -> None:
        with self._pending_lock:
            self._pending_writes.discard(future)

    # ------------------------------------------------------------- leases

    def _try_lease(self, key: str) -> bool | None:
        """True if acquired, False if another replica holds it, None if unsupported."""
        if self._add is None:
            return None
        acquired = self._safe(
            None, self._add, f"{key}.lease", b"1", ttl_seconds=self._lease_seconds
        )
        return None if acquired is None else bool(acquired)

    def _release_lease(self, key: str) -> None:
        self._safe(None, self._storage.delete, f"{key}.lease")

    def _wait_for_other_replica(
        self, state: _FunctionState, key: str, max_entries: int | None
    ) -> Any:
        self._count("lease_waits")
        deadline = self._mono() + self._lease_seconds
        delay = 0.01
        while self._mono() < deadline:
            entry = self._lookup(state, key, max_entries)
            if entry is not None:
                return self._unpickle(state, key, entry)
            if self._safe(None, self._storage.get, f"{key}.lease") is None:
                entry = self._lookup(state, key, max_entries)
                return self._unpickle(state, key, entry) if entry else _MISSING
            time.sleep(delay)
            delay = min(delay * 2, 0.2)
        return _MISSING

    def _compute_lock(self, key: str) -> threading.Lock:
        with self._compute_locks_lock:
            return self._compute_locks.setdefault(key, threading.Lock())

    # ---------------------------------------------------- background refresh

    def _schedule_refresh(
        self,
        function_key: str,
        value_key: str,
        compute: Callable[[], Any],
        ttl: float,
        hard_ttl: float | None,
        max_entries: int | None,
        stale: Entry,
    ) -> None:
        refresh_id = f"{function_key}/{value_key}"
        now = self._mono()
        with self._refresh_lock:
            last_attempt = self._refresh_attempts.get(refresh_id)
            if last_attempt is not None and now - last_attempt < self._sync_interval:
                return
            self._refresh_attempts[refresh_id] = now
        self._refresher.submit(
            self._refresh,
            function_key,
            value_key,
            compute,
            ttl,
            hard_ttl,
            max_entries,
            stale,
        )

    def _refresh(
        self,
        function_key: str,
        value_key: str,
        compute: Callable[[], Any],
        ttl: float,
        hard_ttl: float | None,
        max_entries: int | None,
        stale: Entry,
    ) -> None:
        state, prefix = self._sync(function_key)
        key = f"{prefix}/{value_key}"
        owns_lease = self._try_lease(key)
        if owns_lease is False:
            # Another replica is refreshing; a later call adopts its result.
            return
        try:
            raw = self._safe(None, self._storage.get, key)
            newer = decode_entry(raw) if raw is not None else None
            if (
                newer is not None
                and newer.created_at > stale.created_at
                and self._wall() - newer.created_at < ttl
            ):
                self._near_put(state, key, newer, max_entries)
                return
            generation = state.generation
            value = compute()
            self._count("computes")
            self._store(
                state,
                key,
                value,
                hard_ttl,
                max_entries,
                generation=generation,
                release_lease=owns_lease is True,
            )
            owns_lease = None
        finally:
            if owns_lease is True:
                self._release_lease(key)

    # ---------------------------------------------------------------- misc

    def _cleanup(self, prefix: str) -> None:
        if self._delete_prefix is None or self._writer is None:
            return
        self._writer.submit(self._delete_prefix, prefix)

    def _safe(
        self, fallback: Any, method: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """Call a storage method; a storage failure must never break the app."""
        try:
            return method(*args, **kwargs)
        except Exception:
            self._count("storage_errors")
            return fallback

    def _count(self, name: str) -> None:
        with self._stats_lock:
            setattr(self.stats, name, getattr(self.stats, name) + 1)


# --------------------------------------------------------------- disk storage


class DiskCacheStorage:
    """Storage in a directory that may be shared by processes on one host or by
    hosts on a network volume.

    Writes go to a temporary file that is renamed into place, so readers see the
    old or the new value and never a partial one.
    """

    _HEADER: Final = struct.Struct("<d")

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def get(self, key: str) -> bytes | None:
        try:
            data = self._path(key).read_bytes()
        except (FileNotFoundError, NotADirectoryError):
            return None
        if len(data) < self._HEADER.size:
            return None
        (expires_at,) = self._HEADER.unpack_from(data)
        if expires_at <= time.time():
            return None
        return data[self._HEADER.size :]

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        return [self.get(key) for key in keys]

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        path = self._path(key)
        tmp = self._write_temp(path, value, ttl_seconds)
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def add(self, key: str, value: bytes, *, ttl_seconds: float | None) -> bool:
        path = self._path(key)
        tmp = self._write_temp(path, value, ttl_seconds)
        try:
            for _ in range(2):
                try:
                    # Hard links fail if the target exists, so this creates the
                    # file with its full content atomically, also on NFS.
                    os.link(tmp, path)
                    return True
                except FileExistsError:
                    if self.get(key) is not None:
                        return False
                    # Expired holder. Best effort: two takers can both win here.
                    path.unlink(missing_ok=True)
            return False
        finally:
            tmp.unlink(missing_ok=True)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        shutil.rmtree(self._path(prefix), ignore_errors=True)

    def _path(self, key: str) -> Path:
        parts = key.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"Invalid cache key: {key!r}")
        return self._root.joinpath(*parts)

    def _write_temp(self, path: Path, value: bytes, ttl_seconds: float | None) -> Path:
        expires_at = math.inf if ttl_seconds is None else time.time() + ttl_seconds
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        with open(tmp, "wb") as file:
            file.write(self._HEADER.pack(expires_at))
            file.write(value)
        return tmp


# -------------------------------------------------------------- redis storage


class RedisCacheStorage:
    """Storage on a Redis server shared by all replicas."""

    def __init__(self, client: Any, *, prefix: str = "streamlit:") -> None:
        self._client = client
        self._prefix = prefix

    def get(self, key: str) -> bytes | None:
        return self._client.get(self._prefix + key)

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        return self._client.mget([self._prefix + key for key in keys])

    def set(self, key: str, value: bytes, *, ttl_seconds: float | None) -> None:
        self._client.set(self._prefix + key, value, px=_to_ms(ttl_seconds))

    def add(self, key: str, value: bytes, *, ttl_seconds: float | None) -> bool:
        return bool(
            self._client.set(self._prefix + key, value, px=_to_ms(ttl_seconds), nx=True)
        )

    def delete(self, key: str) -> None:
        self._client.delete(self._prefix + key)

    def delete_prefix(self, prefix: str) -> None:
        batch: list[bytes] = []
        for key in self._client.scan_iter(
            match=f"{self._prefix}{prefix}/*", count=1000
        ):
            batch.append(key)
            if len(batch) >= 500:
                self._client.unlink(*batch)
                batch.clear()
        if batch:
            self._client.unlink(*batch)


def _to_ms(ttl_seconds: float | None) -> int | None:
    if ttl_seconds is None or math.isinf(ttl_seconds):
        return None
    return max(1, math.ceil(ttl_seconds * 1000))
