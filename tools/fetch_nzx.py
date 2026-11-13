#!/usr/bin/env python3
"""Fetch the website and contact address for each NZX-listed company.

Reads data/listings/raw/nzx.csv and each company's page at nzx.com/companies/<CODE>.
Writes data/listings/nzx_details.json, which build.py uses for companies that are not on the ASX.

Run:  python3 tools/fetch_nzx.py             (all companies)
      python3 tools/fetch_nzx.py --debug AIR (print what was found for one code)

NZX pages have no company description, so only the website, address and headquarters are kept.
Needs internet access; standard library only. Run monthly by .github/workflows/refresh.yml.
"""
import csv, html, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://www.nzx.com/companies/{code}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Sustainability Database; +https://github.com/HAB3X/Sustainability_Database)"}
OUT = os.path.join(ROOT, "data", "listings", "nzx_details.json")
NZ_PLACES = ["Auckland", "Wellington", "Christchurch", "Hamilton", "Tauranga", "Dunedin", "Napier", "Hastings",
             "Nelson", "Palmerston North", "Queenstown", "Invercargill", "New Plymouth", "Whangarei", "Rotorua",
             "Timaru", "Blenheim", "Gisborne", "Whanganui", "Masterton", "Mount Maunganui", "Lower Hutt", "Wanaka",
             "Cromarty", "Te Awamutu", "Ashburton", "Oamaru", "Greymouth", "Taupo", "Levin", "Pukekohe", "Upper Hutt",
             "Porirua", "Kerikeri", "Thames", "Cambridge", "Morrinsville", "Matamata", "Whakatane", "Rolleston"]
AU_PLACES = {"Sydney": "NSW", "Melbourne": "VIC", "Brisbane": "QLD", "Perth": "WA", "Adelaide": "SA", "Hobart": "TAS",
             "Canberra": "ACT", "Darwin": "NT", "Gold Coast": "QLD"}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as exc:
            if getattr(exc, "code", None) == 404 or i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def text_of(fragment):
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    fragment = re.sub(r"</(p|div|li|dd|dt|td|th|h\d)>", "\n", fragment, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    return "\n".join(x.strip() for x in t.splitlines() if x.strip())


def parse(page):
    found = {}
    # Website: the first outside link near the word "Website"
    m = re.search(r"Website.{0,600}?href=\"(https?://[^\"]+|www\.[^\"]+)\"", page, flags=re.S | re.I)
    if not m:
        m = re.search(r"Website\W{0,40}(?:<[^>]+>\s*)*((?:https?://)?www\.[a-z0-9.\-]+\.[a-z]{2,}[^\s<\"]*)", page, flags=re.I)
    if m and "nzx.com" not in m.group(1):
        found["website"] = m.group(1).strip()
    # Address: the lines after the "Contact" heading that look like an address
    text = text_of(page)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.lower() == "contact":
            for cand in lines[i + 1:i + 8]:
                if re.search(r"\b(Private Bag|PO Box|P O Box|Level|Street|St\b|Road|Rd\b|Avenue|Ave\b|Quay|Lane|Place|Drive|Terrace)\b", cand, flags=re.I) \
                        or re.search(r"\b\d{4}\b", cand) and any(p.lower() in cand.lower() for p in NZ_PLACES + list(AU_PLACES)):
                    found["address"] = cand
                    break
            if "address" in found:
                break
    addr = found.get("address", "")
    for place in sorted(NZ_PLACES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(place)}\b", addr, flags=re.I):
            found["headquarters"] = f"{place}, NZ"
            break
    else:
        for place, state in AU_PLACES.items():
            if re.search(rf"\b{place}\b", addr, flags=re.I):
                found["headquarters"] = f"{place}, {state}"
                break
    return found


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--debug":
        page = get(URL.format(code=sys.argv[2]))
        print(json.dumps(parse(page), indent=1))
        i = page.find("Website")
        print("--- around 'Website':", re.sub(r"\s+", " ", page[max(0, i - 200):i + 700]))
        i = page.find("Contact")
        print("--- around 'Contact':", re.sub(r"\s+", " ", page[max(0, i - 100):i + 900]))
        return
    codes = [r["code"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "listings", "raw", "nzx.csv"), encoding="utf-8"))]
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    out, failed = {}, []
    for code in codes:
        try:
            out[code] = parse(get(URL.format(code=code)))
        except Exception as exc:
            failed.append(f"{code} ({exc})")
            if code in old:
                out[code] = old[code]
        time.sleep(0.5)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False, sort_keys=True)
    have = lambda k: sum(1 for v in out.values() if v.get(k))
    print(f"NZX: {len(out)} companies, {have('website')} websites, {have('address')} addresses, {have('headquarters')} headquarters.")
    if failed:
        print("Could not fetch:", ", ".join(failed))


if __name__ == "__main__":
    main()
