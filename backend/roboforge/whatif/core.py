"""Re-scoring with the parity gate (design 9.3). Pure functions: inputs are DB copies, output is a dict that always
carries LABEL. Nothing here guesses: a missing/inf value or an unknown comparator gives None ("not re-scorable")."""

from __future__ import annotations

import json
import math
import re
from typing import Any

from .rules import Cond, FamilyRules

LABEL = "WHAT-IF, not a result"
Number = int | float


def _num(x: Any) -> float | None:
    if isinstance(x, bool) or not isinstance(x, int | float):
        return None
    return float(x) if math.isfinite(x) else None


def evaluate_cond(cmp: str, value: Any, thr: Any) -> bool | None:
    """True / False, or None when the inputs cannot be compared honestly."""
    if cmp == "==":
        if isinstance(value, bool) or isinstance(thr, bool):
            return value == thr if isinstance(value, bool) and isinstance(thr, bool) else None
        v, t = _num(value), _num(thr)
        return None if v is None or t is None else v == t
    v = _num(value)
    if v is None:
        return None
    if cmp == "in":
        if not (isinstance(thr, list) and len(thr) == 2):
            return None
        lo, hi = _num(thr[0]), _num(thr[1])
        return None if lo is None or hi is None or lo > hi else lo <= v <= hi
    t = _num(thr)
    if t is None:
        return None
    return {"<=": v <= t, "<": v < t, ">=": v >= t, ">": v > t}.get(cmp)


def _resolve(check_value: Any, path: str) -> Any:
    if path.startswith("re:"):
        if not isinstance(check_value, str):
            return None
        m = re.search(path[3:], check_value)
        try:
            return float(m.group(1)) if m else None
        except ValueError:
            return None
    cur = check_value
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _cond_row(check: str, check_value: Any, c: Cond, orig_th: dict, new_th: dict) -> dict:
    v = _resolve(check_value, c.value)
    sign = c.sign.get(check, 1)
    if sign != 1 and _num(v) is not None:
        v = v * sign
    return {
        "value_path": c.value,
        "value": v,
        "sign": sign,
        "cmp": c.cmp,
        "threshold": c.threshold,
        "original_threshold": orig_th.get(c.threshold),
        "whatif_threshold": new_th.get(c.threshold),
        "original_ok": evaluate_cond(c.cmp, v, orig_th.get(c.threshold)),
        "whatif_ok": evaluate_cond(c.cmp, v, new_th.get(c.threshold)),
    }


def _all(oks: list[bool | None]) -> bool | None:
    return None if any(o is None for o in oks) else all(oks)


def _verdict(passes: list[bool | None]) -> str | None:
    v = _all(passes)
    return None if v is None else ("PASS" if v else "FAIL")


def _changed(orig: dict, new: dict) -> dict:
    return {k: {"original": orig[k], "whatif": new[k]} for k in orig if new[k] != orig[k]}


def check_overrides(orig: dict, overrides: dict) -> dict:
    unknown = sorted(set(overrides) - set(orig))
    if unknown:
        raise ValueError(f"unknown threshold(s): {unknown}")
    return {**orig, **overrides}


def rescore_result_json(text: str, family: FamilyRules, overrides: dict) -> dict:
    """A3: humanoid* result.json with its own `thresholds` block, per-check `pass`, top-level `verdict`."""
    d = json.loads(text)
    orig_th = d.get("thresholds") or {}
    new_th = check_overrides(orig_th, overrides)
    failures: list[dict] = []
    items: list[dict] = []
    used: set[str] = set()
    for name, chk in (d.get("checks") or {}).items():
        original = chk.get("pass") if isinstance(chk, dict) else None
        if name in family.fixed:
            items.append(
                {
                    "key": name,
                    "status": "fixed",
                    "original": original,
                    "parity": original,
                    "rescored": original,
                    "conds": [],
                    "note": "no threshold involved: original verdict kept",
                }
            )
            continue
        rule = family.rule_for(name)
        if rule is None:
            failures.append({"item": name, "reason": f"no rule for check {name!r} in family {family.name}"})
            items.append(
                {
                    "key": name,
                    "status": "not_rescorable",
                    "original": original,
                    "parity": None,
                    "rescored": None,
                    "conds": [],
                    "note": "no rule",
                }
            )
            continue
        conds = [_cond_row(name, chk.get("value"), c, orig_th, new_th) for c in rule.conds]
        used |= {c.threshold for c in rule.conds}
        parity, rescored = _all([c["original_ok"] for c in conds]), _all([c["whatif_ok"] for c in conds])
        status = "rescored" if parity is not None and rescored is not None else "not_rescorable"
        if parity is None:
            failures.append({"item": name, "reason": "not re-scorable (missing, non-finite or non-numeric value)"})
        elif parity != original:
            failures.append(
                {"item": name, "reason": f"original pass={original}, re-scored with the original thresholds={parity}"}
            )
        items.append(
            {
                "key": name,
                "status": status,
                "original": original,
                "parity": parity,
                "rescored": rescored,
                "conds": conds,
            }
        )
    orig_verdict = d.get("verdict")
    parity_verdict = _verdict([i["parity"] for i in items])
    if orig_verdict not in ("PASS", "FAIL"):
        failures.append({"item": "verdict", "reason": f"original verdict {orig_verdict!r} is not PASS/FAIL"})
    elif parity_verdict != orig_verdict:
        failures.append({"item": "verdict", "reason": f"original {orig_verdict}, re-scored {parity_verdict}"})
    return _finish(items, failures, orig_verdict, orig_th, new_th, used, family=family.name)


def rescore_checks(rows: list[dict], verdict: str | None, overrides: dict) -> dict:
    """A1: gurdy4 check-table rows {key, name, value, threshold, ok, comparator}. Thresholds keyed by row key.

    A row is re-scorable only with numeric value + threshold, the original ok and a comparator inferred at import.
    The comparator was inferred FROM the original ok, so A1 parity is a consistency check, not independent proof."""
    orig_th = {r["key"]: r["threshold"] for r in rows}
    new_th = check_overrides(orig_th, overrides)
    failures, items = [], []
    for r in rows:
        if r["ok"] is None:
            reason = "no original verdict (ok column empty)"
        elif r["comparator"] is None:
            reason = "ambiguous comparator (value == threshold, or not inferable)"
        elif _num(r["value"]) is None or _num(r["threshold"]) is None:
            reason = "value or threshold missing / not finite"
        else:
            reason = None
        if reason:
            items.append(
                {
                    "key": r["key"],
                    "name": r["name"],
                    "status": "not_rescorable",
                    "original": r["ok"],
                    "parity": None,
                    "rescored": None,
                    "conds": [],
                    "note": reason,
                }
            )
            continue
        c = Cond(value="value", cmp=r["comparator"], threshold=r["key"])
        cond = _cond_row(r["name"], {"value": r["value"]}, c, orig_th, new_th)
        parity, rescored = cond["original_ok"], cond["whatif_ok"]
        if parity != r["ok"]:
            failures.append({"item": r["key"], "reason": f"original ok={r['ok']}, re-scored={parity}"})
        items.append(
            {
                "key": r["key"],
                "name": r["name"],
                "status": "rescored",
                "original": r["ok"],
                "parity": parity,
                "rescored": rescored,
                "conds": [cond],
            }
        )
    parity_verdict = _verdict([i["parity"] for i in items])
    if verdict in ("PASS", "FAIL") and parity_verdict is not None and parity_verdict != verdict:
        failures.append({"item": "verdict", "reason": f"original {verdict}, re-scored {parity_verdict}"})
    return _finish(items, failures, verdict, orig_th, new_th, set(orig_th), family=None)


def _finish(items, failures, orig_verdict, orig_th, new_th, used, family) -> dict:
    ok = not failures
    for i in items:
        if not ok:
            i["rescored"] = None  # parity failed: nothing of this run is re-scored
        i["flipped"] = i["rescored"] is not None and i["original"] is not None and i["rescored"] != i["original"]
    rescored_verdict = _verdict([i["rescored"] for i in items]) if ok else None
    return {
        "label": LABEL,
        "family": family,
        "parity": {"ok": ok, "failures": failures},
        "verdict": {"original": orig_verdict, "rescored": rescored_verdict},
        "thresholds": {k: {"original": orig_th[k], "whatif": new_th[k], "used": k in used} for k in orig_th},
        "changed": _changed(orig_th, new_th),
        "unused_thresholds": sorted(set(orig_th) - used),
        "items": items,
    }
