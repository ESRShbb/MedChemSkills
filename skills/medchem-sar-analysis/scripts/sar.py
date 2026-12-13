"""Run a local, evidence-linked SAR review on a curated series."""

import argparse
import hashlib
import json
import math
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from importlib.metadata import version
from rdkit import rdBase
from records import read_input, identity, summarize
from chemistry import structure_map, relationships
from analysis import (
    focus_pairs,
    pair_effects,
    transformations,
    squares,
    cliffs,
    objective_tables,
    history,
)

OPTIONS = set(
    "columns defaults measurements condition_columns mode cores single_cut similarity cliff_log anchor expected min_delta sequence objectives selectivity".split()
)


def assess(rows, config):
    if config.get("mode") != "hypothesis":
        return
    goal = config.get("expected")
    if goal not in ("increase", "decrease"):
        raise ValueError("Set expected to increase or decrease in score (pActivity or linear value)")
    minimum = float(config.get("min_delta", 0))
    if not math.isfinite(minimum) or minimum < 0:
        raise ValueError("Invalid min_delta")
    if minimum and len({(r["endpoint"], r.get("metric")) for r in rows if "delta" in r}) > 1:
        raise ValueError("Use min_delta with one endpoint and metric only")
    for r in rows:
        r["expected"] = goal
        r["role"] = "anchor" if [r["a"], r["b"]] == config["anchor"] else "other background"
        result = "unresolved"
        if (
            "delta" in r
            and abs(r["delta"]) > max(1e-10, r.get("combined_sd", 0))
            and abs(r["delta"]) + 1e-10 >= minimum
        ):
            result = "supports" if (r["delta"] > 0) == (goal == "increase") else "opposes"
        r["assessment"] = result


def reversals(effects, panels):
    groups = defaultdict(list)
    for r in effects:
        if r.get("direction"):
            groups[r["a"], r["b"], r["endpoint"], r["unit"]].append(r)
    results = []
    for (a, b, ep, unit), rs in groups.items():
        if len({r["direction"] for r in rs}) != 2:
            continue

        def label(r):
            p = panels[r["panel"]]
            return f"{r['panel']} {p['target']} {r['value_a']:.4g} → {r['value_b']:.4g} {unit} (records {r['rows_a']}, {r['rows_b']})"

        results.append(
            dict(
                a=a,
                b=b,
                site=rs[0]["site"],
                before=rs[0]["before"],
                after=rs[0]["after"],
                endpoint=ep,
                unit=unit,
                score_up=" | ".join(label(r) for r in rs if r["direction"] > 0),
                score_down=" | ".join(label(r) for r in rs if r["direction"] < 0),
                metric=rs[0]["metric"],
                largest_abs_delta=max(abs(r["delta"]) for r in rs),
            )
        )
    return results


def run(path, config, structures=None, sheet=None):
    if not isinstance(config, dict) or set(config) - OPTIONS:
        raise ValueError("Check config keys against references/input.md")
    mode = config.get("mode", "exploratory")
    if any(k in config for k in ("anchor", "expected", "min_delta")) and mode != "hypothesis":
        raise ValueError("Anchor and expected require hypothesis mode")
    if "sequence" in config and mode != "retrospective":
        raise ValueError("Sequence requires retrospective mode")
    rows = read_input(path, config, structures, sheet)
    flags = defaultdict(set)
    mols, info = identity(rows, flags)
    panels, values = summarize(rows, flags, config)
    assigned, high = structure_map(mols, info, rows, config)
    pairs, multi, fps = relationships(mols, assigned, info, config)
    selected = focus_pairs(pairs, config)
    effects, missing = pair_effects(selected, panels, values)
    for r in effects:
        for prop in ("MW", "cLogP", "TPSA", "HBD", "HBA", "rotatable"):
            r["delta_" + prop] = round(info[r["b"]][prop] - info[r["a"]][prop], 4)
    assess(effects, config)
    cycles, gaps = squares(assigned, values, panels, info)
    hits = cliffs(panels, values, fps, pairs, multi, config)
    ratios, frontier = objective_tables(panels, values, config)
    steps = history(pairs, panels, values, config, mols)
    issues = []
    for k in sorted({r["id"] for r in rows}):
        item = info.setdefault(k, dict(id=k))
        item["identity"] = "hold" if flags[k] else "parsed"
        for reason in sorted(flags[k]):
            issues.append(dict(id=k, issue=reason))
        for f in ("alignment", "mapping_note", "unspecified_stereo"):
            if item.get(f):
                issues.append(dict(id=k, issue=f, detail=item[f]))
    for r in rows:
        if r["status"] != "eligible":
            issues.append(dict(id=r["id"], issue=r["status"], row=r["row"], column=r["column"]))

    def sha(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()

    meta = dict(
        mode=mode,
        config=config,
        sheet=sheet,
        input_sha256=sha(path),
        structures_sha256=sha(structures) if structures else None,
        python=sys.version.split()[0],
        rdkit=rdBase.rdkitVersion,
        versions={k: version(k) for k in ("numpy", "openpyxl", "python-docx", "Pillow")},
        verified_maps=len(assigned),
        eligible_structures=len(mols),
        matched_pairs=len(pairs),
    )
    data = dict(
        meta=meta,
        Structures=list(info.values()),
        Panels=list(panels.values()),
        Measurements=list(values.values()),
        Pairs=effects,
        Trends=transformations(effects),
        Reversals=reversals(effects, panels),
        Unpaired=missing,
        MultiSite=[dict(a=a, b=b, sites=", ".join(v)) for (a, b), v in multi.items()],
        Cliffs=hits,
        Cycles=cycles,
        Gaps=gaps,
        History=steps,
        Selectivity=ratios,
        Objectives=frontier,
        Review=issues,
        Source=rows,
    )
    return data, mols, high


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--config", type=Path)
    cli.add_argument("--structures", type=Path)
    cli.add_argument("--sheet")
    cli.add_argument("--mode", choices=["exploratory", "hypothesis", "retrospective"])
    args = cli.parse_args()
    try:
        if args.out.exists():
            raise ValueError("Choose a new output directory")
        config = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
        if args.mode:
            config["mode"] = args.mode
        from reports import export

        data, mols, high = run(args.input, config, args.structures, args.sheet)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
            stage = Path(work) / "result"
            stage.mkdir()
            export(stage, data, mols, high)
            if args.out.exists():
                raise ValueError("Output already exists")
            stage.rename(args.out)
        print(
            f"{data['meta']['mode']} | {len(mols)} eligible structures | {len(data['Measurements'])} measurements | {len(data['Pairs'])} pair effects | {len(data['Review'])} review items"
        )
        if not data["Pairs"]:
            print("No comparable effects. Review Source, Panels and Review before interpreting.")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
