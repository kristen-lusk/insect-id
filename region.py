"""
Turn a list of taxon names for a place (for example, insects recorded in Costa Rica)
into a filter on the model's label set. Pure Python, no model needed.

Accepted files:
  * plain text, one name per line (species, genus or family; '#' lines are ignored)
  * CSV/TSV with a recognizable name column (scientificName, species, genus, ...),
    such as a species-list export from GBIF or iNaturalist
Matching is done on GENUS (and family): every labeled species in a listed genus is kept.
That is deliberate: species names change (synonyms) and the model doesn't cover every
species, but genus-level matching still works.
"""
import csv
import re

NAME_COLUMNS = ("scientificname", "scientific_name", "canonicalname", "acceptedscientificname",
                "taxon_name", "taxonname", "species", "genus", "family", "name", "taxon")


def _clean_token(text):
    m = re.match(r"\s*([A-Za-z\u00d7]+)", text or "")
    if not m:
        return None
    word = m.group(1).replace("\u00d7", "")
    return word[:1].upper() + word[1:].lower() if word else None


def parse_region_text(text: str) -> set:
    """Return the set of first words (candidate genus/family names) found in the file."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        return set()
    first = lines[0]
    delim = "\t" if "\t" in first else "," if "," in first else None
    if delim:
        rows = list(csv.reader(lines, delimiter=delim))
        header = [h.strip().lower() for h in rows[0]]
        col = next((header.index(c) for c in NAME_COLUMNS if c in header), None)
        body = rows[1:] if col is not None else rows
        col = col or 0
        names = [r[col] for r in body if len(r) > col]
    else:
        names = lines
    tokens = {_clean_token(n) for n in names}
    tokens.discard(None)
    return tokens


def region_mask(label_df, tokens, genus_col="genus", family_col="family"):
    """Boolean numpy array: True for labels whose genus or family is in `tokens`."""
    return (label_df[genus_col].isin(tokens) | label_df[family_col].isin(tokens)).to_numpy()


def describe(label_df, mask, tokens, genus_col="genus", family_col="family") -> str:
    known = set(label_df[genus_col]) | set(label_df[family_col])
    matched = len(tokens & known)
    return (f"{matched:,} of {len(tokens):,} listed names matched the model's labels "
            f"({int(mask.sum()):,} species kept)")
