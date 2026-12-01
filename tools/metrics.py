"""
Accuracy metrics for the benchmark. Pure Python (no model), so it can be tested.

A "record" is {"filename": str, "truth": {rank: name}, "totals": rollup-output}.
"""
from core import walk

EVAL_RANKS = ["order", "family", "genus", "species"]


def norm(s) -> str:
    return " ".join(str(s or "").split()).lower()


def alts(truth_cell) -> list:
    """A truth cell may list acceptable alternatives separated by |, e.g. 'Silphidae|Staphylinidae'."""
    return [norm(a) for a in str(truth_cell or "").split("|") if a.strip()]


def matches(truth_cell, name) -> bool:
    return norm(name) in alts(truth_cell)


def parse_truth(row: dict) -> dict:
    """Pull truth labels from a CSV row; blank means unknown at that rank."""
    truth = {r: (row.get(r) or "").strip() for r in EVAL_RANKS}
    sp, g = truth["species"], truth["genus"]
    if sp and " " not in sp and g and "|" not in sp + g:      # epithet only -> full binomial
        truth["species"] = f"{g} {sp}"
    return {r: v for r, v in truth.items() if v}


def ranked_names(totals, rank):
    items = sorted(totals[rank].items(), key=lambda kv: -kv[1])
    return [(lin[-1], s) for lin, s in items]


def summarize(records, thresholds):
    out = {"ranking": {}, "threshold": {}}
    for rank in EVAL_RANKS:
        rows = [r for r in records if r["truth"].get(rank)]
        if not rows:
            continue
        top1 = top5 = 0
        for r in rows:
            names = [norm(n) for n, _ in ranked_names(r["totals"], rank)]
            ok = alts(r["truth"][rank])
            top1 += bool(names) and names[0] in ok
            top5 += any(n in ok for n in names[:5])
        out["ranking"][rank] = {"n": len(rows), "top1": top1 / len(rows), "top5": top5 / len(rows)}
        for th in thresholds:
            committed = correct = 0
            for r in rows:
                accepted, _, _ = walk(r["totals"], th)
                got = {rk: nm for rk, nm, _ in accepted}
                if rank in got:
                    committed += 1
                    correct += matches(r["truth"][rank], got[rank])
            out["threshold"][(rank, th)] = {"n": len(rows), "committed": committed, "correct": correct}
    return out


def confident_errors(records, threshold):
    """Cases where the app committed to a rank and was wrong (the worst kind of error)."""
    errs = []
    for r in records:
        accepted, _, _ = walk(r["totals"], threshold)
        for rank, name, conf in accepted:
            t = r["truth"].get(rank)
            if t and not matches(t, name):
                errs.append((r["filename"], rank, name, t, conf))
    return errs


def format_report(summary, thresholds) -> str:
    lines = ["", "RANKING QUALITY (ignores the confidence threshold)",
             "  top1 = truth was the model's first choice; top5 = truth was among its top five choices",
             f"  {'rank':<8}{'photos':>7}{'top1':>8}{'top5':>8}"]
    for rank, d in summary["ranking"].items():
        lines.append(f"  {rank:<8}{d['n']:>7}{d['top1']:>8.0%}{d['top5']:>8.0%}")
    lines += ["", "WHEN THE APP COMMITS TO A RANK (by confidence threshold)",
              "  commits = share of photos where the app names this rank; right = how often it is correct then"]
    for rank in summary["ranking"]:
        lines.append(f"  {rank}:")
        for th in thresholds:
            d = summary["threshold"][(rank, th)]
            right = f"{d['correct'] / d['committed']:.0%}" if d["committed"] else "n/a"
            lines.append(f"    threshold {th:.0%}: commits {d['committed'] / d['n']:.0%}"
                         f" ({d['committed']}/{d['n']}), right {right}")
    return "\n".join(lines)


def _lower(df, col):
    return df[col].fillna("").astype(str).str.lower()


def explain_mismatch(df, cols, rank, truth, truth_all, predicted=None):
    """
    When the app's answer differs from your answer sheet, check how the MODEL's own label
    table treats your answer. Many "errors" are really naming differences: a species moved to
    another genus, or a family lumped into another one.

    df       : the model's label table (one row per species)
    cols     : {rank: column name} for order/family/genus/species
    truth    : your answer at this rank
    truth_all: all your answers for the photo {rank: name}
    predicted: the app's first choice at this rank (used to spot a species moved between genera)
    """
    t = norm(truth)
    present = (_lower(df, cols[rank]) == t).any()
    if not present:
        if rank == "species":
            epithet = t.split()[-1]
            if predicted and norm(predicted).split()[-1] == epithet:
                return (f"'{truth}' is not in the model's labels. The app answered '{predicted}', the same species "
                        f"name in a different genus, so the species was most likely moved between genera. "
                        f"That is a naming difference, not a recognition mistake.")
            same = df[_lower(df, cols["species"]).str.split().str[-1] == epithet]
            for key in ("family", "order"):          # narrow to the group your sheet says it belongs to
                if truth_all.get(key):
                    narrowed = same[_lower(same, cols[key]) == norm(truth_all[key])]
                    if len(narrowed):
                        same = narrowed
                        break
            if len(same):
                names = ", ".join(sorted(set(same[cols["species"]]))[:3])
                return (f"'{truth}' is not in the model's labels, but the same species name appears as {names}. "
                        f"The species may have been moved to another genus; check a current reference.")
            return f"'{truth}' is not in the model's labels, so the model can never output it."
        return (f"'{truth}' does not exist as a {rank} in the model's labels, so the model can never output it. "
                f"The model may classify it under a different name.")
    g = norm(truth_all.get("genus"))
    if rank in ("family", "order") and g:
        rows = df[_lower(df, cols["genus"]) == g]
        if len(rows):
            theirs = rows[cols[rank]].mode()
            if len(theirs) and norm(theirs.iloc[0]) != t:
                return (f"The model files genus {truth_all['genus']} under {rank} {theirs.iloc[0]}, not {truth}. "
                        f"That is a classification difference, not necessarily a recognition mistake.")
    return f"'{truth}' is in the model's labels, so this looks like a genuine miss."
