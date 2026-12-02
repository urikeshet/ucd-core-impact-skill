"""emails: Europe PMC affiliation lookup and confidence rules. No network; everyone is invented."""
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core_impact import config, emails, prospects  # noqa: E402


def author(last, first, aff):
    return {"lastName": last, "firstName": first,
            "authorAffiliationDetailsList": {"authorAffiliation": [{"affiliation": aff}]}}


class FakeEPMC:
    """Answers AUTH:"<last> <initial>" queries from a dict last -> list of authors."""

    def __init__(self, by_last, fail=()):
        self.by_last, self.fail, self.queries = by_last, set(fail), []

    def get_json(self, url, params, pause=0.4):
        q = params["query"]
        self.queries.append(q)
        last = q.split('AUTH:"', 1)[1].split(" ")[0].capitalize()     # Europe PMC ignores case
        if last in self.fail:
            return None
        return {"resultList": {"result": [{"source": "MED", "id": "1", "pubYear": "2025",
                                           "authorList": {"author": self.by_last.get(last, [])}}]}}


EPMC = FakeEPMC({
    "Fenwright": [author("Fenwright", "Maren J", "Dept of Optics, Lakeshore State University. mfenwright@lakeshore.edu.")],
    "Tallisker": [author("Tallisker", "Bram", "Lakeshore State University, imaging-lab@lakeshore.edu")],
    "Oakhurst": [author("Oakhurst", "Delphine", "Somewhere Else Institute. doakhurst@elsewhere.org")],
    "Pellegrue": [author("Pellegrue", "Wynn", "Lakeshore State University. wpellegrue@lakeshore.edu")],
    "Sundry": [author("Sundry", "Opal", "Lakeshore State University. other.person@lakeshore.edu"),
               author("Sundry", "Opal", "Lakeshore State University. osundry@lakeshore.edu")],
}, fail={"Brokenshire"})


def test_confidence_rules():
    hi = emails.lookup(EPMC, "FENWRIGHT", "MAREN", 2026)
    assert hi["email"] == "mfenwright@lakeshore.edu" and hi["email_confidence"] == "high"
    assert "Europe PMC MED:1" in hi["email_source"]
    med = emails.lookup(EPMC, "Tallisker", "Bram", 2026)
    assert med["email"] == "imaging-lab@lakeshore.edu" and med["email_confidence"] == "medium"
    # named email preferred over an unnamed one
    assert emails.lookup(EPMC, "Sundry", "Opal", 2026)["email"] == "osundry@lakeshore.edu"
    # different first name: no match, nothing guessed
    assert emails.lookup(EPMC, "Pellegrue", "Tomas", 2026)["email"] == ""
    # not found at all: empty, never a name-pattern guess
    assert emails.lookup(EPMC, "Nobodyhere", "Ann", 2026) == emails.EMPTY
    # failed lookup: None (not cached)
    assert emails.lookup(EPMC, "Brokenshire", "Ann", 2026) is None
    assert all('PUB_YEAR:[2021 TO 2026]' in q for q in EPMC.queries)


def test_low_when_domain_does_not_fit():
    low = emails.lookup(EPMC, "Oakhurst", "Delphine", 2026)
    assert low["email_confidence"] == "high"
    assert emails.confidence(low, "Lakeshore State University").startswith("low")
    assert emails.confidence(low, "Somewhere Else Institute") == "high"
    assert emails.domain_matches("ab@ucseaside.edu", "University Of California, Seaside")
    assert emails.domain_matches("ab@lsu.edu", "Lakeshore State University")


def _core(tmp_path, rows):
    folder = tmp_path / "imaging_core"
    folder.mkdir()
    (folder / "impact-config.yaml").write_text(yaml.safe_dump(
        {"core_name": "Example Imaging Core", "short_name": "EIC",
         "prospects": {"search_terms": {"imaging": 1}, "email_domain_hints": {"SOMEWHERE ELSE": "sei"}}}),
        encoding="utf-8")
    cfg = config.load(folder)
    prospects.save(cfg, {"run_info": [["Run date", "2026-12-01"]], "targets": rows, "sbir": [],
                         "include_sbir": False, "do_not_contact": [], "excluded_clients": [], "papers": []})
    return cfg


def row(pid, first, last, inst):
    return {"profile_id": pid, "first": first, "last": last, "pi_name": f"{first} {last}", "institution": inst,
            "tier": "C - national", "lead_grant_title": "Imaging things", "grant_titles": "Imaging things",
            "nih_abstracts": "", "papers": []}


def test_run_caches_and_limits(tmp_path):
    rows = [row("1", "Maren", "Fenwright", "Lakeshore State University"),
            row("2", "Delphine", "Oakhurst", "Lakeshore State University"),
            row("3", "Ann", "Brokenshire", "Lakeshore State University"),
            row("4", "Bram", "Tallisker", "Lakeshore State University")]
    cfg = _core(tmp_path, rows)
    client = FakeEPMC(EPMC.by_last, fail={"Brokenshire"})
    res = emails.run(cfg, client, limit=3)
    assert len(client.queries) == 3 and res["failed"] == 1 and res["still_to_look_up"] == 2
    cache = json.loads(emails.cache_path(cfg).read_text())
    assert set(cache) == {"1", "2"}                      # failed lookup not cached
    t = {r["profile_id"]: r for r in prospects.load(cfg)["targets"]}
    assert t["1"]["email_confidence"] == "high"
    assert t["2"]["email_confidence"].startswith("low")
    assert (cfg.sub("outreach") / "outreach_targets.xlsx").exists()

    client2 = FakeEPMC(EPMC.by_last)
    res2 = emails.run(cfg, client2)
    assert len(client2.queries) == 2                     # only the two not cached
    assert res2["with_email"] == 3 and res2["still_to_look_up"] == 0


def test_config_domain_hints(tmp_path):
    cfg = _core(tmp_path, [])
    h = emails.hints(cfg)
    assert not emails.domain_matches("x@sei.org", "Somewhere Else Clinic")
    assert emails.domain_matches("x@sei.org", "Somewhere Else Clinic", h)
