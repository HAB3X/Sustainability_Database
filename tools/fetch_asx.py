"""Download the latest ASX company list and each company's details.

Run:  python3 tools/fetch_asx.py            (list and details)
      python3 tools/fetch_asx.py --list     (list only)

Writes:
  data/listings/raw/asx.csv          the official ASX listed companies file
  data/listings/asx_details.json     description, website, address and index
                                     membership for each ASX code

Used by the monthly GitHub workflow (.github/workflows/refresh.yml).
Needs internet access; uses only the Python standard library.
"""
import csv, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST_URL = "https://www.asx.com.au/asx/research/ASXListedCompanies.csv"
ABOUT_URL = "https://asx.api.markitdigital.com/asx-research/1.0/companies/{code}/about"
HEADERS = {"User-Agent": "Mozilla/5.0 (Sustainability Database; +https://github.com/HAB3X/Sustainability_Database)"}
DETAILS = os.path.join(ROOT, "data", "listings", "asx_details.json")

STATES = {"NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as exc:  # network hiccup or 404
            if getattr(exc, "code", None) == 404 or i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def headquarters(address):
    """'Level 18, 171 Collins Street, MELBOURNE, VIC, AUSTRALIA, 3000' -> 'Melbourne, VIC'"""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    for i, p in enumerate(parts):
        if p.upper() in STATES and i > 0:
            return f"{parts[i - 1].title()}, {p.upper()}"
    countries = [p for p in parts if p.isalpha() and p.isupper() and len(p) > 3]
    if len(parts) >= 2:
        city = next((p for p in reversed(parts[:-1]) if not re.search(r"\d", p) and p.upper() != (countries[-1] if countries else "")), "")
        country = countries[-1].title() if countries else ""
        return ", ".join(x for x in (city.title(), country) if x)
    return ""


def fetch_list():
    data = get(LIST_URL).decode("utf-8-sig")
    rows = [r for r in csv.reader(data.splitlines()) if len(r) == 3 and r[1] != "ASX code"]
    if len(rows) < 1500:
        raise SystemExit(f"ASX list looks incomplete ({len(rows)} rows); not saving")
    with open(os.path.join(ROOT, "data", "listings", "raw", "asx.csv"), "w", encoding="utf-8") as fh:
        fh.write(data if data.endswith("\n") else data + "\n")
    print(f"ASX list: {len(rows)} rows")


def fetch_details():
    codes = [r["asx_code"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "listings", "companies.csv"), encoding="utf-8")) if r["asx_code"]]
    try:
        details = json.load(open(DETAILS, encoding="utf-8"))
    except (OSError, ValueError):
        details = {}
    ok = failed = 0
    for code in codes:
        try:
            d = json.loads(get(ABOUT_URL.format(code=code.lower())))["data"]
        except Exception:
            failed += 1
            continue
        addr = (d.get("addressContact") or {}).get("address", "")
        desc = re.sub(r"\s+", " ", d.get("description") or "").strip()
        details[code] = {
            "description": desc,
            "website": (d.get("websiteUrl") or "").strip(),
            "address": addr,
            "headquarters": headquarters(addr),
            "indices": sorted({i.get("displayName", "") for i in d.get("indices") or [] if i.get("displayName")}),
        }
        ok += 1
        time.sleep(0.25)
    with open(DETAILS, "w", encoding="utf-8") as fh:
        json.dump(dict(sorted(details.items())), fh, indent=1, ensure_ascii=False)
    print(f"Details: {ok} fetched, {failed} failed, {len(details)} stored")
    if ok < len(codes) * 0.5:
        raise SystemExit("Too many failures; check the ASX data feed")


if __name__ == "__main__":
    fetch_list()
    if "--list" not in sys.argv:
        os.system(f'"{sys.executable}" "{os.path.join(ROOT, "tools", "prepare_listings.py")}"')
        fetch_details()
