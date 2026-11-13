"""Build data/listings/companies.csv from the raw ASX and NZX lists.

Run:  python3 tools/prepare_listings.py
Keeps operating companies, REITs and listed investment companies/funds.
Drops ETFs, debt-only issuers, securitisation trusts, government bodies and
test securities, and writes those to data/listings/excluded.csv with a reason.
Companies listed on both exchanges are merged into one entry.
"""
import csv, re, glob, os, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "listings", "raw")
OUT = os.path.join(ROOT, "data", "listings")

# Debt-only or note issuers, regulators and other non-company codes (ASX)
NOT_COMPANIES = {
    "B01": "Foreign bank debt issuer", "CX1": "Foreign bank debt issuer", "DXA": "Foreign bank debt issuer",
    "EMI": "Foreign bank debt issuer", "ATB": "Development bank debt issuer", "BP1": "Debt issuer",
    "CPL": "Debt issuer (CSL subsidiary)", "IF1": "Debt issuer", "IBK": "Foreign bank debt issuer",
    "IFX": "Development bank debt issuer", "KFW": "Development bank debt issuer", "LO1": "Foreign bank debt issuer",
    "NBS": "Foreign building society debt issuer", "QNB": "Foreign bank debt issuer", "SHZ": "Foreign bank debt issuer",
    "SC1": "Foreign debt issuer", "SFV": "Debt issuer (Santos subsidiary)", "TA1": "Debt issuer (Transurban subsidiary)",
    "WEF": "Debt issuer", "WEN": "Debt issuer", "VPG": "Debt issuer", "NFN": "Debt issuer (Nufarm subsidiary)",
    "AP2": "Notes issuer (APA subsidiary)", "ANV": "Notes issuer (AusNet)", "MBL": "Notes issuer (Macquarie subsidiary)",
    "AN3": "Notes issuer (ANZ subsidiary)", "SCA": "Notes issuer (Scentre subsidiary)", "SCW": "Stapled entity of Scentre Group",
    "VCD": "Stapled entity of Vicinity Centres", "CIM": "Notes issuer (Challenger subsidiary)",
    "C2F": "Notes issuer (Centuria subsidiary)", "XCL": "Government bonds", "GSB": "Government bonds",
    "GSI": "Government bonds", "XNC": "State government borrowing authority", "XQL": "State government borrowing authority",
    "XVG": "State government borrowing authority", "AXX": "Regulator code", "AIC": "Regulator code",
    "UUU": "Exchange administrative code", "ZOR": "Exchange administrative code", "TES": "Test security",
    "X2C": "Index", "ETP": "Exchange traded product", "GOL": "Exchange traded product",
}
SECURITISATION = re.compile(r"(\bTRUST\b.*\b(19|20)\d\d\b|\bSERIES\b|\bRMBS\b|\bABS\b|SECURITISATION|MORTGAGE FUNDING|TRUST NO|SPARKZ|LOAN NOTE TRUST|MASTER TRUST|DRIVER AUSTRALIA|RESIMAC SERIES|KINGFISHER TRUST|LIBERTY PRIME)")

ACRONYMS = {"AGL","ANZ","APA","ALS","IGO","QBE","IAG","AMP","ASX","NIB","REA","GPT","BWP","CSL","BHP","NRW","JB",
            "NZ","NZX","PLC","NL","REIT","ETF","AI","II","III","IV","USA","US","UK","GDI","SGH","SRG","CTI","IPH","IVE","EVT",
            "EML","OFX","DGL","CVC","BSA","GWA","HMC","MA","AUB","K2","L1","TPG","TPC","WT","CDL","KMD","SKY","PGG","EBOS",
            "ARB","FBR","FFI","FSA","G8","GBM","GR","GCM","HUB24","IDP","IDT","IPD","JCURVE","KGL","LGI","MLG","MCS","MPR",
            "NGE","NTAW","OM","OMG","PEXA","PPK","PRL","PWR","QEM","RBR","RMA","RPM","S2","SKS","SPC","SSH","SRJ","TZ","VBX",
            "VEEM","WA","WA1","WAM","WCM","XRF","CBA","NAB","ORG","QAN","TLS","WES","WOW","COL","MQG","CAR","SEEK",
            "GQG","DXN","EQT","CPT","H2G","H3","HMC","IMDEX","IODM","LCL","MGX","N1","NT","NH3","OD6","PC","PDI","PTR",
            "QX","RLF","S32","SIV","SQX","TG","US1","VHM","VRX","X2M","XPON","XREF","3D","3P","4DS","5G","6K","8I","DPM","EMC","EQ","PT","GMG","ATM"}
NAME_FIXES = {"RIO Tinto": "Rio Tinto", "Wisetech": "WiseTech", "Seek Limited": "SEEK Limited", "Resmed": "ResMed", "Jb Hi-Fi": "JB Hi-Fi", "Downer Edi": "Downer EDI", "Bluescope": "BlueScope", "Nextdc": "NEXTDC"}
SMALL = {"AND","OF","THE","DE","Y","FOR"}

def tidy_name(raw, code=None):
    s = raw.strip().rstrip(".").strip()
    words = []
    for i, w in enumerate(s.split()):
        bare = re.sub(r"[^A-Z0-9\-]", "", w.upper())
        if bare in ACRONYMS or (code and bare == code) or (len(bare) <= 3 and bare.isalpha() and bare != "LTD" and not re.search(r"[AEIOUY]", bare)):
            words.append(w.upper())
        elif w.upper() in SMALL and i > 0:
            words.append(w.lower())
        else:
            words.append("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
    out = " ".join(words)
    out = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), out)
    out = re.sub(r"\bPLC\b", "plc", out).replace("(the)", "(The)")
    for a, b in NAME_FIXES.items():
        out = out.replace(a, b)
    return out

def key(name):
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    stop = {"LIMITED","LTD","THE","GROUP","HOLDINGS","HOLDING","CORPORATION","CORP","CO","INC","PLC","NL","COMPANY","NZ","NEW","ZEALAND","AND"}
    return " ".join(w for w in s.split() if w not in stop)

def slugify(name):
    s = name.lower().replace("&", " and ")
    s = re.sub(r"\b(limited|ltd|plc|inc|nl|corp|corporation)\b", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s

# NZX-only GICS industry groups (assigned during the 2026 overhaul from each
# company's main business; check and correct as profiles are researched)
NZX_SECTORS = json.load(open(os.path.join(OUT, "nzx_sectors.json")))

# ASX file format: a title line, a blank line, a header row, then one row per company
with open(os.path.join(RAW, "asx.csv"), encoding="utf-8-sig") as fh:
    asx = [r for r in csv.reader(fh) if len(r) == 3 and r[1] != "ASX code"]
nzx = list(csv.DictReader(open(os.path.join(RAW, "nzx.csv"), encoding="utf-8")))

# The ASX download also carries companies quoted on the National Stock Exchange of Australia (NSX).
# Those are listed under NSX in pacific.csv instead, so drop them here when code and name agree.
NSX_PATH = os.path.join(RAW, "nsx.csv")
NSX = {r["code"]: r["name"] for r in csv.DictReader(open(NSX_PATH, encoding="utf-8"))} if os.path.exists(NSX_PATH) else {}

kept, excluded = [], []
for name, code, gics in asx:
    reason = None
    nsx_name = NSX.get(code) or NSX.get(code[:3])
    if nsx_name and key(nsx_name).split(" ")[0] == key(name).split(" ")[0]: reason = "Quoted on the NSX, not the ASX (listed under NSX)"
    elif code in NOT_COMPANIES: reason = NOT_COMPANIES[code]
    elif re.search(r"\bETF\b", name): reason = "Exchange traded fund"
    elif SECURITISATION.search(name) and gics in ("Not Applic", "Class Pend"): reason = "Securitisation or debt trust"
    if reason:
        excluded.append({"exchange": "ASX", "code": code, "name": name, "reason": reason})
        continue
    kept.append({"name": tidy_name(name, code), "asx": code, "nzx": "", "gics": gics, "k": key(name)})

by_key = {c["k"]: c for c in kept}
manual_match = {"BGP": "BGP", "THL": "THL", "ATM": "A2M", "AFT": "AFP", "SML": "SM1", "SUM": "SNZ", "AIR": "AIZ", "MPG": "MPP", "MEL": "MEZ"}
by_code = {c["asx"]: c for c in kept}
for row in nzx:
    code, name = row["code"], row["name"]
    hit = by_code.get(manual_match.get(code, "")) or by_key.get(key(name))
    if hit and not hit["nzx"]:
        hit["nzx"] = code
        hit["name"] = name.strip()  # NZX names are already in proper case
        continue
    kept.append({"name": name.strip(), "asx": "", "nzx": code, "gics": NZX_SECTORS.get(code, "Class Pend"), "k": key(name)})

GICS_FIX = {"Not Applic": "Investment Companies & Funds", "Class Pend": "Not yet classified"}
slugs = {}
for c in kept:
    c["gics"] = GICS_FIX.get(c["gics"], c["gics"])
    s = slugify(c["name"]) or (c["asx"] or c["nzx"]).lower()
    if s in slugs:
        s = f"{s}-{(c['asx'] or c['nzx']).lower()}"
    slugs[s] = 1
    c["slug"] = s

kept.sort(key=lambda c: c["name"].upper())
with open(os.path.join(OUT, "companies.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["slug", "name", "asx_code", "nzx_code", "gics_industry_group"])
    for c in kept:
        w.writerow([c["slug"], c["name"], c["asx"], c["nzx"], c["gics"]])
with open(os.path.join(OUT, "excluded.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["exchange", "code", "name", "reason"])
    w.writeheader(); w.writerows(excluded)

dual = sum(1 for c in kept if c["asx"] and c["nzx"])
print(f"kept {len(kept)} companies ({dual} dual-listed), excluded {len(excluded)}")

