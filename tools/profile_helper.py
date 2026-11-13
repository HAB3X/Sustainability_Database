import json, sys
D = "13 November 2026"
def c(t, *s): return {"t": t, "s": list(s)}
def a(t): return {"t": t, "basis": "assessment"}
def R(author, year, title, url): return {"author": author, "year": year, "title": title, "url": url}
def mk(slug, hq, founded, emp, web, summary, does, flags, rating, why, target, points, strengths, concerns, gov, people, sdgs, refs):
    p = {"slug": slug, "headquarters": hq, "founded": founded, "employees": emp, "website": web, "last_reviewed": D,
         "summary": summary, "does": does, "flags": flags,
         "rating": dict(zip(["climate", "environment", "social", "governance"], rating), why=why),
         "climate": {"target": target, "points": points}, "strengths": strengths, "concerns": concerns,
         "governance": {"iss": None, "points": gov}, "people": people, "sdgs": sdgs, "references": refs}
    json.dump(p, open(f"/home/claude/sustainability_database/data/profiles/{slug}.json", "w"), indent=2, ensure_ascii=False)
def F(label, level, note, *s):
    f = {"label": label, "level": level, "note": note}
    if s: f["s"] = list(s)
    return f
def remove_ref(slug, n):
    path=f"/home/claude/sustainability_database/data/profiles/{slug}.json"; p=json.load(open(path))
    del p["references"][n-1]
    def walk(x):
        if isinstance(x,dict):
            if isinstance(x.get("s"),list): x["s"]=sorted({m-1 if m>n else m for m in x["s"] if m!=n})
            for k,v in x.items():
                if k!="references": walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(p); json.dump(p,open(path,"w"),indent=2,ensure_ascii=False)
