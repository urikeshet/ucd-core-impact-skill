#!/usr/bin/env python3
"""Add a forbidden token (a name, email, lab or core name that must never be committed) to
tests/forbidden_sha256.txt. Only the SHA-256 of the lower-cased token is stored.

    python tools/add_forbidden_token.py              # prompts without echoing
    python tools/add_forbidden_token.py --check "x"  # just print the hash

Tokens are one, two or three words ("lastname", "some core", "lab name here"), or a single
email-like token ("someone@example.edu"). Words are matched whole, case-insensitively.
"""
import getpass
import hashlib
import sys
from pathlib import Path

HASHES = Path(__file__).resolve().parent.parent / "tests" / "forbidden_sha256.txt"


def digest(token):
    return hashlib.sha256(" ".join(token.lower().split()).encode("utf-8")).hexdigest()


def main(argv):
    if argv[:1] == ["--check"]:
        print(digest(" ".join(argv[1:])))
        return 0
    token = " ".join(argv) or getpass.getpass("Token to forbid (not echoed): ")
    if not token.strip():
        return 1
    h = digest(token)
    have = HASHES.read_text(encoding="utf-8").split() if HASHES.exists() else []
    if h in have:
        print("Already listed.")
        return 0
    with open(HASHES, "a", encoding="utf-8", newline="\n") as f:
        f.write(h + "\n")
    print("Added", h[:12] + "...")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
