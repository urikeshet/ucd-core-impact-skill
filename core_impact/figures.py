"""Presentation figures from the last 'grants' run (offline).

Reads out/impact/summary.json and writes PNG (200 dpi) + SVG into out/impact/share/, plus
share/figure_data.json with the numbers behind each figure. Aggregates only: no PI names and no
grant titles ever reach a figure. Wording rule: grants are "held by" core users, never
"supported", "enabled" or "generated" by the core. Every caption names the dollar rule of the run
(summary.json dollar_rule); paper-linked dollars always use the window's NIH fiscal years.
"""
import json
import textwrap
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE = "#1F4E79"       # the one colour; dark enough for white backgrounds and projectors
GOLD = "#C98A00"       # second series only where two measures sit side by side (blue/gold is colour-blind safe)
GREY = "#5B5B5B"
LIGHT = "#D9D9D9"
TOP_IC, TOP_CODES = 12, 10
SOURCE = "Source: NIH RePORTER."

STYLE = {
    "font.family": "DejaVu Sans", "font.size": 13, "axes.titlesize": 17, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.labelsize": 13, "axes.labelcolor": GREY, "axes.edgecolor": LIGHT,
    "axes.spines.top": False, "axes.spines.right": False, "xtick.color": GREY, "ytick.color": "#222222",
    "xtick.labelsize": 12, "ytick.labelsize": 12, "figure.facecolor": "white", "axes.facecolor": "white",
    "svg.fonttype": "none",       # keep text as text: editable in slides, and checkable by tests
    "savefig.facecolor": "white",
}


# --------------------------------------------------------------------------- helpers
def find_summary(cfg):
    """summary.json from the grants run: out/impact/summary.json (or internal/summary.json)."""
    for p in (Path(cfg.folder) / "out" / "impact" / "summary.json",
              Path(cfg.folder) / "out" / "impact" / "internal" / "summary.json"):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def _d(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except Exception:
        return None


def window_text(summary, cfg):
    w = (summary or {}).get("window") or {}
    s, e = _d(w.get("start")) or cfg.start, _d(w.get("end")) or cfg.end
    fys = w.get("nih_fiscal_years") or cfg.fiscal_years
    fmt = lambda d: f"{d.day} {d:%b %Y}"
    fy = f"FY{min(fys)}" if len(fys) == 1 else f"FY{min(fys)}–{max(fys)}"
    return f"{fmt(s)} – {fmt(e)}", fy


def dollar_rule(summary):
    """The held-by dollar rule of the run. Summaries written before the rule existed used window_years."""
    return (summary or {}).get("dollar_rule") or "window_years"


def dollar_words(rule, fy):
    """Short words for a subtitle or caption: which dollars a held-by figure shows."""
    return {"ordered_years": "dollars for each grant's budget years in which a holder used the core",
            "whole_grant": "dollars over each grant's whole life (RePORTER award data from FY1985)",
            "window_years": f"dollars in NIH {fy}"}[rule]


def held_dollars(block):
    """dollars_counted, or awarded_in_window_fys from a summary written before the rename."""
    block = block or {}
    return block.get("dollars_counted", block.get("awarded_in_window_fys"))


def money(v):
    v = float(v or 0)
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.1f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:.0f}K"
    return f"${v:,.0f}"


def _num(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _series(block, key):
    """{name: {key: n}} -> [(name, n)], biggest first, zeros dropped."""
    out = [(str(k), _num((v or {}).get(key) if isinstance(v, dict) else v)) for k, v in (block or {}).items()]
    return sorted([x for x in out if x[1] > 0], key=lambda x: (-x[1], x[0]))


def _top(pairs, n, other="Other"):
    if len(pairs) <= n + 1:
        return pairs
    rest = sum(v for _, v in pairs[n:])
    return pairs[:n] + [(f"{other} ({len(pairs) - n})", rest)]


def _caption(fig, text):
    fig._ucd_caption = text
    fig.text(0.01, 0.015, "\n".join(textwrap.wrap(text, 140)), ha="left", va="bottom", fontsize=10.5, color=GREY)


def _hbar(ax, pairs, fmt, color=BLUE):
    labels = ["\n".join(textwrap.wrap(p[0], 26)) for p in pairs][::-1]
    vals = [p[1] for p in pairs][::-1]
    bars = ax.barh(labels, vals, color=color, height=0.68)
    top = max(vals) if vals else 1
    for b, v in zip(bars, vals):
        ax.text(b.get_width() + top * 0.01, b.get_y() + b.get_height() / 2, fmt(v), va="center", fontsize=11.5,
                color="#222222")
    ax.set_xlim(0, top * 1.16)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def _vbar(ax, labels, vals, fmt, color=BLUE, width=0.62):
    bars = ax.bar(labels, vals, color=color, width=width)
    top = max(vals) if vals and max(vals) > 0 else 1
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * 0.015, fmt(v), ha="center", va="bottom",
                fontsize=12, color="#222222")
    ax.set_ylim(0, top * 1.15)
    ax.yaxis.set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="x", length=0)
    return bars


def _new(height=6.2, ncols=1):
    fig, axes = plt.subplots(1, ncols, figsize=(11.5, height))
    fig.subplots_adjust(left=0.2 if ncols == 1 else 0.1, right=0.97, top=0.84 if ncols == 1 else 0.76, bottom=0.17, wspace=0.45)
    return fig, axes


def _title(fig, title, subtitle=""):
    fig.text(0.01, 0.965, title, ha="left", va="top", fontsize=18, fontweight="bold", color="#111111")
    if subtitle:
        fig.text(0.01, 0.905, subtitle, ha="left", va="top", fontsize=12.5, color=GREY)


def _save(fig, share, name):
    paths = []
    for ext, kw in (("png", {"dpi": 200}), ("svg", {})):
        p = share / f"{name}.{ext}"
        fig.savefig(p, **kw)
        paths.append(str(p))
    plt.close(fig)
    return paths


# --------------------------------------------------------------------------- figures
def _fig_dollars_by_ic(S, ctx):
    pairs = _top(_series(S.get("nih_held", {}).get("by_institute"), "dollars"), TOP_IC)
    if not pairs:
        return None
    fig, ax = _new(6.4)
    _hbar(ax, pairs, money)
    _title(fig, "NIH award dollars held by core users, by institute",
           f"{ctx['core']} · {ctx['dol']} · top {TOP_IC} institutes")
    _caption(fig, ctx["held_caption"])
    return fig, {"series": [{"institute": k, "dollars": v} for k, v in pairs]}


def _fig_grants_by_ic(S, ctx):
    pairs = _top(_series(S.get("nih_held", {}).get("by_institute"), "grants"), TOP_IC)
    if not pairs:
        return None
    fig, ax = _new(6.4)
    _hbar(ax, pairs, lambda v: f"{v:,.0f}")
    _title(fig, "NIH grants held by core users, by institute",
           f"{ctx['core']} · number of grants, each counted once")
    _caption(fig, ctx["held_caption"])
    return fig, {"series": [{"institute": k, "grants": int(v)} for k, v in pairs]}


def _fig_activity(S, ctx):
    block = S.get("nih_held", {}).get("by_activity_code") or {}
    by_d = _series(block, "dollars")
    keys = [k for k, _ in by_d[:TOP_CODES]] or [k for k, _ in _series(block, "grants")[:TOP_CODES]]
    if not keys:
        return None
    grants = [(k, _num(block[k].get("grants"))) for k in keys]
    dollars = [(k, _num(block[k].get("dollars"))) for k in keys]
    fig, (a1, a2) = _new(6.4, ncols=2)
    _hbar(a1, grants, lambda v: f"{v:,.0f}")
    _hbar(a2, dollars, money)
    a1.set_title("Grants", fontsize=14, loc="left", color=GREY, fontweight="normal", pad=14)
    a2.set_title("Award dollars", fontsize=14, loc="left", color=GREY, fontweight="normal", pad=14)
    _title(fig, "NIH grants held by core users, by activity code",
           f"{ctx['core']} · top {min(TOP_CODES, len(keys))} codes by dollars · {ctx['rule']}")
    _caption(fig, ctx["held_caption"])
    return fig, {"series": [{"activity_code": k, "grants": int(g), "dollars": d}
                            for (k, g), (_, d) in zip(grants, dollars)]}


def _fig_by_fy(S, ctx):
    block = S.get("nih_held", {}).get("by_fiscal_year") or {}
    pairs = sorted(((str(k), _num(v.get("dollars") if isinstance(v, dict) else v)) for k, v in block.items()),
                   key=lambda x: x[0])
    if not pairs or not any(v for _, v in pairs):
        return None
    if len(pairs) > 12:                       # whole_grant can reach back decades: keep the last 11 years
        early = pairs[:-11]
        pairs = [(f"{early[0][0]}–{early[-1][0][-2:]}", sum(v for _, v in early))] + pairs[-11:]
    fig, ax = _new(6.0)
    fig.subplots_adjust(left=0.06)
    _vbar(ax, [f"FY{k}" for k, _ in pairs], [v for _, v in pairs], money)
    _title(fig, "NIH award dollars held by core users, by NIH fiscal year",
           f"{ctx['core']} · {ctx['dol']} · NIH fiscal year runs October–September")
    _caption(fig, ctx["held_caption"])
    return fig, {"series": [{"nih_fiscal_year": k, "dollars": v} for k, v in pairs]}


def _fig_held_vs_linked(S, ctx):
    held, linked = S.get("nih_held") or {}, S.get("nih_paper_linked") or {}
    if not held or not linked:
        return None
    hg, hd = _num(held.get("grants")), _num(held_dollars(held))
    lg, ld = _num(linked.get("grants")), _num(held_dollars(linked))
    overlap = int(_num(linked.get("also_held_by_users")))
    if not (hg or lg):
        return None
    fig, (a1, a2) = _new(6.0, ncols=2)
    fig.subplots_adjust(left=0.04, wspace=0.18)
    labels = ["Held by\ncore users", "Linked to\ncore papers"]
    b1 = _vbar(a1, labels, [hg, lg], lambda v: f"{v:,.0f}", width=0.55)
    b2 = _vbar(a2, labels, [hd, ld], money, width=0.55)
    for bars in (b1, b2):
        bars[1].set_color(GOLD)
    a1.set_title("Grants", fontsize=14, loc="left", color=GREY, fontweight="normal", pad=14)
    a2.set_title("Award dollars (rules differ, see note)", fontsize=14, loc="left", color=GREY, fontweight="normal", pad=14)
    _title(fig, "Two separate measures of NIH funding around the core",
           f"{ctx['core']} · {overlap} grant{'s' if overlap != 1 else ''} appear in both measures; "
           "the two are never added together")
    _caption(fig, f"Held by core users: NIH grants held by investigators who used the core, {ctx['window']}, "
                  f"counted only if active when the holder used the core; {ctx['rule']}, {ctx['dol']}. "
                  f"Linked to core papers: NIH grants that NIH RePORTER links to papers naming the core; "
                  f"dollars in NIH {ctx['fy']} (no order dates, so always the window's fiscal years). {SOURCE}")
    return fig, {"series": [{"measure": "held_by_core_users", "grants": int(hg), "dollars": hd},
                            {"measure": "linked_to_core_papers", "grants": int(lg), "dollars": ld}],
                 "overlap_grants": overlap}


def _fig_college(S, ctx):
    pairs = _top(_series(S.get("nih_held", {}).get("by_college"), "dollars"), TOP_IC)
    if not pairs:
        return None
    grants = {str(k): int(_num((v or {}).get("grants"))) for k, v in (S["nih_held"]["by_college"] or {}).items()}
    fig, ax = _new(6.2)
    fig.subplots_adjust(left=0.27)
    _hbar(ax, pairs, lambda v: money(v))
    _title(fig, "NIH award dollars held by home-campus core users, by college",
           f"{ctx['core']} · home-campus users only · {ctx['rule']}")
    _caption(fig, ctx["held_caption"])
    return fig, {"series": [{"college": k, "dollars": v, "grants": grants.get(k)} for k, v in pairs]}


FIGURES = [
    ("nih_dollars_by_institute", _fig_dollars_by_ic, "nih_held.by_institute"),
    ("nih_grants_by_institute", _fig_grants_by_ic, "nih_held.by_institute"),
    ("nih_by_activity_code", _fig_activity, "nih_held.by_activity_code"),
    ("nih_dollars_by_fiscal_year", _fig_by_fy, "nih_held.by_fiscal_year"),
    ("nih_held_vs_paper_linked", _fig_held_vs_linked, "nih_held + nih_paper_linked"),
    ("nih_dollars_by_college", _fig_college, "nih_held.by_college"),
]


def run(cfg):
    S = find_summary(cfg)
    if S is None:
        raise SystemExit(f"No summary.json under {Path(cfg.folder) / 'out' / 'impact'}: run 'grants' first.")
    share = cfg.sub("share")
    window, fy = window_text(S, cfg)
    core = S.get("core_name") or cfg.core_name or "The core"
    rule = dollar_rule(S)
    dol = dollar_words(rule, fy)
    ctx = {"window": window, "fy": fy, "core": core, "dol": dol, "rule": f"dollar rule: {rule}",
           "held_caption": f"NIH grants held by investigators who used the core, {window}, counted only if active "
                           f"when the holder used the core. Dollar rule {rule}: {dol}. {SOURCE}"}
    data = {"core_name": core, "window": window, "nih_fiscal_years": fy, "dollar_rule": rule,
            "dollar_rule_text": S.get("dollar_rule_text", ""), "figures": {}}
    written, skipped = [], []
    with plt.rc_context(STYLE):
        for name, fn, needs in FIGURES:
            try:
                got = fn(S, ctx)
            except Exception as e:          # one bad section must not stop the others
                plt.close("all")
                skipped.append({"figure": name, "reason": f"error: {e}"})
                continue
            if got is None:
                skipped.append({"figure": name, "reason": f"no data in summary.json ({needs})"})
                continue
            fig, d = got
            caption = getattr(fig, "_ucd_caption", "")
            files = _save(fig, share, name)
            written += files
            data["figures"][name] = {"files": [Path(f).name for f in files], "caption": caption, **d}
    fd = share / "figure_data.json"
    fd.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return {"folder": str(share), "figures": [Path(p).name for p in written], "figure_data": str(fd),
            "skipped": skipped}
