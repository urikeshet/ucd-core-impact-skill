"""python run.py <command> <core-folder> [options]"""
import argparse
import json

from . import __version__, config
from .reporter import Client

ONLINE = {"institutions", "grants", "prospects", "emails"}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run.py", description=f"ucd-core-impact {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, help):
        p = sub.add_parser(name, help=help)
        p.add_argument("folder", help="the core's folder (the one ucd-core-financials uses)")
        p.add_argument("--start", help="window start, e.g. 2023-07-01 (default: config, else last 3 UC fiscal years)")
        p.add_argument("--end", help="window end, e.g. 2026-06-30")
        p.add_argument("--years", type=int, help="instead of --start/--end: the last N complete UC fiscal years")
        p.add_argument("--refresh", action="store_true", help="ignore this month's cached lookups")
        return p

    cmd("init", "write impact-config.yaml (never overwrites)")
    cmd("institutions", "propose each PI's institution in institutions.csv for the user to confirm")
    g = cmd("grants", "NIH (and NSF) grants held by core users, and grants linked to core papers")
    g.add_argument("--nsf", action="store_true")
    g.add_argument("--current", action="store_true", help="also report grants active today")
    g.add_argument("--limit", type=int, help="only the first N PIs (quick test)")
    g.add_argument("--dollars", choices=list(config.DOLLAR_RULES),
                   help="which NIH dollars to count (overrides grant_dollars in impact-config.yaml)")
    cmd("report", "figures, editable PowerPoint charts and impact.xlsx from the last 'grants' run (offline)")
    p = cmd("prospects", "NIH-funded PIs who are not yet users, ranked against the core's papers")
    p.add_argument("--scope", choices=["campus", "uc", "region", "us"])
    p.add_argument("--limit", type=int, help="cap RePORTER records per search (quick test)")
    p.add_argument("--suggest-terms", action="store_true",
                   help="print search terms suggested from the core's papers (writes nothing)")
    e = cmd("emails", "look up contact emails for the prospect list (Europe PMC)")
    e.add_argument("--limit", type=int)
    e.add_argument("--keep-only", action="store_true",
                   help="look up only prospects the fit review kept (much faster)")
    mm = cmd("mailmerge", "draft one message per prospect; nothing is sent")
    mm.add_argument("--all", action="store_true", help="also draft for prospects the fit review deprioritized")

    a = ap.parse_args(argv)
    if a.cmd == "init":
        path, created = config.write_init(a.folder)
        print(("Wrote " if created else "Kept existing ") + str(path))
        return 0
    cfg = config.load(a.folder, a.start, a.end, a.years, dollars=getattr(a, "dollars", None))
    client = Client(cfg.sub("cache"), refresh=a.refresh) if a.cmd in ONLINE else None
    if a.cmd == "institutions":
        from . import institutions
        res = institutions.run(cfg, client)
    elif a.cmd == "grants":
        from . import grants
        res = grants.run(cfg, client, nsf=a.nsf, current=a.current, limit=a.limit)
    elif a.cmd == "report":
        from . import figures, slides, workbook
        res = {"figures": figures.run(cfg), "workbook": workbook.run(cfg)}
        res["slides"] = slides.build(cfg)
    elif a.cmd == "prospects":
        from . import prospects
        res = (prospects.print_suggested_terms(cfg, client) if a.suggest_terms
               else prospects.run(cfg, client, scope=a.scope, limit=a.limit))
    elif a.cmd == "emails":
        from . import emails
        res = emails.run(cfg, client, limit=a.limit, keep_only=a.keep_only)
    elif a.cmd == "mailmerge":
        from . import mailmerge
        res = mailmerge.run(cfg, include_deprioritized=a.all)
    print(json.dumps(res, indent=1, default=str))
    return 0
