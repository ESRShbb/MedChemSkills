"""Compare only measurements within the same panel. No model fitting."""

import math
from statistics import median
from collections import defaultdict
from itertools import combinations
from rdkit import DataStructs


def orient(r, reverse=False):
    o = r.copy()
    if reverse:
        for x, y in [("a", "b"), ("before", "after"), ("atoms_a", "atoms_b")]:
            if x in o:
                o[x], o[y] = o[y], o[x]
    return o


def signature(r):
    return tuple(r[t] for t in ("series", "context", "site", "before", "after"))


def canonical_pair(r):
    return orient(
        r,
        (not r["after"].startswith("[H]"), r["after"], r["b"])
        < (not r["before"].startswith("[H]"), r["before"], r["a"]),
    )


def limits(m):
    rel, v = m["relation"], m["value"]
    return (None if "<" in rel else v, None if ">" in rel else v)


def compare(x, y, p):
    out = dict(
        value_a=x["value"],
        value_b=y["value"],
        relation_a=x["relation"],
        relation_b=y["relation"],
        rows_a=x["rows"],
        rows_b=y["rows"],
        unit=p["unit"],
        endpoint=p["endpoint"],
        panel=p["panel"],
    )
    if p["scale"] == "log":
        if x["relation"] == y["relation"] == "=":
            d = y["pActivity"] - x["pActivity"]
            if abs(d) > 300:
                raise ValueError("Check concentration scale and units")
            out.update(
                delta=d,
                fold=10**d,
                metric="delta pActivity",
                effect="lower concentration"
                if d > 1e-10
                else "higher concentration"
                if d < -1e-10
                else "unchanged",
            )
        else:
            lo_a, hi_a = limits(x)
            lo_b, hi_b = limits(y)
            if lo_a and hi_b and lo_a > hi_b:
                out["effect"] = "lower concentration (bound)"
                out["min_fold"] = lo_a / hi_b
            elif hi_a and lo_b and hi_a < lo_b:
                out["effect"] = "higher concentration (bound)"
                out["max_fold"] = hi_a / lo_b
            else:
                out["effect"] = "indeterminate bound"
    elif x["relation"] == y["relation"] == "=":
        d = y["value"] - x["value"]
        out.update(
            delta=d,
            metric="percentage points" if p["unit"] == "%" else p["unit"],
            effect="increase" if d > 0 else "decrease" if d < 0 else "unchanged",
        )
    else:
        out["effect"] = "indeterminate bound"
    if "delta" in out:
        out["direction"] = 1 if out["delta"] > 1e-10 else -1 if out["delta"] < -1e-10 else 0
        if x["sd_score"] is not None and y["sd_score"] is not None:
            spread = math.hypot(x["sd_score"], y["sd_score"])
            out["combined_sd"] = spread
            if abs(out["delta"]) <= spread:
                out["uncertainty"] = "within combined repeat spread"
        else:
            out["uncertainty"] = "repeat spread unavailable for one or both"
    return out


def pair_effects(pairs, panels, measurements):
    rows = []
    missing = []
    by_id = defaultdict(set)
    for p, k in measurements:
        by_id[k].add(p)
    for k, r in pairs.items():
        shared = by_id[r["a"]] & by_id[r["b"]]
        if not shared:
            missing.append(dict(**r, reason="no common eligible panel"))
        for p in sorted(shared):
            a = measurements[p, r["a"]]
            b = measurements[p, r["b"]]
            rows.append({**r, **compare(a, b, panels[p]), "condition_note": panels[p]["condition_note"]})
    return rows, missing


def transformations(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["panel"], signature(r))].append(r)
    out = []
    for (p, s), rs in groups.items():
        exact = [r for r in rs if "delta" in r]
        gain = [r for r in exact if r["direction"] == 1]
        loss = [r for r in exact if r["direction"] == -1]
        tag = (
            "opposing directions"
            if gain and loss
            else "single comparison"
            if len(exact) == 1
            else "bounds only"
            if not exact
            else "same direction or ties"
        )
        labels = lambda seq: ", ".join(f"{r['a']} → {r['b']}" for r in seq)
        out.append(
            dict(
                panel=p,
                series=s[0],
                context=s[1],
                site=s[2],
                before=s[3],
                after=s[4],
                comparisons=len(rs),
                exact=len(exact),
                positive=len(gain),
                negative=len(loss),
                ties=len(exact) - len(gain) - len(loss),
                median_delta=median(r["delta"] for r in exact) if exact else None,
                metric=exact[0]["metric"] if exact else "",
                interpretation=tag,
                positive_pairs=labels(gain),
                negative_pairs=labels(loss),
                review="; ".join(sorted(set(r["review"] for r in rs if r["review"]))),
            )
        )
    return sorted(out, key=lambda r: (-r["exact"], r["panel"], r["site"], r["before"], r["after"]))


def squares(assigned, measurements, panels, info):
    # Enumerate existing diagonals. A square must contain both single changes in the same series.
    groups = defaultdict(dict)
    for k, (name, core, parts) in assigned.items():
        sites = tuple(sorted(parts))
        key = (name, core, sites)
        vector = tuple(parts[n] for n in sites)
        if vector in groups[key]:
            raise ValueError("Different structures with identical component vectors")
        groups[key][vector] = k
    squares = []
    gaps = []
    for (name, core, sites), vectors in groups.items():

        def rank(vec):
            return tuple((not part.startswith("[H]"), part) for part in vec)

        for u, v in combinations(sorted(vectors, key=rank), 2):
            changes = [i for i in range(len(u)) if u[i] != v[i]]
            if len(changes) != 2:
                continue
            i, j = changes
            w = tuple(v[t] if t == i else u[t] for t in range(len(u)))
            z = tuple(v[t] if t == j else u[t] for t in range(len(u)))
            # Only count a complete square from the low-low to high-high diagonal.

            for p, meta in panels.items():
                if meta["scale"] != "log":
                    continue
                keys = [vectors.get(t) for t in (u, w, z, v)]
                ms = [measurements.get((p, k)) for k in keys]
                if any(not ms[q] or ms[q]["relation"] != "=" for q in (0, 3)):
                    continue
                if sum(bool(m and m["relation"] == "=") for m in ms) == 3:
                    idx = next(q for q, m in enumerate(ms) if not m or m["relation"] != "=")
                    vec = (u, w, z, v)[idx]
                    gaps.append(
                        dict(
                            panel=p,
                            series=name,
                            core=core,
                            site1=sites[i],
                            site2=sites[j],
                            observed=", ".join(k for k, m in zip(keys, ms) if m and m["relation"] == "="),
                            missing=keys[idx] or "unrepresented combination",
                            proposed=" | ".join(f"{t}={v}" for t, v in zip(sites, vec)),
                            rationale="obtain the fourth matched measurement to test additivity",
                        )
                    )
                    continue
                if rank(u)[j] > rank(v)[j] or not all(m and m["relation"] == "=" for m in ms):
                    continue
                base, a, b, ab = [m["pActivity"] for m in ms]
                residual = ab - a - b + base
                sd = [m["sd_score"] for m in ms]
                spread = math.hypot(*sd) if None not in sd else None
                squares.append(
                    dict(
                        panel=p,
                        series=name,
                        site1=sites[i],
                        site2=sites[j],
                        base=keys[0],
                        a=keys[1],
                        b=keys[2],
                        ab=keys[3],
                        delta_a=a - base,
                        delta_a_after_b=ab - b,
                        residual=residual,
                        combined_sd=spread,
                        observed_nm=ms[3]["value"],
                        additive_nm=10 ** (9 - (a + b - base)),
                        alignment_review=any(
                            info[k].get("alignment") or info[k]["unspecified_stereo"] for k in keys
                        ),
                    )
                )
    return squares, gaps


def cliffs(panels, measurements, fps, pairs, multi, config):
    sim = float(config.get("similarity", 0.65))
    delta = float(config.get("cliff_log", 1.0))
    if not (0 <= sim <= 1 and 0 < delta <= 300):
        raise ValueError("Check similarity or cliff_log")
    hits = []
    for p, meta in panels.items():
        if meta["scale"] != "log":
            continue
        ids = sorted(k for (q, k), m in measurements.items() if q == p and m["relation"] == "=")
        for a, b in combinations(ids, 2):
            x, y = measurements[p, a], measurements[p, b]
            diff = y["pActivity"] - x["pActivity"]
            if abs(diff) + 1e-10 < delta:
                continue
            t = DataStructs.TanimotoSimilarity(fps[a], fps[b])
            if t < sim:
                continue
            hits.append(
                dict(
                    a=a,
                    b=b,
                    panel=p,
                    similarity=t,
                    delta=diff,
                    comparison=pairs[a, b]["method"]
                    if (a, b) in pairs
                    else "multi-site"
                    if (a, b) in multi
                    else "unassigned neighbor",
                    review="inspect identity, repeat variation and curve quality",
                )
            )
    return sorted(hits, key=lambda r: -abs(r["delta"]))


def objective_tables(panels, measurements, config):
    # User-specified objectives. Never infer a global winner from unrelated endpoints.
    def pick(selector):
        if not selector or not isinstance(selector, dict):
            raise ValueError("Specify a unique panel selector")
        found = [
            p
            for p, m in panels.items()
            if all(k in m and norm_value(m[k]) == norm_value(v) for k, v in selector.items())
        ]
        if len(found) != 1:
            raise ValueError(f"Panel selector matched {len(found)} panels: {selector}")
        return found[0]

    def norm_value(x):
        return str(x).strip().casefold()

    out = []
    for item in config.get("selectivity", []):
        a, b = pick(item["on"]), pick(item["off"])
        if (
            a == b
            or panels[a]["scale"] != "log"
            or panels[a]["endpoint"] != panels[b]["endpoint"]
            or not item.get("basis")
        ):
            raise ValueError(
                "Require two distinct panels, same concentration endpoint and comparability basis"
            )
        for k in sorted({k for p, k in measurements if p == a}):
            x, y = measurements[a, k], measurements.get((b, k))
            if not y or x["relation"] != "=" or y["relation"] != "=":
                continue
            out.append(dict(id=k, on=a, off=b, off_over_on=y["value"] / x["value"], basis=item["basis"]))
    objectives = config.get("objectives", [])
    frontier = []
    if objectives:
        goals = [(pick(o["panel"]), o["goal"]) for o in objectives]
        if (
            len(goals) < 2
            or len(set(p for p, _ in goals)) != len(goals)
            or any(g not in ("higher", "lower") for _, g in goals)
        ):
            raise ValueError("Use >=2 distinct objectives, each higher or lower")
        ids = sorted({k for p, k in measurements if p in dict(goals)})
        vectors = {}
        for k in ids:
            if all((p, k) in measurements and measurements[p, k]["relation"] == "=" for p, g in goals):
                vectors[k] = [
                    measurements[p, k]["value"] * (1 if g == "higher" else -1) for p, g in goals
                ]
        for k in ids:
            dominated = sorted(
                i
                for i, v in vectors.items()
                if k in vectors and all(x >= y for x, y in zip(v, vectors[k])) and v != vectors[k]
            )
            frontier.append(
                dict(
                    id=k,
                    status="incomplete"
                    if k not in vectors
                    else "dominated"
                    if dominated
                    else "Pareto front",
                    dominated_by=", ".join(dominated),
                    **{
                        f"{p} {g}": measurements[p, k]["value"]
                        if (p, k) in measurements and measurements[p, k]["relation"] == "="
                        else None
                        for p, g in goals
                    },
                )
            )
    return out, frontier


def focus_pairs(pairs, config):
    mode = config.get("mode", "exploratory")
    if mode not in ("exploratory", "hypothesis", "retrospective"):
        raise ValueError("Unknown mode")
    if mode == "hypothesis":
        if not isinstance(config.get("anchor"), list) or len(config["anchor"]) != 2:
            raise ValueError("Provide anchor with two IDs")
        a, b = config["anchor"]
        if a == b or tuple(sorted((a, b))) not in pairs:
            raise ValueError("Anchor must be one matched change")
        anchor = orient(pairs[tuple(sorted((a, b)))], a > b)
        wanted = signature(anchor)
        return {
            k: orient(r, signature(r) != wanted)
            for k, r in pairs.items()
            if wanted in (signature(r), signature(orient(r, True)))
        }
    return {k: canonical_pair(r) for k, r in pairs.items()}


def history(pairs, panels, measurements, config, ids):
    if config.get("mode") != "retrospective":
        return []
    order = config.get("sequence")
    if (
        not isinstance(order, list)
        or len(order) < 2
        or len(order) != len(set(order))
        or not set(order) <= set(ids)
    ):
        raise ValueError("Provide an explicit, unique sequence of verified IDs")
    result = []
    for step, (a, b) in enumerate(zip(order, order[1:]), 1):
        match = pairs.get(tuple(sorted((a, b))))
        label = match["site"] if match else "not a matched step"
        shared = [p for p in panels if (p, a) in measurements and (p, b) in measurements]
        for p in shared or [None]:
            result.append(
                dict(
                    step=step,
                    a=a,
                    b=b,
                    site=label,
                    **(
                        compare(measurements[p, a], measurements[p, b], panels[p])
                        if p
                        else {"effect": "no shared panel"}
                    ),
                )
            )
    return result
