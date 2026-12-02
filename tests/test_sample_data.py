"""The fictional sample core loads through the same readers the skill uses."""
import hashlib
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sample_data"))

import generate  # noqa: E402
from core_impact import config, inputs  # noqa: E402


@pytest.fixture(scope="module")
def cfg(tmp_path_factory):
    folder = tmp_path_factory.mktemp("example_core")
    generate.write_inputs(folder, random.Random(generate.SEED))
    return config.load(folder)


def test_config(cfg):
    assert cfg.core_name == "Example Imaging Core" and cfg.short_name == "EIC"
    assert (str(cfg.start), str(cfg.end)) == ("2023-07-01", "2026-06-30")
    assert cfg.fiscal_years == [2024, 2025, 2026]
    assert cfg.exclude_pis == [generate.DIRECTOR] and cfg.own_grants == ["S10OD990001"]
    assert generate.DIRECTOR in cfg.core_staff
    assert cfg.prospects.get("search_terms") and cfg.financials["publications"]["core_names"]


def test_orders(cfg):
    o = inputs.orders(cfg)
    assert 300 < len(o) < 900
    assert set(o.affiliation) == {"UC Davis", "Ext-UC", "Ext-NP", "Ext-FP"}
    assert o.amount.gt(0).all() and o.date.notna().all()
    assert "EIC Internal Development" not in set(o.pi)          # alias applied
    assert o.source.iat[0] == "ucd-core-financials orders.csv"


def test_users(cfg):
    u = inputs.users(cfg)
    assert 25 <= len(u) <= 40
    assert u.excluded.sum() == 1
    ucd = u[u.affiliation == "UC Davis"]
    assert (ucd.college != "").all() and (ucd.institution == generate.HOME).all()
    assert u.institution_confirmed.sum() >= len(u) - 3
    assert (u.billings > 0).all()


def test_papers(cfg):
    p = inputs.papers(cfg)
    assert len(p) == 25 and p.core_paper.sum() == 12
    assert p.pmid.astype(int).min() >= 99000001
    assert p.doi.str.startswith("10.99999/").all()


def test_client_names(cfg):
    names = inputs.client_names(cfg)
    assert ("arkwright", "delphine") in names
    assert len(names) > 30


def test_committed_sample_matches_generator(tmp_path):
    """sample_data/example_core/ is exactly what generate.py writes (csv/yaml byte-for-byte)."""
    generate.write_inputs(tmp_path, random.Random(generate.SEED))
    committed = ROOT / "sample_data" / "example_core"
    for rel in ("core-config.yaml", "impact-config.yaml", "affiliations.csv", "institutions.csv",
                "out/internal/data/orders.csv"):
        a, b = ((d / rel).read_bytes().replace(b"\r\n", b"\n") for d in (committed, tmp_path))
        assert hashlib.sha256(a).digest() == hashlib.sha256(b).digest(), rel
    x = pd.read_excel(committed / "out/internal/publications.xlsx", sheet_name=None, dtype=str)
    y = pd.read_excel(tmp_path / "out/internal/publications.xlsx", sheet_name=None, dtype=str)
    assert list(x) == ["Names the core", "Core not named", "Can't check"]
    assert all(x[k].equals(y[k]) for k in x)


def test_outputs_summary_is_consistent(tmp_path):
    s = generate.write_outputs(tmp_path)
    g = pd.read_csv(tmp_path / "internal" / "nih_grants.csv")
    assert len(g) == s["nih_held"]["grants"]
    assert g.dollars_counted.sum() == s["nih_held"]["dollars_counted"]
    assert sum(v["dollars"] for v in s["nih_held"]["by_institute"].values()) == s["nih_held"]["dollars_counted"]
    assert sum(s["nih_held"]["by_fiscal_year"].values()) == s["nih_held"]["dollars_counted"]
    assert s["dollar_rule"] == "ordered_years" and s["nih_paper_linked"]["dollar_rule"] == "window_years"
    # every sample grant was active on a date its holder used the core
    assert (pd.to_datetime(g.first_use_in_grant) >= pd.to_datetime(g.start)).all()
    assert (pd.to_datetime(g.last_use_in_grant) <= pd.to_datetime(g.end)).all()
    linked = pd.read_csv(tmp_path / "internal" / "nih_paper_linked_grants.csv")
    assert linked.held_by_core_user.sum() == s["nih_paper_linked"]["also_held_by_users"]
    assert linked.pmids.astype(str).str.split(";").explode().astype(int).min() >= 99000001
