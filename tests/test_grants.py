"""grants.run end to end against a fake RePORTER. Invented names, institutions and grant numbers only."""
import json

import pandas as pd
import pytest

from core_impact import config, grants, institutions
from test_inputs import make_core, write_papers

HOME = "LAKESIDE UNIVERSITY"
ANSEL = {"last_name": "QUILLFEATHER", "first_name": "ANSEL"}
CORRA = {"last_name": "BRINDLEWOOD", "first_name": "CORRA"}
TEO = {"last_name": "MARROWGATE", "first_name": "TEODRIC"}
OTHER_ANSEL = {"last_name": "QUILLFEATHER", "first_name": "ANSELM"}     # same name, other institution


def rec(appl, grant, fy, amount, org, pis, start="2020-07-01T00:00:00", end="2027-06-30T00:00:00", ic="NIGMS",
        activity=None, title="Invented project", budget=(None, None), project_num=None):
    return {"appl_id": appl, "core_project_num": grant, "project_num": project_num or f"5{grant}-{fy % 100:02d}",
            "activity_code": activity or grant[:3], "fiscal_year": fy, "award_amount": amount,
            "project_start_date": start, "project_end_date": end, "organization": {"org_name": org},
            "principal_investigators": pis, "project_title": title, "agency_ic_admin": {"abbreviation": ic},
            "budget_start": budget[0], "budget_end": budget[1]}


# Shared multi-PI grant: FY2023 is before the window (window FYs are 2024-2026); FY2025 has a supplement.
SHARED = [rec(1, "R01AA000001", 2023, 100, HOME, [ANSEL, CORRA]),
          rec(2, "R01AA000001", 2024, 200, HOME, [ANSEL, CORRA]),
          rec(3, "R01AA000001", 2025, 300, HOME, [ANSEL, CORRA]),
          rec(4, "R01AA000001", 2025, 50, HOME, [ANSEL, CORRA]),
          rec(5, "R01AA000001", 2026, 400, HOME, [ANSEL, CORRA])]
ANSEL_OWN = [rec(10, "S10OD000009", 2025, 600000, HOME, [ANSEL], ic="OD")]                 # the core's own grant
ANSEL_ELSEWHERE = [rec(11, "R01ZZ000011", 2025, 7777, "NORTHFIELD STATE UNIVERSITY", [OTHER_ANSEL])]
ANSEL_NOT_LISTED = [rec(12, "R01YY000012", 2025, 8888, HOME, [{"last_name": "QUILLFEATHER", "first_name": "BERTRAM"}])]
CORRA_ENDED = [rec(20, "R21BB000020", 2024, 1000, HOME, [CORRA], start="2022-07-01T00:00:00",
                   end="2025-03-31T00:00:00", ic="NCI")]
TEO_RECS = [rec(30, "R35CC000030", 2025, 5000, "NORTHFIELD STATE UNIVERSITY", [TEO], ic="NIGMS")]
# Paper-linked only (no core user holds them)
PAPER_ONLY = [rec(40, "R01DD000040", 2025, 900, "HILLCREST INSTITUTE", [{"last_name": "VOSS", "first_name": "ELKE"}],
                  ic="NIAID")]
PAPER_OLD = [rec(41, "R01EE000041", 2012, 999, "HILLCREST INSTITUTE", [{"last_name": "VOSS", "first_name": "ELKE"}],
                 start="2010-01-01T00:00:00", end="2015-12-31T00:00:00")]
SUBPROJECT = [rec(42, "P01FF000042", 2025, 123, "HILLCREST INSTITUTE", [{"last_name": "VOSS", "first_name": "ELKE"}])]

BY_PI = {"QUILLFEATHER": SHARED + ANSEL_OWN + ANSEL_ELSEWHERE + ANSEL_NOT_LISTED,
         "BRINDLEWOOD": SHARED + CORRA_ENDED, "MARROWGATE": TEO_RECS, "PELLUCID": []}
ALL = SHARED + ANSEL_OWN + ANSEL_ELSEWHERE + ANSEL_NOT_LISTED + CORRA_ENDED + TEO_RECS + PAPER_ONLY + PAPER_OLD
PUB_LINKS = {"111": ["R01AA000001", "R01DD000040"], "222": ["S10OD000009", "R01EE000041"], "333": ["R01DD000040"]}


class FakeClient:
    def __init__(self, fail_pis=(), fail_pubs=False):
        self.calls = []
        self.fail_pis, self.fail_pubs = set(fail_pis), fail_pubs

    def projects(self, criteria, include_fields=None, max_records=14500):
        self.calls.append(("projects", criteria))
        if "pi_names" in criteria:
            last = criteria["pi_names"][0]["last_name"].upper()
            if last in self.fail_pis:
                return None
            return [dict(r) for r in BY_PI.get(last, [])]
        if "project_nums" in criteria:
            nums = set(criteria["project_nums"])
            out = [dict(r) for r in ALL if r["core_project_num"] in nums]
            if not criteria.get("exclude_subprojects"):
                out += [dict(r) for r in SUBPROJECT if r["core_project_num"] in nums]
            return out
        return []

    def publications(self, criteria, max_records=9500):
        self.calls.append(("publications", criteria))
        if self.fail_pubs:
            return None
        return [{"coreproject": g, "pmid": int(p), "applid": 0}
                for p in criteria["pmids"] for g in PUB_LINKS.get(str(p), [])]

    def get_json(self, url, params, pause=0.4):
        self.calls.append(("get", params))
        last = params["pdPIName"].split(",")[0].strip().upper()
        awards = {"QUILLFEATHER": [
            {"id": "9000001", "title": "Invented NSF award", "awardeeName": "Lakeside University",
             "startDate": "09/01/2023", "expDate": "08/31/2027", "fundsObligatedAmt": "450000",
             "piLastName": "Quillfeather", "piFirstName": "Ansel", "agency": "NSF"},
            {"id": "9000002", "title": "Old NSF award", "awardeeName": "Lakeside University",
             "startDate": "09/01/2010", "expDate": "08/31/2013", "fundsObligatedAmt": "1",
             "piLastName": "Quillfeather", "piFirstName": "Ansel", "agency": "NSF"},
            {"id": "9000004", "title": "Ended before first use", "awardeeName": "Lakeside University",
             "startDate": "09/01/2021", "expDate": "12/31/2023", "fundsObligatedAmt": "70",
             "piLastName": "Quillfeather", "piFirstName": "Ansel", "agency": "NSF"},
            {"id": "9000003", "title": "Elsewhere", "awardeeName": "Northfield State University",
             "startDate": "09/01/2023", "expDate": "08/31/2027", "fundsObligatedAmt": "5",
             "piLastName": "Quillfeather", "piFirstName": "Ansel", "agency": "NSF"}]}.get(last, [])
        return {"response": {"award": awards}}


@pytest.fixture
def core(tmp_path):
    folder = make_core(tmp_path)
    write_papers(folder, [("111", "Names the core"), ("222", "Names the core"), ("333", "No mention")])
    return folder


def _run(folder, client=None, **kw):
    cfg = config.load(folder)
    client = client or FakeClient()
    res = grants.run(cfg, client, **kw)
    s = json.loads((cfg.out / "summary.json").read_text(encoding="utf-8"))
    return cfg, client, res, s


def test_end_to_end(core):
    cfg, client, res, s = _run(core, nsf=True, current=True)
    internal = cfg.sub("internal")
    g = pd.read_csv(internal / "nih_grants.csv")
    assert list(g.columns) == grants.GRANT_COLS
    gi = g.set_index("grant")
    # default rule ordered_years: multi-user grant counted once; only the NIH fiscal years of the holders' orders
    # (Quillfeather FY2024 + FY2025, Brindlewood FY2024), supplement included; FY2023 and FY2026 not counted
    assert cfg.grant_dollars == "ordered_years" and s["dollar_rule"] == "ordered_years"
    assert gi.loc["R01AA000001", "dollars_counted"] == 200 + 300 + 50
    assert gi.loc["R01AA000001", "fiscal_years_counted"] == "2024-2025"
    assert gi.loc["R01AA000001", "first_use_in_grant"] == "2024-01-10"
    assert gi.loc["R01AA000001", "last_use_in_grant"] == "2025-09-01"
    assert gi.loc["R01AA000001", "latest_year_award"] == 400
    assert set(gi.loc["R01AA000001", "core_users"].split("; ")) == {"Quillfeather, Ansel", "Brindlewood, Corra"}
    assert set(gi.loc["R01AA000001", "college"].split("; ")) == {"Medicine", "Engineering"}
    assert bool(gi.loc["R01AA000001", "paper_linked"])
    assert bool(gi.loc["R01AA000001", "active_at_window_end"])
    assert not bool(gi.loc["R21BB000020", "active_at_window_end"])
    assert not bool(gi.loc["R21BB000020", "paper_linked"])
    # own grant, other-institution namesake, record not listing the PI, unconfirmed user: none counted
    assert set(g.grant) == {"R01AA000001", "R21BB000020"}

    h = s["nih_held"]
    assert h["grants"] == 2 and h["core_users_with_grants"] == 2
    assert h["dollars_counted"] == 550 + 1000 and h["grants_with_dollars_counted"] == 2
    assert h["multi_user_grants"] == 1
    assert h["by_fiscal_year"] == {"2024": 1200, "2025": 350}
    assert h["by_institute"]["NCI"] == {"grants": 1, "dollars": 1000}
    assert h["by_college"]["Medicine"]["grants"] == 1 and h["by_college"]["Engineering"]["grants"] == 2
    assert h["active_at_window_end"] == {"grants": 1, "dollars_counted": 550}
    assert h["not_active_when_used"] == 0
    assert h["users_without_confirmed_institution"] == 2      # Marrowgate (guess) and Pellucid (unknown)
    assert h["institution_mismatches_to_review"] == 2

    rv = pd.read_csv(internal / "nih_review_institution_mismatch.csv")
    reasons = dict(zip(rv.grant, rv.reason))
    assert reasons == {"R01ZZ000011": "institution differs", "R35CC000030": "institution not confirmed"}
    assert "S10OD000009" not in set(rv.grant)

    p = pd.read_csv(internal / "nih_paper_linked_grants.csv")
    assert list(p.columns) == ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "n_papers",
                               "pmids", "fiscal_years_counted", "dollars_counted", "latest_year_award", "active_at_window_end",
                               "held_by_core_user"]
    pi = p.set_index("grant")
    assert set(p.grant) == {"R01AA000001", "R01DD000040"}     # own grant dropped, 2015 grant outside window
    assert bool(pi.loc["R01AA000001", "held_by_core_user"]) and not bool(pi.loc["R01DD000040", "held_by_core_user"])
    assert pi.loc["R01DD000040", "n_papers"] == 1             # PMID 333 is not a core paper
    pl = s["nih_paper_linked"]
    assert pl["papers_checked"] == 2 and pl["papers_with_grants"] == 1 and pl["grants"] == 2
    # paper-linked dollars always use the window's fiscal years, whatever the held-by rule
    assert pl["dollars_counted"] == 950 + 900 and pl["also_held_by_users"] == 1
    assert pl["dollar_rule"] == "window_years"

    assert s["usage"]["unique_pis"] == 6 and s["usage"]["billings"] == 1750 + 800 + 2000 + 300 + 50 + 75
    assert s["usage_source"] == "ucd-core-financials orders.csv"
    assert s["skipped_not_a_person"] == ["Labshare"]
    assert s["lookup_failed"] == []
    assert s["current"]["grants"] == 1
    assert {k: s["nsf"][k] for k in ("awards", "core_users", "obligated_total", "not_active_when_used")} ==         {"awards": 1, "core_users": 1, "obligated_total": 450000, "not_active_when_used": 1}
    assert s["nsf"]["dollar_rule"] == "whole_award"
    assert (internal / "nsf_awards.csv").exists()
    assert set(s) >= {"core_name", "window", "usage_source", "usage", "nih_held", "nih_paper_linked",
                      "skipped_not_a_person", "lookup_failed"}
    assert s["window"]["nih_fiscal_years"] == [2024, 2025, 2026]

    # excluded PI never searched; one projects() call per looked-up PI
    pi_calls = [c[1]["pi_names"][0]["last_name"] for c in client.calls if c[0] == "projects" and "pi_names" in c[1]]
    assert "Hollowmere" not in pi_calls
    crit = next(c[1] for c in client.calls if c[0] == "projects" and "project_start_date" in c[1])
    assert crit["exclude_subprojects"] is True
    assert crit["project_end_date"]["from_date"] == "2023-07-01"
    assert crit["project_start_date"]["to_date"] == "2026-06-30"

    f = json.loads((cfg.out / "impact_facts.json").read_text(encoding="utf-8"))
    ids = {x["id"]: x for x in f["facts"]}
    assert ids["nih.held.grants"]["value"] == 2 and ids["nih.held.dollars"]["value"] == 1550
    assert "ordered_years" in ids["nih.held.dollars"]["label"] and "ordered_years" in ids["nih.held.dollars"]["window"]
    assert "window_years" in ids["nih.paper.dollars"]["label"]
    assert "active on a date" in ids["nih.held.grants"]["window"]
    assert ids["nih.paper.grants"]["value"] == 2 and "nih.held.ic.NCI.dollars" in ids and "nsf.awards" in ids
    assert all(set(x) == {"id", "label", "value", "unit", "window", "source"} for x in f["facts"])
    rules = " ".join(f["rules"])
    assert "held by" in rules and "Never add them together" in rules and "cited by papers that name the core" in rules


def test_institutions_created_first_and_confirmation_moves_grant(core):
    cfg, _, _, s = _run(core)
    inst = pd.read_csv(institutions.path(cfg), dtype=str).fillna("").set_index("group")
    assert inst.loc["Marrowgate, Teodric", "confirmed"] == "N"
    inst.loc["Marrowgate, Teodric", "confirmed"] = "Y"           # the user confirms the proposal
    inst.reset_index().to_csv(institutions.path(cfg), index=False)
    _, _, _, s2 = _run(core)
    assert s2["nih_held"]["grants"] == 3
    assert s2["nih_held"]["institution_mismatches_to_review"] == 1


def test_confirmed_but_different_institution(core):
    cfg = config.load(core)
    institutions.run(cfg, FakeClient())
    inst = pd.read_csv(institutions.path(cfg), dtype=str).fillna("").set_index("group")
    inst.loc["Marrowgate, Teodric", ["institution", "confirmed"]] = ["Hillcrest Institute", "Y"]
    inst.reset_index().to_csv(institutions.path(cfg), index=False)
    _, _, _, s = _run(core)
    rv = pd.read_csv(cfg.sub("internal") / "nih_review_institution_mismatch.csv")
    assert dict(zip(rv.grant, rv.reason))["R35CC000030"] == "institution differs"


def test_unknown_institution_reason(core):
    cfg = config.load(core)
    institutions.run(cfg, FakeClient())
    BY_PI["PELLUCID"] = [rec(50, "R03GG000050", 2025, 10, "HILLCREST INSTITUTE",
                             [{"last_name": "PELLUCID", "first_name": "OVRA"}])]
    try:
        _run(core)
    finally:
        BY_PI["PELLUCID"] = []
    rv = pd.read_csv(cfg.sub("internal") / "nih_review_institution_mismatch.csv")
    assert dict(zip(rv.grant, rv.reason))["R03GG000050"] == "institution unknown"


def test_lookup_failed_and_limit(core):
    cfg, client, res, s = _run(core, client=FakeClient(fail_pis={"MARROWGATE"}), limit=2)
    assert s["lookup_failed"] == ["Marrowgate, Teodric"]           # top two by billings: Marrowgate, Quillfeather
    g = pd.read_csv(cfg.sub("internal") / "nih_grants.csv")
    assert set(g.grant) == {"R01AA000001"}
    assert g.core_users.iloc[0] == "Quillfeather, Ansel"
    assert any("first 2 PIs" in n for n in s["notes"])


def test_no_grants_still_writes_everything(tmp_path):
    folder = make_core(tmp_path)

    class Empty(FakeClient):
        def projects(self, criteria, include_fields=None, max_records=14500):
            return []
    cfg, _, _, s = _run(folder, client=Empty())
    assert s["nih_held"]["grants"] == 0 and s["nih_held"]["top10_share_of_dollars"] is None
    assert s["nih_paper_linked"]["grants"] == 0
    assert list(pd.read_csv(cfg.sub("internal") / "nih_grants.csv").columns) == grants.GRANT_COLS


# --------------------------------------------------------------------------- rule 1 and the dollar choice
def _grants(cfg):
    return pd.read_csv(cfg.sub("internal") / "nih_grants.csv", dtype={"fiscal_years_counted": str})


def _extra_for(pi, recs):
    """Add records to one PI's fake RePORTER results for the length of a test."""
    class Ctx:
        def __enter__(self):
            self.old = BY_PI[pi]
            BY_PI[pi] = self.old + recs
            ALL.extend(recs)

        def __exit__(self, *a):
            BY_PI[pi] = self.old
            for r in recs:
                ALL.remove(r)
    return Ctx()


def test_grant_not_active_on_any_order_date_is_excluded(core):
    # Brindlewood ordered once in the window, on 2024-03-03. Both grants overlap the window, but neither was
    # active on that date: one ended before it, one started after it.
    ended = rec(60, "R03HH000060", 2024, 111, HOME, [CORRA], start="2022-01-01T00:00:00", end="2024-01-31T00:00:00")
    later = rec(61, "R21JJ000061", 2025, 222, HOME, [CORRA], start="2024-06-01T00:00:00", end="2026-05-31T00:00:00")
    with _extra_for("BRINDLEWOOD", [ended, later]):
        cfg, _, _, s = _run(core)
    g = _grants(cfg)
    assert set(g.grant) == {"R01AA000001", "R21BB000020"}
    assert s["nih_held"]["not_active_when_used"] == 2
    miss = pd.read_csv(cfg.sub("internal") / "nih_not_active_when_used.csv")
    assert set(miss.grant) == {"R03HH000060", "R21JJ000061"}
    assert set(miss.first_use_in_window) == {"2024-03-03"}


def test_three_dollar_rules(core):
    sums = {}
    for rule in ("ordered_years", "whole_grant", "window_years"):
        cfg = config.load(core, dollars=rule)
        client = FakeClient()
        grants.run(cfg, client)
        s = json.loads((cfg.out / "summary.json").read_text(encoding="utf-8"))
        g = _grants(cfg).set_index("grant")
        assert s["dollar_rule"] == rule and s["nih_held"]["dollar_rule"] == rule
        assert s["nih_held"]["grants"] == 2                            # the count never depends on the rule
        sums[rule] = (g.loc["R01AA000001", "dollars_counted"], g.loc["R21BB000020", "dollars_counted"],
                      g.loc["R01AA000001", "fiscal_years_counted"])
        assert s["nih_held"]["dollars_counted"] == sum(sums[rule][:2])
        assert sum(s["nih_held"]["by_fiscal_year"].values()) == s["nih_held"]["dollars_counted"]
        whole_calls = [c for c in client.calls if c[0] == "projects" and "R21BB000020" in c[1].get("project_nums", [])]
        assert bool(whole_calls) == (rule == "whole_grant")           # older years fetched only for whole_grant
        assert s["nih_paper_linked"]["dollars_counted"] == 950 + 900      # paper-linked always window_years
        if rule == "whole_grant":
            assert s["nih_held"]["earliest_fiscal_year_counted"] == 2023
            assert "FY1985" in s["dollar_rule_text"]
    assert sums["ordered_years"] == (550, 1000, "2024-2025")
    assert sums["whole_grant"] == (1050, 1000, "2023-2026")
    assert sums["window_years"] == (950, 1000, "2024-2026")


def test_ordered_years_keeps_grants_with_no_dollars(core):
    # active on Brindlewood's order date (FY2024) but its only award record is FY2026
    late_money = rec(62, "R01KK000062", 2026, 333, HOME, [CORRA], start="2023-01-01T00:00:00")
    with _extra_for("BRINDLEWOOD", [late_money]):
        cfg, _, _, s = _run(core)
    g = _grants(cfg).set_index("grant")
    assert g.loc["R01KK000062", "dollars_counted"] == 0
    assert s["nih_held"]["grants"] == 3 and s["nih_held"]["grants_with_dollars_counted"] == 2


def test_multi_user_grant_counted_once_with_union_of_years(core):
    # drop Quillfeather's FY2024 order: now Quillfeather used the core only in FY2025, Brindlewood only in FY2024
    p = core / "out/internal/data/orders.csv"
    d = pd.read_csv(p)
    d = d[~((d.group == "Quillfeather, Ansel") & (d.completed == "2024-01-10"))]
    d.to_csv(p, index=False)
    cfg, _, _, s = _run(core)
    g = _grants(cfg)
    assert (g.grant == "R01AA000001").sum() == 1
    row = g.set_index("grant").loc["R01AA000001"]
    assert row.dollars_counted == 200 + 300 + 50                     # FY2024 from one user, FY2025 from the other
    assert row.fiscal_years_counted == "2024-2025"
    assert set(row.core_users.split("; ")) == {"Quillfeather, Ansel", "Brindlewood, Corra"}


def test_dollars_flag_overrides_config(core, monkeypatch):
    from core_impact import cli
    import yaml
    p = core / config.CONFIG_NAME
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    raw["grant_dollars"] = "window_years"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    assert config.load(core).grant_dollars == "window_years"
    assert config.load(core, dollars="whole_grant").grant_dollars == "whole_grant"
    monkeypatch.setattr(cli, "Client", lambda *a, **k: FakeClient())
    summary = core / "out" / "impact" / "summary.json"
    cli.main(["grants", str(core)])
    assert json.loads(summary.read_text(encoding="utf-8"))["dollar_rule"] == "window_years"
    cli.main(["grants", str(core), "--dollars", "whole_grant"])
    s = json.loads(summary.read_text(encoding="utf-8"))
    assert s["dollar_rule"] == "whole_grant" and s["nih_held"]["dollars_counted"] == 1050 + 1000
    raw["grant_dollars"] = "some_years"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(SystemExit):
        config.load(core)


def test_nsf_award_must_be_active_when_used(core):
    cfg, _, _, s = _run(core, nsf=True)
    n = pd.read_csv(cfg.sub("internal") / "nsf_awards.csv", dtype={"id": str})
    # 9000004 overlaps the window but ended 2023-12-31, before Quillfeather's first order in it (2024-01-10)
    assert list(n.id) == ["9000001"]
    assert n.first_use_in_award.iat[0] == "2024-01-10" and n.last_use_in_award.iat[0] == "2025-09-01"
    assert s["nsf"]["not_active_when_used"] == 1
    f = json.loads((cfg.out / "impact_facts.json").read_text(encoding="utf-8"))
    dol = next(x for x in f["facts"] if x["id"] == "nsf.dollars")
    assert "whole award" in dol["label"] and "active on a date" in dol["window"]


def test_template_documents_grant_dollars():
    assert "grant_dollars: ordered_years" in config.TEMPLATE
    for rule in config.DOLLAR_RULES:
        assert rule in config.TEMPLATE


# --------------------------------------------------------------------------- ordered_years: budget periods
# Brindlewood ordered once in the window, on 2024-03-03 (NIH FY2024); Quillfeather on 2024-01-10, 2025-08-01 and
# 2025-09-01. The base fixture records carry no budget dates, so they always use the fiscal-year fallback
# (SHARED FY2024 + FY2025 x2 and CORRA_ENDED FY2024: 4 records).
BASE_FALLBACK = 4


def _bp(y0, m0, y1, m1, d1):
    return (f"{y0}-{m0:02d}-01T00:00:00", f"{y1}-{m1:02d}-{d1:02d}T00:00:00")


def test_reporter_requests_budget_fields():
    from core_impact import reporter
    assert {"BudgetStart", "BudgetEnd"} <= set(reporter.PROJECT_FIELDS)
    f = grants.flatten(rec(1, "R01AA000001", 2021, 5, HOME, [ANSEL], budget=_bp(2021, 8, 2022, 7, 31)))
    assert (f["budget_start"], f["budget_end"]) == ("2021-08-01T00:00:00", "2022-07-31T00:00:00")


def test_order_in_budget_period_of_earlier_fiscal_year_award(core):
    # the FY2023 award's budget year runs 2023-04-01 to 2024-03-31 and covers the FY2024 order; there is no FY2024
    # record, so the old fiscal-year rule counted $0
    recs = [rec(70, "R01LL000070", 2022, 600, HOME, [CORRA], start="2021-04-01T00:00:00",
                end="2026-03-31T00:00:00", budget=_bp(2022, 4, 2023, 3, 31)),
            rec(71, "R01LL000070", 2023, 700, HOME, [CORRA], start="2021-04-01T00:00:00",
                end="2026-03-31T00:00:00", budget=_bp(2023, 4, 2024, 3, 31))]
    with _extra_for("BRINDLEWOOD", recs):
        cfg, _, _, s = _run(core)
    row = _grants(cfg).set_index("grant").loc["R01LL000070"]
    assert row.dollars_counted == 700 and row.fiscal_years_counted == "2023"
    h = s["nih_held"]
    assert h["by_fiscal_year"]["2023"] == 700                     # attributed to the award's own fiscal year
    assert sum(h["by_fiscal_year"].values()) == h["dollars_counted"]
    assert h["records_matched_by_fiscal_year_fallback"] == BASE_FALLBACK
    assert h["grants_in_no_cost_extension_when_used"] == 0
    assert "budget year" in s["dollar_rule_text"]


def test_two_orders_in_one_budget_period_count_the_award_once(core):
    kw = dict(start="2023-07-01T00:00:00", end="2028-06-30T00:00:00")
    recs = [rec(72, "R01MM000072", 2023, 500, HOME, [ANSEL], budget=_bp(2023, 7, 2024, 6, 30), **kw),  # 2024-01-10
            rec(73, "R01MM000072", 2024, 600, HOME, [ANSEL], budget=_bp(2024, 7, 2025, 6, 30), **kw),  # no order
            rec(74, "R01MM000072", 2025, 700, HOME, [ANSEL], budget=_bp(2025, 7, 2026, 6, 30), **kw)]  # 08-01, 09-01
    with _extra_for("QUILLFEATHER", recs):
        cfg, _, _, s = _run(core)
    row = _grants(cfg).set_index("grant").loc["R01MM000072"]
    assert row.dollars_counted == 500 + 700 and row.fiscal_years_counted == "2023; 2025"
    assert s["nih_held"]["by_fiscal_year"]["2023"] == 500


def test_supplement_sharing_the_budget_period_is_counted(core):
    kw = dict(start="2022-09-01T00:00:00", end="2027-08-31T00:00:00", budget=_bp(2023, 9, 2024, 8, 31))
    recs = [rec(75, "R01NN000075", 2023, 900, HOME, [CORRA], **kw),
            rec(76, "R01NN000075", 2023, 90, HOME, [CORRA], project_num="3R01NN000075-02S1", **kw)]
    with _extra_for("BRINDLEWOOD", recs):
        cfg, _, _, s = _run(core)
    row = _grants(cfg).set_index("grant").loc["R01NN000075"]
    assert row.dollars_counted == 900 + 90 and row.fiscal_years_counted == "2023"


def test_missing_budget_dates_fall_back_to_fiscal_year(core):
    kw = dict(start="2022-09-01T00:00:00", end="2027-08-31T00:00:00")
    recs = [  # dated record does not cover the order: the undated FY2024 record is matched by fiscal year
            rec(77, "R01PP000077", 2023, 300, HOME, [CORRA], budget=_bp(2022, 9, 2023, 8, 31), **kw),
            rec(78, "R01PP000077", 2024, 400, HOME, [CORRA], budget=("not a date", None), **kw),
            # dated record covers the order: the undated record of the same fiscal year is not added on top
            rec(79, "R01QQ000079", 2023, 800, HOME, [CORRA], budget=_bp(2023, 9, 2024, 8, 31), **kw),
            rec(80, "R01QQ000079", 2024, 80, HOME, [CORRA], **kw)]
    with _extra_for("BRINDLEWOOD", recs):
        cfg, _, _, s = _run(core)
    g = _grants(cfg).set_index("grant")
    assert g.loc["R01PP000077", "dollars_counted"] == 400 and g.loc["R01PP000077", "fiscal_years_counted"] == "2024"
    assert g.loc["R01QQ000079", "dollars_counted"] == 800 and g.loc["R01QQ000079", "fiscal_years_counted"] == "2023"
    assert s["nih_held"]["records_matched_by_fiscal_year_fallback"] == BASE_FALLBACK + 1
    assert any("no budget dates" in n for n in s["notes"])


def test_order_in_no_cost_extension_counts_zero(core):
    # project period extended to 2024-06-30, last funded budget year ended 2023-06-30; ordered 2024-03-03
    kw = dict(start="2019-07-01T00:00:00", end="2024-06-30T00:00:00")
    recs = [rec(81 + i, "R01RR000081", 2019 + i, 250, HOME, [CORRA], budget=_bp(2019 + i, 7, 2020 + i, 6, 30), **kw)
            for i in range(4)]
    with _extra_for("BRINDLEWOOD", recs):
        cfg, _, _, s = _run(core)
    g = _grants(cfg).set_index("grant")
    assert g.loc["R01RR000081", "dollars_counted"] == 0                    # still listed as a held grant
    assert pd.isna(g.loc["R01RR000081", "fiscal_years_counted"])
    h = s["nih_held"]
    assert h["grants"] == 3 and h["grants_with_dollars_counted"] == 2
    assert h["grants_in_no_cost_extension_when_used"] == 1
    assert any("no-cost extension" in n for n in s["notes"])
