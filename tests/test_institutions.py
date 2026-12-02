"""institutions.csv: fill order, user edits kept, confirmed rows never touched. Invented data only."""
import pandas as pd

from core_impact import config, institutions
from test_grants import ANSEL, FakeClient, rec
from test_inputs import make_core


def _read(cfg):
    return pd.read_csv(institutions.path(cfg), dtype=str).fillna("").set_index("group")


def test_fill_order_financials_layout(tmp_path):
    cfg = config.load(make_core(tmp_path))
    res = institutions.run(cfg, FakeClient())
    t = _read(cfg)
    assert list(pd.read_csv(institutions.path(cfg)).columns) == ["group", "institution", "source", "confirmed"]
    assert t.loc["Quillfeather, Ansel"].tolist() == ["Lakeside University", "home campus", "Y"]
    assert t.loc["Marrowgate, Teodric", "institution"] == "NORTHFIELD STATE UNIVERSITY"
    assert t.loc["Marrowgate, Teodric", "source"] == "RePORTER guess (email domain northfield.example.edu)"
    assert t.loc["Marrowgate, Teodric", "confirmed"] == "N"
    assert t.loc["Pellucid, Ovra", "institution"] == ""
    assert t.loc["Pellucid, Ovra", "source"].startswith("unknown")
    assert "Labshare" not in t.index                          # not a person
    assert "Imaging Core Account" not in t.index              # alias resolved to the real PI
    assert res["confirmed"] == 3 and res["to_confirm"] == 1 and res["unknown"] == 1


def test_usage_report_hint_is_confirmed(tmp_path):
    cfg = config.load(make_core(tmp_path, layout="usage"))
    client = FakeClient()
    institutions.run(cfg, client)
    t = _read(cfg)
    assert t.loc["Marrowgate, Teodric"].tolist() == ["Northfield State University", "PPMS usage report", "Y"]
    # only Pellucid needed a RePORTER search
    assert [c[1]["pi_names"][0]["last_name"] for c in client.calls] == ["Pellucid"]


def test_confirmed_and_user_edited_rows_are_kept(tmp_path):
    cfg = config.load(make_core(tmp_path))
    pd.DataFrame([
        {"group": "Quillfeather, Ansel", "institution": "Somewhere Else College", "source": "me", "confirmed": "Y"},
        {"group": "Marrowgate, Teodric", "institution": "Hillcrest Institute", "source": "asked the PI", "confirmed": "N"},
        {"group": "Pellucid, Ovra", "institution": "Hillcrest Institute", "source": "unknown", "confirmed": "N"},
        {"group": "Gone, Formerly", "institution": "Hillcrest Institute", "source": "", "confirmed": "Y"},
    ]).to_csv(institutions.path(cfg), index=False)
    client = FakeClient()
    institutions.run(cfg, client)
    t = _read(cfg)
    assert t.loc["Quillfeather, Ansel"].tolist() == ["Somewhere Else College", "me", "Y"]
    assert t.loc["Marrowgate, Teodric"].tolist() == ["Hillcrest Institute", "asked the PI", "N"]
    assert t.loc["Pellucid, Ovra", "institution"] == "Hillcrest Institute"     # typed into an 'unknown' row
    assert "Gone, Formerly" in t.index                                          # rows are never deleted
    assert t.loc["Brindlewood, Corra", "source"] == "home campus"               # new row still filled
    assert client.calls == []


def test_rerun_keeps_pending_guess_and_retries_unknown(tmp_path):
    cfg = config.load(make_core(tmp_path))
    institutions.run(cfg, FakeClient())
    client = FakeClient()
    institutions.run(cfg, client)
    assert [c[1]["pi_names"][0]["last_name"] for c in client.calls] == ["Pellucid"]


def test_guess_needs_the_pi_listed_and_picks_most_common_org():
    other = {"last_name": "QUILLFEATHER", "first_name": "BERTRAM"}

    class C:
        def projects(self, criteria):
            return [rec(1, "R01AA000001", 2024, 1, "HILLCREST INSTITUTE", [ANSEL]),
                    rec(2, "R01AA000001", 2025, 1, "HILLCREST INSTITUTE", [ANSEL]),   # same grant: one vote
                    rec(3, "R01BB000002", 2025, 1, "LAKESIDE UNIVERSITY", [ANSEL]),
                    rec(4, "R01CC000003", 2025, 1, "LAKESIDE UNIVERSITY", [ANSEL]),
                    rec(5, "R01DD000004", 2025, 1, "NORTHFIELD STATE UNIVERSITY", [other]),
                    rec(6, "R01EE000005", 2025, 1, "NORTHFIELD STATE UNIVERSITY", [other]),
                    rec(7, "R01FF000006", 2025, 1, "NORTHFIELD STATE UNIVERSITY", [other])]
    assert institutions.guess(C(), "Quillfeather", "Ansel") == "LAKESIDE UNIVERSITY"


def test_failed_lookup_is_not_a_guess(tmp_path):
    cfg = config.load(make_core(tmp_path))

    class Down(FakeClient):
        def projects(self, criteria, include_fields=None, max_records=14500):
            return None
    institutions.run(cfg, Down())
    t = _read(cfg)
    assert t.loc["Marrowgate, Teodric", "institution"] == ""
    assert t.loc["Marrowgate, Teodric", "confirmed"] == "N"
