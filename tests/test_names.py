"""Name and institution matching (strict on purpose). Invented names and institutions only."""
import pytest

from core_impact.names import name_match, norm, org_match, org_tokens, parse_pi


@pytest.mark.parametrize("raw,expected", [
    ("Quillfeather, Ansel", ("Quillfeather", "Ansel")),
    ("Quillfeather, Ansel B.", ("Quillfeather", "Ansel")),
    ("Quillfeather, A.", ("Quillfeather", "A")),
    ("Quillfeather Ansel", ("Quillfeather", "Ansel")),
    ("Quillfeather, Ansel (Lab manager)", ("Quillfeather", "Ansel")),
    ("Labshare", ("Labshare", "")),
    ("", ("", "")),
])
def test_parse_pi(raw, expected):
    assert parse_pi(raw) == expected


@pytest.mark.parametrize("a,b,ok", [
    (("Quillfeather", "Ansel"), ("QUILLFEATHER", "ANSEL"), True),
    (("Quillfeather", "Ansel"), ("Quillfeather", "Anselmo"), True),       # shared 3-letter prefix
    (("Quillfeather", "A"), ("Quillfeather", "Ansel"), True),             # initial
    (("Quillfeather", "Ansel"), ("Quillfeather", "A"), True),
    (("Quillfeather", "Ansel"), ("Quillfeather", "Bertram"), False),
    (("Quillfeather", "Ansel"), ("Quillfeathers", "Ansel"), False),       # surname must be exact
    (("Smith-Varga", "Ilsa"), ("Smith Varga", "Ilsa"), True),             # punctuation ignored
    (("O'Darrow", "Fenn"), ("O Darrow", "Fenn"), True),
    (("Quillfeather", ""), ("Quillfeather", "Ansel"), False),             # no first name, no match
    (("Quillfeather", "Ansel"), ("Quillfeather", ""), False),
])
def test_name_match(a, b, ok):
    assert name_match(*a, *b) is ok


@pytest.mark.parametrize("inst,org,ok", [
    ("Lakeside University", "LAKESIDE UNIVERSITY", True),
    ("Lakeside University", "LAKESIDE UNIVERSITY SCHOOL OF MEDICINE", True),     # stop words ignored
    ("Lakeside University", "NORTHFIELD STATE UNIVERSITY", False),
    ("UC Lakeside", "UNIVERSITY OF CALIFORNIA AT LAKESIDE", True),             # 'UC x' expands
    ("UC Lakeside", "UNIVERSITY OF CALIFORNIA HILLCREST", False),
    ("University of California Lakeside", "UC LAKESIDE HEALTH", True),
    ("Lakeside University", "", False),
    ("", "LAKESIDE UNIVERSITY", False),
    ("University of Medicine", "UNIVERSITY OF MEDICINE", False),                 # only stop words: never a match
    # awardee shorter than the institution: allowed only with two or more distinctive tokens
    ("Northfield State Polytechnic", "NORTHFIELD STATE", True),
    ("Northfield State Polytechnic", "NORTHFIELD", False),
])
def test_org_match(inst, org, ok):
    assert org_match(inst, org) is ok


def test_uc_abbreviations_expand():
    assert org_tokens("UC Lakeside") == {"california", "lakeside"}
    assert norm("  A--b  C ") == "a b c"
