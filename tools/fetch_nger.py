"""Download the Clean Energy Regulator's corporate emissions table (NGER) and match it to listed companies.

Every Australian corporate group over the reporting threshold must report its scope 1 and scope 2
emissions under the National Greenhouse and Energy Reporting (NGER) Scheme. The regulator publishes
the totals each February. This script reads that table and writes data/listings/nger.json, which
build.py uses to show official emissions on company pages.

Usage:
  python3 tools/fetch_nger.py            # download and match
  python3 tools/fetch_nger.py --file x.csv   # use a CSV you downloaded yourself

Matching is by company name. Names that do not match on their own can be pinned in
data/listings/nger_matches.json as {"CER ORGANISATION NAME": "our-company-slug"}.
Use null as the slug to mark a CER name as "not a listed company" so it stops showing in the report.
"""
import csv
import io
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTINGS = os.path.join(ROOT, "data", "listings")

# Newest first. Add the next year's link here each February when the regulator publishes it.
YEARS = [
    {"year": "2024–25", "published": "27 February 2026",
     "csv": "https://cer.gov.au/document/greenhouse-and-energy-information-registered-corporation-2024-25-0",
     "page": "https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers/corporate-emissions-and-energy-data-2024-25"},
]

DROP = r"\b(LIMITED|LTD|PTY|PLC|INC|CORPORATION|CORP|COMPANY|CO|NL|N\.L\.|GROUP|HOLDINGS|HOLDING|THE|AND|AUSTRALIA|AUSTRALIAN)\b"


def norm(name):
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(DROP, " ", s)
    return re.sub(r"\s+", " ", s).strip()


def number(v):
    v = (v or "").replace(",", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return None


def read_rows(text):
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if "Organisation name" in l or "Organisation Name" in l), None)
    if start is None:
        raise SystemExit("Could not find the header row in the CER file")
    rows = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        name = r.get("Organisation name") or r.get("Organisation Name")
        if not name:
            continue
        get = lambda *keys: next((r[k] for k in r if any(x.lower() in k.lower() for x in keys)), "")
        rows.append({
            "name": name,
            "abn": get("Identifying details", "ABN"),
            "scope1": number(get("scope 1")),
            "scope2": number(get("scope 2")),
            "energy_gj": number(get("Net energy")),
        })
    return rows


def main():
    src = YEARS[0]
    if "--file" in sys.argv:
        text = open(sys.argv[sys.argv.index("--file") + 1], encoding="utf-8-sig").read()
    else:
        req = urllib.request.Request(src["csv"], headers={"User-Agent": "Mozilla/5.0 (Sustainability Database)"})
        text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8-sig", "replace")
    rows = read_rows(text)
    if len(rows) < 100:
        raise SystemExit(f"Only {len(rows)} rows read; the file format may have changed")

    companies = list(csv.DictReader(open(os.path.join(LISTINGS, "companies.csv"), encoding="utf-8")))
    by_norm = {}
    for c in companies:
        by_norm.setdefault(norm(c["name"]), c["slug"])
    pins_path = os.path.join(LISTINGS, "nger_matches.json")
    pins = json.load(open(pins_path, encoding="utf-8")) if os.path.exists(pins_path) else {}

    ranked = sorted(rows, key=lambda r: -((r["scope1"] or 0) + (r["scope2"] or 0)))
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    matched, unmatched = {}, []
    for r in ranked:
        slug = pins[r["name"]] if r["name"] in pins else by_norm.get(norm(r["name"]))
        if slug and slug not in matched:
            matched[slug] = r
        elif slug is None and r["name"] not in pins:
            unmatched.append(r)

    out = {"year": src["year"], "published": src["published"], "page": src["page"], "csv": src["csv"],
           "reporters": len(rows),
           "total_scope1": sum(r["scope1"] or 0 for r in rows),
           "companies": matched}
    json.dump(out, open(os.path.join(LISTINGS, "nger.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    with open(os.path.join(ROOT, "reports", "nger-matches.md"), "w", encoding="utf-8") as f:
        f.write(f"# Government emissions data ({src['year']})\n\n")
        f.write(f"Read {len(rows)} reporting companies and matched {len(matched)} to listed companies.\n\n")
        f.write("## Biggest reporters not matched to a listed company\n\n")
        f.write("Many are private or government owned. If one is a listed company (or a subsidiary that should count for one), "
                "add it to `data/listings/nger_matches.json`.\n\n")
        for r in unmatched[:80]:
            total = (r["scope1"] or 0) + (r["scope2"] or 0)
            f.write(f"- {r['name']} ({total:,} t)\n")
    print(f"NGER {src['year']}: {len(rows)} reporters, {len(matched)} matched to listed companies")


if __name__ == "__main__":
    main()
