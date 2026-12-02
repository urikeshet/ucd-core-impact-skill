"""out/impact/internal/impact.xlsx from the last 'grants' run (offline). Internal: it names PIs.

Sheets: Summary, By NIH institute, By activity code, By fiscal year, By college,
Grants held by users, Grants linked to core papers, Core users, To review, NSF, Notes.
Sections missing from the grants run are skipped and listed in the return value.
"""
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .figures import dollar_rule, dollar_words, find_summary, held_dollars, window_text

MONEY = '"$"#,##0'
PCT = "0.0%"
HEAD_FILL = PatternFill("solid", fgColor="1F4E79")
HEAD_FONT = Font(bold=True, color="FFFFFF")
MONEY_WORDS = ("dollars", "award", "billings", "obligated", "amount", "_sum")
WRAP_COLS = {"title", "definition", "all_pis", "core_users", "pmids", "reason", "note"}

CSVS = {
    "held": "nih_grants.csv", "linked": "nih_paper_linked_grants.csv", "users": "core_users.csv",
    "review": "nih_review_institution_mismatch.csv", "nsf": "nsf_awards.csv",
}

METHOD = [
    ("What 'held by' means", "An NIH grant is counted when a PI who used the core in the window is named as a PI on it "
     "and the award is at that PI's institution. Name and institution must both match; the match is strict, so the "
     "count is a floor, not an estimate."),
    ("Active when used", "A grant counts only if it was active on a date its holder ordered from the core inside the "
     "window. The grant's period runs from its earliest project start to its latest project end in RePORTER. The "
     "window only picks which orders are looked at."),
    ("Each grant once", "Grants are counted by core project number. Subprojects of centre grants are excluded, and a "
     "grant held by two core users is counted once."),
    ("Dollars", "The person picks one rule per run (summary 'Dollar rule'). ordered_years: the awards for the grant's "
     "budget year(s) in which a holder ordered; an order in a no-cost extension adds $0 (the strictest). whole_grant: every award "
     "record of the grant, all fiscal years; RePORTER award data begins FY1985 (the widest). window_years: award "
     "records in the NIH fiscal years matching the window. NIH fiscal years run October-September; UC fiscal years "
     "run July-June."),
    ("Paper-linked dollars", "Paper-linked grants have no order dates, so their dollars always use the window's NIH "
     "fiscal years (window_years), whatever rule the held-by dollars use."),
    ("Linked to core papers", "NIH grants that NIH RePORTER links (by PMID) to papers that name the core, from the "
     "ucd-core-financials publications check. A separate measure: it overlaps 'held by core users' and the two are "
     "never added together."),
    ("Not counted", "The core's own grants (own_grants), PIs in exclude_pis, non-person PPMS groups, and funders other "
     "than NIH and NSF."),
    ("Wording", "Say grants are 'held by' investigators who used the core. Do not say the core 'supported', "
     "'enabled' or 'generated' them: these numbers show who uses the core, not what the core caused."),
    ("Limits", "Name matching misses PIs whose PPMS name differs from their NIH name, and RePORTER publication links "
     "depend on investigators reporting their papers. Rows in 'To review' were not counted."),
    ("Privacy", "This workbook names PIs and is for internal use. The figures in out/impact/share/ hold aggregates only."),
]


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _read(folder, name):
    p = Path(folder) / name
    if not p.exists():
        return None
    try:
        return pd.read_csv(p, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:
        return None


def _is_money(col):
    c = str(col).lower()
    return any(w in c for w in MONEY_WORDS) and "grants" not in c and "share" not in c


def _coerce(df):
    """Numbers stored as text -> numbers, so currency formats and sorting work."""
    df = df.copy()
    for c in df.columns:
        conv = pd.to_numeric(df[c], errors="coerce")
        if len(df) and conv.notna().sum() == (df[c].astype(str).str.strip() != "").sum() and conv.notna().any():
            df[c] = conv.where(conv.notna(), None)
    return df


ACRONYMS = {"nih": "NIH", "nsf": "NSF", "ic": "IC", "fy": "FY", "fys": "FYs", "pi": "PI", "pis": "PIs",
            "pmids": "PMIDs", "uc": "UC", "n": "N"}


def _pretty(c):
    words = str(c).replace("_", " ").split()
    words = [ACRONYMS.get(w.lower(), w) for w in words]
    s = " ".join(words)
    return s[:1].upper() + s[1:]


def _table(wb, name, df, money=None, pct=None, widths=None):
    ws = wb.create_sheet(name[:31])
    money = set(money if money is not None else [c for c in df.columns if _is_money(c)])
    pct = set(pct or [])
    ws.append([_pretty(c) for c in df.columns])
    for cell in ws[1]:
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else
                   (v.isoformat() if isinstance(v, (date, pd.Timestamp)) else v) for v in row])
    for j, c in enumerate(df.columns, start=1):
        letter = get_column_letter(j)
        fmt = MONEY if c in money else PCT if c in pct else None
        wrap = str(c).lower() in WRAP_COLS
        for cell in ws[letter][1:]:
            if fmt and isinstance(cell.value, (int, float)):
                cell.number_format = fmt
            if wrap:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        longest = max([len(str(_pretty(c)))] + [len(f"{v:,.0f}") + 2 if isinstance(v, (int, float)) and c in money
                                                 else len(str(v)) for v in df[c].tolist()[:500]])
        ws.column_dimensions[letter].width = (widths or {}).get(c, min(60 if wrap else 40, max(9, longest + 2)))
    ws.freeze_panes = "A2"
    if len(df):
        ws.auto_filter.ref = ws.dimensions
    return ws


def _block(block, keys=("grants", "dollars")):
    return {str(k): {kk: _num((v or {}).get(kk)) if isinstance(v, dict) else _num(v) for kk in keys}
            for k, v in (block or {}).items()}


def _side_by_side(held, linked, label, rule="window_years"):
    """Held-by-users and linked-to-papers next to each other. Never summed. The column names carry each
    measure's dollar rule, because the two can differ."""
    h, l_ = _block(held), _block(linked)
    keys = sorted(set(h) | set(l_), key=lambda k: (-h.get(k, {}).get("dollars", 0), -l_.get(k, {}).get("dollars", 0), k))
    rows = [{label: k,
             "grants_held_by_users": int(h.get(k, {}).get("grants", 0)),
             "dollars_held_by_users": h.get(k, {}).get("dollars", 0),
             "grants_linked_to_core_papers": int(l_.get(k, {}).get("grants", 0)) if linked else None,
             "dollars_linked_to_core_papers": l_.get(k, {}).get("dollars", 0) if linked else None} for k in keys]
    df = pd.DataFrame(rows)
    if not linked:
        df = df.drop(columns=["grants_linked_to_core_papers", "dollars_linked_to_core_papers"])
    return df.rename(columns={"dollars_held_by_users": f"dollars_held_by_users ({rule})",
                              "dollars_linked_to_core_papers": "dollars_linked_to_core_papers (window_years)"})


def _summary_rows(S, window, fy):
    rule = dollar_rule(S)
    dol = dollar_words(rule, fy)
    u, h, l_ = S.get("usage") or {}, S.get("nih_held") or {}, S.get("nih_paper_linked") or {}
    cur, nsf = S.get("current") or {}, S.get("nsf") or {}
    a = h.get("active_at_window_end") or {}
    rows = [
        ("Core", S.get("core_name", ""), "", "The core facility this report covers."),
        ("Window", window, "", "Usage window (UC fiscal years, July-June)."),
        ("NIH fiscal years of the window", fy, "", "NIH fiscal years (October-September) with the same numbers as the "
         "window's UC fiscal years."),
        ("Dollar rule (held by users)", rule, "", S.get("dollar_rule_text") or dol),
        ("Usage source", S.get("usage_source", ""), "", "Where the orders came from."),
    ]
    if u:
        rows += [
            ("Core billings", u.get("billings"), "money", "Revenue orders completed in the window."),
            ("PIs who used the core", u.get("unique_pis"), "", "Distinct PPMS groups with a revenue order in the window."),
            ("Orders", u.get("orders"), "", "Revenue orders completed in the window."),
        ]
    if h:
        rows += [
            ("NIH grants held by core users", h.get("grants"), "",
             "Grants (core project numbers, each once) on which a PI who used the core in the window is a PI, "
             "counted only if the grant was active on a date that PI ordered."),
            ("Held grants with dollars counted", h.get("grants_with_dollars_counted"), "",
             f"Grants with any award record counted under the dollar rule ({rule})."),
            ("Core users holding NIH grants", h.get("core_users_with_grants"), "", "PIs who used the core and hold one or more of those grants."),
            (f"NIH dollars counted for grants held by core users ({rule})", held_dollars(h), "money",
             f"Sum of NIH award records for those grants: {dol}."),
            ("Latest-year award sum", h.get("latest_year_award_sum"), "money",
             "Each grant's most recent annual award in the window, summed: a one-year run rate."),
            ("Held grants active at window end", a.get("grants"), "", "Of the held grants, those with a project end on or after the window end."),
            (f"Their dollars ({rule})", held_dollars(a), "money", f"NIH dollars counted for those active grants: {dol}."),
            ("Top-10 grants' share of dollars", h.get("top10_share_of_dollars"), "pct", "How concentrated the dollars are."),
            ("Grants held by more than one core user", h.get("multi_user_grants"), "", "Counted once in every total."),
            ("Matched grants not active when used", h.get("not_active_when_used"), "",
             "Name and institution matched, but the grant was not active on any date its holder ordered. Not counted."),
            ("Institution mismatches to review", h.get("institution_mismatches_to_review"), "",
             "Name matched but the award is at another institution. Not counted; see 'To review'."),
            ("Users without a confirmed institution", h.get("users_without_confirmed_institution"), "",
             "Confirm these in institutions.csv and re-run 'grants'."),
        ]
    if l_:
        rows += [
            ("Core papers checked", l_.get("papers_checked"), "", "Papers that name the core (ucd-core-financials publications check)."),
            ("Core papers with an NIH grant link", l_.get("papers_with_grants"), "", "Papers that NIH RePORTER links to one or more grants."),
            ("NIH grants linked to core papers", l_.get("grants"), "",
             "Separate measure. Overlaps the held count and is never added to it."),
            (f"NIH dollars linked to core papers, {fy} (window_years)", held_dollars(l_), "money",
             "NIH award records for those grants in the window's NIH fiscal years. Paper-linked grants have no "
             "order dates, so this rule never changes."),
            ("Linked grants also held by core users", l_.get("also_held_by_users"), "", "The overlap between the two measures."),
        ]
    if cur:
        rows += [
            (f"Held grants active on {cur.get('as_of', '')}", cur.get("grants"), "", "Core users' NIH grants active on the run date."),
            ("Their latest-year award sum", cur.get("latest_year_award_sum"), "money", "Most recent annual award of each, summed."),
        ]
    if nsf:
        rows += [
            ("NSF awards held by core users", nsf.get("awards"), "",
             "NSF awards on which a core user is lead PI, active on a date that user ordered."),
            ("Core users holding NSF awards", nsf.get("core_users"), "", "Distinct core users among those PIs."),
            ("NSF obligated total (whole award)", nsf.get("obligated_total"), "money",
             "Total obligated to date on those awards (NSF Award Search). NSF gives one total per award, not per year."),
        ]
    return rows


def run(cfg):
    out = Path(cfg.folder) / "out" / "impact"
    internal = out / "internal"
    S = find_summary(cfg)
    frames = {k: _read(internal, v) for k, v in CSVS.items()}
    if S is None and all(v is None for v in frames.values()):
        raise SystemExit(f"Nothing to report in {out}: run 'grants' first.")
    S = S or {}
    window, fy = window_text(S, cfg)
    wb = Workbook()
    wb.remove(wb.active)
    written, skipped = [], []

    def add(name, fn):
        try:
            got = fn()
        except Exception as e:
            skipped.append({"sheet": name, "reason": f"error: {e}"})
            return
        if got is None:
            skipped.append({"sheet": name, "reason": "no data from the grants run"})
        else:
            written.append(name)

    def summary():
        rows = _summary_rows(S, window, fy)
        ws = wb.create_sheet("Summary")
        ws.append(["Measure", "Value", "Definition"])
        for cell in ws[1]:
            cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        for m, v, kind, d in rows:
            ws.append([m, v, d])
            c = ws.cell(ws.max_row, 2)
            c.number_format = MONEY if kind == "money" else PCT if kind == "pct" else "#,##0" if isinstance(v, (int, float)) else "General"
            c.alignment = Alignment(horizontal="right" if isinstance(v, (int, float)) else "left")
            ws.cell(ws.max_row, 3).alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 44, 26
        ws.column_dimensions["C"].width = 90
        ws.freeze_panes = "A2"
        return ws

    held, linked = S.get("nih_held") or {}, S.get("nih_paper_linked") or {}
    add("Summary", summary)
    add("By NIH institute", lambda: _table(wb, "By NIH institute", _side_by_side(
        held.get("by_institute"), linked.get("by_institute"), "nih_institute", dollar_rule(S)))
        if held.get("by_institute") or linked.get("by_institute") else None)
    add("By activity code", lambda: _table(wb, "By activity code", _side_by_side(
        held.get("by_activity_code"), linked.get("by_activity_code"), "activity_code", dollar_rule(S)))
        if held.get("by_activity_code") or linked.get("by_activity_code") else None)

    def by_fy():
        nih = held.get("by_fiscal_year") or {}
        use = (S.get("usage") or {}).get("by_fiscal_year") or {}
        if not nih and not use:
            return None
        keys = sorted(set(map(str, nih)) | set(map(str, use)))
        rows = [{"fiscal_year": k,
                 f"nih_dollars_held_by_users (NIH FY, Oct-Sep; {dollar_rule(S)})": _num(nih.get(k, {}).get("dollars") if isinstance(nih.get(k), dict) else nih.get(k)) if nih else None,
                 "core_billings (UC FY, Jul-Jun)": _num((use.get(k) or {}).get("billings")) if use else None,
                 "core_pis (UC FY)": int(_num((use.get(k) or {}).get("pis"))) if use else None,
                 "core_orders (UC FY)": int(_num((use.get(k) or {}).get("orders"))) if use else None} for k in keys]
        df = pd.DataFrame(rows).dropna(axis=1, how="all")
        return _table(wb, "By fiscal year", df, money=[c for c in df.columns if "dollars" in c or "billings" in c])
    add("By fiscal year", by_fy)

    def by_college():
        nih = held.get("by_college") or {}
        use = (S.get("usage") or {}).get("by_college") or {}
        if not nih and not use:
            return None
        keys = sorted(set(nih) | set(use), key=lambda k: (-_num((nih.get(k) or {}).get("dollars")), k))
        df = pd.DataFrame([{"college": k,
                            "core_pis": int(_num((use.get(k) or {}).get("pis"))),
                            "core_billings": _num((use.get(k) or {}).get("billings")),
                            "nih_grants_held": int(_num((nih.get(k) or {}).get("grants"))),
                            "nih_dollars_held": _num((nih.get(k) or {}).get("dollars"))} for k in keys])
        return _table(wb, "By college", df, money=["core_billings", "nih_dollars_held"])
    add("By college", by_college)

    for sheet, key in (("Grants held by users", "held"), ("Grants linked to core papers", "linked"),
                       ("Core users", "users"), ("To review", "review"), ("NSF", "nsf")):
        df = frames[key]
        if df is None or (key == "nsf" and df.empty):
            add(sheet, lambda: None)
            continue
        df = _coerce(df)
        sort = next((c for c in ("dollars_counted", "fundsObligatedAmt", "obligated", "billings") if c in df.columns),
                    None)
        if sort:
            df = df.sort_values(sort, ascending=False, na_position="last")
        add(sheet, lambda df=df, sheet=sheet: _table(wb, sheet, df))

    def notes():
        ws = wb.create_sheet("Notes")
        ws.append(["Topic", "Note"])
        for cell in ws[1]:
            cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        lines = [("Core", S.get("core_name") or cfg.core_name), ("Window", window), ("NIH fiscal years", fy),
                 ("Dollar rule", f"{dollar_rule(S)}: {S.get('dollar_rule_text') or dollar_words(dollar_rule(S), fy)}"),
                 ("Date run", date.today().isoformat())] + METHOD
        for n in S.get("notes") or []:
            lines.append(("Run note", str(n)))
        if S.get("skipped_not_a_person"):
            lines.append(("Skipped, not a person", "; ".join(map(str, S["skipped_not_a_person"]))))
        if S.get("lookup_failed"):
            lines.append(("Lookup failed (re-run 'grants')", "; ".join(map(str, S["lookup_failed"]))))
        if skipped:
            lines.append(("Sheets left out", "; ".join(f"{s['sheet']} ({s['reason']})" for s in skipped)))
        for t, n in lines:
            ws.append([t, n])
            ws.cell(ws.max_row, 2).alignment = Alignment(wrap_text=True, vertical="top")
            ws.cell(ws.max_row, 1).alignment = Alignment(vertical="top")
        ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 32, 110
        ws.freeze_panes = "A2"
        return ws
    add("Notes", notes)

    path = internal / "impact.xlsx"
    internal.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return {"path": str(path), "sheets": written, "skipped": skipped}
