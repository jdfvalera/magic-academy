"""v7 — build a self-contained browser viewer (one HTML file), centered on following a life.

Inputs from a run folder: snapshots.npz (campus frames), academy.db (people, events),
yearly.csv. The viewer shows a window of years; long runs are thinned to one frame per year.
"""

from __future__ import annotations

import base64
import html
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from .chronicle import _decade_lines, _year_lines  # noqa: F401  (decade lines reserved for long windows)
from .constants import COLORS, DEPARTMENTS, IDX
from .follow import History, notable_rows

MAX_TERM_WINDOW = 250      # wider windows keep one frame per year
DEFAULT_WINDOW = None      # years shown when nothing else decides (None = the whole run)


def _md(line: str) -> str:
    s = html.escape(line, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
    return s


def _d(x) -> int:
    return IDX.get(x, -1) if isinstance(x, str) else -1


def _i(x) -> int:
    return -1 if x is None or (isinstance(x, float) and np.isnan(x)) else int(x)


def build_viewer(run_dir: str | Path, focus: list[int] | None = None, start: int | None = None,
                 end: int | None = None, out_name: str = "viewer.html") -> Path:
    run_dir = Path(run_dir)
    if not (run_dir / "snapshots.npz").exists():
        raise SystemExit(f"{run_dir} has no snapshots.npz — run it with `python -m academy run` "
                         "(snapshots are saved by default; don't pass --no-viewer).")
    if not (run_dir / "academy.db").exists():
        raise SystemExit(f"{run_dir} has no academy.db — re-run it with this version of the code.")
    h = History(run_dir)
    z = np.load(run_dir / "snapshots.npz")
    years, terms = z["year"], z["term"]
    first, last = int(years.min()), int(years.max())
    focus = [int(x) for x in (focus or [])]

    # ---------- window of years
    if start is None and end is None:
        if focus:
            b = [int(h.p(f)["birth"]) for f in focus]
            d = [_i(h.p(f)["death"]) for f in focus]
            start = min(b) + 14
            end = max(x if x >= 0 else last for x in d)
        elif DEFAULT_WINDOW and last - first + 1 > DEFAULT_WINDOW:
            start = last - DEFAULT_WINDOW + 1
    start = max(first, start if start is not None else first)
    end = min(last, end if end is not None else last)
    sel = np.flatnonzero((years >= start) & (years <= end))
    if end - start + 1 > MAX_TERM_WINDOW:
        sel = sel[terms[sel] == terms.max()]

    S, TC, s_off, t_off, Dm = z["S"], z["TC"], z["s_off"], z["t_off"], z["D"]
    Mag = z["M"] if "M" in z.files else None            # older runs have no per-magic stats
    frames = {"y": [], "t": [], "S": [], "M": [], "TC": [], "D": [], "W": []}
    seen: set[int] = set()
    for f in sel:
        s = S[s_off[f]:s_off[f + 1]]
        tc = TC[t_off[f]:t_off[f + 1]]
        frames["y"].append(int(years[f]))
        frames["t"].append(int(terms[f]))
        frames["S"].append(s.ravel().tolist())
        # per-magic skill & affinity as raw bytes (16 per student), base64 to keep the file small
        frames["M"].append(base64.b64encode(Mag[s_off[f]:s_off[f + 1]].tobytes()).decode()
                           if Mag is not None else "")
        frames["TC"].append(tc.ravel().tolist())
        frames["D"].append([[round(float(v), 1) for v in row] for row in Dm[f]])
        frames["W"].append(json.loads(str(z["world"][f])))
        seen.update(s[:, 0].tolist())
        seen.update(tc[:, 0].tolist())
        seen.update(int(m) for m in s[:, 5] if m >= 0)

    # ---------- who to include
    P = h.people
    include = set(seen) | set(focus)
    rich: set[int] = set(focus)
    for f in focus:   # the chain's families and teaching lines, two levels
        r = h.p(f)
        fam = {_i(r["parent1"]), _i(r["parent2"]), _i(r["spouse"]), _i(r["mentor"])}
        for c in h.children.get(f, []):
            fam.add(c)
            fam.update(h.children.get(c, []))
        fam.update(h.proteges.get(f, []))
        fam = {x for x in fam if x >= 0}
        include |= fam
        rich |= fam
    for pid in list(include):   # one hop of family for everyone shown
        r = h.p(pid)
        include.update(x for x in (_i(r["parent1"]), _i(r["parent2"]), _i(r["spouse"])) if x >= 0)
        include.update(h.children.get(pid, []))
    notable = notable_rows(h, 8)
    for rows in notable.values():
        for pid, _ in rows:
            include.add(pid)
            rich.add(pid)
    rich |= {int(i) for i in P.index[(P["prodigy"] == 1) | (P["head_years"] > 0)] if int(i) in include}

    cols = ["name", "birth", "death", "origin", "parent1", "parent2", "spouse", "admitted", "first_major",
            "major", "left", "left_reason", "master", "mentor", "teacher_dept", "hired", "retired",
            "prodigy", "house", "mana", "wealth", "married", "head_years", "generation"]
    people = {}
    for pid in sorted(include):
        r = P.loc[pid]
        people[pid] = [
            r["name"], int(r["birth"]), _i(r["death"]), r["origin"], _i(r["parent1"]), _i(r["parent2"]),
            _i(r["spouse"]), _i(r["admitted"]), _d(r["first_major"]), _d(r["major"]), _i(r["left"]),
            r["left_reason"] or "", int(r["master"]), _i(r["mentor"]), _d(r["teacher_dept"]), _i(r["hired"]),
            _i(r["retired"]), int(r["prodigy"]), int(r["house"]), round(float(r["mana"])),
            round(float(r["wealth"]) * 100), _i(r["married"]), int(r["head_years"]), int(r["generation"]),
        ]
    timelines = {pid: [[y, _md(t)] for y, t in h.timeline(pid)] for pid in sorted(rich) if pid in people}

    # ---------- academy-wide panels
    cfg = json.loads((run_dir / "config.json").read_text()) if (run_dir / "config.json").exists() else {}
    rules = {"major": cfg.get("major_credits_to_graduate", 16), "electives": cfg.get("max_elective_credits", 8)}
    yearly = pd.read_csv(run_dir / "yearly.csv")
    yearly = yearly[(yearly["year"] >= start) & (yearly["year"] <= end)]
    shares = yearly.pivot(index="year", columns="dept", values="share")[DEPARTMENTS]
    titles = yearly.pivot(index="year", columns="dept", values="tournament_titles")[DEPARTMENTS]
    by_year: dict[int, list[dict]] = defaultdict(list)
    for e in h.events.values():
        if start <= e["year"] <= end:
            by_year[e["year"]].append(e)
    chronicle = {y: [_md(x) for x in _year_lines(evs)] for y, evs in by_year.items()}
    champions = {e["year"]: IDX[e["dept"]] for evs in by_year.values() for e in evs if e["type"] == "tournament"}

    data = {
        "name": run_dir.name, "departments": DEPARTMENTS, "colors": [COLORS[d] for d in DEPARTMENTS],
        "window": [start, end], "frames": frames, "stride": int(S.shape[1]), "tc_stride": int(TC.shape[1]),
        "has_stats": Mag is not None, "rules": rules,
        "people_cols": cols, "people": people, "timelines": timelines,
        "focus": focus, "notable": {k: [[pid, why] for pid, why in v if pid in people] for k, v in notable.items()},
        "shares": {"years": [int(y) for y in shares.index],
                   "values": [[round(float(v), 4) for v in row] for row in shares.to_numpy()]},
        "titles": {int(y): [int(v) for v in row] for y, row in zip(titles.index, titles.to_numpy())},
        "chronicle": chronicle, "champions": champions,
    }
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    template = (Path(__file__).parent / "viewer_template.html").read_text()
    out = run_dir / out_name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*__DATA__*/null", payload))
    return out
