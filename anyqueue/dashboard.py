"""Generate a self-contained aggregate report from the evaluator's JSON."""

from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STYLE = """
* {box-sizing:border-box}
body {background:#f5f7fb; color:#16253d; margin:0; font:16px/1.48 system-ui,sans-serif}
main,header {max-width:1152px; margin:auto; padding:0 clamp(16px,4vw,48px)}
header {display:flex; align-items:center; justify-content:space-between; padding-block:24px;
        border-bottom:1px solid #d6dee9; font-size:1.25rem; letter-spacing:-.04em}
header strong {display:flex; gap:10px; align-items:center}
svg {width:32px; height:32px}
h1,h2,h3,p,dl,dd {margin:0}
h1 {font-size:clamp(2rem,4vw,3.15rem); line-height:1.15; letter-spacing:-.05em; margin:32px 0 10px}
h2 {letter-spacing:-.03em; font-size:1.4rem; margin:28px 0 6px}
h3 {font-size:1.12rem; letter-spacing:-.02em}
p,dt,small {color:#485e77}
small,dt {font-size:.875rem}
.tag {background:#e2ebfd; color:#224795; padding:5px 11px; border-radius:20px;
      font-size:.8rem; letter-spacing:.01em; font-weight:600}
.grid {display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin:18px 0 24px}
article,details {border:1px solid #d9e0ea; border-radius:16px; padding:20px; background:white}
article {font-variant-numeric:tabular-nums}
article b {display:block; font-size:2rem; line-height:1.3; letter-spacing:-.04em; margin:5px 0}
.lead {background:#163267; color:white; border-color:#163267}
.lead small {color:#dce8ff}
.bar {height:11px; background:#e7edf3; border-radius:12px; overflow:hidden; margin:7px 0 13px}
.bar span {display:block; height:100%; background:#067763; border-radius:inherit}
.line {display:flex; justify-content:space-between; gap:6px; margin-top:14px}
dl {display:grid; grid-template-columns:auto auto; gap:7px 5px;
    border-top:1px solid #e1e7ef; padding-top:12px}
dd {text-align:right; font-size:.875rem; font-weight:600}
summary {cursor:pointer; font-weight:650}
details p {margin-top:12px}
footer {padding:22px 0 36px}
a {color:#184a9f; text-underline-offset:3px}
@media(max-width:930px){.grid{grid-template-columns:1fr; gap:10px} article {padding:16px}}
"""


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _pack_card(pack):
    r, s, t = pack["router"], pack["single_tier"], pack["time_saved"]
    flags = r["policy_flags"]
    rate = _pct(r["review_rate"])
    return f"""<article>
<h3>{html.escape(pack["display_name"])}</h3>
<div class="line"><small>{r["review_items"]:,} of {r["items"]:,} for review</small><strong>{rate}</strong></div>
<div aria-hidden="true" class="bar"><span style="width:{rate}"></span></div>
<dl>
<dt>First pass accuracy</dt><dd>{_pct(s["classification_accuracy"])}</dd>
<dt>Router accuracy</dt><dd>{_pct(r["classification_accuracy"])}</dd>
<dt>Priority accuracy</dt><dd>{_pct(r["priority_accuracy"])}</dd>
<dt>Flag precision / recall</dt><dd>{flags["precision"]:.2f} / {flags["recall"]:.2f}</dd>
<dt>Second pass</dt><dd>{_pct(r["escalation_rate"])}</dd>
<dt>Est. cost per item</dt><dd>${r["cost_per_item_usd"]:.6f}</dd>
<dt>Est. hours saved</dt><dd>{t["hours_saved"]:.2f}</dd>
</dl>
</article>"""


def build_dashboard(results_path=None, out_path=None):
    results_path = Path(results_path) if results_path else ROOT / "eval" / "results.json"
    out_path = Path(out_path) if out_path else ROOT / "dashboard" / "index.html"
    results = json.loads(results_path.read_text(encoding="utf-8"))
    overall, assumptions = results["overall"], results["assumptions"]
    router, single = overall["router"], overall["single_tier"]
    reviewed = sum(p["router"]["review_items"] for p in results["packs"])
    cards = "\n".join(_pack_card(p) for p in results["packs"])
    manual = ", ".join(
        f"{html.escape(name)} {minutes:g} min"
        for name, minutes in assumptions["manual_baseline_minutes_per_item_by_pack"].items()
    )
    rates = assumptions["cost_model_usd_per_item"]
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AnyQueue | Routing report</title>
<style>{STYLE}</style>
</head>
<body>
<header><strong><svg aria-hidden="true" viewBox="0 0 32 32">
<rect width="32" height="32" fill="#163267" rx="9"/>
<path d="M8 10h16M8 16h12M8 22h6" stroke="white" stroke-width="3" stroke-linecap="round"/>
<circle cx="23" cy="22" r="3" fill="#6de1bd"/></svg>AnyQueue</strong>
<span class="tag">Synthetic data</span></header>
<main>
<h1>Which items need a human?</h1>
<p>The router uses a second set of rules when the first pass is uncertain.
A policy flag or low final confidence sends an item to review. Both passes use fixed rules.</p>
<div class="grid">
<article class="lead"><strong>Sent to review</strong><b>{reviewed:,} / {router["items"]:,}</b>
<small>{_pct(router["review_rate"])} of all items</small></article>
<article><strong>Category accuracy</strong><b>{_pct(router["classification_accuracy"])}</b>
<small>{_pct(single["classification_accuracy"])} with the first pass alone</small></article>
<article><strong>Priority accuracy</strong><b>{_pct(router["priority_accuracy"])}</b>
<small>{_pct(single["priority_accuracy"])} with the first pass alone</small></article>
</div>
<h2>Review rate by queue</h2>
<p>These examples share vocabulary with the rules. Accuracy includes items sent to review and may fall on unfamiliar text.</p>
<div class="grid">{cards}</div>
<details><summary>How the time and cost estimates work</summary>
<p>Manual sorting assumes {manual}. Each reviewed item still takes the full manual time.
Other items take {assumptions["oversight_minutes_per_auto_item"]:g} minutes of oversight.
The resulting {overall["hours_saved_total"]:.2f} hours saved are an estimate.</p>
<p>Illustrative prices of ${rates["cheap_tier"]:.4f} for the first pass plus ${rates["strong_tier"]:.4f}
for each second pass yield ${router["cost_per_item_usd"]:.6f} per item on average.
The local evaluator makes no paid calls.</p></details>
<footer><small>Built from <code>eval/results.json</code> ·
<a href="https://github.com/phatcobra/anyqueue-ai">View code and reproduce results</a></small></footer>
</main>
</body></html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {out_path}")
    return out_path


if __name__ == "__main__":
    build_dashboard()
