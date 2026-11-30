"""
Build a regional insect list from iNaturalist and save it in the regions/ folder,
where the app picks it up automatically (it appears in the Region dropdown).

Examples:
  python build_region.py "California"
  python build_region.py "Maryland"
  python build_region.py "Yellowstone National Park" --name yellowstone
  python build_region.py --lat 44.43 --lng -110.59 --radius 40 --name yellowstone_area

Needs internet. It uses iNaturalist's public API, which asks for at most 60 requests per
minute, so the script pauses between requests. A big state can take several minutes.

What goes into the list: species with at least one research-grade iNaturalist
observation in the place. iNaturalist returns at most 10,000 records per query, so the
script asks separately for each major insect order and combines the results.
Because lists come from what people have recorded, rare or unrecorded insects can be
missing. The app matches by GENUS, which softens this, and you can always switch the
region to "Everywhere".
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.inaturalist.org/v1"
PER_PAGE = 200
MAX_RECORDS = 10000      # iNaturalist's cap per set of identical queries
ORDERS = ["Coleoptera", "Lepidoptera", "Diptera", "Hymenoptera", "Hemiptera", "Orthoptera",
          "Odonata", "Blattodea", "Mantodea", "Neuroptera", "Dermaptera", "Phasmatodea",
          "Trichoptera", "Ephemeroptera", "Plecoptera", "Thysanoptera", "Psocodea",
          "Mecoptera", "Megaloptera", "Raphidioptera", "Siphonaptera"]


# ---------------------------- network ----------------------------
def api_get(path, params, retries=2):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers={"User-Agent": "insect-id-region-builder/1.0"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.load(resp)
            time.sleep(1.1)                       # stay under the rate limit
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                print("  rate limited, waiting 30 seconds...")
                time.sleep(30)
                continue
            raise


# ---------------------- logic (testable offline) ----------------------
def slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "region"


def find_places(fetch, query):
    data = fetch("places/autocomplete", {"q": query, "per_page": 10})
    return [(p["id"], p.get("display_name") or p.get("name") or str(p["id"]))
            for p in data.get("results", []) if "id" in p]


def resolve_taxon_id(fetch, name, rank):
    data = fetch("taxa", {"q": name, "rank": rank, "per_page": 10})
    for t in data.get("results", []):
        if t.get("name", "").lower() == name.lower():
            return t["id"]
    return None


def collect_species(fetch, scope, taxon_id, min_obs=1, per_page=PER_PAGE):
    """All species names recorded in `scope` (a dict such as {'place_id': 14}) for one taxon."""
    names, page = set(), 1
    while True:
        params = dict(scope, taxon_id=taxon_id, rank="species", quality_grade="research",
                      per_page=per_page, page=page)
        data = fetch("observations/species_counts", params)
        results = data.get("results") or []
        for item in results:
            t = item.get("taxon") or {}
            if t.get("rank") == "species" and t.get("name") and item.get("count", 0) >= min_obs:
                names.add(t["name"])
        total = data.get("total_results", 0)
        if not results or page * per_page >= min(total, MAX_RECORDS):
            return names
        page += 1


def write_region_file(path, names, description):
    genera = {n.split()[0] for n in names}
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Insects recorded in {description}\n")
        f.write("# Source: iNaturalist research-grade observations (public API)\n")
        f.write(f"# Built {datetime.date.today().isoformat()}: {len(names)} species, {len(genera)} genera\n")
        f.write("# One scientific name per line. The app matches on genus and family.\n")
        for n in sorted(names):
            f.write(n + "\n")
    return len(genera)


# ------------------------------- CLI -------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("place", nargs="?", help='Place name, e.g. "Maryland" or "Yellowstone National Park"')
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lng", type=float)
    ap.add_argument("--radius", type=float, default=50, help="km around --lat/--lng (default 50)")
    ap.add_argument("--name", help="Name for the region (default: from the place name)")
    ap.add_argument("--pick", type=int, help="Choose search result N without asking")
    ap.add_argument("--min-obs", type=int, default=1, help="Skip species with fewer observations")
    ap.add_argument("--out-dir", default="regions")
    args = ap.parse_args()

    if args.lat is not None and args.lng is not None:
        scope = {"lat": args.lat, "lng": args.lng, "radius": args.radius}
        description = f"{args.radius:g} km around {args.lat}, {args.lng}"
        name = args.name or slugify(f"around {args.lat} {args.lng}")
    elif args.place:
        try:
            places = find_places(api_get, args.place)
        except urllib.error.URLError as e:
            sys.exit(f"Could not reach iNaturalist: {e}")
        if not places:
            sys.exit(f"No iNaturalist place found for '{args.place}'. Try a different spelling, or use --lat/--lng.")
        if args.pick:
            choice = args.pick - 1
        elif len(places) == 1:
            choice = 0
        else:
            for i, (_, label) in enumerate(places, 1):
                print(f"  {i}. {label}")
            choice = int(input("Which place? Enter a number: ")) - 1
        place_id, description = places[choice]
        scope = {"place_id": place_id}
        name = args.name or slugify(args.place)
    else:
        sys.exit("Give a place name, or --lat and --lng. Run with --help for examples.")

    insecta = resolve_taxon_id(api_get, "Insecta", "class")
    if not insecta:
        sys.exit("Could not look up the Insecta taxon on iNaturalist.")

    names = set()
    jobs = [("all insects", insecta)]
    for order in ORDERS:
        oid = resolve_taxon_id(api_get, order, "order")
        if oid:
            jobs.append((order, oid))
    for label, taxon_id in jobs:
        found = collect_species(api_get, scope, taxon_id, args.min_obs)
        names |= found
        print(f"  {label}: {len(found)} species (running total {len(names)})")

    if not names:
        sys.exit("No insect records found for that place.")
    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, name + ".txt")
    n_genera = write_region_file(path, names, description)
    print(f"\nSaved {len(names)} species / {n_genera} genera to {path}")
    print("Restart or refresh the app and pick it from the Region dropdown.")


if __name__ == "__main__":
    main()
