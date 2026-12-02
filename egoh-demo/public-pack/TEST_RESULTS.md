# Operator handoff test record

The local acceptance suite exercises the checked-in Python reference against synthetic inputs. From the repository root, run

```bash
cd egoh-demo
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests.test_egoh_demo
```

The [21 test cases](../tests/test_egoh_demo.py) cover accepted and rejected observations, decisions before and after the freshness window, exact replay, journaling conflicts and validation of the journal path. The full [repository test run](../../README.md#run-the-checks) also reproduces the example below.

## Exact example command

```bash
cd egoh-demo
PYTHONDONTWRITEBYTECODE=1 python3 run_demo.py --scenario valid-review --as-of 2026-07-31T12:01:00+00:00 --expect-decision review-required
```

The result is `review-required` and every external-effect counter is zero. The CLI always writes its journal inside a temporary directory and
does not accept an output-path argument. The checked-in [redacted handoff](example-valid-review.handoff.json)
and [one-event journal](example-valid-review.journal.jsonl) are generated from
the synthetic `valid-review` fixture.

## Verify the checked-in artifacts

```bash
cd egoh-demo/public-pack
sha256sum -c FIXTURES.sha256
python3 -m json.tool example-valid-review.handoff.json >/dev/null
PYTHONPATH=.. python3 -B -c 'from pathlib import Path; from egoh_demo import JournalOwner, read_journal; assert len(read_journal(JournalOwner(Path.cwd()).journal("example-valid-review.journal.jsonl"))) == 1; print("journal: OK")'
```
