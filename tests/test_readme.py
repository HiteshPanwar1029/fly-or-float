import json

from flyfloat import ROOT


def test_readme_matches_results():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    r = json.loads((ROOT / "reports" / "results.json").read_text())
    be = {b["product"]: b for b in r["break_even"]}
    m, f = r["moved_line"], r["forecast"]
    for claim in (
        f"${be['Mice']['extra_cost_per_unit']:.2f} more", f"{be['Mice']['p_lost_sale']:.0%} chance", f"needs **{be['Keyboards']['p_lost_sale']:.0%}**",
        f"worth ${be['Mice']['value_per_kg']:.0f} a kilo", f"worth ${be['Keyboards']['value_per_kg']:.0f}.", f"about {be['Mice']['co2_air']:.1f} kg",
        f"about ${m['line_now']:.0f} a kilo", f"${m['rate_paid']:.2f} a kilo", f"line at ${m['line_then']:.0f}",
        f"from {m['below_then_t'] / m['flown_t']:.0%} to {m['below_now_t'] / m['flown_t']:.0%}",
        f"{r['sorting']['lanes']} product and country pairs", f"correlation {r['sorting']['spearman']:.2f}",
        f"flew {r['tariff_pause']['headsets_pp'] * 100:.0f} points more", f"{r['tariff_pause']['other_windows']} other four-month windows",
        f"{f['model_mae_pp']:.1f} points", f"gets {f['avg_12m_mae_pp']:.1f}", f"{r['dataset']['rows']:,} rows",
    ):
        assert claim in text, claim
    assert r["tariff_pause"]["as_large"] == 0
