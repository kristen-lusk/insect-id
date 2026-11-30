"""
Measure how accurate the app is on photos whose identity you already know.

Usage:
  python benchmark.py PHOTO_FOLDER truth.csv [options]

truth.csv has the columns  filename,order,family,genus,species  (see benchmark_template.csv).
Leave a cell blank if you don't know that rank. Only ranks you fill in are scored.

Options:
  --model v1|v2         BioCLIP version (default v2)
  --no-insect-filter    don't restrict labels to insects
  --region-file FILE    restrict labels to genera/families listed in FILE
  --single-view         don't use the extra zoomed/mirrored views
  --out results.csv     per-photo results (default benchmark_results.csv)
"""
import argparse
import csv
import os

from PIL import Image

from core import make_views, rollup, walk
from metrics import confident_errors, format_report, parse_truth, summarize

THRESHOLDS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
DEFAULT_THRESHOLD = 0.4


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("truth_csv")
    ap.add_argument("--model", default="v2", choices=["v1", "v2"])
    ap.add_argument("--no-insect-filter", action="store_true")
    ap.add_argument("--region-file")
    ap.add_argument("--single-view", action="store_true")
    ap.add_argument("--out", default="benchmark_results.csv")
    args = ap.parse_args()

    import engine  # imported here so --help works without the model installed

    print("Loading model (first run takes several minutes)...")
    ident = engine.Identifier(args.model, not args.no_insect_filter)
    tokens = None
    if args.region_file:
        from region import parse_region_text
        with open(args.region_file, encoding="utf-8-sig") as f:
            tokens = parse_region_text(f.read())

    with open(args.truth_csv, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    records = []
    for i, row in enumerate(rows, 1):
        name = (row.get("filename") or "").strip()
        path = os.path.join(args.folder, name)
        truth = parse_truth(row)
        if not name or not truth:
            continue
        if not os.path.exists(path):
            print(f"  skipping {name}: file not found")
            continue
        views = [v for _, v in make_views(Image.open(path), multi=not args.single_view)]
        preds, info = ident.predict(views, tokens, args.region_file)
        if not records:
            print("  label set:", f"{info['n_labels']:,} species", f"| {info['region']}" if info["region"] else "")
        records.append({"filename": name, "truth": truth, "totals": rollup(preds, len(views))})
        print(f"  [{i}/{len(rows)}] {name}")

    if not records:
        print("No usable photos found. Check the folder path and the filename column.")
        return

    summary = summarize(records, THRESHOLDS)
    print(format_report(summary, THRESHOLDS))

    errs = confident_errors(records, DEFAULT_THRESHOLD)
    print(f"\nCONFIDENT ERRORS at threshold {DEFAULT_THRESHOLD:.0%} (app committed and was wrong): {len(errs)}")
    for fn, rank, got, truth, conf in errs[:25]:
        print(f"  {fn}: {rank} said '{got}' ({conf:.0%}) but truth is '{truth}'")

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["filename", "deepest_rank_at_40pct", "deepest_name", "confidence",
                    "top3_genus_guesses", "truth"])
        for r in records:
            accepted, _, _ = walk(r["totals"], DEFAULT_THRESHOLD)
            rk, nm, cf = accepted[-1] if accepted else ("", "", 0)
            top_genus = sorted(r["totals"]["genus"].items(), key=lambda kv: -kv[1])[:3]
            w.writerow([r["filename"], rk, nm, f"{cf:.2f}",
                        "; ".join(f"{lin[-1]} ({s:.0%})" for lin, s in top_genus),
                        "; ".join(f"{k}={v}" for k, v in r["truth"].items())])
    print(f"\nPer-photo results written to {args.out}")


if __name__ == "__main__":
    main()
