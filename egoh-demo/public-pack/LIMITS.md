# Scope of the operator handoff

This reference evaluates supplied synthetic observations. A passing observation produces a redacted record for human review. The example runs locally with the Python standard library.

## Journal and replay

One process owns the JSONL file. The writer requires an `OwnedJournal` beneath an existing caller-owned directory and rejects raw paths, traversal and symlink targets. Hashes let the reader check the links between entries. Concurrent writers, independent signatures and tamper-resistant storage require a different storage design.

## External effects

The example has no provider connection, browser session, credential or delivery interface. The fixture contains synthetic metadata. The scenario result records the following effect counters and flag. Its handoff record also includes the external-action flag.

```text
network_calls=0
browser_writes=0
provider_mutations=0
submissions=0
payments=0
external_action=false
```

A production integration would need to authenticate the reviewer, enforce their authority, and confirm the outcome with the provider. The [acceptance suite](../tests/test_egoh_demo.py) exercises the local contract.
