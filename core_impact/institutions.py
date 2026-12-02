"""institutions.csv: each PI's institution, which the user confirms before grants are counted.

Columns: group, institution, source, confirmed. A row with confirmed = Y is never changed, and a row
the user wrote by hand (a source this module does not write) is kept as it is. For other rows:
  1. affiliation is the home campus           -> cfg.home_institution, 'home campus', Y
  2. a PPMS usage report names the institution -> that value, 'PPMS usage report', Y
  3. otherwise the most common awardee among RePORTER records that list the PI -> 'RePORTER guess', N
     (the email domain of an EXTERNAL billing account is appended to the source as a hint)
  4. nothing found -> '', 'unknown', N
"""
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from . import inputs
from .names import name_match, org_match

COLS = ["group", "institution", "source", "confirmed"]
HOME_AFFILIATIONS = {"uc davis", "ucd"}
AUTO_SOURCES = ("home campus", "PPMS usage report", "RePORTER guess", "unknown")
LOOKBACK_YEARS = 6


def path(cfg):
    return Path(cfg.folder) / inputs.INSTITUTIONS


def is_home(affiliation, home_institution):
    a = str(affiliation or "").strip()
    return a.casefold() in HOME_AFFILIATIONS or (bool(a) and org_match(home_institution, a))


def _yes(v):
    return str(v).strip().upper() in ("Y", "YES", "TRUE", "1")


def _domains(cfg):
    """PI key -> most common email domain on 'EXTERNAL - name@domain' billing accounts."""
    try:
        d = inputs.orders(cfg)
    except SystemExit:
        return {}
    out = {}
    for k, g in d.assign(k=d.pi.map(inputs._key)).groupby("k"):
        doms = [m.group(1).lower() for s in g.fin_account.astype(str)
                for m in [re.search(r"EXTERNAL.*?@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", s, re.I)] if m]
        if doms:
            out[k] = Counter(doms).most_common(1)[0][0]
    return out


def guess(client, last, first, today=None):
    """Most common awardee organisation on recent RePORTER records that really list this PI, or ''."""
    today = today or date.today()
    since = date(today.year - LOOKBACK_YEARS, today.month, min(today.day, 28)).isoformat()
    res = client.projects({"pi_names": [{"last_name": last, "first_name": first}],
                           "project_end_date": {"from_date": since, "to_date": "2050-12-31"},
                           "exclude_subprojects": True})
    if res is None:
        return None
    seen, count, latest = set(), Counter(), {}
    for p in res:
        if not any(name_match(last, first, x.get("last_name", ""), x.get("first_name", ""))
                   for x in (p.get("principal_investigators") or [])):
            continue
        org = ((p.get("organization") or {}).get("org_name") or "").strip()
        grant = p.get("core_project_num") or p.get("appl_id")
        if not org or (org, grant) in seen:
            continue
        seen.add((org, grant))
        count[org] += 1                                   # one vote per grant, not per fiscal year
        latest[org] = max(latest.get(org, 0), p.get("fiscal_year") or 0)
    if not count:
        return ""
    return max(count, key=lambda o: (count[o], latest[o]))


def run(cfg, client):
    users = inputs.users(cfg, windowed=False)
    users = users[users["first"].astype(str) != ""]          # accounts and emails are not people
    p = path(cfg)
    old = pd.read_csv(p, dtype=str).fillna("") if p.exists() else pd.DataFrame(columns=COLS)
    for c in COLS:
        if c not in old.columns:
            old[c] = ""
    rows = {inputs._key(r["group"]): dict(r) for r in old[COLS].to_dict("records")}
    order = list(rows)
    domains = None
    n = 0
    for u in users.itertuples():
        k = inputs._key(u.pi)
        cur = rows.get(k)
        if cur is None:
            cur = {"group": u.pi, "institution": "", "source": "", "confirmed": "N"}
            rows[k] = cur
            order.append(k)
        if _yes(cur["confirmed"]):
            continue
        src, inst = str(cur["source"]).strip(), str(cur["institution"]).strip()
        # we only ever write an institution with these sources; anything else was typed by the user
        if (inst and not src.startswith(AUTO_SOURCES[:3])) or (src and not src.startswith(AUTO_SOURCES)):
            continue
        if is_home(u.affiliation, cfg.home_institution):
            cur.update(institution=cfg.home_institution, source="home campus", confirmed="Y")
            continue
        hint = str(u.institution_hint or "").strip()
        if hint and hint.lower() != "nan":
            cur.update(institution=hint, source="PPMS usage report", confirmed="Y")
            continue
        if inst:
            continue                                         # proposed earlier, awaiting the user
        if client is None:
            continue
        if domains is None:
            domains = _domains(cfg)
        n += 1
        if n % 25 == 0:
            print(f"  institutions: RePORTER lookup {n}", file=sys.stderr, flush=True)
        g = guess(client, u.last, u.first)
        dom = domains.get(k, "")
        tail = f" (email domain {dom})" if dom else ""
        if g:
            cur.update(institution=g, source="RePORTER guess" + tail, confirmed="N")
        else:
            cur.update(institution="", source=("unknown" if g == "" else "unknown: RePORTER lookup failed") + tail,
                       confirmed="N")
    out = pd.DataFrame([rows[k] for k in order], columns=COLS)
    out["confirmed"] = out.confirmed.map(lambda v: "Y" if _yes(v) else "N")
    out.to_csv(p, index=False)
    conf = out.confirmed == "Y"
    unknown = ~conf & (out.institution.astype(str).str.strip() == "")
    return {"path": str(p), "confirmed": int(conf.sum()), "to_confirm": int((~conf & ~unknown).sum()),
            "unknown": int(unknown.sum()),
            "next": "Open institutions.csv, check every row with confirmed = N, fix the institution if needed "
                    "and set confirmed to Y. Grants are counted only for confirmed rows."}
