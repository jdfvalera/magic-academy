"""Turn a finished simulation into a readable history (Markdown)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import TYPE_CHECKING

import pandas as pd

from .constants import DEPARTMENTS

if TYPE_CHECKING:
    from .sim import Academy


def _pct(x: float) -> str:
    return f"{x:.0%}"


def _n(k: int, word: str, plural: str | None = None) -> str:
    return f"{k} {word if k == 1 else (plural or word + 's')}"


def _eras(shares: pd.DataFrame, threshold: float, min_years: int = 5, max_gap: int = 3) -> list[str]:
    """Stretches where one department led with at least `threshold` share."""
    lead = shares.idxmax(axis=1)
    top = shares.max(axis=1)
    runs: list[list] = []  # [dept, start, end]
    for y in shares.index:
        d = lead[y] if top[y] >= threshold else None
        if d is None:
            continue
        if runs and runs[-1][0] == d and y - runs[-1][2] <= max_gap + 1:
            runs[-1][2] = y  # same department again after a short dip → same era
        else:
            runs.append([d, y, y])
    eras = []
    for d, a, b in runs:
        if b - a + 1 >= min_years:
            peak = shares.loc[a:b, d].max()
            eras.append(f"Years {a}–{b}: **the Age of {d}** (peak {_pct(peak)} of students)")
    return eras


def _event_detail(e: dict) -> str:
    d = e.get("detail")
    if not d:
        return ""
    if e["name"] == "Royal patronage":
        return f" favoring {d}"
    if e["name"] == "The Long Night":
        return f": darkness falls, and the realm turns to {d}"
    return f" {d}"


def _summary(ac: "Academy", yearly: pd.DataFrame) -> list[str]:
    cfg = ac.cfg
    ev = ac.events
    c = Counter(e["type"] for e in ev)
    shares = yearly.pivot(index="year", columns="dept", values="share")[DEPARTMENTS]
    final = yearly[yearly["year"] == yearly["year"].max()].set_index("dept")
    lines = ["## At a glance", ""]
    lines.append(f"- **{cfg.years} years**, {ac.next_id} students admitted, {len(ac.alumni)} graduates, "
                 f"{int(yearly['masters'].sum())} masters, {c['prodigy_arrives']} prodigies.")
    if cfg.enable_incidents:
        lines.append(f"- {c['discovery']} spells discovered, plus {c['hybrid_discovery']} hybrid spells; "
                     f"{c['scandal']} scandals ({c['secret_bribe']} bribes were never discovered).")
    if cfg.enable_wealth:
        lines.append(f"- {c['dropout']} students dropped out; {int(yearly['expelled'].sum())} were expelled.")
    lines.append(f"- Largest department at the end: **{shares.iloc[-1].idxmax()}** "
                 f"({_pct(shares.iloc[-1].max())}).")

    eras = _eras(shares[shares.index > 4], cfg.dominant_share)
    if eras:
        lines += ["", "**Eras**", ""] + [f"- {e}" for e in eras]

    stig = yearly.pivot(index="year", columns="dept", values="stigma")[DEPARTMENTS]
    worst = stig[stig.index > 10].mean().sort_values(ascending=False)
    how = "built up from what practitioners did" if cfg.stigma_mode == "emergent" else "starting from preset values"
    lines += ["", f"**Stigma** ({how}): most distrusted on average were "
                  + ", ".join(f"{d} ({v:.2f})" for d, v in worst.head(3).items()) + "."]
    if cfg.enable_tournament:
        changed = [(a, b) for a in range(len(DEPARTMENTS)) for b in range(len(DEPARTMENTS))
                   if ac.edge[a, b] > ac.base_edge[a, b] and ac.base_edge[a, b] < 0]
        if changed:
            lines += ["", "**Weaknesses overcome by counter-spells (at the end):** "
                          + ", ".join(f"{DEPARTMENTS[a]} vs {DEPARTMENTS[b]}" for a, b in changed) + "."]

    if cfg.enable_tournament and final["tournament_titles"].sum():
        titles = final["tournament_titles"].sort_values(ascending=False)
        top = ", ".join(f"{d} {int(n)}" for d, n in titles.items() if n > 0)
        lines += ["", f"**Tournament titles:** {top}"]

    if ac.alumni:
        al = pd.DataFrame(ac.alumni)
        al["legend"] = al["fame"] + 4 * al["discoveries"] + 10 * al["master"] + (al["career"].fillna(0) * 5)
        legends = al.sort_values("legend", ascending=False).head(5)
        lines += ["", "**Legends of the academy**", ""]
        for _, r in legends.iterrows():
            bits = [f"{r['dept']}, class of year {r['graduated']}"]
            if r["prodigy"]:
                bits.append("prodigy")
            if r["discoveries"]:
                bits.append(f"discovered {_n(int(r['discoveries']), 'spell')}")
            if r["fame"] >= 12:
                bits.append("tournament star")
            if isinstance(r["career"], float) and r["career"] >= ac.cfg.famous_threshold:
                bits.append("famous across the realm")
            if r["became_teacher"]:
                bits.append("later taught at the academy")
            lines.append(f"- **{r['name']}** ({', '.join(bits)})")

    if cfg.enable_teachers and ac.all_teachers:
        roots = Counter(t.root for t in ac.all_teachers.values())
        root, size = roots.most_common(1)[0]
        if size > 1:
            founder = ac.all_teachers[root]
            gens = max(t.generation for t in ac.all_teachers.values() if t.root == root)
            lines += ["", f"**Greatest teaching dynasty:** the line of {founder.name} "
                          f"({DEPARTMENTS[founder.dept]}): {size} teachers across {gens + 1} generations."]

    if cfg.enable_families and ac.annual:
        ann = pd.DataFrame(ac.annual)
        late = ann[ann["year"] > cfg.years - 20]
        lines += ["", f"**Families:** {ac.people.n} people lived in this history. In the last 20 years, "
                      f"{_pct(late['legacy_share'].mean())} of new students were children of alumni."]
        p = ac.people
        adm = [i for i in range(p.n) if p.admitted[i] >= 0]
        members: dict[int, list[int]] = defaultdict(list)
        for i in adm:
            members[int(p.house[i])].append(i)
        top = []
        for house, mem in sorted(members.items(), key=lambda kv: -len(kv[1]))[:5]:
            fav = Counter(int(p.major[i]) for i in mem if p.major[i] >= 0).most_common(1)
            magic = f", mostly {DEPARTMENTS[fav[0][0]]}" if fav and fav[0][1] / len(mem) >= 0.4 else ""
            first = min(mem, key=lambda i: p.admitted[i])
            top.append(f"House {p.surname[first]} ({len(mem)} students since year {int(p.admitted[first])}{magic})")
        if top:
            lines += ["", "**Great houses:** " + "; ".join(top)]
        if ac.founding_houses:
            recent = {int(p.house[i]) for i in adm if p.admitted[i] > cfg.years - 20}
            lines += ["", f"**Founding families:** {len(recent & ac.founding_houses)} of "
                          f"{len(ac.founding_houses)} families from the first four classes still send "
                          f"students in the last 20 years."]

    gone = [e for e in ev if e["type"] == "dept_extinct"]
    back = [e for e in ev if e["type"] == "revival"]
    if gone:
        lines += ["", "**Extinctions:** " + ", ".join(f"{e['dept']} (year {e['year']})" for e in gone)]
    if back:
        lines += ["", "**Revivals:** " + ", ".join(f"{e['dept']} (year {e['year']})" for e in back)]
    return lines + [""]


def _year_lines(evs: list[dict]) -> list[str]:
    by = defaultdict(list)
    for e in evs:
        by[e["type"]].append(e)
    out: list[str] = []
    add = out.append

    for e in by["academy_opens"]:
        add("The academy opens its gates to its first class of fifty students.")
    for e in by["world_event"]:
        what = _event_detail(e)
        ups = (f" Demand rises for {', '.join(e['demand_up'][:3])}."
               if e.get("demand_up") and e["name"] != "Royal patronage" else "")
        add(f"🌍 **{e['name']}{what}** begins in the wider world.{ups}")
    for e in by["world_event_ends"]:
        if e.get("savior"):
            add(f"🌅 **The Long Night ends. {e['savior']} is honored as the realm's savior**, and its stigma falls.")
        else:
            add(f"The {e['name'].lower().removeprefix('the ')} comes to an end.")
    for e in by["prodigy_arrives"]:
        tie = (f" Torn between {e['n_tied']} magics, they chose **{e['dept']}**."
               if e["n_tied"] > 1 else f" They enrolled in **{e['dept']}**.")
        heir = " A child of alumni." if e.get("legacy") else ""
        add(f"⭐ A prodigy arrives: **{e['student']}** (mana {e['mana']}).{tie}{heir}")
    for e in by["discovery"]:
        who = "the prodigy " if e.get("prodigy") else ""
        line = f"✨ {who}**{e['student']}** of {e['dept']} discovered *{e['spell']}*"
        if e.get("counter_kind") == "weakness":
            line += f", a way past {e['counter_against']}: {e['dept']} no longer fears it in duels"
        elif e.get("counter_kind") == "restore":
            line += f", winning back {e['dept']}'s old edge over {e['counter_against']}"
        add(line + ".")
    for e in by["counter_forgotten"]:
        back = f"; {e['against']} regains its edge" if e.get("restored") else ""
        add(f"The secret of {e['dept']}'s counter to {e['against']} was lost{back}.")
    for e in by["stigma_feared"]:
        add(f"😨 **{e['dept']} is now feared** across the academy (stigma {e['stigma']}).")
    for e in by["stigma_fades"]:
        add(f"🕊️ The fear of {e['dept']} fades (stigma {e['stigma']}).")
    for e in by["hybrid_discovery"]:
        kin = " (cousin magics)" if e.get("cousins") else ""
        add(f"✨ **{e['student']}** fused {e['dept']} and {e['dept2']}{kin} into *{e['spell']}*.")
    for e in by["tournament"]:
        line = (f"🏆 **{e['dept']} won the Interdepartmental Tournament**, beating {e['runner_up']} in the final.")
        if e.get("mvp"):
            line += f" Star duelist: {e['mvp']} ({e['mvp_dept']}, {e['mvp_wins']} wins)."
        if e.get("upsets"):
            u = e["upsets"][0]
            line += f" Upset of the year: {u['winner']} ({u['dept']}) beat {u['loser']}."
        add(line)
    for e in by["scandal"]:
        if e["kind"] == "bribery":
            add(f"⚖️ Scandal: {e['student']} of {e['dept']} was caught bribing an examiner and expelled.")
        elif e["kind"] == "cheating":
            add(f"⚖️ Scandal: {e['student']} of {e['dept']} was caught cheating to beat a rival and expelled.")
        elif e["kind"] == "forbidden":
            fate = " and was expelled" if e.get("expelled") else ", but was allowed to stay"
            add(f"⚖️ Scandal: {e['student']} was caught practicing forbidden {e['dept']}{fate}.")
        elif e["kind"] == "favoritism":
            add(f"⚖️ Scandal: {e['dept']}'s head {e['teacher']} sent {e['student']} to the tournament "
                f"over the stronger {e['snubbed']}.")
    for e in by["accident"]:
        add(f"💥 A serious {e['dept']} accident injured {e['student']}.")
    for e in by["duel_injury"]:
        add(f"💥 {e['student']} was badly hurt by {e['by']}'s {e['dept']} in a tournament duel.")
    for e in by["famous_alumnus"]:
        add(f"🌟 Alumnus **{e['student']}** ({e['dept']}) became famous across the realm.")
    for e in by["teacher_retires"]:
        if e.get("head"):
            add(f"{e['teacher']}, head of {e['dept']}, retired after {e['years']} years.")
    for e in by["teacher_dies"]:
        role = f"head of {e['dept']}" if e.get("head") else f"teacher of {e['dept']}"
        add(f"🕯️ {e['teacher']}, {role}, died at {e.get('age', '?')}.")
    for e in by["death"]:
        if e.get("student"):
            add(f"🕯️ {e['person']} died while still a student, at {e['age']}.")
    for e in by["new_head"]:
        add(f"{e['teacher']} became head of {e['dept']} (line of {e['lineage']}, generation {e['generation'] + 1}).")
    for e in by["outside_hire"]:
        add(f"A wandering master, {e['teacher']}, joined the {e['dept']} faculty.")
    for e in by["no_teachers"]:
        add(f"🕯️ **{e['dept']} has no teachers left.**")
    for e in by["dept_dominant"]:
        add(f"📈 **{e['dept']}** now dominates the academy with {_pct(e['share'])} of all students.")
    for e in by["dept_healthy"]:
        add(f"{e['dept']}'s dominance fades ({_pct(e['share'])} of students).")
    for e in by["dept_struggling"]:
        add(f"📉 {e['dept']} is struggling: only {e['majors']} students remain.")
    for e in by["dept_extinct"]:
        add(f"💀 **{e['dept']} has no students left.** Its halls stand empty.")
    for e in by["revival"]:
        add(f"🌱 **{e['dept']} returns!** {e['majors']} students have taken up the old magic.")

    # people, summarized
    masters = by["graduate_master"]
    if masters:
        best = sorted(masters, key=lambda e: -e["skill"])[:3]
        names = ", ".join(f"{e['student']} ({e['dept']})" for e in best)
        add(f"🎓 {_n(len(masters), 'graduate')} earned the title of master, led by {names}.")
    for e in by["graduate_prodigy"]:
        add(f"The prodigy {e['student']} graduated from {e['dept']} but fell short of mastery.")
    hires = by["hired"]
    if hires:
        add("New teachers: " + ", ".join(f"{e['teacher']} ({e['dept']}"
                                         + (f", protégé of {e['mentor']}" if e.get("mentor") else "") + ")"
                                         for e in hires) + ".")
    sw = by["switch"]
    for e in sw:
        if e.get("prodigy"):
            add(f"The prodigy **{e['student']}** left {e['from_dept']} for {e['dept']}.")
    if len(sw):
        flows = Counter(e["dept"] for e in sw)
        top = ", ".join(f"{d} +{n}" for d, n in flows.most_common(3))
        add(f"{_n(len(sw), 'student')} switched majors (biggest gains: {top}).")
    drops = by["dropout"]
    for e in drops:
        if e.get("prodigy"):
            add(f"The prodigy {e['student']} dropped out of {e['dept']}.")
    if drops:
        add(f"{_n(len(drops), 'student')} dropped out.")
    if by["expelled"]:
        add(f"{_n(len(by['expelled']), 'student')} {'was' if len(by['expelled']) == 1 else 'were'} expelled after failing twice.")
    if by["unfinished"]:
        add(f"{_n(len(by['unfinished']), 'student')} left after {by['unfinished'][0]['years']} years without finishing their degree.")
    return out


def _decade_lines(evs: list[dict], ac: "Academy") -> list[str]:
    """A compressed summary of ten years, for long runs."""
    by = defaultdict(list)
    for e in evs:
        by[e["type"]].append(e)
    out: list[str] = []
    add = out.append
    for e in by["world_event"]:
        add(f"🌍 {e['name']}{_event_detail(e)} began (year {e['year']}, {e['years']} years).")
    for e in by["world_event_ends"]:
        if e.get("savior"):
            add(f"🌅 The Long Night ended; {e['savior']} was honored as the realm's savior (year {e['year']}).")
    for t in ("stigma_feared", "stigma_fades"):
        for e in by[t]:
            add(_year_lines([e])[0].rstrip(".") + f" (year {e['year']}).")
    counters = [e for e in by["discovery"] if e.get("counter_kind")]
    if counters:
        add("⚔️ Counter-spells: " + ", ".join(
            f"{e['dept']} {'got past' if e['counter_kind'] == 'weakness' else 'won back its edge over'} "
            f"{e['counter_against']} ({e['year']})" for e in counters) + ".")
    if by["counter_forgotten"]:
        add("Forgotten counters: " + ", ".join(f"{e['dept']} vs {e['against']}" for e in by["counter_forgotten"]) + ".")
    for t in ("dept_dominant", "dept_struggling", "dept_extinct", "revival", "no_teachers"):
        done = set()
        for e in by[t]:
            if e["dept"] in done:   # once per department per decade
                continue
            done.add(e["dept"])
            add(_year_lines([e])[0].rstrip(".") + f" (year {e['year']}).")
    if by["prodigy_arrives"]:
        add("⭐ Prodigies: " + ", ".join(f"{e['student']} ({e['dept']}, {e['year']})" for e in by["prodigy_arrives"]) + ".")
    titles = Counter(e["dept"] for e in by["tournament"])
    if titles:
        add("🏆 Tournament titles: " + ", ".join(f"{d} {n}" for d, n in titles.most_common()) + ".")
    disc = by["discovery"] + by["hybrid_discovery"]
    if disc:
        named = ", ".join(f"*{e['spell']}*" for e in disc[:3])
        add(f"✨ {_n(len(disc), 'spell')} discovered, including {named}.")
    heads = by["new_head"]
    if heads:
        add("New department heads: " + ", ".join(f"{e['teacher']} ({e['dept']})" for e in heads) + ".")
    if by["scandal"]:
        kinds = Counter(e["kind"] for e in by["scandal"])
        add(f"⚖️ {_n(len(by['scandal']), 'scandal')} ({', '.join(f'{k} {n}' for k, n in kinds.items())}).")
    if by["famous_alumnus"]:
        add("🌟 Became famous: " + ", ".join(f"{e['student']} ({e['dept']})" for e in by["famous_alumnus"]) + ".")
    gone = [e for e in by["teacher_dies"] if e.get("head")]
    if gone:
        add("🕯️ Died in office: " + ", ".join(f"{e['teacher']}, head of {e['dept']}" for e in gone) + ".")
    m, sw, dr = len(by["graduate_master"]), len(by["switch"]), len(by["dropout"])
    add(f"🎓 {_n(m, 'master')} graduated; {_n(sw, 'student')} switched majors; {_n(dr, 'student')} dropped out.")
    return out


def write_chronicle(ac: "Academy", path, title: str = "Chronicle") -> None:
    yearly = pd.DataFrame(ac.yearly)
    by_year: dict[int, list[dict]] = defaultdict(list)
    for e in ac.events:
        by_year[e["year"]].append(e)

    lines = [f"# {title}", ""] + _summary(ac, yearly)
    shares = yearly.pivot(index="year", columns="dept", values="share")
    if ac.cfg.years > 150:  # long runs: one section per decade (full detail lives in biographies)
        lines += ["*Long run: one entry per decade. Use `python -m academy follow <name>` for "
                  "individual lives.*", ""]
        for start in range(1, ac.cfg.years + 1, 10):
            end = min(start + 9, ac.cfg.years)
            evs = [e for y in range(start, end + 1) for e in by_year.get(y, [])]
            avg = shares.loc[start:end].mean()
            lines += [f"## Years {start}–{end}  ·  largest: {avg.idxmax()} ({_pct(avg.max())} on average)", ""]
            lines += [f"- {x}" for x in _decade_lines(evs, ac)] + [""]
        with open(path, "w") as f:
            f.write("\n".join(lines))
        return
    for year in sorted(by_year):
        entries = _year_lines(by_year[year])
        if not entries:
            continue
        header = f"## Year {year}"
        if year in shares.index:
            row = shares.loc[year]
            header += f"  ·  largest: {row.idxmax()} ({_pct(row.max())})"
        lines += [header, "", *[f"- {x}" for x in entries], ""]
    with open(path, "w") as f:
        f.write("\n".join(lines))
