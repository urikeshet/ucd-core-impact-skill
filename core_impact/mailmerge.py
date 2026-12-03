"""Draft one outreach message per prospect (subject, plain text and HTML) from the `mail:` block of
impact-config.yaml, and write outreach_mailmerge.csv / .xlsx for the core to review and send
from its own mail client. NOTHING HERE SENDS EMAIL: there is no SMTP or mail API code in this package.

Rows dropped from the mail merge: fit-review 'exclude' (and 'deprioritize' unless --all), missing or low-confidence email,
duplicate email (the higher-ranked row is kept)."""
import html
import re

import pandas as pd

from . import prospects

INDUSTRY_RE = re.compile(r"\b(inc|llc|corp|corporation|ltd|l\.l\.c|co)\b\.?", re.I)
DEFAULT_SUBJECT = "{core_short} services for your NIH-funded work on {topic}"
MM_COLS = ["email", "pi_name", "institution", "tier", "list", "rate", "recommendation", "fit", "pitch_angle",
           "suggested_services", "client_match", "email_confidence", "email_source", "email_subject", "email_body",
           "email_body_html", "sender_name", "reply_to", "lead_grant_title", "paper1", "paper1_url", "paper2",
           "paper2_url", "paper3", "paper3_url", "profile_id"]


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def mail(cfg):
    return {k: (v if v is not None else "") for k, v in (cfg.mail or {}).items()}


def sender_ready(cfg):
    m = mail(cfg)
    return bool(str(m.get("sender_name", "")).strip() and str(m.get("reply_to", "")).strip())


SUBJECT_MAX = 90
GENERIC_SUBJECT = "{core_short} services for your NIH-funded research"
_BREAKS = re.compile(r"\s+(?:in|and|of|for|with|using|during|to)\s+|,\s+|;\s+", re.I)
_PROPER = {"alzheimer", "parkinson", "huntington", "crohn", "down", "lyme", "zika", "ebola", "american", "african",
           "asian", "hispanic", "latino", "latinx", "native", "indigenous", "california", "mexican", "chinese",
           "drosophila", "arabidopsis", "xenopus", "toxoplasma", "plasmodium", "salmonella", "escherichia",
           "staphylococcus", "streptococcus", "mycobacterium", "candida", "pseudomonas", "wnt", "notch", "hedgehog"}


def _lower_first(t):
    """Lower-case the first word only if it is an ordinary word: 'Genetic' -> 'genetic', but not an
    acronym (ATP, mTOR), gene/mixed case (p53, IL-6), possessive ('Alzheimer's) or a known proper noun."""
    m = re.match(r"([A-Za-z][\w\-']*)(.*)", t, re.S)
    if not m:
        return t
    w, rest = m.groups()
    ordinary = re.fullmatch(r"[A-Z][a-z]+(?:-[a-z]+)*", w) and w.lower() not in _PROPER
    return (w.lower() + rest) if ordinary else t


def short_topic(title, max_len=SUBJECT_MAX):
    """A grant title as a subject-line topic: the part before a colon or dash, title's own
    capitalisation kept (first word lower-cased if ordinary). If longer than max_len, cut before a
    natural break (' in ', ' and ', ' of ', a comma, ...) - never mid-word, never '...'. Returns ''
    if no cut of at least two words fits."""
    t = prospects.clean(title)
    parts = [p.strip().rstrip(".;,") for p in re.split(r"\s*:\s*| [-–—] ", t) if p.strip()]
    t = next((p for p in parts if len(p.split()) >= 2), parts[0] if parts else "")   # skip 'PROBE:'-style acronyms
    if t.isupper():
        t = t.capitalize()                  # all caps: acronyms cannot be told apart, keep as sentence
    else:
        words = t.split(" ")
        caps = [w for w in words[1:] if len(w) > 3 and w[:1].isupper()]
        long_ = [w for w in words[1:] if len(w) > 3]
        if long_ and len(caps) / len(long_) > 0.5:      # Title Case: make it sentence case, word by word
            t = " ".join(_lower_first(w) for w in words)
        else:
            t = _lower_first(t)
    if len(t) <= max_len:
        return t
    cuts = [m.start() for m in _BREAKS.finditer(t) if m.start() <= max_len]
    heads = [t[:c].strip() for c in cuts]
    for head in heads:                       # the shortest cut that still says something (3+ words)
        if len(head.split()) >= 3:
            return head
    for head in reversed(heads):
        if len(head.split()) >= 2:
            return head
    return ""


def rate_of(row):
    if row.get("list") == prospects.LIST_SBIR or INDUSTRY_RE.search(str(row.get("institution", ""))):
        return "industry"
    return "uc" if str(row.get("tier", "")).startswith("A") else "academic"


def _last(row):
    return prospects.title_case(row.get("last") or str(row.get("pi_name", "")).split(" ")[-1])


def compose(cfg, row):
    """(subject, plain, html) for one prospect row (a prospects.json record)."""
    m = mail(cfg)
    core = cfg.core_name or cfg.short_name or "core facility"
    short = cfg.short_name or cfg.core_name or "Core"
    name, title = str(m.get("sender_name", "")).strip(), str(m.get("sender_title", "")).strip()
    reply, site = str(m.get("reply_to", "")).strip(), str(m.get("website", "")).strip()
    grant = prospects.clean(row.get("lead_grant_title", ""))
    fields = _Safe(core_short=short, core_name=core, topic="", last=_last(row), pi_name=row.get("pi_name", ""),
                   institution=row.get("institution", ""))
    template = str(m.get("subject") or DEFAULT_SUBJECT)
    budget = SUBJECT_MAX - len(prospects.clean(template.format_map(fields))) - 1     # -1: the space before it
    topic = short_topic(grant, max(budget, 0)) if "{topic}" in template else ""
    if "{topic}" in template and not topic:
        custom = m.get("subject") and prospects.clean(str(m["subject"])) != DEFAULT_SUBJECT
        template = template.replace("work on {topic}", "research").replace("{topic}", "your research") \
            if custom else GENERIC_SUBJECT
        topic = "your research"
    fields["topic"] = topic
    subject = prospects.clean(template.format_map(fields))
    rates = m.get("rates_note") or {}
    rate_note = str((rates if isinstance(rates, dict) else {}).get(rate_of(row)) or "").strip()
    svc = prospects.clean(row.get("suggested_services", ""))
    papers = (row.get("papers") or [])[:2]
    home = cfg.home_institution

    who = f"{name}, {title}" if title else name
    intro = (f"I'm {who} at the {core} ({home}). I came across your NIH-funded project \"{grant}\" "
             f"and thought the core could be useful for this work.")
    svc_line = f"Based on the project description, these services may be a good fit: {svc}." if svc else ""
    paper_lead = "Two studies that used the core on related questions:" if len(papers) > 1 else \
        "A study that used the core on a related question:"
    call = f"Happy to set up a short call about study design, samples and pricing. You can reach me at {reply}."
    sig = [x for x in (name, title, core, home, site) if x]

    p = [f"Dear Dr. {_last(row)},", "", intro]
    if svc_line:
        p += ["", svc_line]
    if papers:
        p += ["", paper_lead] + [f"  - {x['title']} ({x['journal']}, {x['year']}) {x['url']}".rstrip() for x in papers]
    if rate_note:
        p += ["", rate_note]
    if site:
        p += ["", f"Our services and how to start a project: {site}"]
    p += ["", call, "", "Best regards,"] + sig
    plain = "\n".join(p)

    e = lambda s: html.escape(str(s), quote=False)
    a = lambda u, t: f'<a href="{html.escape(u, quote=True)}">{e(t)}</a>' if u else e(t)
    h = [f"Dear Dr. {e(_last(row))},", "", e(intro)]
    if svc_line:
        h += ["", e(svc_line)]
    if papers:
        h += ["", e(paper_lead)] + [f"&nbsp;&nbsp;&bull; {a(x['url'], x['title'])} ({e(x['journal'])}, {e(x['year'])})"
                                    for x in papers]
    if rate_note:
        h += ["", e(rate_note)]
    if site:
        h += ["", f"Our services and how to start a project: {a(site, site)}"]
    h += ["", e(call).replace(e(reply), a("mailto:" + reply, reply)), "", "Best regards,"] + [e(x) for x in sig[:-1]]
    if site:
        h.append(a(site, site))
    elif sig:
        h.append(e(sig[-1]))
    return subject, plain, "<br>\n".join(h)


def select(rows, include_deprioritized=False):
    """Apply the mail-merge filters. Returns (kept rows, {reason: count})."""
    kept, dropped, seen = [], {}, set()
    for r in rows:
        em = str(r.get("email") or "").strip().lower()
        conf = str(r.get("email_confidence") or "")
        rec = str(r.get("recommendation") or "").lower()
        if rec == "exclude":
            why = "excluded by fit review"
        elif rec == "deprioritize" and not include_deprioritized:
            why = "deprioritized by fit review"
        elif not em:
            why = "no email"
        elif conf.startswith("low"):
            why = "low-confidence email"
        elif em in seen:
            why = "duplicate email"
        else:
            seen.add(em)
            kept.append(r)
            continue
        dropped[why] = dropped.get(why, 0) + 1
    return kept, dropped


def run(cfg, include_deprioritized=False):
    if not sender_ready(cfg):
        raise SystemExit("mail.sender_name and mail.reply_to must be set in impact-config.yaml before drafting "
                         "messages (the drafts are signed with them). Nothing was written.")
    data = prospects.load(cfg)
    from . import emails
    emails.apply_cache(cfg, data)
    rows = [dict(r, list=prospects.LIST_MAIN) for r in data["targets"]]
    if data.get("include_sbir"):
        rows += [dict(r, list=prospects.LIST_SBIR) for r in data["sbir"]]
    kept, dropped = select(rows, include_deprioritized)
    m = mail(cfg)
    out = []
    for r in kept:
        r = prospects.flatten_papers(dict(r))
        r["email_subject"], r["email_body"], r["email_body_html"] = compose(cfg, r)
        r["rate"] = rate_of(r)
        r["sender_name"], r["reply_to"] = m.get("sender_name", ""), m.get("reply_to", "")
        out.append(r)
    df = pd.DataFrame(out)
    for c in MM_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[MM_COLS]
    d = prospects.outdir(cfg)
    csv, xlsx = d / "outreach_mailmerge.csv", d / "outreach_mailmerge.xlsx"
    df.to_csv(csv, index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        prospects._xl_safe(df).to_excel(w, sheet_name="mailmerge", index=False)
        ws = w.book["mailmerge"]
        H = {c.value: i + 1 for i, c in enumerate(ws[1])}
        for r in range(2, ws.max_row + 1):
            for k in (1, 2, 3):
                c, u = ws.cell(r, H[f"paper{k}"]), ws.cell(r, H[f"paper{k}_url"]).value
                if c.value and u:
                    c.hyperlink = u
                    c.style = "Hyperlink"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    return dict(drafted=len(df), dropped=dropped, per_list=df["list"].value_counts().to_dict() if len(df) else {},
                sent=0, csv=str(csv), xlsx=str(xlsx),
                note="Drafts only. Review them, then send from your own mail client.")
