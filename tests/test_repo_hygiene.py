"""No tracked file may name the real core this was developed on, or its people.

Forbidden tokens are stored only as SHA-256 hashes in tests/forbidden_sha256.txt (add more with
tools/add_forbidden_token.py). Every git-trackable text file is split into lower-cased words; each
word, each run of two and three words, and each email/dotted token is hashed and compared.
"""
import hashlib
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HASHES = Path(__file__).resolve().parent / "forbidden_sha256.txt"
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".ico", ".woff", ".woff2", ".pyc"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "dist", ".claude", "_validation"}
FINE = re.compile(r"[a-z0-9]+")
COARSE = re.compile(r"[a-z0-9][a-z0-9@._+-]*[a-z0-9]")


def _forbidden():
    return {ln.strip() for ln in HASHES.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")}


def _files():
    """Tracked files, plus untracked files git would add (so it works before the first commit)."""
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT,
                             capture_output=True, check=True).stdout.decode("utf-8", "replace")
        return [ROOT / p for p in out.split("\0") if p and (ROOT / p).is_file()]
    except Exception:
        return [p for p in ROOT.rglob("*") if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS)]


def _text(p):
    if p.suffix.lower() in (".xlsx", ".docx", ".pptx"):
        with zipfile.ZipFile(p) as z:
            return " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    if p.suffix.lower() in BINARY:
        return None
    data = p.read_bytes()
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", "ignore")


def _tokens(text):
    s = text.lower()
    words = FINE.findall(s)
    yield from words
    for n in (2, 3):
        for i in range(len(words) - n + 1):
            yield " ".join(words[i:i + n])
    yield from COARSE.findall(s)


def _h(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def test_hash_file_holds_only_hashes():
    bad = [h for h in _forbidden() if not re.fullmatch(r"[0-9a-f]{64}", h)]
    assert not bad and len(_forbidden()) >= 8


def test_tokenizer_finds_words_pairs_and_emails():
    toks = set(_tokens("Hello Example-Imaging core, write to Someone@Example.EDU."))
    assert {"example", "imaging core", "example imaging core", "someone@example.edu"} <= toks


def test_no_forbidden_tokens_in_tracked_files():
    forbidden, hits = _forbidden(), []
    for p in _files():
        text = _text(p)
        if text is None:
            continue
        found = {t for t in set(_tokens(text)) if _h(t) in forbidden}
        found |= {t for t in _tokens(p.relative_to(ROOT).as_posix()) if _h(t) in forbidden}   # file names too
        if found:
            hits.append(f"{p.relative_to(ROOT).as_posix()}: {len(found)} forbidden token(s)")
    assert not hits, "Forbidden tokens (names of the real core or its people):\n" + "\n".join(hits)
