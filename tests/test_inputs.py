"""Input layouts: ucd-core-financials orders.csv, and raw PPMS Overall usage report exports.
All names and institutions here are invented."""
import os
import time

import pandas as pd
import pytest
import yaml

from core_impact import config, inputs

ORDER_COLS = ["order", "user", "group", "fin_account", "service", "service_group", "unit_price", "qty", "price",
              "invoiced", "ordered", "accepted", "completed", "assigned_to", "fy", "is_revenue", "affiliation"]
USAGE_COLS = ["PI", "Institution", "Affiliation", "Total", "Order/Session Ref", "Date Completed/ Session date",
              "Department", "User"]

IMPACT = {
    "core_name": "Example Imaging Core", "short_name": "EIC", "home_institution": "Lakeside University",
    "window": {"start": "2023-07-01", "end": "2026-06-30"},
    "exclude_pis": ["Hollowmere, Dace"],
    "aliases": {"Imaging Core Account": "Quillfeather, Ansel"},
    "own_grants": ["S10 OD000009"],
}

# group, affiliation, fin_account, price, completed
ORDERS = [
    ("Quillfeather, Ansel", "UCD", "K30ABC", 1000, "2024-01-10"),
    ("Quillfeather, Ansel", "UCD", "K30ABC", 500, "2025-08-01"),
    ("Imaging Core Account", "UCD", "K30XYZ", 250, "2025-09-01"),          # alias -> Quillfeather
    ("Brindlewood, Corra", "UCD", "K30DEF", 800, "2024-03-03"),
    ("Marrowgate, Teodric", "External Academic", "EXTERNAL - tmarrow@northfield.example.edu", 2000, "2025-02-02"),
    ("Pellucid, Ovra", "External Academic", "EXTERNAL - op@nowhere.example.org", 300, "2024-05-05"),
    ("Hollowmere, Dace", "UCD", "K30HHH", 50, "2024-06-06"),                # excluded (core director)
    ("Labshare", "UCD", "K30LLL", 75, "2024-07-07"),                       # not a person
    ("Quillfeather, Ansel", "UCD", "K30ABC", 9999, "2019-01-01"),          # before the window
]


def make_core(tmp_path, layout="financials", impact=None, affiliations=True):
    folder = tmp_path / "core"
    folder.mkdir()
    (folder / config.CONFIG_NAME).write_text(yaml.safe_dump(impact or IMPACT), encoding="utf-8")
    if layout == "financials":
        rows = []
        for i, (g, aff, acct, price, done) in enumerate(ORDERS):
            rows.append(dict(order=1000 + i, user="Someone Else", group=g, fin_account=acct, service="Scan",
                             service_group="Imaging", unit_price=price, qty=1, price=price, invoiced="", ordered=done,
                             accepted=done, completed=done, assigned_to="", fy="", is_revenue=True, affiliation=aff))
        rows.append(dict(rows[0], order=2000, price=12345, is_revenue=False))   # not revenue: dropped
        p = folder / inputs.ORDERS_CSV
        p.parent.mkdir(parents=True)
        pd.DataFrame(rows, columns=ORDER_COLS).to_csv(p, index=False)
        if affiliations:
            pd.DataFrame([{"group": "Quillfeather, Ansel", "affiliation": "UCD", "college": "Medicine", "department": "A"},
                          {"group": "Brindlewood, Corra", "affiliation": "UCD", "college": "Engineering",
                           "department": "B"}]).to_csv(folder / inputs.AFFILIATIONS, index=False)
    else:
        rows = []
        for i, (g, aff, acct, price, done) in enumerate(ORDERS):
            inst = {"UCD": "Lakeside University"}.get(aff, "Northfield State University" if "Marrowgate" in g else "")
            dept = "MED: Imaging" if aff == "UCD" else ""
            rows.append({"PI": g, "Institution": inst, "Affiliation": aff, "Total": price, "Order/Session Ref": f"R{i}",
                         "Date Completed/ Session date": done.replace("-", "/"), "Department": dept, "User": "Else Some"})
        pd.DataFrame(rows, columns=USAGE_COLS).to_csv(folder / "usage_old.csv", index=False)
    return folder


def test_financials_layout_orders(tmp_path):
    cfg = config.load(make_core(tmp_path))
    d = inputs.orders(cfg)
    assert 12345 not in set(d.amount)                         # is_revenue false dropped
    assert "Imaging Core Account" not in set(d.pi)            # alias applied
    assert (d.pi == "Quillfeather, Ansel").sum() == 4
    assert set(d.source) == {"ucd-core-financials orders.csv"}


def test_users_window_exclude_and_side_tables(tmp_path):
    cfg = config.load(make_core(tmp_path))
    u = inputs.users(cfg).set_index("pi")
    assert u.loc["Quillfeather, Ansel", "billings"] == 1750      # 2019 order outside the window
    assert u.loc["Quillfeather, Ansel", "college"] == "Medicine"
    assert bool(u.loc["Hollowmere, Dace", "excluded"])
    assert u.loc["Labshare", "first"] == ""
    assert not u.institution_confirmed.any()                      # no institutions.csv yet
    allu = inputs.users(cfg, windowed=False).set_index("pi")
    assert allu.loc["Quillfeather, Ansel", "billings"] == 1750 + 9999


def test_usage_report_layout_and_newest_export_wins(tmp_path):
    folder = make_core(tmp_path, layout="usage")
    old = folder / "usage_old.csv"
    d = pd.read_csv(old)
    d.loc[d["Order/Session Ref"] == "R0", "Total"] = 4321          # same order, corrected in a later export
    new = folder / "usage_new.csv"
    d[d["Order/Session Ref"] == "R0"].to_csv(new, index=False)
    t = time.time()
    os.utime(old, (t - 1000, t - 1000))
    os.utime(new, (t, t))
    cfg = config.load(folder)
    o = inputs.orders(cfg)
    assert list(o.loc[o.order == "R0", "amount"]) == [4321]
    assert set(o.source) == {"PPMS Overall core usage report"}
    u = inputs.users(cfg).set_index("pi")
    assert u.loc["Marrowgate, Teodric", "institution_hint"] == "Northfield State University"
    assert u.loc["Pellucid, Ovra", "institution_hint"] == ""          # empty cell is not the string 'nan'
    assert u.loc["Brindlewood, Corra", "college"] == "MED"           # college from the Department prefix


def test_newest_export_wins_reverse_order(tmp_path):
    folder = make_core(tmp_path, layout="usage")
    old = folder / "usage_old.csv"
    d = pd.read_csv(old)
    d.loc[d["Order/Session Ref"] == "R0", "Total"] = 4321
    stale = folder / "usage_stale.csv"
    d[d["Order/Session Ref"] == "R0"].to_csv(stale, index=False)
    t = time.time()
    os.utime(stale, (t - 2000, t - 2000))                               # the edited copy is the OLDER export
    os.utime(old, (t, t))
    o = inputs.orders(config.load(folder))
    assert list(o.loc[o.order == "R0", "amount"]) == [1000]


def test_no_usage_data_is_a_clear_error(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    with pytest.raises(SystemExit):
        inputs.orders(config.load(folder))


def test_papers_core_flag(tmp_path):
    folder = make_core(tmp_path)
    write_papers(folder, [("111", "Names the core"), ("222", "Names the core (acknowledgement)"),
                          ("333", "No mention")])
    p = inputs.papers(config.load(folder)).set_index("pmid")
    assert bool(p.loc["111", "core_paper"]) and bool(p.loc["222", "core_paper"])
    assert not bool(p.loc["333", "core_paper"])


def write_papers(folder, items):
    p = folder / inputs.PUBS_XLSX
    p.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame([{"Title": f"Invented study {pm}", "Status": st, "PMID": pm, "Journal": "J Invented",
                        "Published": "2025-01-01", "Lab (PPMS group)": "Quillfeather, Ansel"} for pm, st in items])
    df.to_excel(p, index=False, sheet_name="Papers")


def test_window_years():
    from datetime import date
    from core_impact import config
    assert config.default_window(date(2026, 12, 1), years=5) == (date(2021, 7, 1), date(2026, 6, 30))
    assert config.default_window(date(2026, 3, 1)) == (date(2022, 7, 1), date(2025, 6, 30))
