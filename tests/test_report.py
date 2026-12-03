"""Figures and workbook from synthetic grants output (no network)."""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sample_data"))

import generate  # noqa: E402
from core_impact import config, figures, workbook  # noqa: E402

ALL_FIGS = {"nih_dollars_by_institute", "nih_grants_by_institute", "nih_by_activity_code",
            "nih_dollars_by_fiscal_year", "nih_held_vs_paper_linked", "nih_dollars_by_college"}
BANNED_WORDS = ("supported", "enabled", "generated")


@pytest.fixture()
def core(tmp_path):
    folder = tmp_path / "core"
    generate.write_outputs(folder / "out" / "impact")
    return folder


def _summary(folder):
    return folder / "out" / "impact" / "summary.json"


def _edit_summary(folder, fn):
    p = _summary(folder)
    s = json.loads(p.read_text(encoding="utf-8"))
    fn(s)
    p.write_text(json.dumps(s), encoding="utf-8")


def _people(folder):
    """Every person named in the fixture: PIs, co-PIs and core users."""
    internal = folder / "out" / "impact" / "internal"
    names = set()
    for f, cols in (("nih_grants.csv", ["all_pis", "core_users"]), ("nih_paper_linked_grants.csv", ["all_pis"]),
                    ("core_users.csv", ["pi"]), ("nsf_awards.csv", ["pi"])):
        d = pd.read_csv(internal / f, dtype=str).fillna("")
        for c in cols:
            for cell in d[c]:
                names |= {x.strip() for x in cell.split(";") if x.strip()}
    titles = set(pd.read_csv(internal / "nih_grants.csv", dtype=str).title)
    return names, titles


def test_all_figures_written(core):
    res = figures.run(config.load(core))
    share = core / "out" / "impact" / "share"
    for name in ALL_FIGS:
        assert (share / f"{name}.png").stat().st_size > 10_000
        assert (share / f"{name}.svg").exists()
    assert res["skipped"] == []
    data = json.loads((share / "figure_data.json").read_text(encoding="utf-8"))
    assert set(data["figures"]) == ALL_FIGS
    assert data["dollar_rule"] == "ordered_years"
    for name, f in data["figures"].items():
        assert "held by" in f["caption"].lower() or "linked" in f["caption"].lower()
        assert "ordered_years" in f["caption"] or "each holder used the core" in f["caption"]
        assert "NIH RePORTER" in f["caption"]


def test_figures_hold_no_names_or_titles(core):
    figures.run(config.load(core))
    names, titles = _people(core)
    share = core / "out" / "impact" / "share"
    texts = {"figure_data.json": (share / "figure_data.json").read_text(encoding="utf-8")}
    for svg in share.glob("*.svg"):
        texts[svg.name] = " ".join(re.findall(r">([^<>]+)<", svg.read_text(encoding="utf-8")))
    assert len(names) > 10
    for fname, text in texts.items():
        low = text.lower()
        for n in names:
            last = n.split(",")[0].strip().lower()
            assert not re.search(rf"\b{re.escape(last)}\b", low), f"{last!r} appears in {fname}"
        for t in titles:
            assert t.lower() not in low, f"a grant title appears in {fname}"
        for w in BANNED_WORDS:
            assert w not in low, f"'{w}' appears in {fname}"


def test_held_vs_linked_are_not_summed(core):
    figures.run(config.load(core))
    s = json.loads(_summary(core).read_text(encoding="utf-8"))
    d = json.loads((core / "out/impact/share/figure_data.json").read_text(encoding="utf-8"))
    f = d["figures"]["nih_held_vs_paper_linked"]
    assert [x["grants"] for x in f["series"]] == [s["nih_held"]["grants"], s["nih_paper_linked"]["grants"]]
    assert f["overlap_grants"] == s["nih_paper_linked"]["also_held_by_users"]


def test_top12_plus_other(core):
    def many_ics(s):
        s["nih_held"]["by_institute"] = {f"IC{i:02d}": {"grants": i, "dollars": i * 100_000} for i in range(1, 19)}
    _edit_summary(core, many_ics)
    figures.run(config.load(core))
    d = json.loads((core / "out/impact/share/figure_data.json").read_text(encoding="utf-8"))
    series = d["figures"]["nih_dollars_by_institute"]["series"]
    assert len(series) == 13 and series[-1]["institute"].startswith("Other")
    assert series[-1]["dollars"] == sum(i * 100_000 for i in range(1, 7))


def test_missing_sections_are_skipped(core):
    def strip(s):
        s.pop("nih_paper_linked")
        s["nih_held"].pop("by_college")
        s["nih_held"]["by_fiscal_year"] = {}
        s.pop("nsf")
        s.pop("current")
    _edit_summary(core, strip)
    (core / "out/impact/internal/nsf_awards.csv").unlink()
    (core / "out/impact/internal/nih_paper_linked_grants.csv").unlink()
    cfg = config.load(core)
    res = figures.run(cfg)
    skipped = {s["figure"] for s in res["skipped"]}
    assert skipped == {"nih_held_vs_paper_linked", "nih_dollars_by_college", "nih_dollars_by_fiscal_year"}
    wb = workbook.run(cfg)
    assert {s["sheet"] for s in wb["skipped"]} == {"Grants linked to core papers", "NSF"}
    book = load_workbook(wb["path"])
    assert "NSF" not in book.sheetnames and "Summary" in book.sheetnames


def test_empty_summary_still_works(core):
    _summary(core).write_text(json.dumps({"core_name": "X"}), encoding="utf-8")
    cfg = config.load(core)
    res = figures.run(cfg)
    assert res["figures"] == [] and len(res["skipped"]) == len(ALL_FIGS)
    assert Path(workbook.run(cfg)["path"]).exists()


def test_nothing_to_report(tmp_path):
    cfg = config.load(tmp_path)
    with pytest.raises(SystemExit):
        figures.run(cfg)
    with pytest.raises(SystemExit):
        workbook.run(cfg)


def test_workbook_sheets_and_formats(core):
    res = workbook.run(config.load(core))
    book = load_workbook(res["path"])
    assert book.sheetnames == ["Summary", "By NIH institute", "By activity code", "By fiscal year", "By college",
                               "Grants held by users", "Grants linked to core papers", "Core users", "To review",
                               "NSF", "Notes"]
    for ws in book.worksheets:
        assert ws.freeze_panes == "A2", ws.title
    s = json.loads(_summary(core).read_text(encoding="utf-8"))
    summ = {r[0]: r for r in book["Summary"].iter_rows(min_row=2, values_only=True)}
    assert summ["NIH grants held by core users"][1] == s["nih_held"]["grants"]
    assert all(r[2] is not None for r in summ.values())          # each headline has its definition slot
    ws = book["Grants held by users"]
    head = [c.value for c in ws[1]]
    col = head.index("Dollars counted") + 1
    assert ws.cell(2, col).number_format.startswith('"$"')
    assert ws.max_row - 1 == s["nih_held"]["grants"]
    ic = book["By NIH institute"]
    held = sum(r[1] for r in ic.iter_rows(min_row=2, values_only=True))
    assert held == s["nih_held"]["grants"]                        # held column alone, never summed with linked
    notes = " ".join(str(c.value) for row in book["Notes"].iter_rows() for c in row)
    assert "held by" in notes and "never added" in notes
    assert "Dollar rule" in notes and "ordered_years" in notes and "active on a date" in notes
    assert summ["Dollar rule (held by users)"][1] == "ordered_years"


def test_whole_grant_figures_label_the_rule_and_fold_old_years(core):
    def whole(s):
        s["dollar_rule"] = s["nih_held"]["dollar_rule"] = "whole_grant"
        s["nih_held"]["by_fiscal_year"] = {str(y): 1000 for y in range(1990, 2027)}
    _edit_summary(core, whole)
    figures.run(config.load(core))
    d = json.loads((core / "out/impact/share/figure_data.json").read_text(encoding="utf-8"))
    fy = d["figures"]["nih_dollars_by_fiscal_year"]
    assert len(fy["series"]) == 12 and fy["series"][0]["dollars"] == 1000 * (2016 - 1990)
    assert "whole_grant" in fy["caption"] and "FY1985" in fy["caption"]
    linked = d["figures"]["nih_held_vs_paper_linked"]["caption"]
    assert "whole_grant" in linked and "window's fiscal years" in linked


def test_editable_pptx(core):
    """Native charts PowerPoint can open: whole-EMU positions, no names, held-by wording."""
    import zipfile
    from pptx import Presentation
    from core_impact import slides
    cfg = config.load(core)
    figures.run(cfg)
    path = Path(slides.build(cfg))
    prs = Presentation(path)
    charts = [sh for s in prs.slides for sh in s.shapes if sh.has_chart]
    assert len(prs.slides) == 1 + len(ALL_FIGS) and len(charts) >= len(ALL_FIGS)
    with zipfile.ZipFile(path) as z:
        xml = " ".join(z.read(n).decode("utf-8") for n in z.namelist()
                       if n.startswith(("ppt/slides/slide", "ppt/charts/chart")) and n.endswith(".xml"))
    assert not re.search(r'<a:(?:off|ext) [^>]*="\d+\.\d+"', xml)     # PowerPoint refuses fractional EMUs
    names, titles = _people(core)
    text = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame) + " " + xml
    for n in names | titles:
        assert n not in text, n
    low = text.lower()
    assert all(f" {w} by" not in low and f"core {w}" not in low for w in BANNED_WORDS)
