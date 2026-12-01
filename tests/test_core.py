from PIL import Image
from core import *
from common_names import lay_name

def sp(order, family, genus, species, score):
    return dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Insecta"},
                order=order, family=family, genus=genus, species=species, score=score)

preds = [
    sp("Coleoptera", "Chrysomelidae", "Microctenochira", "Microctenochira a", 0.20),
    sp("Coleoptera", "Chrysomelidae", "Microctenochira", "Microctenochira b", 0.15),
    sp("Coleoptera", "Chrysomelidae", "Charidotella", "Charidotella c", 0.25),
    sp("Coleoptera", "Coccinellidae", "Harmonia", "Harmonia d", 0.10),
    sp("Hemiptera", "Pentatomidae", "Nezara", "Nezara e", 0.30),
]
t = rollup(preds, n_views=1)
acc, ten, alt = walk(t, 0.5)
print("accepted :", [(r, n, round(c, 2)) for r, n, c in acc])
print("tentative:", [(r, n, round(c, 2)) for r, n, c in ten])
print("alts     :", [(r, n, round(c, 2)) for r, n, c in alt])
assert [r for r, _, _ in acc][-1] == "family"          # stops at family (genus is only 35%)
assert ten[0][0] == "genus" and alt[0][1] == "Microctenochira"

# a lower threshold should go deeper
acc2, _, _ = walk(t, 0.30)
assert acc2[-1][0] == "genus"

# image views: tall phone photo -> every view must be square
img = Image.new("RGB", (3000, 4000), (10, 120, 30))
views = make_views(img, multi=True)
assert len(views) == 4 and all(v.size[0] == v.size[1] for _, v in views)
assert len(make_views(img, multi=False)) == 1
# common names
sp1 = dict(preds[0], common_name="Tortoise beetle A")
sp2 = dict(preds[1], common_name="")
sp3 = dict(preds[2], common_name="Charidotella c")        # same as binomial -> ignored
cn = derive_common([sp1, sp2, sp3])
assert cn["species"]["Microctenochira a"] == "Tortoise beetle A"
assert cn["genus"]["Microctenochira"] == "Tortoise beetle A"
assert "Charidotella" not in cn["genus"]
assert lay_name("Drosophila")[0].startswith("fruit flies")
assert lay_name("Unknownus", "big beetle") == ("e.g., big beetle", True)
assert lay_name("Unknownus", "big beetle", exact=True) == ("big beetle", False)
assert lay_name("Unknownus") == (None, False)
print("all tests passed")
