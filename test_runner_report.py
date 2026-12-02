from __future__ import annotations

import errno
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import run_proof


TREE_SHA256 = "a" * 64
MANIFEST_BYTES = json.dumps({"tree_sha256": TREE_SHA256}).encode("utf-8")


class ProofRunnerReportTest(unittest.TestCase):
    def invoke(self, steps, *argv: str, manifest: bytes | None = MANIFEST_BYTES) -> tuple[int, str]:
        output = io.StringIO()
        fixture_steps = tuple((run_proof.ROOT / directory, tuple(args)) for directory, *args in steps)
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / "manifest.json"
            if manifest is not None:
                manifest_path.write_bytes(manifest)
            with (
                patch.object(run_proof, "PROOF_STEPS", fixture_steps),
                patch.object(run_proof, "MANIFEST", manifest_path),
                redirect_stdout(output),
            ):
                exit_code = run_proof.main(list(argv))
        return exit_code, output.getvalue()

    def test_json_success_records_subprocesses_in_order(self) -> None:
        steps = (
            (".", "-c", "print('child output')"),
            ("evidence-gate", "-c", "import sys; sys.stderr.write('child diagnostic')"),
        )
        exit_code, output = self.invoke(steps, "--json")
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output), {
            "schema": "evidence-gated-workflows-proof-run-v1",
            "status": "pass",
            "manifest_tree_sha256": TREE_SHA256,
            "steps": [
                {"directory": directory, "command": ["python3", *args], "status": "pass", "exit_code": 0}
                for directory, *args in steps
            ],
        })

    def test_json_failure_reports_child_error_and_stops(self) -> None:
        failing_code = (
            "import sys; from pathlib import Path; "
            "print('FAIL: synthetic test', file=sys.stderr); "
            "print('x' * 1600, file=sys.stderr); "
            "print('missing fixture under ' + str(Path.cwd()), file=sys.stderr); sys.exit(7)"
        )
        steps = ((".", "-c", "pass"), (".", "-c", failing_code), (".", "-c", "pass"))
        exit_code, output = self.invoke(steps, "--json")
        report = json.loads(output)
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["status"], "fail")
        self.assertIsNone(report["manifest_tree_sha256"])
        self.assertEqual([step["status"] for step in report["steps"]], ["pass", "fail"])
        failed = report["steps"][-1]
        self.assertEqual(failed["command"], ["python3", "-c", failing_code])
        self.assertEqual(failed["exit_code"], 7)
        self.assertIn("FAIL: synthetic test", failed["diagnostic"])
        self.assertIn("missing fixture under .", failed["diagnostic"])
        self.assertLessEqual(len(failed["diagnostic"]), 1200)
        self.assertNotIn(str(run_proof.ROOT), output)

    def test_json_launch_failure_is_a_failed_step(self) -> None:
        steps = ((".", "-c", "pass"),)
        error = FileNotFoundError(errno.ENOENT, "Python unavailable", str(run_proof.ROOT / "python"))
        with patch.object(run_proof.subprocess, "run", side_effect=error):
            exit_code, output = self.invoke(steps, "--json")
        report = json.loads(output)
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["status"], "fail")
        self.assertIsNone(report["manifest_tree_sha256"])
        self.assertIsNone(report["steps"][0]["exit_code"])
        self.assertIn("Python unavailable", report["steps"][0]["diagnostic"])
        self.assertNotIn(str(run_proof.ROOT), output)

    def test_missing_or_malformed_manifest_never_verifies_tree(self) -> None:
        for manifest in (None, b"{", b'{"tree_sha256":"invalid"}', b"[" * 2000):
            with self.subTest(manifest=manifest):
                exit_code, output = self.invoke(((".", "-c", "pass"),), "--json", manifest=manifest)
                report = json.loads(output)
                self.assertEqual(exit_code, 1)
                self.assertEqual(report["status"], "fail")
                self.assertIsNone(report["manifest_tree_sha256"])
                self.assertEqual(report["steps"][0]["status"], "pass")
                self.assertIn("manifest unavailable or malformed", report["diagnostic"])

    def test_changed_manifest_bytes_invalidate_report_even_with_same_tree_hash(self) -> None:
        snapshots = [(MANIFEST_BYTES, TREE_SHA256), (MANIFEST_BYTES + b"\n", TREE_SHA256)]
        with patch.object(run_proof, "manifest_snapshot", side_effect=snapshots):
            exit_code, output = self.invoke(((".", "-c", "pass"),), "--json")
        report = json.loads(output)
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["status"], "fail")
        self.assertIsNone(report["manifest_tree_sha256"])
        self.assertIn("manifest changed", report["diagnostic"])

    def test_default_prints_human_progress_and_success_banner(self) -> None:
        exit_code, output = self.invoke(((".", "-c", "pass"),))
        self.assertEqual(exit_code, 0)
        self.assertIn(f"==> {run_proof.ROOT.name}: -c pass", output)
        self.assertTrue(output.endswith("ALL PUBLIC PROOFS PASSED\n"))


if __name__ == "__main__":
    unittest.main()
