"""NIH (and NSF) grants held by the core's users, and NIH grants cited by papers that name the core.

Held-by method:
  * one RePORTER search per PI for projects whose dates overlap the window (subprojects excluded);
  * a record counts only if the PI is listed on it AND the awardee matches the PI's institution,
    which must be confirmed in institutions.csv; every other name match goes to a review file;
  * each grant is counted once (dedup by appl_id, one row per core project number);
  * the fixed rule: a (user, grant) pair counts only if the grant was active on a date that user
    ordered from the core inside the window. The grant's period runs from the earliest project start
    to the latest project end across its matched records. The window only picks which orders are
    looked at;
  * which dollars count is the person's choice (grant_dollars in impact-config.yaml, or --dollars):
      ordered_years  the award records of the grant's budget year(s) in which a holder ordered: a record
                     counts if its budget period (budget_start..budget_end) contains a qualifying order
                     date (union over the grant's qualifying users; each record once). A record without
                     budget dates falls back to its NIH fiscal year, for order dates no dated record
                     covers. An order in no budget period (a no-cost extension) adds $0. The default
                     and the strictest;
      whole_grant    every award record of the grant, all fiscal years (fetched by core project
                     number; RePORTER award data begins FY1985); the widest;
      window_years   award records in the NIH fiscal years that match the window.
    Award amounts are actual RePORTER records. Nothing is annualized.
"""
import json
import sys
from datetime import date

import pandas as pd

from . import inputs, institutions, nsf as nsf_mod, paperlink
from .names import name_match, org_match, parse_pi

GRANT_COLS = ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "core_users", "affiliation",
              "college", "first_use_in_grant", "last_use_in_grant", "fiscal_years_counted", "dollars_counted",
              "latest_year_award", "active_at_window_end", "active_today", "paper_linked"]
REVIEW_COLS = ["core_user", "user_institution", "institution_confirmed", "awardee", "grant", "title", "reason"]
NOT_ACTIVE_COLS = ["core_user", "grant", "title", "start", "end", "first_use_in_window", "last_use_in_window"]
NONE = "(not set)"
REPORTER_FIRST_FY = 1985        # earliest NIH fiscal year with award records in RePORTER (checked live)
PROJ_CHUNK = 50

RULE_SHORT = {
    "ordered_years": "the grant's budget years in which the holder used the core",
    "whole_grant": "all NIH fiscal years of each grant",
    "window_years": "NIH fiscal years of the window",
}
GRANT_RULE = "A grant counts only if it was active on a date its holder ordered from the core inside the window."


def rule_text(rule, cfg):
    """One sentence that says which dollars were counted. Used in summary.json and every dollar fact."""
    fys = cfg.fiscal_years
    span = f"FY{fys[0]}-FY{fys[-1]}" if fys else ""
    return {
        "ordered_years": "Dollars are the NIH awards for the grant's budget year(s) in which a holder of the grant "
                         "ordered from the core. An order after the last budget year (a no-cost extension) adds "
                         "no dollars.",
        "whole_grant": "Dollars are every NIH award record of each counted grant, in all fiscal years, also before "
                       f"the window. Floor: RePORTER award data begins FY{REPORTER_FIRST_FY}.",
        "window_years": f"Dollars are NIH award records in the NIH fiscal years matching the window ({span}).",
    }[rule]


RULES = [
    'Say grants were "held by" investigators who used the core. Never say the core "supported", "enabled" or '
    '"generated" that funding, and never say a held-by grant "names the core": RePORTER shows who holds a grant, '
    'not whether it paid for core work.',
    "Held-by count: N NIH grants were held by M investigators who used the core between [start] and [end]. "
    + GRANT_RULE,
    "Held-by dollars: say which dollar rule was used, in the words of summary.json dollar_rule_text. "
    "ordered_years: dollars for the grant's budget year(s) in which the holder used the core. whole_grant: all "
    "fiscal years of each grant. window_years: the NIH fiscal years of the window. Never call one rule by another's "
    "name.",
    "Under ordered_years some counted grants have $0 counted (the holder ordered in no funded budget year, e.g. "
    "during a no-cost extension; summary nih_held grants_in_no_cost_extension_when_used). Give the grant count and "
    "the number of grants with dollars counted as two numbers.",
    "NIH fiscal years run October to September, one quarter offset from UC fiscal years (July to June).",
    "dollars_counted (several years of actual awards) and latest_year_award_sum (a one-year rate) are "
    "different measures. Report one and label it; never mix them or compare one with an older figure built on the other.",
    "Only NIH and NSF are covered. USDA, DOD, foundations and industry funding are not.",
    "NSF results cover the lead PI only. An NSF award counts only if it was active on a date its holder used the "
    "core. NSF gives one obligated total per award, so NSF dollars are the whole award obligated to date.",
    "Held-by counts are a floor: institution matching is strict, so real grants can sit in the review file.",
    "Held-by grants and paper-linked grants are two separate measures. Never add them together.",
    'Paper-linked grants are NIH grants "cited by papers that name the core" (or that a reviewer judged were done '
    "in the core). There are no order dates for them, so their dollars always use the window's NIH fiscal years. "
    "Do not call them grants the core supported.",
    "If the person wants grants that actually paid the core, that comes from PPMS account data, not from this skill.",
]


def _log(msg):
    print(msg, file=sys.stderr, flush=True)


def _dt(s):
    return pd.to_datetime(s, errors="coerce", utc=True).dt.tz_localize(None)


def nih_fy(d):
    """NIH fiscal year of a date: October 1 to September 30, named for the year it ends."""
    return d.year + (1 if d.month >= 10 else 0)


def fy_text(years):
    """[2015, 2016, 2017, 2020] -> '2015-2017; 2020'."""
    ys = sorted({int(y) for y in years if pd.notna(y)})
    out, i = [], 0
    while i < len(ys):
        j = i
        while j + 1 < len(ys) and ys[j + 1] == ys[j] + 1:
            j += 1
        out.append(str(ys[i]) if i == j else f"{ys[i]}-{ys[j]}")
        i = j + 1
    return "; ".join(out)


def flatten(p):
    """One RePORTER project record -> flat dict (the fields every grant table uses)."""
    plist = p.get("principal_investigators") or []
    return dict(appl_id=p.get("appl_id"), grant=str(p.get("core_project_num") or "").upper(),
                activity=p.get("activity_code"), fiscal_year=p.get("fiscal_year"),
                award_amount=float(p.get("award_amount") or 0), start=p.get("project_start_date"),
                end=p.get("project_end_date"), budget_start=p.get("budget_start"),
                budget_end=p.get("budget_end"), awardee=((p.get("organization") or {}).get("org_name") or ""),
                ic=(p.get("agency_ic_admin") or {}).get("abbreviation"), title=p.get("project_title"),
                all_pis="; ".join(f"{x.get('last_name')}, {x.get('first_name')}" for x in plist))


def counted(u, cfg, fys=None):
    """The award records whose dollars count. fys: None = the window's NIH fiscal years; 'all' = every
    record; {grant: set of fiscal years} = those years for that grant; a set or frozenset = those appl_ids
    (ordered_years, see ordered_records())."""
    u = u.copy()
    u["fiscal_year"] = pd.to_numeric(u.fiscal_year, errors="coerce")
    if isinstance(fys, str) and fys == "all":
        return u
    if isinstance(fys, (set, frozenset)):
        return u[u.appl_id.isin(fys)]
    if isinstance(fys, dict):
        keep = [fy in fys.get(g, ()) for g, fy in zip(u.grant, u.fiscal_year)]
        return u[pd.Series(keep, index=u.index, dtype=bool)]
    return u[u.fiscal_year.isin(cfg.fiscal_years)]


def ordered_records(u, pairs):
    """ordered_years: which award records count. u: one row per appl_id; pairs: qualify() output.
    A record counts if its budget period (budget_start..budget_end, inclusive) contains a qualifying order
    date of its grant (any qualifying holder). A record whose budget dates are missing or unparseable counts
    if its fiscal_year is the NIH fiscal year of a qualifying order date that no dated record of the grant
    covers. -> (appl_ids counted, appl_ids of those matched by the fiscal-year fallback)."""
    keep, fallback = set(), set()
    if u is None or u.empty or pairs.empty:
        return frozenset(), frozenset()
    dates = {g: sorted({pd.Timestamp(d).normalize() for ds in x for d in ds}) for g, x in pairs.groupby("grant").dates}
    u = u.copy()
    u["b0"] = _dt(u.budget_start) if "budget_start" in u else pd.NaT
    u["b1"] = _dt(u.budget_end) if "budget_end" in u else pd.NaT
    u["fy"] = pd.to_numeric(u.fiscal_year, errors="coerce")
    for grant, x in u.groupby("grant"):
        ds = dates.get(grant, [])
        if not ds:
            continue
        dated = x.b0.notna() & x.b1.notna()
        covered = set()
        for appl, b0, b1 in x[dated][["appl_id", "b0", "b1"]].itertuples(index=False):
            hit = [d for d in ds if b0.normalize() <= d <= b1.normalize()]
            if hit:
                keep.add(appl)
                covered.update(hit)
        left = {nih_fy(d) for d in ds if d not in covered}
        for appl, fy in x[~dated][["appl_id", "fy"]].itertuples(index=False):
            if pd.notna(fy) and int(fy) in left:
                keep.add(appl)
                fallback.add(appl)
    return frozenset(keep), frozenset(fallback)


def per_grant(u, cfg, today=None, fys=None):
    """u: one row per appl_id (flatten() columns). -> one row per core project number.
    fys: which award records count toward dollars_counted (see counted())."""
    today = pd.Timestamp(today or date.today())
    cols = ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "fiscal_years_counted",
            "dollars_counted", "latest_year_award", "active_at_window_end", "active_today"]
    if u is None or u.empty:
        return pd.DataFrame(columns=cols)
    u = u.copy()
    u["start"], u["end"] = _dt(u.start), _dt(u.end)
    u["fiscal_year"] = pd.to_numeric(u.fiscal_year, errors="coerce")
    u = u.sort_values("fiscal_year", ascending=False)          # descriptive fields from the newest record
    g = u.groupby("grant", sort=False).agg(activity=("activity", "first"), ic=("ic", "first"),
                                           awardee=("awardee", "first"), start=("start", "min"), end=("end", "max"),
                                           title=("title", "first"), all_pis=("all_pis", "first")).reset_index()
    c = counted(u, cfg, fys)
    c = c[c.award_amount.astype(float) != 0]
    g["dollars_counted"] = g.grant.map(c.groupby("grant").award_amount.sum()).fillna(0)
    g["fiscal_years_counted"] = g.grant.map(c.groupby("grant").fiscal_year.agg(fy_text)).fillna("")
    latest_fy = u.groupby("grant").fiscal_year.transform("max")
    # the newest fiscal year's award records (parent plus any supplement in that year): a one-year rate
    g["latest_year_award"] = g.grant.map(u[u.fiscal_year == latest_fy].groupby("grant").award_amount.sum()).fillna(0)
    g["active_at_window_end"] = g.end >= pd.Timestamp(cfg.end)
    g["active_today"] = g.end >= today
    return g[cols].sort_values("dollars_counted", ascending=False).reset_index(drop=True)


def by_group(g, col, sep=None):
    """{value: {'grants','dollars'}}; with sep, a grant listing two values counts under each."""
    if g.empty:
        return {}
    s = g[[col, "dollars_counted"]].copy()
    s[col] = s[col].fillna("").astype(str)
    if sep:
        s[col] = s[col].str.split(sep)
        s = s.explode(col)
    s[col] = s[col].str.strip().replace("", NONE)
    out = s.groupby(col).agg(grants=(col, "size"), dollars=("dollars_counted", "sum"))
    out = out.sort_values("dollars", ascending=False)
    return {str(k): {"grants": int(r.grants), "dollars": round(float(r.dollars))} for k, r in out.iterrows()}


def criteria(last, first, cfg):
    return {"pi_names": [{"last_name": last, "first_name": first}],
            "project_start_date": {"from_date": "1900-01-01", "to_date": cfg.end.isoformat()},
            "project_end_date": {"from_date": cfg.start.isoformat(), "to_date": "2050-12-31"},
            "exclude_subprojects": True}


def _usage(cfg, users_w, d=None):
    d = inputs.orders(cfg) if d is None else d
    d = d[(d.date >= pd.Timestamp(cfg.start)) & (d.date <= pd.Timestamp(cfg.end))].copy()
    d["k"] = d.pi.map(inputs._key)
    d["fy"] = d.date.map(lambda x: x.year + (1 if x.month >= 7 else 0))
    col = dict(zip(users_w.pi.map(inputs._key), users_w.college.astype(str)))
    d["college"] = d.k.map(col).fillna("")

    def block(x, orders=True):
        b = {"billings": round(float(x.amount.sum())), "pis": int(x.k.nunique())}
        if orders:
            b["orders"] = int(x.order.nunique())
        return b
    out = block(d)
    out = {"billings": out["billings"], "unique_pis": out["pis"], "orders": out["orders"]}
    out["by_fiscal_year"] = {int(k): block(x) for k, x in d.groupby("fy")}
    out["by_affiliation"] = {str(k) or NONE: block(x) for k, x in d.groupby(d.affiliation.astype(str).str.strip())}
    hc = d[d.college != ""]
    out["by_college"] = {str(k): block(x, orders=False) for k, x in hc.groupby("college")}
    src = d.source.iloc[0] if len(d) else ""
    return out, src


def _fact(id, label, value, unit, window, source):
    return {"id": id, "label": label, "value": value, "unit": unit, "window": window, "source": source}


def _facts(cfg, s):
    w = f"{cfg.start.isoformat()} to {cfg.end.isoformat()}"
    fys = cfg.fiscal_years
    nfy = f"NIH FY{fys[0]}-FY{fys[-1]}" if fys else w
    rule = s.get("dollar_rule", "window_years")
    short = RULE_SHORT[rule]
    rtext = s.get("dollar_rule_text") or rule_text(rule, cfg)
    held_w = f"orders {w}; {GRANT_RULE}"
    dol_w = f"orders {w}; dollar rule {rule}: {rtext}"
    rep, use = "NIH RePORTER", s.get("usage_source") or "PPMS"
    h, pl = s["nih_held"], s["nih_paper_linked"]
    pl_w = f"{nfy} (paper-linked grants have no order dates, so their dollars always use the window's NIH fiscal years)"
    f = [
        _fact("use.pis", "Investigators (PIs) who used the core", s["usage"]["unique_pis"], "PIs", w, use),
        _fact("use.billings", "Core billings", s["usage"]["billings"], "USD", w, use),
        _fact("nih.held.grants", "NIH grants held by core users, counted only if active on a date the holder used "
              "the core", h["grants"], "grants", held_w, rep + " + " + use),
        _fact("nih.held.dollars", f"NIH award dollars counted for grants held by core users ({rule}: {short})",
              h["dollars_counted"], "USD", dol_w, rep),
        _fact("nih.held.grants_with_dollars", f"Held grants with any dollars counted ({rule}: {short})",
              h["grants_with_dollars_counted"], "grants", dol_w, rep),
        _fact("nih.held.users", "Core users holding at least one counted NIH grant", h["core_users_with_grants"],
              "investigators", held_w, rep + " + " + use),
        _fact("nih.held.latest_year", "Latest-year award of the held grants (a one-year rate; not comparable with "
              "nih.held.dollars)", h["latest_year_award_sum"], "USD per year",
              f"latest NIH fiscal year per grant; {GRANT_RULE}", rep),
        _fact("nih.held.active.grants", "Held grants still active at the window end",
              h["active_at_window_end"]["grants"], "grants", f"active on {cfg.end.isoformat()}; {GRANT_RULE}", rep),
        _fact("nih.held.active.dollars", f"NIH award dollars counted for held grants still active at the window end "
              f"({rule}: {short})", h["active_at_window_end"]["dollars_counted"], "USD", dol_w, rep),
        _fact("nih.paper.grants", "NIH grants cited by papers that name the core", pl["grants"], "grants", w,
              rep + " publication links"),
        _fact("nih.paper.dollars", "NIH award dollars to grants cited by papers that name the core (window_years: "
              "NIH fiscal years of the window)", pl["dollars_counted"], "USD", pl_w, rep),
        _fact("nih.paper.papers", "Core papers whose PMID RePORTER links to an NIH grant", pl["papers_with_grants"],
              "papers", w, rep + " publication links"),
    ]
    for ic, v in h["by_institute"].items():
        f.append(_fact(f"nih.held.ic.{ic}.dollars", f"NIH award dollars counted from {ic} for grants held by core "
                       f"users ({rule}: {short})", v["dollars"], "USD", dol_w, rep))
        f.append(_fact(f"nih.held.ic.{ic}.grants", f"{ic} grants held by core users", v["grants"], "grants", held_w,
                       rep))
    if "current" in s:
        c = s["current"]
        f.append(_fact("nih.current.grants", "Held grants active today", c["grants"], "grants",
                       f"as of {c['as_of']}; {GRANT_RULE}", rep))
        f.append(_fact("nih.current.latest_year", "Latest-year award of held grants active today (a one-year rate)",
                       c["latest_year_award_sum"], "USD per year", f"as of {c['as_of']}; {GRANT_RULE}", rep))
    if "nsf" in s:
        n = s["nsf"]
        nw = f"orders {w}; an NSF award counts only if it was active on a date its holder used the core"
        f.append(_fact("nsf.awards", "NSF awards held by core users as lead PI", n["awards"], "awards", nw,
                       "NSF Award API"))
        f.append(_fact("nsf.users", "Core users who are lead PI on an NSF award", n["core_users"], "investigators", nw,
                       "NSF Award API"))
        f.append(_fact("nsf.dollars", "NSF obligated amounts to date on those awards (whole award: NSF gives one "
                       "total per award, not per year)", n["obligated_total"], "USD", nw, "NSF Award API"))
    return {"facts": f, "rules": RULES}


def qualify(k, od):
    """Rule 1. k: matched records (core_user, grant, start, end). od: {PI key: order dates in the window}.
    -> (pairs frame with the qualifying order dates per (core_user, grant), not-active frame)."""
    k = k.copy()
    k["start"], k["end"] = _dt(k.start), _dt(k.end)
    period = k.groupby("grant").agg(p0=("start", "min"), p1=("end", "max"), title=("title", "first"))
    rows, miss = [], []
    for user, grant in k[["core_user", "grant"]].drop_duplicates().itertuples(index=False):
        p0, p1 = period.loc[grant, "p0"], period.loc[grant, "p1"]
        dates = od.get(inputs._key(user), [])
        used = [d for d in dates if (pd.isna(p0) or d >= p0.normalize()) and (pd.isna(p1) or d <= p1)]
        if used:
            rows.append(dict(core_user=user, grant=grant, dates=used))
        else:
            miss.append(dict(core_user=user, grant=grant, title=period.loc[grant, "title"],
                             start=p0.date() if pd.notna(p0) else "", end=p1.date() if pd.notna(p1) else "",
                             first_use_in_window=dates[0].date() if dates else "",
                             last_use_in_window=dates[-1].date() if dates else ""))
    pairs = pd.DataFrame(rows, columns=["core_user", "grant", "dates"])
    miss = pd.DataFrame(miss, columns=NOT_ACTIVE_COLS)
    miss = miss[~miss.grant.isin(set(pairs.grant))]      # a grant another holder qualifies is counted
    return pairs, period, miss


def _whole_grant_records(client, grants):
    """Every award record of these core project numbers (all fiscal years), or (records, failed grants)."""
    recs, failed = [], []
    for i in range(0, len(grants), PROJ_CHUNK):
        ch = grants[i:i + PROJ_CHUNK]
        res = client.projects({"project_nums": ch, "exclude_subprojects": True})
        if res is None:
            failed += ch
            continue
        recs += [flatten(p) for p in res]
    d = pd.DataFrame(recs)
    if not d.empty:
        d = d[d.grant.isin(set(grants))]
    return d, failed


def run(cfg, client, nsf=False, current=False, limit=None):
    internal = cfg.sub("internal")
    rule = cfg.grant_dollars
    if not institutions.path(cfg).exists():
        _log("institutions.csv not found: proposing institutions first")
        institutions.run(cfg, client)
    all_orders = inputs.orders(cfg)
    od = inputs.order_dates(cfg, all_orders)
    users_w = inputs.users(cfg)
    users = users_w[~users_w.excluded].reset_index(drop=True)
    if limit:
        users = users.head(int(limit))
    users.to_csv(internal / "core_users.csv", index=False)

    rows, skipped, failed = [], [], []
    for n, r in enumerate(users.itertuples()):
        last, first = parse_pi(r.pi)
        if not first or len(last) < 2:
            skipped.append(r.pi)
            continue
        res = client.projects(criteria(last, first, cfg))
        if res is None:
            failed.append(r.pi)
            continue
        inst, conf = str(r.institution or "").strip(), bool(r.institution_confirmed)
        for p in res:
            if not any(name_match(last, first, x.get("last_name", ""), x.get("first_name", ""))
                       for x in (p.get("principal_investigators") or [])):
                continue
            rec = flatten(p)
            ok = conf and org_match(inst, rec["awardee"])
            reason = "" if ok else ("institution unknown" if not inst else
                                    "institution not confirmed" if not conf else "institution differs")
            rows.append(dict(core_user=r.pi, user_institution=inst, institution_confirmed=conf,
                             affiliation=r.affiliation, college=r.college, **rec, org_ok=ok, reason=reason,
                             own_grant=rec["grant"] in cfg.own_grants))
        if n and n % 25 == 0:
            _log(f"  NIH {n}/{len(users)}")

    raw = pd.DataFrame(rows, columns=["core_user", "user_institution", "institution_confirmed", "affiliation",
                                      "college", "appl_id", "grant", "activity", "fiscal_year", "award_amount",
                                      "start", "end", "budget_start", "budget_end", "awardee", "ic", "title", "all_pis", "org_ok", "reason",
                                      "own_grant"])
    raw["org_ok"], raw["own_grant"] = raw.org_ok.astype(bool), raw.own_grant.astype(bool)
    raw.to_csv(internal / "nih_all_name_matches.csv", index=False)
    rv = raw[~raw.org_ok & ~raw.own_grant]
    rv = rv[REVIEW_COLS].drop_duplicates(["core_user", "awardee", "grant"])
    rv.to_csv(internal / "nih_review_institution_mismatch.csv", index=False)

    # Rule 1: a (user, grant) pair counts only if the grant was active on a date that user ordered.
    k = raw[raw.org_ok & ~raw.own_grant]
    pairs, period, miss = qualify(k, od)
    miss.to_csv(internal / "nih_not_active_when_used.csv", index=False)
    held = set(pairs.grant)
    kq = k.merge(pairs[["core_user", "grant"]], on=["core_user", "grant"])   # qualifying holders only
    u = k[k.grant.isin(held)].drop_duplicates("appl_id")   # a grant shared by two core users is counted once

    notes = []
    fys, fallback = None, frozenset()
    if rule == "ordered_years":
        fys, fallback = ordered_records(u, pairs)
    elif rule == "whole_grant":
        fys = "all"
        extra, wfail = _whole_grant_records(client, sorted(held))
        if wfail:
            notes.append(f"RePORTER lookup of all fiscal years failed for {len(wfail)} grants; for those only the "
                         "records found by the PI search are counted. Re-run before reporting.")
        if not extra.empty:
            u = pd.concat([u, extra], ignore_index=True).drop_duplicates("appl_id")
    g = per_grant(u, cfg, fys=fys)
    cu = counted(u, cfg, fys)

    def joined(frame, col):
        return frame.groupby("grant")[col].agg(lambda s: "; ".join(sorted({str(x).strip() for x in s if str(x).strip()})))
    if not g.empty:
        # the grant's period is taken from its matched records (the PI search), as rule 1 uses it
        g["start"], g["end"] = g.grant.map(period.p0), g.grant.map(period.p1)
        g["active_at_window_end"] = g.end >= pd.Timestamp(cfg.end)
        g["active_today"] = g.end >= pd.Timestamp(date.today())
        g["core_users"] = g.grant.map(joined(kq, "core_user"))
        g["affiliation"] = g.grant.map(joined(kq, "affiliation"))
        g["college"] = g.grant.map(joined(kq, "college")).fillna("")
        span = pairs.assign(d0=pairs.dates.map(min), d1=pairs.dates.map(max)).groupby("grant")
        g["first_use_in_grant"] = g.grant.map(span.d0.min()).dt.date
        g["last_use_in_grant"] = g.grant.map(span.d1.max()).dt.date
    else:
        g = g.reindex(columns=[c for c in GRANT_COLS if c != "paper_linked"])

    pl, pls = paperlink.run(cfg, client)
    pl["held_by_core_user"] = pl.grant.isin(held) if len(pl) else pd.Series(dtype=bool)
    g["paper_linked"] = g.grant.isin(set(pl.grant)) if len(g) else pd.Series(dtype=bool)
    g = g[GRANT_COLS]
    g.to_csv(internal / "nih_grants.csv", index=False)
    pl.to_csv(internal / "nih_paper_linked_grants.csv", index=False)

    usage, usage_src = _usage(cfg, users_w, all_orders)
    tot = float(g.dollars_counted.sum()) if len(g) else 0.0
    act = g[g.active_at_window_end.astype(bool)] if len(g) else g
    cu = cu[cu.grant.isin(held)].copy()
    if rule == "window_years":
        by_fy = {int(f): round(float(cu[cu.fiscal_year == f].award_amount.sum())) for f in cfg.fiscal_years}
    else:
        by_fy = {int(f): round(float(x.award_amount.sum())) for f, x in cu.groupby("fiscal_year")}
    persons = users[users["first"].astype(str) != ""]
    rtext = rule_text(rule, cfg)
    notes = [
        GRANT_RULE + " The window only selects which orders are looked at.",
        f"Dollar rule: {rule}. {rtext}",
        "A grant whose core users belong to two colleges (or affiliations) is counted under each one in "
        "by_college / by_affiliation, so those breakdowns can add up to more than the total.",
        "Paper-linked grants have no order dates: their dollars always use the window's NIH fiscal years "
        "(window_years), whatever the held-by dollar rule.",
        "nih_held and nih_paper_linked are separate measures; never add them together.",
    ] + notes
    n_nce = int((g.dollars_counted.astype(float) == 0).sum()) if len(g) else 0
    if rule == "ordered_years":
        notes.append("ordered_years counts the award whose budget period contains the order date. A grant's budget "
                     "year rarely matches the NIH fiscal year, so the award counted can be one of an earlier NIH "
                     "fiscal year, also one before the window; by_fiscal_year lists each award under its own fiscal "
                     "year.")
        if n_nce:
            notes.append(f"{n_nce} counted grants have $0 under ordered_years: their holders ordered only while no "
                         "budget year was funded (usually a no-cost extension). They are still counted as grants.")
        if fallback:
            notes.append(f"{len(fallback)} award records had no budget dates in RePORTER and were matched to orders "
                         "by NIH fiscal year instead.")
    if len(miss):
        notes.append(f"{miss.grant.nunique()} matched grants were not active on any date their holder used the core "
                     "in the window and are not counted (internal/nih_not_active_when_used.csv).")
    if limit:
        notes.append(f"Quick test: only the first {int(limit)} PIs by billings were looked up.")
    notes += pls.pop("notes", [])
    held_block = {
        "grants": int(len(g)),
        "grants_with_dollars_counted": int((g.dollars_counted.astype(float) > 0).sum()) if len(g) else 0,
        "core_users_with_grants": int(pairs.core_user.nunique()),
        "dollar_rule": rule,
        "dollars_counted": round(tot),
        "latest_year_award_sum": round(float(g.latest_year_award.sum())) if len(g) else 0,
        "active_at_window_end": {"grants": int(len(act)),
                                 "dollars_counted": round(float(act.dollars_counted.sum())) if len(act) else 0},
        "by_institute": by_group(g, "ic"),
        "by_activity_code": by_group(g, "activity"),
        "by_fiscal_year": by_fy,
        "by_college": by_group(g, "college", sep=";"),
        "by_affiliation": by_group(g, "affiliation", sep=";"),
        "top10_share_of_dollars": round(float(g.head(10).dollars_counted.sum()) / tot, 2) if tot else None,
        "multi_user_grants": int(g.core_users.astype(str).str.contains(";").sum()) if len(g) else 0,
        "not_active_when_used": int(miss.grant.nunique()) if len(miss) else 0,
        "institution_mismatches_to_review": int(rv.drop_duplicates(["core_user", "grant"]).shape[0]),
        "users_without_confirmed_institution": int((~persons.institution_confirmed.astype(bool)).sum()),
    }
    if rule == "ordered_years":
        held_block["grants_in_no_cost_extension_when_used"] = n_nce
        held_block["records_matched_by_fiscal_year_fallback"] = len(fallback)
    if rule == "whole_grant":
        held_block["earliest_fiscal_year_counted"] = int(cu.fiscal_year.min()) if len(cu) else None
        held_block["reporter_first_fiscal_year"] = REPORTER_FIRST_FY
    summary = {
        "core_name": cfg.core_name,
        "window": {"start": cfg.start.isoformat(), "end": cfg.end.isoformat(), "nih_fiscal_years": cfg.fiscal_years},
        "dollar_rule": rule,
        "dollar_rule_text": rtext,
        "grant_rule": GRANT_RULE,
        "usage_source": usage_src,
        "usage": usage,
        "nih_held": held_block,
        "nih_paper_linked": {**pls, "also_held_by_users": int(pl.held_by_core_user.sum()) if len(pl) else 0},
    }
    if current:
        cur = g[g.active_today.astype(bool)] if len(g) else g
        summary["current"] = {"as_of": date.today().isoformat(), "grants": int(len(cur)),
                              "latest_year_award_sum": round(float(cur.latest_year_award.sum())) if len(cur) else 0}
    if nsf:
        nd, ns = nsf_mod.run(cfg, client, users, order_dates=od)
        nd.to_csv(internal / "nsf_awards.csv", index=False)
        summary["nsf"] = ns
    summary["skipped_not_a_person"] = skipped
    summary["lookup_failed"] = failed
    summary["notes"] = notes

    (cfg.out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    (cfg.out / "impact_facts.json").write_text(json.dumps(_facts(cfg, summary), indent=1, default=str),
                                               encoding="utf-8")
    h = summary["nih_held"]
    return {"summary": str(cfg.out / "summary.json"), "facts": str(cfg.out / "impact_facts.json"),
            "internal": str(internal), "pis_looked_up": len(users) - len(skipped) - len(failed),
            "dollar_rule": rule, "nih_held_grants": h["grants"],
            "nih_held_grants_with_dollars": h["grants_with_dollars_counted"], "nih_held_dollars": h["dollars_counted"],
            "nih_paper_linked_grants": summary["nih_paper_linked"]["grants"],
            "not_active_when_used": h["not_active_when_used"],
            "to_review": h["institution_mismatches_to_review"],
            "users_without_confirmed_institution": h["users_without_confirmed_institution"],
            "skipped_not_a_person": len(skipped), "lookup_failed": failed}
