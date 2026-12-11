"""Harvest open-access works about biomass gasification from OpenAlex (cursor paging, 1 request/s).
Usage: python -I oa_harvest.py OUT.json
Keeps doi, title, year, venue, license, pmcid, oa url. No scientific numbers are produced here; this only lists sources."""
import json, subprocess, sys, time, urllib.parse

QUERIES = [
    "biomass gasification", "air gasification", "gasifier producer gas", "syngas composition biomass",
    "fluidized bed gasification", "downdraft gasifier", "updraft gasifier", "equivalence ratio gasification",
    "steam gasification biomass", "oxygen gasification biomass", "gasification agricultural residues",
    "gasification wood", "gasification straw", "gasification husk", "gasification pellets",
    "gasification palm", "gasification olive", "gasification sawdust", "gasification bagasse",
    "gasification hydrogen rich gas biomass", "co-gasification biomass", "gasification tar biomass",
]
FILTER = "is_oa:true,type:article,from_publication_date:2000-01-01"


def get(url):
    r = subprocess.run(["curl", "-s", "-m", "60", url], capture_output=True, text=True)
    return json.loads(r.stdout)


out = {}
for q in QUERIES:
    cursor, n = "*", 0
    while cursor and n < 1000:
        url = ("https://api.openalex.org/works?" + urllib.parse.urlencode({
            "search": q, "filter": FILTER, "per_page": 200, "cursor": cursor,
            "select": "doi,title,publication_year,primary_location,best_oa_location,ids"}))
        try:
            d = get(url)
        except Exception as e:
            print("error", q, e, flush=True); time.sleep(5); break
        for r in d.get("results", []):
            doi = (r.get("doi") or "").replace("https://doi.org/", "").lower()
            if not doi or doi in out:
                continue
            src = ((r.get("primary_location") or {}).get("source") or {}).get("display_name")
            oa = r.get("best_oa_location") or {}
            out[doi] = dict(title=r.get("title"), year=r.get("publication_year"), venue=src,
                            license=oa.get("license"), oa_url=oa.get("landing_page_url"), pdf=oa.get("pdf_url"),
                            pmcid=(r.get("ids") or {}).get("pmcid"))
        n += len(d.get("results", []))
        cursor = d.get("meta", {}).get("next_cursor")
        time.sleep(1)
    print(f"{q}: total unique {len(out)}", flush=True)
json.dump(out, open(sys.argv[1], "w"), indent=0)
