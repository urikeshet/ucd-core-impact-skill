"""Search-term suggestions (core_impact.terms and prospects.suggest_terms). No network: the core's
papers are passed in directly. Abstracts are invented."""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core_impact import config, prospects, terms  # noqa: E402

# Prose-heavy abstracts in the style that produced "study, using, data, significantly ..." before.
ABSTRACTS = [
    "Untargeted metabolomics of plasma in mice fed a high-fat diet. We used liquid chromatography mass "
    "spectrometry to study fatty acids and bile acids. Levels of acylcarnitines were significantly increased.",
    "Lipidomics analysis identified changes in fatty acids associated with disease risk in humans. Data from "
    "mass spectrometry showed increased levels of ceramides.",
    "Gas chromatography mass spectrometry based profiling of urine. Amino acids were identified. The study "
    "shows metabolic changes in patients.",
    "Targeted lipidomics using liquid chromatography mass spectrometry revealed oxylipins and fatty acids in "
    "plasma of patients with cardiovascular disease risk. Results were significantly associated.",
    "We used untargeted metabolomics and stable isotope tracing to study glucose metabolism in cancer cells. "
    "Mass spectrometry data analysis showed increased lactate levels.",
    "Bile acids and a fatty acid were measured by gas chromatography mass spectrometry in mice. Analysis of "
    "metabolites identified changes in the study.",
    "Plasma lipidomics identified ceramides associated with insulin resistance in humans. Mass spectrometry "
    "data. Study of lipid metabolism using new methods.",
    "Oxylipins and fatty acids were quantified by liquid chromatography mass spectrometry. Using untargeted "
    "metabolomics, metabolites associated with disease were identified.",
]
GENERIC_WORDS = {"study", "studies", "using", "used", "data", "significantly", "associated", "increased",
                 "identified", "changes", "levels", "analysis", "risk", "humans", "mice", "disease",
                 "patients", "results", "metabolites", "plasma", "cells", "acid", "acids", "metabolism"}


def suggested(base=()):
    return [t for t, _ in terms.suggest(ABSTRACTS, base=base, n_auto=30)]


def test_generic_words_excluded():
    got = suggested()
    assert got, "expected some suggestions"
    assert not GENERIC_WORDS & set(got)
    for t in got:   # and never inside a phrase either
        assert not {"study", "using", "data", "significantly", "levels", "identified"} & set(t.split()), t


def test_phrases_subsume_their_words():
    got = suggested()
    assert "fatty acids" in got and "fatty" not in got and "acids" not in got
    assert "mass spectrometry" in got
    assert not {"mass", "spectrometry", "chromatography"} & set(got)
    # fragments of a longer name are not offered on their own
    assert "chromatography mass" not in got and "chromatography mass spectrometry" not in got
    assert "liquid chromatography mass spectrometry" in got


def test_plurals_merged_keep_more_frequent_form():
    got = suggested()
    assert "fatty acids" in got and "fatty acid" not in got      # 'fatty acid' occurs once, 'fatty acids' 4x
    assert "bile acids" in got and "bile acid" not in got


def test_base_terms_mask_their_words():
    got = suggested(base=["mass spectrometry", "metabolomics"])
    assert "mass spectrometry" not in got and "metabolomics" not in got
    assert "untargeted metabolomics" in got


def _core(tmp_path, search_terms, technique_terms):
    folder = tmp_path / "core"
    folder.mkdir()
    (folder / "core-config.yaml").write_text(yaml.safe_dump(
        {"core_name": "Example Lipid Facility", "publications": {"technique_terms": technique_terms}}),
        encoding="utf-8")
    (folder / "impact-config.yaml").write_text(yaml.safe_dump(
        {"core_name": "Example Lipid Facility", "prospects": {"search_terms": search_terms}}), encoding="utf-8")
    return config.load(folder)


def _papers():
    return [{"text": a} for a in ABSTRACTS]


def test_technique_terms_included_and_new_flag(tmp_path, capsys, monkeypatch):
    cfg = _core(tmp_path, {"lipidomics": 3},
                ["metabolom*", "Lipidomics", "stable isotope tracing", "MALDI imaging", "proteom*", "oxylip*"])
    got = dict(prospects.suggest_terms(cfg, None, papers=_papers()))
    assert got["lipidomics"] == 3                       # configured weight kept, not duplicated
    assert "Lipidomics" not in got
    # a wildcard stem becomes the papers' most frequent full word, or is skipped; never a bare stem
    assert "metabolomics" in got and "oxylipins" in got
    assert not {"metabolom", "metabolom*", "proteom", "proteom*", "oxylip"} & set(got)
    assert "stable isotope tracing" in got and "MALDI imaging" in got   # even if the papers never say it
    assert all(1 <= w <= 3 for w in got.values())
    assert not GENERIC_WORDS & set(got)

    monkeypatch.setattr(prospects, "core_papers", lambda *a, **k: _papers())
    res = prospects.print_suggested_terms(cfg, None)
    out = capsys.readouterr().out
    lines = {ln.split(":")[0].strip().strip('"'): ln for ln in out.splitlines() if ln.startswith("  \"")}
    assert "# new" not in lines["lipidomics"]
    assert "# new, technique term" in lines["MALDI imaging"]
    assert "# new" in lines["fatty acids"] and "technique" not in lines["fatty acids"]
    assert res["new"] == len(got) - 1


def test_wildcard_stem_expansion():
    texts = ["Untargeted metabolomics and a metabolomic profile.", "Metabolomics of urine.", "Nothing here."]
    assert prospects._expand_stem("metabolom*", texts) == "metabolomics"
    assert prospects._expand_stem("untargeted metabolom*", texts) == "untargeted metabolomics"
    assert prospects._expand_stem("proteom*", texts) is None
    assert prospects._expand_stem("metabolom*", []) is None
