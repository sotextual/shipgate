# A release decision on real agent runs

85 customer service tasks from [tau-bench](https://github.com/sierra-research/tau-bench), run by GPT-4o (4 times each) and Claude 3.5 Sonnet (8 times each). tau-bench published the conversations. [Trace](https://github.com/sotextual/trace) replayed them and recorded whether each run reached the right outcome and broke any state rule, such as changing an order in the wrong status. The files are replays, so they run offline and cost nothing.

Would replacing GPT-4o with Claude 3.5 Sonnet be a safe release?

```bash
E=examples/tau_retail
shipgate run $E/suite.json --prompt $E/policy.txt --mock $E/gpt-4o.json --trials 4 --label gpt-4o
shipgate run $E/suite.json --prompt $E/policy.txt --mock $E/claude-3.5-sonnet.json --trials 4 \
  --label claude-3.5-sonnet --baseline runs/gpt-4o.json
```

```
  pass rate   53% (45/85), 95% CI [42%, 63%]
  vs gpt-4o   +15 pts · 18 fixed · 5 regressed · McNemar p=0.011 (significant)
  noise       5 of 5 regression(s) could be trial-to-trial noise: task-60, task-65, task-88, task-94, task-108
  verdict     BLOCKED
    - pass rate 53% is below the 85% bar
    - 5 regression(s) vs gpt-4o: task-60, task-65, task-88, task-94, task-108
```

Claude is better by more than chance explains, and still far below the 85% bar: it gets all four tries right on only 53% of tasks.

## Comparing an agent with itself

`python3 examples/tau_retail/self_check.py` splits Claude's eight runs into a "baseline" and a "release" of four, in all 70 ways. The agent is the same on both sides, so every block is a false alarm.

| | Blocked when nothing changed | Blocks a real downgrade (Claude to GPT-4o) |
|---|---:|---|
| `--regression-test any` (default) | 70 of 70 | yes |
| `--regression-test noise` | 9 of 70 | yes |

An unchanged agent shows 9.2 "regressions" on average here, because tasks it sometimes fails flip between splits. The 70 splits reuse the same eight runs, so read 9 of 70 as an estimate for this agent and suite.

`suite.json`, `policy.txt` and the task descriptions come from tau-bench, under its [MIT license](LICENSE-tau-bench).
