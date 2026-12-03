"""out/impact/share/impact_figures.pptx: the figures as native, editable PowerPoint charts (offline).

Built from share/figure_data.json (written by figures.run) and summary.json. Aggregates only, like
the PNG figures: no PI names, no grant titles. Every chart can be restyled, re-coloured or have its
numbers edited in PowerPoint (right-click > Edit Data). Wording: grants are "held by" core users.
"""
import json
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import figures

FONT = "Calibri"
NAVY = RGBColor(0x1F, 0x4E, 0x79)
GOLD = RGBColor(0xC9, 0x8A, 0x00)
INK = RGBColor(0x22, 0x22, 0x22)
GREY = RGBColor(0x5B, 0x5B, 0x5B)
LIGHT = RGBColor(0xD9, 0xD9, 0xD9)
MONEY = '[>=1000000000]$#,##0.00,,,"B";[>=1000000]$#,##0.0,,"M";$#,##0,"K"'
COUNT = "#,##0"
W, H = Inches(13.333), Inches(7.5)
M = Inches(0.6)


def _emu(*v):
    """Whole EMUs: PowerPoint refuses a file with a fractional position or size (other tools accept it)."""
    return [Emu(int(round(x))) for x in v]


def _text(slide, x, y, w, h, text, size, color=INK, bold=False, align=PP_ALIGN.LEFT, name=None):
    box = slide.shapes.add_textbox(*_emu(x, y, w, h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = color
    return box


def _frame(prs, title, subtitle, caption):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _text(s, M, Inches(0.4), W - 2 * M, Inches(0.7), title, 30, bold=True, name="Title")
    if subtitle:
        _text(s, M, Inches(1.1), W - 2 * M, Inches(0.5), subtitle, 15, GREY, name="Subtitle")
    if caption:
        _text(s, M, Inches(6.55), W - 2 * M, Inches(0.8), caption, 10, GREY, name="Caption")
    return s


def _chart(slide, kind, cats, values, fmt, x, y, w, h, title=None, colors=None):
    data = CategoryChartData(number_format=fmt)
    data.categories = cats
    data.add_series(title or "Value", values)
    gf = slide.shapes.add_chart(kind, *_emu(x, y, w, h), data)
    ch = gf.chart
    ch.has_legend = False
    ch.font.name, ch.font.size, ch.font.color.rgb = FONT, Pt(12), INK
    if title:
        ch.has_title = True
        ch.chart_title.text_frame.text = title
        r = ch.chart_title.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(14), False, GREY, FONT
    else:
        ch.has_title = False
    plot = ch.plots[0]
    plot.gap_width = 60
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.color.rgb = Pt(12), INK
    ser = plot.series[0]
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = NAVY
    for i, c in enumerate(colors or []):
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = c
    va, ca = ch.value_axis, ch.category_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    va.maximum_scale = max(values or [1]) * 1.18 or 1
    ca.format.line.color.rgb = LIGHT
    ca.tick_labels.font.size = Pt(12)
    ca.has_major_gridlines = False
    if kind == XL_CHART_TYPE.BAR_CLUSTERED:
        ca.reverse_order = True               # biggest on top, as in the PNG figures
    return gf


def _short_money(v):
    """Headline figure that fits a stat card: $278M, $1.7B."""
    v = float(v or 0)
    if v >= 1e9:
        return f"${v / 1e9:.1f}B"
    if v >= 1e6:
        return f"${v / 1e6:.0f}M"
    return figures.money(v)


def _box():
    return M, Inches(1.7), W - 2 * M, Inches(4.8)


def _hbar_slide(prs, fig, key, fmt, title, subtitle, cat_key):
    rows = fig["series"]
    s = _frame(prs, title, subtitle, fig.get("caption", ""))
    _chart(s, XL_CHART_TYPE.BAR_CLUSTERED, [r[cat_key] for r in rows], [r[key] for r in rows], fmt, *_box())


def build(cfg):
    share = cfg.sub("share")
    fd = share / "figure_data.json"
    if not fd.exists():
        raise SystemExit("No figure_data.json: run 'report' first.")
    D = json.loads(fd.read_text(encoding="utf-8"))
    S = figures.find_summary(cfg) or {}
    F = D.get("figures", {})
    core, window, fy, rule = D.get("core_name", ""), D.get("window", ""), D.get("nih_fiscal_years", ""), \
        D.get("dollar_rule", "")
    dol = figures.dollar_words(rule, fy) if rule else ""

    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H

    # headline numbers
    held, linked, usage = S.get("nih_held") or {}, S.get("nih_paper_linked") or {}, S.get("usage") or {}
    if held:
        s = _frame(prs, "NIH grants held by investigators who used the core",
                   f"{core} · {window}",
                   f"{held.get('grants', 0):,} NIH grants were held by {held.get('core_users_with_grants', 0):,} "
                   f"investigators who used the core between {window.replace(' – ', ' and ')}. A grant counts only if "
                   f"it was active when its holder used the core. Dollar rule {rule}: {dol}. Source: NIH RePORTER. "
                   "\"Held by\" says who holds each grant, not what the grant paid for.")
        stats = [(f"{usage.get('unique_pis', 0):,}", "PI groups ordered from the core"),
                 (f"{held.get('core_users_with_grants', 0):,}", "of them held an NIH grant while using the core"),
                 (f"{held.get('grants', 0):,}", "NIH grants active when their holder ordered"),
                 (_short_money(figures.held_dollars(held)), "NIH award dollars for those grants (" + rule + ")")]
        if not usage.get("unique_pis"):
            stats = stats[1:]
        cw = (W - 2 * M - Inches(0.4) * (len(stats) - 1)) / len(stats)
        for i, (num, lab) in enumerate(stats):
            x = M + i * (cw + Inches(0.4))
            _text(s, x, Inches(2.4), cw, Inches(1.2), num, 48, NAVY, bold=True, name=f"Stat {i + 1}")
            _text(s, x, Inches(3.7), cw, Inches(1.2), lab, 16, INK, name=f"Stat {i + 1} label")
        if linked.get("grants"):
            _text(s, M, Inches(5.3), W - 2 * M, Inches(0.8),
                  f"Separately, {linked['grants']:,} NIH grants are cited by papers that name the core "
                  f"({linked.get('also_held_by_users', 0):,} appear in both measures; the two are never added).",
                  16, GREY, name="Paper-linked note")

    if "nih_dollars_by_institute" in F:
        _hbar_slide(prs, F["nih_dollars_by_institute"], "dollars", MONEY,
                    "NIH award dollars held by core users, by institute", f"{core} · {dol}", "institute")
    if "nih_grants_by_institute" in F:
        _hbar_slide(prs, F["nih_grants_by_institute"], "grants", COUNT,
                    "NIH grants held by core users, by institute", f"{core} · number of grants, each counted once",
                    "institute")
    if "nih_by_activity_code" in F:
        fig = F["nih_by_activity_code"]
        rows = fig["series"]
        s = _frame(prs, "NIH grants held by core users, by activity code",
                   f"{core} · top codes by dollars · dollar rule: {rule}", fig.get("caption", ""))
        x, y, w, h = _box()
        half = (w - Inches(0.4)) / 2
        cats = [r["activity_code"] for r in rows]
        _chart(s, XL_CHART_TYPE.BAR_CLUSTERED, cats, [r["grants"] for r in rows], COUNT, x, y, half, h, "Grants")
        _chart(s, XL_CHART_TYPE.BAR_CLUSTERED, cats, [r["dollars"] for r in rows], MONEY,
               x + half + Inches(0.4), y, half, h, "Award dollars")
    if "nih_dollars_by_fiscal_year" in F:
        fig = F["nih_dollars_by_fiscal_year"]
        rows = fig["series"]
        s = _frame(prs, "NIH award dollars held by core users, by NIH fiscal year",
                   f"{core} · {dol} · NIH fiscal year runs October–September", fig.get("caption", ""))
        _chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, [f"FY{r['nih_fiscal_year']}" for r in rows],
               [r["dollars"] for r in rows], MONEY, *_box())
    if "nih_held_vs_paper_linked" in F:
        fig = F["nih_held_vs_paper_linked"]
        rows = {r["measure"]: r for r in fig["series"]}
        h_, l_ = rows.get("held_by_core_users", {}), rows.get("linked_to_core_papers", {})
        ov = fig.get("overlap_grants", 0)
        s = _frame(prs, "Two separate measures of NIH funding around the core",
                   f"{core} · {ov} grants appear in both measures; the two are never added together",
                   fig.get("caption", ""))
        x, y, w, h = _box()
        half = (w - Inches(0.4)) / 2
        cats = ["Held by core users", "Linked to core papers"]
        _chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, cats, [h_.get("grants", 0), l_.get("grants", 0)], COUNT,
               x, y, half, h, "Grants", colors=[NAVY, GOLD])
        _chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, cats, [h_.get("dollars", 0), l_.get("dollars", 0)], MONEY,
               x + half + Inches(0.4), y, half, h, "Award dollars (rules differ, see note)", colors=[NAVY, GOLD])
    if "nih_dollars_by_college" in F:
        _hbar_slide(prs, F["nih_dollars_by_college"], "dollars", MONEY,
                    "NIH award dollars held by home-campus core users, by college",
                    f"{core} · home-campus users only · dollar rule: {rule}", "college")

    path = share / "impact_figures.pptx"
    prs.save(path)
    return str(path)
