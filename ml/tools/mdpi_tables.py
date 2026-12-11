"""Fetch MDPI article pages (politely, 2 s apart) and list tables that hold gas composition.
Usage: python -I mdpi_tables.py OUTDIR doi1 doi2 ...   (prints, per article, tables mentioning H2 and CO)
Also: python -I mdpi_tables.py --dump page.html  -> print all tables as text rows."""
import html as H, re, subprocess, sys, time
from pathlib import Path

def tables(h):
    out = []
    for m in re.finditer(r'<table.*?</table>', h, re.S):
        pre = h[max(0, m.start() - 4000):m.start()]
        caps = re.findall(r'<b>(Table [A-Z]?\d+\.?)</b>(.*?)</div>', pre, re.S)
        cap = (caps[-1][0] + ' ' + re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', '', caps[-1][1])))).strip() if caps else ''
        rows = []
        for tr in re.findall(r'<tr.*?</tr>', m.group(0), re.S):
            cells = [re.sub(r'\s+', ' ', H.unescape(re.sub('<[^>]+>', '', c))).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.S)]
            rows.append(cells)
        out.append((cap, rows))
    # MDPI repeats each table (inline + popup): keep first of identical
    seen, uniq = set(), []
    for cap, rows in out:
        k = str(rows)
        if k not in seen:
            seen.add(k); uniq.append((cap, rows))
    return uniq

if sys.argv[1] == "--dump":
    h = open(sys.argv[2], encoding="utf-8", errors="ignore").read()
    for cap, rows in tables(h):
        print("\n### " + cap)
        for r in rows: print("  " + " | ".join(r))
    sys.exit()

out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
for doi in sys.argv[2:]:
    f = out / (doi.replace("/", "_") + ".html")
    if not f.exists():
        url = subprocess.run(["curl", "-sL", "-A", "Mozilla/5.0", "-o", "/dev/null", "-w", "%{url_effective}", "https://doi.org/" + doi], capture_output=True, text=True).stdout
        subprocess.run(["curl", "-sL", "-A", "Mozilla/5.0", "-o", str(f), url.rstrip("/") + "/htm"])
        time.sleep(2)
    h = f.read_text(encoding="utf-8", errors="ignore")
    title = re.search(r'<title>([^<]*)', h); lic = "CC BY" if "creativecommons.org/licenses/by/" in h else "?"
    hits = [(c, len(r)) for c, r in tables(h) if all(re.search(k, str(r)) for k in (r"H ?2|H₂", r"\bCO\b", r"CO ?2|CO₂", r"CH ?4|CH₄")) and len(r) >= 5]
    print(f"{doi} | {lic} | {(title.group(1).strip() if title else '')[:90]}")
    for c, n in hits: print(f"     {n:3d} rows | {c[:120]}")
