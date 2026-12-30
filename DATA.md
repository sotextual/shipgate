# Dataset and recorded evidence

## Provenance

The tau-bench conversations were published by the benchmark authors; Trace replayed the conversations, and Shipgate consumes those recorded outcomes. See examples/tau_retail/README.md and the bundled tau-bench license.

Source commit: `022dc294a5ee5c4d0eaafe0914da95cb1739ba7b`. The [manifest](data-manifest.json) records exact bytes, SHA-256 digests, and record counts. The source commit identifies where the files came from; it is not a claim that the original data collection is reproducible.

| File | Role | Records |
| --- | --- | ---: |
| `examples/tau_retail/suite.json` | 85 task release-gate suite | 85 |
| `examples/tau_retail/gpt-4o.json` | Recorded baseline replay | 85 |
| `examples/tau_retail/claude-3.5-sonnet.json` | Recorded candidate replay | 85 |
| `examples/tau_retail/policy.txt` | Policy used by the suite | — |

## Verify locally

No network, API key, or model calls are required (Python 3.12).

```sh
python tools/verify_snapshot.py
python tools/check_dataset.py
python -m unittest discover -s tools -p 'test_verify_snapshot.py' -v
```

The integrity workflow executes these commands on pushes and pull requests. All 85 suite case IDs are unique and match both replay maps; each baseline task has four samples and each candidate task has eight.

## Interpretation

These are offline replay files, not fresh model responses. The candidate has eight recorded samples per task and the baseline has four; the example compares four trials. Samples from repeated tasks must not be described as independent tasks.

## Changes to evidence

Treat this snapshot as a versioned baseline. Do not overwrite recorded results to improve a metric. For a new collection or evaluation, record the upstream version, collection rules, split policy, configuration, seed where applicable, and metric definition. Use a new versioned location, add a separate manifest, and document the comparison and its limitations. Review any data or manifest changes together; a digest verifies identity, not accuracy or licensing.
