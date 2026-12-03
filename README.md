<img align="right" src="docs/assets/resonance-null.jpg" alt="Resonance Null Ø" width="72" height="72">

# Evidence-gated Workflows

[Українською](README.uk.md) · [Resonance Null](https://resonance-null.github.io/) · [Test runs](https://github.com/resonance-null/evidence-gated-workflows/actions/workflows/proof.yml)

An agent has the account status, but the record that sets the policy limit is missing. Can it prepare a draft? This repository answers that question in code. Seven small Python examples cover evidence checks, retries and the handoff to a reviewer. They use synthetic inputs and local effects.

## Reproduce one decision

From the repository root, run the missing-record example at its recorded time.

```sh
python3 evidence-gate/src/evidence_gate.py --input evidence-gate/fixtures/missing.json --as-of 2026-07-30T12:00:00Z
```

| Input at that time | Decision | Reason returned by the program |
| --- | --- | --- |
| [Both required records](evidence-gate/fixtures/clean.json) | `draft` | `EVIDENCE_COMPLETE` |
| [Policy limit missing](evidence-gate/fixtures/missing.json) | `hold` | `EVIDENCE_NOT_ADMISSIBLE` |
| [Both records, financial risk flag](evidence-gate/fixtures/risk.json) | `escalate` | `HUMAN_AUTHORITY_REQUIRED` |

All three return `external_action_authorized: false`. A draft can be inspected. A reviewer still owns the decision to act.

## Run the checks

Use a Git checkout on Linux with **Python 3.12 and Node 24.14.0**, as in CI. Both runtimes use their standard libraries. No package install, API key or model download is needed.

```sh
python3 run_proof.py                            # readable output
python3 run_proof.py --json > proof-report.json  # same suite, one local JSON file
```

Both commands exit nonzero on failure. The JSON report lists the steps that ran and the first failure if a check stops. A passing report includes `manifest_tree_sha256`, the file-set hash from the verified [publication manifest](egoh-demo/public-pack/PUBLICATION_MANIFEST.json). The [example handoff](egoh-demo/public-pack/example-valid-review.handoff.json) shows the record a reviewer receives.

## Find the relevant example

| If you need to… | Start here |
| --- | --- |
| Decide whether the available records support a draft | [Evidence gate](evidence-gate/README.md) |
| Track an operation across retries and timeouts | [Async polling](async-polling-contract/README.md) |
| Follow one case from intake through local processing to review | [Composed workflow](operating-core-demo/README.md) |
| Record a review decision and replay the same observation | [Operator handoff](egoh-demo/README.md) |
| Check that a receipt belongs to the exact bytes being read | [Immutable artifact handoff](immutable-artifact-handoff-demo/README.md) |
| Check a proposed tool action against a local simulator | [Agent action admission](agent-action-admission-demo/README.md) |
| Trace lexical matches to source hashes (`local-context-review-ready`) | [Bounded local-context review](bounded-rag-review/README.md) |

The examples run locally with test data. They do not authenticate a human, call a provider or establish production safety. [Scope and limits](egoh-demo/public-pack/LIMITS.md) · [Optional browser demo](https://resonance-null.github.io/evidence-gated-workflows/#failure-traces) · [MIT license](LICENSE).
