"""Write a finished run to SQLite: people, events (indexed by person), yearly tables.

    people         one row per person who ever existed (students, teachers, alumni, children)
    events         every logged event (data as JSON)
    event_people   which people each event involves, and in what role
    yearly         per year × department metrics
    annual         academy-wide yearly numbers (legacy share, population, …)
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from .constants import DEPARTMENTS
from .people import LEFT_REASONS, ORIGINS

if TYPE_CHECKING:
    from .sim import Academy

_ID_KEYS = ["student_id", "teacher_id", "person_id", "mentor_id", "mvp_id", "by_id", "snubbed_id"]


def _dept(i: int):
    return DEPARTMENTS[i] if 0 <= i < len(DEPARTMENTS) else None


def write_db(ac: "Academy", path: str | Path) -> None:
    path = Path(path)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    p = ac.people
    n = p.n
    cols = {k: v[:n] for k, v in p.cols.items()}
    df = pd.DataFrame({
        "id": range(n),
        "name": [p.name(i) for i in range(n)],
        "given": p.given, "surname": p.surname, "suffix": p.suffix,
        **{k: cols[k] for k in ("birth", "death", "parent1", "parent2", "spouse", "married", "generation",
                                "mana", "wealth", "prodigy", "admitted", "left", "master", "skill", "mentor",
                                "hired", "retired", "head_years", "teacher_root", "teacher_gen", "fame",
                                "discoveries", "career", "n_children", "n_children_admitted", "legacy", "house")},
        "origin": [ORIGINS[o] for o in cols["origin"]],
        "first_major": [_dept(int(x)) for x in cols["first_major"]],
        "major": [_dept(int(x)) for x in cols["major"]],
        "teacher_dept": [_dept(int(x)) for x in cols["teacher_dept"]],
        "left_reason": [LEFT_REASONS[x] or None for x in cols["left_reason"]],
    })
    for c in ("death", "admitted", "left", "married", "hired", "retired", "mentor", "teacher_root", "teacher_gen"):
        df[c] = df[c].where(df[c] >= 0)  # -1 → NULL
    for c in ("prodigy", "master", "legacy"):
        df[c] = df[c].astype(int)
    df.to_sql("people", con, index=False)

    ev_rows, link_rows = [], []
    for eid, e in enumerate(ac.events):
        data = {k: v for k, v in e.items() if k not in ("year", "term", "type")}
        ev_rows.append((eid, e["year"], e["term"], e["type"], e.get("dept"), json.dumps(data)))
        for key in _ID_KEYS:
            v = e.get(key)
            if isinstance(v, int) and v >= 0:
                link_rows.append((eid, v, key[:-3]))
        champs = set(e.get("champion_ids") or [])
        for v in champs:
            link_rows.append((eid, v, "champion"))
        for v in e.get("competitor_ids") or []:
            if v not in champs:
                link_rows.append((eid, v, "competitor"))
        for u in e.get("upsets") or []:
            if "winner_id" in u:
                link_rows.append((eid, u["winner_id"], "upset_winner"))
                link_rows.append((eid, u["loser_id"], "upset_loser"))
    con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, year INT, term INT, type TEXT, dept TEXT, data TEXT)")
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", ev_rows)
    con.execute("CREATE TABLE event_people (event_id INT, person_id INT, role TEXT)")
    con.executemany("INSERT INTO event_people VALUES (?,?,?)", link_rows)

    pd.DataFrame(ac.yearly).to_sql("yearly", con, index=False)
    pd.DataFrame(ac.annual).to_sql("annual", con, index=False)

    for stmt in [
        "CREATE INDEX ix_people_name ON people(name)",
        "CREATE INDEX ix_people_surname ON people(surname)",
        "CREATE INDEX ix_people_p1 ON people(parent1)",
        "CREATE INDEX ix_people_p2 ON people(parent2)",
        "CREATE INDEX ix_people_mentor ON people(mentor)",
        "CREATE INDEX ix_ep_person ON event_people(person_id)",
        "CREATE INDEX ix_ep_event ON event_people(event_id)",
        "CREATE INDEX ix_events_year ON events(year)",
        "CREATE INDEX ix_events_type ON events(type)",
    ]:
        con.execute(stmt)
    con.commit()
    con.close()
