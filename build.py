#!/usr/bin/env python3
"""Sustainability Database site generator.

Every page on the site is generated from the files in data/:
  data/listings/companies.csv  every listed ASX/NZX company (see tools/prepare_listings.py)
  data/profiles/<slug>.json    researched profiles (listed or private businesses)
  data/sectors.json            what matters for each industry group

Run:  python3 build.py
Then commit the generated HTML. Never edit generated pages by hand.
"""
import csv, datetime, glob, html, json, os, re, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
YEAR = datetime.date.today().year
SITE_NAME = "Sustainability Database"
ASX_LIST_DATE = "28 October 2026"
NZX_LIST_DATE = "12 November 2026"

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


# ---------------------------------------------------------------- load data

sectors = json.load(open(os.path.join(DATA, "sectors.json"), encoding="utf-8"))
for s in sectors:
    s["slug"] = slugify(s["name"])
    s["short"] = s["name"].replace("Equity Real Estate Investment Trusts (REITs)", "Real estate investment trusts (REITs)")
    s["companies"] = []
SECTOR = {s["name"]: s for s in sectors}

companies = []
for row in csv.DictReader(open(os.path.join(DATA, "listings", "companies.csv"), encoding="utf-8")):
    companies.append({
        "slug": row["slug"], "name": row["name"], "asx": row["asx_code"], "nzx": row["nzx_code"],
        "sector": row["gics_industry_group"], "profile": None, "private": False,
    })
BY_SLUG = {c["slug"]: c for c in companies}

for path in sorted(glob.glob(os.path.join(DATA, "profiles", "*.json"))):
    p = json.load(open(path, encoding="utf-8"))
    c = BY_SLUG.get(p["slug"])
    if c is None:
        if not p.get("private"):
            raise SystemExit(f"{path}: slug '{p['slug']}' is not in companies.csv and the profile is not marked private")
        c = {"slug": p["slug"], "name": p["name"], "asx": "", "nzx": "", "sector": p["sector"],
             "profile": None, "private": True}
        companies.append(c)
        BY_SLUG[c["slug"]] = c
    c["profile"] = p

companies.sort(key=lambda c: c["name"].upper())
for c in companies:
    if c["sector"] not in SECTOR:
        raise SystemExit(f"Unknown sector '{c['sector']}' for {c['name']}")
    SECTOR[c["sector"]]["companies"].append(c)

FULL = [c for c in companies if c["profile"] and not c["profile"].get("example")]


def codes_text(c):
    parts = []
    if c["asx"]:
        parts.append(f"ASX: {c['asx']}")
    if c["nzx"]:
        parts.append(f"NZX: {c['nzx']}")
    if c["private"]:
        parts.append("Private")
    return " · ".join(parts)


def listing_text(c):
    if c["private"]:
        return "Private company (not listed)"
    ex = [x for x, code in (("ASX", c["asx"]), ("NZX", c["nzx"])) if code]
    return "Listed on " + " and ".join(ex)


# ---------------------------------------------------------------- layout

NAV = [("index.html", "Home"), ("directory.html", "Directory"), ("sectors/index.html", "Sectors"),
       ("frameworks.html", "Frameworks"), ("about_us.html", "About")]


def page(rel, title, body, *, current="", description=""):
    depth = rel.count("/")
    root = "../" * depth
    nav = "".join(
        f'<a href="{root}{href}"{" aria-current=\"page\"" if href == current else ""}>{label}</a>'
        for href, label in NAV)
    desc = e(description or "Plain-English sustainability profiles of every listed company in Australia and New Zealand.")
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
{body}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>&copy; {YEAR} Sustainability Database Project. Independent, open source and free to use.</p>
      <p>Company lists from the ASX ({ASX_LIST_DATE}) and NZX ({NZX_LIST_DATE}). Profiles are general information, not financial advice.
        · <a href="https://github.com/HAB3X/Sustainability_Database">Source on GitHub</a></p>
    </div>
  </footer>
  <script src="{root}assets/js/site.js"></script>
</body>
</html>
"""


def search_box(placeholder="Search 1,900+ companies, codes or sectors"):
    return f"""<div class="search" role="search">
  <i class="fas fa-magnifying-glass" aria-hidden="true"></i>
  <input type="search" id="search-input" placeholder="{e(placeholder)}" aria-label="Search the database" autocomplete="off">
  <ul class="search-results" id="search-results"></ul>
</div>"""


def crumbs(root, items):
    out = [f'<a href="{root}index.html">Home</a>']
    for label, href in items:
        out.append(f'<a href="{root}{href}">{e(label)}</a>' if href else f"<span>{e(label)}</span>")
    return '<nav class="breadcrumbs" aria-label="Breadcrumb">' + '<span class="sep">›</span>'.join(out) + "</nav>"


def ul(items, cls=""):
    if not items:
        return ""
    return f'<ul{" class=" + chr(34) + cls + chr(34) if cls else ""}>' + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def sdg_list(nums):
    if not nums:
        return '<p class="missing">Not yet mapped.</p>'
    return '<ul class="sdg-list">' + "".join(
        f'<li><span class="sdg-num" style="background:{SDG_COLOURS[n]}">{n}</span>'
        f'<span><span class="sdg-name">{e(SDG_NAMES[n])}</span></span></li>' for n in nums) + "</ul>"


def tags(items):
    return '<div class="tags">' + "".join(f'<span class="tag">{e(t)}</span>' for t in items) + "</div>"


def reference(r):
    year = r.get("year") or "n.d."
    title = f"<i>{e(r['title'])}</i>."
    url = r.get("url")
    link = f' <a href="{e(url)}" rel="noopener" target="_blank">{e(url)}</a>' if url else ""
    return f"<li>{e(r['author'])}. ({e(year)}). {title}{link}</li>"


def exchange_refs(c):
    refs = []
    if c["asx"]:
        refs.append({"author": "ASX", "year": "2026", "title": f"{c['name']} ({c['asx']}) company information",
                     "url": f"https://www.asx.com.au/markets/company/{c['asx']}"})
    if c["nzx"]:
        refs.append({"author": "NZX", "year": "2026", "title": f"{c['name']} ({c['nzx']}) instrument page",
                     "url": f"https://www.nzx.com/instruments/{c['nzx']}"})
    return refs


LEVEL = {"high": "yes", "medium": "partial", "low": "no"}


# ---------------------------------------------------------------- company pages

def company_page(c):
    rel = f"companies/{c['slug']}.html"
    root = "../"
    s = SECTOR[c["sector"]]
    p = c["profile"]
    head_badges = [f'<span class="badge {"no" if p else "unknown"}">{"Full profile" if p else "Basic listing"}</span>']
    if p and p.get("example"):
        head_badges = ['<span class="badge partial">Example only, not a real company</span>']
    sub = " · ".join(x for x in [codes_text(c), s["short"]] if x)
    heading = f"""{crumbs(root, [("Directory", "directory.html"), (s["short"], f"sectors/{s['slug']}.html"), (c["name"], None)])}
<div class="page-title">
  <div>
    <h1>{e(c["name"])}</h1>
    <p class="page-subtitle">{e(sub)}</p>
    <div class="tags" style="margin-top:.7rem">{"".join(head_badges)}</div>
  </div>
  <div class="page-actions"><button class="pill secondary" id="print-page" type="button"><i class="fas fa-print"></i> Print</button></div>
</div>"""

    if not p:
        facts = [("Listing", listing_text(c)), ("ASX code", c["asx"] or "Not listed on ASX"),
                 ("NZX code", c["nzx"] or "Not listed on NZX"), ("Industry group", s["short"]),
                 ("Profile status", "Not yet researched")]
        body = f"""{heading}
<section class="card" id="snapshot">
  <h2><i class="fas fa-circle-info"></i> At a glance</h2>
  <dl class="facts">{"".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in facts)}</dl>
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
  <ul class="references">{"".join(reference(r) for r in exchange_refs(c))}</ul>
</section>"""
        return rel, page(rel, c["name"], body, description=f"{c['name']} ({codes_text(c)}): sustainability profile.")

    iss = (p.get("governance") or {}).get("iss")
    gov_text = f"{iss['overall']} / 10 (ISS)" if iss else "Not rated"
    website = p.get("website")
    facts = [
        ("Listing", listing_text(c) + (f" ({codes_text(c)})" if not c["private"] else "")),
        ("Industry group", s["short"]),
        ("Headquarters", p.get("headquarters")),
        ("Founded", p.get("founded")),
        ("Employees", p.get("employees")),
        ("Website", f'<a href="{e(website)}" rel="noopener" target="_blank">{e(re.sub(r"^https?://(www\.)?", "", website).rstrip("/"))}</a>' if website else ""),
        ("Climate target", p["climate"].get("target")),
        ("Governance risk", gov_text),
        ("Last reviewed", p.get("last_reviewed")),
    ]
    facts_html = "".join(
        f"<dt>{e(k)}</dt><dd>{v if k == 'Website' and v else (e(v) if v else '<span class=missing>Not yet recorded</span>')}</dd>"
        for k, v in facts)

    flags = p.get("flags") or []
    flags_html = ('<div class="tags" style="margin-top:1rem">' + "".join(
        f'<span class="badge {LEVEL.get(f.get("level"), "partial")}" title="{e(f.get("note"))}"><i class="fas fa-flag"></i> {e(f["label"])}</span>'
        for f in flags) + "</div>") if flags else ""

    flag_rows = "".join(
        f'<tr><td>{e(f["label"])}</td><td><span class="badge {LEVEL.get(f.get("level"), "partial")}">{e((f.get("level") or "").capitalize() or "Flagged")}</span></td><td>{e(f.get("note"))}</td></tr>'
        for f in flags)
    flags_section = (f'<div class="table-wrap"><table><thead><tr><th>Issue</th><th>Exposure</th><th>Detail</th></tr></thead><tbody>{flag_rows}</tbody></table></div>'
                     if flags else '<p>No involvement flagged in fossil fuels, gambling, tobacco, alcohol, weapons or other screened areas, based on the research so far.</p>')

    score_html = ""
    if iss:
        pillars = [("Audit", iss.get("audit")), ("Board", iss.get("board")),
                   ("Shareholder rights", iss.get("shareholder_rights")), ("Pay", iss.get("compensation"))]
        score_html = (f'<div class="score-row"><div class="score overall"><strong>{iss["overall"]}</strong><span>Overall</span></div>'
                      + "".join(f'<div class="score"><strong>{v}</strong><span>{k}</span></div>' for k, v in pillars if v is not None)
                      + f'</div><p class="small-note">ISS Governance QualityScore as at {e(iss.get("date"))}. 1 means lowest governance risk, 10 means highest.</p>')

    gov_points = (p.get("governance") or {}).get("points") or []
    people = p.get("people") or []
    refs = (p.get("references") or []) + exchange_refs(c)
    example_note = '<div class="notice"><i class="fas fa-triangle-exclamation"></i> This is a made-up example used to show the profile layout. It is not a real business.</div>' if p.get("example") else ""

    body = f"""{heading}
{example_note}
<nav class="toc" aria-label="On this page">
  <a href="#summary">Summary</a><a href="#facts">Key facts</a><a href="#assessment">Strengths and concerns</a>
  <a href="#climate">Climate</a><a href="#governance">People and governance</a><a href="#sources">Sources</a>
</nav>
<section class="card" id="summary">
  <h2><i class="fas fa-bolt"></i> In short</h2>
  <p style="font-size:19px;line-height:1.5">{e(p["summary"])}</p>
  {flags_html}
</section>
<section class="card" id="facts">
  <h2><i class="fas fa-circle-info"></i> Key facts</h2>
  <dl class="facts">{facts_html}</dl>
  <h3>What they do</h3>
  <p>{e(p["does"])}</p>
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
  <p><strong>Target:</strong> {e(p["climate"].get("target") or "Not yet recorded")}</p>
  {ul(p["climate"].get("points"))}
</section>
<section class="card" id="governance">
  <h2><i class="fas fa-people-group"></i> People and governance</h2>
  {score_html or '<p class="missing">No independent governance score recorded.</p>'}
  {ul(gov_points + people) or ""}
</section>
<section class="card" id="sdgs">
  <h2><i class="fas fa-bullseye"></i> UN Sustainable Development Goals</h2>
  {sdg_list(p.get("sdgs") or [])}
</section>
<section class="card" id="sources">
  <h2><i class="fas fa-book"></i> Sources</h2>
  {'<ul class="references">' + "".join(reference(r) for r in refs) + "</ul>" if refs else '<p class="missing">No sources (example profile).</p>'}
</section>"""
    return rel, page(rel, c["name"], body, description=p["summary"][:300])


# ---------------------------------------------------------------- sector pages

def company_rows(rows, root):
    return "".join(
        f'<tr data-name="{e(c["name"].lower())} {e(c["asx"].lower())} {e(c["nzx"].lower())}" data-sector="{e(SECTOR[c["sector"]]["slug"])}" data-full="{1 if c["profile"] else 0}">'
        f'<td><a href="{root}companies/{c["slug"]}.html">{e(c["name"])}</a></td>'
        f'<td>{e(codes_text(c))}</td>'
        f'<td><a href="{root}sectors/{SECTOR[c["sector"]]["slug"]}.html">{e(SECTOR[c["sector"]]["short"])}</a></td>'
        f'<td>{"<span class=\"badge no\">Full profile</span>" if c["profile"] else "<span class=\"badge unknown\">Basic</span>"}</td></tr>'
        for c in rows)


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
  <div class="table-wrap"><table class="dir-table"><thead><tr><th>Company</th><th>Code</th><th>Sector</th><th>Profile</th></tr></thead>
  <tbody>{company_rows(s["companies"], root)}</tbody></table></div>
</section>"""
    return rel, page(rel, s["short"], body, current="sectors/index.html", description=s["summary"])


def company_tile(c, root):
    p = c["profile"]
    meta = " · ".join(x for x in [codes_text(c), SECTOR[c["sector"]]["short"]] if x)
    return (f'<a class="tile" href="{root}companies/{c["slug"]}.html"><div class="tile-icon"><i class="fas {SECTOR[c["sector"]]["icon"]}"></i></div>'
            f'<h3>{e(c["name"])}</h3><p class="tile-meta">{e(meta)}</p><p>{e(p["summary"].split(". ")[0].rstrip(".") + ".")}</p>'
            f'<span class="tile-link">Read profile ›</span></a>')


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


# ---------------------------------------------------------------- directory, home, about, frameworks

def directory():
    rel = "directory.html"
    options = "".join(f'<option value="{s["slug"]}">{e(s["short"])} ({len(s["companies"])})</option>'
                      for s in sorted(sectors, key=lambda s: s["short"]) if s["companies"])
    body = f"""<div class="page-title" style="margin-top:36px"><div><h1>Directory</h1>
<p class="page-subtitle">Every company currently listed on the ASX and NZX, plus researched private businesses. {len(companies):,} entries, {len(FULL)} with full profiles.</p></div></div>
<section class="card">
  <div style="display:flex;gap:.75rem;flex-wrap:wrap;align-items:center">
    <input type="search" id="dir-filter" placeholder="Filter by name or code" aria-label="Filter by name or code"
      style="flex:1 1 240px;padding:.6rem .9rem;border-radius:10px;border:1px solid var(--hairline);background:var(--input);color:var(--text);font:inherit">
    <select id="dir-sector" aria-label="Filter by sector" style="padding:.6rem .9rem;border-radius:10px;border:1px solid var(--hairline);background:var(--input);color:var(--text);font:inherit">
      <option value="">All sectors</option>{options}</select>
    <label style="font-size:15px;display:flex;gap:.4rem;align-items:center"><input type="checkbox" id="dir-full"> Full profiles only</label>
  </div>
  <p class="small-note" id="dir-count" style="margin-top:.8rem"></p>
  <div class="table-wrap"><table class="dir-table"><thead><tr><th>Company</th><th>Code</th><th>Sector</th><th>Profile</th></tr></thead>
  <tbody id="dir-body">{company_rows(companies, "")}</tbody></table></div>
</section>
<script>
(function(){{
  var q=document.getElementById("dir-filter"),s=document.getElementById("dir-sector"),f=document.getElementById("dir-full"),
      rows=[].slice.call(document.querySelectorAll("#dir-body tr")),n=document.getElementById("dir-count");
  function run(){{var t=q.value.trim().toLowerCase(),sv=s.value,fv=f.checked,shown=0;
    rows.forEach(function(r){{var ok=(!t||r.dataset.name.indexOf(t)>-1)&&(!sv||r.dataset.sector===sv)&&(!fv||r.dataset.full==="1");
      r.style.display=ok?"":"none";if(ok)shown++;}});
    n.textContent="Showing "+shown.toLocaleString()+" of "+rows.length.toLocaleString()+" companies";}}
  [q,s,f].forEach(function(el){{el.addEventListener("input",run);el.addEventListener("change",run);}});
  try{{var p=new URLSearchParams(location.search);if(p.get("sector"))s.value=p.get("sector");if(p.get("full"))f.checked=true;}}catch(_){{}}
  run();
}})();
</script>"""
    return rel, page(rel, "Directory", body, current=rel)


def home():
    rel = "index.html"
    listed = sum(1 for c in companies if not c["private"])
    tiles = "".join(company_tile(c, "") for c in FULL)
    top = sorted((s for s in sectors if s["companies"]), key=lambda s: -len(s["companies"]))[:8]
    sector_tiles = "".join(
        f'<a class="tile" href="sectors/{s["slug"]}.html"><div class="tile-icon"><i class="fas {s["icon"]}"></i></div>'
        f'<h3>{e(s["short"])}</h3><p class="tile-meta">{len(s["companies"])} companies</p></a>' for s in top)
    body = f"""<section class="hero">
  <p class="eyebrow">Australia and New Zealand</p>
  <h1>Know what you're<br>really supporting.</h1>
  <p class="lede">Plain-English sustainability profiles of every listed company in Australia and New Zealand. Facts, flags and sources, without the marketing.</p>
  {search_box()}
</section>
<div class="grid" style="text-align:center">
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{listed:,}</h3><p class="tile-meta">listed companies covered</p></div>
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{len(FULL)}</h3><p class="tile-meta">full researched profiles</p></div>
  <div class="tile"><h3 style="font-size:40px;justify-content:center">{sum(1 for s in sectors if s["companies"])}</h3><p class="tile-meta">industry groups</p></div>
</div>
<h2 class="section-title">Full profiles</h2>
<p class="section-lede">Researched in depth, with strengths, concerns, climate targets and sources.</p>
<div class="grid">{tiles}</div>
<h2 class="section-title">Browse by sector</h2>
<p class="section-lede">Every company, grouped by industry, with what matters most in each. <a href="sectors/index.html">All sectors ›</a></p>
<div class="grid">{sector_tiles}</div>
<section class="card" style="margin-top:56px">
  <h2><i class="fas fa-route"></i> How to read a profile</h2>
  <ul>
    <li><strong>Full profile:</strong> researched in depth. Starts with a short summary, then strengths, concerns, involvement flags, climate targets, governance and sources.</li>
    <li><strong>Basic listing:</strong> every other listed company. Shows the key facts and what to look for in its sector until it is researched.</li>
    <li><strong>Flags:</strong> highlight involvement in areas such as fossil fuels, gambling or plastics, so you can see them at a glance.</li>
  </ul>
</section>"""
    return rel, page(rel, SITE_NAME, body, current=rel)


def about():
    rel = "about_us.html"
    excluded = sum(1 for _ in csv.DictReader(open(os.path.join(DATA, "listings", "excluded.csv"), encoding="utf-8")))
    body = f"""<div class="page-title" style="margin-top:36px"><div><h1>About</h1>
<p class="page-subtitle">A free, open source database that shows how Australian and New Zealand companies affect people and the planet, based on evidence rather than branding.</p></div></div>
<section class="card">
  <h2><i class="fas fa-seedling"></i> What sustainability means here</h2>
  <p>Sustainability is treated as the overlap of environmental impact, social responsibility and long-term economic resilience. Profiles focus on what a business actually does, not what it claims in marketing.</p>
  <h3>Environment</h3>
  <ul><li>Emissions, energy and credible climate targets.</li><li>Waste, circular design and durable products.</li><li>Water, pollution, land and biodiversity.</li></ul>
  <h3>People</h3>
  <ul><li>Safe, fairly paid work across the supply chain.</li><li>Products that do not harm health, dignity or rights.</li><li>Positive contribution to communities.</li></ul>
  <h3>Governance</h3>
  <ul><li>Transparency about ownership and decision making.</li><li>Independent oversight, fair pay and shareholder rights.</li></ul>
</section>
<section class="card">
  <h2><i class="fas fa-list-check"></i> How profiles work</h2>
  <p>Every profile uses the same layout, so companies can be compared directly.</p>
  <ul>
    <li><strong>In short:</strong> two or three sentences on what matters most.</li>
    <li><strong>Key facts:</strong> listing, sector, headquarters, size, climate target and governance score.</li>
    <li><strong>Strengths and concerns:</strong> the main positives and problems, side by side.</li>
    <li><strong>Involvement flags:</strong> exposure to fossil fuels, gambling, plastics and other screened areas.</li>
    <li><strong>Climate, people and governance:</strong> targets, ISS governance scores and workforce information.</li>
    <li><strong>Sources:</strong> every profile is referenced in APA 7th style so claims can be checked.</li>
  </ul>
  <p>Where information has not been found, the profile says <em>Not yet recorded</em> rather than guessing.</p>
</section>
<section class="card">
  <h2><i class="fas fa-database"></i> Where the company list comes from</h2>
  <ul>
    <li>The official ASX list of listed companies (as at {ASX_LIST_DATE}) and the NZX Main Board list (as at {NZX_LIST_DATE}).</li>
    <li>Sectors use the GICS industry group published by the ASX. NZX-only companies were assigned a group based on their main business.</li>
    <li>Companies listed on both exchanges have a single page showing both codes.</li>
    <li>{excluded} securities that are not operating companies (ETFs, bond and note issuers, securitisation trusts and government borrowers) are left out.</li>
  </ul>
</section>
<section class="card">
  <h2><i class="fas fa-code-branch"></i> Contributing</h2>
  <p>The database is maintained on <a href="https://github.com/HAB3X/Sustainability_Database">GitHub</a> and published with GitHub Pages. Profiles are plain data files, so corrections and new research can be added and tracked in the open. Nothing here is financial advice.</p>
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
    body = f"""<div class="page-title" style="margin-top:36px"><div><h1>Frameworks</h1>
<p class="page-subtitle">The standards and models companies use to report on sustainability, and what each one actually measures.</p></div></div>
{cards}"""
    return rel, page(rel, "Frameworks", body, current=rel)


def redirect(rel, target_rel):
    depth = rel.count("/")
    target = "../" * depth + target_rel
    return f"""<!DOCTYPE html>
<html lang="en-AU"><head><meta charset="UTF-8"><title>Moved</title>
<meta http-equiv="refresh" content="0; url={target}"><link rel="canonical" href="{target}">
<meta name="robots" content="noindex"></head>
<body><p>This page has moved to <a href="{target}">{target}</a>.</p></body></html>
"""


def search_index():
    entries = []
    for c in companies:
        entries.append({"title": c["name"], "url": f"companies/{c['slug']}.html",
                        "ticker": " ".join(x for x in (c["asx"], c["nzx"]) if x),
                        "sector": SECTOR[c["sector"]]["short"],
                        "type": "Full profile" if c["profile"] else "Company",
                        **({"flags": " ".join(f["label"] for f in c["profile"].get("flags") or []),
                            "summary": c["profile"]["summary"]} if c["profile"] else {})})
    for s in sectors:
        if s["companies"]:
            entries.append({"title": s["short"], "url": f"sectors/{s['slug']}.html", "sector": "", "type": "Sector"})
    for href, label in NAV:
        entries.append({"title": label, "url": href, "type": "Page"})
    return "window.SEARCH_INDEX=" + json.dumps(entries, separators=(",", ":"), ensure_ascii=False) + ";\n"


# ---------------------------------------------------------------- build

def main():
    for d in ("companies", "sectors"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    shutil.rmtree(os.path.join(ROOT, "businesses"), ignore_errors=True)

    outputs = [home(), directory(), about(), frameworks(), sectors_index()]
    outputs += [sector_page(s) for s in sectors if s["companies"]]
    outputs += [company_page(c) for c in companies]
    for rel, content in outputs:
        write(rel, content)
    write("assets/js/search-index.js", search_index())

    # Old addresses keep working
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
    print(f"Built {len(outputs)} pages ({len(companies)} companies, {len(FULL)} full profiles) and {len(seen)} redirects.")


if __name__ == "__main__":
    main()
