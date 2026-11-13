#!/usr/bin/env python3
"""Sustainability Database site generator.

Every page on the site is generated from the files in data/:
  data/listings/companies.csv     every listed ASX/NZX company (see tools/prepare_listings.py)
  data/listings/asx_details.json  ASX descriptions, websites, addresses and indices (tools/fetch_asx.py)
  data/listings/pacific.csv       companies on the PNGX and Fiji's SPX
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

for c in companies:
    d = DETAILS.get(c["asx"], {}) if c["asx"] else {}
    c["description"] = c.get("description") or d.get("description", "")
    c["website"] = d.get("website", "")
    c["hq"] = c.get("hq") or headquarters(d.get("address", ""))
    idx = d.get("indices") or []
    c["index"] = next((n for n in INDEX_NAMES if any(i == n or i.startswith(n + " ") for i in idx)), "")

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
       ("screens.html", "Screens"), ("frameworks.html", "Frameworks"), ("about_us.html", "About")]


def search_box(compact=False):
    return f"""<div class="search{' compact' if compact else ''}" role="search">
  <i class="fas fa-magnifying-glass" aria-hidden="true"></i>
  <input type="search" id="search-input" placeholder="Search companies, codes, sectors or flags like coal" aria-label="Search the database" autocomplete="off">
  <ul class="search-results" id="search-results"></ul>
</div>"""


def page(rel, title, body, *, current="", description="", search=True):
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
  <script>try{{var t=localStorage.getItem("sd-theme");document.documentElement.setAttribute("data-theme",t||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"))}}catch(_){{document.documentElement.setAttribute("data-theme","light")}}</script>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
  <link rel="stylesheet" href="{root}assets/css/site.css">
</head>
<body data-root="{root}">
  <header class="site-header">
    <div class="wrap">
      <a class="brand" href="{root}index.html"><i class="fas fa-leaf" aria-hidden="true"></i> {SITE_NAME}</a>
      <nav class="site-nav" aria-label="Main">{nav}
        <button class="icon-btn" id="theme-toggle" type="button" aria-label="Toggle light and dark mode"></button>
      </nav>
    </div>
  </header>
  <main class="wrap">
{search_box(compact=True) if search else ""}
{body}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>&copy; {YEAR} Sustainability Database Project. Independent, open source and free to use.</p>
      <p>Company lists from the ASX ({ASX_LIST_DATE}), NZX ({NZX_LIST_DATE}), PNGX and SPX ({PACIFIC_LIST_DATE}). Profiles are general information, not financial advice.
        · <a href="https://github.com/HAB3X/Sustainability_Database">Source on GitHub</a></p>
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
        return e(item.get("t")) + (f"<sup>{sup}</sup>" if sup else "")
    return e(item)


def plain(item):
    return item.get("t", "") if isinstance(item, dict) else (item or "")


def ul(items):
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{cited(i)}</li>" for i in items) + "</ul>"


def sdg_list(nums):
    if not nums:
        return '<p class="missing">Not yet mapped.</p>'
    return '<ul class="sdg-list">' + "".join(
        f'<li><span class="sdg-num" style="background:{SDG_COLOURS[n]}">{n}</span>'
        f'<span><span class="sdg-name">{e(SDG_NAMES[n])}</span></span></li>' for n in nums) + "</ul>"


def grade_badge(grade, size=""):
    return f'<span class="grade grade-{grade.lower()} {size}" title="Rating {grade}">{grade}</span>'


def reference(r, n):
    year = r.get("year") or "n.d."
    url = r.get("url")
    link = f' <a href="{e(url)}" rel="noopener" target="_blank">{e(url)}</a>' if url else ""
    return f'<li id="ref-{n}"><span class="ref-num">[{n}]</span> {e(r["author"])}. ({e(year)}). <i>{e(r["title"])}</i>.{link}</li>'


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
        refs.append({"author": {"PNGX": "PNGX Markets", "SPX": "South Pacific Stock Exchange"}.get(ex, ex), "year": "2026",
                     "title": f"{c['name']} listing", "url": c["exchange_url"]})
    return refs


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
    grade = f'<a class="title-grade" href="#rating">{grade_badge(c["rating"]["overall"], "large")}<span>Overall rating</span></a>' if c["rating"] else ""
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
<section class="card">
  <h2><i class="fas fa-bullseye"></i> Sector SDGs</h2>
  {sdg_list(s["sdgs"])}
</section>
<section class="card">
  <h2><i class="fas fa-book"></i> Sources</h2>
  <ul class="references">{"".join(reference(r, i + 1) for i, r in enumerate(exchange_refs(c)))}</ul>
</section>"""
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
        ("Last reviewed", p.get("last_reviewed"), False),
    ]

    flags = p.get("flags") or []
    flags_html = ('<div class="tags" style="margin-top:1rem">' + "".join(
        f'<a class="badge {LEVEL.get(f.get("level"), "partial")}" href="{root}screens.html#{FLAG_SLUG[f["label"]]}"><i class="fas fa-flag"></i> {e(f["label"])}</a>'
        for f in flags) + "</div>") if flags else ""
    flag_rows = "".join(
        f'<tr><td><a href="{root}screens.html#{FLAG_SLUG[f["label"]]}">{e(f["label"])}</a></td>'
        f'<td><span class="badge {LEVEL.get(f.get("level"), "partial")}">{e((f.get("level") or "").capitalize() or "Flagged")}</span></td>'
        f'<td>{cited({"t": f.get("note"), "s": f.get("s")})}</td></tr>'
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

    body = f"""{heading}
{example_note}
<nav class="toc" aria-label="On this page">
  <a href="#summary">Summary</a>{'<a href="#rating">Rating</a>' if rating_html else ''}<a href="#facts">Key facts</a><a href="#assessment">Strengths and concerns</a>
  <a href="#climate">Climate</a><a href="#governance">People and governance</a><a href="#sources">Sources</a>
</nav>
<section class="card" id="summary">
  <h2><i class="fas fa-bolt"></i> In short</h2>
  <p style="font-size:19px;line-height:1.5">{cited(p["summary"])}</p>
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
    <div><h3 style="margin-top:.5rem;color:var(--no-text)"><i class="fas fa-circle-check"></i> Strengths</h3>{ul(p.get("strengths")) or '<p class="missing">None recorded yet.</p>'}</div>
    <div><h3 style="margin-top:.5rem;color:var(--yes-text)"><i class="fas fa-triangle-exclamation"></i> Concerns</h3>{ul(p.get("concerns")) or '<p class="missing">None recorded yet.</p>'}</div>
  </div>
  <h3>Involvement flags</h3>
  {flags_section}
</section>
<section class="card" id="climate">
  <h2><i class="fas fa-temperature-half"></i> Climate</h2>
  <p><strong>Target:</strong> {cited(p["climate"].get("target") or "Not yet recorded")}</p>
  {ul(p["climate"].get("points"))}
</section>
<section class="card" id="governance">
  <h2><i class="fas fa-people-group"></i> People and governance</h2>
  {score_html or '<p class="missing">No independent governance score recorded.</p>'}
  {ul(gov_points + people)}
</section>
<section class="card" id="sdgs">
  <h2><i class="fas fa-bullseye"></i> UN Sustainable Development Goals</h2>
  {sdg_list(p.get("sdgs") or [])}
</section>
<section class="card" id="sources">
  <h2><i class="fas fa-book"></i> Sources</h2>
  {'<ul class="references">' + "".join(reference(x, i + 1) for i, x in enumerate(all_refs)) + "</ul>" if all_refs else '<p class="missing">No sources (example profile).</p>'}
</section>"""
    return rel, page(rel, c["name"], body, description=plain(p["summary"])[:300])


# ---------------------------------------------------------------- lists

INDEX_SHORT = {"S&P/ASX 20": "20", "S&P/ASX 50": "50", "S&P/ASX 100": "100", "S&P/ASX 200": "200", "S&P/ASX 300": "300"}
TABLE_HEAD = '<thead><tr><th>Company</th><th>Code</th><th>Sector</th><th>Profile</th></tr></thead>'


def profile_cell(c):
    if c["rating"]:
        return f'{grade_badge(c["rating"]["overall"], "small")} <span class="badge no">Full</span>'
    return '<span class="badge no">Full</span>' if c["profile"] else '<span class="badge unknown">Basic</span>'


def company_rows(rows, root):
    out = []
    for c in rows:
        flags = " ".join(FLAG_SLUG[f["label"]] for f in (c["profile"] or {}).get("flags") or [])
        out.append(
            f'<tr data-name="{e(c["name"].lower())} {e(c["asx"].lower())} {e(c["nzx"].lower())} {e(c.get("other", "").lower())}" '
            f'data-sector="{e(SECTOR[c["sector"]]["slug"])}" data-full="{1 if c["profile"] else 0}" data-flags="{flags}" '
            f'data-index="{INDEX_SHORT.get(c["index"], "")}">'
            f'<td><a href="{root}companies/{c["slug"]}.html">{e(c["name"])}</a></td>'
            f'<td>{e(codes_text(c))}</td>'
            f'<td><a href="{root}sectors/{SECTOR[c["sector"]]["slug"]}.html">{e(SECTOR[c["sector"]]["short"])}</a></td>'
            f'<td>{profile_cell(c)}</td></tr>')
    return "".join(out)


def company_tile(c, root):
    p = c["profile"]
    meta = " · ".join(x for x in [codes_text(c), SECTOR[c["sector"]]["short"]] if x)
    icon = grade_badge(c["rating"]["overall"], "small") if c["rating"] else f'<i class="fas {SECTOR[c["sector"]]["icon"]}"></i>'
    first = plain(p["summary"]).split(". ")[0].rstrip(".") + "."
    return (f'<a class="tile" href="{root}companies/{c["slug"]}.html"><div class="tile-icon">{icon}</div>'
            f'<h3>{e(c["name"])}</h3><p class="tile-meta">{e(meta)}</p><p>{e(first)}</p>'
            f'<span class="tile-link">Read profile ›</span></a>')


def sector_page(s):
    rel = f"sectors/{s['slug']}.html"
    root = "../"
    full = [c for c in s["companies"] if c["profile"] and not c["profile"].get("example")]
    tiles = "".join(company_tile(c, root) for c in full)
    body = f"""{crumbs(root, [("Sectors", "sectors/index.html"), (s["short"], None)])}
<div class="page-title"><div>
  <h1><i class="fas {s['icon']}"></i> {e(s["short"])}</h1>
  <p class="page-subtitle">{e(s["summary"])}</p>
</div></div>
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


def sectors_index():
    rel = "sectors/index.html"
    root = "../"
    tiles = "".join(
        f'<a class="tile" href="{s["slug"]}.html"><div class="tile-icon"><i class="fas {s["icon"]}"></i></div>'
        f'<h3>{e(s["short"])}</h3><p class="tile-meta">{len(s["companies"])} companies</p><p>{e(s["summary"])}</p></a>'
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
            f'<td><span class="badge {LEVEL.get(f.get("level"), "partial")}">{e((f.get("level") or "").capitalize())}</span></td><td>{e(f.get("note"))}</td></tr>'
            for c, f in hits)
        table = (f'<div class="table-wrap"><table><thead><tr><th>Company</th><th>Code</th><th>Exposure</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table></div>'
                 if hits else '<p class="missing">No researched companies flagged yet.</p>')
        sections.append(f'<section class="card" id="{FLAG_SLUG[label]}"><h2><i class="fas fa-flag"></i> {e(label)}</h2><p class="section-lede">{e(desc)}.</p>{table}</section>')
    body = f"""<div class="page-title" style="margin-top:28px"><div><h1>Screens</h1>
<p class="page-subtitle">Find companies involved in activities many people want to avoid. Only researched companies are screened, so a company missing from a list may simply not be researched yet.</p></div></div>
<nav class="toc">{"".join(f'<a href="#{FLAG_SLUG[k]}">{e(k)}</a>' for k in FLAG_TYPES)}</nav>
{"".join(sections)}"""
    return rel, page(rel, "Screens", body, current=rel)


def directory():
    rel = "directory.html"
    options = "".join(f'<option value="{s["slug"]}">{e(s["short"])} ({len(s["companies"])})</option>'
                      for s in sorted(sectors, key=lambda s: s["short"]) if s["companies"])
    flag_opts = "".join(f'<option value="{FLAG_SLUG[k]}">{e(k)}</option>' for k in FLAG_TYPES)
    sel = 'class="control"'
    body = f"""<div class="page-title" style="margin-top:28px"><div><h1>Directory</h1>
<p class="page-subtitle">Every company listed on the ASX, NZX, PNGX and SPX, plus researched private businesses. {len(companies):,} entries, {len(FULL)} with full profiles.</p></div></div>
<section class="card">
  <div class="controls">
    <input type="search" id="dir-filter" class="control grow" placeholder="Filter by name or code" aria-label="Filter by name or code">
    <select id="dir-sector" aria-label="Filter by sector" {sel}><option value="">All sectors</option>{options}</select>
    <select id="dir-flag" aria-label="Filter by flag" {sel}><option value="">Any flags</option>{flag_opts}</select>
    <select id="dir-index" aria-label="Filter by size" {sel}><option value="">All sizes</option><option value="20">ASX 20</option><option value="50">ASX 50</option><option value="100">ASX 100</option><option value="200">ASX 200</option></select>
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
  [q,s,f,fl,ix].forEach(function(el){{el.addEventListener("input",run);el.addEventListener("change",run);}});
  try{{var p=new URLSearchParams(location.search);if(p.get("sector"))s.value=p.get("sector");if(p.get("flag"))fl.value=p.get("flag");
    if(p.get("index"))ix.value=p.get("index");if(p.get("full"))f.checked=true;}}catch(_){{}}
  run();
}})();
</script>"""
    return rel, page(rel, "Directory", body, current=rel)


def home():
    rel = "index.html"
    listed = sum(1 for c in companies if not c["private"])
    order = lambda c: (INDEX_NAMES.index(c["index"]) if c["index"] else 9, c["name"])
    tiles = "".join(company_tile(c, "") for c in sorted(FULL, key=order))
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
<div class="grid" style="text-align:center">
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{listed:,}</h3><p class="tile-meta">listed companies covered</p></div>
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{len(FULL)}</h3><p class="tile-meta">full researched profiles</p></div>
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{len(FLAG_TYPES)}</h3><p class="tile-meta">screens for coal, gambling and more</p></div>
</div>
<h2 class="section-title">Full profiles</h2>
<p class="section-lede">Researched in depth and rated A to E, with every claim linked to its source. <a href="directory.html?full=1">See all ›</a></p>
<div class="grid">{tiles}</div>
<h2 class="section-title">Browse by sector</h2>
<p class="section-lede">Every company, grouped by industry, with what matters most in each. <a href="sectors/index.html">All sectors ›</a></p>
<div class="grid">{sector_tiles}</div>
<section class="card" style="margin-top:56px">
  <h2><i class="fas fa-route"></i> How to read a profile</h2>
  <ul>
    <li><strong>Rating:</strong> an overall grade from A (best) to E (worst), built from climate, environment, people and governance. <a href="about_us.html#ratings">How ratings work</a>.</li>
    <li><strong>Full profile:</strong> a short summary, strengths and concerns, flags, climate targets and governance, with numbered sources.</li>
    <li><strong>Basic listing:</strong> every other listed company, with its exchange description and what to look for in its sector.</li>
    <li><strong>Screens:</strong> lists of researched companies involved in coal, gambling, weapons and other activities. <a href="screens.html">See screens</a>.</li>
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
    body = f"""<div class="page-title" style="margin-top:28px"><div><h1>About</h1>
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
</section>
<section class="card">
  <h2><i class="fas fa-list-check"></i> How profiles work</h2>
  <ul>
    <li><strong>In short:</strong> two or three sentences on what matters most.</li>
    <li><strong>Rating:</strong> the overall grade and the four area grades, with a reason.</li>
    <li><strong>Key facts:</strong> listing, sector, headquarters, size, climate target and governance score.</li>
    <li><strong>Strengths and concerns:</strong> the main positives and problems, side by side.</li>
    <li><strong>Flags:</strong> involvement in screened activities, also listed on the <a href="screens.html">Screens</a> page.</li>
    <li><strong>Sources:</strong> numbered references in APA 7th style. A number after a claim, like [2], links to its source.</li>
  </ul>
  <p>Where information has not been found, the profile says <em>Not yet recorded</em> rather than guessing.</p>
</section>
<section class="card">
  <h2><i class="fas fa-database"></i> Where the company list comes from</h2>
  <ul>
    <li>The official ASX list of listed companies (as at {ASX_LIST_DATE}), refreshed automatically each month, with descriptions, websites and addresses from each company's ASX listing.</li>
    <li>The NZX Main Board ({NZX_LIST_DATE}), PNGX Markets and the South Pacific Stock Exchange in Fiji ({PACIFIC_LIST_DATE}).</li>
    <li>Sectors use the GICS industry group published by the ASX. Companies on other exchanges were assigned a group based on their main business.</li>
    <li>Companies listed on more than one exchange have a single page showing every code.</li>
    <li>{excluded} securities that are not operating companies (ETFs, bond and note issuers, securitisation trusts and government borrowers) are left out.</li>
  </ul>
</section>
<section class="card">
  <h2><i class="fas fa-code-branch"></i> Contributing</h2>
  <p>The database is maintained on <a href="https://github.com/HAB3X/Sustainability_Database">GitHub</a>. Profiles are plain data files, so corrections and new research can be added and tracked in the open. Nothing here is financial advice.</p>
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
    body = f"""<div class="page-title" style="margin-top:28px"><div><h1>Frameworks</h1>
<p class="page-subtitle">The standards and models companies use to report on sustainability, and what each one actually measures.</p></div></div>
{cards}"""
    return rel, page(rel, "Frameworks", body, current=rel)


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

    outputs = [home(), directory(), about(), frameworks(), sectors_index(), screens()]
    outputs += [sector_page(s) for s in sectors if s["companies"]]
    outputs += [company_page(c) for c in companies]
    for rel, content in outputs:
        write(rel, content)
    write("assets/js/search-index.js", search_index())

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


if __name__ == "__main__":
    main()
