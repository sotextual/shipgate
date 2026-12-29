"""How often does the gate block a release that changed nothing?

Claude 3.5 Sonnet ran each task eight times. Every way of splitting those runs into a "baseline"
and a "release" of four compares the agent with itself, so any block is a false alarm.

    python3 examples/tau_retail/self_check.py
"""
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from shipgate.runner import compare, gate, summarize  # noqa: E402


def load(agent):
    with open(os.path.join(HERE, f"{agent}.json")) as f:
        data = json.load(f)
    return {case: [s["output"] == "outcome: correct\nrules broken: none" for s in entry["samples"]]
            for case, entry in data.items()}


def as_run(label, passes, trials):
    """A Shipgate run made from the chosen trials of each case."""
    results = []
    for case, ok in passes.items():
        n = sum(ok[t] for t in trials)
        results.append({"id": case, "tag": "retail", "severity": "normal", "fingerprint": "same",
                        "judged": False, "trials": len(trials), "trial_passes": n,
                        "passed": n == len(trials), "flaky": 0 < n < len(trials), "errors": 0,
                        "latency_ms": 0.0})
    return {"label": label, "trials": len(trials), "confidence": 0.95, "results": results,
            "summary": summarize(results)}


def blocked(new, old, test):
    # Only the comparison is under test here, so the pass-rate bar is out of the way.
    return not gate(new, compare(new, old), 0.01, regression_test=test)[0]


def self_check():
    claude, splits = load("claude-3.5-sonnet"), list(itertools.combinations(range(8), 4))
    counts, regressions = {"any": 0, "noise": 0}, []
    for first in splits:
        old = as_run("before", claude, first)
        new = as_run("after", claude, [t for t in range(8) if t not in first])
        regressions.append(len(compare(new, old)["regressions"]))
        for test in counts:
            counts[test] += blocked(new, old, test)
    return {"splits": len(splits), "mean_regressions": sum(regressions) / len(splits), "blocked": counts}


def real_downgrade():
    """Going back from Claude to GPT-4o really is worse, so both tests should block it."""
    claude, gpt = as_run("claude", load("claude-3.5-sonnet"), range(4)), as_run("gpt", load("gpt-4o"), range(4))
    return {test: blocked(gpt, claude, test) for test in ("any", "noise")}


if __name__ == "__main__":
    print(json.dumps({"nothing_changed": self_check(), "real_downgrade_blocked": real_downgrade()}, indent=2))
