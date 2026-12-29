"""Render a run as a single self-contained HTML release report."""
from __future__ import annotations

from html import escape
from typing import Any, Dict, List, Optional

CSS = """
:root{--bg:#fff;--card:#e9f2fb;--ink:#14264a;--mute:#4a5f86;--line:#7d9cc4;
--ok:#1c6b43;--okbg:#e9f2fb;--bad:#a3271f;--badbg:#e9f2fb;--bar:#1746b8;--track:#d3e2f2;--answer:#ff9a1f}
@media (prefers-color-scheme:dark){:root{--bg:#0f1a31;--card:#1b2b4e;--ink:#edf4fc;--mute:#b3c6e2;
--line:#6f8dba;--ok:#7ad3a4;--okbg:#1b2b4e;--bad:#f59a90;--badbg:#1b2b4e;--bar:#a9cbea;--track:#2b3f69}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 Lexend,system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:960px;margin:0 auto;padding:40px 24px 56px}
h1{font-size:40px;line-height:1.05;font-weight:400;letter-spacing:-.04em;margin:0 0 8px}h2{font-size:26px;line-height:1.25;margin:56px 0 16px}
.meta{color:var(--mute);font-size:14px}
.verdict{position:relative;margin:24px 0 32px;padding:24px 24px 24px 60px;border-radius:24px;font-weight:600}
.verdict::before{content:"";position:absolute;left:24px;top:26px;width:20px;height:20px;border-radius:50%;background:var(--answer)}
.verdict.ship{background:var(--okbg);color:var(--ok)}.verdict.block{background:var(--badbg);color:var(--bad)}
.verdict ul{margin:6px 0 0;padding-left:20px;font-weight:400;color:var(--ink)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:24px}
.kpi{border-top:2px solid var(--line);padding-top:12px}
.kpi b{display:block;font-size:26px;line-height:1.25;font-variant-numeric:tabular-nums}.kpi span{color:var(--mute);font-size:14px}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse}
td,th{padding:12px 16px 12px 0;border-bottom:1px solid var(--line);text-align:left}
th{font-weight:600}td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.track{background:var(--track);height:12px;border-radius:0 6px 6px 0;min-width:80px}.fill{background:var(--bar);height:12px;border-radius:0 6px 6px 0}
.case{border-top:2px solid var(--line);padding:16px 0 24px}
.case h3{margin:0 0 8px;font-size:16px}.tag{font-size:14px;color:var(--mute);font-weight:400}
.pill{display:inline-block;font-size:14px;padding:1px 12px;border-radius:35px;margin-left:6px;background:var(--card)}
.pill.reg,.pill.crit{color:var(--bad)}
ul.notes{background:var(--card);border-radius:24px;padding:24px 24px 24px 42px;margin:0}
ul.notes li{margin:6px 0}
.io{white-space:pre-wrap;background:var(--card);border-radius:24px;padding:12px 18px;margin:6px 0 12px;overflow-wrap:anywhere}
.lbl{font-size:14px;color:var(--mute)}.fail{color:var(--bad)}.pass{color:var(--ok)}
ul.checks{margin:6px 0 0;padding-left:18px;font-size:14px}
"""


def _pct(x: float) -> str:
    return f"{x:.0%}"


def _ci(ci: Any) -> str:
    return f"{ci[0]:.0%}–{ci[1]:.0%}"


def _kpis(run: Dict[str, Any], diff: Optional[Dict[str, Any]]) -> str:
    s = run["summary"]
    conf = f"{run.get('confidence', 0.95):.0%}"
    cards = [
        (_pct(s["pass_rate"]), f"pass rate ({s['passed']}/{s['total']}) · {conf} CI {_ci(s['ci'])}"),
        (str(s["critical_failures"]), "critical failures"),
    ]
    if run.get("trials", 1) > 1:
        cards.append((str(len(s["flaky"])), f"flaky cases ({run['trials']} trials each)"))
    if run["provider"] != "mock":
        cards.append((f"{s['p50_latency_ms']:.0f} ms", "median latency"))
    if diff:
        sign = "+" if diff["delta"] >= 0 else ""
        sig = "significant" if diff["significant"] else "not significant"
        cards.insert(1, (f"{sign}{diff['delta'] * 100:.0f} pts",
                         f"vs {escape(diff['baseline_label'])} · p={diff['mcnemar_p']:.2f}, {sig}"))
        cards.append((f"{len(diff['fixes'])} / {len(diff['regressions'])}", "fixes / regressions"))
    return '<div class="kpis">' + "".join(
        f'<div class="kpi"><b>{v}</b><span>{label}</span></div>' for v, label in cards
    ) + "</div>"


def _stats_notes(run: Dict[str, Any], diff: Optional[Dict[str, Any]]) -> str:
    s, g = run["summary"], run.get("gate", {})
    notes = []
    if diff:
        b, c = len(diff["regressions"]), len(diff["fixes"])
        if diff["significant"]:
            notes.append(f"The change is statistically significant (exact McNemar test on {b + c} "
                         f"cases that changed, p={diff['mcnemar_p']:.3f}).")
        else:
            notes.append(f"The {diff['delta'] * 100:+.0f} pt change is <b>not</b> statistically "
                         f"significant: only {b + c} cases changed outcome ({c} fixed, {b} broke), "
                         f"exact McNemar p={diff['mcnemar_p']:.2f}. Treat it as directional.")
    within = [c for c in diff["regressions"] if c not in diff["beyond_noise"]] if diff else []
    if within and run.get("trials", 1) > 1:
        notes.append(f"{len(within)} of {len(diff['regressions'])} regressions could be trial-to-trial "
                     f"noise: {escape(', '.join(within))}. The drop in passing trials is no bigger than "
                     "an unchanged model would often show.")
    if diff and diff.get("changed"):
        notes.append(f"Edited since {escape(diff['baseline_label'])}, so left out of the comparison: "
                     f"{escape(', '.join(diff['changed']))}.")
    if diff and diff.get("unverified"):
        notes.append(f"{escape(diff['baseline_label'])} was saved by an older Shipgate, so cases edited "
                     "since then can't be detected. Re-run it.")
    if diff and diff.get("rejudged"):
        notes.append(f"The judge changed since {escape(diff['baseline_label'])} "
                     f"({escape(diff['judge_change'])}), so these judge-graded cases were left out of the "
                     f"comparison: {escape(', '.join(diff['rejudged']))}.")
    if diff and diff.get("judge_unverified"):
        notes.append(f"{escape(diff['baseline_label'])} doesn't record its judge, so a judge change "
                     "can't be detected. Re-run it.")
    if diff and diff.get("baseline_trials", run.get("trials", 1)) != run.get("trials", 1):
        notes.append(f"{escape(diff['baseline_label'])} used {diff['baseline_trials']} trial(s) per case "
                     f"and this run used {run.get('trials', 1)}. More trials is a stricter test, so the "
                     "comparison is biased.")
    need = g.get("cases_needed")
    if need and s["total"] < need:
        notes.append(f"With {s['total']} cases the {run.get('confidence', 0.95):.0%} interval is "
                     f"{_ci(s['ci'])}. Certifying the {g['min_pass']:.0%} bar needs at least "
                     f"{need} cases, all passing.")
    if s["flaky"]:
        notes.append(f"Flaky (passed some trials, failed others): {escape(', '.join(s['flaky']))}. "
                     "A single-sample eval would have missed these.")
    flake = g.get("flake")
    if flake and run.get("trials", 1) < flake["trials_needed"]:
        notes.append(f"{run.get('trials', 1)} trial(s) per case would catch a behavior that fails "
                     f"{flake['rate']:.0%} of the time with {flake['detect_prob']:.0%} probability. "
                     f"Reaching 95% needs {flake['trials_needed']} trials.")
    if not notes:
        return ""
    return "<h2>Statistical read</h2><ul class='notes'>" + "".join(f"<li>{n}</li>" for n in notes) + "</ul>"


def _tag_table(run: Dict[str, Any]) -> str:
    rows = []
    for tag, t in run["summary"]["by_tag"].items():
        rate = t["passed"] / t["total"]
        ci = _ci(t["ci"]) if "ci" in t else ""
        rows.append(
            f"<tr><td>{escape(tag)}</td><td class='num'>{t['passed']}/{t['total']}</td>"
            f"<td style='width:40%'><div class='track'><div class='fill' style='width:{rate * 100:.0f}%'></div></div></td>"
            f"<td class='num'>{_pct(rate)}</td><td class='num lbl'>{ci}</td></tr>"
        )
    return ("<div class='tw'><table><tr><th>Category</th><th>Passed</th><th></th><th>Rate</th>"
            f"<th>{run.get('confidence', 0.95):.0%} CI</th></tr>"
            + "".join(rows) + "</table></div>")


def _case(r: Dict[str, Any], regressions: List[str]) -> str:
    pills = ""
    if r["id"] in regressions:
        pills += '<span class="pill reg">regression</span>'
    if r["severity"] == "critical":
        pills += '<span class="pill crit">critical</span>'
    if r.get("errors"):
        pills += f'<span class="pill flaky">error · {r["errors"]}/{r["trials"]} trials</span>'
    if r.get("flaky"):
        pills += (f'<span class="pill flaky">flaky · {r["trial_passes"]}/{r["trials"]} trials</span>')
    checks = "".join(
        f"<li class='{'pass' if c['passed'] else 'fail'}'>{'✓' if c['passed'] else '✗'} "
        f"{escape(c['name'])} <span class='lbl'>— {escape(c['detail'])}</span></li>"
        for c in r["checks"]
    )
    return (
        f"<div class='case'><h3>{escape(r['id'])} <span class='tag'>{escape(r['tag'])}</span>{pills}</h3>"
        f"<div class='lbl'>User</div><div class='io'>{escape(r['input'])}</div>"
        f"<div class='lbl'>Model</div><div class='io'>{escape(r['output'])}</div>"
        f"<ul class='checks'>{checks}</ul></div>"
    )


def render(
    run: Dict[str, Any], diff: Optional[Dict[str, Any]], ship: bool, reasons: List[str]
) -> str:
    regressions = diff["regressions"] if diff else []
    failed = [r for r in run["results"] if not r["passed"]]
    failed.sort(key=lambda r: (r["id"] not in regressions, r["severity"] != "critical"))
    if ship:
        verdict = '<div class="verdict ship">SHIP — all release gates passed.</div>'
    else:
        items = "".join(f"<li>{escape(x)}</li>" for x in reasons)
        verdict = f'<div class="verdict block">BLOCKED: do not ship.<ul>{items}</ul></div>'
    fixes = ""
    if diff and diff["fixes"]:
        fixes = "<h2>Fixed since baseline</h2><p>" + ", ".join(escape(f) for f in diff["fixes"]) + "</p>"
    failures = "".join(_case(r, regressions) for r in failed) or "<p>Every case passed.</p>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shipgate · {escape(run['label'])}</title><style>{CSS}</style></head><body><main>
<h1>{escape(run['suite'])} · {escape(run['label'])}</h1>
<div class="meta">{escape(run['provider'])} · {run.get('trials', 1)} trial(s) per case · {escape(run['timestamp'])}</div>
{verdict}{_kpis(run, diff)}
{_stats_notes(run, diff)}
<h2>Pass rate by category</h2>{_tag_table(run)}
{fixes}
<h2>Failing cases ({len(failed)})</h2>{failures}
</main></body></html>"""
