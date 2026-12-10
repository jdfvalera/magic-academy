"""v6.5 — families & lifespans (DESIGN §11a).

Everyone ages and dies (Gompertz mortality). Graduates join the alumni pool, where they build
careers, drift in affinity, marry, and have children. Children are tracked from birth; at
`entry_age` they may apply to the academy as legacy applicants. The chance of applying rises with
family tradition. Children who don't get in live on outside the academy (and, with
`skip_generation`, may still have children who apply).

All per-person work is vectorized over small tables; only marriages and births loop.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from . import teachers, world
from .constants import N_DEPTS
from .names import make_given, make_surname
from .people import LEFT, ORIGIN

if TYPE_CHECKING:
    from .sim import Academy


class Table:
    """A tiny struct-of-arrays with row filtering and appending."""

    def __init__(self, **cols: np.ndarray):
        self.__dict__["_cols"] = dict(cols)

    def __getattr__(self, k):
        return self.__dict__["_cols"][k]

    def __setattr__(self, k, v):
        self.__dict__["_cols"][k] = v

    def __len__(self) -> int:
        return len(next(iter(self._cols.values()))) if self._cols else 0

    def select(self, mask) -> "Table":
        return Table(**{k: v[mask] for k, v in self._cols.items()})

    def append(self, other: "Table") -> "Table":
        if len(self) == 0:
            return other
        return Table(**{k: np.concatenate([v, other._cols[k]]) for k, v in self._cols.items()})


def empty_alumni() -> Table:
    z = lambda dt=float: np.zeros(0, dtype=dt)  # noqa: E731
    return Table(pid=z(int), dept=z(int), skill=z(), aff=np.zeros((0, N_DEPTS)), grad_aff=np.zeros((0, N_DEPTS)),
                 wealth=z(), spouse=z(int), sp_mana=z(), sp_aff=np.zeros((0, N_DEPTS)), sp_wealth=z(),
                 sp_surname=np.zeros(0, dtype=object), sp_house=z(int), kids=z(int),
                 friends=np.zeros((0, 3), int))


def empty_children() -> Table:
    z = lambda dt=float: np.zeros(0, dtype=dt)  # noqa: E731
    return Table(pid=z(int), birth=z(int), mana=z(), aff=np.zeros((0, N_DEPTS)), wealth=z(),
                 fam=np.zeros((0, 2), int), legacy=z(bool), prodigy=z(bool))


# ------------------------------------------------------------------ mortality
def death_prob(cfg, ages: np.ndarray) -> np.ndarray:
    """Yearly probability of dying at each age (Gompertz hazard, median = median_lifespan)."""
    b = np.log(2) / cfg.mortality_doubling
    a = np.log(2) * b / (np.exp(b * cfg.median_lifespan) - 1)
    ages = np.maximum(ages, 0).astype(float)
    cum = lambda x: a / b * (np.exp(b * x) - 1)  # noqa: E731
    return 1 - np.exp(-(cum(ages + 1) - cum(ages)))


def lifetime_death_year(ac: "Academy", births: np.ndarray) -> np.ndarray:
    """Death years for people who leave the story alive (not followed as adults), drawn from the same
    mortality as everyone else given they're alive now. −1 if they outlive the run."""
    cfg, rng = ac.cfg, ac.rng
    births = np.asarray(births)
    b = np.log(2) / cfg.mortality_doubling
    a = np.log(2) * b / (np.exp(b * cfg.median_lifespan) - 1)
    age_now = np.maximum(ac.year - births, 0)
    hazard_so_far = a / b * (np.exp(b * age_now) - 1)
    total = hazard_so_far - np.log(rng.random(len(births)))
    age = np.log1p(b * total / a) / b
    death = births + np.maximum(np.floor(age).astype(int), age_now)
    return np.where(death <= cfg.years, death, -1)


def _notable(ac: "Academy", pid: int) -> bool:
    p = ac.people
    return bool(p.prodigy[pid] or p.fame[pid] >= 20 or p.discoveries[pid] > 0 or p.hired[pid] >= 0)


def deaths(ac: "Academy") -> None:
    cfg, rng, p, year = ac.cfg, ac.rng, ac.people, ac.year

    # alumni (including teachers who are alumni)
    A = ac.alumni_pool
    if len(A):
        die = rng.random(len(A)) < death_prob(cfg, year - p.birth[A.pid])
        for i in np.flatnonzero(die):
            pid = int(A.pid[i])
            p.set(pid, death=year)
            if not teachers.remove(ac, pid, "died") and _notable(ac, pid):
                ac.event("death", person=p.name(pid), person_id=pid, age=int(year - p.birth[pid]))
        if die.any():
            dead = set(A.pid[die].tolist())
            widowed = np.isin(A.spouse, list(dead))
            A.spouse = np.where(widowed, -1, A.spouse)   # widowed alumni may remarry
            ac.alumni_pool = A.select(~die)

    # founders and outside teachers (not alumni)
    for pid in list(ac.elders):
        if rng.random() < death_prob(cfg, np.array([year - p.birth[pid]]))[0]:
            p.set(pid, death=year)
            ac.elders.remove(pid)
            if not teachers.remove(ac, pid, "died"):
                ac.event("death", person=p.name(pid), person_id=pid, age=int(year - p.birth[pid]))

    # children and students (rare)
    C = ac.children
    if len(C):
        die = rng.random(len(C)) < death_prob(cfg, year - C.birth)
        if die.any():
            p.set(C.pid[die], death=year)
            ac.children = C.select(~die)
    s = ac.students
    if len(s):
        die = rng.random(len(s)) < death_prob(cfg, year - p.birth[s.id])
        if die.any():
            for i in np.flatnonzero(die):
                pid = int(s.id[i])
                p.set(pid, death=year, left=year, left_reason=LEFT["died"])
                ac.event("death", person=p.name(pid), person_id=pid, student=True,
                         age=int(year - p.birth[pid]))
            ac._keep(~die)


# ------------------------------------------------------------- adult lives
def adult_year(ac: "Academy") -> None:
    """Careers, and the slow drift of adult affinity with success and the spirit of the age."""
    cfg, rng, p = ac.cfg, ac.rng, ac.people
    A = ac.alumni_pool
    n = len(A)
    if n == 0:
        return
    rows = np.arange(n)
    value = world.market_value(ac) if cfg.enable_world else np.ones(N_DEPTS)
    fame = p.fame[A.pid]
    success = (A.skill / 100) * value[A.dept] * rng.lognormal(0, 0.25, n) * (1 + 0.05 * np.minimum(fame, 10))
    p.cols["career"][A.pid] += success.astype(np.float32)
    ratio = success / max(success.mean(), 1e-9)

    delta = np.zeros((n, N_DEPTS))
    delta[rows, A.dept] += cfg.adult_career_drift * (ratio - 1)
    delta[rows, A.dept] += cfg.adult_fame_drift * np.minimum(fame, 10) / 10
    delta += cfg.adult_prestige_drift * (ac.prestige - ac.prestige.mean())[None, :]
    delta -= cfg.adult_stigma_drift * ac.eff_stigma()[None, :]
    if cfg.enable_world:
        delta += cfg.adult_demand_drift * (ac.demand - 1)[None, :]
    delta -= cfg.adult_scandal_drift * np.minimum(ac.last_scandals, 2)[None, :]
    delta -= cfg.adult_inertia * (A.aff - A.grad_aff)
    A.aff = np.clip(A.aff + delta, 0, 100)
    A.wealth = np.clip(A.wealth + cfg.wealth_career_drift * (ratio - 1), 0.01, 0.99)


def marriages(ac: "Academy") -> None:
    cfg, rng, p, year = ac.cfg, ac.rng, ac.people, ac.year
    A = ac.alumni_pool
    n = len(A)
    if n == 0:
        return
    age = year - p.birth[A.pid]
    window = (age >= cfg.marry_age_min) & (age <= cfg.marry_age_max)
    want = np.flatnonzero(window & (A.spouse == -1) & (rng.random(n) < cfg.marriage_rate))
    row_of = {int(pid): i for i, pid in enumerate(A.pid)}
    married_now = 0
    for i in rng.permutation(want):
        if A.spouse[i] != -1:
            continue
        partner = -1
        if rng.random() < cfg.p_alumni_spouse:
            free = window & (A.spouse == -1)
            free[i] = False
            friends = [row_of[f] for f in A.friends[i] if f >= 0 and f in row_of and free[row_of[f]]]
            if friends and rng.random() < cfg.friend_spouse_pref:
                partner = int(rng.choice(friends))
            else:
                cand = np.flatnonzero(free)
                if len(cand):
                    w = (np.exp(-np.abs(age[cand] - age[i]) / 5) * np.exp(-3 * np.abs(A.wealth[cand] - A.wealth[i]))
                         * np.where(A.dept[cand] == A.dept[i], 1.5, 1.0))
                    partner = int(cand[rng.choice(len(cand), p=w / w.sum())])
        if partner >= 0:
            a, b = int(A.pid[i]), int(A.pid[partner])
            A.spouse[i], A.spouse[partner] = b, a
            p.set([a, b], married=year)
            p.set(a, spouse=b)
            p.set(b, spouse=a)
        else:  # an outsider from beyond the academy
            A.spouse[i] = -2
            A.sp_mana[i] = float(np.clip(rng.normal(cfg.mana_mean, cfg.mana_sd), 1, 100))
            A.sp_aff[i] = ac.draw_affinity(1)[0]
            A.sp_wealth[i] = float(rng.beta(2, 5))
            A.sp_surname[i] = make_surname(ac.name_rng)
            A.sp_house[i] = int(p.new_houses(1)[0])
            p.set(int(A.pid[i]), spouse=-2, married=year)
        married_now += 1
    ac.c_marriages += married_now


def births(ac: "Academy") -> None:
    cfg, rng, p, year = ac.cfg, ac.rng, ac.people, ac.year
    A = ac.alumni_pool
    rows: list[tuple[int, int]] = []   # (row of parent, row of partner or -1 for outsider)
    if len(A):
        age = year - p.birth[A.pid]
        row_of = {int(pid): i for i, pid in enumerate(A.pid)}
        couple = (A.spouse == -2) | ((A.spouse >= 0) & (A.pid < A.spouse))
        fertile = couple & (age <= cfg.fertile_age_max) & (A.kids < cfg.max_children)
        for i in np.flatnonzero(fertile & (rng.random(len(A)) < cfg.birth_rate)):
            j = -1
            if A.spouse[i] >= 0:
                j = row_of.get(int(A.spouse[i]), -2)
                if j == -2 or age[j] > cfg.fertile_age_max:
                    continue
            rows.append((int(i), j))

    k = len(rows)
    pend = ac.pending_births.pop(year, [])
    if k == 0 and not pend:
        return

    new = []
    if k:
        I = np.array([r[0] for r in rows])
        J = np.array([r[1] for r in rows])
        has_j = J >= 0
        Jc = np.where(has_j, J, 0)
        m1 = p.mana[A.pid[I]].astype(float)
        m2 = np.where(has_j, p.mana[A.pid[Jc]], A.sp_mana[I])
        a1 = A.aff[I]
        a2 = np.where(has_j[:, None], A.aff[Jc], A.sp_aff[I])
        w = (A.wealth[I] + np.where(has_j, A.wealth[Jc], A.sp_wealth[I])) / 2
        p1 = A.pid[I]
        p2 = np.where(has_j, A.pid[Jc], -2)
        fam = np.stack([A.dept[I], np.where(has_j, A.dept[Jc], -1)], axis=1)
        gen = np.maximum(p.generation[p1], np.where(has_j, p.generation[np.where(has_j, p2, 0)], 0)) + 1
        # surname (and family line) from one parent
        surnames, houses = [], []
        for x in range(k):
            i, j = I[x], J[x]
            a_pid = int(A.pid[i])
            options = [(p.surname[a_pid], int(p.house[a_pid])),
                       (p.surname[int(A.pid[j])], int(p.house[int(A.pid[j])])) if j >= 0
                       else (A.sp_surname[i], int(A.sp_house[i]))]
            if cfg.surname_rule == "famous":
                f1 = p.fame[a_pid]
                f2 = p.fame[int(A.pid[j])] if j >= 0 else 0.0
                pick = options[0] if f1 >= f2 else options[1]
            else:
                pick = options[int(rng.integers(2))]
            surnames.append(pick[0])
            houses.append(pick[1])
        new.append(dict(m=(m1 + m2) / 2, a=(a1 + a2) / 2, w=w, p1=p1, p2=p2, fam=fam, gen=gen,
                        surname=surnames, house=np.array(houses), legacy=np.ones(k, bool),
                        origin=ORIGIN["child"]))
        A.kids[I] += 1
        A.kids[J[has_j]] += 1
        np.add.at(p.cols["n_children"], p1, 1)
        np.add.at(p.cols["n_children"], p2[p2 >= 0], 1)
    if pend:
        new.append(dict(
            m=np.array([x["mana"] for x in pend]), a=np.array([x["aff"] for x in pend]),
            w=np.array([x["wealth"] for x in pend]), p1=np.array([x["parent"] for x in pend]),
            p2=np.full(len(pend), -2), fam=np.array([x["fam"] for x in pend]),
            gen=np.array([x["gen"] for x in pend]), surname=[x["surname"] for x in pend],
            house=np.array([x["house"] for x in pend]),
            legacy=np.zeros(len(pend), bool), origin=ORIGIN["grandchild"]))
        np.add.at(p.cols["n_children"], np.array([x["parent"] for x in pend]), 1)

    for b in new:
        _create_children(ac, **b)


def _create_children(ac: "Academy", m, a, w, p1, p2, fam, gen, surname, house, legacy, origin) -> None:
    cfg, rng, p = ac.cfg, ac.rng, ac.people
    k = len(m)
    h = cfg.mana_heritability
    fresh = rng.normal(cfg.mana_mean, cfg.mana_sd, k)
    mana = np.clip(h * m + (1 - h) * fresh + rng.normal(0, cfg.mana_child_noise, k), 1, 100)
    ha = cfg.affinity_heritability
    aff = np.clip(ha * a + (1 - ha) * ac.draw_affinity(k), 0, 100)
    prodigy = rng.random(k) < cfg.child_prodigy_rate
    if prodigy.any():
        mana[prodigy] = rng.uniform(95, 100, prodigy.sum())
        aff[prodigy] = rng.uniform(80, 95, (prodigy.sum(), N_DEPTS))
    wealth = np.clip(w + rng.normal(0, cfg.wealth_inheritance_noise, k), 0.01, 0.99)
    given = [make_given(ac.name_rng) for _ in range(k)]
    pids = ac.people.add(given, list(surname), house=house, birth=ac.year, origin=origin, parent1=p1, parent2=p2,
                         mana=mana, wealth=wealth, prodigy=prodigy, generation=gen)
    ac.children = ac.children.append(Table(
        pid=pids, birth=np.full(k, ac.year), mana=mana, aff=aff, wealth=wealth, fam=fam,
        legacy=np.asarray(legacy, bool), prodigy=prodigy))
    ac.c_births += k


def coming_of_age(ac: "Academy") -> Table:
    """Children reaching entry age decide whether to apply. Returns the legacy applicants."""
    cfg, rng = ac.cfg, ac.rng
    C = ac.children
    if len(C) == 0:
        return empty_children()
    ready = (ac.year - C.birth) >= cfg.entry_age
    if not ready.any():
        return empty_children()
    R = C.select(ready)
    ac.children = C.select(~ready)
    eligible = R.mana >= cfg.min_mana
    # family tradition: the more of your family attended, the likelier you are to apply
    p = ac.people
    attended = lambda ids: np.where(ids >= 0, p.admitted[np.maximum(ids, 0)] >= 0, False)  # noqa: E731
    par1, par2 = p.parent1[R.pid], p.parent2[R.pid]
    n_par = attended(par1).astype(int) + attended(par2).astype(int)
    n_gp = np.zeros(len(R), int)
    for par in (par1, par2):
        safe = np.maximum(par, 0)
        for col in ("parent1", "parent2"):
            gp = np.where(par >= 0, getattr(p, col)[safe], -1)
            n_gp += attended(gp)
    chance = np.minimum(cfg.child_apply_prob + cfg.tradition_parent * n_par + cfg.tradition_grandparent * n_gp,
                        cfg.max_apply_prob)
    apply = eligible & ((rng.random(len(R)) < chance) | R.prodigy)
    reject(ac, R.select(~apply))
    return R.select(apply)


def reject(ac: "Academy", R: Table) -> None:
    """Children who won't attend become leaves of the tree — or, with skip_generation,
    may still have children of their own who apply."""
    cfg, rng = ac.cfg, ac.rng
    if len(R) == 0:
        return
    death = lifetime_death_year(ac, R.birth)     # they live on outside the academy
    ac.people.set(R.pid, death=death)
    if not cfg.skip_generation:
        return
    for x in np.flatnonzero(R.legacy):
        n_kids = min(int(rng.poisson(cfg.birth_rate * (cfg.fertile_age_max - 25))), cfg.max_children)
        pid = int(R.pid[x])
        for _ in range(n_kids):
            when = ac.year + int(rng.integers(25 - cfg.entry_age, cfg.fertile_age_max - cfg.entry_age + 1))
            if 0 <= death[x] <= when:
                continue   # no children after death
            ac.pending_births.setdefault(when, []).append(dict(
                parent=pid, mana=float(R.mana[x]), aff=R.aff[x].copy(), wealth=float(R.wealth[x]),
                fam=R.fam[x].copy(), gen=int(ac.people.generation[pid]) + 1, surname=ac.people.surname[pid],
                house=int(ac.people.house[pid])))


def add_graduates(ac: "Academy", rows: np.ndarray) -> None:
    """Graduates join the alumni pool (their adult lives are simulated yearly)."""
    s = ac.students
    k = len(rows)
    if k == 0:
        return
    friends = np.full((k, 3), -1)
    if ac.cfg.enable_social and len(s) > 1:
        F = ac.F[rows]
        top = np.argsort(-F, axis=1)[:, :3]
        fw = np.take_along_axis(F, top, axis=1)
        friends[:, :top.shape[1]] = np.where(fw > 0, s.id[top], -1)
    major_skill = s.skill[rows, s.major[rows]]
    ac.alumni_pool = ac.alumni_pool.append(Table(
        pid=s.id[rows].copy(), dept=s.major[rows].copy(), skill=major_skill.copy(),
        aff=s.affinity[rows].copy(), grad_aff=s.affinity[rows].copy(), wealth=s.wealth[rows].copy(),
        spouse=np.full(k, -1), sp_mana=np.zeros(k), sp_aff=np.zeros((k, N_DEPTS)), sp_wealth=np.zeros(k),
        sp_surname=np.full(k, "", dtype=object), sp_house=np.full(k, -1), kids=np.zeros(k, int),
        friends=friends))


def year_start(ac: "Academy") -> Table:
    """Deaths → adult lives → marriages → births → coming of age. Returns legacy applicants."""
    deaths(ac)
    adult_year(ac)
    marriages(ac)
    births(ac)
    return coming_of_age(ac)
