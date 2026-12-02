"""Shared HTTP client: NIH RePORTER (POST, paged, 1 request/second) and plain GET JSON
(Europe PMC, NSF), with an on-disk cache that lasts the calendar month.

What leaves the machine: only what the caller puts in the request (PI names, PMIDs, search terms).
The User-Agent is generic and carries no email address."""
import gzip
import hashlib
import json
import time
from datetime import date
from pathlib import Path

import requests

PROJECTS = "https://api.reporter.nih.gov/v2/projects/search"
PUBLICATIONS = "https://api.reporter.nih.gov/v2/publications/search"
UA = {"User-Agent": "ucd-core-impact"}
PROJECT_FIELDS = ["ApplId", "ProjectNum", "CoreProjectNum", "ActivityCode", "AwardAmount", "FiscalYear",
                  "ProjectStartDate", "ProjectEndDate", "Organization", "PrincipalInvestigators",
                  "ProjectTitle", "AgencyIcAdmin", "BudgetStart", "BudgetEnd"]


class Client:
    def __init__(self, cache_dir, refresh=False, pause=1.0, session=None):
        self.dir = Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.refresh, self.pause = refresh, pause
        self.http = session or requests.Session()
        self._last = 0.0

    # -- cache ---------------------------------------------------------------
    def _path(self, kind, key):
        h = hashlib.sha1(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()[:20]
        return self.dir / f"{kind}_{date.today():%Y%m}_{h}.json.gz"

    def _cached(self, kind, key, fetch):
        p = self._path(kind, key)
        if p.exists() and not self.refresh:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                return json.load(f)
        val = fetch()
        if val is not None:
            with gzip.open(p, "wt", encoding="utf-8") as f:
                json.dump(val, f)
        return val

    def _wait(self):
        dt = time.time() - self._last
        if dt < self.pause:
            time.sleep(self.pause - dt)
        self._last = time.time()

    # -- NIH RePORTER -------------------------------------------------------
    def _post_paged(self, url, criteria, include_fields, limit, max_records):
        out, off = [], 0
        while True:
            payload = {"criteria": criteria, "offset": off, "limit": limit}
            if include_fields:
                payload["include_fields"] = include_fields
            res = None
            for attempt in range(4):
                try:
                    self._wait()
                    r = self.http.post(url, json=payload, headers=UA, timeout=90)
                    r.raise_for_status()
                    res = r.json().get("results", [])
                    break
                except Exception:
                    time.sleep(3 * (attempt + 1))
            if res is None:
                return None            # caller records a failed lookup; never guess
            out += res
            off += limit
            if len(res) < limit or off >= max_records:
                return out

    def projects(self, criteria, include_fields=PROJECT_FIELDS, max_records=14500):
        """All project records matching RePORTER criteria, or None if the lookup failed.
        RePORTER refuses offsets past 14,999: split larger searches (by state, fiscal year).
        A small max_records (quick tests) also shrinks the page, and is part of the cache key so a
        capped result is never reused for a full search."""
        key = [criteria, include_fields] + ([max_records] if max_records != 14500 else [])
        return self._cached("proj", key,
                            lambda: self._post_paged(PROJECTS, criteria, include_fields,
                                                     max(1, min(500, max_records)), max_records))

    def publications(self, criteria, max_records=9500):
        """RePORTER publication links: [{'coreproject','pmid','applid'}], or None on failure."""
        return self._cached("pub", criteria,
                            lambda: self._post_paged(PUBLICATIONS, criteria, None, 500, max_records))

    # -- plain GET (Europe PMC, NSF) ------------------------------------------
    def get_json(self, url, params, pause=0.4):
        def fetch():
            for attempt in range(4):
                try:
                    time.sleep(pause)
                    r = self.http.get(url, params=params, headers=UA, timeout=90)
                    r.raise_for_status()
                    return r.json()
                except Exception:
                    time.sleep(3 * (attempt + 1))
            return None
        return self._cached("get", [url, params], fetch)
