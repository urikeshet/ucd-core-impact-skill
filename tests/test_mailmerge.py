"""mailmerge: drafts, filters, missing-sender stop, and that nothing can send mail. Everyone is invented."""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core_impact import config, emails, mailmerge, prospects  # noqa: E402

MAIL = {"sender_name": "Rowan Example", "sender_title": "Core Manager", "reply_to": "imaging-core@example.test",
        "website": "https://imaging.example.test", "subject": "{core_short} services for your work on {topic}",
        "rates_note": {"uc": "UC labs pay internal rates.", "academic": "Academic rates apply.",
                       "industry": "Industry rates apply."}}
PAPER = {"title": "Light-sheet imaging of invented fins", "journal": "Journal of Invented Results", "year": "2024",
         "url": "https://doi.org/10.0000/x1", "sim": 0.4, "shared": ["light sheet"]}


def row(pid, last, tier="C - national", inst="Lakeshore State University", **kw):
    r = {"profile_id": pid, "first": "Maren", "last": last.upper(), "pi_name": f"Maren {last}", "institution": inst,
         "tier": tier, "lead_grant_title": "Live imaging of fin regeneration: a zebrafish model",
         "grant_titles": "x", "nih_abstracts": "x", "papers": [PAPER], "recommendation": "", "client_match": "",
         "suggested_services": "", "relevance_score": 0.9}
    r.update(kw)
    return r


def make(tmp_path, rows, cache, mail=MAIL, sbir=()):
    folder = tmp_path / "imaging_core"
    folder.mkdir()
    (folder / "impact-config.yaml").write_text(yaml.safe_dump(
        {"core_name": "Example Imaging Core", "short_name": "EIC", "home_institution": "University of California, Seaside",
         "prospects": {"search_terms": {"imaging": 1}}, "mail": mail}), encoding="utf-8")
    cfg = config.load(folder)
    prospects.save(cfg, {"run_info": [], "targets": rows, "sbir": list(sbir), "include_sbir": bool(sbir),
                         "do_not_contact": [], "excluded_clients": [], "papers": []})
    emails.save_cache(cfg, cache)
    return cfg


def hit(email, conf="high"):
    return {"email": email, "email_source": "Europe PMC MED:1 (2025)", "email_confidence": conf}


def test_filters_and_drafts(tmp_path):
    rows = [row("1", "Fenwright", suggested_services="Light-sheet imaging"),
            row("2", "Tallisker", recommendation="exclude"),
            row("3", "Oakhurst"),                                 # no email
            row("4", "Pellegrue"),                                # low confidence (domain)
            row("5", "Sundry"),                                   # duplicate of 1's email
            row("6", "Marchbank", tier="A - home system", inst="University Of California, Seaside")]
    cache = {"1": hit("mfenwright@lakeshore.edu"), "2": hit("btallisker@lakeshore.edu"),
             "4": hit("wpellegrue@elsewhere.org"), "5": hit("mfenwright@lakeshore.edu", "medium"),
             "6": hit("mmarchbank@ucseaside.edu")}
    cfg = make(tmp_path, rows, cache)
    res = mailmerge.run(cfg)
    assert res["drafted"] == 2 and res["sent"] == 0
    assert res["dropped"] == {"excluded by fit review": 1, "no email": 1, "low-confidence email": 1,
                              "duplicate email": 1}
    mm = pd.read_csv(res["csv"], dtype=str).fillna("")
    assert list(mm.profile_id) == ["1", "6"]
    one = mm.iloc[0]
    assert one.email_subject == "EIC services for your work on live imaging of fin regeneration"
    body = one.email_body
    assert body.startswith("Dear Dr. Fenwright,")
    assert "Live imaging of fin regeneration: a zebrafish model" in body
    assert PAPER["title"] in body and "Light-sheet imaging" in body
    assert "Academic rates apply." in body and "Rowan Example" in body and "imaging-core@example.test" in body
    assert '<a href="https://doi.org/10.0000/x1">' in one.email_body_html
    assert mm.iloc[1].rate == "uc" and "UC labs pay internal rates." in mm.iloc[1].email_body
    assert Path(res["xlsx"]).exists()


def test_industry_rate_for_sbir(tmp_path):
    sb = row("9", "Oakenshaw", inst="Invented Optics Inc")
    cfg = make(tmp_path, [], {"9": hit("poakenshaw@inventedoptics.com")}, sbir=[sb])
    res = mailmerge.run(cfg)
    mm = pd.read_csv(res["csv"], dtype=str)
    assert list(mm.list) == ["Industry_SBIR_STTR"] and mm.iloc[0].rate == "industry"
    assert "Industry rates apply." in mm.iloc[0].email_body


@pytest.mark.parametrize("missing", ["sender_name", "reply_to"])
def test_missing_sender_stops(tmp_path, missing):
    cfg = make(tmp_path, [row("1", "Fenwright")], {"1": hit("mfenwright@lakeshore.edu")},
               mail={**MAIL, missing: ""})
    with pytest.raises(SystemExit, match="sender_name and mail.reply_to"):
        mailmerge.run(cfg)
    assert not (prospects.outdir(cfg) / "outreach_mailmerge.csv").exists()


def test_no_code_path_sends_mail():
    src = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "core_impact").glob("*.py"))
    assert not re.search(r"^\s*(import|from)\s+(smtplib|imaplib|win32com|exchangelib|yagmail)\b", src, re.M)
    assert not re.search(r"\.(sendmail|send_message)\(|smtplib\.", src)


def test_short_topic():
    assert mailmerge.short_topic("Live imaging of fins: a model") == "live imaging of fins"
    assert mailmerge.short_topic("ATP-SENSITIVE CHANNELS IN FINS") == "Atp-sensitive channels in fins"
    assert mailmerge.short_topic("Long-term imaging") == "long-term imaging"


def test_subject_topic_reads_naturally(tmp_path):
    long = "Genetic and Gut Microbial Regulation of Indole-3 Propionate in Metabolic Disease"
    # first word lower-cased only when ordinary; the title's own capitals kept
    assert mailmerge.short_topic(long, 60) == "genetic and gut microbial regulation"
    assert mailmerge.short_topic(long, 45) == "genetic and gut microbial regulation"
    assert mailmerge.short_topic(long, 29) == ""                  # no two-word cut fits: caller goes generic
    assert mailmerge.short_topic("mTOR signalling in fins") == "mTOR signalling in fins"
    assert mailmerge.short_topic("IL-6 in fin repair") == "IL-6 in fin repair"
    assert mailmerge.short_topic("Alzheimer's disease in zebrafish") == "Alzheimer's disease in zebrafish"
    assert mailmerge.short_topic("Drosophila wing growth") == "Drosophila wing growth"
    # default subject: at most SUBJECT_MAX characters, never '...', never cut mid-word
    cfg = make_core_for_subject(tmp_path)
    for title in (long, "Live imaging of fin regeneration: a zebrafish model",
                  "Mechanisms of Supercalifragilisticexpialidocious Regeneration Within Extraordinarily Long Titles"):
        subj = mailmerge.compose(cfg, row("1", "Vale", lead_grant_title=title))[0]
        assert len(subj) <= mailmerge.SUBJECT_MAX and "..." not in subj, subj
        topic = subj.split(" work on ", 1)[1] if " work on " in subj else ""
        assert not topic or title.lower().startswith(topic.lower()), subj
    assert mailmerge.compose(cfg, row("1", "Vale", lead_grant_title=long))[0] == \
        "EIC services for your NIH-funded work on genetic and gut microbial regulation"
    assert mailmerge.compose(cfg, row("1", "Vale"))[0] == \
        "EIC services for your NIH-funded work on live imaging of fin regeneration"
    long_word = "Supercalifragilisticexpialidociousandmore " * 4
    assert mailmerge.compose(cfg, row("1", "Vale", lead_grant_title=long_word))[0] == \
        "EIC services for your NIH-funded research"


def make_core_for_subject(tmp_path):
    mail = {k: v for k, v in MAIL.items() if k != "subject"}
    folder = tmp_path / "subject_core"
    folder.mkdir()
    (folder / "impact-config.yaml").write_text(yaml.safe_dump(
        {"core_name": "Example Imaging Core", "short_name": "EIC", "home_institution": "University of California, Seaside",
         "prospects": {"search_terms": {"imaging": 1}}, "mail": mail}), encoding="utf-8")
    return config.load(folder)


def test_deprioritized_dropped_unless_asked():
    rows = [{"email": "a@x.edu", "email_confidence": "high", "recommendation": "keep"},
            {"email": "b@x.edu", "email_confidence": "high", "recommendation": "deprioritize"},
            {"email": "c@x.edu", "email_confidence": "high", "recommendation": ""}]
    kept, dropped = mailmerge.select(rows)
    assert [r["email"] for r in kept] == ["a@x.edu", "c@x.edu"]
    assert dropped == {"deprioritized by fit review": 1}
    assert len(mailmerge.select(rows, include_deprioritized=True)[0]) == 3
