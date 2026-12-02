"""Read what ucd-core-financials left in the core folder (read-only), or fall back to a raw
PPMS 'Overall core usage report' export.

Frames returned here are the contract the rest of the package relies on:

orders(cfg)  -> pi, user, date, amount, order, affiliation, fin_account, institution_hint, source, department
                (department: PPMS usage-report 'Department', '' for orders.csv)
order_dates(cfg) -> {PI key: sorted order dates in the window}
users(cfg)   -> pi, last, first, affiliation, college, department, institution, institution_source,
                institution_confirmed, first_use, last_use, orders, billings, excluded
papers(cfg)  -> key, pmid, doi, title, journal, date, lab, status, verdict, core_paper
"""
import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd

from .names import parse_pi, norm

ORDERS_CSV = Path("out/internal/data/orders.csv")
PUBS_XLSX = Path("out/internal/publications.xlsx")
REVIEWED = Path("out/internal/paper_review/reviewed.json")
USAGE_SIG = {"PI", "Institution", "Affiliation", "Total", "Order/Session Ref", "Date Completed/ Session date"}
INSTITUTIONS = "institutions.csv"          # ours: group, institution, source, confirmed
AFFILIATIONS = "affiliations.csv"          # ucd-core-financials: group, affiliation, college, department, ...
ORDER_COLS = ["pi", "user", "date", "amount", "order", "affiliation", "fin_account", "institution_hint", "source"]
CORE_STATUS = "names the core"
CORE_VERDICTS = {"likely_core", "credits_core"}


def _key(s):
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


def _read_table(path):
    """csv/xlsx -> list of DataFrames. PPMS xlsx exports can carry a malformed autoFilter openpyxl rejects."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        return [pd.read_csv(path, low_memory=False)]
    try:
        return list(pd.read_excel(path, sheet_name=None).values())
    except ValueError:
        buf = io.BytesIO()
        with zipfile.ZipFile(path) as zi, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                data = zi.read(it.filename)
                if it.filename.startswith("xl/worksheets/") and it.filename.endswith(".xml"):
                    x = data.decode("utf-8", "ignore")
                    x = re.sub(r"<autoFilter[^>]*/>", "", x)
                    x = re.sub(r"<autoFilter[^>]*>.*?</autoFilter>", "", x, flags=re.S)
                    data = x.encode("utf-8")
                zo.writestr(it, data)
        buf.seek(0)
        return list(pd.read_excel(buf, sheet_name=None).values())


def usage_reports(folder):
    """PPMS Overall core usage report exports in the folder (recognised by columns), oldest first."""
    found = []
    for p in sorted(Path(folder).glob("*.*"), key=lambda q: q.stat().st_mtime):
        if p.suffix.lower() not in (".csv", ".xlsx", ".xls") or p.name.startswith("~$"):
            continue
        try:
            for df in _read_table(p):
                if USAGE_SIG <= set(map(str, df.columns)):
                    found.append((p, df))
                    break
        except Exception:
            continue
    return found


def _from_financials(folder):
    d = pd.read_csv(folder / ORDERS_CSV, low_memory=False)
    if "is_revenue" in d.columns:
        d = d[d.is_revenue.astype(str).str.lower().isin(["true", "1", "y", "yes"])]
    date = pd.to_datetime(d["completed"], errors="coerce") if "completed" in d.columns \
        else pd.Series(pd.NaT, index=d.index)
    for c in ("accepted", "ordered"):
        if c in d.columns:
            date = date.fillna(pd.to_datetime(d[c], errors="coerce"))
    return pd.DataFrame({
        "pi": d["group"].astype(str).str.strip(), "user": d.get("user", ""), "date": date,
        "amount": pd.to_numeric(d.get("price"), errors="coerce").fillna(0), "order": d.get("order"),
        "affiliation": d.get("affiliation", ""), "fin_account": d.get("fin_account", ""),
        "institution_hint": "", "department": "", "source": "ucd-core-financials orders.csv"})


def _from_usage(reports):
    frames = []
    for i, (p, df) in enumerate(reports):
        df = df.copy()
        df["_file"] = i
        frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d = d[d["_file"] == d.groupby("Order/Session Ref")["_file"].transform("max")]   # newest export wins
    date = pd.to_datetime(d["Date Completed/ Session date"].astype(str).str.replace("/", "-").str[:10], errors="coerce")
    return pd.DataFrame({
        "pi": d["PI"].astype(str).str.strip(), "user": d.get("User", ""), "date": date,
        "amount": pd.to_numeric(d["Total"], errors="coerce").fillna(0), "order": d["Order/Session Ref"],
        "affiliation": d["Affiliation"], "fin_account": "",
        "institution_hint": d["Institution"].fillna("").astype(str).str.strip(),
        "department": d["Department"].fillna("").astype(str).str.strip() if "Department" in d.columns else "",
        "source": "PPMS Overall core usage report"})


def orders(cfg):
    """Every revenue order line, all dates (callers filter to the window). Aliases applied."""
    folder = Path(cfg.folder)
    reports = usage_reports(folder)
    if (folder / ORDERS_CSV).exists():
        d = _from_financials(folder)
        if reports:      # usage report present too: use it only to learn each PI's institution
            u = _from_usage(reports)
            m = u.assign(k=u.pi.map(_key)).groupby("k").institution_hint.agg(lambda s: s.mode().iat[0] if len(s.mode()) else "")
            d["institution_hint"] = d.pi.map(_key).map(m).fillna("")
    elif reports:
        d = _from_usage(reports)
    else:
        raise SystemExit(f"No usage data in {folder}: run ucd-core-financials 'build' first "
                         f"(expects {ORDERS_CSV}), or put a PPMS 'Overall core usage report' export in the folder.")
    alias = {_key(k): v for k, v in (cfg.aliases or {}).items()}
    d["pi"] = d.pi.map(lambda p: alias.get(_key(p), p))
    d = d[d.date.notna()].fillna({"user": "", "affiliation": "", "fin_account": "", "institution_hint": "",
                                  "department": ""})
    return d[ORDER_COLS + ["department"]].reset_index(drop=True)


def _side_table(folder, name):
    p = Path(folder) / name
    if not p.exists():
        return pd.DataFrame(columns=["group"])
    t = pd.read_csv(p, dtype=str).fillna("")
    t["k"] = t["group"].map(_key)
    return t.drop_duplicates("k")


def users(cfg, windowed=True):
    """One row per PI (PPMS group). institution is '' until institutions.csv supplies one."""
    d = orders(cfg)
    if windowed:
        d = d[(d.date >= pd.Timestamp(cfg.start)) & (d.date <= pd.Timestamp(cfg.end))]
    d = d.assign(k=d.pi.map(_key))
    mode = lambda s: (s[s.astype(str) != ""].mode().iat[0] if len(s[s.astype(str) != ""].mode()) else "")
    u = d.groupby("k").agg(pi=("pi", mode), affiliation=("affiliation", mode), hint=("institution_hint", mode),
                           department=("department", mode),
                           first_use=("date", "min"), last_use=("date", "max"),
                           orders=("order", "nunique"), billings=("amount", "sum")).reset_index()
    # PPMS usage reports carry 'COLLEGE: Department'; the prefix is the college unless affiliations.csv says otherwise
    u["college"] = u.department.astype(str).map(lambda s: s.split(":", 1)[0].strip() if ":" in s else "")
    aff, inst = _side_table(cfg.folder, AFFILIATIONS), _side_table(cfg.folder, INSTITUTIONS)
    for col in ("affiliation", "college", "department"):
        if col in aff.columns:
            m = aff.set_index("k")[col]
            got = u.k.map(m).fillna("")
            u[col] = got.where(got != "", u[col] if col in u.columns else "")
        elif col not in u.columns:
            u[col] = ""
    for col, default in (("institution", ""), ("source", ""), ("confirmed", "")):
        u["_" + col] = u.k.map(inst.set_index("k")[col]).fillna(default) if col in inst.columns else default
    u["institution"] = u["_institution"]
    u["institution_source"] = u["_source"]
    u["institution_confirmed"] = u["_confirmed"].astype(str).str.upper().isin(["Y", "YES", "TRUE", "1"])
    u["institution_hint"] = u["hint"]
    names = u.pi.map(parse_pi)
    u["last"], u["first"] = names.str[0], names.str[1]
    excl = {_key(x) for x in cfg.exclude_pis}
    u["excluded"] = u.k.isin(excl)
    cols = ["pi", "last", "first", "affiliation", "college", "department", "institution", "institution_source",
            "institution_confirmed", "institution_hint", "first_use", "last_use", "orders", "billings", "excluded"]
    return u[cols].sort_values("billings", ascending=False).reset_index(drop=True)


def order_dates(cfg, d=None):
    """{PI key (as users() keys PIs): sorted order dates inside the window}. Used to test whether a grant
    was active when its holder used the core. d: an orders(cfg) frame, if already read."""
    d = orders(cfg) if d is None else d
    d = d[(d.date >= pd.Timestamp(cfg.start)) & (d.date <= pd.Timestamp(cfg.end))]
    out = {}
    for k, x in d.groupby(d.pi.map(_key)).date:
        out[k] = sorted(pd.Timestamp(v) for v in pd.to_datetime(x).dt.normalize().unique())
    return out


def client_names(cfg):
    """Everyone who ever ordered: {(norm_last, norm_first)} from PI groups and submitting users (no window)."""
    d = orders(cfg)
    out = set()
    for p in pd.unique(d.pi):
        l, f = parse_pi(p)
        if f:
            out.add((norm(l), norm(f)))
    for p in pd.unique(d.user.astype(str)):
        parts = p.replace(",", " ").split()
        if len(parts) >= 2:           # PPMS User is 'Last First'
            out.add((norm(" ".join(parts[:-1])), norm(parts[-1])))
            out.add((norm(parts[0]), norm(parts[1])))
    return out


def papers(cfg):
    """Papers from the ucd-core-financials publications check. core_paper = it names the core, or a
    reviewer judged the work was done in the core. Empty frame if the check has not been run."""
    cols = ["key", "pmid", "doi", "title", "journal", "date", "lab", "status", "verdict", "core_paper"]
    p = Path(cfg.folder) / PUBS_XLSX
    if not p.exists():
        return pd.DataFrame(columns=cols)
    rows = []
    for name, df in pd.read_excel(p, sheet_name=None, dtype=str).items():
        if "Title" not in df.columns or "Status" not in df.columns:
            continue
        df = df.fillna("")
        for r in df.to_dict("records"):
            link = r.get("Link", "")
            doi = link.split("doi.org/", 1)[1] if "doi.org/" in link else r.get("DOI", "")
            pmid = re.sub(r"\D", "", str(r.get("PMID", "")).split(".")[0])
            rows.append(dict(pmid=pmid, doi=doi.lower(), title=r["Title"], journal=r.get("Journal", ""),
                             date=r.get("Published", ""), lab=r.get("Lab (PPMS group)", ""), status=r["Status"],
                             verdict=str(r.get("Review", "")).strip().lower().replace(" ", "_")))
    d = pd.DataFrame(rows)
    if d.empty:
        return pd.DataFrame(columns=cols)
    d["key"] = d.pmid.where(d.pmid != "", d.doi.where(d.doi != "", d.title.map(_key)))
    rv = Path(cfg.folder) / REVIEWED
    if rv.exists():
        try:
            raw = json.loads(rv.read_text(encoding="utf-8"))
            items = raw.items() if isinstance(raw, dict) else [(x.get("key"), x) for x in raw]
            verdicts = {str(k): str((v or {}).get("verdict", "")).lower() for k, v in items if isinstance(v, dict)}
            d["verdict"] = d.key.map(verdicts).fillna(d.verdict)
        except Exception:
            pass
    # a paper listed on two sheets keeps the row that names the core
    d = d.assign(_rank=~d.status.str.lower().str.startswith(CORE_STATUS)).sort_values("_rank", kind="stable").drop_duplicates("key")
    d["core_paper"] = d.status.str.lower().str.startswith(CORE_STATUS) | d.verdict.isin(CORE_VERDICTS)
    return d[cols].reset_index(drop=True)
