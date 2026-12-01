"""
Create a truth.csv skeleton listing every photo in a folder, ready for you to fill in.

Usage:  python make_truth_template.py PHOTO_FOLDER [truth.csv]
Then open truth.csv in Numbers/Excel, fill in order/family/genus/species for each photo
(leave a cell blank if you aren't sure), and save as CSV.
"""
import csv
import os
import sys

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


def list_photos(folder):
    names = sorted(os.listdir(folder))
    photos = [n for n in names if n.lower().endswith(IMAGE_EXT)]
    heic = [n for n in names if n.lower().endswith((".heic", ".heif"))]
    return photos, heic


def write_template(photos, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["filename", "order", "family", "genus", "species"])
        for p in photos:
            w.writerow([p, "", "", "", ""])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "truth.csv"
    if os.path.exists(out):
        sys.exit(f"{out} already exists. Choose another name or delete it first.")
    photos, heic = list_photos(folder)
    if heic:
        print(f"Warning: {len(heic)} iPhone HEIC photo(s) skipped. Convert them to JPEG first, for example:\n"
              f"  sips -s format jpeg {folder}/*.HEIC --out {folder}\n"
              "(or export as JPEG from the Photos app).")
    if not photos:
        sys.exit("No .jpg/.png/.webp photos found in that folder.")
    write_template(photos, out)
    print(f"Wrote {out} with {len(photos)} photos. Fill in the ID columns, then run:\n"
          f"  python benchmark.py {folder} {out}")
