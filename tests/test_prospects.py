"""prospects: candidates, existing-user exclusion, staff removal, tiers, scoring, paper matching,
fit-review batches and verdicts. No network: the Client is faked. Everyone here is invented."""
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core_impact import config, prospects  # noqa: E402

TERMS = {"light-sheet": 3, "confocal microscopy": 3, "imaging": 2, "fluorescence": 1.5, "zebrafish": 1}
HOME = "University of California, Seaside"


def project(appl, num, pid, first, last, org, state, zipc, title, abstract, code="R01", fy=2026,
            end="2029-06-30", contact=True):
    return {"appl_id": appl, "project_num": num, "core_project_num": num[1:].split("-")[0], "fiscal_year": fy,
            "activity_code": code, "project_title": title, "abstract_text": abstract,
            "project_end_date": end + "T00:00:00", "award_amount": 250000,
            "agency_ic_admin": {"abbreviation": "NIGMS"}, "project_detail_url": f"https://example.test/{appl}",
            "organization": {"org_name": org, "org_state": state, "org_zipcode": zipc, "org_city": "Testville",
                             "dept_type": "BIOLOGY"},
            "principal_investigators": [{"profile_id": pid, "first_name": first, "last_name": last,
                                         "middle_name": "", "title": "PROFESSOR", "is_contact_pi": contact}]}


IMG = ("We use light-sheet imaging and confocal microscopy with fluorescence reporters to follow "
       "zebrafish heart regeneration in live larvae.")
PROJECTS = [
    project(1, "1R01GM000001-01", 101, "ORRIN", "BELLWEATHER", "UNIVERSITY OF CALIFORNIA, SEASIDE", "CA", "959990000",
            "Imaging fin regrowth", IMG),
    project(2, "1R01GM000002-01", 102, "ZEPHYRINE", "QUANDT", "UNIVERSITY OF CALIFORNIA, SEASIDE", "CA", "959990000",
            "Light-sheet imaging of neural crest", IMG + " Neural crest migration is tracked."),
    project(3, "1R01GM000003-01", 103, "ISMAY", "MARLOWE", "REDWOOD VALLEY INSTITUTE", "CA", "95999",
            "Confocal microscopy of kidney cysts", "Confocal microscopy and fluorescence imaging of kidney cysts."),
    project(4, "1R01GM000004-01", 104, "ANSEL", "THISTLEWOOD", "UNIVERSITY OF CALIFORNIA, SEASIDE", "CA", "959990000",
            "Imaging core methods", IMG),
    project(5, "1R01GM000005-01", 105, "LUCAN", "FERRIDAY", "REDWOOD VALLEY INSTITUTE", "CA", "95999",
            "Zebrafish heart regeneration by light-sheet imaging", IMG + " Zebrafish cardiomyocytes divide."),
    project(6, "1R01GM000006-01", 106, "NERYS", "HALLOWAY", "LAKESHORE STATE UNIVERSITY", "IL", "60000",
            "Fluorescence imaging of zebrafish fins", IMG),
    project(7, "1R01GM000007-01", 107, "COSMO", "PETTIGREW", "LAKESHORE STATE UNIVERSITY", "IL", "60000",
            "Household survey economics", "A household survey of rural economics with some satellite imaging."),
    project(8, "1R01GM000008-01", 108, "DELLA", "STRANDQUIST", "LAKESHORE STATE UNIVERSITY", "IL", "60000",
            "Confocal microscopy of zebrafish gut", IMG + " Zebrafish gut epithelium."),
    # an older fiscal year of project 5: only the latest year is kept
    project(9, "1R01GM000005-00", 105, "LUCAN", "FERRIDAY", "REDWOOD VALLEY INSTITUTE", "CA", "95999",
            "OLD TITLE", "old abstract", fy=2025),
]
PAPERS = {
    "900001": ("Light-sheet imaging of zebrafish heart regeneration",
               "Light-sheet imaging and fluorescence reporters reveal zebrafish heart regeneration in larvae."),
    "900002": ("Confocal microscopy of kidney cysts in mice",
               "Confocal microscopy of kidney cysts and fluorescence imaging of epithelial cells."),
}


class FakeClient:
    def __init__(self, projects=PROJECTS, papers=PAPERS, big_state=None):
        self.projects_, self.papers = projects, papers
        self.calls, self.gets, self.big_state = [], [], big_state

    def projects(self, criteria, include_fields=None, max_records=14500):
        self.calls.append((criteria, max_records))
        sts = criteria.get("org_states") or []
        if self.big_state in sts and len(criteria["fiscal_years"]) > 1:
            return [{"appl_id": -1}] * 14500
        out = [p for p in self.projects_ if p["organization"]["org_state"] in sts
               and p["activity_code"] in criteria["activity_codes"]]
        return out[:max_records]

    def get_json(self, url, params, pause=0.4):
        self.gets.append(params["query"])
        pmid = params["query"].split("EXT_ID:")[-1].split(" ")[0]
        if pmid not in self.papers:
            return {"resultList": {"result": []}}
        t, a = self.papers[pmid]
        return {"resultList": {"result": [{
            "pmid": pmid, "title": t, "abstractText": a, "pubYear": "2024", "doi": f"10.0000/x{pmid}",
            "journalInfo": {"journal": {"title": "Journal of Invented Results"}},
            "authorString": "Example A, Sample B",
            "authorList": {"author": [{"lastName": "Example", "firstName": "Alex"}]}}]}}


def make_core(tmp_path, papers=True, usage=True, extra=True, **prospect_overrides):
    folder = tmp_path / "imaging_core"
    folder.mkdir(parents=True)
    pros = {"scope": "uc", "search_terms": TERMS, "min_score": 0.0, "top_n_us": 200, "papers_per_pi": 2,
            "region_states": ["CA"], "region_zip_range": [95000, 96199],
            "services": ["Light-sheet imaging: whole-organism live imaging", "Confocal microscopy: fixed samples"]}
    pros.update(prospect_overrides)
    cfg = {"core_name": "Example Imaging Core", "short_name": "EIC", "home_institution": HOME,
           "core_staff": ["Thistlewood, Ansel"], "exclude_pis": [], "prospects": pros,
           "mail": {"sender_name": "Rowan Example", "reply_to": "imaging-core@example.test"}}
    (folder / "impact-config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    if usage:
        pd.DataFrame([
            {"PI": "Bellweather, Orrin", "User": "Bellweather Orrin", "Institution": "UC Seaside", "Affiliation": "UC",
             "Total": 100, "Order/Session Ref": "A1", "Date Completed/ Session date": "2025/01/10"},
            {"PI": "Quandt, Zed", "User": "Quandt Zed", "Institution": "UC Seaside", "Affiliation": "UC",
             "Total": 50, "Order/Session Ref": "A2", "Date Completed/ Session date": "2025/02/10"},
        ]).to_csv(folder / "usage.csv", index=False)
    if extra:
        (folder / "extra_clients.csv").write_text("last,first\nMarlowe,\n", encoding="utf-8")
    if papers:
        p = folder / "out" / "internal"
        p.mkdir(parents=True)
        pd.DataFrame([
            {"Title": PAPERS["900001"][0], "Status": "names the core", "PMID": "900001", "Link": "",
             "Journal": "J", "Published": "2024"},
            {"Title": PAPERS["900002"][0], "Status": "names the core", "PMID": "900002", "Link": "",
             "Journal": "J", "Published": "2024"},
            {"Title": "Unrelated", "Status": "no mention", "PMID": "900003", "Link": "", "Journal": "J",
             "Published": "2024"},
        ]).to_excel(p / "publications.xlsx", index=False)
    return config.load(folder)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(prospects, "today", lambda: date(2026, 12, 1))


def by_id(rows):
    return {r["profile_id"]: r for r in rows}


def test_full_run_exclusion_flags_staff_and_tiers(tmp_path):
    cfg = make_core(tmp_path)
    client = FakeClient()
    res = prospects.run(cfg, client)
    data = prospects.load(cfg)
    t = by_id(data["targets"])
    # existing user, exact name -> excluded sheet, not a target
    assert "101" not in t and [r["profile_id"] for r in data["excluded_clients"]] == ["101"]
    # first-initial match and last-name-only match are kept, flagged
    assert t["102"]["client_match"] == "possible"
    assert t["103"]["client_match"] == "last name only"
    # core staff removed entirely
    assert "104" not in t and "104" not in by_id(data["excluded_clients"])
    # tiers
    assert t["102"]["tier"] == prospects.TIER_A
    assert t["105"]["tier"] == prospects.TIER_B
    assert "106" not in t                         # scope uc: Illinois not searched
    # latest fiscal year per core project
    assert t["105"]["n_grants"] == 1 and "OLD TITLE" not in t["105"]["grant_titles"]
    # search: scope uc -> California only; text search ORs the terms
    crit = client.calls[0][0]
    assert crit["org_states"] == ["CA"] and '"light-sheet" OR' in crit["advanced_text_search"]["search_text"]
    assert crit["project_end_date"]["from_date"] >= "2027-11-01"
    # workbook
    sheets = pd.read_excel(res["workbook"], sheet_name=None)
    assert set(sheets) == {"Targets", "Do_not_contact", "Excluded_existing_clients", "Excluded_core_grants",
                           "Core_publications", "Run_info"}
    assert "already_uses_technique" in sheets["Targets"].columns and "suggested_services" in sheets["Targets"].columns
    assert len(sheets["Core_publications"]) == 2
    assert res["excluded_existing_users"] == 1


def test_scope_us_and_tier_c_cap(tmp_path):
    cfg = make_core(tmp_path, top_n_us=1)
    client = FakeClient()
    prospects.run(cfg, client, scope="us")
    t = prospects.load(cfg)["targets"]
    assert len({c[0]["org_states"][0] for c in client.calls}) == len(prospects.US_STATES)
    assert all(r["tier"] == prospects.TIER_C for r in t if r["state"] == "IL")
    assert sum(r["tier"] == prospects.TIER_C for r in t) == 1


def test_score_floor(tmp_path):
    cfg = make_core(tmp_path, scope="us", min_score=0.0)
    prospects.run(cfg, FakeClient())
    everyone = by_id(prospects.load(cfg)["targets"])
    assert "107" in everyone
    low = everyone["107"]["relevance_score"]
    assert low == min(r["relevance_score"] for r in everyone.values())

    cfg2 = make_core(tmp_path / "b", scope="us", min_score=low + 0.01)
    prospects.run(cfg2, FakeClient())
    kept = prospects.load(cfg2)["targets"]
    assert "107" not in by_id(kept) and all(r["relevance_score"] >= low + 0.01 for r in kept)


def test_keyword_only_fallback_without_core_papers(tmp_path):
    cfg = make_core(tmp_path, papers=False, scope="us")
    res = prospects.run(cfg, FakeClient())
    data = prospects.load(cfg)
    info = dict((k, v) for k, v in data["run_info"] if k != "Note")
    assert info["Relevance method"] == "keyword score only"
    assert info["Core papers used"] == 0
    assert any("No core papers" in v for k, v in data["run_info"] if k == "Note")
    assert res["targets"] > 0 and all(not r["papers"] for r in data["targets"])


def test_paper_matching(tmp_path):
    cfg = make_core(tmp_path)
    prospects.run(cfg, FakeClient())
    t = by_id(prospects.load(cfg)["targets"])
    best = t["105"]["papers"][0]
    assert best["title"] == PAPERS["900001"][0]
    assert "zebrafish" in " ".join(best["shared"]) and best["sim"] > 0
    assert t["103"]["papers"][0]["title"] == PAPERS["900002"][0]
    assert len(t["105"]["papers"]) <= 2


def test_campus_scope_keeps_home_institution_only(tmp_path):
    cfg = make_core(tmp_path, scope="campus")
    client = FakeClient()
    prospects.run(cfg, client)
    t = prospects.load(cfg)["targets"]
    assert t and all(r["institution"].upper().startswith("UNIVERSITY OF CALIFORNIA, SEASIDE") for r in t)
    assert client.calls[0][0]["org_states"] == ["CA"]


def test_empty_search_terms_stops(tmp_path):
    cfg = make_core(tmp_path, search_terms={})
    with pytest.raises(SystemExit, match="suggest-terms"):
        prospects.run(cfg, FakeClient())


def test_limit_caps_records_per_search(tmp_path):
    cfg = make_core(tmp_path)
    client = FakeClient()
    prospects.run(cfg, client, limit=2)
    assert all(mr == 2 for _, mr in client.calls)


def test_big_state_split_by_fiscal_year(tmp_path):
    cfg = make_core(tmp_path)
    client = FakeClient(big_state="CA")
    prospects.run(cfg, client)
    fys = [c[0]["fiscal_years"] for c in client.calls]
    assert [2026, 2027] in fys and [2026] in fys and [2027] in fys


def test_no_usage_data_still_runs(tmp_path):
    cfg = make_core(tmp_path, usage=False, extra=False)
    prospects.run(cfg, FakeClient())
    data = prospects.load(cfg)
    assert "101" in by_id(data["targets"])
    assert any("existing users NOT excluded" in v for k, v in data["run_info"] if k == "Note")


def test_staff_papers_dropped_only_when_configured(tmp_path):
    papers = {"900001": PAPERS["900001"], "900002": PAPERS["900002"]}

    class StaffAuthored(FakeClient):
        def get_json(self, url, params, pause=0.4):
            js = super().get_json(url, params, pause)
            for r in js["resultList"]["result"]:
                if r["pmid"] == "900001":
                    r["authorList"]["author"].append({"lastName": "Thistlewood", "firstName": "Ansel"})
            return js
    cfg = make_core(tmp_path)
    assert len(prospects.core_papers(cfg, StaffAuthored(papers=papers))) == 2
    cfg2 = make_core(tmp_path / "b", exclude_staff_papers=True)
    got = prospects.core_papers(cfg2, StaffAuthored(papers=papers))
    assert [p["pmid"] for p in got] == ["900002"]


def test_fit_review_batches_and_verdict_merge(tmp_path):
    cfg = make_core(tmp_path, scope="us")
    prospects.run(cfg, FakeClient())
    rd = prospects.review_dir(cfg)
    batch = json.loads((rd / "batch1.json").read_text(encoding="utf-8"))
    ids = {p["id"] for p in batch["pis"]}
    assert {"105", "106"} <= ids and batch["services"][0].startswith("Light-sheet")
    assert batch["verdict_file"] == "verdict1.json" and batch["pis"][0]["abstracts"]

    (rd / "verdict1.json").write_text(json.dumps([
        {"id": "106", "recommendation": "exclude", "fit": "low", "red_flags": "own imaging facility"},
        {"id": "105", "recommendation": "keep", "fit": "high", "suggested_services": ["Light-sheet imaging"],
         "pitch_angle": "live imaging of regeneration"},
        {"id": "108", "recommendation": "deprioritize", "fit": "low"},
        {"id": "999", "recommendation": "send now"},          # malformed: ignored
    ]), encoding="utf-8")
    res = prospects.run(cfg, FakeClient())
    data = prospects.load(cfg)
    t = by_id(data["targets"])
    assert "106" not in t and [r["profile_id"] for r in data["do_not_contact"]] == ["106"]
    assert t["105"]["suggested_services"] == "Light-sheet imaging" and t["105"]["recommendation"] == "keep"
    c_tier = [r["profile_id"] for r in data["targets"] if r["tier"] == prospects.TIER_C]
    assert c_tier[-1] == "108"                     # deprioritized sorts last in its tier
    reviewed = json.loads((rd / "reviewed.json").read_text(encoding="utf-8"))
    assert set(reviewed) == {"105", "106", "108"}
    assert not (rd / "verdict1.json").exists() and list((rd / "merged").glob("verdict1_*.json"))
    remaining = {p["id"] for f in rd.glob("batch*.json") for p in json.loads(f.read_text())["pis"]}
    assert not remaining & set(reviewed)
    assert res["do_not_contact"] == 1
    # verdicts persist on a third run with no new verdict files
    prospects.run(cfg, FakeClient())
    assert [r["profile_id"] for r in prospects.load(cfg)["do_not_contact"]] == ["106"]


def test_no_fit_review_without_services(tmp_path, capsys):
    cfg = make_core(tmp_path, scope="us", services=[])
    assert prospects.services(cfg) == []
    rd = prospects.review_dir(cfg)
    (rd / "batch1.json").write_text(json.dumps({"services": [], "pis": [{"id": "105"}]}), encoding="utf-8")
    (rd / "verdict1.json").write_text(json.dumps([{"id": "106", "recommendation": "exclude", "fit": "low"}]),
                                      encoding="utf-8")
    res = prospects.run(cfg, FakeClient())
    assert "prospects.services" in capsys.readouterr().out
    assert "prospects.services" in res["fit_review"] and res["fit_review_batches"] == 0
    assert not list(rd.glob("batch*.json"))                    # stale batch removed, none written
    assert (rd / "verdict1.json").exists() and not (rd / "reviewed.json").exists()   # verdicts not merged
    assert Path(res["workbook"]).exists() and res["targets"] > 0 and res["do_not_contact"] == 0
    notes = [v for k, v in prospects.load(cfg)["run_info"] if k == "Note"]
    assert any("services list is empty" in n for n in notes)


def test_services_template_entry(tmp_path):
    p, created = config.write_init(tmp_path / "new_core")
    assert created and yaml.safe_load(p.read_text(encoding="utf-8"))["prospects"]["services"] == []


def test_sbir_sheet(tmp_path):
    sb = project(20, "1R43GM000020-01", 120, "PERPETUA", "OAKENSHAW", "INVENTED OPTICS INC", "CA", "95999",
                 "Light-sheet imaging device", IMG, code="R43", end="2027-09-30")
    cfg = make_core(tmp_path, include_sbir=True)
    res = prospects.run(cfg, FakeClient(projects=PROJECTS + [sb]))
    data = prospects.load(cfg)
    assert [r["profile_id"] for r in data["sbir"]] == ["120"] and "120" not in by_id(data["targets"])
    assert "Industry_SBIR_STTR" in pd.read_excel(res["workbook"], sheet_name=None)


def test_client_match_rules():
    full, bare = {("vale", "maren")}, {"vale", "orchard"}
    assert prospects.client_match("Vale", "Maren", full, bare) == "exact"
    assert prospects.client_match("VALE", "Mikko", full, bare) == "possible"
    assert prospects.client_match("Vale", "Tobias", full, bare) == "last name only"
    assert prospects.client_match("Orchard", "Tobias", full, bare) == "last name only"
    assert prospects.client_match("Fenwright", "Maren", full, bare) == ""


def test_suggest_terms_merges_config(tmp_path):
    cfg = make_core(tmp_path, search_terms={"imaging": 2})
    terms = dict(prospects.suggest_terms(cfg, FakeClient()))
    assert terms["imaging"] == 2
    assert any("zebrafish" in t or "confocal" in t for t in terms)
    assert yaml.safe_load((cfg.folder / "impact-config.yaml").read_text())["prospects"]["search_terms"] == {"imaging": 2}


def multi_pi(appl, num, pis, title, abstract, code="R01", org="UNIVERSITY OF CALIFORNIA, SEASIDE", sub=None):
    p = project(appl, num, pis[0][0], pis[0][1], pis[0][2], org, "CA", "959990000", title, abstract, code=code)
    p["principal_investigators"] = [{"profile_id": pid, "first_name": f, "last_name": l, "middle_name": "",
                                     "title": "PROFESSOR", "is_contact_pi": c} for pid, f, l, c in pis]
    if sub:
        p["subproject_id"] = sub
    return p


def test_multi_pi_grant_one_row_per_contact_pi(tmp_path):
    extra = [
        # contact 201; 202 has no grant of their own -> only in other_pis; 203 is contact on another grant
        multi_pi(30, "1R01GM000030-01", [(202, "TAMSIN", "OKAFOR", False), (201, "BRAM", "ELLERY", True),
                                         (203, "PIA", "LINDQVIST", False)], "Light-sheet imaging of zebrafish fins", IMG),
        multi_pi(31, "1R01GM000031-01", [(203, "PIA", "LINDQVIST", True)], "Confocal microscopy of zebrafish gut", IMG),
        # no is_contact_pi flag anywhere: contact_pi_name decides
        dict(multi_pi(32, "1R01GM000032-01", [(204, "IVO", "MARSH", False), (205, "UNA", "PELL", False)],
                      "Fluorescence imaging of zebrafish larvae", IMG), contact_pi_name="PELL, UNA"),
    ]
    cfg = make_core(tmp_path, review_batch_size=2)
    prospects.run(cfg, FakeClient(projects=PROJECTS + extra))
    t = by_id(prospects.load(cfg)["targets"])
    assert "202" not in t and "204" not in t
    assert t["201"]["role"] == "Contact PI" and t["201"]["grant_numbers"] == "1R01GM000030-01"
    assert "Tamsin Okafor" in t["201"]["other_pis"] and "Pia Lindqvist (also listed)" in t["201"]["other_pis"]
    assert t["203"]["grant_numbers"] == "1R01GM000031-01" and t["203"]["other_pis"] == ""
    assert t["205"]["other_pis"] == "Ivo Marsh"
    assert prospects.TARGET_COLS.index("other_pis") == prospects.TARGET_COLS.index("role") + 1
    # every PI in at most one batch
    rd = prospects.review_dir(cfg)
    batch_pis = [p for f in rd.glob("batch*.json") for p in json.loads(f.read_text())["pis"]]
    ids = [p["id"] for p in batch_pis]
    assert len(ids) == len(set(ids)) and len(list(rd.glob("batch*.json"))) > 1
    assert "Tamsin Okafor" in {p["id"]: p for p in batch_pis}["201"]["other_pis"]


def test_batches_dedupe_repeated_profile_ids(tmp_path):
    cfg = make_core(tmp_path)
    r = {"profile_id": "7", "pi_name": "A B", "institution": "X", "grant_titles": "t", "nih_abstracts": "a"}
    paths = prospects.write_batches(cfg, [r, dict(r), dict(r, profile_id="8")], {}, size=1)
    ids = [p["id"] for f in paths for p in json.loads(f.read_text())["pis"]]
    assert ids == ["7", "8"]


def test_core_grants_excluded(tmp_path):
    extra = [
        # P50 core subproject and a research project of the same P50 (same core project number)
        multi_pi(40, "5P50GM000040-03", [(301, "RHEA", "VANTONGEREN", True)], "Core 1: Light-sheet Imaging Core",
                 IMG, code="P50", sub="0001"),
        multi_pi(41, "5P50GM000040-03", [(302, "SOREN", "ABERNATHY", True)],
                 "Project 2: Zebrafish heart regeneration by light-sheet imaging", IMG, code="P50", sub="0002"),
        # an institution's imaging core (R24 is not a resource code; the title gives it away)
        multi_pi(42, "1R24GM000042-01", [(303, "OPAL", "KINGSLEY", True)], "Confocal Microscopy Core Facility",
                 IMG, code="R24"),
        # S10 instrument: PI with no research grant -> excluded; PI with an R01 -> kept
        multi_pi(43, "1S10OD000043-01", [(304, "WREN", "HOLLIS", True)], "Light-sheet microscope", IMG, code="S10"),
        multi_pi(44, "1S10OD000044-01", [(105, "LUCAN", "FERRIDAY", True)], "Confocal microscope", IMG, code="S10"),
    ]
    cfg = make_core(tmp_path, activity_codes=["R01", "P50", "R24", "S10"])
    res = prospects.run(cfg, FakeClient(projects=PROJECTS + extra))
    data = prospects.load(cfg)
    t = by_id(data["targets"])
    assert "301" not in t and "303" not in t and "304" not in t
    assert "302" in t                                            # research subproject of the same P50 kept
    assert "1S10OD000044-01" in t["105"]["grant_numbers"]       # PI also holds a research grant
    why = {r["project_num"]: r["reason"] for r in data["excluded_core_grants"]}
    assert set(why) == {"5P50GM000040-03", "1R24GM000042-01", "1S10OD000043-01"}
    assert "core component of a P50" in why["5P50GM000040-03"] and "S10" in why["1S10OD000043-01"]
    sheet = pd.read_excel(res["workbook"], sheet_name="Excluded_core_grants")
    assert len(sheet) == 3 and "reason" in sheet.columns


def test_core_title_rule_spares_research_titles():
    s = prospects.settings(type("C", (), {"prospects": {}})())
    t = lambda title, code="R01": prospects.core_grant_reason({"project_title": title, "activity_code": code}, s)
    assert t("Core clock genes and metabolism") == ""            # 'core' as an ordinary word in research
    assert t("Nuclear pore core proteins in aging") == ""
    assert t("Mass Spectrometry Core") != ""
    assert t("Core B: Biostatistics") != ""
    assert t("Clinical Translational Core", "P50") != ""


def test_unreviewed_targets_marked(tmp_path):
    cfg = make_core(tmp_path, scope="us")
    prospects.run(cfg, FakeClient())
    rd = prospects.review_dir(cfg)
    (rd / "verdict1.json").write_text(json.dumps([{"id": "105", "recommendation": "keep", "fit": "high"}]),
                                      encoding="utf-8")
    res = prospects.run(cfg, FakeClient())
    data = prospects.load(cfg)
    rec = {r["profile_id"]: r["recommendation"] for r in data["targets"]}
    assert rec["105"] == "keep" and rec["106"] == prospects.NOT_REVIEWED
    sheet = pd.read_excel(res["workbook"], sheet_name="Targets", dtype=str)
    assert (sheet["recommendation"] == "not reviewed").sum() == len(rec) - 1
    info = dict((k, v) for k, v in data["run_info"] if k != "Note")
    assert info["Targets not reviewed (no verdict)"] == len(rec) - 1
