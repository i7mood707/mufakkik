"""Collect openly licensed photos of farm-scale residue piles (Wikimedia Commons + Openverse).

    python collect_piles.py                     # all classes
    python collect_piles.py --only straw wood   # some classes

Saves data/piles/<class>/<id>.jpg and appends to data/piles/sources.csv (licence, author, link per photo).
Black-and-white photos, maps, drawings and tiny images are skipped. A human still reviews the result.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ML = Path(__file__).resolve().parent
UA = {"User-Agent": "MufakkikDatasetBuilder/0.1 (student research prototype; python-urllib)"}
COMMONS = "https://commons.wikimedia.org/w/api.php?"
OPENVERSE = "https://api.openverse.org/v1/images/?"
THUMB_WIDTH = 500  # a standard Commons thumbnail width, so no new thumbnails are generated

# class -> (Commons categories, searches run on both Commons and Openverse)
SOURCES = {
    "palm_fronds": (["Palm fronds", "Phoenix dactylifera (leaves)", "Phoenix dactylifera (trunks)"],
                    ["dry palm fronds", "date palm fronds", "palm frond pile", "dead palm fronds", "cut palm fronds",
                     "palm tree trimming", "date palm pruning", "palm fronds waste", "fallen palm fronds",
                     "date palm farm"]),
    "straw": (["Straw bales", "Round straw bales", "Rectangular straw bales", "Bales of hay or straw", "Haystacks",
               "Straw"],
              ["straw bales field", "straw stack", "haystack", "straw pile", "rice straw", "wheat straw",
               "hay bales stack", "baled straw"]),
    "wood": (["Brush piles", "Woodchips", "Sawdust", "Log piles", "Slash (logging)"],
             ["brush pile", "pruning waste", "orchard prunings", "pile of branches", "tree branches pile",
              "slash pile", "wood chips pile", "sawdust pile", "tree cuttings pile"]),
    "crop_residue": (["Bagasse", "Rice husks", "Corn stover", "Maize stalks", "Stubble"],
                     ["corn stover", "corn stalks field", "bagasse pile", "rice husk pile", "crop residue",
                      "sugarcane trash", "cotton stalks", "maize stalks pile", "harvest residue"]),
    "manure": (["Dung heaps", "Manure heaps", "Cow dung", "Dung cakes"],
               ["manure pile", "dung heap", "manure heap farm", "cow dung cakes", "chicken manure",
                "farmyard manure", "cattle manure"]),
    "green_waste": (["Green waste", "Yard waste", "Compost heaps", "Windrow composting"],
                    ["green waste pile", "garden waste pile", "compost windrow", "leaves pile",
                     "grass clippings pile", "green waste composting"]),
}
SKIP_CATEGORY = re.compile(
    r"containers|bins|statistics|maps|logos|\bart\b|sculpture|painting|manuscript|drawing|palm sunday|craft|weaving|"
    r"\bfans?\b|hats|roof|theft|drives|stamps|ships|locomotive|rolling stock|automobile|people|construction|"
    r"illustrations|diagrams|museum|videos|audio|toilets|spreaders|machines|vehicles", re.I)
SKIP_TITLE = re.compile(r"map|logo|diagram|chart|graph|stamp|painting|poster|drawing|manuscript|\.svg|\.pdf|\.tif",
                        re.I)

locks = {"commons": threading.Lock(), "openverse": threading.Lock(), "files": threading.Lock()}
last_call = {"commons": 0.0, "openverse": 0.0, "files": 0.0}
SPACING = {"commons": 0.25, "openverse": 1.5, "files": 0.25}


def fetch(url: str, host: str = "files", tries: int = 6) -> bytes:
    for attempt in range(tries):
        with locks[host]:
            wait = last_call[host] + SPACING[host] - time.time()
            if wait > 0:
                time.sleep(wait)
            last_call[host] = time.time()
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()
        except urllib.error.HTTPError as error:
            if error.code in (429, 503) and attempt < tries - 1:
                time.sleep(int(error.headers.get("Retry-After") or 0) or 10 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(5)


def clean(html: str | None) -> str:
    return re.sub(r"<[^>]+>", "", html or "").strip()[:200]


# ---------- Wikimedia Commons ----------

def commons(**params) -> dict:
    params.update(action="query", format="json", maxlag=10)
    return json.loads(fetch(COMMONS + urllib.parse.urlencode(params), "commons"))


INFO = dict(prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=THUMB_WIDTH,
            iiextmetadatafilter="LicenseShortName|Artist")


def commons_pages(limit: int, **params):
    got = 0
    while got < limit:
        data = commons(**params)
        for page in data.get("query", {}).get("pages", {}).values():
            if "imageinfo" not in page:
                continue
            info, meta = page["imageinfo"][0], page["imageinfo"][0].get("extmetadata", {})
            yield {"id": f"c{page['pageid']}", "title": page["title"], "width": info.get("width", 0),
                   "height": info.get("height", 0), "url": info.get("thumburl") or info["url"],
                   "license": clean(meta.get("LicenseShortName", {}).get("value")),
                   "author": clean(meta.get("Artist", {}).get("value")), "source": info["descriptionurl"]}
            got += 1
        if "continue" not in data:
            return
        params.update(data["continue"])


MAX_CATEGORIES = 30  # per class; deep category trees otherwise take hours


def commons_category(category: str, depth: int, seen: set[str], limit: int):
    if category in seen or limit <= 0 or len(seen) >= MAX_CATEGORIES:
        return
    seen.add(category)
    print(f"  category {len(seen)}: {category}", flush=True)
    got = 0
    for record in commons_pages(limit, generator="categorymembers", gcmtitle=f"Category:{category}",
                                gcmtype="file", gcmlimit=200, **INFO):
        got += 1
        yield record
    if depth <= 0:
        return
    data = commons(list="categorymembers", cmtitle=f"Category:{category}", cmtype="subcat", cmlimit=200)
    for sub in data.get("query", {}).get("categorymembers", []):
        name = sub["title"].split(":", 1)[1]
        if not SKIP_CATEGORY.search(name):
            yield from commons_category(name, depth - 1, seen, limit - got)


def commons_search(query: str, limit: int):
    yield from commons_pages(limit, generator="search", gsrsearch=f"filetype:bitmap {query}", gsrnamespace=6,
                             gsrlimit=50, **INFO)


# ---------- Openverse (mostly Flickr) ----------

def openverse_search(query: str, pages: int = 6):
    for page in range(1, pages + 1):
        try:
            data = json.loads(fetch(OPENVERSE + urllib.parse.urlencode(
                {"q": query, "page_size": 20, "page": page, "category": "photograph", "mature": "false"}),
                "openverse"))
        except urllib.error.HTTPError:
            return  # anonymous access stops after a few pages
        for item in data.get("results", []):
            if item.get("source") == "wikimedia":
                continue  # Commons is searched directly
            yield {"id": f"o{item['id'][:12]}", "title": item.get("title") or "", "width": item.get("width") or 9999,
                   "height": item.get("height") or 9999, "url": item["url"],
                   "license": f"{item.get('license', '')} {item.get('license_version') or ''}".strip(),
                   "author": item.get("creator") or "", "source": item.get("foreign_landing_url") or item["url"]}
        if page >= data.get("page_count", 0):
            return


# ---------- download ----------

def save(record: dict, folder: Path, hashes: set[str]) -> str | None:
    """Download one image; return a reason when skipped."""
    if SKIP_TITLE.search(record["title"]):
        return "title"
    if min(record["width"], record["height"]) < 300:
        return "small"
    data = fetch(record["url"])
    digest = hashlib.md5(data).hexdigest()
    with locks["files"]:
        if digest in hashes:
            return "duplicate"
        hashes.add(digest)
    image = Image.open(io.BytesIO(data)).convert("RGB")
    if min(image.size) < 200:
        return "small"
    image.thumbnail((800, 800))
    pixels = np.asarray(image.resize((64, 64)), np.float32)
    if np.abs(pixels - pixels.mean(2, keepdims=True)).mean() < 6:  # black-and-white or sepia
        return "grayscale"
    image.save(folder / f"{record['id']}.jpg", quality=88)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ML / "data" / "piles")
    parser.add_argument("--per-class", type=int, default=600)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    # Never train on the photos used for the earlier outside tests.
    excluded = set()
    for old in (ML / "data" / "test_piles" / "sources.csv", ML / "data" / "web_test" / "sources.csv"):
        if old.exists():
            excluded |= {row["source"] for row in csv.DictReader(old.open())}

    sources_path = args.out / "sources.csv"
    fields = ["file", "class", "id", "title", "origin", "license", "author", "source"]
    rows = list(csv.DictReader(sources_path.open())) if sources_path.exists() else []
    taken = {row["source"] for row in rows}
    hashes: set[str] = set()

    for name, (categories, queries) in SOURCES.items():
        if args.only and name not in args.only:
            continue
        folder = args.out / name
        folder.mkdir(exist_ok=True)
        candidates: dict[str, tuple[dict, str]] = {}
        seen: set[str] = set()
        for category in categories:
            for record in commons_category(category, 2, seen, args.per_class):
                candidates.setdefault(record["source"], (record, f"commons-category:{category}"))
        for query in queries:
            print(f"  search: {query}", flush=True)
            for record in commons_search(query, 100):
                candidates.setdefault(record["source"], (record, f"commons-search:{query}"))
            for record in openverse_search(query):
                candidates.setdefault(record["source"], (record, f"openverse:{query}"))
        todo = [(r, origin) for source, (r, origin) in candidates.items()
                if source not in taken and source not in excluded]
        print(f"{name}: {len(candidates)} candidates, downloading up to {args.per_class}", flush=True)

        def work(item):
            record, origin = item
            try:
                return record, origin, save(record, folder, hashes)
            except Exception as error:  # noqa: BLE001 - one bad file must not stop the run
                return record, origin, f"error {type(error).__name__}"

        reasons: dict[str, int] = {}
        saved = 0
        with ThreadPoolExecutor(4) as pool:
            for start in range(0, len(todo), 40):  # small batches, so we stop once there are enough
                if saved >= args.per_class:
                    break
                for record, origin, reason in pool.map(work, todo[start:start + 40]):
                    if reason:
                        reasons[reason] = reasons.get(reason, 0) + 1
                        continue
                    saved += 1
                    taken.add(record["source"])
                    rows.append({"file": f"{name}/{record['id']}.jpg", "class": name, "id": record["id"],
                                 "title": record["title"], "origin": origin, "license": record["license"],
                                 "author": record["author"], "source": record["source"]})
        print(f"{name}: saved {saved}, skipped {reasons}", flush=True)
        with sources_path.open("w", newline="") as handle:  # written after every class
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
