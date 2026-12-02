"""A local, standard-library-only immutable artifact handoff demonstration.

The publisher writes an artifact and a canonical manifest before creating a
receipt.  The receipt is the sole completion marker.  The loader accepts only
one descriptor-pinned, fully re-attested receipt/bundle family and returns a
metadata-only, review-required handoff.  It performs no network, provider,
model, deployment, or external-effect action.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping


AUTHORITY = MappingProxyType({
    "network": False,
    "provider": False,
    "model": False,
    "deployment": False,
    "external_effect": False,
})
MANIFEST_SCHEMA = "immutable-artifact-manifest-v1"
RECEIPT_SCHEMA = "immutable-artifact-receipt-v1"
HANDOFF_SCHEMA = "immutable-artifact-review-handoff-v1"
ARTIFACT_NAME = "artifact.json"
MAX_BYTES = 128 * 1024
_TOKEN_FIELDS = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
_IDENTITY_FIELDS = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid")


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value: Mapping[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _token(info: os.stat_result) -> tuple[int, ...]:
    return tuple(int(getattr(info, field)) for field in _TOKEN_FIELDS)


def _identity_token(info: os.stat_result) -> tuple[int, ...]:
    """Bind an ancestor entry without treating unrelated sibling churn as replacement."""
    return tuple(int(getattr(info, field)) for field in _IDENTITY_FIELDS)


def _name(value: str, reason: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise _Held(reason)
    return value


class _Held(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Result:
    status: str
    reason: str
    handoff: Mapping[str, Any] | None = None


@dataclass
class _HeldFile:
    parent: "_HeldDir"
    name: str
    fd: int
    token: tuple[int, ...]
    data: bytes

    def reattest(self, label: str) -> None:
        try:
            before = os.fstat(self.fd)
            os.lseek(self.fd, 0, os.SEEK_SET)
            reread = bytearray()
            while True:
                part = os.read(self.fd, 65536)
                if not part:
                    break
                reread.extend(part)
                if len(reread) > MAX_BYTES:
                    raise _Held(f"{label}-leaf-mutated")
            after = os.fstat(self.fd)
            current = os.stat(self.name, dir_fd=self.parent.fd, follow_symlinks=False)
            held = os.fstat(self.fd)
        except OSError as error:
            raise _Held(f"{label}-leaf-replaced") from error
        if bytes(reread) != self.data:
            raise _Held(f"{label}-leaf-mutated")
        if (
            not stat.S_ISREG(current.st_mode)
            or _token(before) != self.token
            or _token(after) != self.token
            or _token(current) != self.token
            or _token(held) != self.token
        ):
            raise _Held(f"{label}-leaf-replaced")

    def close(self) -> None:
        os.close(self.fd)


@dataclass
class _HeldDir:
    path: Path
    fd: int
    token: tuple[int, ...]
    root: "_HeldRoot"
    parent: "_HeldDir | None" = None
    name: str | None = None

    def child_dir(self, name: str, label: str) -> "_HeldDir":
        _name(name, f"{label}-name-invalid")
        fd = None
        try:
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
            info = os.fstat(fd)
            if not stat.S_ISDIR(info.st_mode):
                raise _Held(f"{label}-directory-invalid")
            directory = _HeldDir(self.path / name, fd, _token(info), self.root, self, name)
            fd = None
            return directory
        except OSError as error:
            raise _Held(f"{label}-directory-invalid") from error
        finally:
            if fd is not None:
                os.close(fd)

    def read_file(self, name: str, label: str) -> _HeldFile:
        _name(name, f"{label}-name-invalid")
        fd = None
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=self.fd)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
                raise _Held(f"{label}-leaf-invalid")
            data = bytearray()
            while True:
                part = os.read(fd, 65536)
                if not part:
                    break
                data.extend(part)
                if len(data) > MAX_BYTES:
                    raise _Held(f"{label}-leaf-invalid")
            after = os.fstat(fd)
            current = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            token = _token(before)
            if token != _token(after) or token != _token(current):
                raise _Held(f"{label}-leaf-replaced")
            held_file = _HeldFile(self, name, fd, token, bytes(data))
            fd = None
            return held_file
        except FileNotFoundError as error:
            raise _Held(f"{label}-missing") from error
        except OSError as error:
            raise _Held(f"{label}-leaf-invalid") from error
        finally:
            if fd is not None:
                os.close(fd)

    def exact_names(self, expected: set[str], label: str) -> None:
        try:
            names = set(os.listdir(self.fd))
        except OSError as error:
            raise _Held(f"{label}-directory-invalid") from error
        if names != expected:
            raise _Held(f"{label}-name-set-conflict")

    def reattest(self, label: str) -> None:
        try:
            held = os.fstat(self.fd)
            if self.parent is None or self.name is None:
                current = os.stat(self.path, follow_symlinks=False)
            else:
                current = os.stat(self.name, dir_fd=self.parent.fd, follow_symlinks=False)
        except OSError as error:
            raise _Held(f"{label}-directory-replaced") from error
        if not stat.S_ISDIR(current.st_mode) or _token(held) != self.token or _token(current) != self.token:
            raise _Held(f"{label}-directory-replaced")

    def close(self) -> None:
        os.close(self.fd)


@dataclass
class _HeldRoot:
    path: Path
    components: tuple[tuple[str, tuple[int, ...]], ...]
    fd: int
    token: tuple[int, ...]

    @classmethod
    def open(cls, path: Path) -> "_HeldRoot":
        absolute = path.expanduser().absolute()
        if not absolute.is_absolute():  # defensive; absolute() above should guarantee this.
            raise _Held("root-path-invalid")
        fd = None
        components: list[tuple[str, tuple[int, ...]]] = []
        try:
            fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            for part in absolute.parts[1:]:
                parent_fd = fd
                fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
                os.close(parent_fd)
                info = os.fstat(fd)
                if not stat.S_ISDIR(info.st_mode):
                    raise _Held("root-ancestor-invalid")
                components.append((part, _identity_token(info)))
            root = cls(absolute, tuple(components), fd, _token(os.fstat(fd)))
            fd = None
            return root
        except OSError as error:
            raise _Held("root-ancestor-invalid") from error
        finally:
            if fd is not None:
                os.close(fd)

    def as_dir(self) -> _HeldDir:
        return _HeldDir(self.path, self.fd, self.token, self)

    def reattest_chain(self) -> None:
        fresh = _HeldRoot.open(self.path)
        try:
            if fresh.components != self.components or fresh.token != self.token:
                raise _Held("root-or-ancestor-replaced")
        finally:
            fresh.close()

    def close(self) -> None:
        os.close(self.fd)


def _decode_canonical(raw: bytes, schema: str, label: str) -> Mapping[str, Any]:
    def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON key")
            value[key] = item
        return value

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise _Held(f"{label}-json-invalid") from error
    if not isinstance(value, dict) or value.get("schema") != schema or _canonical(value) != raw:
        raise _Held(f"{label}-canonical-invalid")
    return value


def _hex(value: object, label: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
        raise _Held(f"{label}-invalid")
    return value


def _zero_authority(value: object) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == AUTHORITY.keys()
        and all(flag is False for flag in value.values())
    )


def _manifest(generation: str, artifact: bytes) -> Mapping[str, Any]:
    return {
        "artifact": {"name": ARTIFACT_NAME, "sha256": _sha256(artifact), "size": len(artifact)},
        "authority": dict(AUTHORITY),
        "generation": generation,
        "schema": MANIFEST_SCHEMA,
    }


def _receipt(generation: str, manifest_bytes: bytes, artifact_sha256: str) -> Mapping[str, Any]:
    return {
        "artifact_sha256": artifact_sha256,
        "authority": dict(AUTHORITY),
        "bundle": f"bundles/{generation}",
        "generation": generation,
        "manifest_sha256": _sha256(manifest_bytes),
        "schema": RECEIPT_SCHEMA,
    }


def _write_new(parent: _HeldDir, name: str, data: bytes, label: str) -> None:
    _name(name, f"{label}-name-invalid")
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent.fd)
    except FileExistsError as error:
        raise _Held(f"{label}-already-exists") from error
    except OSError as error:
        raise _Held(f"{label}-write-failed") from error
    try:
        offset = 0
        while offset < len(data):
            written = os.write(fd, data[offset:])
            if written <= 0:
                raise _Held(f"{label}-write-failed")
            offset += written
        os.fsync(fd)
    except OSError as error:
        raise _Held(f"{label}-write-failed") from error
    finally:
        os.close(fd)


def _mkdir(parent: _HeldDir, name: str, label: str) -> _HeldDir:
    _name(name, f"{label}-name-invalid")
    try:
        os.mkdir(name, 0o700, dir_fd=parent.fd)
        os.fsync(parent.fd)
    except FileExistsError as error:
        raise _Held(f"{label}-already-exists") from error
    except OSError as error:
        raise _Held(f"{label}-create-failed") from error
    return parent.child_dir(name, label)


def _ensure_dir(parent: _HeldDir, name: str, label: str) -> _HeldDir:
    try:
        return parent.child_dir(name, label)
    except _Held as error:
        if error.reason != f"{label}-directory-invalid":
            raise
    try:
        return _mkdir(parent, name, label)
    except _Held as error:
        if error.reason != f"{label}-already-exists":
            raise
    return parent.child_dir(name, label)


def _terminal_rewalk(
    root: _HeldRoot,
    generation: str,
    receipt_file: _HeldFile,
    receipts: _HeldDir,
    manifest_file: _HeldFile,
    artifact_file: _HeldFile,
    bundles: _HeldDir,
    bundle: _HeldDir,
    handoff: Mapping[str, Any],
) -> Mapping[str, Any]:
    """Make the final return contingent on a fresh, exact descriptor rewalk.

    This second walk is deliberately after the first held-family validation.
    It catches a same-byte new-inode descendant replacement between that first
    validation and the root-chain re-attestation; no non-cleanup work follows
    its own leaf byte/token checks.
    """
    with ExitStack() as held:
        fresh_root = _HeldRoot.open(root.path)
        held.callback(fresh_root.close)
        if fresh_root.components != root.components or fresh_root.token != root.token:
            raise _Held("root-or-ancestor-replaced")
        fresh_dir = fresh_root.as_dir()
        fresh_receipts = fresh_dir.child_dir("receipts", "receipts")
        held.callback(fresh_receipts.close)
        fresh_receipt = fresh_receipts.read_file(f"{generation}.receipt.json", "receipt")
        held.callback(fresh_receipt.close)
        fresh_bundles = fresh_dir.child_dir("bundles", "bundles")
        held.callback(fresh_bundles.close)
        fresh_bundle = fresh_bundles.child_dir(generation, "bundle")
        held.callback(fresh_bundle.close)
        fresh_bundle.exact_names({ARTIFACT_NAME, "manifest.json"}, "bundle")
        fresh_manifest = fresh_bundle.read_file("manifest.json", "manifest")
        held.callback(fresh_manifest.close)
        fresh_artifact = fresh_bundle.read_file(ARTIFACT_NAME, "artifact")
        held.callback(fresh_artifact.close)

        for prior, current, label in (
            (receipt_file, fresh_receipt, "receipt"),
            (manifest_file, fresh_manifest, "manifest"),
            (artifact_file, fresh_artifact, "artifact"),
        ):
            if prior.token != current.token or prior.data != current.data:
                raise _Held(f"{label}-leaf-replaced")
        for prior, current, label in (
            (receipts, fresh_receipts, "receipts"),
            (bundles, fresh_bundles, "bundles"),
            (bundle, fresh_bundle, "bundle"),
        ):
            if prior.token != current.token:
                raise _Held(f"{label}-directory-replaced")

        # These held-FD reads define the historical validation linearization.
        # A later pathname mutation cannot change the bytes returned here and
        # is intentionally outside the current-path claim (which is false).
        for held_file, label in ((fresh_artifact, "artifact"), (fresh_manifest, "manifest"), (fresh_receipt, "receipt")):
            held_file.reattest(label)
        return handoff


def _load(root_path: Path, generation: str, after_read: Callable[[str], None] | None = None) -> Mapping[str, Any]:
    generation = _hex(generation, "generation")
    with ExitStack() as held:
        root = _HeldRoot.open(root_path)
        held.callback(root.close)
        root_dir = root.as_dir()
        receipts = root_dir.child_dir("receipts", "receipts")
        held.callback(receipts.close)
        receipt_file = receipts.read_file(f"{generation}.receipt.json", "receipt")
        held.callback(receipt_file.close)
        receipt = _decode_canonical(receipt_file.data, RECEIPT_SCHEMA, "receipt")
        if after_read is not None:
            after_read("receipt")
        if set(receipt) != {"artifact_sha256", "authority", "bundle", "generation", "manifest_sha256", "schema"}:
            raise _Held("receipt-keyset-invalid")
        if not _zero_authority(receipt["authority"]) or receipt["generation"] != generation or receipt["bundle"] != f"bundles/{generation}":
            raise _Held("receipt-binding-invalid")
        artifact_hash = _hex(receipt["artifact_sha256"], "receipt-artifact-sha256")
        if artifact_hash != generation:
            raise _Held("receipt-artifact-generation-conflict")
        manifest_hash = _hex(receipt["manifest_sha256"], "receipt-manifest-sha256")

        bundles = root_dir.child_dir("bundles", "bundles")
        held.callback(bundles.close)
        bundle = bundles.child_dir(generation, "bundle")
        held.callback(bundle.close)
        bundle.exact_names({ARTIFACT_NAME, "manifest.json"}, "bundle")
        manifest_file = bundle.read_file("manifest.json", "manifest")
        held.callback(manifest_file.close)
        manifest = _decode_canonical(manifest_file.data, MANIFEST_SCHEMA, "manifest")
        artifact_file = bundle.read_file(ARTIFACT_NAME, "artifact")
        held.callback(artifact_file.close)
        if after_read is not None:
            after_read("artifact")
        if _sha256(manifest_file.data) != manifest_hash:
            raise _Held("receipt-manifest-digest-conflict")
        if (
            set(manifest) != {"artifact", "authority", "generation", "schema"}
            or not _zero_authority(manifest["authority"])
            or manifest["generation"] != generation
        ):
            raise _Held("manifest-binding-invalid")
        artifact = manifest["artifact"]
        if not isinstance(artifact, dict) or set(artifact) != {"name", "sha256", "size"} or artifact.get("name") != ARTIFACT_NAME:
            raise _Held("manifest-artifact-invalid")
        if _sha256(artifact_file.data) != artifact_hash:
            raise _Held("artifact-digest-conflict")
        if artifact.get("size") != len(artifact_file.data) or _hex(artifact.get("sha256"), "manifest-artifact-sha256") != artifact_hash:
            raise _Held("manifest-artifact-digest-conflict")

        # Final mutable work is leaf-to-root.  Nothing occurs after the root chain check.
        for held_file, label in ((artifact_file, "artifact"), (manifest_file, "manifest"), (receipt_file, "receipt")):
            held_file.reattest(label)
        for held_dir, label in ((bundle, "bundle"), (bundles, "bundles"), (receipts, "receipts")):
            held_dir.reattest(label)
        root.reattest_chain()
        if after_read is not None:
            after_read("terminal-root-checked")
        handoff = {
            "schema": HANDOFF_SCHEMA,
            "generation": generation,
            "artifact_sha256": artifact_hash,
            "manifest_sha256": manifest_hash,
            "review_status": "review-required",
            "read_linearization": "HELD_FD_BYTES_AT_VALIDATION",
            "canonical_path_current_after_return_claimed": False,
            "authority": dict(AUTHORITY),
        }
        return _terminal_rewalk(root, generation, receipt_file, receipts, manifest_file, artifact_file, bundles, bundle, handoff)


def load_handoff(root: Path, generation: str, *, _after_read: Callable[[str], None] | None = None) -> Result:
    """Load one completed publication as metadata-only, review-required work."""
    try:
        return Result("ready", "review-required", _load(root, generation, _after_read))
    except _Held as error:
        return Result("held", error.reason)
    except OSError:
        return Result("held", "load-io-failed")


def publish(root: Path, artifact: bytes) -> Result:
    """Create an immutable synthetic publication or return a named fail-closed hold."""
    if not isinstance(artifact, bytes) or not artifact or len(artifact) > MAX_BYTES:
        return Result("held", "artifact-input-invalid")
    generation = _sha256(artifact)
    manifest_bytes = _canonical(_manifest(generation, artifact))
    receipt_bytes = _canonical(_receipt(generation, manifest_bytes, generation))
    try:
        with ExitStack() as held:
            root_hold = _HeldRoot.open(root)
            held.callback(root_hold.close)
            root_dir = root_hold.as_dir()
            bundles = _ensure_dir(root_dir, "bundles", "bundles")
            held.callback(bundles.close)
            receipts = _ensure_dir(root_dir, "receipts", "receipts")
            held.callback(receipts.close)
            try:
                bundle = _mkdir(bundles, generation, "bundle")
            except _Held as error:
                if error.reason != "bundle-already-exists":
                    raise
                loaded = load_handoff(root, generation)
                if loaded.status == "ready":
                    return Result("replayed", "exact-replay", loaded.handoff)
                return Result("held", "conflicting-or-partial-existing-publication")
            held.callback(bundle.close)
            _write_new(bundle, ARTIFACT_NAME, artifact, "artifact")
            _write_new(bundle, "manifest.json", manifest_bytes, "manifest")
            os.fsync(bundle.fd)
            try:
                _write_new(receipts, f"{generation}.receipt.json", receipt_bytes, "receipt")
            except _Held as error:
                if error.reason != "receipt-already-exists":
                    raise
                loaded = load_handoff(root, generation)
                if loaded.status == "ready":
                    return Result("replayed", "exact-replay", loaded.handoff)
                return Result("held", "conflicting-existing-receipt")
            os.fsync(receipts.fd)
            # Publication changed this root's directory generation. The loader
            # acquires a fresh root for terminal re-attestation.
            loaded = load_handoff(root, generation)
            if loaded.status != "ready":
                return Result("held", f"publication-verification-{loaded.reason}")
            return Result("published", "receipt-last-published", loaded.handoff)
    except _Held as error:
        return Result("held", error.reason)
    except OSError:
        return Result("held", "publication-io-failed")
