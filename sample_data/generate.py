#!/usr/bin/env python3
"""Write the fictional "Example Imaging Core" used for demos and tests.

    python sample_data/generate.py            # inputs -> sample_data/example_core/
                                              # synthetic grants output -> sample_data/example_core_outputs/
    python sample_data/generate.py --demo     # also copy the outputs into example_core/out/impact/
                                              # so 'python run.py report sample_data/example_core' works offline

Everything here is invented: people, labs, companies, grant numbers and papers. PMIDs start at
99000001 and DOIs use the 10.99999 prefix so they cannot be mistaken for real records.
Seeded, so every run writes the same files.
"""
import argparse
import csv
import json
import random
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

SEED = 20260701
CORE_NAME = "Example Imaging Core"
SHORT = "EIC"
WINDOW = (date(2023, 7, 1), date(2026, 6, 30))
NIH_FYS = [2024, 2025, 2026]
AS_OF = date(2026, 11, 15)
DIRECTOR = "Thornbury, Alma"
STAFF = ["Pell, Corwin", "Ridley, Juno"]
HOME = "University of California Davis"
HOME_AWARDEE = "UNIVERSITY OF CALIFORNIA AT DAVIS"

COLLEGES = {
    "College of Biological Sciences": ["Molecular and Cellular Biology", "Neurobiology, Physiology and Behavior"],
    "School of Medicine": ["Cell Biology and Human Anatomy", "Internal Medicine", "Ophthalmology"],
    "College of Engineering": ["Biomedical Engineering", "Chemical Engineering"],
    "College of Agricultural and Environmental Sciences": ["Plant Sciences", "Animal Science"],
    "School of Veterinary Medicine": ["Pathology, Microbiology and Immunology"],
}
UCD_PIS = ["Arkwright, Delphine", "Baskerville, Tomas", "Calloway, Imani", "Drummond, Priya", "Easterbrook, Felix",
           "Fairweather, Nadia", "Galbraith, Owen", "Hollingsworth, Mei", "Ingleby, Rafael", "Jessup, Kalani",
           "Kettering, Sofia", "Lindqvist, Arjun", "Merriweather, Chiara", "Northcott, Emeka", "Ostrander, Yuki",
           "Pemberton, Lucia", "Quenneville, Dario", "Rasmussen-Hale, Ines", "Stavros, Bettina",
           "Thistlewood, Kenji", "Underhill, Marisol", "Vanterpool, Hugo", "Whitcombe, Anika",
           "Yarborough, Teodor", "Zelenko, Farah", "Ashdown, Ravi"]
EXT_UC = {"Brightwater, Lena": "University of California San Francisco",
          "Copperfield, Mateo": "University of California Berkeley",
          "Dunmore, Signe": "University of California Merced"}
EXT_NP = {"Elsworth, Tariq": "Sierra Foothills Research Institute",
          "Foxhall, Greta": "Delta Valley Children's Research Center"}
EXT_FP = {"Coastal Biotech Inc": "Coastal Biotech Inc", "Larkspur, Noor": "Larchmont Therapeutics"}
ALIAS = {"EIC Internal Development": DIRECTOR}
CO_PIS = ["Halloran, Esme", "Ivers, Paolo", "Morrow, Isidro", "Nettleford, Saoirse", "Oakhurst, Bram",
          "Grimsby, Nikhil", "Kingsley-Odum, Viktor"]
MEMBER_LAST = ["Abara", "Brandvold", "Cisneros-Lau", "Delacroix", "Esterhuizen", "Fennimore", "Gulbransen", "Haddix",
               "Ilunga", "Jablonski", "Kowalczyk", "Lachance", "Mbeki-Rowe", "Nakashima", "Oyelaran", "Pradhan"]
MEMBER_FIRST = ["Ada", "Bo", "Cyrus", "Dita", "Ezra", "Fen", "Gil", "Hana", "Ilya", "Jude", "Kai", "Lior", "Mina",
                "Nils", "Oona", "Pax"]
SERVICES = [("Confocal imaging (hour)", "Light microscopy", 45), ("Light-sheet session (hour)", "Light microscopy", 70),
            ("Super-resolution session (hour)", "Super-resolution", 95), ("Image analysis consult (hour)", "Analysis", 60),
            ("Electron microscopy grid prep", "Electron microscopy", 120), ("Instrument training", "Training", 150)]
TIER = {"UC Davis": 1.0, "Ext-UC": 1.0, "Ext-NP": 1.45, "Ext-FP": 2.1}
ICS = [("NIGMS", "GM"), ("NCI", "CA"), ("NEI", "EY"), ("NINDS", "NS"), ("NIA", "AG"), ("NHLBI", "HL"),
       ("NIDDK", "DK"), ("NIAID", "AI"), ("NICHD", "HD"), ("NIEHS", "ES"), ("NIBIB", "EB"), ("NIMH", "MH"),
       ("NIDA", "DA"), ("NIAMS", "AR"), ("NIDCR", "DE")]
ACTIVITY = [("R01", 380_000), ("R01", 420_000), ("R21", 190_000), ("R35", 520_000), ("U01", 760_000),
            ("P01", 1_450_000), ("K99", 120_000), ("R03", 80_000), ("R01", 350_000)]
TECH = ["confocal microscopy", "light-sheet microscopy", "super-resolution imaging", "live-cell imaging",
        "cryo-electron microscopy", "expansion microscopy", "two-photon imaging", "high-content screening"]
SUBJECTS = ["zebrafish heart regeneration", "retinal ganglion cell survival", "tumor spheroid invasion",
            "mitochondrial dynamics in neurons", "root hair development", "intestinal organoids",
            "synaptic vesicle recycling", "bacterial biofilm architecture", "adipocyte lipid droplets",
            "cilia length control", "mouse lymph node remodeling", "chondrocyte mechanics"]
JOURNALS = ["Journal of Example Cell Biology", "Example Imaging Letters", "Annals of Fictional Physiology",
            "Example Developmental Reports", "Proceedings of the Example Society"]


def uc_fy(d):
    return d.year + (1 if d.month >= 7 else 0)


def nih_fy(d):
    return d.year + (1 if d.month >= 10 else 0)


def _fy_text(fys):
    ys = sorted(fys)
    if not ys:
        return ""
    return str(ys[0]) if len(ys) == 1 else f"{ys[0]}-{ys[-1]}" if ys[-1] - ys[0] == len(ys) - 1 else "; ".join(map(str, ys))


def _rand_date(rng, a, b):
    return a + timedelta(days=rng.randrange((b - a).days + 1))


def _write_csv(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def _groups():
    g = [(p, "UC Davis", HOME) for p in [DIRECTOR] + UCD_PIS]
    g += [(p, "Ext-UC", i) for p, i in EXT_UC.items()]
    g += [(p, "Ext-NP", i) for p, i in EXT_NP.items()]
    g += [(p, "Ext-FP", i) for p, i in EXT_FP.items()]
    return g


# --------------------------------------------------------------------------- inputs
def make_inputs(rng):
    groups = _groups()
    college = {}
    cols = list(COLLEGES)
    for i, p in enumerate([DIRECTOR] + UCD_PIS):
        c = cols[i % len(cols)]
        college[p] = (c, COLLEGES[c][i % len(COLLEGES[c])])
    orders, n = [], 0
    for gi, (pi, aff, _inst) in enumerate(groups + [("EIC Internal Development", "UC Davis", HOME)]):
        k = rng.randint(2, 32) if pi not in ("Dunmore, Signe",) else 1
        members = [f"{rng.choice(MEMBER_LAST)} {rng.choice(MEMBER_FIRST)}" for _ in range(rng.randint(1, 3))]
        for _ in range(k):
            n += 1
            svc, sgroup, base = rng.choice(SERVICES)
            ordered = _rand_date(rng, date(2022, 7, 1), date(2026, 10, 31))
            accepted = ordered + timedelta(days=rng.randint(0, 3))
            completed = accepted + timedelta(days=rng.randint(0, 20))
            unit = round(base * TIER[aff], 2)
            qty = rng.choice([1, 1, 2, 3, 4, 6])
            orders.append(dict(
                order=f"EIC-{100000 + n}", user=rng.choice(members), group=pi,
                fin_account=f"ACCT-{1000 + gi:04d}" if aff == "UC Davis" else "", service=svc,
                service_group=sgroup, unit_price=f"{unit:.2f}", qty=qty, price=f"{unit * qty:.2f}",
                invoiced=(completed + timedelta(days=30)).isoformat(), ordered=ordered.isoformat(),
                accepted=accepted.isoformat(), completed=completed.isoformat(),
                assigned_to=rng.choice(STAFF), fy=uc_fy(completed),
                is_revenue="False" if sgroup == "Training" and rng.random() < 0.5 else "True", affiliation=aff))
    orders.sort(key=lambda r: r["order"])
    affiliations = []
    for pi, aff, inst in groups:
        c, d = college.get(pi, ("", ""))
        affiliations.append(dict(group=pi, affiliation=aff, college=c, department=d,
                                 confidence="high" if aff == "UC Davis" else "medium",
                                 reason="PPMS department field" if aff == "UC Davis" else "PPMS affiliation",
                                 confirmed="Y"))
    institutions = [dict(group=pi, institution=inst, source="PPMS usage report" if aff != "UC Davis" else "affiliation",
                         confirmed="" if pi == "Foxhall, Greta" else "Y")
                    for pi, aff, inst in groups if pi != "Coastal Biotech Inc"]
    return orders, affiliations, institutions, college


PROSPECT_SERVICES = [   # impact-config prospects.services (what the fit reviewer judges against)
    "Confocal microscopy: fixed and live cells and tissue sections, multi-channel fluorescence",
    "Light-sheet imaging: cleared organs and whole small organisms (zebrafish, organoids), live or fixed",
    "Super-resolution microscopy: STED and SIM of fixed cells, nanoscale protein localization",
    "Two-photon imaging: deep-tissue and intravital imaging in live animals",
    "Image analysis: segmentation, tracking and quantification of imaging data",
]


def make_papers(rng, orders):
    n_orders = {}
    for o in orders:
        n_orders[o["group"]] = n_orders.get(o["group"], 0) + 1
    labs = [p for p in UCD_PIS[:18]] + list(EXT_UC)[:2]
    sheets = {"Names the core": [], "Core not named": [], "Can't check": []}
    plan = ["Names the core"] * 12 + ["Core not named"] * 9 + ["Can't check"] * 4
    for i, status in enumerate(plan):
        lab = labs[(i * 7) % len(labs)]
        last, first = [x.strip() for x in lab.split(",")]
        pub = _rand_date(rng, date(2023, 9, 1), date(2026, 9, 30))
        pmid = 99000001 + i
        sheets[status].append({
            "Lab (PPMS group)": lab, "Matched author": f"{last} {first[0]}", "Published": pub.isoformat(),
            "Title": f"{rng.choice(TECH).capitalize()} reveals {rng.choice(SUBJECTS)}",
            "Journal": rng.choice(JOURNALS), "PMID": str(pmid),
            "PMCID": f"PMC{pmid}" if status != "Can't check" else "",
            "Link": f"https://doi.org/10.99999/example.{pub.year}.{i + 1:03d}", "Status": status,
            "Lab's orders": n_orders.get(lab, 0)})
    return sheets


def write_inputs(dest, rng=None):
    """Write the core folder the skill reads. Returns the papers dict (needed for the outputs)."""
    import yaml
    from core_impact import config

    rng = rng or random.Random(SEED)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    orders, affiliations, institutions, _ = make_inputs(rng)
    fin = {"core_name": CORE_NAME, "short_name": SHORT,
           "publications": {"core_names": [CORE_NAME, f"{SHORT} imaging core", "Example Imaging Facility"],
                            "core_staff": [DIRECTOR] + STAFF,
                            "technique_terms": ["confocal", "light-sheet", "super-resolution", "two-photon",
                                                "cryo-EM", "live-cell imaging"],
                            "since": "2023-07-01"}}
    (dest / config.FINANCIALS_CONFIG).write_text(
        "# Fictional core for demos and tests (ucd-core-financials layout).\n"
        + yaml.safe_dump(fin, sort_keys=False), encoding="utf-8")
    text = config.TEMPLATE.format(
        core_name=CORE_NAME, short_name=SHORT,
        core_staff=yaml.safe_dump([DIRECTOR] + STAFF, default_flow_style=True).strip(),
        search_terms=yaml.safe_dump({"confocal": 2, "light-sheet": 3, "super-resolution": 3, "two-photon": 2,
                                     "cryo-EM": 1, "live-cell imaging": 2}, default_flow_style=True).strip())
    text = text.replace("  start:\n  end:\n", f"  start: {WINDOW[0]}\n  end: {WINDOW[1]}\n")
    text = text.replace("exclude_pis: []", f'exclude_pis: ["{DIRECTOR}"]')
    text = text.replace("aliases: {}", 'aliases: {"EIC Internal Development": "' + DIRECTOR + '"}')
    text = text.replace("own_grants: []", "own_grants: [S10OD990001]")
    text = text.replace("  services: []\n", "  services:\n" + "".join(f'  - "{x}"\n' for x in PROSPECT_SERVICES))
    (dest / config.CONFIG_NAME).write_text(text, encoding="utf-8")
    _write_csv(dest / "affiliations.csv", affiliations,
               ["group", "affiliation", "college", "department", "confidence", "reason", "confirmed"])
    _write_csv(dest / "institutions.csv", institutions, ["group", "institution", "source", "confirmed"])
    _write_csv(dest / "out/internal/data/orders.csv", orders,
               ["order", "user", "group", "fin_account", "service", "service_group", "unit_price", "qty", "price",
                "invoiced", "ordered", "accepted", "completed", "assigned_to", "fy", "is_revenue", "affiliation"])
    sheets = make_papers(rng, orders)
    _write_xlsx(dest / "out/internal/publications.xlsx", sheets)
    return orders, affiliations, sheets


def _write_xlsx(path, sheets):
    from openpyxl import Workbook
    cols = ["Lab (PPMS group)", "Matched author", "Published", "Title", "Journal", "PMID", "PMCID", "Link",
            "Status", "Lab's orders"]
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(cols)
        for r in rows:
            ws.append([r[c] for c in cols])
    wb.properties.created = wb.properties.modified = datetime(2026, 7, 1)   # stable metadata
    wb.save(path)


# --------------------------------------------------------------------------- synthetic grants output
def write_outputs(dest, rng=None, orders=None, affiliations=None, sheets=None):
    """Write a synthetic out/impact/ (summary.json + internal/*.csv) shaped like the grants run."""
    if orders is None:
        rng = random.Random(SEED)
        orders, affiliations, _, _ = make_inputs(rng)
        sheets = make_papers(rng, orders)
    rng = random.Random(SEED + 1)
    dest = Path(dest)
    internal = dest / "internal"
    internal.mkdir(parents=True, exist_ok=True)
    aff = {a["group"]: a for a in affiliations}
    inst = dict([(p, HOME) for p in [DIRECTOR] + UCD_PIS] + list(EXT_UC.items()) + list(EXT_NP.items()) + list(EXT_FP.items()))

    # usage in the window (aliases applied, revenue only)
    in_w = [o for o in orders if o["is_revenue"] == "True"
            and WINDOW[0] <= date.fromisoformat(o["completed"]) <= WINDOW[1]]
    pi_of = lambda o: ALIAS.get(o["group"], o["group"])
    usage = {"billings": 0.0, "unique_pis": 0, "orders": 0, "by_fiscal_year": {}, "by_affiliation": {},
             "by_college": {}}
    pis = set()
    per_pi, use_dates = {}, {}
    for o in in_w:
        p, amt = pi_of(o), float(o["price"])
        pis.add(p)
        usage["billings"] += amt
        usage["orders"] += 1
        per_pi.setdefault(p, {"orders": 0, "billings": 0.0, "first": o["completed"], "last": o["completed"]})
        per_pi[p]["orders"] += 1
        per_pi[p]["billings"] += amt
        per_pi[p]["first"] = min(per_pi[p]["first"], o["completed"])
        per_pi[p]["last"] = max(per_pi[p]["last"], o["completed"])
        use_dates.setdefault(p, []).append(date.fromisoformat(o["completed"]))
        for key, name in (("by_fiscal_year", str(o["fy"])), ("by_affiliation", o["affiliation"]),
                          ("by_college", aff.get(p, {}).get("college", ""))):
            if not name:
                continue
            b = usage[key].setdefault(name, {"billings": 0.0, "pis": set(), "orders": 0})
            b["billings"] += amt
            b["pis"].add(p)
            b["orders"] += 1
    usage["unique_pis"] = len(pis)
    usage["billings"] = round(usage["billings"], 2)
    for key in ("by_fiscal_year", "by_affiliation", "by_college"):
        for name, b in usage[key].items():
            b["billings"], b["pis"] = round(b["billings"], 2), len(b["pis"])
            if key == "by_college":
                b.pop("orders")

    # grants held by users
    users = [p for p in pis if p != DIRECTOR and p in inst and "," in p]
    ucd = sorted(p for p in users if p in UCD_PIS)
    holders = ucd[::2][:16] + [p for p in EXT_UC if p in users][:2]
    grants, serial = [], 990100
    for p in holders:
        for _ in range(rng.choice([1, 1, 1, 2, 2, 3])):
            serial += 7
            act, base = rng.choice(ACTIVITY)
            ic, pre = ICS[min(int(rng.expovariate(0.28)), len(ICS) - 1)]
            start = date(rng.randint(2019, 2025), rng.choice([4, 7, 9, 12]), 1)
            end = date(start.year + (2 if act in ("R21", "R03", "K99") else 5), start.month, 1) - timedelta(days=1)
            amt = int(round(base * rng.uniform(0.8, 1.25), -3))
            grants.append(dict(grant=f"{act}{pre}{serial}", activity=act, ic=ic, start=start, end=end, annual=amt,
                               pis=[p], title=f"{rng.choice(TECH).capitalize()} of {rng.choice(SUBJECTS)}"))
    grants[3]["pis"].append(holders[5])                         # one grant held by two core users
    grants[6]["pis"].append(rng.choice(CO_PIS))                 # a co-PI who never used the core
    core_pmids = [r["PMID"] for r in sheets["Names the core"]]
    linked_ix = set(rng.sample(range(len(grants)), 8))
    extra = []                                                   # paper-linked grants held by non-users
    for i in range(4):
        serial += 11
        act, base = rng.choice(ACTIVITY)
        ic, pre = ICS[i * 3 % len(ICS)]
        start = date(2020 + i, 9, 1)
        extra.append(dict(grant=f"{act}{pre}{serial}", activity=act, ic=ic, start=start,
                          end=date(start.year + 5, 8, 31), annual=int(round(base * rng.uniform(0.9, 1.2), -3)),
                          pis=[CO_PIS[i]], title=f"{rng.choice(TECH).capitalize()} of {rng.choice(SUBJECTS)}",
                          awardee="UNIVERSITY OF CALIFORNIA SAN FRANCISCO" if i % 2 else HOME_AWARDEE))

    def fy_amounts(g, fys=NIH_FYS):
        out = {}
        for fy in sorted(fys):
            fy_start, fy_end = date(fy - 1, 10, 1), date(fy, 9, 30)
            if g["start"] <= fy_end and g["end"] >= fy_start:
                out[fy] = g["annual"]
        return out

    def budget_amounts(g, dates):
        """ordered_years: the award of each budget year (start-date anniversaries) containing an order date,
        listed under the NIH fiscal year in which that budget year starts."""
        out = {}
        for y in range(g["start"].year, g["end"].year + 1):
            b0 = date(y, g["start"].month, 1)
            b1 = date(y + 1, g["start"].month, 1) - timedelta(days=1)
            if b0 > g["end"]:
                break
            if any(b0 <= d <= b1 for d in dates):
                out[nih_fy(b0)] = out.get(nih_fy(b0), 0) + g["annual"]
        return out

    def awardee(p):
        i = inst.get(p, HOME)
        return HOME_AWARDEE if i == HOME else i.upper()

    # the fixed rule: a grant counts only if it was active on a date its holder ordered in the window
    for i, g in enumerate(grants):
        g["linked"] = i in linked_ix
        g["pmids"] = rng.sample(core_pmids, rng.randint(1, 3)) if g["linked"] else []
        g["used"] = {p: [d for d in use_dates.get(p, []) if g["start"] <= d <= g["end"]] for p in g["pis"] if p in users}
        g["used"] = {p: ds for p, ds in g["used"].items() if ds}
        g["held"] = bool(g["used"])
    held_rows, by = [], {k: {} for k in ("ic", "act", "fy", "college", "aff")}
    for g in [g for g in grants if g["held"]]:
        dates = sorted(d for ds in g["used"].values() for d in ds)
        fa = budget_amounts(g, dates)                            # DOLLAR_RULE ordered_years
        dollars = sum(fa.values())
        users_on = [p for p in g["pis"] if p in g["used"]]
        lead = users_on[0]
        college = aff.get(lead, {}).get("college", "") if aff.get(lead, {}).get("affiliation") == "UC Davis" else ""
        latest = fy_amounts(g, range(g["start"].year, g["end"].year + 2))
        held_rows.append(dict(
            grant=g["grant"], activity=g["activity"], ic=g["ic"], awardee=awardee(lead), start=g["start"],
            end=g["end"], title=g["title"], all_pis="; ".join(g["pis"]), core_users="; ".join(users_on),
            affiliation=aff.get(lead, {}).get("affiliation", ""), college=college,
            first_use_in_grant=dates[0], last_use_in_grant=dates[-1], fiscal_years_counted=_fy_text(fa),
            dollars_counted=dollars, latest_year_award=latest[max(latest)] if latest else 0,
            active_at_window_end=g["end"] >= WINDOW[1], active_today=g["end"] >= AS_OF, paper_linked=g["linked"]))
        for key, name in (("ic", g["ic"]), ("act", g["activity"]), ("college", college),
                          ("aff", aff.get(lead, {}).get("affiliation", ""))):
            if name:
                b = by[key].setdefault(name, {"grants": 0, "dollars": 0})
                b["grants"] += 1
                b["dollars"] += dollars
        for fy, v in fa.items():
            by["fy"][str(fy)] = by["fy"].get(str(fy), 0) + v
    by["fy"] = dict(sorted(by["fy"].items()))
    _write_csv(internal / "nih_grants.csv", held_rows,
               ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "core_users", "affiliation",
                "college", "first_use_in_grant", "last_use_in_grant", "fiscal_years_counted", "dollars_counted",
                "latest_year_award", "active_at_window_end", "active_today", "paper_linked"])

    linked_rows, lby = [], {"ic": {}, "act": {}}
    for g in [g for g in grants if g["linked"]] + extra:
        fa = fy_amounts(g)                                        # paper-linked: always window_years
        pm = g.get("pmids") or rng.sample(core_pmids, rng.randint(1, 2))
        dollars = sum(fa.values())
        held = bool(g.get("held"))
        linked_rows.append(dict(
            grant=g["grant"], activity=g["activity"], ic=g["ic"], awardee=g.get("awardee") or awardee(g["pis"][0]),
            start=g["start"], end=g["end"], title=g["title"], all_pis="; ".join(g["pis"]), n_papers=len(pm),
            pmids=";".join(pm), fiscal_years_counted=_fy_text(fa), dollars_counted=dollars,
            latest_year_award=fa.get(max(fa)) if fa else 0, active_at_window_end=g["end"] >= WINDOW[1],
            held_by_core_user=held))
        for key, name in (("ic", g["ic"]), ("act", g["activity"])):
            b = lby[key].setdefault(name, {"grants": 0, "dollars": 0})
            b["grants"] += 1
            b["dollars"] += dollars
    _write_csv(internal / "nih_paper_linked_grants.csv", linked_rows,
               ["grant", "activity", "ic", "awardee", "start", "end", "title", "all_pis", "n_papers", "pmids",
                "fiscal_years_counted", "dollars_counted", "latest_year_award", "active_at_window_end",
                "held_by_core_user"])

    n_grants = {}
    for r in held_rows:
        for p in r["core_users"].split("; "):
            n_grants[p] = n_grants.get(p, 0) + 1
    cu = []
    for p in sorted(per_pi, key=lambda q: -per_pi[q]["billings"]):
        a = aff.get(p, {})
        cu.append(dict(pi=p, affiliation=a.get("affiliation", "UC Davis"), college=a.get("college", ""),
                       department=a.get("department", ""), institution=inst.get(p, ""),
                       institution_confirmed=p in inst and p != "Foxhall, Greta",
                       first_use=per_pi[p]["first"], last_use=per_pi[p]["last"], orders=per_pi[p]["orders"],
                       billings=round(per_pi[p]["billings"], 2), excluded=p == DIRECTOR,
                       nih_grants=n_grants.get(p, 0)))
    _write_csv(internal / "core_users.csv", cu, list(cu[0]))

    mismatch = [dict(pi="Copperfield, Mateo", grant=f"R01GM{serial + 3}", awardee="UNIVERSITY OF CALIFORNIA DAVIS",
                     expected_institution=EXT_UC["Copperfield, Mateo"],
                     reason="name matches but the award is at another institution; confirm before counting")]
    _write_csv(internal / "nih_review_institution_mismatch.csv", mismatch, list(mismatch[0]))
    nsf = [dict(award=f"{2290000 + i * 37}", pi=p, institution=HOME, title=f"Collaborative research: {s}",
                start=f"{2022 + i}-08-01", end=f"{2025 + i}-07-31", obligated=o, core_user=True)
           for i, (p, s, o) in enumerate([(holders[1], SUBJECTS[4], 498_000), (holders[4], SUBJECTS[7], 612_500),
                                          (holders[8], SUBJECTS[10], 350_000)])]
    _write_csv(internal / "nsf_awards.csv", nsf, list(nsf[0]))

    total = sum(r["dollars_counted"] for r in held_rows)
    top10 = sum(sorted((r["dollars_counted"] for r in held_rows), reverse=True)[:10])
    summary = {
        "core_name": CORE_NAME,
        "window": {"start": WINDOW[0].isoformat(), "end": WINDOW[1].isoformat(), "nih_fiscal_years": NIH_FYS},
        "dollar_rule": "ordered_years",
        "dollar_rule_text": "Dollars are the NIH awards for the grant's budget year(s) in which a holder of the grant "
                            "ordered from the core. An order after the last budget year (a no-cost extension) adds "
                            "no dollars.",
        "grant_rule": "A grant counts only if it was active on a date its holder ordered from the core inside the "
                      "window.",
        "usage_source": "ucd-core-financials orders.csv",
        "usage": usage,
        "nih_held": {
            "grants": len(held_rows),
            "grants_with_dollars_counted": sum(1 for r in held_rows if r["dollars_counted"] > 0),
            "core_users_with_grants": len(n_grants), "dollar_rule": "ordered_years",
            "dollars_counted": total,
            "latest_year_award_sum": sum(r["latest_year_award"] for r in held_rows),
            "active_at_window_end": {"grants": sum(r["active_at_window_end"] for r in held_rows),
                                     "dollars_counted": sum(r["dollars_counted"] for r in held_rows
                                                            if r["active_at_window_end"])},
            "by_institute": by["ic"], "by_activity_code": by["act"], "by_fiscal_year": by["fy"],
            "by_college": by["college"], "by_affiliation": by["aff"],
            "top10_share_of_dollars": round(top10 / total, 3) if total else 0,
            "multi_user_grants": sum(1 for r in held_rows if "; " in r["core_users"]),
            "not_active_when_used": sum(1 for g in grants if not g["held"]),
            "grants_in_no_cost_extension_when_used": sum(1 for r in held_rows if r["dollars_counted"] == 0),
            "records_matched_by_fiscal_year_fallback": 0,
            "institution_mismatches_to_review": len(mismatch),
            "users_without_confirmed_institution": 2},
        "nih_paper_linked": {
            "papers_checked": len(sheets["Names the core"]),
            "papers_with_grants": len({p for r in linked_rows for p in r["pmids"].split(";")}),
            "grants": len(linked_rows), "dollars_counted": sum(r["dollars_counted"] for r in linked_rows),
            "dollar_rule": "window_years",
            "dollar_rule_text": "Paper-linked grants have no order dates, so their dollars are always the NIH award "
                                "records in the NIH fiscal years matching the window.",
            "by_institute": lby["ic"], "by_activity_code": lby["act"],
            "also_held_by_users": sum(1 for r in linked_rows if r["held_by_core_user"])},
        "current": {"as_of": AS_OF.isoformat(), "grants": sum(r["active_today"] for r in held_rows),
                    "latest_year_award_sum": sum(r["latest_year_award"] for r in held_rows if r["active_today"])},
        "nsf": {"awards": len(nsf), "core_users": len({r["pi"] for r in nsf}),
                "obligated_total": sum(r["obligated"] for r in nsf), "not_active_when_used": 0,
                "dollar_rule": "whole_award",
                "dollar_rule_text": "NSF dollars are the whole award obligated to date: NSF gives one total per "
                                    "award, not per year."},
        "skipped_not_a_person": ["Coastal Biotech Inc"],
        "lookup_failed": [],
        "notes": ["Synthetic output for the fictional Example Imaging Core. Every name and number is invented."],
    }
    (dest / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--demo", action="store_true", help="also copy outputs into example_core/out/impact/")
    a = ap.parse_args(argv)
    rng = random.Random(SEED)
    core, outs = HERE / "example_core", HERE / "example_core_outputs"
    orders, affiliations, sheets = write_inputs(core, rng)
    write_outputs(outs, orders=orders, affiliations=affiliations, sheets=sheets)
    print(f"Wrote {core} and {outs}")
    if a.demo:
        tgt = core / "out" / "impact"
        tgt.mkdir(parents=True, exist_ok=True)
        shutil.copytree(outs, tgt, dirs_exist_ok=True)
        print(f"Copied outputs to {tgt}; now run: python run.py report {core}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
