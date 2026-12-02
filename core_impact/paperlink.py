"""NIH grants cited by papers that name the core (or that a reviewer judged were done in the core).

PMIDs of core papers -> RePORTER publication links (criteria.pmids; results carry coreproject, pmid,
applid) -> core project numbers -> RePORTER project records (criteria.project_nums accepts core project
numbers and returns every fiscal year and supplement of the grant; no wildcard needed) -> the same
per-grant rules as the held-by measure: dedup by appl_id, the core's own grants removed, subprojects
excluded. Only grants whose project period overlaps the window are counted; papers often also cite
older, finished grants.

Dollars: there are no order dates for a paper-linked grant, so the held-by dollar choice does not apply.
Paper-linked dollars always use the window's NIH fiscal years (dollar rule "window_years"), and every
place that reports them says so.

This is a separate measure from grants held by core users. Never add the two together.
"""
import re

import pandas as pd

from . import inputs

COLS = ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "n_papers", "pmids",
        "fiscal_years_counted", "dollars_counted", "latest_year_award", "active_at_window_end", "held_by_core_user"]
DOLLAR_RULE = "window_years"
DOLLAR_RULE_TEXT = ("Paper-linked grants have no order dates, so their dollars are always the NIH award records in "
                    "the NIH fiscal years matching the window.")
PMID_CHUNK = 200
PROJ_CHUNK = 50


def _chunks(xs, n):
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def _empty(note, **extra):
    stats = {"papers_checked": 0, "papers_with_grants": 0, "grants": 0, "dollars_counted": 0,
             "dollar_rule": DOLLAR_RULE, "dollar_rule_text": DOLLAR_RULE_TEXT,
             "by_institute": {}, "by_activity_code": {}, "notes": [note]}
    stats.update(extra)
    return pd.DataFrame(columns=COLS), stats


def run(cfg, client):
    from .grants import by_group, flatten, per_grant      # shared per-grant rules (grants imports this module)
    papers = inputs.papers(cfg)
    core = papers[papers.core_paper.astype(bool)] if len(papers) else papers
    pmids = sorted({re.sub(r"\D", "", str(x)) for x in core.pmid} - {""}) if len(core) else []
    if not pmids:
        why = ("No papers: run the ucd-core-financials publications check first" if papers.empty else
               "No core papers with a PMID in the publications check")
        return _empty(why + "; paper-linked grants were not computed.")
    no_pmid = int((core.pmid.astype(str).str.strip() == "").sum())

    links, failed = [], 0
    for ch in _chunks(pmids, PMID_CHUNK):
        res = client.publications({"pmids": ch})
        if res is None:
            failed += len(ch)
            continue
        links += [{"grant": str(x.get("coreproject") or "").upper().replace(" ", ""), "pmid": str(x.get("pmid") or "")}
                  for x in res]
    lk = pd.DataFrame(links, columns=["grant", "pmid"])
    lk = lk[(lk.grant != "") & lk.pmid.isin(pmids) & ~lk.grant.isin(cfg.own_grants)].drop_duplicates()

    notes = []
    if no_pmid:
        notes.append(f"{no_pmid} core papers have no PMID and could not be linked to grants.")
    if failed:
        notes.append(f"RePORTER publication lookup failed for {failed} PMIDs; paper-linked counts are incomplete.")
    nums = sorted(set(lk.grant))
    recs = []
    for ch in _chunks(nums, PROJ_CHUNK):
        res = client.projects({"project_nums": ch, "exclude_subprojects": True})
        if res is None:
            notes.append(f"RePORTER project lookup failed for {len(ch)} grants; paper-linked counts are incomplete.")
            continue
        recs += [flatten(p) for p in res]
    u = pd.DataFrame(recs)
    if not u.empty:
        u = u[u.grant.isin(set(nums))].drop_duplicates("appl_id")
    g = per_grant(u, cfg)
    if not g.empty:
        in_window = ((g.start.isna() | (g.start <= pd.Timestamp(cfg.end)))
                     & (g.end.isna() | (g.end >= pd.Timestamp(cfg.start))))
        older = int((~in_window).sum())
        if older:
            notes.append(f"{older} cited grants ended before the window (or started after it) and are not counted.")
        g = g[in_window].copy()
    per = lk[lk.grant.isin(set(g.grant))].groupby("grant").pmid.agg(lambda s: sorted(set(s)))
    g["n_papers"] = g.grant.map(per.map(len)).fillna(0).astype(int)
    g["pmids"] = g.grant.map(per.map("; ".join)).fillna("")
    g["held_by_core_user"] = False
    g = g.reindex(columns=COLS)
    stats = {"papers_checked": len(pmids),
             "papers_with_grants": int(lk[lk.grant.isin(set(g.grant))].pmid.nunique()),
             "grants": int(len(g)),
             "dollars_counted": round(float(g.dollars_counted.sum())) if len(g) else 0,
             "dollar_rule": DOLLAR_RULE,
             "dollar_rule_text": DOLLAR_RULE_TEXT,
             "by_institute": by_group(g, "ic"),
             "by_activity_code": by_group(g, "activity"),
             "notes": notes}
    return g.reset_index(drop=True), stats
