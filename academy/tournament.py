"""v4 — the yearly Interdepartmental Tournament (DESIGN §9)."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

import numpy as np

from . import social, teachers
from .constants import BEATS, DEPARTMENTS, IDX, N_DEPTS

if TYPE_CHECKING:
    from .sim import Academy

def base_edges() -> np.ndarray:
    """The inherent matchups (DESIGN §2.2): edge[a, b] = +1 if a beats b, −1 if b beats a, else 0."""
    e = np.zeros((N_DEPTS, N_DEPTS), dtype=int)
    for a, bs in BEATS.items():
        for b in bs:
            e[IDX[a], IDX[b]] = 1
            e[IDX[b], IDX[a]] = -1
    return e


def _modifier(cfg, edge: np.ndarray) -> np.ndarray:
    """Power multiplier for magic a dueling magic b, from the current edges."""
    mod = np.ones((N_DEPTS, N_DEPTS))
    mod[edge > 0] = cfg.matchup_advantage
    mod[edge < 0] = cfg.matchup_disadvantage
    return mod


# ------------------------------------------------------------ counter-spells
def counter_spell(ac: "Academy", m: int) -> tuple[int, str] | None:
    """A discovery in magic m turns out to be a counter-spell. It targets the matchup that has hurt
    m most in recent tournaments: a weakness becomes an even match, or a lost edge is won back.
    Inherent advantages are never exceeded. Returns (opponent, kind) or None if nothing to fix."""
    base = ac.base_edge
    cand = [x for x in range(N_DEPTS) if x != m and ac.edge[m, x] < max(base[m, x], 0)]
    if not cand:
        return None
    w = 1.0 + ac.duel_losses[m, cand]
    x = int(cand[ac.rng.choice(len(cand), p=w / w.sum())])
    kind = "weakness" if ac.edge[m, x] < 0 else "restore"
    ac.edge[m, x] += 1
    ac.edge[x, m] -= 1
    return x, kind


def forget_counters(ac: "Academy") -> None:
    """Counter-spells fade unless kept alive; a struggling magic forgets faster."""
    cfg, rng = ac.cfg, ac.rng
    for a in range(N_DEPTS):
        for b in range(N_DEPTS):
            if ac.edge[a, b] <= ac.base_edge[a, b]:
                continue   # only look at matchups where a gained something
            weak = ac.dept_state[a] in ("struggling", "extinct")
            if rng.random() < cfg.counter_forget * (3 if weak else 1):
                ac.edge[a, b] -= 1
                ac.edge[b, a] += 1
                ac.event("counter_forgotten", dept=DEPARTMENTS[a], against=DEPARTMENTS[b],
                         restored=bool(ac.edge[b, a] > 0))
    ac.duel_losses *= 0.7


def run(ac: "Academy") -> None:
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    n = len(s)
    if n == 0:
        return
    mod = _modifier(cfg, ac.edge)
    km = s.skill[np.arange(n), s.major]
    hd = teachers.heads(ac)
    risk = np.array([cfg.risk[d] for d in DEPARTMENTS])

    # --- selection (department heads pick champions; favoritism possible)
    teams: dict[int, list[int]] = {}
    favored: dict[int, tuple[int, int]] = {}
    for m in range(N_DEPTS):
        rows = np.flatnonzero(s.major == m)
        if len(rows) == 0:
            continue
        order = rows[np.argsort(-km[rows])]
        k = cfg.champions_per_dept
        team = [int(r) for r in order[:k]]
        bench = order[k:k + 6]
        if (cfg.enable_teachers and hd[m] is not None and len(bench) and len(team) == k
                and rng.random() < cfg.favoritism_prob):
            proteges = [int(r) for r in bench if s.mentor[r] == hd[m].id]
            pick = proteges[0] if proteges else (int(bench[np.argmax(s.wealth[bench])])
                                                 if cfg.enable_wealth else None)
            if pick is not None:
                favored[m] = (pick, team[-1])
                if cfg.enable_social:
                    social.add_rivalry(ac, pick, team[-1])
                team[-1] = pick
        teams[m] = team
        s.fame[team] += 1
    if len(teams) < 2:
        return

    wins: dict[int, int] = defaultdict(int)
    upsets: list[dict] = []
    accidents = 0

    def power(i: int, opp_magic: int) -> float:
        base = 0.5 + s.mana[i] / 200
        best = s.skill[i, s.major[i]] * base * mod[s.major[i], opp_magic]
        counters = np.flatnonzero(ac.edge[:, opp_magic] > 0)   # magics with an edge over the opponent
        if len(counters):
            alt = s.skill[i, counters].max() * base * cfg.counter_power * cfg.matchup_advantage
            best = max(best, alt)
        return best

    def duel(i: int, j: int) -> int:
        nonlocal accidents
        pi, pj = power(i, s.major[j]), power(j, s.major[i])
        a, b = pi ** cfg.duel_sharpness, pj ** cfg.duel_sharpness
        p = a / (a + b) if a + b > 0 else 0.5
        winner, loser = (i, j) if rng.random() < p else (j, i)
        p_win = p if winner == i else 1 - p
        wins[winner] += 1
        s.fame[winner] += 1
        ac.duel_losses[s.major[loser], s.major[winner]] += 1
        if p_win < 0.25:
            upsets.append({"winner": s.names[winner], "loser": s.names[loser],
                           "winner_id": int(s.id[winner]), "loser_id": int(s.id[loser]),
                           "dept": DEPARTMENTS[s.major[winner]], "odds": round(p_win, 2)})
        if cfg.enable_social and abs(p - 0.5) < 0.1:
            social.add_rivalry(ac, i, j)
        if rng.random() < cfg.duel_accident_rate * risk[s.major[winner]]:
            accidents += 1
            s.stress[loser] = min(1.0, s.stress[loser] + 0.4)
            ac.stigma[s.major[winner]] += cfg.accident_stigma
            ac.event("duel_injury", student=s.names[loser], student_id=int(s.id[loser]),
                     by=s.names[winner], by_id=int(s.id[winner]), dept=DEPARTMENTS[s.major[winner]])
        return winner

    def match(m1: int, m2: int) -> tuple[int, int, int]:
        t1, t2 = teams[m1], teams[m2]
        k = min(len(t1), len(t2))
        w1 = sum(duel(t1[r], t2[r]) == t1[r] for r in range(k))
        w2 = k - w1
        if w1 == w2:  # tie → the captains duel again
            if duel(t1[0], t2[0]) == t1[0]:
                w1 += 1
            else:
                w2 += 1
        return (m1 if w1 > w2 else m2), w1, w2

    # --- group stage: round robin
    depts = sorted(teams)
    points = defaultdict(int)
    for x in range(len(depts)):
        for y in range(x + 1, len(depts)):
            _, w1, w2 = match(depts[x], depts[y])
            points[depts[x]] += w1
            points[depts[y]] += w2
    ranked = sorted(depts, key=lambda m: (points[m], rng.random()), reverse=True)

    # --- finals
    top = ranked[:4]
    if len(top) == 4:
        s1, _, _ = match(top[0], top[3])
        s2, _, _ = match(top[1], top[2])
        semis_losers = [m for m in top if m not in (s1, s2)]
        champ, f1, f2 = match(s1, s2)
        runner = s2 if champ == s1 else s1
    else:
        champ, runner = top[0], top[1]
        semis_losers, f1, f2 = top[2:], 0, 0

    ac.glory[champ] += cfg.tournament_glory
    ac.glory[runner] += cfg.tournament_glory / 2
    for m in semis_losers:
        ac.glory[m] += cfg.tournament_glory / 4
    ac.slot_bonus[champ] = cfg.slot_bonus_years
    ac.tournament_wins[champ] += 1
    if hd[champ] is not None:
        hd[champ].renown += 5

    # spectators: everyone's affinity is nudged toward the winning magic and any upsets
    s.affinity[:, champ] += cfg.tournament_shock
    for u in upsets[:3]:
        s.affinity[:, IDX[u["dept"]]] += cfg.upset_shock
    s.affinity = np.clip(s.affinity, 0, 100)

    mvp = max(wins, key=wins.get) if wins else None
    ac.event(
        "tournament", dept=DEPARTMENTS[champ], runner_up=DEPARTMENTS[runner],
        semifinalists=[DEPARTMENTS[m] for m in semis_losers],
        champions=[s.names[i] for i in teams[champ]],
        champion_ids=[int(s.id[i]) for i in teams[champ]],
        competitor_ids=[int(s.id[i]) for t in teams.values() for i in t],
        mvp=s.names[mvp] if mvp is not None else None,
        mvp_id=int(s.id[mvp]) if mvp is not None else None,
        mvp_dept=DEPARTMENTS[s.major[mvp]] if mvp is not None else None,
        mvp_wins=int(wins[mvp]) if mvp is not None else 0,
        group=[[DEPARTMENTS[m], int(points[m])] for m in ranked],
        upsets=upsets[:3], n_upsets=len(upsets), accidents=accidents,
    )

    for m, (pick, snubbed) in favored.items():
        if rng.random() < cfg.favoritism_caught:
            ac.glory[m] -= cfg.scandal_glory
            if hd[m] is not None:
                hd[m].renown *= 0.5
            ac.event("scandal", kind="favoritism", dept=DEPARTMENTS[m],
                     teacher=hd[m].name if hd[m] else None, teacher_id=hd[m].id if hd[m] else None,
                     student=s.names[pick], student_id=int(s.id[pick]),
                     snubbed=s.names[snubbed], snubbed_id=int(s.id[snubbed]))
