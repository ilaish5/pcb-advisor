"""
Compare what the BOM costs per board at each supplier, from the stored checks.

    python scripts/skills/compare_prices.py <project>

Reads supply-log.jsonl (through the derived BOM); it does not query anyone. If a
number is old, run check_availability first. A line nobody stocks is reported,
not priced at zero.

Each supplier also carries `lines`: every priced line with its `qty`, `unit_price`, `line_cost` and
`share_pct` of that supplier's `cost_per_board`. The shares are computed here (they add up to 100);
a percentage or a total said in a reply must be one of these numbers, never mental arithmetic.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import oscompat  # noqa: E402
import store     # noqa: E402


def compare(project):
    lines = store.bom(project, write=False)
    out = []
    for supplier in store.SUPPLIERS:
        cost, missing, unchecked, checked_at, priced = 0.0, [], [], "", []
        for l in lines:
            q = store.qty(l)
            if not q:
                continue
            s = (l.get("supply") or {}).get(supplier)
            if s is None:
                unchecked.append(l["key"])
            elif s.get("unit_price") is not None and (s.get("stock") or 0) >= q:
                cost += s["unit_price"] * q
                priced.append({"key": l["key"], "qty": q, "unit_price": s["unit_price"],
                               "line_cost": round(s["unit_price"] * q, 4)})
                checked_at = max(checked_at, s.get("checked_at") or "")
            else:
                missing.append(l["key"])
        for p in priced:
            p["share_pct"] = round(100.0 * p["line_cost"] / cost, 1) if cost else None
        out.append({"supplier": supplier, "cost_per_board": round(cost, 4), "lines": priced, "missing": missing,
                    "not_checked": unchecked, "checked_at": checked_at or None})
    return {"qty_break": 10, "suppliers": out}


if __name__ == "__main__":
    oscompat.utf8_stdio()
    print(json.dumps(compare(sys.argv[1] if len(sys.argv) > 1 else "demo"), ensure_ascii=False, indent=2))
