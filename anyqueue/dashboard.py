"""Static dashboard generation.

Reads eval/results.json and writes dashboard/index.html — a single
self-contained page (no external assets, no JavaScript frameworks)
with per-pack volumes, accuracy, review-queue stats, router cost
breakdown, and the time-saved estimate with its assumptions stated.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _pct(value):
    return f"{value * 100:.1f}%"


def build_dashboard(results_path=None, out_path=None):
    results_path = Path(results_path) if results_path else ROOT / "eval" / "results.json"
    out_path = Path(out_path) if out_path else ROOT / "dashboard" / "index.html"
    results = json.loads(results_path.read_text(encoding="utf-8"))

    rows = ""
    for pack in results["packs"]:
        r, s, t = pack["router"], pack["single_tier"], pack["time_saved"]
        rows += (
            "<tr>"
            f"<td>{html.escape(pack['display_name'])}</td>"
            f"<td>{r['items']}</td>"
            f"<td>{_pct(r['classification_accuracy'])}</td>"
            f"<td>{_pct(s['classification_accuracy'])}</td>"
            f"<td>{_pct(r['priority_accuracy'])}</td>"
            f"<td>{r['policy_flags']['precision']:.2f} / {r['policy_flags']['recall']:.2f}</td>"
            f"<td>{_pct(r['review_rate'])}</td>"
            f"<td>{_pct(r['escalation_rate'])}</td>"
            f"<td>${r['cost_per_item_usd']:.6f}</td>"
            f"<td>{t['hours_saved']}</td>"
            "</tr>"
        )
    o = results["overall"]
    assumptions = results["assumptions"]
    page = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>AnyQueue — Dashboard</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1a1a1a; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 0.45rem 0.6rem; text-align: left; }}
th {{ background: #f0f0f0; }}
.cards {{ display: flex; gap: 1rem; flex-wrap: wrap; margin: 1rem 0; }}
.card {{ border: 1px solid #ccc; border-radius: 8px; padding: 1rem; min-width: 180px; }}
.card b {{ font-size: 1.5rem; display: block; }}
</style></head>
<body>
<h1>AnyQueue — one rules engine, any inbox (fixed rules, not AI)</h1>
<p>Same engine code, three unrelated domain packs. All numbers on this page are
generated from <code>eval/results.json</code> by the eval harness — none are hand-entered.
Data is synthetic and generated deterministically by the repo's own generator.</p>
<div class="cards">
<div class="card"><b>{o['router']['items']}</b>items processed</div>
<div class="card"><b>{_pct(o['router']['classification_accuracy'])}</b>router classification accuracy</div>
<div class="card"><b>{_pct(o['single_tier']['classification_accuracy'])}</b>single-tier accuracy</div>
<div class="card"><b>{_pct(o['router']['review_rate'])}</b>sent to human review</div>
<div class="card"><b>{o['hours_saved_total']}h</b>estimated time saved</div>
<div class="card"><b>${o['router']['cost_per_item_usd']:.6f}</b>router cost per item</div>
</div>
<table>
<tr><th>Domain pack</th><th>Items</th><th>Router accuracy</th><th>Single-tier accuracy</th>
<th>Priority accuracy</th><th>Policy flags P / R</th><th>Review rate</th><th>Escalation rate</th>
<th>Cost / item</th><th>Hours saved</th></tr>
{rows}
</table>
<h2>Assumptions (stated, not hidden)</h2>
<ul>
<li>Manual baseline, minutes for a human to sort one item by hand, by pack:
{html.escape(json.dumps(assumptions['manual_baseline_minutes_per_item_by_pack']))}.</li>
<li>An auto-processed item still gets {assumptions['oversight_minutes_per_auto_item']} minutes of human oversight;
a review-queue item takes the full manual time. Time saved is the difference.</li>
<li>Cost model: cheap tier ${assumptions['cost_model_usd_per_item']['cheap_tier']} per item,
strong tier ${assumptions['cost_model_usd_per_item']['strong_tier']} per item — an illustrative
small-model vs large-model ratio. The shipped backends are deterministic and local, so the
real marginal cost of the demo itself is effectively zero.</li>
</ul>
</body></html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"wrote {out_path}")
    return out_path


if __name__ == "__main__":
    build_dashboard()
