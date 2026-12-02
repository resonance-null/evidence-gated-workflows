#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "egoh-demo" / "public-pack" / "PUBLICATION_MANIFEST.json"
REPORT_SCHEMA = "evidence-gated-workflows-proof-run-v1"
PROOF_STEPS = (
    (ROOT, ("-m", "unittest", "-v", "test_publication_candidate.py", "test_runner_report.py")),
    (ROOT / "evidence-gate", ("-m", "unittest", "discover", "-s", "tests", "-v")),
    (ROOT / "evidence-gate", ("scripts/stress.py", "--iterations", "1000")),
    (ROOT / "async-polling-contract", ("-m", "unittest", "-v")),
    (ROOT / "async-polling-contract", ("demo.py",)),
    (ROOT / "operating-core-demo", ("-m", "unittest", "-v", "tests.test_operating_core_demo")),
    (ROOT / "operating-core-demo", ("run_demo.py",)),
    (ROOT / "immutable-artifact-handoff-demo", ("-m", "unittest", "discover", "-s", "tests", "-v")),
    (ROOT / "immutable-artifact-handoff-demo", ("run_demo.py",)),
    (ROOT / "agent-action-admission-demo", ("-m", "unittest", "discover", "-s", "tests", "-v")),
    (ROOT / "agent-action-admission-demo", ("run_demo.py",)),
    (ROOT / "bounded-rag-review", ("-m", "unittest", "-v", "test_bounded_rag_review.py")),
    (ROOT / "bounded-rag-review", ("run_demo.py",)),
    (ROOT / "egoh-demo", ("-m", "unittest", "-v", "tests.test_egoh_demo")),
    (
        ROOT / "egoh-demo",
        (
            "run_demo.py",
            "--scenario",
            "valid-review",
            "--as-of",
            "2026-07-31T12:01:00+00:00",
            "--expect-decision",
            "review-required",
        ),
    ),
)


def run(cwd: Path, *args: str, capture: bool = False) -> subprocess.CompletedProcess[str]:
    if not capture:
        print(f"\n==> {cwd.name}: {' '.join(args)}", flush=True)
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, *args],
        cwd=cwd,
        env=environment,
        check=not capture,
        capture_output=capture,
        text=True,
        errors="replace",
    )


def short_diagnostic(output: str) -> str:
    output = output.replace(str(ROOT), ".").replace(os.path.expanduser("~"), "~")
    limit = 1200
    tail = output[-limit:]
    test_failure = next((line for line in output.splitlines() if line.startswith(("FAIL:", "ERROR:"))), "")[:240]
    if test_failure and test_failure not in tail:
        separator = "\n...\n"
        tail = test_failure + separator + output[-(limit - len(test_failure) - len(separator)):]
    return tail or "Subprocess exited without output"


def manifest_snapshot() -> tuple[bytes, str] | None:
    try:
        raw = MANIFEST.read_bytes()
        payload = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return None
    tree = payload.get("tree_sha256") if isinstance(payload, dict) else None
    if isinstance(tree, str) and re.fullmatch(r"[0-9a-f]{64}", tree):
        return raw, tree
    return None


def run_report() -> int:
    manifest_before = manifest_snapshot()
    steps = []
    status = "pass"
    for cwd, arguments in PROOF_STEPS:
        step: dict[str, object] = {
            "directory": cwd.relative_to(ROOT).as_posix(),
            "command": ["python3", *arguments],
        }
        try:
            result = run(cwd, *arguments, capture=True)
        except OSError as error:
            exit_code = None
            diagnostic = f"Could not start subprocess: {error.strerror or type(error).__name__}"
        else:
            exit_code = result.returncode
            diagnostic = result.stderr.strip() or result.stdout.strip()
        if exit_code != 0:
            status = "fail"
            step["diagnostic"] = short_diagnostic(diagnostic)
        step.update(status=status, exit_code=exit_code)
        steps.append(step)
        if status == "fail":
            break
    report: dict[str, object] = {
        "schema": REPORT_SCHEMA,
        "status": status,
        "manifest_tree_sha256": None,
        "steps": steps,
    }
    if status == "pass":
        if manifest_before is None:
            report.update(status="fail", diagnostic="Publication manifest unavailable or malformed before the run")
        elif manifest_snapshot() != manifest_before:
            report.update(status="fail", diagnostic="Publication manifest changed or became unavailable during the run")
        else:
            report["manifest_tree_sha256"] = manifest_before[1]
    print(json.dumps(report))
    return 0 if report["status"] == "pass" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the public proof suite.")
    parser.add_argument("--json", action="store_true", help="Emit one structured run report.")
    if parser.parse_args(argv).json:
        return run_report()
    for cwd, arguments in PROOF_STEPS:
        run(cwd, *arguments)
    print("\nALL PUBLIC PROOFS PASSED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
