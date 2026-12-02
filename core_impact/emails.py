"""Contact emails for the prospect list, from author affiliations in Europe PMC (last 5 years).

Confidence:
  high   - the email's local part contains the PI's name (last name or first name)
  medium - an email in the PI's own affiliation line, local part does not contain the name
  low    - the email's domain does not fit the PI's current institution (kept for review, never mailed)
No email is ever guessed from a name pattern. Results are cached in outreach/email_cache.json
(by NIH profile id), so later runs only look up new PIs.
"""
import json
import re
from datetime import date

from .names import norm

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LOW = "low - domain differs from current institution"
EMPTY = {"email": "", "email_source": "", "email_confidence": ""}
# Institution name fragment -> domain fragment, for names whose domain does not echo them.
# Extend per core with prospects.email_domain_hints in impact-config.yaml.
DOMAIN_HINTS = {"DAVIS": "ucdavis", "SAN FRANCISCO": "ucsf", "SAN DIEGO": "ucsd", "LOS ANGELES": "ucla",
                "IRVINE": "uci", "RIVERSIDE": "ucr", "BERKELEY": "berkeley", "SANTA CRUZ": "ucsc",
                "SANTA BARBARA": "ucsb", "MERCED": "ucmerced", "LAWRENCE BERKELEY": "lbl",
                "LAWRENCE LIVERMORE": "llnl"}
STOP = {"university", "college", "medical", "center", "centre", "institute", "health", "hospital", "research",
        "school", "medicine", "sciences", "science", "foundation", "state", "the", "of", "and", "for", "at", "inc",
        "system", "systems", "univ", "ctr"}


def cache_path(cfg):
    return cfg.sub("outreach") / "email_cache.json"


def load_cache(cfg):
    p = cache_path(cfg)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        return {}


def save_cache(cfg, cache):
    cache_path(cfg).write_text(json.dumps(cache, indent=0), encoding="utf-8")


def hints(cfg):
    h = dict(DOMAIN_HINTS)
    h.update({str(k).upper(): str(v).lower() for k, v in ((cfg.prospects or {}).get("email_domain_hints") or {}).items()})
    return h


def domain_matches(email, institution, domain_hints=DOMAIN_HINTS):
    """Heuristic: does the email domain plausibly belong to the PI's current institution?"""
    dom = email.split("@")[-1].lower()
    inst = str(institution or "").upper()
    if not inst:
        return True
    for key, d in domain_hints.items():
        if key in inst and d in dom:
            return True
    words = [w for w in re.findall(r"[a-z]+", inst.lower()) if w not in STOP]
    if any(len(w) >= 4 and w[:4] in dom for w in words):
        return True
    acro = "".join(w[0] for w in re.findall(r"[a-z]+", inst.lower()) if w not in {"of", "the", "and", "at", "for"})
    return len(acro) >= 2 and any(acro.startswith(part) or part.startswith(acro[:3])
                                  for part in dom.split(".")[:-1] if len(part) >= 2)


def _letters(s):
    return re.sub(r"[^a-z]", "", norm(s))


def lookup(client, last, first, year=None):
    """{email, email_source, email_confidence ('high'|'medium'|'')} or None if the lookup failed."""
    year = year or date.today().year
    last_n, first_n = norm(last), norm(first).split()[0] if norm(first) else ""
    if not last_n or not first_n:
        return dict(EMPTY)
    q = f'AUTH:"{clean_name(last)} {first_n[:1].upper()}" AND PUB_YEAR:[{year - 5} TO {year}]'
    js = client.get_json(EPMC, {"query": q, "format": "json", "resultType": "core", "pageSize": 50,
                                "sort": "P_PDATE_D desc"})
    if js is None:
        return None
    best = None
    for rec in (js.get("resultList") or {}).get("result") or []:
        for a in (rec.get("authorList") or {}).get("author") or []:
            if norm(a.get("lastName", "")) != last_n or not norm(a.get("firstName", "")).startswith(first_n):
                continue
            affs = " ".join(x.get("affiliation", "") for x in
                            (a.get("authorAffiliationDetailsList") or {}).get("authorAffiliation") or [])
            affs += " " + str(a.get("affiliation") or "")
            for em in EMAIL_RE.findall(affs):
                em = em.rstrip(".").lower()
                local = _letters(em.split("@")[0])
                l5, f4 = _letters(last)[:5], _letters(first_n)[:4]
                named = (len(l5) >= 3 and l5 in local) or (len(f4) >= 3 and f4 in local)
                sc = 2 if named else 1
                if not best or sc > best[0]:
                    best = (sc, em, rec)
        if best and best[0] == 2:
            break
    if not best:
        return dict(EMPTY)
    rec = best[2]
    return {"email": best[1], "email_source": f'Europe PMC {rec.get("source")}:{rec.get("id")} ({rec.get("pubYear")})',
            "email_confidence": "high" if best[0] == 2 else "medium"}


def clean_name(s):
    return re.sub(r"[\"\\]", "", str(s)).strip()


def confidence(found, institution, domain_hints=DOMAIN_HINTS):
    if found.get("email") and not domain_matches(found["email"], institution, domain_hints):
        return LOW
    return found.get("email_confidence", "")


def apply_cache(cfg, data):
    """Copy cached emails onto every target row (no network). Applies the domain check."""
    cache, h = load_cache(cfg), hints(cfg)
    for r in data.get("targets", []) + data.get("sbir", []):
        f = cache.get(str(r.get("profile_id"))) or EMPTY
        r["email"], r["email_source"] = f.get("email", ""), f.get("email_source", "")
        r["email_confidence"] = confidence(f, r.get("institution", ""), h)
    return data


ORDER = {"keep": 0, "": 1, "not reviewed": 1, "deprioritize": 2}


def run(cfg, client, limit=None, keep_only=False):
    """One Europe PMC query per prospect (slow: allow ~1 hour per 150). Prospects the fit review kept
    go first, then unreviewed ones, then deprioritized; keep_only looks up only the kept ones."""
    from . import prospects
    data = prospects.load(cfg)
    cache = load_cache(cfg)
    rows = data["targets"] + data["sbir"]
    rec = lambda r: str(r.get("recommendation") or "").strip().lower()
    todo = sorted((r for r in rows if str(r["profile_id"]) not in cache), key=lambda r: ORDER.get(rec(r), 1))
    if keep_only:
        todo = [r for r in todo if rec(r) == "keep"]
    if limit:
        todo = todo[:limit]
    failed = 0
    for n, r in enumerate(todo, 1):
        got = lookup(client, r.get("last", ""), r.get("first", ""))
        if got is None:
            failed += 1          # not cached: retried next run
        else:
            cache[str(r["profile_id"])] = got
        if n % 25 == 0:
            save_cache(cfg, cache)
            print(f"  emails: {n}/{len(todo)}", flush=True)
    save_cache(cfg, cache)
    apply_cache(cfg, data)
    prospects.save(cfg, data)
    xlsx = prospects.write_workbook(cfg, data)
    conf = {}
    for r in rows:
        if r.get("email"):
            k = "low" if r["email_confidence"].startswith("low") else r["email_confidence"]
            conf[k] = conf.get(k, 0) + 1
    return dict(looked_up=len(todo) - failed, failed=failed, still_to_look_up=sum(str(r["profile_id"]) not in cache
                                                                                  for r in rows),
                with_email=sum(bool(r.get("email")) for r in rows), by_confidence=conf, rows=len(rows),
                cache=str(cache_path(cfg)), workbook=str(xlsx))
