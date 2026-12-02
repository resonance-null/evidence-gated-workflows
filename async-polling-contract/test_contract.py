from __future__ import annotations

import json
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from contract import FakeComfyUI, PollConfig, PollingController, StatusStore
from demo import main as run_demo


class TickClock:
    def __init__(self, ticks: list[int]) -> None:
        self.ticks = iter(ticks)

    def __call__(self) -> int:
        return next(self.ticks)


class PollingContractTests(unittest.TestCase):
    def controller(self, clock=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "status.json"
        return PollingController(FakeComfyUI(), StatusStore(path), PollConfig(max_attempts=4, base_backoff_seconds=2, timeout_seconds=10), clock), path

    def test_poll_limits_require_positive_integers(self) -> None:
        for field in ("max_attempts", "base_backoff_seconds", "timeout_seconds"):
            for value in (0, -1, True, 1.5, float("nan"), float("inf")):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    PollConfig(**{field: value})

    def test_complete_persists_and_reuses_fingerprint(self) -> None:
        controller, path = self.controller()
        first = controller.submit_and_poll("same-input", ["queued", "running", "complete"])
        second = controller.submit_and_poll("same-input", ["complete"])
        self.assertEqual(first["state"], "complete")
        self.assertEqual(first["retry_delays_seconds"], [2, 4])
        self.assertTrue(second["reused_submission"])
        self.assertEqual(second["prompt_id"], first["prompt_id"])
        stored = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(stored["same-input"]["state"], "complete")

    def test_output_identifiers_from_a_complete_reply_are_persisted(self) -> None:
        controller, path = self.controller()
        outputs = ["generated-1.png", "generated-2.png"]
        result = controller.submit_and_poll("reply", [{"state": "complete", "outputs": outputs}])
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["outputs"], outputs)
        self.assertIsNot(result["outputs"], outputs)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["reply"], result)

    def test_invalid_poll_response_crashes_and_persists_without_retry(self) -> None:
        invalid_responses = [
            {}, {"state": []}, {"state": "unknown"}, {"state": "complete"},
            *({"state": "complete", "outputs": outputs} for outputs in (
                [], None, "generated.png", [""], ["   "], [False], [{}],
            )),
        ]
        for response in invalid_responses:
            with self.subTest(response=response):
                controller, path = self.controller()
                result = controller.submit_and_poll("invalid", ["queued", response, "complete"])
                self.assertEqual((result["state"], result["attempts"], result["outputs"]), ("crashed", 2, []))
                self.assertEqual(result["history"][-1], {"attempt": 2, "state": "invalid_response"})
                self.assertEqual(result["retry_delays_seconds"], [2])
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["invalid"], result)

    def test_transport_crashes_are_bounded_with_exponential_backoff(self) -> None:
        controller, _ = self.controller()
        result = controller.submit_and_poll("crash", ["transport_crash"])
        self.assertEqual(result["state"], "crashed")
        self.assertEqual(result["attempts"], 4)
        self.assertEqual(result["retry_delays_seconds"], [2, 4, 8])

    def test_unknown_id_is_a_terminal_failure(self) -> None:
        controller, _ = self.controller()
        prompt_id, _ = controller.service.submit("known", ["queued"])
        del controller.service._by_id[prompt_id]
        result = controller.submit_and_poll("known", ["queued"])
        self.assertEqual(result["state"], "unknown_id")
        self.assertEqual(result["attempts"], 1)

    def test_timeout_stops_before_a_poll(self) -> None:
        controller, _ = self.controller(TickClock([0, 10]))
        result = controller.submit_and_poll("slow", ["queued"])
        self.assertEqual(result["state"], "timed_out")
        self.assertEqual(result["attempts"], 0)

    def test_explicit_upstream_failure_is_not_retried(self) -> None:
        controller, _ = self.controller()
        result = controller.submit_and_poll("failed", ["failed"])
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["retry_delays_seconds"], [])

    def test_demo_uses_ephemeral_status_store(self) -> None:
        stale_status = Path(__file__).resolve().parent / "demo-status.json"
        self.assertFalse(stale_status.exists())
        output = io.StringIO()
        with redirect_stdout(output):
            run_demo()
        self.assertFalse(stale_status.exists())
        result = json.loads(output.getvalue())
        self.assertEqual(result["state"], "complete")


if __name__ == "__main__":
    unittest.main(verbosity=2)
