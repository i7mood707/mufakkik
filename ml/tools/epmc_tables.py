"""Search Europe PMC open-access full texts and list tables holding H2, CO, CO2 and CH4 (>= 5 rows).
Usage: python -I epmc_tables.py OUTDIR "query" [max]     |   python -I epmc_tables.py --dump file.xml
Requests are 1 s apart. Full text from https://www.ebi.ac.uk/europepmc/webservices/rest/{PMCID}/fullTextXML"""
import html as H, json, re, subprocess, sys, time, urllib.parse
from pathlib import Path

def get(url):
    return subprocess.run(["curl", "-sL", url], capture_output=True, text=True).stdout

def tables(x):
    out = []
    for m in re.finditer(r"<table-wrap\b.*?</table-wrap>", x, re.S):
        t = m.group(0)
        cap = re.search(r"<caption>(.*?)</caption>", t, re.S); lab = re.search(r"<label>(.*?)</label>", t, re.S)
        cap = re.sub(r"\s+", " ", H.unescape(re.sub("<[^>]+>", "", (lab.group(1) + " " if lab else "") + (cap.group(1) if cap else "")))).strip()
        rows = [[re.sub(r"\s+", " ", H.unescape(re.sub("<[^>]+>", "", c))).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                for tr in re.findall(r"<tr.*?</tr>", t, re.S)]
        foot = re.search(r"<table-wrap-foot>(.*?)</table-wrap-foot>", t, re.S)
        out.append((cap, rows, re.sub(r"\s+", " ", H.unescape(re.sub("<[^>]+>", "", foot.group(1)))).strip() if foot else ""))
    return out

if sys.argv[1] == "--dump":
    x = open(sys.argv[2], encoding="utf-8").read()
    lic = re.search(r"<license[^>]*>(.*?)</license>", x, re.S)
    print("LICENSE:", re.sub(r"\s+", " ", re.sub("<[^>]+>", "", lic.group(1)))[:200] if lic else "?")
    for cap, rows, foot in tables(x):
        print("\n### " + cap[:250])
        for r in rows: print("  " + " | ".join(r))
        if foot: print("  FOOT: " + foot[:400])
    sys.exit()

out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
q, mx = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 50
url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&pageSize=%d&resultType=lite&query=" % mx
       + urllib.parse.quote(f"({q}) AND OPEN_ACCESS:y AND HAS_FT:y"))
res = json.loads(get(url)).get("resultList", {}).get("result", [])
for r in res:
    pmc = r.get("pmcid")
    if not pmc: continue
    f = out / f"{pmc}.xml"
    if not f.exists():
        f.write_text(get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML")); time.sleep(1)
    x = f.read_text()
    hits = [(c, len(rows)) for c, rows, _ in tables(x)
            if all(re.search(k, str(rows) + c) for k in (r"H ?2|H₂", r"\bCO\b", r"CO ?2|CO₂", r"CH ?4|CH₄")) and len(rows) >= 5]
    if hits:
        print(f"{pmc} | {r.get('pubYear')} | {r.get('journalTitle','')[:25]} | {r.get('title','')[:90]}")
        for c, n in hits: print(f"     {n:3d} rows | {c[:130]}")
