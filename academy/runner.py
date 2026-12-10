"""Run one simulation, or a sweep of many (settings grid × seeds) in parallel.

Output layout:

    runs/<experiment>/
        summary.csv                 one row per run: settings + outcome metrics
        <run_name>/
            config.json             exact settings used
            yearly.csv              per year × department metrics
            events.jsonl            structured event log
            alumni.csv              every graduate
            teachers.csv            every teacher, with lineage
            chronicle.md            readable history
            annual.csv              academy-wide yearly numbers (legacy share, population)
            academy.db              SQLite: people, events, event_people (single runs)
            snapshots.npz           per-term campus state for the viewer (single runs)
            viewer.html             the browser viewer (single runs)
"""

from __future__ import annotations

import itertools
import json
import os
import time
import tomllib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .chronicle import write_chronicle
from .database import write_db
from .config import Config, flatten, load_config
from .constants import DEPARTMENTS
from .sim import Academy

WARMUP_YEARS = 10  # ignore the founding years when summarizing


def _corr(a: pd.Series, b: pd.Series) -> float | None:
    if len(a) < 5 or a.std() == 0 or b.std() == 0:
        return None
    return round(float(np.corrcoef(a, b)[0, 1]), 3)


def summarize(academy: Academy) -> dict[str, Any]:
    """Outcome metrics for one run (DESIGN.md §12)."""
    cfg, events = academy.cfg, academy.events
    yearly = pd.DataFrame(academy.yearly)
    alumni = pd.DataFrame(academy.alumni)
    count = Counter(e["type"] for e in events)
    shares = yearly.pivot(index="year", columns="dept", values="share")[DEPARTMENTS]
    settled = shares[shares.index > WARMUP_YEARS]
    if settled.empty:
        settled = shares
    p = settled.to_numpy().clip(1e-12, 1)
    eff = np.exp(-(p * np.log(p)).sum(axis=1))          # effective number of departments
    leader = settled.to_numpy().argmax(axis=1)
    last = shares.iloc[-min(20, len(shares)):].mean()    # mean share, last 20 years
    final = yearly[yearly["year"] == yearly["year"].max()].set_index("dept")

    out: dict[str, Any] = {
        # flourishing
        "effective_depts_mean": round(float(eff.mean()), 3),
        "effective_depts_final": round(float(eff[-1]), 3),
        "max_share_mean": round(float(settled.max(axis=1).mean()), 3),
        "max_share_peak": round(float(settled.max(axis=1).max()), 3),
        "min_share_mean": round(float(settled.min(axis=1).mean()), 3),
        "leader_changes": int((np.diff(leader) != 0).sum()),
        "distinct_leaders": int(len(set(leader.tolist()))),
        "years_with_dominant": int((settled.max(axis=1) >= cfg.dominant_share).sum()),
        "extinctions": count["dept_extinct"],
        "revivals": count["revival"],
        "final_leader": shares.iloc[-1].idxmax(),
        # students
        "switches": count["switch"],
        "masters": int(yearly["masters"].sum()),
        "prodigies": count["prodigy_arrives"],
        "dropouts": count["dropout"],
        "unfinished": count["unfinished"],
        "graduated_on_time": round(float((alumni["years_enrolled"] <= 4).mean()), 3)
        if len(alumni) and "years_enrolled" in alumni else None,
        "mean_years_to_graduate": round(float(alumni["years_enrolled"].mean()), 2)
        if len(alumni) and "years_enrolled" in alumni else None,
        "electives_per_graduate": round(float(alumni["electives_taken"].mean()), 2)
        if len(alumni) and "electives_taken" in alumni else None,
        "expelled": int(yearly["expelled"].sum()),
        # incidents & world
        "discoveries": count["discovery"],
        "hybrid_discoveries": count["hybrid_discovery"],
        "serious_accidents": count["accident"] + count["duel_injury"],
        "scandals": count["scandal"],
        "world_events": count["world_event"],
        "famous_alumni": count["famous_alumnus"],
        # tournament
        "tournament_top_titles": int(final["tournament_titles"].max()),
        "tournament_top_dept": final["tournament_titles"].idxmax() if final["tournament_titles"].max() else None,
        # teachers
        "outside_hires": count["outside_hire"],
        "max_lineage_generation": max((t.generation for t in academy.all_teachers.values()), default=0),
        "largest_dynasty": max(Counter(t.root for t in academy.all_teachers.values()).values(), default=0),
        # social
        "friends_within_dept": round(float(yearly["friends_within_dept"].dropna().mean()), 3)
        if yearly["friends_within_dept"].notna().any() else None,
    }
    # stigma and matchups
    stig = yearly.pivot(index="year", columns="dept", values="stigma")[DEPARTMENTS]
    stig = stig[stig.index > WARMUP_YEARS] if (stig.index > WARMUP_YEARS).any() else stig
    out["most_stigmatized"] = stig.mean().idxmax()
    out["stigma_max_mean"] = round(float(stig.mean().max()), 3)
    out["stigma_mean"] = round(float(stig.to_numpy().mean()), 3)
    out["feared_episodes"] = count["stigma_feared"]
    out["counter_spells"] = sum(1 for e in events if e["type"] == "discovery" and e.get("counter_kind"))
    out["counters_forgotten"] = count["counter_forgotten"]
    out["weaknesses_overcome_final"] = int(((academy.edge > academy.base_edge) & (academy.base_edge < 0)).sum())
    # wealth vs talent
    if len(alumni):
        a = alumni.assign(master=alumni["master"].astype(float))
        q_lo, q_hi = a["wealth"].quantile([0.25, 0.75])
        out["master_rate_rich"] = round(float(a.loc[a["wealth"] >= q_hi, "master"].mean()), 3)
        out["master_rate_poor"] = round(float(a.loc[a["wealth"] <= q_lo, "master"].mean()), 3)
        out["wealth_master_corr"] = _corr(a["wealth"], a["master"])
        out["mana_master_corr"] = _corr(a["mana"], a["master"])
    # families (v6.5): does magic become hereditary?
    if cfg.enable_families and academy.annual:
        ann = pd.DataFrame(academy.annual)
        late = ann[ann["year"] > max(WARMUP_YEARS, cfg.years - 20)]
        out["legacy_share_mean"] = round(float(ann.loc[ann["year"] > 40, "legacy_share"].mean()), 3) \
            if (ann["year"] > 40).any() else None
        out["legacy_share_final"] = round(float(late["legacy_share"].mean()), 3)
        pp = academy.people
        grad = (pp.left_reason == 1) & (pp.left > WARMUP_YEARS) & (pp.left <= cfg.years - 45)
        out["admitted_children_per_alumnus"] = round(float(pp.n_children_admitted[grad].mean()), 3) \
            if grad.any() else None
        out["children_per_alumnus"] = round(float(pp.n_children[grad].mean()), 3) if grad.any() else None
        if academy.founding_houses:
            recent = {int(h) for h in pp.house[pp.admitted > cfg.years - 20]}
            out["founding_houses"] = len(academy.founding_houses)
            out["founding_houses_surviving"] = len(recent & academy.founding_houses)
        leg = np.flatnonzero(pp.legacy & (pp.admitted >= 0))
        if len(leg):
            same = []
            for i in leg:
                pm = [int(pp.major[q]) for q in (pp.parent1[i], pp.parent2[i]) if q >= 0 and pp.admitted[q] >= 0]
                if pm:
                    same.append(int(pp.first_major[i]) in pm)
            out["hereditary_major_rate"] = round(float(np.mean(same)), 3) if same else None
        adm = np.flatnonzero(pp.admitted >= 0)
        houses = Counter(int(h) for h in pp.house[adm])
        out["largest_house"] = houses.most_common(1)[0][1] if houses else 0
        dead = pp.death >= 0
        out["mean_lifespan"] = round(float((pp.death[dead] - pp.birth[dead]).mean()), 1) if dead.any() else None
    for d in DEPARTMENTS:
        out[f"share_{d}"] = round(float(last[d]), 4)
    for d in DEPARTMENTS:
        out[f"stigma_{d}"] = round(float(stig[d].mean()), 3)
    return out


def run_one(cfg: Config, out_dir: str | Path | None = None, name: str = "run",
            write_database: bool = True) -> dict[str, Any]:
    t0 = time.time()
    academy = Academy(cfg).run()
    summary = {"run": name, **summarize(academy)}
    summary["seconds"] = round(time.time() - t0, 2)

    if out_dir is not None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        yearly = pd.DataFrame(academy.yearly)
        (out / "config.json").write_text(json.dumps(cfg.to_dict(), indent=2))
        yearly.to_csv(out / "yearly.csv", index=False)
        pd.DataFrame(academy.alumni).to_csv(out / "alumni.csv", index=False)
        pd.DataFrame([vars(t) for t in academy.all_teachers.values()]).to_csv(out / "teachers.csv", index=False)
        with open(out / "events.jsonl", "w") as f:
            for e in academy.events:
                f.write(json.dumps(e) + "\n")
        pd.DataFrame(academy.annual).to_csv(out / "annual.csv", index=False)
        write_chronicle(academy, out / "chronicle.md", title=f"Chronicle — {name}")
        (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
        if write_database:
            write_db(academy, out / "academy.db")
        if cfg.save_snapshots and academy.snapshots:
            save_snapshots(academy, out / "snapshots.npz")
    return summary


def save_snapshots(academy: Academy, path: Path) -> None:
    """Per-term frames, stacked into flat arrays with offsets (fast to slice for the viewer)."""
    snaps = academy.snapshots
    S = np.concatenate([f["S"] for f in snaps])
    TC = np.concatenate([f["TC"] for f in snaps])
    s_off = np.cumsum([0] + [len(f["S"]) for f in snaps])
    t_off = np.cumsum([0] + [len(f["TC"]) for f in snaps])
    M = np.concatenate([f["M"] for f in snaps])   # rows align with S
    np.savez_compressed(
        path, S=S, M=M, TC=TC, s_off=s_off, t_off=t_off,
        D=np.stack([f["D"] for f in snaps]),
        year=np.array([f["y"] for f in snaps]), term=np.array([f["t"] for f in snaps]),
        world=np.array([json.dumps(f["w"]) for f in snaps]),
    )


# ---------------------------------------------------------------- sweeps
def _fmt(v: Any) -> str:
    return f"{v:g}" if isinstance(v, float) else str(v)


def _job(args: tuple) -> dict[str, Any]:
    cfg_dict_overrides, base_path, out_dir, name, params = args
    cfg = load_config(base_path, cfg_dict_overrides)
    summary = run_one(cfg, out_dir, name, write_database=False)
    return {**params, **summary}


def plan_sweep(exp_path: str | Path) -> tuple[str, list[tuple]]:
    """Read an experiment file and expand it into individual jobs."""
    exp_path = Path(exp_path)
    with open(exp_path, "rb") as f:
        data = tomllib.load(f)
    meta = data.pop("experiment", {})
    unknown = set(meta) - {"name", "seeds", "first_seed", "base", "out"}
    if unknown:
        raise KeyError(f"Unknown keys in [experiment]: {sorted(unknown)}. "
                       "Put simulation settings under [settings] instead.")
    grid = flatten(data.pop("sweep", {}))
    # named scenarios: [variants.<name>] tables of settings; each is crossed with the sweep grid
    variants = [(k, flatten(v)) for k, v in data.pop("variants", {}).items()] or [(None, {})]
    fixed = flatten(data.pop("settings", {}))
    fixed.update(flatten(data))  # top-level keys written before any [table] also count
    for _, v in variants:  # fail fast on typos
        Config().with_overrides({**fixed, **v, **{k: vals[0] for k, vals in grid.items()}})

    name = meta.get("name", exp_path.stem)
    seeds = int(meta.get("seeds", 3))
    first_seed = int(meta.get("first_seed", 0))
    base = meta.get("base")
    base_path = str((exp_path.parent / base).resolve()) if base else None
    out_root = Path(meta.get("out", "runs")) / name

    keys = list(grid)
    combos = list(itertools.product(*(grid[k] for k in keys))) or [()]
    jobs = []
    order = 0
    for vname, vset in variants:
        for combo in combos:
            params = dict(zip(keys, combo))
            parts = ([f"variant={vname}"] if vname else []) + [f"{k}={_fmt(v)}" for k, v in params.items()]
            label = "__".join(parts) or "base"
            extra = {"variant": vname} if vname else {}
            for s in range(first_seed, first_seed + seeds):
                overrides = {**fixed, **vset, **params, "seed": s}
                run_name = f"{label}__seed={s}"
                jobs.append((overrides, base_path, str(out_root / run_name), run_name,
                             {**extra, **params, "setting": label, "setting_order": order, "seed": s}))
            order += 1
    return str(out_root), jobs


def run_sweep(exp_path: str | Path, workers: int | None = None) -> pd.DataFrame:
    out_root, jobs = plan_sweep(exp_path)
    Path(out_root).mkdir(parents=True, exist_ok=True)
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    print(f"{len(jobs)} runs → {out_root}  (workers: {workers})")

    rows = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_job, j) for j in jobs]
        for i, fut in enumerate(as_completed(futures), 1):
            row = fut.result()
            rows.append(row)
            print(f"  [{i}/{len(jobs)}] {row['run']}  "
                  f"eff.depts={row['effective_depts_mean']}  extinctions={row['extinctions']}")
    df = pd.DataFrame(rows).sort_values(["setting_order", "seed"])
    df.to_csv(Path(out_root) / "summary.csv", index=False)
    print(f"Done in {time.time() - t0:.1f}s")
    return df


def setting_table(df: pd.DataFrame) -> pd.DataFrame:
    """Average outcome metrics per setting (across seeds)."""
    cols = ["effective_depts_mean", "max_share_mean", "leader_changes", "extinctions",
            "revivals", "switches", "masters", "discoveries", "dropouts", "tournament_top_titles",
            "legacy_share_mean", "admitted_children_per_alumnus", "hereditary_major_rate",
            "founding_houses_surviving", "largest_house", "stigma_max_mean", "counter_spells"]
    cols = [c for c in cols if c in df]
    df = df.copy()
    df[cols] = df[cols].apply(pd.to_numeric, errors="coerce")
    cols = [c for c in cols if df[c].notna().any()]
    g = df.groupby("setting", sort=False)[cols]
    return g.mean().round(2).join(g.size().rename("runs"))
