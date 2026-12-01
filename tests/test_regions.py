"""Offline tests for the region builder and the truth-file helper."""
import os
import tempfile

from build_region import collect_species, find_places, resolve_taxon_id, slugify, write_region_file
from make_truth_template import list_photos, write_template
from region import parse_region_text

assert slugify("Yellowstone National Park, WY") == "yellowstone_national_park_wy"

# paginated species_counts: 3 species over 2 pages of 2
def species_item(name, count, rank="species"):
    return {"count": count, "taxon": {"name": name, "rank": rank}}

pages = {1: {"total_results": 3, "results": [species_item("Apis mellifera", 9), species_item("Bombus ternarius", 1)]},
         2: {"total_results": 3, "results": [species_item("Cassida rubiginosa", 5), species_item("Cassida", 2, "genus")]}}
seen = []
def fake_fetch(path, params):
    seen.append((path, params["page"], params["taxon_id"], params["place_id"]))
    return pages.get(params["page"], {"total_results": 3, "results": []})

names = collect_species(fake_fetch, {"place_id": 14}, taxon_id=47158, per_page=2)
assert names == {"Apis mellifera", "Bombus ternarius", "Cassida rubiginosa"}      # genus-rank row ignored
assert [s[1] for s in seen] == [1, 2] and seen[0][0] == "observations/species_counts"
assert collect_species(fake_fetch, {"place_id": 14}, 47158, min_obs=2, per_page=2) == {"Apis mellifera", "Cassida rubiginosa"}

assert find_places(lambda p, q: {"results": [{"id": 5, "display_name": "Maryland, US"}, {"name": "x"}]}, "Maryland") == [(5, "Maryland, US")]
assert resolve_taxon_id(lambda p, q: {"results": [{"id": 1, "name": "Insectivora"}, {"id": 47158, "name": "Insecta"}]}, "Insecta", "class") == 47158
assert resolve_taxon_id(lambda p, q: {"results": []}, "Nothing", "order") is None

# the written file is readable by the app's region parser
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "test.txt")
    n_genera = write_region_file(path, names, "Test place")
    assert n_genera == 3
    assert parse_region_text(open(path).read()) == {"Apis", "Bombus", "Cassida"}

    # truth template
    for n in ("a.jpg", "b.PNG", "c.heic", "notes.txt"):
        open(os.path.join(d, n), "w").close()
    photos, heic = list_photos(d)
    assert photos == ["a.jpg", "b.PNG"] and heic == ["c.heic"]
    out = os.path.join(d, "truth.csv")
    write_template(photos, out)
    assert open(out).read().splitlines() == ["filename,order,family,genus,species", "a.jpg,,,,", "b.PNG,,,,"]
print("region tests passed")
