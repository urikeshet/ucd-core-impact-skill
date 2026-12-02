"""Paper-linked grants: PMID -> RePORTER publication links -> core project numbers -> project records.
Also checks the request shapes the real RePORTER API accepts (verified live; see paperlink.py)."""
import pandas as pd

from core_impact import config, paperlink
from core_impact.reporter import PUBLICATIONS, Client
from test_grants import FakeClient
from test_inputs import make_core, write_papers


def test_chain(tmp_path):
    folder = make_core(tmp_path)
    write_papers(folder, [("111", "Names the core"), ("222", "Names the core"), ("333", "No mention")])
    client = FakeClient()
    g, s = paperlink.run(config.load(folder), client)
    assert list(g.columns) == paperlink.COLS
    assert set(g.grant) == {"R01AA000001", "R01DD000040"}
    assert g.set_index("grant").loc["R01AA000001", "dollars_counted"] == 950
    assert s["grants"] == 2 and s["papers_checked"] == 2 and s["papers_with_grants"] == 1
    assert s["dollar_rule"] == "window_years" and "no order dates" in s["dollar_rule_text"]
    assert s["by_institute"] == {"NIGMS": {"grants": 1, "dollars": 950}, "NIAID": {"grants": 1, "dollars": 900}}
    assert any("ended before the window" in n for n in s["notes"])
    pubs = [c[1] for c in client.calls if c[0] == "publications"]
    assert pubs == [{"pmids": ["111", "222"]}]
    proj = [c[1] for c in client.calls if c[0] == "projects"]
    assert proj and all(c["exclude_subprojects"] for c in proj)
    assert "S10OD000009" not in proj[0]["project_nums"]          # own grant never looked up
    assert "P01FF000042" not in set(g.grant)


def test_no_papers_is_not_an_error(tmp_path):
    g, s = paperlink.run(config.load(make_core(tmp_path)), FakeClient())
    assert g.empty and list(g.columns) == paperlink.COLS
    assert s["grants"] == 0 and s["papers_checked"] == 0 and s["notes"]


def test_failed_publication_lookup_is_reported(tmp_path):
    folder = make_core(tmp_path)
    write_papers(folder, [("111", "Names the core")])
    g, s = paperlink.run(config.load(folder), FakeClient(fail_pubs=True))
    assert g.empty and any("failed" in n for n in s["notes"])


class _Resp:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class _Session:
    def __init__(self, pages):
        self.pages, self.sent = list(pages), []

    def post(self, url, json=None, headers=None, timeout=None):
        self.sent.append((url, json, headers))
        return _Resp(self.pages.pop(0))


def test_client_publications_request_shape(tmp_path):
    # shape observed live: {"meta": {...}, "results": [{"coreproject", "pmid" (int), "applid" (int)}]}
    page = {"meta": {"total": 2}, "results": [{"coreproject": "R01AA000001", "pmid": 111, "applid": 5},
                                              {"coreproject": "R01DD000040", "pmid": 111, "applid": 6}]}
    sess = _Session([page])
    c = Client(tmp_path / "cache", pause=0, session=sess)
    res = c.publications({"pmids": ["111"]})
    assert [r["coreproject"] for r in res] == ["R01AA000001", "R01DD000040"]
    url, body, headers = sess.sent[0]
    assert url == PUBLICATIONS
    assert body == {"criteria": {"pmids": ["111"]}, "offset": 0, "limit": 500}
    assert "@" not in headers["User-Agent"]
    assert c.publications({"pmids": ["111"]}) == res and len(sess.sent) == 1      # cached this month
