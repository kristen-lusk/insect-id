"""Tests for region filtering, engine filter logic (with a fake BioCLIP) and benchmark metrics."""
import os
import sys
import tempfile
import types

import pandas as pd

# ---------------- region parsing ----------------
from region import parse_region_text, region_mask

assert parse_region_text("# comment\nMicroctenochira bicolor\nCharidotella\n") == {"Microctenochira", "Charidotella"}
gbif = "scientificName\tgenus\tfamily\nApis mellifera Linnaeus, 1758\tApis\tApidae\nCassida rubiginosa\tCassida\tChrysomelidae\n"
assert parse_region_text(gbif) == {"Apis", "Cassida"}
csv_text = "species,count\nBombus ternarius,4\nBombus impatiens,9\n"
assert parse_region_text(csv_text) == {"Bombus"}
assert parse_region_text("") == set()
assert parse_region_text("charidotella  sexpunctata") == {"Charidotella"}

LABELS = pd.DataFrame([
    dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Insecta"}, order="Coleoptera", family="Chrysomelidae", genus="Microctenochira", species="Microctenochira a"),
    dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Insecta"}, order="Coleoptera", family="Chrysomelidae", genus="Charidotella", species="Charidotella b"),
    dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Insecta"}, order="Hymenoptera", family="Apidae", genus="Apis", species="Apis c"),
    dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Arachnida"}, order="Araneae", family="Salticidae", genus="Phidippus", species="Phidippus d"),
])
assert region_mask(LABELS, {"Microctenochira"}).tolist() == [True, False, False, False]
assert region_mask(LABELS, {"Chrysomelidae"}).tolist() == [True, True, False, False]  # family names work too

# ---------------- engine with a fake bioclip ----------------
import numpy as np

class _R:
    def __init__(self, label): self.label = label
    def get_label(self): return self.label

class FakeRank:
    CLASS, ORDER, GENUS, FAMILY, SPECIES = _R("class"), _R("order"), _R("genus"), _R("family"), _R("species")

class FakeClassifier:
    def __init__(self, model_str=None):
        self.txt_embeddings = np.arange(12).reshape(3, 4)          # [dim, n_labels], like pybioclip
        self.txt_names = [[f"name{i}"] for i in range(4)]
        self._subset_txt_embeddings = None
        self._subset_txt_names = None
        self.filter_calls = 0
        self.calls = []
    def get_label_data(self): return LABELS
    def get_txt_embeddings(self):
        return self.txt_embeddings if self._subset_txt_embeddings is None else self._subset_txt_embeddings
    def apply_filter(self, keep): self.filter_calls += 1
    def predict(self, images, rank, k=5):
        names = self.txt_names if self._subset_txt_names is None else self._subset_txt_names
        self.calls.append(([n[0] for n in names], k))
        return []

class StubbornClassifier(FakeClassifier):
    """Simulates a future pybioclip that ignores the attributes we set."""
    def get_txt_embeddings(self): return self.txt_embeddings

fake = types.ModuleType("bioclip")
fake.Rank, fake.TreeOfLifeClassifier, fake.BIOCLIP_V1_MODEL_STR = FakeRank, FakeClassifier, "v1-str"
sys.modules["bioclip"] = fake
import engine

ident = engine.Identifier("v2", insects_only=True)
clf = ident.clf
_, info = ident.predict(["img"], None, None)
assert clf.calls[-1] == (["name0", "name1", "name2"], 3) and info["n_labels"] == 3       # insects only, k capped

# region switching: same result as pybioclip's own apply_filter loop would give
toks = {"Microctenochira", "Charidotella", "Phidippus"}
_, info = ident.predict(["img"], toks, "california")
assert clf.calls[-1][0] == ["name0", "name1"] and info["n_labels"] == 2 and "matched" in info["region"]
reference = np.stack([clf.txt_embeddings[:, i] for i in [0, 1]], axis=1)
assert (clf._subset_txt_embeddings == reference).all()
assert clf.filter_calls == 0                       # the fast path was enough

_, info = ident.predict(["img"], {"Apis"}, "wyoming")
assert clf.calls[-1][0] == ["name2"]
_, info = ident.predict(["img"], None, None)       # back to everywhere
assert clf.calls[-1][0] == ["name0", "name1", "name2"]

# same scope twice is not rebuilt
count = {"n": 0}
orig = ident._set_subset
ident._set_subset = lambda m: (count.__setitem__("n", count["n"] + 1), orig(m))[1]
ident.predict(["img"], {"Apis"}, "wyoming"); ident.predict(["img"], {"Apis"}, "wyoming")
assert count["n"] == 1
ident._set_subset = orig

# a list that matches nothing raises, and leaves the previous scope in place
try:
    ident.predict(["img"], {"Nonexistentus"}, "bad")
    raise AssertionError("expected ValueError")
except ValueError as e:
    assert "matched none" in str(e)
ident.predict(["img"], None, None)
assert clf.calls[-1][0] == ["name0", "name1", "name2"]

# not insects-only: everywhere means no subset at all, and region lists can include the spider
ident_all = engine.Identifier("v1", insects_only=False)
ident_all.predict(["img"], None, None)
assert ident_all.clf._subset_txt_names is None and ident_all.clf.calls[-1][1] == 4
ident_all.predict(["img"], {"Phidippus", "Apis"}, "x")
assert ident_all.clf.calls[-1][0] == ["name2", "name3"]

# safety net: if the library ignores our subset, fall back to apply_filter
engine.TreeOfLifeClassifier = StubbornClassifier
odd = engine.Identifier("v2", insects_only=True)
odd.predict(["img"], {"Apis"}, "x")
assert odd.clf.filter_calls == 1

# ---------------- metrics ----------------
from core import rollup
from metrics import confident_errors, format_report, parse_truth, summarize

def sp(order, family, genus, species, score):
    return dict(kingdom="Animalia", phylum="Arthropoda", **{"class": "Insecta"},
                order=order, family=family, genus=genus, species=species, score=score)

def record(name, truth, preds):
    return {"filename": name, "truth": truth, "totals": rollup(preds, 1)}

right = record("a.jpg", parse_truth(dict(order="Coleoptera", family="Chrysomelidae", genus="Microctenochira")),
               [sp("Coleoptera", "Chrysomelidae", "Microctenochira", "Microctenochira a", 0.8),
                sp("Hemiptera", "Pentatomidae", "Nezara", "Nezara e", 0.2)])
wrong_genus = record("b.jpg", parse_truth(dict(order="Coleoptera", family="Chrysomelidae", genus="Microctenochira")),
                     [sp("Coleoptera", "Chrysomelidae", "Charidotella", "Charidotella b", 0.7),
                      sp("Coleoptera", "Chrysomelidae", "Microctenochira", "Microctenochira a", 0.2),
                      sp("Hemiptera", "Pentatomidae", "Nezara", "Nezara e", 0.1)])
assert parse_truth(dict(genus="Apis", species="mellifera")) == {"genus": "Apis", "species": "Apis mellifera"}

s = summarize([right, wrong_genus], [0.5])
assert s["ranking"]["genus"] == {"n": 2, "top1": 0.5, "top5": 1.0}      # truth is runner-up in photo b
assert s["threshold"][("genus", 0.5)] == {"n": 2, "committed": 2, "correct": 1}
assert s["threshold"][("order", 0.5)] == {"n": 2, "committed": 2, "correct": 2}
errs = confident_errors([right, wrong_genus], 0.5)
assert errs == [("b.jpg", "genus", "Charidotella", "Microctenochira", errs[0][4])]
assert "top5" in format_report(s, [0.5])
# ---------------- taxonomy check ----------------
from metrics import explain_mismatch

TAX = pd.DataFrame([
    dict(order="Coleoptera", family="Erotylidae", genus="Gibbifer", species="Gibbifer californicus"),
    dict(order="Coleoptera", family="Staphylinidae", genus="Nicrophorus", species="Nicrophorus americanus"),
    dict(order="Coleoptera", family="Chrysomelidae", genus="Cassida", species="Cassida rubiginosa"),
])
cols = {r: r for r in ("order", "family", "genus", "species")}
# species moved to another genus: same epithet found elsewhere
msg = explain_mismatch(TAX, cols, "species", "Cypherotylus californicus", {"genus": "Cypherotylus"})
assert "Gibbifer californicus" in msg and "may have been moved" in msg
# genus the model doesn't have
assert "never output" in explain_mismatch(TAX, cols, "genus", "Cypherotylus", {})
# family lumped differently: model files the genus under another family
msg = explain_mismatch(TAX, cols, "family", "Silphidae", {"genus": "Nicrophorus", "family": "Silphidae"})
assert "does not exist as a family" in msg
TAX2 = pd.concat([TAX, pd.DataFrame([dict(order="Coleoptera", family="Silphidae", genus="Thanatophilus", species="Thanatophilus x")])])
msg = explain_mismatch(TAX2, cols, "family", "Silphidae", {"genus": "Nicrophorus", "family": "Silphidae"})
assert "classification difference" in msg and "Staphylinidae" in msg
# "californicus" is a very common epithet: narrow to the sheet's family, or use the app's own answer
BIG = pd.concat([TAX, pd.DataFrame([
    dict(order="Coleoptera", family="Chrysomelidae", genus="Acanthoscelidius", species="Acanthoscelidius californicus"),
    dict(order="Coleoptera", family="Salpingidae", genus="Aegialites", species="Aegialites californicus"),
    dict(order="Orthoptera", family="Acrididae", genus="Aeoloplides", species="Aeoloplides californicus")])])
msg = explain_mismatch(BIG, cols, "species", "Cypherotylus californicus", {"order": "Coleoptera", "family": "Erotylidae"})
assert "Gibbifer californicus" in msg and "Aegialites" not in msg
msg = explain_mismatch(BIG, cols, "species", "Cypherotylus californicus", {}, predicted="Gibbifer californicus")
assert "most likely moved between genera" in msg
msg = explain_mismatch(BIG, cols, "species", "Cypherotylus californicus", {}, predicted="Nicrophorus americanus")
assert "may have been moved" in msg
# a genuine miss
assert "genuine miss" in explain_mismatch(TAX, cols, "genus", "Cassida", {})
# ---------------- alternatives in the answer sheet ----------------
from metrics import alts, confident_errors, matches
assert alts("Silphidae|Staphylinidae") == ["silphidae", "staphylinidae"] and alts("") == []
assert matches("Silphidae | Staphylinidae", "staphylinidae") and not matches("Silphidae", "Staphylinidae")
alt_rec = record("c.jpg", parse_truth(dict(order="Coleoptera", family="Chrysomelidae|Cassidae", genus="Microctenochira|Charidotella")),
                 [sp("Coleoptera", "Chrysomelidae", "Charidotella", "Charidotella b", 0.8),
                  sp("Hemiptera", "Pentatomidae", "Nezara", "Nezara e", 0.2)])
s2 = summarize([alt_rec], [0.5])
assert s2["ranking"]["genus"]["top1"] == 1.0 and s2["threshold"][("genus", 0.5)]["correct"] == 1
assert s2["ranking"]["family"]["top1"] == 1.0
assert confident_errors([alt_rec], 0.5) == []
assert parse_truth(dict(genus="Apis|Bombus", species="mellifera"))["species"] == "mellifera"   # not combined when ambiguous
import taxonomy_notes
assert "Silphinae" in taxonomy_notes.NOTES["Staphylinidae"]
print("accuracy tests passed")
