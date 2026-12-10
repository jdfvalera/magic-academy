"""Watch one life, then the next: biographies, family trees, teaching lineages, heirs.

Reads a run's academy.db (written by `python -m academy run`).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

import pandas as pd


# ------------------------------------------------------------------ loading
def latest_run(root: str | Path = "runs/single") -> Path:
    runs = [p for p in Path(root).glob("*") if (p / "academy.db").exists()]
    if not runs:
        raise SystemExit(f"No runs with academy.db under {root}. Run `python -m academy run` first.")
    return max(runs, key=lambda p: (p / "academy.db").stat().st_mtime)


class History:
    """A run's people and events, loaded from SQLite with handy indexes."""

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        con = sqlite3.connect(self.run_dir / "academy.db")
        self.people = pd.read_sql("SELECT * FROM people", con).set_index("id", drop=False)
        ev = pd.read_sql("SELECT * FROM events", con).set_index("id")
        links = pd.read_sql("SELECT * FROM event_people", con)
        con.close()
        self.end_year = int(max(self.people["birth"].max(), ev["year"].max() if len(ev) else 0))
        self.events = {int(i): {"year": int(r.year), "term": int(r.term), "type": r.type, **json.loads(r.data)}
                       for i, r in ev.iterrows()}
        self.by_person: dict[int, list[tuple[int, str]]] = defaultdict(list)
        for eid, pid, role in links.itertuples(index=False):
            self.by_person[int(pid)].append((int(eid), role))
        self.children: dict[int, list[int]] = defaultdict(list)
        for pid, p1, p2 in self.people[["id", "parent1", "parent2"]].itertuples(index=False):
            for par in (p1, p2):
                if par >= 0:
                    self.children[int(par)].append(int(pid))
        self.proteges: dict[int, list[int]] = defaultdict(list)
        m = self.people[self.people["mentor"].notna()]
        for pid, mentor in m[["id", "mentor"]].itertuples(index=False):
            self.proteges[int(mentor)].append(int(pid))

    # -------------------------------------------------------------- lookup
    def find(self, query: str) -> int:
        if re.fullmatch(r"\d+", query.strip()):
            pid = int(query)
            if pid in self.people.index:
                return pid
            raise SystemExit(f"No person with id {pid}.")
        q = query.strip().lower()
        names = self.people["name"].str.lower()
        hits = self.people[names == q]
        if hits.empty:
            hits = self.people[names.str.contains(re.escape(q))]
        if hits.empty:
            raise SystemExit(f"Nobody named {query!r}. Try `python -m academy notable`.")
        if len(hits) > 1:
            # prefer people who attended the academy, then the most eventful
            hits = hits.assign(n_ev=[len(self.by_person.get(int(i), [])) for i in hits["id"]],
                               att=hits["admitted"].notna()).sort_values(["att", "n_ev"], ascending=False)
            if len(hits) > 1 and hits.iloc[0]["name"].lower() != q:
                print(f"{len(hits)} people match {query!r}; following the most eventful. Others:")
                for _, r in hits.iloc[1:8].iterrows():
                    print(f"  {int(r['id']):>7}  {r['name']}  {self.lifespan(int(r['id']))}")
        return int(hits.iloc[0]["id"])

    def p(self, pid: int) -> pd.Series:
        return self.people.loc[pid]

    def name(self, pid) -> str:
        if pid is None or pd.isna(pid) or pid < 0:
            return "an outsider"
        return str(self.people.at[int(pid), "name"])

    def lifespan(self, pid: int) -> str:
        r = self.p(pid)
        if pd.notna(r["death"]):
            return f"{int(r['birth'])}–{int(r['death'])}"
        return f"b. {int(r['birth'])}"

    def age(self, pid: int, year: int) -> int:
        return int(year - self.p(pid)["birth"])

    # --------------------------------------------------------------- heirs
    def heirs(self, pid: int, order: str = "child") -> list[int]:
        kids = sorted(self.children.get(pid, []), key=lambda c: self.p(c)["birth"])
        attended = [c for c in kids if pd.notna(self.p(c)["admitted"])]
        others = [c for c in kids if c not in attended]
        # protégés who became teachers first (only they can carry a teaching line on)
        prot = sorted(set(self.proteges.get(pid, [])),
                      key=lambda c: (pd.isna(self.p(c)["hired"]), self.p(c)["admitted"]))
        groups = [attended, others, prot] if order == "child" else [prot, attended, others]
        return [c for g in groups for c in g]

    def chain(self, pid: int, generations: int, order: str = "child") -> list[int]:
        out = [pid]
        while len(out) < generations:
            nxt = [h for h in self.heirs(out[-1], order) if h not in out]
            if not nxt:
                break
            # prefer heirs who outlive this person, then those whose own line continues
            died = self.p(out[-1])["death"]
            alive = [h for h in nxt if pd.isna(died) or pd.isna(self.p(h)["death"]) or self.p(h)["death"] > died]
            pool = alive or nxt
            out.append(next((h for h in pool if self.heirs(h, order)), pool[0]))
        return out

    # ----------------------------------------------------------- timeline
    def timeline(self, pid: int) -> list[tuple[int, str]]:
        """(year, sentence) for everything that happened to this person."""
        r = self.p(pid)
        items: list[tuple[int, float, str]] = []
        add = lambda y, text, order=0.5: items.append((int(y), order, text))  # noqa: E731

        par = [self.name(x) for x in (r["parent1"], r["parent2"]) if x != -1]
        born = f"Born to {' and '.join(par)}." if par and r["parent1"] >= 0 else "Born."
        add(r["birth"], born, 0)
        if pd.notna(r["admitted"]):
            how = " as a child of alumni" if r["legacy"] else ""
            add(r["admitted"], f"Entered the academy{how} at {self.age(pid, r['admitted'])}, choosing "
                               f"**{r['first_major']}**.", 0.1)
        elif r["origin"] in ("child", "grandchild") and r["birth"] + 16 <= self.end_year:
            add(r["birth"] + 16, "Did not attend the academy.", 0.1)
        if r["origin"] == "founder":
            add(r["hired"] if pd.notna(r["hired"]) else r["birth"],
                f"A founding teacher of {r['teacher_dept']}.", 0.1)

        seen = set()
        for eid, role in sorted(self.by_person.get(pid, []), key=lambda x: x[0]):
            if (eid, role) in seen:
                continue
            seen.add((eid, role))
            e = self.events[eid]
            text = _personal(e, role, pid)
            if text:
                add(e["year"], text, 0.3 + e["term"] * 0.1)

        if r["left_reason"] == "graduated" and not r["master"]:
            add(r["left"], f"Graduated in {r['major']} (skill {r['skill']:.0f}).", 0.8)
        if pd.notna(r["married"]):
            sp = self.name(r["spouse"]) if r["spouse"] >= 0 else "an outsider from beyond the academy"
            add(r["married"], f"Married {sp}.", 0.85)
        for c in self.children.get(pid, []):
            cr = self.p(c)
            fate = ""
            if pd.notna(cr["admitted"]):
                fate = f" (later studied {cr['first_major']})"
            add(cr["birth"], f"Child born: {cr['name']}{fate}.", 0.9)
        if pd.notna(r["death"]) and not any(t in ("teacher_dies", "death")
                                            for t in (self.events[e]["type"] for e, _ in self.by_person.get(pid, []))):
            add(r["death"], f"Died at {int(r['death'] - r['birth'])}.", 0.99)
        items.sort(key=lambda x: (x[0], x[1]))
        return [(y, t) for y, _, t in items]

    # ----------------------------------------------------------- summary
    def headline(self, pid: int) -> list[str]:
        r = self.p(pid)
        out = []
        if r["origin"] == "outsider":
            out.append("**Origin:** an outsider, first of their family at the academy")
        elif r["origin"] in ("legacy", "child", "grandchild"):
            par = " and ".join(self.name(x) for x in (r["parent1"], r["parent2"]) if x != -1)
            out.append(f"**Origin:** child of {par} · generation {int(r['generation'])} of the {r['surname']} line")
        elif r["origin"] == "founder":
            out.append("**Origin:** founding teacher")
        elif r["origin"] == "outside_teacher":
            out.append("**Origin:** a wandering master who joined the faculty")
        bits = [f"mana {r['mana']:.0f}", f"family wealth {r['wealth']:.0%}"]
        if r["prodigy"]:
            bits.insert(0, "⭐ prodigy")
        if pd.notna(r["admitted"]):
            m = r["major"] if isinstance(r["major"], str) else r["first_major"]
            bits.insert(0, f"**{m}**" + (f" (first chose {r['first_major']})" if r["first_major"] != m else ""))
            if r["master"]:
                bits.append("master")
        out.append("**Magic:** " + " · ".join(bits))
        if pd.notna(r["hired"]):
            line = f"**Teaching:** {r['teacher_dept']} from year {int(r['hired'])}"
            if pd.notna(r["retired"]):
                line += f" to {int(r['retired'])}"
            if r["head_years"]:
                line += f" · head for {int(r['head_years'])} years"
            if pd.notna(r["teacher_root"]) and r["teacher_root"] != pid:
                line += f" · line of {self.name(r['teacher_root'])} (generation {int(r['teacher_gen']) + 1})"
            out.append(line)
        kids = self.children.get(pid, [])
        if pd.notna(r["married"]) or kids:
            sp = self.name(r["spouse"]) if r["spouse"] >= 0 else ("an outsider" if r["spouse"] == -2 else "—")
            att = sum(pd.notna(self.p(c)["admitted"]) for c in kids)
            out.append(f"**Family:** spouse {sp} · {len(kids)} children ({att} attended the academy)")
        return out

    def _tag(self, pid: int) -> str:
        r = self.p(pid)
        bits = [self.lifespan(pid)]
        if pd.notna(r["admitted"]):
            bits.append(f"★ {r['major'] if isinstance(r['major'], str) else r['first_major']}"
                        + (" master" if r["master"] else ""))
        if pd.notna(r["hired"]):
            bits.append(f"teacher of {r['teacher_dept']}")
        if r["prodigy"]:
            bits.append("prodigy")
        return f"{r['name']} [{int(pid)}] ({', '.join(bits)})"

    def family_tree(self, pid: int, down: int = 3) -> list[str]:
        r = self.p(pid)
        lines = []
        for label, par in (("Parent", r["parent1"]), ("Parent", r["parent2"])):
            if par >= 0:
                pr = self.p(int(par))
                gp = [self.name(x) for x in (pr["parent1"], pr["parent2"]) if x >= 0]
                lines.append(f"{label}: {self._tag(int(par))}" + (f" — child of {' & '.join(gp)}" if gp else ""))
            elif par == -2:
                lines.append(f"{label}: an outsider")
        if lines:
            lines.append("")
        lines.append(self._tag(pid))

        def walk(p: int, prefix: str, depth: int):
            kids = sorted(self.children.get(p, []), key=lambda c: self.p(c)["birth"])
            for i, c in enumerate(kids):
                last = i == len(kids) - 1
                lines.append(f"{prefix}{'└─ ' if last else '├─ '}{self._tag(c)}")
                if depth > 1:
                    walk(c, prefix + ("   " if last else "│  "), depth - 1)

        walk(pid, "", down)
        return lines

    def mentor_tree(self, pid: int, down: int = 3) -> list[str]:
        chain, cur = [], self.p(pid)["mentor"]
        while pd.notna(cur) and int(cur) not in chain and len(chain) < 12:
            chain.append(int(cur))
            cur = self.p(int(cur))["mentor"]
        lines = []
        for i, m in enumerate(reversed(chain)):
            lines.append("   " * i + ("└─ " if i else "") + self._tag(m))
        indent = "   " * len(chain)
        lines.append(indent + ("└─ " if chain else "") + self._tag(pid))

        def walk(p: int, prefix: str, depth: int):
            kids = sorted(set(self.proteges.get(p, [])), key=lambda c: self.p(c)["admitted"])
            for i, c in enumerate(kids):
                last = i == len(kids) - 1
                lines.append(f"{prefix}{'└─ ' if last else '├─ '}{self._tag(c)}")
                if depth > 1:
                    walk(c, prefix + ("   " if last else "│  "), depth - 1)

        walk(pid, indent + "   ", down)
        return lines

    def biography(self, pid: int, order: str = "child") -> list[str]:
        r = self.p(pid)
        if pd.notna(r["death"]):
            life = f"*Year {int(r['birth'])} – year {int(r['death'])} (died at {int(r['death'] - r['birth'])})*"
        else:
            life = f"*Born year {int(r['birth'])}; alive at the end of the run (age {self.end_year - int(r['birth'])})*"
        lines = [f"## {r['name']}  ·  id {int(pid)}", "", life, ""]
        lines += [f"- {x}" for x in self.headline(pid)] + ["", "### Life", ""]
        for y, text in self.timeline(pid):
            lines.append(f"- **Year {y}** (age {self.age(pid, y)}): {text}")
        lines += ["", "### Family tree", "", "```", *self.family_tree(pid), "```", ""]
        if pd.notna(self.p(pid)["mentor"]) or self.proteges.get(pid):
            lines += ["### Teaching lineage", "", "```", *self.mentor_tree(pid), "```", ""]
        heirs = self.heirs(pid, order)
        if heirs:
            lines += ["**Heirs** (who to follow next): " + ", ".join(
                f"{self.name(h)} [{h}]" for h in heirs[:6]), ""]
        return lines


def _personal(e: dict, role: str, pid: int) -> str | None:
    t = e["type"]
    if t == "prodigy_arrives":
        return (f"⭐ Arrived as a prodigy (mana {e['mana']}); torn between {e['n_tied']} magics, "
                f"chose {e['dept']}.")
    if t == "switch":
        return f"Switched majors: {e['from_dept']} → **{e['dept']}**."
    if t == "mentorship":
        return (f"Became the protégé of {e['teacher']}." if role == "student"
                else f"Took {e['student']} as a protégé.")
    if t == "discovery":
        if e.get("counter_kind") == "weakness":
            return f"✨ Discovered *{e['spell']}*, a counter-spell: {e['dept']} no longer fears {e['counter_against']}."
        if e.get("counter_kind") == "restore":
            return f"✨ Discovered *{e['spell']}*, winning back {e['dept']}'s edge over {e['counter_against']}."
        return f"✨ Discovered *{e['spell']}*."
    if t == "hybrid_discovery":
        return f"✨ Fused {e['dept']} and {e['dept2']} into *{e['spell']}*."
    if t == "tournament":
        if role == "champion":
            return f"🏆 Won the Interdepartmental Tournament for {e['dept']}."
        if role == "competitor":
            return f"Competed in the tournament ({e['dept']} won)."
        if role == "mvp":
            return f"Star duelist of the tournament ({e['mvp_wins']} wins)."
        if role == "upset_winner":
            u = next((u for u in e.get("upsets", []) if u.get("winner_id") == pid), None)
            return f"Pulled off a famous upset over {u['loser']}." if u else None
        if role == "upset_loser":
            return "Lost a duel to an underdog."
    if t == "duel_injury":
        return f"💥 Badly hurt by {e['by']} in a tournament duel." if role == "student" \
            else f"Badly injured {e['student']} in a tournament duel."
    if t == "accident":
        return f"💥 Injured in a serious {e['dept']} accident."
    if t == "scandal":
        k = e["kind"]
        if role == "snubbed":
            return f"Passed over for the tournament in favor of {e['student']}."
        if role == "teacher":
            return f"⚖️ Caught favoring {e['student']} for the tournament."
        return {"bribery": "⚖️ Caught bribing an examiner; expelled.",
                "cheating": "⚖️ Caught cheating to beat a rival; expelled.",
                "forbidden": "⚖️ Caught practicing forbidden magic" + ("; expelled." if e.get("expelled") else "."),
                "favoritism": "Chosen for the tournament over a stronger classmate."}.get(k)
    if t == "secret_bribe":
        return "Quietly bribed an examiner to pass (never discovered)."
    if t == "expelled":
        return "Expelled after failing twice."
    if t == "unfinished":
        return f"Left after {e['years']} years without finishing ({e['credits']} of the major subjects needed)."
    if t == "dropout":
        return f"Dropped out under stress (wealth {e['wealth']:.0%})."
    if t == "graduate_master":
        return f"🎓 Graduated a **master of {e['dept']}** (skill {e['skill']})."
    if t == "graduate_prodigy":
        return f"Graduated from {e['dept']} but fell short of mastery."
    if t == "famous_alumnus":
        return "🌟 Became famous across the realm."
    if t == "hired":
        if role == "mentor":
            return f"Their protégé {e['teacher']} joined the faculty."
        return f"Joined the {e['dept']} faculty (line of {e['lineage']}, generation {e['generation'] + 1})."
    if t == "outside_hire":
        return f"Joined the {e['dept']} faculty as a wandering master."
    if t == "new_head":
        return f"Became **head of {e['dept']}**."
    if t == "teacher_retires":
        return f"Retired from teaching after {e['years']} years."
    if t == "teacher_dies":
        return f"🕯️ Died at {e.get('age', '?')}, still teaching {e['dept']}."
    if t == "death":
        return f"🕯️ Died at {e['age']}" + (" while still a student." if e.get("student") else ".")
    return None


# ------------------------------------------------------------------ commands
def follow(run_dir, query: str, generations: int = 5, order: str = "child") -> tuple[Path, list[int], History]:
    h = History(run_dir)
    pid = h.find(query)
    chain = h.chain(pid, generations, order)
    lines = [f"# Following {h.name(pid)}", ""]
    if len(chain) > 1:
        lines += ["Then their heirs, one life after another: " + " → ".join(
            f"{h.name(c)} ({h.lifespan(c)})" for c in chain), ""]
    for i, c in enumerate(chain):
        if i:
            lines += ["---", "", f"*Heir {i}: {h.name(c)}, "
                      f"{'child' if c in h.children.get(chain[i - 1], []) else 'protégé'} of {h.name(chain[i - 1])}*", ""]
        lines += h.biography(c, order)
    out_dir = h.run_dir / "follow"
    out_dir.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", h.name(pid).lower()).strip("_")
    out = out_dir / f"{pid}_{slug}.md"
    out.write_text("\n".join(lines))
    return out, chain, h


def notable_rows(h: History, limit: int = 10) -> dict[str, list[tuple[int, str]]]:
    """People worth following, by category: {title: [(person id, why)]}."""
    P = h.people
    out: dict[str, list[tuple[int, str]]] = {}

    prod = P[P["prodigy"] == 1].sort_values("fame", ascending=False)
    out["⭐ Prodigies (most famous first)"] = [
        (int(r.id), f"{r.major or r.teacher_dept or ''}{' · master' if r.master else ''}"
                    f"{' · teacher' if pd.notna(r.hired) else ''}") for r in prod.itertuples()][:limit]

    # family founders: first-generation alumni with the most descendants who attended the academy
    att = set(P.index[P["admitted"].notna()])
    roots = P[(P["admitted"].notna()) & (P["generation"] == 0)]
    scores = []
    for pid in roots["id"]:
        stack, n_att, depth = [(int(pid), 0)], 0, 0
        while stack:
            q, d = stack.pop()
            for c in h.children.get(q, []):
                if c in att:
                    n_att += 1
                depth = max(depth, d + 1)
                stack.append((c, d + 1))
        if n_att:
            scores.append((n_att, depth, int(pid)))
    scores.sort(reverse=True)
    out["🏰 Family founders (descendants at the academy · generations)"] = [
        (pid, f"{n} descendants at the academy · {d} generations · House {h.p(pid)['surname']}")
        for n, d, pid in scores[:limit]]

    tr = P[P["teacher_root"].notna()].groupby("teacher_root").size().sort_values(ascending=False)
    out["📜 Teaching dynasties (founder · teachers in their line)"] = [
        (int(root), f"{n} teachers · {h.p(int(root))['teacher_dept']}") for root, n in tr.items() if n > 1][:limit]

    busy = sorted(((len({e for e, _ in v}), pid) for pid, v in h.by_person.items()), reverse=True)
    out["📖 Most eventful lives"] = [(pid, f"{n} events") for n, pid in busy[:limit]]

    fam = [e for e in h.events.values() if e["type"] == "famous_alumnus"]
    out["🌟 Famous alumni"] = [(e["student_id"], f"{e['dept']} · famous in year {e['year']}") for e in fam[:limit]]
    return out


def notable(run_dir, limit: int = 10) -> str:
    h = History(run_dir)
    out = []
    for title, rows in notable_rows(h, limit).items():
        out.append(f"\n{title}")
        for pid, why in rows:
            out.append(f"  {pid:>7}  {h.name(pid):<28} {h.lifespan(pid):<11} {why}")
    out.append("\nFollow someone:  python -m academy follow <id or name>")
    return "\n".join(out)
