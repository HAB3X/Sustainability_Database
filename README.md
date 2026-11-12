# Sustainability Database

Plain-English sustainability profiles of every company listed on the ASX and NZX, plus researched private businesses. Published with GitHub Pages.

## How the site works

Every page is generated from the data files by `build.py`. Don't edit the HTML pages by hand; edit the data and rebuild.

```
data/listings/companies.csv   every listed company (generated, see below)
data/listings/excluded.csv    securities left out (ETFs, bond issuers, securitisation trusts) and why
data/profiles/<slug>.json     researched profiles
data/sectors.json             what matters in each industry group
assets/css/site.css           the one stylesheet for the whole site
assets/js/site.js             theme toggle, print and search
notes/                        research notes and drafts (not published as pages)
```

Rebuild after any change:

```
python3 build.py
```

## Adding a full profile

1. Find the company's `slug` in `data/listings/companies.csv` (for example `bhp-group`).
2. Copy `data/profiles/agl-energy.json` to `data/profiles/<slug>.json` and fill it in. Leave a field as `""` or `[]` if it isn't known; the page will show "Not yet recorded".
3. For a private business, also add `"private": true`, `"name"` and `"sector"` (one of the names in `data/sectors.json`).
4. Run `python3 build.py`.

Flags use `"level": "high"`, `"medium"` or `"low"`. ISS governance scores run from 1 (lowest risk) to 10 (highest).

## Refreshing the company lists

1. Download the ASX list (`https://www.asx.com.au/asx/research/ASXListedCompanies.csv`) and save the rows into `data/listings/raw/` as `asx-*.csv` (no header).
2. Update `data/listings/raw/nzx.csv` from the NZX Main Board.
3. Give any new NZX-only company a sector in `data/listings/nzx_sectors.json`.
4. Run `python3 tools/prepare_listings.py`, update the list dates at the top of `build.py`, then `python3 build.py`.
