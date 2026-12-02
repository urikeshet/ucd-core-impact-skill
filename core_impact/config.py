"""Per-core settings. Everything specific to one core lives in the core's own folder:
impact-config.yaml (ours) next to core-config.yaml (ucd-core-financials; read, never written)."""
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

CONFIG_NAME = "impact-config.yaml"
DOLLAR_RULES = ("ordered_years", "whole_grant", "window_years")
DEFAULT_DOLLARS = "ordered_years"
FINANCIALS_CONFIG = "core-config.yaml"

TEMPLATE = """\
# Settings for ucd-core-impact. Edit, then re-run. Nothing here is sent anywhere.
core_name: "{core_name}"
short_name: "{short_name}"
home_institution: "University of California Davis"   # how the home campus is matched to NIH awardee names

# Reporting window: any dates you choose. Either start and end, or years (the last N complete UC
# fiscal years, July 1 - June 30). All empty = the last three complete UC fiscal years.
window:
  start:
  end:
  years:

# Which NIH dollars count for a grant held by a core user. One rule is fixed: a grant counts only if
# it was active on a date its holder ordered from the core inside the window. Then choose:
#   ordered_years  only the grant's budget year(s) in which the holder ordered (strictest; the default)
#   whole_grant    every fiscal year of the grant, also before the window (widest)
#   window_years   the NIH fiscal years that match the window
# '--dollars' on the grants command overrides this for one run.
grant_dollars: ordered_years

# PIs whose grants are not "user" grants (the core's director or faculty lead), written as in PPMS.
exclude_pis: []          # - "Lastname, Firstname"
# Internal billing lines: PPMS name -> the real PI.
aliases: {{}}              # "Core Account Name": "Lastname, Firstname"
# The core's own grants (core project numbers, e.g. S10OD012345). Never counted.
own_grants: []
# Core staff, removed from the prospect list.
core_staff: {core_staff}

prospects:
  scope: uc              # campus | uc | region | us
  # term: weight. Used for the NIH RePORTER text search and for scoring. Confirm before running.
  search_terms: {search_terms}
  # What the core offers, one line per service: "Name: what it measures, sample types". Take it from the
  # core's services/assays web page and confirm it with the core. Fit review is skipped while this is empty.
  services: []
  activity_codes: [R01, R21, R03, R35, R37, R61, R33, R56, U01, U19, UG3, UH3, P01, P30, P50,
                   DP1, DP2, DP5, K08, K23, K01, K99, R00, RF1]
  min_months_remaining: 12
  region_states: [CA]
  region_zip_range: [93900, 96199]   # Northern California
  top_n_us: 200
  min_score: 0.70
  papers_per_pi: 3
  include_sbir: false

mail:                    # drafts only; this skill never sends email
  sender_name: ""
  sender_title: ""
  reply_to: ""
  website: ""
  subject: "{{core_short}} services for your NIH-funded work on {{topic}}"
  rates_note:            # one sentence per tier, optional
    uc: ""
    academic: ""
    industry: ""
"""


def uc_fy(d):
    return d.year + (1 if d.month >= 7 else 0)


def default_window(today=None, years=3):
    today = today or date.today()
    end_year = today.year if today.month >= 7 else today.year - 1   # last complete FY ends June 30 of this year
    return date(end_year - int(years), 7, 1), date(end_year, 6, 30)


@dataclass
class Config:
    folder: Path
    core_name: str = ""
    short_name: str = ""
    home_institution: str = "University of California Davis"
    start: date = None
    end: date = None
    grant_dollars: str = DEFAULT_DOLLARS
    exclude_pis: list = field(default_factory=list)
    aliases: dict = field(default_factory=dict)
    own_grants: list = field(default_factory=list)
    core_staff: list = field(default_factory=list)
    prospects: dict = field(default_factory=dict)
    mail: dict = field(default_factory=dict)
    financials: dict = field(default_factory=dict)     # raw core-config.yaml, if present

    @property
    def out(self):            # everything we write goes under here
        p = self.folder / "out" / "impact"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def sub(self, name):      # internal | share | outreach | cache
        p = self.out / name
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def fiscal_years(self):   # UC fiscal years of the window == NIH fiscal years summed
        return list(range(uc_fy(self.start), uc_fy(self.end) + 1))


def _read_yaml(p):
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def _as_date(v):
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def dollar_rule(v):
    v = str(v or DEFAULT_DOLLARS).strip().lower().replace("-", "_")
    if v not in DOLLAR_RULES:
        raise SystemExit(f"grant_dollars must be one of {', '.join(DOLLAR_RULES)} (got {v!r}).")
    return v


def load(folder, start=None, end=None, years=None, dollars=None):
    folder = Path(folder)
    fin, raw = _read_yaml(folder / FINANCIALS_CONFIG), _read_yaml(folder / CONFIG_NAME)
    pubs = fin.get("publications") or {}
    w = raw.get("window") or {}
    if years:                 # --years on the command line replaces the configured window
        w = {}
    d0, d1 = default_window(years=years or w.get("years") or 3)
    cfg = Config(
        folder=folder,
        core_name=raw.get("core_name") or fin.get("core_name") or "",
        short_name=raw.get("short_name") or fin.get("short_name") or "",
        home_institution=raw.get("home_institution") or "University of California Davis",
        start=_as_date(start or w.get("start") or d0),
        end=_as_date(end or w.get("end") or d1),
        grant_dollars=dollar_rule(dollars or raw.get("grant_dollars")),
        exclude_pis=list(raw.get("exclude_pis") or []),
        aliases=dict(raw.get("aliases") or {}),
        own_grants=[str(g).upper().replace(" ", "") for g in (raw.get("own_grants") or [])],
        core_staff=list(raw.get("core_staff") or pubs.get("core_staff") or []),
        prospects=dict(raw.get("prospects") or {}),
        mail=dict(raw.get("mail") or {}),
        financials=fin,
    )
    return cfg


def write_init(folder):
    """Create impact-config.yaml (never overwrites). Returns (path, created)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / CONFIG_NAME
    if p.exists():
        return p, False
    fin = _read_yaml(folder / FINANCIALS_CONFIG)
    pubs = fin.get("publications") or {}
    terms = {str(t): 2 for t in (pubs.get("technique_terms") or [])}
    p.write_text(TEMPLATE.format(
        core_name=fin.get("core_name", ""), short_name=fin.get("short_name", ""),
        core_staff=yaml.safe_dump(list(pubs.get("core_staff") or []), default_flow_style=True).strip(),
        search_terms=yaml.safe_dump(terms, default_flow_style=True).strip()), encoding="utf-8")
    return p, True
