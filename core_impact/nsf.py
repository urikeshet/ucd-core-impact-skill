"""NSF awards held by core users as lead PI (NSF Award API), ported from core-grants-reporter.

Same name and institution matching as NIH. Same fixed rule as NIH: an award counts only if it was
active (startDate to expDate) on a date its holder ordered from the core inside the window.
NSF gives one obligated total per award, not per year, so the dollars are always the whole award
obligated to date, whatever the NIH dollar rule."""
import sys

import pandas as pd

from . import inputs
from .names import name_match, org_match, parse_pi

NSF = "https://api.nsf.gov/services/v1/awards.json"
FIELDS = ["id", "title", "awardeeName", "startDate", "expDate", "fundsObligatedAmt", "piLastName", "piFirstName",
          "agency"]
COLS = ["core_user"] + FIELDS + ["first_use_in_award", "last_use_in_award"]
DOLLAR_RULE = "whole_award"
DOLLAR_RULE_TEXT = ("NSF dollars are the whole award obligated to date: NSF gives one total per award, not per year.")


def run(cfg, client, users, order_dates=None):
    """users: frame with pi, institution, institution_confirmed (inputs.users). Only users whose institution
    is confirmed are searched, as for NIH. order_dates: {PI key: order dates in the window}
    (inputs.order_dates). Returns (awards frame, summary dict)."""
    od = inputs.order_dates(cfg) if order_dates is None else order_dates
    rows, failed = [], []
    for n, r in enumerate(users.itertuples()):
        last, first = parse_pi(r.pi)
        inst = str(getattr(r, "institution", "") or "").strip()
        if not first or not inst or not bool(getattr(r, "institution_confirmed", False)):
            continue
        res = client.get_json(NSF, {"pdPIName": f"{last}, {first}", "rpp": 25, "printFields": ",".join(FIELDS)},
                              pause=0.5)
        if res is None:
            failed.append(r.pi)
            continue
        for x in (res.get("response") or {}).get("award") or []:
            if (x.get("agency") == "NSF" and name_match(last, first, x.get("piLastName", ""), x.get("piFirstName", ""))
                    and org_match(inst, x.get("awardeeName", ""))):
                rows.append({"core_user": r.pi, **{k: x.get(k) for k in FIELDS}})
        if n and n % 25 == 0:
            print(f"  NSF {n}/{len(users)}", file=sys.stderr, flush=True)
    d = pd.DataFrame(rows, columns=COLS)
    not_active = 0
    if len(d):
        d["startDate"] = pd.to_datetime(d.startDate, errors="coerce")
        d["expDate"] = pd.to_datetime(d.expDate, errors="coerce")
        d["fundsObligatedAmt"] = pd.to_numeric(d.fundsObligatedAmt, errors="coerce").fillna(0)
        d = d[(d.expDate >= pd.Timestamp(cfg.start)) & (d.startDate <= pd.Timestamp(cfg.end))]
        used = [[t for t in od.get(inputs._key(u), []) if (pd.isna(s) or t >= s) and (pd.isna(e) or t <= e)]
                for u, s, e in zip(d.core_user, d.startDate, d.expDate)]
        d = d.assign(first_use_in_award=[min(x).date() if x else None for x in used],
                     last_use_in_award=[max(x).date() if x else None for x in used])
        ok = pd.Series([bool(x) for x in used], index=d.index, dtype=bool)
        not_active = int(d[~ok & ~d.id.isin(set(d[ok].id))].id.nunique())
        d = d[ok].drop_duplicates("id")
    summary = {"awards": int(len(d)), "core_users": int(d.core_user.nunique()) if len(d) else 0,
               "obligated_total": round(float(d.fundsObligatedAmt.sum())) if len(d) else 0,
               "not_active_when_used": not_active, "dollar_rule": DOLLAR_RULE, "dollar_rule_text": DOLLAR_RULE_TEXT}
    if failed:
        summary["lookup_failed"] = failed
    return d.reset_index(drop=True), summary
