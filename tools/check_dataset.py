"""Validate structural relationships in the recorded evidence."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

directory = ROOT / "examples/tau_retail"
cases = json.loads((directory / "suite.json").read_text())["cases"]
ids = [case["id"] for case in cases]
if len(ids) != len(set(ids)):
    raise SystemExit("duplicate suite case ID")
for name, expected in (("gpt-4o", 4), ("claude-3.5-sonnet", 8)):
    replay = json.loads((directory / (name + ".json")).read_text())
    if set(replay) != set(ids):
        raise SystemExit(f"{name}: replay case IDs do not match the suite")
    if any(len(value["samples"]) != expected for value in replay.values()):
        raise SystemExit(f"{name}: unexpected number of samples")
print(f"{len(ids)} matched tasks; four baseline and eight candidate samples each")
