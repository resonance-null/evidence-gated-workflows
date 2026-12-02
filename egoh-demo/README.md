# Evidence-gated operator handoff

A local Python example that decides whether a supplied observation can reach a human reviewer. A valid observation yields `review-required`. The output contains a receipt and zero external effects.

The caller supplies a synthetic observation, including whether it found a candidate form. The example checks the record and records the decision in a single-process JSONL journal. An `OwnedJournal` confines writes to an existing directory owned by the caller. See the [storage and integration limits](public-pack/LIMITS.md).

## Run

```bash
python3 -m unittest -v tests.test_egoh_demo
python3 run_demo.py --scenario valid-review --as-of 2026-07-31T12:01:00+00:00 --expect-decision review-required
```

Run both commands from `egoh-demo/`. The first exercises validation, timing, replay and journal handling. The second prints the redacted handoff for a valid observation.

The checked-in fixture has a fixed observation time. Use the example's explicit
evaluation time to replay it. In one journal, an exact repeat reuses the prior
event, including its reason. A hold without a verified digest can coexist with
a later review, and two different verified digests for one scenario conflict.

## Proof pack

The [test record](public-pack/TEST_RESULTS.md) gives the commands to verify the fixtures, their SHA-256 checksums, the [redacted handoff](public-pack/example-valid-review.handoff.json) and its [journal entry](public-pack/example-valid-review.journal.jsonl).
