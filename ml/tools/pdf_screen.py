"""Download open-access PDFs (repository copies listed by OpenAlex) and screen them for printed gas-composition tables.
Usage: python -I pdf_screen.py LIST.json OUTDIR > report.tsv
A paper is a candidate when its text has rows starting with H2, CO, CO2 and CH4 that each carry >= 3 numbers
(a table, not a figure) and mentions an equivalence ratio. Only screening: nothing is extracted into training here."""
import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

lst = json.load(open(sys.argv[1])); out = Path(sys.argv[2]); out.mkdir(exist_ok=True)
NUM = r"[-−]?\d+(?:[.,]\d+)?"
ROW = {g: re.compile(rf"^\s*{p}\b[^\n]*?(?:{NUM}[^\n0-9]+){{2,}}{NUM}", re.M)
       for g, p in [("H2", r"H\s?2|H₂"), ("CO", r"CO(?!\s?2|₂)"), ("CO2", r"CO\s?2|CO₂"), ("CH4", r"CH\s?4|CH₄")]}


def one(item):
    doi, v = item
    f = out / (re.sub(r"[^\w.-]", "_", doi) + ".pdf")
    if not f.exists():
        subprocess.run(["curl", "-sL", "-A", "Mozilla/5.0", "-m", "90", "-o", str(f), v["pdf"]], capture_output=True)
    head = f.read_bytes()[:5] if f.exists() else b""
    if head != b"%PDF-":
        return (doi, "not_pdf", 0, "", v.get("title") or "")
    t = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True).stdout
    rows = {g: len(r.findall(t)) for g, r in ROW.items()}
    er = bool(re.search(r"equivalence ratio|\bER\s*[=:]", t, re.I))
    ok = all(rows.values()) and er
    return (doi, "CANDIDATE" if ok else "no", min(rows.values()), "ER" if er else "", (v.get("title") or "")[:120])


with ThreadPoolExecutor(6) as ex:
    for r in ex.map(one, lst.items()):
        print("\t".join(map(str, r)), flush=True)
