"""Name and institution matching. Ported unchanged from the core-grants-reporter skill:
strict on purpose, so counts are a floor."""
import re

STOP = set("university of at the and for college school medicine center centre medical institute research health "
           "sciences science hospital inc llc system campus foundation obo board regents trustees".split())
UC = {"ucd": "davis", "ucsf": "san francisco", "ucla": "los angeles", "ucsd": "san diego", "ucb": "berkeley",
      "uci": "irvine", "ucr": "riverside", "ucsc": "santa cruz", "ucsb": "santa barbara", "ucm": "merced"}


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", str(s).lower())).strip()


def parse_pi(p):
    """'Last, First Middle (note)' or 'Last First' -> (last, first). first is '' for non-persons."""
    p = re.sub(r"\(.*?\)", " ", str(p)).strip()
    if "," in p:
        last, first = [x.strip() for x in p.split(",", 1)]
    else:
        parts = p.split()
        last, first = (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (p, "")
    first = first.split()[0] if first.split() else ""
    return last, first.rstrip(".")


def name_match(last, first, cand_last, cand_first):
    if norm(last) != norm(cand_last):
        return False
    f, c = norm(first), norm(cand_first)
    return bool(f) and bool(c) and (c.startswith(f[:3]) or f.startswith(c[:3]) or (len(f) == 1 and c[0] == f))


def org_tokens(s):
    s = norm(s)
    s = re.sub(r"\buc ([a-z]+)", r"california \1", s)
    for k, v in UC.items():
        s = re.sub(rf"\b{k}\b", "california " + v, s)
    return {t for t in s.split() if t not in STOP and len(t) > 2}


def org_match(inst, award_org):
    a, b = org_tokens(inst), org_tokens(award_org)
    return bool(a) and bool(b) and (a <= b or (b <= a and len(b) >= 2))
