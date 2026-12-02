from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import unittest
from pathlib import Path
from unittest import mock

from immutable_artifact_handoff import ARTIFACT_NAME, load_handoff, publish


def canonical_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class ImmutableArtifactHandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "root"
        self.root.mkdir()
        self.artifact = b'{"synthetic":"artifact"}'
        self.generation = hashlib.sha256(self.artifact).hexdigest()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _published(self) -> Path:
        result = publish(self.root, self.artifact)
        self.assertEqual((result.status, result.reason), ("published", "receipt-last-published"))
        return self.root / "bundles" / self.generation

    @contextmanager
    def _tracked_descriptors(self, open_failure: str | None = None):
        opened = {}
        actual_open = os.open

        def track_open(path, *args, **kwargs):
            if path == open_failure:
                raise OSError(errno.EIO, "fixture open error")
            fd = actual_open(path, *args, **kwargs)
            opened[fd] = path
            return fd

        try:
            with mock.patch("immutable_artifact_handoff.os.open", side_effect=track_open):
                yield opened
        finally:
            leaked = []
            for fd, path in opened.items():
                try:
                    os.fstat(fd)
                except OSError as error:
                    self.assertEqual(error.errno, errno.EBADF)
                else:
                    leaked.append(path)
                    os.close(fd)
            self.assertEqual(leaked, [])

    def test_receipt_last_metadata_only_review_handoff(self) -> None:
        self._published()
        result = load_handoff(self.root, self.generation)
        self.assertEqual((result.status, result.reason), ("ready", "review-required"))
        self.assertEqual(result.handoff["review_status"], "review-required")
        self.assertEqual(result.handoff["read_linearization"], "HELD_FD_BYTES_AT_VALIDATION")
        self.assertFalse(result.handoff["canonical_path_current_after_return_claimed"])
        self.assertEqual(result.handoff["authority"], {"network": False, "provider": False, "model": False, "deployment": False, "external_effect": False})
        self.assertNotIn("artifact", result.handoff)

    def test_post_validation_mutation_does_not_become_a_current_path_claim(self) -> None:
        bundle = self._published()
        original = bundle / ARTIFACT_NAME
        real_reattest = __import__("immutable_artifact_handoff")._HeldFile.reattest
        artifact_checks = 0

        def mutate_after_fresh_artifact(held_file, label):
            nonlocal artifact_checks
            real_reattest(held_file, label)
            if label == "artifact":
                artifact_checks += 1
                if artifact_checks == 2:
                    original.write_bytes(b'{"synthetic":"changed"}')

        with mock.patch(
            "immutable_artifact_handoff._HeldFile.reattest",
            new=mutate_after_fresh_artifact,
        ):
            result = load_handoff(self.root, self.generation)
        self.assertEqual((result.status, result.reason), ("ready", "review-required"))
        self.assertFalse(result.handoff["canonical_path_current_after_return_claimed"])
        self.assertEqual(load_handoff(self.root, self.generation).reason, "artifact-digest-conflict")

    def test_unrelated_ancestor_sibling_churn_does_not_false_hold(self) -> None:
        self._published()

        def add_unrelated_sibling(stage: str) -> None:
            if stage == "receipt":
                (self.root.parent / "unrelated-sibling").mkdir()

        result = load_handoff(self.root, self.generation, _after_read=add_unrelated_sibling)
        self.assertEqual((result.status, result.reason), ("ready", "review-required"))

    def test_missing_receipt_and_partial_publication_hold(self) -> None:
        bundle = self.root / "bundles" / self.generation
        bundle.mkdir(parents=True)
        (self.root / "receipts").mkdir()
        (bundle / ARTIFACT_NAME).write_bytes(self.artifact)
        (bundle / "manifest.json").write_bytes(b"{}")
        self.assertEqual(load_handoff(self.root, self.generation).reason, "receipt-missing")
        self.assertEqual(publish(self.root, self.artifact).reason, "conflicting-or-partial-existing-publication")
        self.assertFalse((self.root / "receipts" / f"{self.generation}.receipt.json").exists())

    def test_digest_conflict_holds(self) -> None:
        bundle = self._published()
        (bundle / ARTIFACT_NAME).write_bytes(b'{"synthetic":"changed"}')
        self.assertEqual(load_handoff(self.root, self.generation).reason, "artifact-digest-conflict")

    def test_receipt_digest_must_match_requested_generation(self) -> None:
        bundle = self._published()
        other_generation = hashlib.sha256(b'{"synthetic":"other"}').hexdigest()
        relabeled_bundle = bundle.rename(bundle.with_name(other_generation))
        manifest_path = relabeled_bundle / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["generation"] = other_generation
        manifest_bytes = canonical_bytes(manifest)
        manifest_path.write_bytes(manifest_bytes)
        receipts = self.root / "receipts"
        receipt = json.loads((receipts / f"{self.generation}.receipt.json").read_bytes())
        receipt["generation"] = other_generation
        receipt["bundle"] = f"bundles/{other_generation}"
        receipt["manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
        (receipts / f"{other_generation}.receipt.json").write_bytes(canonical_bytes(receipt))

        result = load_handoff(self.root, other_generation)
        self.assertEqual((result.status, result.reason), ("held", "receipt-artifact-generation-conflict"))
        self.assertIsNone(result.handoff)

    def test_receipt_and_manifest_require_literal_false_authority(self) -> None:
        bundle = self._published()
        manifest_path = bundle / "manifest.json"
        receipt_path = self.root / "receipts" / f"{self.generation}.receipt.json"
        manifest_bytes = manifest_path.read_bytes()
        receipt_bytes = receipt_path.read_bytes()
        for label in ("receipt", "manifest"):
            for value in (0, 0.0):
                with self.subTest(label=label, value=value):
                    manifest = json.loads(manifest_bytes)
                    receipt = json.loads(receipt_bytes)
                    document = receipt if label == "receipt" else manifest
                    document["authority"]["network"] = value
                    changed_manifest_bytes = canonical_bytes(manifest)
                    manifest_path.write_bytes(changed_manifest_bytes)
                    receipt["manifest_sha256"] = hashlib.sha256(changed_manifest_bytes).hexdigest()
                    receipt_path.write_bytes(canonical_bytes(receipt))

                    result = load_handoff(self.root, self.generation)
                    self.assertEqual((result.status, result.reason), ("held", f"{label}-binding-invalid"))
                    self.assertIsNone(result.handoff)

    def test_returned_authority_is_a_snapshot_for_each_handoff(self) -> None:
        published = publish(self.root, self.artifact)
        self.assertEqual(published.status, "published")
        authority = published.handoff["authority"]
        try:
            authority["network"] = True
            loaded = load_handoff(self.root, self.generation)
            self.assertEqual(loaded.status, "ready")
            self.assertIs(loaded.handoff["authority"]["network"], False)
            loaded.handoff["authority"]["provider"] = True
            replay = publish(self.root, self.artifact)
            self.assertEqual(replay.status, "replayed")
            self.assertIs(replay.handoff["authority"]["provider"], False)
        finally:
            authority["network"] = False

    def test_symlink_root_ancestor_and_leaf_hold(self) -> None:
        real = Path(self.temporary.name) / "real"
        real.mkdir()
        self.assertEqual(publish(real, self.artifact).status, "published")
        root_link = Path(self.temporary.name) / "root-link"
        root_link.symlink_to(real, target_is_directory=True)
        self.assertEqual(load_handoff(root_link, self.generation).reason, "root-ancestor-invalid")
        ancestor = Path(self.temporary.name) / "ancestor"
        ancestor.symlink_to(real, target_is_directory=True)
        self.assertEqual(load_handoff(ancestor / "child", self.generation).reason, "root-ancestor-invalid")
        receipt = real / "receipts" / f"{self.generation}.receipt.json"
        receipt.unlink()
        receipt.symlink_to(real / "bundles" / self.generation / "manifest.json")
        self.assertEqual(load_handoff(real, self.generation).reason, "receipt-leaf-invalid")

    def test_root_replaced_after_read_holds(self) -> None:
        self._published()
        def replace_root(stage: str) -> None:
            if stage == "receipt":
                moved = self.root.with_name("root-old")
                self.root.rename(moved)
                self.root.mkdir()
        result = load_handoff(self.root, self.generation, _after_read=replace_root)
        self.assertEqual(result.status, "held")
        self.assertIn(result.reason, {"bundles-directory-invalid", "root-or-ancestor-replaced"})

    def test_root_replaced_after_first_bundle_read_holds(self) -> None:
        self._published()
        def replace_root(stage: str) -> None:
            if stage == "artifact":
                moved = self.root.with_name("root-after-artifact")
                self.root.rename(moved)
                self.root.mkdir()
        result = load_handoff(self.root, self.generation, _after_read=replace_root)
        self.assertEqual(result.status, "held")

    def test_leaf_replaced_after_read_holds(self) -> None:
        bundle = self._published()
        def replace_leaf(stage: str) -> None:
            if stage == "artifact":
                artifact = bundle / ARTIFACT_NAME
                artifact.rename(bundle / "old-artifact")
                artifact.write_bytes(self.artifact)
        result = load_handoff(self.root, self.generation, _after_read=replace_leaf)
        self.assertEqual((result.status, result.reason), ("held", "artifact-leaf-replaced"))

    def test_same_byte_receipt_replaced_after_read_holds(self) -> None:
        self._published()
        receipt = self.root / "receipts" / f"{self.generation}.receipt.json"
        def replace_receipt(stage: str) -> None:
            if stage == "artifact":
                original = receipt.read_bytes()
                receipt.rename(receipt.with_suffix(".old"))
                receipt.write_bytes(original)
        result = load_handoff(self.root, self.generation, _after_read=replace_receipt)
        self.assertEqual((result.status, result.reason), ("held", "receipt-leaf-replaced"))

    def test_bundle_parent_replaced_after_read_holds(self) -> None:
        bundle = self._published()
        def replace_bundle(stage: str) -> None:
            if stage == "artifact":
                bundle.rename(bundle.with_name(f"{self.generation}-old"))
                bundle.mkdir()
        result = load_handoff(self.root, self.generation, _after_read=replace_bundle)
        self.assertEqual(result.status, "held")
        self.assertIn(result.reason, {"artifact-leaf-replaced", "manifest-leaf-replaced", "bundle-directory-replaced"})

    def test_terminal_rewalk_rejects_same_byte_bundle_clone_after_root_check(self) -> None:
        bundle = self._published()
        def replace_bundle(stage: str) -> None:
            if stage == "terminal-root-checked":
                original = bundle.with_name(f"{self.generation}-terminal-old")
                bundle.rename(original)
                shutil.copytree(original, bundle)
        result = load_handoff(self.root, self.generation, _after_read=replace_bundle)
        self.assertEqual(result.status, "held")
        self.assertIn(result.reason, {"artifact-leaf-replaced", "manifest-leaf-replaced", "bundle-directory-replaced"})

    def test_in_place_leaf_mutation_after_read_holds(self) -> None:
        bundle = self._published()
        def mutate_artifact(stage: str) -> None:
            if stage == "artifact":
                with (bundle / ARTIFACT_NAME).open("r+b") as stream:
                    stream.write(b"X")
                    stream.flush()
                    os.fsync(stream.fileno())
        result = load_handoff(self.root, self.generation, _after_read=mutate_artifact)
        self.assertEqual((result.status, result.reason), ("held", "artifact-leaf-mutated"))

    def test_exact_replay_is_idempotent(self) -> None:
        self._published()
        replay = publish(self.root, self.artifact)
        self.assertEqual((replay.status, replay.reason), ("replayed", "exact-replay"))
        self.assertEqual(replay.handoff["generation"], self.generation)

    def test_conflicting_existing_leaf_holds_without_overwrite(self) -> None:
        bundle = self.root / "bundles" / self.generation
        bundle.mkdir(parents=True)
        conflict = b'{"synthetic":"conflict"}'
        (bundle / ARTIFACT_NAME).write_bytes(conflict)
        original = (bundle / ARTIFACT_NAME).read_bytes()
        result = publish(self.root, self.artifact)
        self.assertEqual(result.reason, "conflicting-or-partial-existing-publication")
        self.assertEqual((bundle / ARTIFACT_NAME).read_bytes(), original)

    def test_strict_duplicate_missing_extra_and_reordered_receipts_hold(self) -> None:
        self._published()
        receipt = self.root / "receipts" / f"{self.generation}.receipt.json"
        receipt.write_bytes(b'{"schema":"immutable-artifact-receipt-v1","schema":"immutable-artifact-receipt-v1"}')
        self.assertEqual(load_handoff(self.root, self.generation).reason, "receipt-json-invalid")
        for mutation, expected in (
            (lambda value: {key: item for key, item in value.items() if key != "bundle"}, "receipt-keyset-invalid"),
            (lambda value: {**value, "unexpected": True}, "receipt-keyset-invalid"),
        ):
            root = Path(tempfile.mkdtemp(dir=self.temporary.name))
            published = publish(root, self.artifact)
            self.assertEqual(published.status, "published")
            path = root / "receipts" / f"{self.generation}.receipt.json"
            value = json.loads(path.read_text())
            path.write_bytes(json.dumps(mutation(value), sort_keys=True, separators=(",", ":")).encode())
            self.assertEqual(load_handoff(root, self.generation).reason, expected)
        root = Path(tempfile.mkdtemp(dir=self.temporary.name))
        self.assertEqual(publish(root, self.artifact).status, "published")
        path = root / "receipts" / f"{self.generation}.receipt.json"
        value = json.loads(path.read_text())
        path.write_bytes(json.dumps(dict(reversed(list(value.items()))), separators=(",", ":")).encode())
        self.assertEqual(load_handoff(root, self.generation).reason, "receipt-canonical-invalid")

    def test_missing_and_extra_bundle_members_hold(self) -> None:
        bundle = self._published()
        (bundle / "manifest.json").unlink()
        self.assertEqual(load_handoff(self.root, self.generation).reason, "bundle-name-set-conflict")
        other = Path(tempfile.mkdtemp(dir=self.temporary.name))
        self.assertEqual(publish(other, self.artifact).status, "published")
        (other / "bundles" / self.generation / "unexpected.json").write_text("synthetic")
        self.assertEqual(load_handoff(other, self.generation).reason, "bundle-name-set-conflict")

    def test_concurrent_publishers_leave_one_verifiable_receipt(self) -> None:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: publish(self.root, self.artifact), range(2)))
        self.assertEqual(sum(result.status == "published" for result in results), 1)
        self.assertTrue(all(result.status in {"published", "replayed", "held"} for result in results))
        self.assertEqual(load_handoff(self.root, self.generation).status, "ready")

    def test_invalid_source_never_creates_a_receipt(self) -> None:
        for invalid in (b"", b"x" * (128 * 1024 + 1)):
            result = publish(self.root, invalid)
            self.assertEqual((result.status, result.reason), ("held", "artifact-input-invalid"))
            self.assertFalse((self.root / "receipts").exists())

    def test_short_reads_are_completed_before_validation(self) -> None:
        self._published()
        actual_read = os.read
        def short_read(fd: int, amount: int) -> bytes:
            return actual_read(fd, max(1, amount // 7))
        with mock.patch("immutable_artifact_handoff.os.read", side_effect=short_read):
            self.assertEqual(load_handoff(self.root, self.generation).status, "ready")

    def test_load_closes_descriptors_on_root_directory_and_file_stat_errors(self) -> None:
        self._published()
        actual_fstat = os.fstat
        for name, occurrence, reason in (
            (self.root.name, 1, "root-ancestor-invalid"),
            (self.root.name, 2, "root-ancestor-invalid"),
            ("receipts", 1, "receipts-directory-invalid"),
            (f"{self.generation}.receipt.json", 2, "receipt-leaf-invalid"),
        ):
            with self.subTest(name=name, occurrence=occurrence), self._tracked_descriptors() as opened:
                seen = 0

                def fail_fstat(fd):
                    nonlocal seen
                    if opened.get(fd) == name:
                        seen += 1
                        if seen == occurrence:
                            raise OSError(errno.EIO, "fixture stat error")
                    return actual_fstat(fd)

                with mock.patch("immutable_artifact_handoff.os.fstat", side_effect=fail_fstat):
                    result = load_handoff(self.root, self.generation)
                self.assertEqual((result.status, result.reason), ("held", reason))
        self.assertEqual(load_handoff(self.root, self.generation).status, "ready")

    def test_load_closes_descriptors_on_read_errors_in_either_walk(self) -> None:
        self._published()
        actual_read = os.read
        for terminal in (False, True):
            with self.subTest(terminal=terminal), self._tracked_descriptors() as opened:
                in_terminal_walk = False

                def on_stage(stage):
                    nonlocal in_terminal_walk
                    in_terminal_walk = stage == "terminal-root-checked"

                def fail_read(fd, amount):
                    if opened.get(fd) == ARTIFACT_NAME and terminal == in_terminal_walk:
                        raise OSError(errno.EIO, "fixture read error")
                    return actual_read(fd, amount)

                with mock.patch("immutable_artifact_handoff.os.read", side_effect=fail_read):
                    result = load_handoff(self.root, self.generation, _after_read=on_stage)
                self.assertEqual((result.status, result.reason), ("held", "artifact-leaf-invalid"))
        self.assertEqual(load_handoff(self.root, self.generation).status, "ready")

    def test_root_open_error_holds(self) -> None:
        with self._tracked_descriptors(open_failure="/"):
            result = load_handoff(self.root, self.generation)
        self.assertEqual((result.status, result.reason), ("held", "root-ancestor-invalid"))

    def test_publish_closes_bundles_if_receipts_cannot_open(self) -> None:
        (self.root / "bundles").mkdir()
        (self.root / "receipts").mkdir()
        with self._tracked_descriptors(open_failure="receipts"):
            result = publish(self.root, self.artifact)
        self.assertEqual((result.status, result.reason), ("held", "receipts-directory-invalid"))
        self.assertEqual(list((self.root / "bundles").iterdir()), [])
        self.assertEqual(publish(self.root, self.artifact).status, "published")

    def test_write_error_closes_descriptors_before_any_receipt(self) -> None:
        with self._tracked_descriptors(), mock.patch(
            "immutable_artifact_handoff.os.write", side_effect=OSError(errno.EIO, "fixture write error")
        ):
            result = publish(self.root, self.artifact)
        self.assertEqual((result.status, result.reason), ("held", "artifact-write-failed"))
        self.assertEqual(load_handoff(self.root, self.generation).reason, "receipt-missing")


if __name__ == "__main__":
    unittest.main()
