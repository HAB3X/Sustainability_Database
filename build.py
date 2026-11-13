#!/usr/bin/env python3
"""Sustainability Database site generator.

Every page on the site is generated from the files in data/:
  data/listings/companies.csv     every listed ASX/NZX company (see tools/prepare_listings.py)
  data/listings/asx_details.json  ASX descriptions, websites, addresses and indices (tools/fetch_asx.py)
  data/listings/pacific.csv       companies on the NSX, PNGX and Fiji's SPX
  data/profiles/<slug>.json       researched profiles (listed or private businesses)
  data/sectors.json               what matters for each industry group

Run:  python3 build.py
Then commit the generated HTML. Never edit generated pages by hand.
"""
import csv, datetime, glob, html, json, math, os, re, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
YEAR = datetime.date.today().year
SITE_NAME = "Sustainability Database"
REPO = "HAB3X/Sustainability_Database"
TODAY = datetime.date.today()
STALE_DAYS = 365

# data/site.json holds the public address. Set "custom_domain" (for example
# "sustainabilitydatabase.org") once you own one, and the build writes the CNAME file.
try:
    SITE_CONFIG = json.load(open(os.path.join(DATA, "site.json"), encoding="utf-8"))
except (OSError, ValueError):
    SITE_CONFIG = {}
CUSTOM_DOMAIN = (SITE_CONFIG.get("custom_domain") or "").strip()
SITE_URL = (f"https://{CUSTOM_DOMAIN}/" if CUSTOM_DOMAIN else
            SITE_CONFIG.get("url") or "https://hab3x.github.io/Sustainability_Database/")


def list_date():
    """Read the 'as at' date from the top of the ASX file."""
    try:
        first = open(os.path.join(DATA, "listings", "raw", "asx.csv"), encoding="utf-8-sig").readline()
        m = re.search(r"as at \w+ (\w+) (\d+) [\d:]+ \w+ (\d{4})", first)
        if m:
            return datetime.datetime.strptime(" ".join(m.groups()), "%b %d %Y").strftime("%-d %B %Y")
    except OSError:
        pass
    return "unknown date"


ASX_LIST_DATE = list_date()
NZX_LIST_DATE = "12 November 2026"
PACIFIC_LIST_DATE = "November 2026"

SDG_NAMES = {
    1: "No poverty", 2: "Zero hunger", 3: "Good health and well-being", 4: "Quality education",
    5: "Gender equality", 6: "Clean water and sanitation", 7: "Affordable and clean energy",
    8: "Decent work and economic growth", 9: "Industry, innovation and infrastructure",
    10: "Reduced inequalities", 11: "Sustainable cities and communities",
    12: "Responsible consumption and production", 13: "Climate action", 14: "Life below water",
    15: "Life on land", 16: "Peace, justice and strong institutions", 17: "Partnerships for the goals",
}
SDG_COLOURS = {
    1: "#E5243B", 2: "#DDA63A", 3: "#4C9F38", 4: "#C5192D", 5: "#FF3A21", 6: "#26BDE2",
    7: "#FCC30B", 8: "#A21942", 9: "#FD6925", 10: "#DD1367", 11: "#FD9D24", 12: "#BF8B2E",
    13: "#3F7E44", 14: "#0A97D9", 15: "#56C02B", 16: "#00689D", 17: "#19486A",
}

# Fixed list of involvement flags, so they can be screened across the whole site
FLAG_TYPES = {
    "Thermal coal": "Mining, burning or transporting coal for power",
    "Oil and gas": "Producing, refining, transporting or selling oil and fossil gas",
    "Fossil fuel finance": "Lending to or investing in fossil fuel companies",
    "Gambling": "Gaming machines, casinos, wagering, lotteries or gambling-like games",
    "Alcohol": "Producing or selling alcohol",
    "Tobacco": "Producing or selling tobacco or vaping products",
    "Weapons and defence": "Military contracts, weapons or weapon components",
    "Plastics": "Making or relying heavily on single-use or hard-to-recycle plastics",
    "Uranium and nuclear": "Uranium mining or nuclear fuel",
    "Land and biodiversity": "Land clearing, deforestation or major habitat impacts",
    "Indigenous rights": "Disputes over land, heritage or consent with First Nations peoples",
    "Human rights and labour": "Serious labour, supply chain or human rights allegations",
}
FLAG_SLUG = {k: re.sub(r"[^a-z0-9]+", "-", k.lower()).strip("-") for k in FLAG_TYPES}
LEVEL = {"high": "yes", "medium": "partial", "low": "no"}

# Ratings: four areas graded A (best) to E (worst); overall is their average,
# capped at D when a company has high exposure to one of the CAP_FLAGS activities.
GRADES = ["E", "D", "C", "B", "A"]
PILLARS = [("climate", "Climate"), ("environment", "Environment"), ("social", "People and society"), ("governance", "Governance")]
CAP_FLAGS = {"Thermal coal", "Oil and gas", "Gambling", "Tobacco", "Weapons and defence"}
INDEX_NAMES = ("S&P/ASX 20", "S&P/ASX 50", "S&P/ASX 100", "S&P/ASX 200", "S&P/ASX 300")

e = lambda s: html.escape(str(s or ""), quote=True)

SEARCH_SVG = ('<svg class="search-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">'
              '<circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2.2"/>'
              '<path d="M15.5 15.5 21 21" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>')
LEAF_SVG = ('<svg class="leaf-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">'
            '<path fill="currentColor" d="M21 3C11 3 4 7.6 4 15c0 1.5.3 2.8.9 4L3 20.9 4.1 22l1.9-1.9c1.2.6 2.6.9 4 .9 7.4 0 11.6-6.6 11-18Z'
            'M10 19.5c-.9 0-1.8-.2-2.6-.5 2.3-3 5.4-5.6 8.8-7.3-3.9 1-7.4 3.6-10 6.4-.4-.9-.7-1.9-.7-3 0-5.4 5-9.3 13-9.6.3 8.8-3.1 14-8.5 14Z"/></svg>')

GRADE_NUM = {g: i + 1 for i, g in enumerate(GRADES)}  # E=1 ... A=5


def parse_date(text):
    for fmt in ("%d %B %Y", "%B %Y", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime((text or "").strip(), fmt).date()
        except ValueError:
            pass
    return None


def slugify(s):
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\(reits\)", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def write(rel, content):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path) or ROOT, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


AU_STATES = {"NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"}


def headquarters(address):
    """Turn an ASX contact address into 'City, STATE' or 'City, Country'."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    parts = [p for p in parts if re.search(r"[A-Za-z]{2,}", p)]  # drop bare postcodes
    for i, p in enumerate(parts):
        if p.upper() in AU_STATES and i > 0:
            return f"{re.sub(r'[\s\d]+$', '', parts[i - 1]).title()}, {p.upper()}"
    if len(parts) >= 2:
        country = parts[-1]
        city = re.sub(r"[\s\d]+$", "", parts[-2]).strip()
        if re.search(r"\d", city) or not city:
            return country.title()
        return f"{city.title()}, {country.title()}"
    return ""


# ---------------------------------------------------------------- load data

sectors = json.load(open(os.path.join(DATA, "sectors.json"), encoding="utf-8"))
for s in sectors:
    s["slug"] = slugify(s["name"])
    s["short"] = s["name"].replace("Equity Real Estate Investment Trusts (REITs)", "Real estate investment trusts (REITs)")
    s["companies"] = []
SECTOR = {s["name"]: s for s in sectors}

try:
    DETAILS = json.load(open(os.path.join(DATA, "listings", "asx_details.json"), encoding="utf-8"))
except (OSError, ValueError):
    DETAILS = {}

try:
    NZX_DETAILS = json.load(open(os.path.join(DATA, "listings", "nzx_details.json"), encoding="utf-8"))
except (OSError, ValueError):
    NZX_DETAILS = {}

companies = []
for row in csv.DictReader(open(os.path.join(DATA, "listings", "companies.csv"), encoding="utf-8")):
    companies.append({
        "slug": row["slug"], "name": row["name"], "asx": row["asx_code"], "nzx": row["nzx_code"],
        "other": "", "sector": row["gics_industry_group"], "profile": None, "private": False,
    })
BY_SLUG = {c["slug"]: c for c in companies}

pacific_path = os.path.join(DATA, "listings", "pacific.csv")
if os.path.exists(pacific_path):
    for row in csv.DictReader(open(pacific_path, encoding="utf-8")):
        code = f"{row['exchange']}: {row['code']}"
        if row.get("asx_slug"):  # also on the ASX: show the extra code on that company's page
            c = BY_SLUG[row["asx_slug"]]
            c["other"] = " · ".join(x for x in (c["other"], code) if x)
            c.setdefault("exchange_url", row.get("url", ""))
            continue
        c = {"slug": row["slug"], "name": row["name"], "asx": "", "nzx": "", "other": code,
             "exchange_url": row.get("url", ""), "sector": row["gics_industry_group"], "profile": None,
             "private": False, "description": row.get("description", ""), "hq": row.get("headquarters", "")}
        companies.append(c)
        BY_SLUG[c["slug"]] = c

for path in sorted(glob.glob(os.path.join(DATA, "profiles", "*.json"))):
    p = json.load(open(path, encoding="utf-8"))
    c = BY_SLUG.get(p["slug"])
    if c is None:
        if not p.get("private"):
            raise SystemExit(f"{path}: slug '{p['slug']}' is not a listed company and the profile is not marked private")
        c = {"slug": p["slug"], "name": p["name"], "asx": "", "nzx": "", "other": "", "sector": p["sector"],
             "profile": None, "private": True}
        companies.append(c)
        BY_SLUG[c["slug"]] = c
    for f in p.get("flags") or []:
        if f["label"] not in FLAG_TYPES:
            raise SystemExit(f"{path}: unknown flag '{f['label']}'. Use one of: {', '.join(FLAG_TYPES)}")
    c["profile"] = p
    c["profile_path"] = os.path.relpath(path, ROOT)

for c in companies:
    d = DETAILS.get(c["asx"], {}) if c["asx"] else {}
    n = NZX_DETAILS.get(c["nzx"], {}) if c["nzx"] else {}
    c["description"] = c.get("description") or d.get("description", "")
    c["website"] = d.get("website") or n.get("website", "")
    c["hq"] = c.get("hq") or headquarters(d.get("address", "")) or n.get("headquarters", "")
    idx = d.get("indices") or []
    c["index"] = next((n for n in INDEX_NAMES if any(i == n or i.startswith(n + " ") for i in idx)), "")

try:
    NGER = json.load(open(os.path.join(DATA, "listings", "nger.json"), encoding="utf-8"))
except (OSError, ValueError):
    NGER = {"companies": {}}
for c in companies:
    c["nger"] = NGER["companies"].get(c["slug"])

companies.sort(key=lambda c: c["name"].upper())
for c in companies:
    if c["sector"] not in SECTOR:
        raise SystemExit(f"Unknown sector '{c['sector']}' for {c['name']}")
    SECTOR[c["sector"]]["companies"].append(c)

FULL = [c for c in companies if c["profile"] and not c["profile"].get("example")]


def rating(p):
    r = (p or {}).get("rating")
    if not r:
        return None
    scores = [GRADES.index(r[k]) for k, _ in PILLARS if r.get(k) in GRADES]
    if not scores:
        return None
    avg = sum(scores) / len(scores)
    overall = math.floor(avg + 0.5)
    high = any(f["label"] in CAP_FLAGS and f.get("level") == "high" for f in p.get("flags") or [])
    capped = high and overall > GRADES.index("D")
    if capped:
        overall = GRADES.index("D")
    return {"overall": GRADES[overall], "capped": capped}


for c in companies:
    c["rating"] = rating(c["profile"])


# ---------------------------------------------------------------- checks
# The build stops if a full profile breaks the house rules, so every page meets the same standard.

MUST_CITE = ("summary",)
CITED_LISTS = ("strengths", "concerns")


TARGET_CHECKS = [
    ("net_zero", "Net zero by 2050 or sooner", "A commitment to reach net zero by or before 2050."),
    ("scope3", "Covers value chain (scope 3)", "Includes emissions from suppliers, customers and products, usually the largest share."),
    ("interim", "Has a 2035 or sooner milestone", "A near-term target, so progress can be checked this decade."),
    ("absolute", "Cuts total emissions", "Targets total tonnes, not just emissions per unit, so growth cannot cancel it out."),
]
CHECK_MARK = {"y": ("Yes", "no"), "p": ("Partly", "partial"), "n": ("No", "yes"), "u": ("Not clear", "unknown")}
CHECKWORKS_URL = "https://lens.monash.edu/@sustainable-development/2021/10/25/1383967/climate-plans-net-zero-and-the-urgent-need-to-accelerate-action"


def target_score(check):
    if not check:
        return None
    pts = sum({"y": 1, "p": 0.5}.get(check.get(k), 0) for k, _, _ in TARGET_CHECKS)
    label = "Strong" if pts >= 3.5 else "Partial" if pts >= 2 else "Weak" if pts > 0 else "No target"
    return {"points": pts, "label": label}


def target_check_html(p, root):
    check = p["climate"].get("check")
    if not check:
        return ""
    sc = target_score(check)
    tone = {"Strong": "no", "Partial": "partial", "Weak": "yes", "No target": "yes"}[sc["label"]]
    rows = "".join(f'<tr><td>{e(label)}<span class="row-code" style="display:block">{e(help_)}</span></td>'
                   f'<td><span class="badge {CHECK_MARK[check.get(k, "u")][1]}">{CHECK_MARK[check.get(k, "u")][0]}</span></td></tr>'
                   for k, label, help_ in TARGET_CHECKS)
    off = ('<p class="small-note">Relies partly on carbon offsets or "net" accounting rather than cutting its own emissions.</p>'
           if check.get("offsets") == "y" else "")
    return f"""<h3>Target check <span class="badge {tone}">{sc["label"]}</span> <span class="assessment" title="A judgement by this database, based on the evidence on this page">Our assessment</span></h3>
  <div class="table-wrap"><table class="check-table"><tbody>{rows}</tbody></table></div>{off}
  <p class="small-note">Based on the target above and its sources, checked against widely used principles for credible net zero targets. <a href="{root}about_us.html#target-check">How the check works</a>.</p>"""


def check_profile(c):
    p, path, errs = c["profile"], c["profile_path"], []
    if p.get("example"):
        return errs
    refs = p.get("references") or []
    n_refs = len(refs) + len(exchange_refs_for_check(c))

    def claim(item, where, required=True):
        if isinstance(item, dict):
            if not (item.get("t") or "").strip():
                errs.append(f"{where}: empty text")
            nums = item.get("s") or []
            if item.get("basis") not in (None, "assessment"):
                errs.append(f"{where}: basis must be 'assessment'")
            if required and not nums and item.get("basis") != "assessment":
                errs.append(f"{where}: no source numbers")
            for n in nums:
                if not isinstance(n, int) or not 1 <= n <= n_refs:
                    errs.append(f"{where}: source [{n}] does not exist (there are {n_refs})")
        elif required:
            errs.append(f"{where}: needs a source, written as {{\"t\": text, \"s\": [numbers]}}")
        elif not (item or "").strip():
            errs.append(f"{where}: empty")

    for k, v in (p.get("climate", {}).get("check") or {}).items():
        if k not in [x for x, _, _ in TARGET_CHECKS] + ["offsets"] or v not in CHECK_MARK:
            errs.append(f"climate.check: bad entry {k}={v}")
    if p.get("lobbying"):
        claim(p["lobbying"], "lobbying")
    for i, f in enumerate(p.get("flags") or []):
        if f.get("expansion"):
            claim(f["expansion"], f"flags[{i}].expansion")
    for key in ("summary", "does", "rating", "climate", "last_reviewed"):
        if not p.get(key):
            errs.append(f"missing '{key}'")
    if not refs:
        errs.append("no references")
    for i, r in enumerate(refs, 1):
        for k in ("author", "year", "title"):
            if not r.get(k):
                errs.append(f"reference [{i}]: missing '{k}'")
    if p.get("summary"):
        claim(p["summary"], "summary")
    if p.get("does"):
        claim(p["does"], "does", required=False)
    r = p.get("rating") or {}
    for k, label in PILLARS:
        if r.get(k) not in GRADES:
            errs.append(f"rating: '{k}' must be one of A, B, C, D, E")
    if r:
        claim(r.get("why"), "rating why")
    clim = p.get("climate") or {}
    if clim.get("target"):
        claim(clim["target"], "climate target", required=False)
    for i, item in enumerate(clim.get("points") or [], 1):
        claim(item, f"climate point {i}")
    for key in CITED_LISTS:
        for i, item in enumerate(p.get(key) or [], 1):
            claim(item, f"{key} {i}")
    for i, item in enumerate(((p.get("governance") or {}).get("points") or []) + (p.get("people") or []), 1):
        claim(item, f"people and governance point {i}")
    for f in p.get("flags") or []:
        if f.get("level") not in LEVEL:
            errs.append(f"flag '{f['label']}': level must be high, medium or low")
        if f.get("level") == "high" and not f.get("s"):
            errs.append(f"flag '{f['label']}': high exposure needs a source")
        for n in f.get("s") or []:
            if not 1 <= n <= n_refs:
                errs.append(f"flag '{f['label']}': source [{n}] does not exist")
    if p.get("last_reviewed") and not parse_date(p["last_reviewed"]):
        errs.append("last_reviewed must look like '13 November 2026'")
    for n in p.get("sdgs") or []:
        if n not in SDG_NAMES:
            errs.append(f"SDG {n} does not exist")
    return [f"{path}: {x}" for x in errs]


def exchange_refs_for_check(c):
    return [1 for x in (c["asx"], c["nzx"], c.get("other") and c.get("exchange_url")) if x]


problems = [x for c in companies if c["profile"] for x in check_profile(c)]
if problems:
    raise SystemExit("Profile checks failed:\n  " + "\n  ".join(problems))

for c in companies:
    reviewed = parse_date((c["profile"] or {}).get("last_reviewed"))
    c["reviewed"] = reviewed
    c["stale"] = bool(c["profile"] and not c["profile"].get("example") and reviewed
                      and (TODAY - reviewed).days > STALE_DAYS)


def codes_text(c):
    parts = []
    if c["asx"]:
        parts.append(f"ASX: {c['asx']}")
    if c["nzx"]:
        parts.append(f"NZX: {c['nzx']}")
    if c.get("other"):
        parts.append(c["other"])
    if c["private"]:
        parts.append("Private")
    return " · ".join(parts)


def listing_text(c):
    if c["private"]:
        return "Private company (not listed)"
    ex = [x for x, code in (("ASX", c["asx"]), ("NZX", c["nzx"])) if code]
    if c.get("other"):
        ex.append(c["other"].split(":")[0])
    return "Listed on " + " and ".join(ex)


# ---------------------------------------------------------------- layout

NAV = [("index.html", "Home"), ("directory.html", "Directory"), ("sectors/index.html", "Sectors"),
       ("screener.html", "Screener"), ("screens.html", "Flags"), ("emissions.html", "Emissions"), ("compare.html", "Compare"), ("frameworks.html", "Frameworks"), ("about_us.html", "About")]


def search_box(compact=False):
    return f"""<div class="search{' compact' if compact else ''}" role="search">
  {SEARCH_SVG}
  <input type="search" id="search-input" placeholder="Search companies, codes, sectors or flags like coal" aria-label="Search the database" autocomplete="off">
  <ul class="search-results" id="search-results" aria-label="Search results"></ul>
  <p class="sr-only" id="search-status" aria-live="polite"></p>
</div>"""


def page(rel, title, body, *, current="", description="", search=True, og_type="website"):
    depth = rel.count("/")
    root = "../" * depth
    nav = "".join(
        f'<a href="{root}{href}"{" aria-current=\"page\"" if href == current else ""}>{label}</a>'
        for href, label in NAV)
    desc = e(description or "Plain-English sustainability profiles of every listed company in Australia, New Zealand and the Pacific.")
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e(title)}{"" if title == SITE_NAME else " · " + SITE_NAME}</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="{SITE_URL}{"" if rel == "index.html" else rel}">
  <link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="{root}assets/apple-touch-icon.png">
  <meta name="theme-color" content="#f5f5f7" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:type" content="{og_type}">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{desc}">
  <meta property="og:url" content="{SITE_URL}{"" if rel == "index.html" else rel}">
  <meta property="og:image" content="{SITE_URL}assets/og-image.png">
  <meta property="og:locale" content="en_AU">
  <meta name="twitter:card" content="summary_large_image">
  <script>try{{var t=localStorage.getItem("sd-theme");document.documentElement.setAttribute("data-theme",t||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"))}}catch(_){{document.documentElement.setAttribute("data-theme","light")}}</script>
  <link rel="stylesheet" href="{root}assets/css/site.css">
</head>
<body data-root="{root}">
  <a class="skip-link" href="#main">Skip to content</a>
  <header class="site-header">
    <div class="wrap">
      <a class="brand" href="{root}index.html">{LEAF_SVG} {SITE_NAME}</a>
      <div class="header-actions">
        <button class="icon-btn" id="theme-toggle" type="button" aria-label="Toggle light and dark mode"></button>
        <button class="icon-btn menu-btn" id="menu-toggle" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        </button>
      </div>
      <nav class="site-nav" id="site-nav" aria-label="Main">{nav}</nav>
    </div>
  </header>
  <main class="wrap" id="main" tabindex="-1">
{search_box(compact=True) if search else ""}
{re.sub(r'<i class="fas [^"]*"></i>\s?', '', body)}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>&copy; {YEAR} Sustainability Database Project. Independent, open source and free to use.</p>
      <p>Company lists from the ASX ({ASX_LIST_DATE}), NZX ({NZX_LIST_DATE}), NSX, PNGX and SPX ({PACIFIC_LIST_DATE}). Profiles are general information, not financial advice.
        · <a href="{root}about_us.html#downloads">Download the data</a> · <a href="https://github.com/{REPO}">Source on GitHub</a></p>
    </div>
  </footer>
  <script src="{root}assets/js/site.js"></script>
</body>
</html>
"""


def crumbs(root, items):
    out = [f'<a href="{root}index.html">Home</a>']
    for label, href in items:
        out.append(f'<a href="{root}{href}">{e(label)}</a>' if href else f"<span>{e(label)}</span>")
    return '<nav class="breadcrumbs" aria-label="Breadcrumb">' + '<span class="sep">›</span>'.join(out) + "</nav>"


def cited(item):
    """A claim is either plain text or {"t": text, "s": [reference numbers]}."""
    if isinstance(item, dict):
        sup = "".join(f'<a class="cite" href="#ref-{n}" aria-label="Source {n}">[{n}]</a>' for n in item.get("s") or [])
        tag = ' <span class="assessment" title="A judgement by this database, based on the evidence on this page">Our assessment</span>' if item.get("basis") == "assessment" else ""
        return e(item.get("t")) + (f"<sup>{sup}</sup>" if sup else "") + tag
    return e(item)


def plain(item):
    return item.get("t", "") if isinstance(item, dict) else (item or "")


def ul(items):
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{cited(i)}</li>" for i in items) + "</ul>"


def text_on(bg):
    """Dark or white text, whichever is easier to read on this background."""
    def lum(h):
        c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    l = lum(bg)
    return "#1d1d1f" if (l + 0.05) / (lum("#1d1d1f") + 0.05) > 1.05 / (l + 0.05) else "#fff"


def sdg_list(nums):
    if not nums:
        return '<p class="missing">Not yet mapped.</p>'
    return '<ul class="sdg-list">' + "".join(
        f'<li><span class="sdg-num" style="background:{SDG_COLOURS[n]};color:{text_on(SDG_COLOURS[n])}">{n}</span>'
        f'<span><span class="sdg-name">{e(SDG_NAMES[n])}</span></span></li>' for n in nums) + "</ul>"


GRADE_LABEL = {"A": "Leading", "B": "Good", "C": "Mixed", "D": "Poor", "E": "Very poor"}


def grade_badge(grade, size=""):
    return f'<span class="grade grade-{grade.lower()} {size}" title="Rating {grade}">{grade}</span>'


try:
    LINKS = json.load(open(os.path.join(DATA, "link_report.json"), encoding="utf-8")).get("links", {})
except (OSError, ValueError):
    LINKS = {}


def reference(r, n, status=None):
    year = r.get("year") or "n.d."
    url = r.get("url")
    link = f' <a href="{e(url)}" rel="noopener" target="_blank">{e(url)}</a>' if url else ""
    broken = (f' <span class="link-warn">This link was not working when checked on {e(status["checked"])}.</span>'
              if status and status.get("state") == "broken" else "")
    return f'<li id="ref-{n}"><span class="ref-num">[{n}]</span> {e(r["author"])}. ({e(year)}). <i>{e(r["title"])}</i>.{link}{broken}</li>'


def exchange_refs(c):
    refs = []
    if c["asx"]:
        refs.append({"author": "ASX", "year": "2026", "title": f"{c['name']} ({c['asx']}) company information",
                     "url": f"https://www.asx.com.au/markets/company/{c['asx']}"})
    if c["nzx"]:
        refs.append({"author": "NZX", "year": "2026", "title": f"{c['name']} ({c['nzx']}) instrument page",
                     "url": f"https://www.nzx.com/instruments/{c['nzx']}"})
    if c.get("other") and c.get("exchange_url"):
        ex = c["other"].split(":")[0]
        refs.append({"author": {"PNGX": "PNGX Markets", "SPX": "South Pacific Stock Exchange", "NSX": "National Stock Exchange of Australia"}.get(ex, ex), "year": "2026",
                     "title": f"{c['name']} listing", "url": c["exchange_url"]})
    if c.get("nger") and NGER.get("page"):
        refs.append(nger_ref())
    return refs


def nger_ref():
    return {"author": "Clean Energy Regulator", "year": NGER.get("published", "n.d.")[-4:],
            "title": f"Greenhouse and energy information by registered corporation {NGER.get('year', '')}",
            "url": NGER.get("page")}


def tonnes(n):
    if n is None:
        return "Not reported"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} million t"
    return f"{n:,} t"


def emissions_card(c, root, ref_n):
    g = c.get("nger")
    if not g:
        return ""
    total = (g["scope1"] or 0) + (g["scope2"] or 0)
    share = (g["scope1"] or 0) / NGER["total_scope1"] * 100 if NGER.get("total_scope1") else 0
    share_txt = f"{share:.1f}%" if share >= 0.1 else "less than 0.1%"
    facts = [("Direct emissions (scope 1)", tonnes(g["scope1"]), False),
             ("Electricity emissions (scope 2)", tonnes(g["scope2"]), False),
             ("Energy used", f"{g['energy_gj']:,} GJ" if g.get("energy_gj") is not None else "", False),
             ("Rank", f"{g['rank']} of {NGER['reporters']} reporting groups (largest first)", False),
             ("Share of all reported direct emissions", share_txt, False),
             ("Reported as", g["name"], False)]
    return f"""<section class="card" id="emissions">
  <h2>Reported emissions in Australia</h2>
  <p>What this group reported to the Australian Government for {e(NGER["year"])}, covering {tonnes(total)} in total.<sup><a class="cite" href="#ref-{ref_n}">[{ref_n}]</a></sup></p>
  {facts_list(facts)}
  <p class="small-note">Covers Australian operations only, and only scope 1 and 2. It leaves out emissions from products sold and from overseas sites. <a href="{root}emissions.html">See all reported emissions</a>.</p>
</section>"""


def outside_checks(c):
    links = [
        ("Gender pay gap", "https://www.wgea.gov.au/Data-Explorer/Employer", "Workplace Gender Equality Agency data for employers with 100 or more staff"),
        ("Modern slavery statement", "https://modernslaveryregister.gov.au/", "Australian Government register of modern slavery statements"),
        ("Science-based targets", "https://sciencebasedtargets.org/target-dashboard", "Whether its climate targets are checked by the Science Based Targets initiative"),
        ("Carbon neutral certification", "https://www.climateactive.org.au/", "Climate Active certified businesses and products"),
    ]
    items = "".join(f'<li><a href="{u}" rel="noopener" target="_blank">{e(t)}</a>: {e(d)}.</li>' for t, u, d in links)
    return f"""<section class="card" id="check">
  <h2>Check it yourself</h2>
  <p>Official and independent places to look up {e(c["name"])}. Search for the company name on each site.</p>
  <ul>{items}</ul>
</section>"""


def website_link(url):
    if not url:
        return ""
    if not url.startswith("http"):
        url = "https://" + url
    return f'<a href="{e(url)}" rel="noopener" target="_blank">{e(re.sub(r"^https?://(www\.)?", "", url).rstrip("/"))}</a>'


def facts_list(facts):
    return '<dl class="facts">' + "".join(
        f"<dt>{e(k)}</dt><dd>{v if raw and v else (e(v) if v else '<span class=missing>Not yet recorded</span>')}</dd>"
        for k, v, raw in facts) + "</dl>"


# ---------------------------------------------------------------- company pages

def correction_link(c):
    from urllib.parse import quote
    title = f"Correction: {c['name']}"
    body = (f"Page: {SITE_URL}companies/{c['slug']}.html\n\n"
            "What is wrong or missing?\n\n\nSource (link to a report, article or filing):\n")
    return (f"https://github.com/{REPO}/issues/new?title={quote(title)}&body={quote(body)}&labels=correction")


def page_actions(c, root):
    links = [f'<a href="{e(correction_link(c))}" rel="noopener" target="_blank">Suggest a correction</a>']
    if c["rating"]:
        links.insert(0, f'<a href="{root}compare.html?a={c["slug"]}">Compare with another company</a>')
    return '<p class="page-actions">' + " · ".join(links) + "</p>"


def company_page(c):
    rel = f"companies/{c['slug']}.html"
    root = "../"
    s = SECTOR[c["sector"]]
    p = c["profile"]
    badges = [f'<span class="badge {"no" if p else "unknown"}">{"Full profile" if p else "Basic listing"}</span>']
    if c["index"]:
        badges.append(f'<span class="badge unknown">{e(c["index"])}</span>')
    if p and p.get("example"):
        badges = ['<span class="badge partial">Example only, not a real company</span>']
    sub = " · ".join(x for x in [codes_text(c), s["short"]] if x)
    grade = f'<a class="title-grade" href="#rating">{grade_badge(c["rating"]["overall"], "large")}<span>Overall rating<br><strong>{GRADE_LABEL[c["rating"]["overall"]]}</strong></span></a>' if c["rating"] else ""
    heading = f"""{crumbs(root, [("Directory", "directory.html"), (s["short"], f"sectors/{s['slug']}.html"), (c["name"], None)])}
<div class="page-title">
  <div>
    <h1>{e(c["name"])}</h1>
    <p class="page-subtitle">{e(sub)}</p>
    <div class="tags" style="margin-top:.7rem">{"".join(badges)}</div>
  </div>
  {grade}
</div>"""

    if not p:
        facts = [("Listing", listing_text(c), False), ("Codes", codes_text(c), False), ("Industry group", s["short"], False),
                 ("Headquarters", c["hq"], False), ("Website", website_link(c["website"]), True),
                 ("Index", c["index"] or ("Not in the S&P/ASX 300" if c["asx"] else ""), False),
                 ("Rating", "Not rated until researched", False)]
        about = (f'<h3>What they do</h3><p>{e(c["description"])}</p><p class="small-note">Description as published on the company\'s exchange listing.</p>'
                 if c["description"] else "")
        body = f"""{heading}
<section class="card" id="snapshot">
  <h2><i class="fas fa-circle-info"></i> At a glance</h2>
  {facts_list(facts)}
  {about}
</section>
<section class="card">
  <h2><i class="fas fa-magnifying-glass-chart"></i> What to look for</h2>
  <p>This company has not been researched yet. These are the issues that matter most for companies in <a href="{root}sectors/{s['slug']}.html">{e(s["short"])}</a>:</p>
  {ul(s["issues"])}
</section>
{emissions_card(c, root, len(exchange_refs(c)))}
<section class="card">
  <h2><i class="fas fa-bullseye"></i> Sector SDGs</h2>
  {sdg_list(s["sdgs"])}
</section>
{outside_checks(c)}
<section class="card">
  <h2><i class="fas fa-book"></i> Sources</h2>
  <ul class="references">{"".join(reference(r, i + 1) for i, r in enumerate(exchange_refs(c)))}</ul>
</section>
{page_actions(c, root)}"""
        return rel, page(rel, c["name"], body, description=(c["description"] or f"{c['name']} ({codes_text(c)}): sustainability profile.")[:300])

    iss = (p.get("governance") or {}).get("iss")
    gov_text = f"{iss['overall']} / 10 (ISS)" if iss else "Not rated"
    all_refs = (p.get("references") or []) + exchange_refs(c)
    facts = [
        ("Listing", listing_text(c) + (f" ({codes_text(c)})" if not c["private"] else ""), False),
        ("Industry group", s["short"], False),
        ("Headquarters", p.get("headquarters") or c["hq"], False),
        ("Founded", p.get("founded"), False),
        ("Employees", p.get("employees"), False),
        ("Website", website_link(p.get("website") or c["website"]), True),
        ("Climate target", plain(p["climate"].get("target")), False),
        ("Governance risk", gov_text, False),
        ("Climate lobbying", plain(p.get("lobbying")).split(",")[0] if p.get("lobbying") else "Not assessed", False),
        ("Last reviewed", p.get("last_reviewed"), False),
    ]

    flags = p.get("flags") or []
    flags_html = ('<div class="tags" style="margin-top:1rem">' + "".join(
        f'<a class="badge {LEVEL.get(f.get("level"), "partial")}" href="{root}screens.html#{FLAG_SLUG[f["label"]]}"><i class="fas fa-flag"></i> {e(f["label"])}{" (expanding)" if f.get("expansion") else ""}</a>'
        for f in flags) + "</div>") if flags else ""
    flag_rows = "".join(
        f'<tr><td><a href="{root}screens.html#{FLAG_SLUG[f["label"]]}">{e(f["label"])}</a></td>'
        f'<td><span class="badge {LEVEL.get(f.get("level"), "partial")}">{e((f.get("level") or "").capitalize() or "Flagged")}</span></td>'
        f'<td>{cited({"t": f.get("note"), "s": f.get("s")})}'
        + (f'<br><span class="badge yes">Expanding</span> {cited(f["expansion"])}' if f.get("expansion") else "") + '</td></tr>'
        for f in flags)
    flags_section = (f'<div class="table-wrap"><table><thead><tr><th>Issue</th><th>Exposure</th><th>Detail</th></tr></thead><tbody>{flag_rows}</tbody></table></div>'
                     if flags else f'<p>No involvement found in any of the <a href="{root}screens.html">screened activities</a>, based on the research so far.</p>')

    r = p.get("rating") or {}
    rating_html = ""
    if c["rating"]:
        chips = "".join(f'<div class="score">{grade_badge(r[k], "small")}<span>{label}</span></div>' for k, label in PILLARS if r.get(k))
        cap = '<p class="small-note">Overall capped at D because of high exposure to a screened activity.</p>' if c["rating"]["capped"] else ""
        rating_html = f"""<section class="card" id="rating">
  <h2><i class="fas fa-star-half-stroke"></i> Rating</h2>
  <div class="rating-row">{grade_badge(c["rating"]["overall"], "large")}<div class="score-row" style="margin:0">{chips}</div></div>
  <p>{cited(r.get("why"))}</p>{cap}
  <p class="small-note">A is best, E is worst. <a href="{root}about_us.html#ratings">How ratings work</a>.</p>
</section>"""

    score_html = ""
    if iss:
        pillars = [("Audit", iss.get("audit")), ("Board", iss.get("board")),
                   ("Shareholder rights", iss.get("shareholder_rights")), ("Pay", iss.get("compensation"))]
        score_html = (f'<div class="score-row"><div class="score overall"><strong>{iss["overall"]}</strong><span>ISS overall</span></div>'
                      + "".join(f'<div class="score"><strong>{v}</strong><span>{k}</span></div>' for k, v in pillars if v is not None)
                      + f'</div><p class="small-note">ISS Governance QualityScore as at {e(iss.get("date"))}. 1 means lowest governance risk, 10 means highest.'
                      + (f' Source {cited({"t": "", "s": iss.get("s")})}' if iss.get("s") else "") + "</p>")

    gov_points = (p.get("governance") or {}).get("points") or []
    people = p.get("people") or []
    example_note = '<div class="notice"><i class="fas fa-triangle-exclamation"></i> This is a made-up example used to show the profile layout. It is not a real business.</div>' if p.get("example") else ""
    if c["stale"]:
        example_note += (f'<div class="notice"><i class="fas fa-clock"></i> This profile was last reviewed on {e(p["last_reviewed"])}, '
                         f'more than a year ago. Some details may be out of date.</div>')

    body = f"""{heading}
{example_note}
<nav class="toc" aria-label="On this page">
  <a href="#summary">Summary</a>{'<a href="#rating">Rating</a>' if rating_html else ''}<a href="#facts">Key facts</a><a href="#assessment">Strengths and concerns</a>
  <a href="#climate">Climate</a>{'<a href="#emissions">Emissions</a>' if c.get("nger") else ''}<a href="#governance">People and governance</a><a href="#sources">Sources</a>
</nav>
<section class="card" id="summary">
  <h2><i class="fas fa-bolt"></i> In short</h2>
  <p class="lead-text">{cited(p["summary"])}</p>
  {flags_html}
</section>
{rating_html}
<section class="card" id="facts">
  <h2><i class="fas fa-circle-info"></i> Key facts</h2>
  {facts_list(facts)}
  <h3>What they do</h3>
  <p>{cited(p["does"])}</p>
</section>
<section class="card" id="assessment">
  <h2><i class="fas fa-scale-balanced"></i> Strengths and concerns</h2>
  <div class="two-col">
    <div><h3><i class="fas fa-circle-check"></i> Strengths</h3>{ul(p.get("strengths")) or '<p class="missing">None recorded yet.</p>'}</div>
    <div><h3><i class="fas fa-triangle-exclamation"></i> Concerns</h3>{ul(p.get("concerns")) or '<p class="missing">None recorded yet.</p>'}</div>
  </div>
  <h3>Involvement flags</h3>
  {flags_section}
</section>
<section class="card" id="climate">
  <h2><i class="fas fa-temperature-half"></i> Climate</h2>
  <p><strong>Target:</strong> {cited(p["climate"].get("target") or "Not yet recorded")}</p>
  {ul(p["climate"].get("points"))}
  {target_check_html(p, root)}
</section>
{emissions_card(c, root, len(all_refs))}
<section class="card" id="governance">
  <h2><i class="fas fa-people-group"></i> People and governance</h2>
  {score_html or '<p class="missing">No independent governance score recorded.</p>'}
  {('<p><strong>Climate lobbying:</strong> ' + cited(p["lobbying"]) + '</p>') if p.get("lobbying") else ''}
  {ul(gov_points + people)}
</section>
<section class="card" id="sdgs">
  <h2><i class="fas fa-bullseye"></i> UN Sustainable Development Goals</h2>
  {sdg_list(p.get("sdgs") or [])}
</section>
{outside_checks(c)}
<section class="card" id="sources">
  <h2><i class="fas fa-book"></i> Sources</h2>
  {'<ul class="references">' + "".join(reference(x, i + 1, LINKS.get(x.get("url"))) for i, x in enumerate(all_refs)) + "</ul>" if all_refs else '<p class="missing">No sources (example profile).</p>'}
</section>
{page_actions(c, root)}"""
    return rel, page(rel, c["name"], body, description=plain(p["summary"])[:300], og_type="article")


# ---------------------------------------------------------------- lists

INDEX_SHORT = {"S&P/ASX 20": "20", "S&P/ASX 50": "50", "S&P/ASX 100": "100", "S&P/ASX 200": "200", "S&P/ASX 300": "300"}
TABLE_HEAD = ('<thead><tr><th data-sort="name" aria-sort="ascending">Company</th><th>Code</th><th data-sort="sector">Sector</th>'
              '<th data-sort="grade">Rating</th><th>Profile</th></tr></thead>')


def rating_cell(c):
    if c["profile"] and c["profile"].get("example"):
        return '<span class="missing small-note">Example</span>'
    return grade_badge(c["rating"]["overall"], "small") if c["rating"] else '<span class="missing small-note">Not rated</span>'


def profile_cell(c):
    return '<span class="badge no">Full</span>' if c["profile"] else '<span class="badge unknown">Basic</span>'


def company_rows(rows, root):
    out = []
    for c in rows:
        flags = " ".join(FLAG_SLUG[f["label"]] for f in (c["profile"] or {}).get("flags") or [])
        out.append(
            f'<tr data-name="{e(c["name"].lower())} {e(c["asx"].lower())} {e(c["nzx"].lower())} {e(c.get("other", "").lower())}" '
            f'data-sector="{e(SECTOR[c["sector"]]["slug"])}" data-full="{1 if c["profile"] else 0}" data-flags="{flags}" '
            f'data-index="{INDEX_SHORT.get(c["index"], "")}" data-grade="{GRADE_NUM[c["rating"]["overall"]] if c["rating"] and not c["profile"].get("example") else 0}">'
            f'<td><a href="{root}companies/{c["slug"]}.html">{e(c["name"])}</a><span class="row-code">{e(codes_text(c))}</span></td>'
            f'<td>{e(codes_text(c))}</td>'
            f'<td><a href="{root}sectors/{SECTOR[c["sector"]]["slug"]}.html">{e(SECTOR[c["sector"]]["short"])}</a></td>'
            f'<td>{rating_cell(c)}</td><td>{profile_cell(c)}</td></tr>')
    return "".join(out)


def company_tile(c, root):
    p = c["profile"]
    meta = " · ".join(x for x in [codes_text(c), SECTOR[c["sector"]]["short"]] if x)
    icon = grade_badge(c["rating"]["overall"], "small") if c["rating"] else f'<i class="fas {SECTOR[c["sector"]]["icon"]}"></i>'
    first = plain(p["summary"]).split(". ")[0].rstrip(".") + "."
    return (f'<a class="tile" href="{root}companies/{c["slug"]}.html"><div class="tile-icon">{icon}</div>'
            f'<h3>{e(c["name"])}</h3><p class="tile-meta">{e(meta)}</p><p>{e(first)}</p>'
            f'<span class="tile-link">Read profile ›</span></a>')


def average_grade(cs):
    nums = [GRADE_NUM[c["rating"]["overall"]] for c in cs]
    return GRADES[math.floor(sum(nums) / len(nums) + 0.5) - 1]


def sector_page(s):
    rel = f"sectors/{s['slug']}.html"
    root = "../"
    full = [c for c in s["companies"] if c["profile"] and not c["profile"].get("example")]
    tiles = "".join(company_tile(c, root) for c in full)
    rated = sorted((c for c in full if c["rating"]), key=lambda c: (-GRADE_NUM[c["rating"]["overall"]], c["name"]))
    stats = ""
    if rated:
        avg = average_grade(rated)
        def few(cs):
            return "".join(f'<li>{grade_badge(c["rating"]["overall"], "small")} <a href="{root}companies/{c["slug"]}.html">{e(c["name"])}</a></li>' for c in cs)
        best, worst = rated[:3], [c for c in rated[::-1][:3] if c not in rated[:3]]
        stats = f"""<section class="card" id="ratings">
  <h2><i class="fas fa-star-half-stroke"></i> Ratings in this sector</h2>
  <div class="rating-row">{grade_badge(avg, "large")}<div><p style="margin:0"><strong>Average rating {avg}</strong> across {len(rated)} rated {"company" if len(rated) == 1 else "companies"}.</p>
  <p class="small-note" style="margin:.2rem 0 0">Only researched companies are rated, so this is not yet a full picture of the sector.</p></div></div>
  <div class="two-col"><div><h3>Highest rated</h3><ul class="grade-list">{few(best)}</ul></div>
  {f'<div><h3>Lowest rated</h3><ul class="grade-list">{few(worst)}</ul></div>' if worst else ''}</div>
</section>"""
    body = f"""{crumbs(root, [("Sectors", "sectors/index.html"), (s["short"], None)])}
<div class="page-title"><div>
  <h1><i class="fas {s['icon']}"></i> {e(s["short"])}</h1>
  <p class="page-subtitle">{e(s["summary"])}</p>
</div></div>
{stats}
<section class="card">
  <h2><i class="fas fa-magnifying-glass-chart"></i> What matters most</h2>
  {ul(s["issues"])}
</section>
<section class="card">
  <h2><i class="fas fa-bullseye"></i> Related SDGs</h2>
  {sdg_list(s["sdgs"])}
</section>
{f'<h2 class="section-title">Full profiles</h2><div class="grid">{tiles}</div>' if tiles else ''}
<h2 class="section-title">All {len(s["companies"])} companies</h2>
<section class="card">
  <div class="table-wrap"><table class="dir-table">{TABLE_HEAD}
  <tbody>{company_rows(s["companies"], root)}</tbody></table></div>
</section>"""
    return rel, page(rel, s["short"], body, current="sectors/index.html", description=s["summary"])


def sector_avg_text(s):
    rated = [c for c in s["companies"] if c["rating"] and not c["profile"].get("example")]
    return f" · average rating {average_grade(rated)} ({len(rated)} rated)" if rated else ""


def sectors_index():
    rel = "sectors/index.html"
    root = "../"
    tiles = "".join(
        f'<a class="tile" href="{s["slug"]}.html"><div class="tile-icon"><i class="fas {s["icon"]}"></i></div>'
        f'<h3>{e(s["short"])}</h3><p class="tile-meta">{len(s["companies"])} companies{sector_avg_text(s)}</p><p>{e(s["summary"])}</p></a>'
        for s in sorted(sectors, key=lambda s: -len(s["companies"])) if s["companies"])
    body = f"""{crumbs(root, [("Sectors", None)])}
<div class="page-title"><div><h1>Sectors</h1>
<p class="page-subtitle">Companies are grouped by their official GICS industry group. Each sector page explains what matters most for sustainability in that industry.</p></div></div>
<div class="grid">{tiles}</div>"""
    return rel, page(rel, "Sectors", body, current=rel)


def screens():
    rel = "screens.html"
    sections = []
    for label, desc in FLAG_TYPES.items():
        hits = [(c, f) for c in FULL for f in c["profile"].get("flags") or [] if f["label"] == label]
        rows = "".join(
            f'<tr><td><a href="companies/{c["slug"]}.html">{e(c["name"])}</a></td><td>{e(codes_text(c))}</td>'
            f'<td><span class="badge {LEVEL.get(f.get("level"), "partial")}">{e((f.get("level") or "").capitalize())}</span>{'<br><span class="badge yes" style="margin-top:4px">Expanding</span>' if f.get("expansion") else ''}</td><td>{e(f.get("note"))}</td></tr>'
            for c, f in hits)
        table = (f'<div class="table-wrap"><table><thead><tr><th>Company</th><th>Code</th><th>Exposure</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table></div>'
                 if hits else '<p class="missing">No researched companies flagged yet.</p>')
        sections.append(f'<section class="card" id="{FLAG_SLUG[label]}"><h2><i class="fas fa-flag"></i> {e(label)}</h2><p class="section-lede">{e(desc)}.</p>{table}</section>')
    body = f"""<div class="page-title"><div><h1>Flags</h1>
<p class="page-subtitle">Find companies involved in activities many people want to avoid. Only researched companies are screened, so a company missing from a list may simply not be researched yet.</p></div></div>
<nav class="toc">{"".join(f'<a href="#{FLAG_SLUG[k]}">{e(k)}</a>' for k in FLAG_TYPES)}</nav>
{"".join(sections)}"""
    return rel, page(rel, "Flags", body, current=rel)


def emissions():
    rel = "emissions.html"
    hits = sorted((c for c in companies if c.get("nger")), key=lambda c: c["nger"]["rank"])
    if not hits:
        body = """<div class="page-title"><div><h1>Emissions</h1>
<p class="page-subtitle">Official emissions data will appear here after the next data refresh.</p></div></div>"""
        return rel, page(rel, "Emissions", body)
    listed_s1 = sum(c["nger"]["scope1"] or 0 for c in hits)
    share = listed_s1 / NGER["total_scope1"] * 100 if NGER.get("total_scope1") else 0
    rows = "".join(
        f'<tr data-name="{e(c["name"].lower())}" data-sector="{SECTOR[c["sector"]]["slug"]}"><td>{c["nger"]["rank"]}</td>'
        f'<td><a href="companies/{c["slug"]}.html">{e(c["name"])}</a><span class="row-code">{e(codes_text(c))}</span></td>'
        f'<td>{e(SECTOR[c["sector"]]["short"])}</td><td class="num">{(c["nger"]["scope1"] or 0):,}</td><td class="num">{(c["nger"]["scope2"] or 0):,}</td>'
        f'<td>{rating_cell(c)}</td></tr>' for c in hits)
    ref = nger_ref()
    body = f"""<div class="page-title"><div><h1>Emissions</h1>
<p class="page-subtitle">Greenhouse gas emissions that listed companies reported to the Australian Government for {e(NGER["year"])}, largest first.</p></div></div>
<div class="grid stats">
  <div class="tile"><p class="stat-number">{len(hits)}</p><p class="tile-meta">listed companies reported</p></div>
  <div class="tile"><p class="stat-number">{share:.0f}%</p><p class="tile-meta">of all reported direct emissions</p></div>
  <div class="tile"><p class="stat-number">{NGER["reporters"]}</p><p class="tile-meta">reporting groups in total, listed or not</p></div>
</div>
<section class="card">
  <div class="controls"><input type="search" id="em-filter" class="control grow" placeholder="Filter by name or code" aria-label="Filter by name or code"></div>
  <div class="table-wrap"><table class="em-table"><thead><tr><th>Rank</th><th>Company</th><th>Sector</th><th class="num">Scope 1 (t)</th><th class="num">Scope 2 (t)</th><th>Rating</th></tr></thead>
  <tbody id="em-body">{rows}</tbody></table></div>
  <p class="small-note">Rank is among all {NGER["reporters"]} reporting groups by scope 1 plus scope 2. Scope 1 is direct emissions, such as burning fuel. Scope 2 is emissions from the electricity a company buys.
  Figures cover Australian operations only and leave out emissions from products sold. Companies under the reporting threshold, mostly smaller or office-based businesses, are not listed.</p>
</section>
<section class="card"><h2>Source</h2><ul class="references">{reference(ref, 1)}</ul></section>
<script>
(function(){{var q=document.getElementById("em-filter"),rows=[].slice.call(document.querySelectorAll("#em-body tr"));
q.addEventListener("input",function(){{var t=q.value.trim().toLowerCase();rows.forEach(function(r){{r.style.display=!t||r.textContent.toLowerCase().indexOf(t)>-1?"":"none";}});}});}})();
</script>"""
    return rel, page(rel, "Emissions", body, current=rel, description="Official greenhouse gas emissions reported by listed Australian companies.")


def directory():
    rel = "directory.html"
    options = "".join(f'<option value="{s["slug"]}">{e(s["short"])} ({len(s["companies"])})</option>'
                      for s in sorted(sectors, key=lambda s: s["short"]) if s["companies"])
    flag_opts = "".join(f'<option value="{FLAG_SLUG[k]}">{e(k)}</option>' for k in FLAG_TYPES)
    sel = 'class="control"'
    body = f"""<div class="page-title"><div><h1>Directory</h1>
<p class="page-subtitle">Every company listed on the ASX, NZX, NSX, PNGX and SPX, plus researched private businesses. {len(companies):,} entries, {len(FULL)} with full profiles.</p></div></div>
<section class="card">
  <div class="controls">
    <input type="search" id="dir-filter" class="control grow" placeholder="Filter by name or code" aria-label="Filter by name or code">
    <select id="dir-sector" aria-label="Filter by sector" {sel}><option value="">All sectors</option>{options}</select>
    <select id="dir-flag" aria-label="Filter by flag" {sel}><option value="">Any flags</option>{flag_opts}</select>
    <select id="dir-index" aria-label="Filter by size" {sel}><option value="">All sizes</option><option value="20">ASX 20</option><option value="50">ASX 50</option><option value="100">ASX 100</option><option value="200">ASX 200</option></select>
    <select id="dir-sort" aria-label="Sort by" {sel}><option value="name">Sort: name</option><option value="best">Sort: best rated</option><option value="worst">Sort: lowest rated</option></select>
    <label class="check"><input type="checkbox" id="dir-full"> Full profiles only</label>
  </div>
  <p class="small-note" id="dir-count" style="margin-top:.8rem"></p>
  <div class="table-wrap"><table class="dir-table">{TABLE_HEAD}
  <tbody id="dir-body">{company_rows(companies, "")}</tbody></table></div>
</section>
<script>
(function(){{
  var q=document.getElementById("dir-filter"),s=document.getElementById("dir-sector"),fl=document.getElementById("dir-flag"),
      ix=document.getElementById("dir-index"),f=document.getElementById("dir-full"),
      rows=[].slice.call(document.querySelectorAll("#dir-body tr")),n=document.getElementById("dir-count");
  var rank={{"20":1,"50":2,"100":3,"200":4,"300":5}};
  function run(){{var t=q.value.trim().toLowerCase(),sv=s.value,fv=f.checked,flv=fl.value,iv=ix.value,shown=0;
    rows.forEach(function(r){{var ri=rank[r.dataset.index]||9;
      var ok=(!t||r.dataset.name.indexOf(t)>-1)&&(!sv||r.dataset.sector===sv)&&(!fv||r.dataset.full==="1")
        &&(!flv||(" "+r.dataset.flags+" ").indexOf(" "+flv+" ")>-1)&&(!iv||ri<=rank[iv]);
      r.style.display=ok?"":"none";if(ok)shown++;}});
    n.textContent="Showing "+shown.toLocaleString()+" of "+rows.length.toLocaleString()+" companies";}}
  var so=document.getElementById("dir-sort"),body=document.getElementById("dir-body");
  function sortRows(){{var v=so.value;var sorted=rows.slice().sort(function(a,b){{
      if(v!=="name"){{var d=(+b.dataset.grade)-(+a.dataset.grade);if(v==="worst"){{d=((+a.dataset.grade)||9)-((+b.dataset.grade)||9);}}if(d)return d;}}
      return a.dataset.name.localeCompare(b.dataset.name);}});
    sorted.forEach(function(r){{body.appendChild(r);}});}}
  so.addEventListener("change",function(){{sortRows();if(so.value!=="name"&&!f.checked){{f.checked=true;}}run();}});
  [q,s,f,fl,ix].forEach(function(el){{el.addEventListener("input",run);el.addEventListener("change",run);}});
  try{{var p=new URLSearchParams(location.search);if(p.get("sector"))s.value=p.get("sector");if(p.get("flag"))fl.value=p.get("flag");
    if(p.get("index"))ix.value=p.get("index");if(p.get("full"))f.checked=true;if(p.get("sort")){{so.value=p.get("sort");f.checked=true;sortRows();}}}}catch(_){{}}
  run();
}})();
</script>"""
    return rel, page(rel, "Directory", body, current=rel)


def home():
    rel = "index.html"
    listed = sum(1 for c in companies if not c["private"])
    order = lambda c: (-(c["reviewed"] or datetime.date.min).toordinal(), INDEX_NAMES.index(c["index"]) if c["index"] else 9, c["name"])
    recent = sorted(FULL, key=order)[:6]
    tiles = "".join(company_tile(c, "") for c in recent)
    top = sorted((s for s in sectors if s["companies"]), key=lambda s: -len(s["companies"]))[:8]
    sector_tiles = "".join(
        f'<a class="tile" href="sectors/{s["slug"]}.html"><div class="tile-icon"><i class="fas {s["icon"]}"></i></div>'
        f'<h3>{e(s["short"])}</h3><p class="tile-meta">{len(s["companies"])} companies</p></a>' for s in top)
    body = f"""<section class="hero">
  <p class="eyebrow">Australia, New Zealand and the Pacific</p>
  <h1>Know what you're<br>really supporting.</h1>
  <p class="lede">Plain-English sustainability profiles of every listed company in Oceania. Ratings, flags and sources, without the marketing.</p>
  {search_box()}
</section>
<div class="grid stats">
  <div class="tile"><p class="stat-number">{listed:,}</p><p class="tile-meta">listed companies covered</p></div>
  <div class="tile"><p class="stat-number">{len(FULL)}</p><p class="tile-meta">full researched profiles</p></div>
  <div class="tile"><p class="stat-number">{len(FLAG_TYPES)}</p><p class="tile-meta">screens for coal, gambling and more</p></div>
</div>
<h2 class="section-title">Recently updated</h2>
<p class="section-lede">The newest and most recently reviewed profiles, researched in depth and rated A to E, with every claim linked to its source.
  <a href="directory.html?full=1">See all {len(FULL)} full profiles ›</a></p>
<div class="grid">{tiles}</div>
<div class="grid" style="margin-top:22px">
  <a class="tile" href="screener.html"><div class="tile-icon"><i class="fas fa-filter"></i></div><h3>Screener</h3><p>Find companies that match your values: minimum ratings, activities to avoid, sector and size.</p><span class="tile-link">Open the screener ›</span></a>
  <a class="tile" href="compare.html"><div class="tile-icon"><i class="fas fa-code-compare"></i></div><h3>Compare companies</h3><p>Put up to three companies side by side.</p><span class="tile-link">Compare ›</span></a>
  <a class="tile" href="screens.html"><div class="tile-icon"><i class="fas fa-flag"></i></div><h3>Flags</h3><p>See which researched companies are involved in coal, gambling, weapons and more.</p><span class="tile-link">See flags ›</span></a>
</div>
<div class="grid" style="margin-top:22px">
  <a class="tile" href="emissions.html"><h3>Emissions</h3><p>Official greenhouse gas figures that listed companies report to the Australian Government, ranked largest first.</p><span class="tile-link">See emissions ›</span></a>
  <a class="tile" href="about_us.html#ratings"><h3>How we rate</h3><p>What each grade means, how the four areas are weighted and when a rating is capped.</p><span class="tile-link">Read the method ›</span></a>
  <a class="tile" href="downloads/companies.csv"><h3>Download the data</h3><p>Every company, rating, flag and emissions figure as a spreadsheet, free to use with credit.</p><span class="tile-link">Download CSV ›</span></a>
</div>
<h2 class="section-title">Browse by sector</h2>
<p class="section-lede">Every company, grouped by industry, with what matters most in each. <a href="sectors/index.html">All sectors ›</a></p>
<div class="grid">{sector_tiles}</div>
<section class="card" style="margin-top:64px">
  <h2><i class="fas fa-route"></i> How to read a profile</h2>
  <ul>
    <li><strong>Rating:</strong> an overall grade from A (best) to E (worst), built from climate, environment, people and governance. <a href="about_us.html#ratings">How ratings work</a>.</li>
    <li><strong>Full profile:</strong> a short summary, strengths and concerns, flags, climate targets and governance, with numbered sources.</li>
    <li><strong>Basic listing:</strong> every other listed company, with its exchange description and what to look for in its sector.</li>
    <li><strong>Flags:</strong> lists of researched companies involved in coal, gambling, weapons and other activities. <a href="screens.html">See flags</a>.</li>
    <li><strong>Screener:</strong> filter every company by rating, activities to avoid, sector, size and exchange. <a href="screener.html">Open the screener</a>.</li>
  </ul>
</section>"""
    return rel, page(rel, SITE_NAME, body, current=rel, search=False)


def about():
    rel = "about_us.html"
    excluded = sum(1 for _ in csv.DictReader(open(os.path.join(DATA, "listings", "excluded.csv"), encoding="utf-8")))
    grade_rows = "".join(f"<tr><td>{grade_badge(g, 'small')}</td><td>{e(t)}</td></tr>" for g, t in [
        ("A", "Leading. Credible, verified commitments and strong performance, with no serious unresolved issues."),
        ("B", "Good. Clear commitments and evidence of progress, with some gaps."),
        ("C", "Mixed. Real efforts alongside significant problems, or limited evidence either way."),
        ("D", "Poor. Weak or vague commitments with material negative impacts."),
        ("E", "Very poor. Serious harm, expansion of harmful activities or misconduct, with little to offset it."),
    ])
    pillar_rows = "".join(f"<tr><td><strong>{e(n)}</strong></td><td>{e(t)}</td></tr>" for n, t in [
        ("Climate", "Emissions, whether targets cover scope 1, 2 and 3, interim targets, credibility of the plan, fossil fuel exposure and reliance on offsets."),
        ("Environment", "Pollution, waste, water, land, biodiversity and product impacts other than climate."),
        ("People and society", "Workers and supply chains, customers, product harm (for example gambling or alcohol), communities and First Nations rights."),
        ("Governance", "Board independence, executive pay, shareholder rights, transparency, misconduct and the ISS governance score."),
    ])
    body = f"""<div class="page-title"><div><h1>About</h1>
<p class="page-subtitle">A free, open source database that shows how companies in Australia, New Zealand and the Pacific affect people and the planet, based on evidence rather than branding.</p></div></div>
<section class="card">
  <h2><i class="fas fa-seedling"></i> What sustainability means here</h2>
  <p>Sustainability is treated as the overlap of environmental impact, social responsibility and long-term economic resilience. Profiles focus on what a business actually does, not what it claims in marketing.</p>
</section>
<section class="card" id="ratings">
  <h2><i class="fas fa-star-half-stroke"></i> How ratings work</h2>
  <p>Each researched company gets a grade from A to E in four areas. The overall rating is the average of the four, rounded to the nearest grade.</p>
  <div class="table-wrap"><table><tbody>{pillar_rows}</tbody></table></div>
  <h3>What each grade means</h3>
  <div class="table-wrap"><table><tbody>{grade_rows}</tbody></table></div>
  <h3>Cap for harmful activities</h3>
  <p>A company with high exposure to thermal coal, oil and gas, gambling, tobacco, or weapons and defence cannot score above D overall, however well it does elsewhere.</p>
  <p class="small-note">Ratings are a judgement based on the sources listed in each profile. They are reviewed whenever a profile is updated, and every profile shows the date it was last reviewed.</p>
  <h3>Our evidence rules</h3>
  <ul>
    <li><strong>Public information only.</strong> Every claim links to a numbered source anyone can open. Claims without a source cannot be published.</li>
    <li><strong>Actions over words.</strong> Vague statements and future intentions do not earn credit, except when we judge the quality of a target.</li>
    <li><strong>Our own judgements are labelled.</strong> Where a point is our reading of the evidence rather than a reported fact, it is marked "Our assessment".</li>
    <li><strong>Corrections are welcome.</strong> Every page has a link to suggest a correction, with a source.</li>
  </ul>
</section>
<section class="card" id="target-check">
  <h2>Climate target check</h2>
  <p>A target is only as good as what it covers. Each profile checks the company's climate target against four widely used principles for credible net zero targets:</p>
  <div class="table-wrap"><table><tbody>{"".join(f"<tr><td><strong>{e(l)}</strong></td><td>{e(h)}</td></tr>" for _, l, h in TARGET_CHECKS)}</tbody></table></div>
  <p>Each "Yes" scores 1 and each "Partly" scores half. 3.5 or more is <strong>Strong</strong>, 2 to 3 is <strong>Partial</strong>, below 2 is <strong>Weak</strong>, and no target at all is <strong>No target</strong>. We also note when a target relies on carbon offsets or "net" accounting.</p>
  <p>The check looks at what a company has promised. Its progress shows in the climate points and in the official emissions figures, so you can see both the promise and the results.</p>
  <p class="small-note">Principles drawn from the Climateworks Centre's best practice principles for corporate net zero targets: <a href="{CHECKWORKS_URL}" rel="noopener" target="_blank">Monash Lens (2021)</a>.</p>
</section>
<section class="card" id="other-data">
  <h2>Other data we use</h2>
  <ul>
    <li><strong>Official emissions:</strong> scope 1 and 2 emissions that companies report to the Clean Energy Regulator under the National Greenhouse and Energy Reporting Scheme, updated each year. See the <a href="emissions.html">Emissions</a> page.</li>
    <li><strong>Climate lobbying:</strong> where available, the InfluenceMap performance band, from A (strongly supports climate policy) to F (strongly opposes it). Lobbying can undo a company's own targets.</li>
    <li><strong>Fossil fuel expansion:</strong> a flag is marked "Expanding" when a company is named on a recognised list of companies with major new coal, oil or gas plans, such as Market Forces' Fossil Fuel Expansion Index.</li>
    <li><strong>Governance scores:</strong> ISS Governance QualityScores, where published.</li>
  </ul>
  <p>We link to other trusted tools on every company page under "Check it yourself", including gender pay gaps from the Workplace Gender Equality Agency and the Modern Slavery Register.</p>
</section>
<section class="card">
  <h2><i class="fas fa-list-check"></i> How profiles work</h2>
  <ul>
    <li><strong>In short:</strong> two or three sentences on what matters most.</li>
    <li><strong>Rating:</strong> the overall grade and the four area grades, with a reason.</li>
    <li><strong>Key facts:</strong> listing, sector, headquarters, size, climate target and governance score.</li>
    <li><strong>Strengths and concerns:</strong> the main positives and problems, side by side.</li>
    <li><strong>Flags:</strong> involvement in screened activities, also listed on the <a href="screens.html">Flags</a> page and usable in the <a href="screener.html">Screener</a>.</li>
    <li><strong>Sources:</strong> numbered references in APA 7th style. A number after a claim, like [2], links to its source.</li>
  </ul>
  <p>Where information has not been found, the profile says <em>Not yet recorded</em> rather than guessing.</p>
</section>
<section class="card">
  <h2><i class="fas fa-database"></i> Where the company list comes from</h2>
  <ul>
    <li>The official ASX list of listed companies (as at {ASX_LIST_DATE}), refreshed automatically each month, with descriptions, websites and addresses from each company's ASX listing.</li>
    <li>The NZX Main Board ({NZX_LIST_DATE}), the National Stock Exchange of Australia (NSX), PNGX Markets and the South Pacific Stock Exchange in Fiji ({PACIFIC_LIST_DATE}).</li>
    <li>Sectors use the GICS industry group published by the ASX. Companies on other exchanges were assigned a group based on their main business.</li>
    <li>Companies listed on more than one exchange have a single page showing every code.</li>
    <li>{excluded} securities that are not operating companies (ETFs, bond and note issuers, securitisation trusts and government borrowers) are left out.</li>
  </ul>
</section>
<section class="card" id="downloads">
  <h2><i class="fas fa-download"></i> Download the data</h2>
  <p>The whole database is free to download: every company, its codes, sector, headquarters, index, rating and flags. Please credit the Sustainability Database if you use it.</p>
  <p><a class="pill" href="downloads/companies.csv" download>Download CSV</a> &nbsp; <a class="pill" href="downloads/companies.json" download>Download JSON</a></p>
  <p class="small-note">Updated every time the site is rebuilt. Exchange descriptions are not included because they belong to the exchanges.</p>
</section>
<section class="card" id="standards">
  <h2><i class="fas fa-shield-halved"></i> Quality checks</h2>
  <ul>
    <li><strong>Every claim has a source.</strong> The site will not build if a summary, rating reason, strength, concern or climate point in a full profile has no numbered source.</li>
    <li><strong>Our assessment.</strong> A few points are judgements by this database rather than facts from a source, such as noting that a company publishes no data. These are labelled <span class="assessment">Our assessment</span>.</li>
    <li><strong>Links are checked monthly.</strong> Sources that stop working are marked on the profile until they are replaced.</li>
    <li><strong>Profiles older than a year</strong> show a notice that some details may be out of date.</li>
  </ul>
</section>
<section class="card">
  <h2><i class="fas fa-code-branch"></i> Contributing and corrections</h2>
  <p>The database is maintained on <a href="https://github.com/{REPO}">GitHub</a>. Profiles are plain data files, so corrections and new research can be added and tracked in the open. Every company page has a <strong>Suggest a correction</strong> link that opens a pre-filled report. Nothing here is financial advice.</p>
</section>"""
    return rel, page(rel, "About", body, current=rel)


def frameworks():
    rel = "frameworks.html"
    items = [
        ("UN Sustainable Development Goals (SDGs)", "fa-bullseye", "Global goals", "17 goals and 169 targets to reach by 2030, agreed by the United Nations. Companies, governments and NGOs map their strategies and impacts against them. A reference framework, used alongside reporting standards rather than instead of them."),
        ("Global Reporting Initiative (GRI)", "fa-file-lines", "Reporting standard", "Broad accountability to all stakeholders. Covers economic (anti-corruption, indirect impacts), environmental (emissions, water, waste, biodiversity) and social (labour, human rights, diversity, community) topics, with topic-specific standards."),
        ("ISSB and AASB S1 / S2", "fa-scale-balanced", "Reporting standard", "The International Sustainability Standards Board sets the global baseline for investor-focused disclosure, consolidating SASB, TCFD and Integrated Reporting. IFRS S1 covers general sustainability risks; IFRS S2 covers climate. Australia's AASB S2 makes climate reporting mandatory for large entities, phased in from 2025."),
        ("SASB Standards", "fa-industry", "Reporting standard", "Industry-specific metrics across 77 industries, linking sustainability topics to financial performance. Now maintained by the ISSB under the IFRS Foundation."),
        ("TCFD", "fa-temperature-half", "Reporting framework", "The Task Force on Climate-related Financial Disclosures set out governance, strategy, risk management, and metrics and targets for climate reporting. Its recommendations now live on inside IFRS S2."),
        ("CDP", "fa-cloud", "Disclosure system", "Companies, cities and investors complete detailed questionnaires on climate (scope 1, 2 and 3 emissions, energy, risks), water security and forests, and receive a score from A to D. Environment-focused and driven by investor and customer requests."),
        ("ISO standards", "fa-certificate", "Certification", "Management system standards: ISO 14001 (environmental management), ISO 26000 (social responsibility guidance) and ISO 50001 (energy management). They certify processes and systems, not outcomes."),
        ("ESG", "fa-layer-group", "Assessment approach", "Environmental, Social and Governance factors used mainly by investors. Ratings agencies such as MSCI and Sustainalytics score companies, and ESG data feeds into SASB and ISSB reporting."),
        ("Triple bottom line", "fa-shapes", "Model", "People, planet, profit. Expands business performance beyond profit to include social and environmental results, giving a more complete view of an organisation."),
        ("Other useful models", "fa-lightbulb", "Model", "Circular economy, natural capital, shared value, stakeholder theory (accounting for the interests of everyone a business affects) and theory of change."),
    ]
    cards = "".join(
        f'<section class="card"><h2><i class="fas {icon}"></i> {e(name)}</h2><p class="small-note" style="margin-top:-.4rem">{e(kind)}</p><p>{e(text)}</p></section>'
        for name, icon, kind, text in items)
    body = f"""<div class="page-title"><div><h1>Frameworks</h1>
<p class="page-subtitle">The standards and models companies use to report on sustainability, and what each one actually measures.</p></div></div>
{cards}"""
    return rel, page(rel, "Frameworks", body, current=rel)


SCREENER_PRESETS = [
    ("Ethical starter", "Rated B or better, with no fossil fuels, gambling, tobacco or weapons",
     {"min": "B", "avoid": ["thermal-coal", "oil-and-gas", "gambling", "tobacco", "weapons-and-defence"], "level": "any"}),
    ("Climate leaders", "Climate rated A or B", {"climate": "B"}),
    ("Fossil free", "No involvement in coal, oil and gas or fossil fuel finance",
     {"avoid": ["thermal-coal", "oil-and-gas", "fossil-fuel-finance"], "level": "any"}),
    ("Good governance", "Governance rated A or B", {"governance": "B"}),
    ("Lowest rated", "Rated D or E overall", {"max": "D", "sort": "grade-asc"}),
]


def screener():
    rel = "screener.html"
    rows = []
    for c in companies:
        p = c["profile"] or {}
        if p.get("example"):
            continue
        ex = [x for x, code in (("ASX", c["asx"]), ("NZX", c["nzx"])) if code]
        if c.get("other"):
            ex.append(c["other"].split(":")[0])
        if c["private"]:
            ex.append("Private")
        r = p.get("rating") or {}
        rows.append({
            "n": c["name"], "s": c["slug"], "c": codes_text(c), "x": ex,
            "sec": SECTOR[c["sector"]]["slug"], "i": INDEX_SHORT.get(c["index"], ""),
            "g": c["rating"]["overall"] if c["rating"] else "", "cap": 1 if c["rating"] and c["rating"]["capped"] else 0,
            "p": [r.get(k, "") for k, _ in PILLARS] if c["rating"] else [],
            "f": [[FLAG_SLUG[f["label"]], f.get("level", "")] for f in p.get("flags") or []],
            "r": 1 if p else 0,
        })
    sector_names = {s["slug"]: s["short"] for s in sectors}
    sector_opts = "".join(f'<option value="{s["slug"]}">{e(s["short"])}</option>' for s in sorted(sectors, key=lambda s: s["short"]) if s["companies"])
    grade_opts = lambda label: f'<option value="">{label}</option>' + "".join(f'<option value="{g}">{g}{"" if g == "A" else " or better"}</option>' for g in "ABCD")
    pillar_selects = "".join(
        f'<label class="field"><span>{e(label)}</span><select class="control" id="sc-{k}">{grade_opts("Any")}</select></label>'
        for k, label in PILLARS)
    flag_checks = "".join(
        f'<label class="check"><input type="checkbox" name="avoid" value="{FLAG_SLUG[k]}"> {e(k)}</label>' for k in FLAG_TYPES)
    presets = "".join(f'<button type="button" class="chip-btn" data-preset="{i}" title="{e(d)}">{e(n)}</button>'
                      for i, (n, d, _) in enumerate(SCREENER_PRESETS))
    body = f"""<div class="page-title"><div><h1>Screener</h1>
<p class="page-subtitle">Find companies that match your values. Set minimum ratings, choose activities to avoid, and narrow by sector, size and exchange.</p></div></div>
<section class="card" aria-labelledby="sc-filters-h">
  <h2 id="sc-filters-h" class="sr-only">Filters</h2>
  <div class="preset-row"><span class="small-note">Quick start:</span> {presets} <button type="button" class="chip-btn ghost" id="sc-reset">Clear all</button> <a class="jump-link" href="#sc-results-h">Jump to results ›</a></div>
  <div class="screener-grid">
    <fieldset><legend>Ratings</legend>
      <label class="field"><span>Overall</span><select class="control" id="sc-min">{grade_opts("Any")}<option value="max-D">D or E only</option></select></label>
      {pillar_selects}
    </fieldset>
    <fieldset><legend>Avoid these activities</legend>
      <div class="check-grid">{flag_checks}</div>
      <label class="field" style="margin-top:.6rem"><span>Count as involved when exposure is</span>
        <select class="control" id="sc-level"><option value="any">Any level</option><option value="medium">Medium or high</option><option value="high">High only</option></select></label>
    </fieldset>
    <fieldset><legend>Company</legend>
      <label class="field"><span>Name or code</span><input type="search" class="control" id="sc-q" placeholder="For example BHP or bank"></label>
      <label class="field"><span>Sector</span><select class="control" id="sc-sector"><option value="">All sectors</option>{sector_opts}</select></label>
      <label class="field"><span>Size</span><select class="control" id="sc-index"><option value="">All sizes</option><option value="20">ASX 20</option><option value="50">ASX 50</option><option value="100">ASX 100</option><option value="200">ASX 200</option><option value="300">ASX 300</option></select></label>
      <label class="field"><span>Exchange</span><select class="control" id="sc-ex"><option value="">Any exchange</option><option>ASX</option><option>NZX</option><option>NSX</option><option>PNGX</option><option>SPX</option><option value="Private">Private companies</option></select></label>
      <label class="check"><input type="checkbox" id="sc-rated" checked> Researched companies only</label>
    </fieldset>
  </div>
</section>
<section class="card" aria-labelledby="sc-results-h">
  <div class="results-head"><h2 id="sc-results-h" style="margin:0">Results</h2>
    <p id="sc-count" class="small-note" aria-live="polite" style="margin:0"></p>
    <span class="grow"></span>
    <button type="button" class="chip-btn" id="sc-copy">Copy link</button>
    <button type="button" class="chip-btn" id="sc-csv">Download results</button></div>
  <p class="small-note" id="sc-note"></p>
  <div class="table-wrap"><table class="screener-table">
    <thead><tr><th><button type="button" data-k="name">Company</button></th><th>Code</th><th><button type="button" data-k="sector">Sector</button></th>
    <th><button type="button" data-k="grade">Overall</button></th>{"".join(f'<th class="pillar"><button type="button" data-k="p{i}" title="{e(l)}">{e(l.split()[0])}</button></th>' for i, (_, l) in enumerate(PILLARS))}<th>Flags</th></tr></thead>
    <tbody id="sc-body"></tbody></table></div>
  <p class="small-note" style="margin-top:1rem">Only researched companies have ratings and flags. Unresearched companies can only be screened by name, sector, size and exchange,
  so an unresearched company passing an "avoid" filter does not mean it is free of that activity. <a href="about_us.html#ratings">How ratings work</a>.</p>
</section>
<script>
(function(){{
  var D={json.dumps(rows, ensure_ascii=False, separators=(",", ":"))};
  var SEC={json.dumps(sector_names, ensure_ascii=False, separators=(",", ":"))};
  var FL={json.dumps({FLAG_SLUG[k]: k for k in FLAG_TYPES}, separators=(",", ":"))};
  var PRE={json.dumps([x[2] for x in SCREENER_PRESETS], separators=(",", ":"))};
  var G="EDCBA", RANK={{"20":1,"50":2,"100":3,"200":4,"300":5}}, LV={{"low":1,"medium":2,"high":3}}, PK=["climate","environment","social","governance"];
  function $(id){{return document.getElementById(id);}}
  var el={{min:$("sc-min"),level:$("sc-level"),q:$("sc-q"),sector:$("sc-sector"),index:$("sc-index"),ex:$("sc-ex"),rated:$("sc-rated")}};
  PK.forEach(function(k){{el[k]=$("sc-"+k);}});
  var checks=[].slice.call(document.querySelectorAll('input[name="avoid"]'));
  var sortKey="grade",sortDir=-1,shown=[];
  function gnum(g){{return g?G.indexOf(g)+1:0;}}
  function esc(x){{var d=document.createElement("div");d.textContent=x==null?"":String(x);return d.innerHTML;}}
  function badge(g,cls){{return g?'<span class="grade small grade-'+g.toLowerCase()+'" title="Rating '+g+'">'+g+'</span>':'<span class="missing small-note">'+(cls||"")+'</span>';}}
  function state(){{var st={{}};["min","level","q","sector","index","ex"].concat(PK).forEach(function(k){{if(el[k].value&&!(k==="level"&&el[k].value==="any"))st[k]=el[k].value;}});
    var av=checks.filter(function(c){{return c.checked;}}).map(function(c){{return c.value;}});if(av.length)st.avoid=av.join(",");
    if(!el.rated.checked)st.all="1";if(!(sortKey==="grade"&&sortDir===-1))st.sort=sortKey+(sortDir<0?"-desc":"-asc");return st;}}
  function apply(st){{["min","level","q","sector","index","ex"].concat(PK).forEach(function(k){{el[k].value=st[k]||(k==="level"?"any":"");}});
    var av=(st.avoid||"").split(",");checks.forEach(function(c){{c.checked=av.indexOf(c.value)>-1;}});el.rated.checked=!st.all;
    if(st.sort){{var m=st.sort.match(/^(.*)-(asc|desc)$/);if(m){{sortKey=m[1];sortDir=m[2]==="asc"?1:-1;}}}}else{{sortKey="grade";sortDir=-1;}}}}
  function run(){{
    var q=el.q.value.trim().toLowerCase(),min=el.min.value,lvl={{any:1,medium:2,high:3}}[el.level.value],
        av=checks.filter(function(c){{return c.checked;}}).map(function(c){{return c.value;}}),ratingFilter=!!min||PK.some(function(k){{return el[k].value;}});
    shown=D.filter(function(c){{
      if(el.rated.checked&&!c.r)return false;
      if(q&&(c.n+" "+c.c).toLowerCase().indexOf(q)<0)return false;
      if(el.sector.value&&c.sec!==el.sector.value)return false;
      if(el.index.value&&!(RANK[c.i]&&RANK[c.i]<=RANK[el.index.value]))return false;
      if(el.ex.value&&c.x.indexOf(el.ex.value)<0)return false;
      if(ratingFilter&&!c.g)return false;
      if(min==="max-D"){{if(gnum(c.g)>2)return false;}}else if(min&&gnum(c.g)<gnum(min))return false;
      for(var i=0;i<4;i++){{var v=el[PK[i]].value;if(v&&gnum(c.p[i])<gnum(v))return false;}}
      for(var j=0;j<c.f.length;j++){{if(av.indexOf(c.f[j][0])>-1&&(LV[c.f[j][1]]||1)>=lvl)return false;}}
      return true;}});
    shown.sort(function(a,b){{var d=0;
      if(sortKey==="name")d=a.n.localeCompare(b.n);
      else if(sortKey==="sector")d=SEC[a.sec].localeCompare(SEC[b.sec]);
      else{{var x=sortKey==="grade"?a.g:a.p[+sortKey.slice(1)],y=sortKey==="grade"?b.g:b.p[+sortKey.slice(1)];
        if(!x||!y)return x===y?a.n.localeCompare(b.n):(x?-1:1);d=gnum(x)-gnum(y);}}
      return (d*sortDir)||a.n.localeCompare(b.n);}});
    var rated=shown.filter(function(c){{return c.g;}}).length;
    $("sc-count").textContent=shown.length.toLocaleString()+(shown.length===1?" company":" companies")+(rated&&rated<shown.length?" ("+rated+" rated)":"");
    $("sc-note").textContent=av.length&&!el.rated.checked?"Avoid filters can only remove researched companies.":"";
    var html=shown.slice(0,500).map(function(c){{
      return '<tr><td><a href="companies/'+c.s+'.html">'+esc(c.n)+'</a></td><td class="nowrap">'+esc(c.c).replace(/ · /g," ·<br>")+'</td><td><a href="sectors/'+c.sec+'.html">'+esc(SEC[c.sec])+'</a></td>'+
        '<td data-label="Overall">'+badge(c.g,"Not rated")+(c.cap?' <span class="small-note" title="Capped at D for high exposure to a harmful activity">capped</span>':'')+'</td>'+
        [0,1,2,3].map(function(i){{return '<td class="pillar" data-label="'+["Climate","Environment","People","Governance"][i]+'">'+badge(c.p[i],"none")+'</td>';}}).join("")+
        '<td>'+(c.f.length?c.f.map(function(f){{return '<span class="badge '+({{high:"yes",medium:"partial",low:"no"}}[f[1]]||"partial")+'">'+esc(FL[f[0]])+'</span>';}}).join(" "):(c.r?'<span class="missing small-note">None found</span>':''))+'</td></tr>';}}).join("");
    if(!shown.length)html='<tr><td colspan="9" class="missing">No companies match. Try loosening a filter.</td></tr>';
    if(shown.length>500)html+='<tr><td colspan="9" class="small-note">Showing the first 500. Narrow the filters or download the full results.</td></tr>';
    $("sc-body").innerHTML=html;
    [].forEach.call(document.querySelectorAll(".screener-table th button"),function(b){{var th=b.parentNode;
      if(b.dataset.k===sortKey)th.setAttribute("aria-sort",sortDir<0?"descending":"ascending");else th.removeAttribute("aria-sort");}});
    try{{var st=state(),qs=new URLSearchParams(st).toString();history.replaceState(null,"",qs?"?"+qs:location.pathname);}}catch(_){{}}
  }}
  [].forEach.call(document.querySelectorAll(".screener-table th button"),function(b){{b.addEventListener("click",function(){{
    var k=b.dataset.k;if(sortKey===k)sortDir=-sortDir;else{{sortKey=k;sortDir=(k==="name"||k==="sector")?1:-1;}}run();}});}});
  Object.keys(el).forEach(function(k){{el[k].addEventListener("input",run);el[k].addEventListener("change",run);}});
  checks.forEach(function(c){{c.addEventListener("change",run);}});
  [].forEach.call(document.querySelectorAll("[data-preset]"),function(b){{b.addEventListener("click",function(){{
    var p=PRE[+b.dataset.preset],st={{}};if(p.min)st.min=p.min;if(p.max)st.min="max-"+p.max;PK.forEach(function(k){{if(p[k])st[k]=p[k];}});
    if(p.avoid)st.avoid=p.avoid.join(",");if(p.level)st.level=p.level;if(p.sort)st.sort=p.sort==="grade-asc"?"grade-asc":p.sort;apply(st);run();}});}});
  $("sc-reset").addEventListener("click",function(){{apply({{}});run();}});
  $("sc-copy").addEventListener("click",function(){{var b=this;try{{navigator.clipboard.writeText(location.href).then(function(){{b.textContent="Link copied";setTimeout(function(){{b.textContent="Copy link";}},1600);}});}}catch(_){{}}}});
  $("sc-csv").addEventListener("click",function(){{
    var q=function(v){{v=v==null?"":String(v);return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}};
    var lines=[["Company","Codes","Sector","Overall","Climate","Environment","People and society","Governance","Flags","Profile"].join(",")].concat(shown.map(function(c){{
      return [c.n,c.c,SEC[c.sec],c.g,c.p[0],c.p[1],c.p[2],c.p[3],c.f.map(function(f){{return FL[f[0]]+" ("+f[1]+")";}}).join("; "),new URL("companies/"+c.s+".html",location.href).href].map(q).join(",");}}));
    var blob=new Blob(["\\ufeff"+lines.join("\\n")],{{type:"text/csv"}}),a=document.createElement("a");
    a.href=URL.createObjectURL(blob);a.download="screener-results.csv";document.body.appendChild(a);a.click();a.remove();}});
  try{{var init=Object.fromEntries(new URLSearchParams(location.search));if(Object.keys(init).length)apply(init);}}catch(_){{}}
  run();
}})();
</script>"""
    return rel, page(rel, "Screener", body, current=rel,
                     description="Screen every listed company in Australia, New Zealand and the Pacific by sustainability rating, activities to avoid, sector and size.")


def compare():
    rel = "compare.html"
    rated = sorted((c for c in FULL if c["rating"]), key=lambda c: c["name"].upper())
    data = {}
    for c in rated:
        p = c["profile"]
        r = p["rating"]
        data[c["slug"]] = {
            "name": c["name"], "codes": codes_text(c), "sector": SECTOR[c["sector"]]["short"],
            "sectorSlug": SECTOR[c["sector"]]["slug"], "overall": c["rating"]["overall"], "capped": c["rating"]["capped"],
            "grades": [r[k] for k, _ in PILLARS], "summary": plain(p["summary"]),
            "target": plain(p["climate"].get("target")) or "Not yet recorded",
            "flags": [f'{f["label"]} ({f.get("level", "")})' for f in p.get("flags") or []],
            "strengths": len(p.get("strengths") or []), "concerns": len(p.get("concerns") or []),
            "hq": p.get("headquarters") or c["hq"], "employees": p.get("employees") or "",
            "index": c["index"], "reviewed": p.get("last_reviewed", ""),
            "check": (target_score(p["climate"].get("check")) or {}).get("label", ""),
            "em": ((c["nger"]["scope1"] or 0) + (c["nger"]["scope2"] or 0)) if c.get("nger") else None,
            "lobby": plain(p.get("lobbying")) if p.get("lobbying") else "",
        }
    opts = "".join(f'<option value="{c["slug"]}">{e(c["name"])}</option>' for c in rated)
    selects = "".join(
        f'<select class="control grow" id="cmp-{i}" aria-label="Company {i + 1}"><option value="">{"Choose a company" if i < 2 else "Add a third (optional)"}</option>{opts}</select>'
        for i in range(3))
    pillar_labels = json.dumps([label for _, label in PILLARS])
    body = f"""<div class="page-title"><div><h1>Compare</h1>
<p class="page-subtitle">Put up to three rated companies side by side. Only companies with a full, rated profile can be compared.</p></div></div>
<section class="card">
  <div class="controls compare-controls">{selects}</div>
  <div class="table-wrap" style="margin-top:1rem"><table class="compare-table" id="cmp-table"></table></div>
  <p class="small-note" id="cmp-note"></p>
</section>
<script>
(function(){{
  var D={json.dumps(data, ensure_ascii=False, separators=(",", ":"))},P={pillar_labels};
  var sel=[0,1,2].map(function(i){{return document.getElementById("cmp-"+i);}}),t=document.getElementById("cmp-table");
  function esc(x){{var d=document.createElement("div");d.textContent=x==null?"":String(x);return d.innerHTML;}}
  function badge(g,big){{return '<span class="grade grade-'+g.toLowerCase()+(big?' large':' small')+'" title="Rating '+g+'">'+g+'</span>';}}
  function draw(){{
    var cs=sel.map(function(s){{return s.value;}}).filter(Boolean),seen={{}};cs=cs.filter(function(x){{if(seen[x])return false;seen[x]=1;return true;}});
    if(!cs.length){{t.innerHTML="";document.getElementById("cmp-note").textContent="Choose at least one company.";return;}}
    document.getElementById("cmp-note").textContent="";
    var rows=[["", function(c,s){{return '<a href="companies/'+s+'.html"><strong>'+esc(c.name)+'</strong></a><br><span class="small-note">'+esc(c.codes)+'</span>';}}],
      ["Overall rating",function(c){{return badge(c.overall,true)+(c.capped?'<br><span class="small-note">Capped at D</span>':'');}}]];
    P.forEach(function(l,i){{rows.push([l,function(c){{return badge(c.grades[i]);}}]);}});
    rows=rows.concat([["Sector",function(c){{return '<a href="sectors/'+c.sectorSlug+'.html">'+esc(c.sector)+'</a>';}}],
      ["In short",function(c){{return esc(c.summary);}}],["Climate target",function(c){{return esc(c.target);}}],
      ["Target check",function(c){{return esc(c.check)||'<span class="missing">Not checked</span>';}}],
      ["Reported emissions (Australia)",function(c){{return c.em==null?'<span class="missing">Not reported</span>':esc(c.em.toLocaleString())+" t";}}],
      ["Climate lobbying",function(c){{return esc(c.lobby)||'<span class="missing">Not assessed</span>';}}],
      ["Flags",function(c){{return c.flags.length?esc(c.flags.join(", ")):'<span class="missing">None found</span>';}}],
      ["Strengths and concerns",function(c){{function n(k,w){{return k+" "+w+(k===1?"":"s");}}return n(c.strengths,"strength")+", "+n(c.concerns,"concern");}}],
      ["Headquarters",function(c){{return esc(c.hq)||'<span class="missing">Not yet recorded</span>';}}],
      ["Employees",function(c){{return esc(c.employees)||'<span class="missing">Not yet recorded</span>';}}],
      ["Index",function(c){{return esc(c.index)||'<span class="missing">Not in the S&amp;P/ASX 300</span>';}}],
      ["Last reviewed",function(c){{return esc(c.reviewed);}}]]);
    t.innerHTML="<tbody>"+rows.map(function(r,i){{return "<tr>"+(i===0?'<td></td>':'<th scope="row">'+r[0]+'</th>')+cs.map(function(s){{return (i===0?'<th scope="col">':"<td>")+r[1](D[s],s)+(i===0?"</th>":"</td>");}}).join("")+"</tr>";}}).join("")+"</tbody>";
    try{{history.replaceState(null,"","?"+cs.map(function(s,i){{return "abc"[i]+"="+s;}}).join("&"));}}catch(_){{}}
  }}
  var q={{}};try{{q=Object.fromEntries(new URLSearchParams(location.search));}}catch(_){{}}
  var start=[q.a,q.b,q.c];if(!q.a&&!q.b){{start=["coles-group","woolworths-group"];}}
  sel.forEach(function(s,i){{if(start[i]&&D[start[i]])s.value=start[i];s.addEventListener("change",draw);}});
  draw();
}})();
</script>"""
    return rel, page(rel, "Compare companies", body, current=rel,
                     description="Compare the sustainability ratings of companies in Australia, New Zealand and the Pacific side by side.")


DOWNLOAD_FIELDS = ["slug", "name", "asx_code", "nzx_code", "other_codes", "sector", "headquarters", "website", "index",
                   "profile", "overall_rating", "climate", "environment", "social", "governance", "rating_capped",
                   "flags", "target_check", "climate_lobbying", "nger_scope1_t", "nger_scope2_t", "nger_year", "last_reviewed", "url"]


def downloads():
    """Write the database as CSV and JSON. Exchange descriptions are left out because they belong to the exchanges."""
    rows = []
    for c in companies:
        if (c["profile"] or {}).get("example"):
            continue
        p = c["profile"] or {}
        r = p.get("rating") or {}
        rows.append({
            "slug": c["slug"], "name": c["name"], "asx_code": c["asx"], "nzx_code": c["nzx"], "other_codes": c.get("other", ""),
            "sector": SECTOR[c["sector"]]["short"], "headquarters": p.get("headquarters") or c["hq"],
            "website": p.get("website") or c["website"], "index": c["index"],
            "profile": "full" if p else ("private" if c["private"] else "basic"),
            "overall_rating": c["rating"]["overall"] if c["rating"] else "",
            "climate": r.get("climate", ""), "environment": r.get("environment", ""), "social": r.get("social", ""),
            "governance": r.get("governance", ""), "rating_capped": "yes" if c["rating"] and c["rating"]["capped"] else "",
            "flags": "; ".join(f'{f["label"]} ({f.get("level", "")})' for f in p.get("flags") or []),
            "target_check": (target_score((p.get("climate") or {}).get("check")) or {}).get("label", ""),
            "climate_lobbying": plain(p.get("lobbying")) if p.get("lobbying") else "",
            "nger_scope1_t": (c["nger"] or {}).get("scope1", "") if c["nger"] else "",
            "nger_scope2_t": (c["nger"] or {}).get("scope2", "") if c["nger"] else "",
            "nger_year": NGER.get("year", "") if c["nger"] else "",
            "last_reviewed": p.get("last_reviewed", ""), "url": f"{SITE_URL}companies/{c['slug']}.html",
        })
    os.makedirs(os.path.join(ROOT, "downloads"), exist_ok=True)
    with open(os.path.join(ROOT, "downloads", "companies.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=DOWNLOAD_FIELDS)
        w.writeheader()
        w.writerows(rows)
    meta = {"name": SITE_NAME, "source": SITE_URL, "generated": TODAY.isoformat(), "asx_list_date": ASX_LIST_DATE,
            "licence": "Free to use with credit to the Sustainability Database. Not financial advice.",
            "rating_scale": "A (best) to E (worst). Overall is the average of four areas, capped at D for high exposure to "
                            + ", ".join(sorted(CAP_FLAGS)).lower() + ".",
            "companies": rows}
    write("downloads/companies.json", json.dumps(meta, ensure_ascii=False, indent=1))
    return len(rows)


def sitemap(rels):
    urls = []
    for rel in rels:
        if rel.startswith("companies/"):
            c = BY_SLUG.get(rel[len("companies/"):-5])
            if c and not c["profile"]:
                prio, mod = "0.4", None
            else:
                prio, mod = "0.8", (c["reviewed"] if c else None)
        else:
            prio, mod = ("1.0" if rel == "index.html" else "0.6"), None
        loc = SITE_URL + ("" if rel == "index.html" else rel)
        urls.append(f"<url><loc>{e(loc)}</loc>" + (f"<lastmod>{mod.isoformat()}</lastmod>" if mod else "")
                    + f"<priority>{prio}</priority></url>")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "\n".join(urls) + "\n</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /businesses/\n\nSitemap: {SITE_URL}sitemap.xml\n")
    cname = os.path.join(ROOT, "CNAME")
    if CUSTOM_DOMAIN:
        write("CNAME", CUSTOM_DOMAIN + "\n")
    elif os.path.exists(cname):
        os.remove(cname)


def redirect(rel, target_rel):
    target = "../" * rel.count("/") + target_rel
    return f"""<!DOCTYPE html>
<html lang="en-AU"><head><meta charset="UTF-8"><title>Moved</title>
<meta http-equiv="refresh" content="0; url={target}"><link rel="canonical" href="{target}">
<meta name="robots" content="noindex"></head>
<body><p>This page has moved to <a href="{target}">{target}</a>.</p></body></html>
"""


def search_index():
    entries = []
    for c in companies:
        p = c["profile"]
        entry = {"title": c["name"], "url": f"companies/{c['slug']}.html",
                 "ticker": " ".join(x for x in (c["asx"], c["nzx"], c.get("other", "").split(": ")[-1]) if x),
                 "sector": SECTOR[c["sector"]]["short"],
                 "type": (f"Rated {c['rating']['overall']}" if c["rating"] else "Full profile") if p else "Company"}
        if c["rating"]:
            entry["grade"] = c["rating"]["overall"]
        if p:
            entry["flags"] = " ".join(f["label"] for f in p.get("flags") or [])
            entry["summary"] = plain(p["summary"])
        entries.append(entry)
    for s in sectors:
        if s["companies"]:
            entries.append({"title": s["short"], "url": f"sectors/{s['slug']}.html", "sector": "", "type": "Sector"})
    for k in FLAG_TYPES:
        entries.append({"title": f"{k} screen", "url": f"screens.html#{FLAG_SLUG[k]}", "type": "Screen", "summary": FLAG_TYPES[k]})
    for href, label in NAV:
        entries.append({"title": label, "url": href, "type": "Page"})
    return "window.SEARCH_INDEX=" + json.dumps(entries, separators=(",", ":"), ensure_ascii=False) + ";\n"


# ---------------------------------------------------------------- build

def main():
    for d in ("companies", "sectors", "businesses"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)

    outputs = [home(), directory(), about(), frameworks(), sectors_index(), screens(), compare(), screener(), emissions()]
    outputs += [sector_page(s) for s in sectors if s["companies"]]
    outputs += [company_page(c) for c in companies]
    for rel, content in outputs:
        write(rel, content)
    write("assets/js/search-index.js", search_index())
    n_rows = downloads()
    sitemap([rel for rel, _ in outputs])

    redirects = {
        "businesses/fashion/fashion.html": "sectors/consumer-durables-and-apparel.html",
        "businesses/finance/finance.html": "sectors/banks.html",
        "businesses/Infrastructure_&_Industry/Infrastructure_&_Industry.html": "sectors/utilities.html",
        "businesses/Gambling_&_Gaming/gambling_&_gaming.html": "sectors/consumer-services.html",
    }
    for c in companies:
        for old in (c["profile"] or {}).get("old_urls", []):
            redirects[old] = f"companies/{c['slug']}.html"
    seen = set()
    for old, new in redirects.items():
        if old.lower() in seen:  # avoid case-only clashes on macOS and Windows
            continue
        seen.add(old.lower())
        write(old, redirect(old, new))
    print(f"Built {len(outputs)} pages ({len(companies)} companies, {len(FULL)} full profiles, "
          f"{sum(1 for c in companies if c['rating'])} rated) and {len(seen)} redirects. ASX list as at {ASX_LIST_DATE}.")
    stale = [c["name"] for c in FULL if c["stale"]]
    print(f"Downloads: {n_rows} companies. Sitemap: {len(outputs)} pages."
          + (f" Profiles due for review: {', '.join(stale)}." if stale else ""))


if __name__ == "__main__":
    main()
