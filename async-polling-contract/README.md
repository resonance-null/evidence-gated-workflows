# Fake ComfyUI async polling contract

Small, standard-library-only evidence for a proposed **n8n → async image worker
→ poll → persist** control loop.  It is local and deterministic.

```bash
cd async-polling-contract
python3 -m unittest -v
python3 demo.py
```

The first command exercises the contract. The second prints the receipt as JSON
and cleans up the temporary directory used for its status store.

## Contract proved

1. A fingerprint is idempotent: repeat submission returns the original fake
   prompt id.
2. Status is persisted by fingerprint after every terminal outcome.
3. Polls have a hard attempt ceiling, an injected-clock deadline, and planned
   exponential backoff. Limits are positive integers. The demo records delays
   and uses a fixed clock for deterministic replay.
4. It fails closed for an unknown prompt id, an upstream crash, an explicit
   upstream failure, and a deadline timeout.
5. A `complete` reply requires a nonempty list of output identifiers. An
   invalid poll reply persists as `crashed` with `invalid_response` in history.

## Deliberate limits

- `FakeComfyUI` is not ComfyUI and makes no HTTP calls.
- There is no n8n installation or workflow JSON: claiming import compatibility
  without validating against a specific n8n version and real endpoint schema
  would be false.
- Backoff delays are a controller contract, not a live scheduler guarantee.
- This does not prove GPU execution, ComfyUI custom nodes, image quality, or
  production credentials/secrets handling.
