"""The simulation engine: one academy, run year by year (DESIGN.md).

Layers (each can be switched off in the config to compare):
    v0   core       admissions, prodigies, major choice, learning, electives, affinity,
                    switching, exams, graduation, prestige
    v1   social     social.py      friendships, rivalries, friend influence
    v2   teachers   teachers.py    teaching ability, charisma, mentors, heads, hiring, lineages
    v3   wealth     (here)         tutoring, materials, scholarships, family pressure, dropout
    v4   tournament tournament.py  the yearly Interdepartmental Tournament
    v5   world      world.py       job demand, world events, alumni careers
    v6   incidents  incidents.py   discoveries, accidents, scandals
    v6.5 families   families.py    lifespans, adult lives, marriage, children, legacy admissions

Yearly order: world → families (deaths, adult lives, marriages, births, coming of age) →
admissions → 2 terms → exams → tournament → graduation & careers → teachers (retire/hire) →
prestige → record → students leave / advance.
Each term: mentors → electives → social → learning → discoveries & accidents → affinity →
stress & dropout → switching → snapshot.

Everyone is a person in `self.people` (people.py); student ids and teacher ids are person ids.
"""

from __future__ import annotations

import numpy as np

from . import families, incidents, social, teachers, tournament, world
from .config import Config
from .constants import COUSINS, DEPARTMENTS, IDX, N_DEPTS
from .names import make_given, make_surname
from .people import LEFT, ORIGIN, People
from .state import Students

_COUSIN_PAIRS = [(IDX[a], IDX[b]) for a, b in COUSINS]
SNAP_COLS = ["id", "major", "year", "skill", "stress", "mentor", "elective",
             "friend1", "friend2", "friend3", "rival", "discoveries", "major_credits", "elective_credits"]


class Academy:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        # separate streams so naming never changes the dynamics
        self.name_rng = np.random.default_rng([cfg.seed, 7])
        self.spell_rng = np.random.default_rng([cfg.seed, 11])

        self.people = People()
        self.students = Students.new(0)
        self.F = np.zeros((0, 0))     # friendship weights
        self.R = np.zeros((0, 0))     # rivalry weights
        self.year = 0
        self.term = 0

        self.prestige = np.zeros(N_DEPTS)
        self.glory = np.zeros(N_DEPTS)               # this year's achievements → prestige
        # stigma: preset starting values, or (emergent) none at all — then only behavior creates it
        self.stigma_base = (np.zeros(N_DEPTS) if cfg.stigma_mode == "emergent"
                            else np.array([cfg.stigma[d] for d in DEPARTMENTS], dtype=float))
        self.stigma = self.stigma_base.copy()
        self.feared = self.stigma >= cfg.stigma_feared
        self.familiarity = np.zeros(N_DEPTS)           # share of outsiders who know each magic
        self.stigma_temp = np.zeros(N_DEPTS)         # from active world events
        self.cost = np.array([cfg.material_cost[d] for d in DEPARTMENTS], dtype=float)
        self.demand = np.ones(N_DEPTS)
        self.event_demand = np.ones(N_DEPTS)
        self.spill = np.zeros(N_DEPTS)               # demand boost from discoveries
        self.world_events: list[dict] = []
        self.market: list[np.ndarray] = []           # graduates per year per magic
        self.last_market_value = np.ones(N_DEPTS)
        self.slot_bonus = np.zeros(N_DEPTS, int)
        self.tournament_wins = np.zeros(N_DEPTS, int)
        self.discovered = np.zeros(N_DEPTS)
        self.discovered_pair = np.zeros((N_DEPTS, N_DEPTS))
        self.witness = np.zeros(N_DEPTS)
        self.last_scandals = np.zeros(N_DEPTS)
        self.H = np.zeros((0, N_DEPTS))                  # this term's hours per student × magic
        self.E = np.zeros((0, N_DEPTS), bool)            # this term's electives
        # duel matchups: inherent edges, changed over time by counter-spells (§9)
        self.base_edge = tournament.base_edges()
        self.edge = self.base_edge.copy()
        self.duel_losses = np.zeros((N_DEPTS, N_DEPTS))   # recent duels lost, [loser magic, winner magic]
        self.last_legacy_share = 0.0

        # families (v6.5)
        self.alumni_pool = families.empty_alumni()
        self.children = families.empty_children()
        self.pending_births: dict[int, list[dict]] = {}
        self.elders: list[int] = []                  # founders & outside teachers (not alumni)
        self.founding_houses: set[int] = set()      # family lines of the first four classes

        self.teachers = []
        self.all_teachers = {}
        self.head_id = [-1] * N_DEPTS

        self.dept_state = ["healthy"] * N_DEPTS
        self.events: list[dict] = []
        self.yearly: list[dict] = []
        self.annual: list[dict] = []
        self.alumni: list[dict] = []
        self.snapshots: list[dict] = []
        self._reset_year_counters()
        teachers.init_founders(self)

    @property
    def next_id(self) -> int:
        return self.people.n

    # ------------------------------------------------------------------ utils
    def _reset_year_counters(self) -> None:
        z = lambda: np.zeros(N_DEPTS, int)  # noqa: E731
        self.c_intake, self.c_switch_in, self.c_switch_out = z(), z(), z()
        self.c_electives, self.c_graduates, self.c_masters = z(), z(), z()
        self.c_expelled, self.c_failed, self.c_dropouts = z(), z(), z()
        self.c_discoveries, self.c_accidents, self.c_scandals = z(), z(), z()
        self.c_legacy = z()
        self.c_marriages = self.c_births = self.c_legacy_applicants = 0
        self.glory = np.zeros(N_DEPTS)

    def event(self, type_: str, **data) -> None:
        if type_ == "scandal" and data.get("dept") in IDX:
            self.c_scandals[IDX[data["dept"]]] += 1
            if self.cfg.stigma_mode == "emergent":   # practitioners' misdeeds stain their magic
                self.stigma[IDX[data["dept"]]] += self.cfg.scandal_stigma
        self.events.append({"year": self.year, "term": self.term, "type": type_, **data})

    def shift_stigma(self, delta: np.ndarray) -> None:
        """A lasting change: moves both current stigma and the baseline it drifts back toward."""
        self.stigma = np.clip(self.stigma + delta, 0.0, 1.5)
        self.stigma_base = np.clip(self.stigma_base + delta, 0.0, 1.5)

    def eff_stigma(self) -> np.ndarray:
        return np.clip(self.stigma + self.stigma_temp, 0.0, 1.5)

    def _keep(self, mask: np.ndarray) -> None:
        idx = np.flatnonzero(mask)
        self.students = self.students.select(mask)
        self.F = self.F[np.ix_(idx, idx)]
        self.R = self.R[np.ix_(idx, idx)]

    def _add(self, new: Students) -> None:
        n0, k = len(self.students), len(new)
        self.students = Students.concat(self.students, new)
        for name in ("F", "R"):
            m = np.zeros((n0 + k, n0 + k))
            m[:n0, :n0] = getattr(self, name)
            setattr(self, name, m)

    def _centered_prestige(self) -> np.ndarray:
        return self.prestige - self.prestige.mean()

    # ------------------------------------------------------------- admissions
    def draw_affinity(self, n: int) -> np.ndarray:
        """Fresh innate affinities: a base level, 1–2 favorite magics, spill to cousins."""
        cfg, rng = self.cfg, self.rng
        base = rng.normal(cfg.affinity_base_mean, cfg.affinity_base_sd, (n, N_DEPTS))
        boost = np.zeros((n, N_DEPTS))
        fav = rng.integers(0, N_DEPTS, n)
        boost[np.arange(n), fav] += np.maximum(rng.normal(cfg.favorite_boost_mean, cfg.favorite_boost_sd, n), 0)
        has_second = rng.random(n) < cfg.second_favorite_prob
        fav2 = (fav + rng.integers(1, N_DEPTS, n)) % N_DEPTS
        boost[np.flatnonzero(has_second), fav2[has_second]] += np.maximum(
            rng.normal(cfg.favorite_boost_mean * 0.8, cfg.favorite_boost_sd, has_second.sum()), 0)
        spill = np.zeros_like(boost)
        for a, b in _COUSIN_PAIRS:
            spill[:, a] += cfg.cousin_spill * boost[:, b]
            spill[:, b] += cfg.cousin_spill * boost[:, a]
        return np.clip(base + boost + spill, 0, 100)

    def _outsiders(self, n: int) -> dict[str, np.ndarray]:
        """n outside applicants who meet the mana bar."""
        cfg, rng = self.cfg, self.rng
        mana = np.empty(0)
        while len(mana) < n:
            draw = np.clip(rng.normal(cfg.mana_mean, cfg.mana_sd, n * 3), 1, 100)
            mana = np.concatenate([mana, draw[draw >= cfg.min_mana]])
        mana = mana[:n]
        affinity = self.draw_affinity(n)
        # prodigies are always admitted, so scale the per-applicant rate to keep prodigy_rate of admits
        # (and only outsiders' share of seats, when legacy students take some)
        outsider_seats = cfg.students_per_year * (1 - self.last_legacy_share)
        rate = cfg.prodigy_rate * min(1.0, outsider_seats / max(n, 1))
        prodigy = rng.random(n) < rate
        k = int(prodigy.sum())
        if k:
            mana[prodigy] = rng.uniform(95, 100, k)
            affinity[prodigy] = rng.uniform(80, 95, (k, N_DEPTS))
        return dict(pid=np.full(n, -1), mana=mana, aff=affinity, prodigy=prodigy,
                    wealth=rng.beta(2, 5, n), fam=np.full((n, 2), -1), legacy=np.zeros(n, bool))

    def _choose(self, score: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Pick the best-scoring department; near-ties are settled by a softmax."""
        cfg = self.cfg
        top = score.max(axis=1, keepdims=True)
        tied = score >= top - np.abs(top) * cfg.near_tie_band
        logits = np.where(tied, (score - top) / max(cfg.tie_temperature, 1e-9), -np.inf)
        p = np.exp(logits)
        p /= p.sum(axis=1, keepdims=True)
        u = self.rng.random((len(score), 1))
        choice = np.minimum((p.cumsum(axis=1) < u).sum(axis=1), N_DEPTS - 1)
        return choice, tied.sum(axis=1)

    def admit(self, legacy: families.Table | None = None) -> None:
        cfg, rng = self.cfg, self.rng
        n = cfg.students_per_year

        if cfg.enable_families:
            # legacy applicants compete with outsiders on an entrance score
            out = self._outsiders(cfg.outsider_applicants)
            pool = out
            if legacy is not None and len(legacy):
                self.c_legacy_applicants = len(legacy)
                pool = {k: np.concatenate([out[k], getattr(legacy, k)]) for k in out}
            entrance = (cfg.entrance_mana_weight * pool["mana"] + cfg.legacy_bonus * pool["legacy"]
                        + rng.normal(0, cfg.entrance_noise, len(pool["mana"])) + 1000 * pool["prodigy"])
            order = np.argsort(-entrance)
            take, rejected = order[:n], order[n:]
            if legacy is not None and len(legacy):   # every turned-down family applicant (children and
                n_out = len(out["mana"])              # grandchildren of alumni) lives on outside the academy
                families.reject(self, legacy.select(rejected[rejected >= n_out] - n_out))
            app = {k: v[take] for k, v in pool.items()}
        else:
            app = self._outsiders(n)
        mana, affinity, prodigy, wealth = app["mana"], app["aff"], app["prodigy"], app["wealth"]
        n = len(mana)

        studious, sociable = rng.beta(2, 2, n), rng.beta(2, 2, n)
        scholarship = np.zeros(n, bool)
        if cfg.enable_wealth and cfg.n_scholarships > 0:
            poor = np.flatnonzero(wealth <= cfg.scholarship_max_wealth)
            scholarship[poor[np.argsort(-mana[poor])][:cfg.n_scholarships]] = True

        # how each newcomer weighs the departments
        cp = self._centered_prestige()
        score = affinity + cfg.w_prestige * cp - cfg.w_stigma * self.eff_stigma()
        if cfg.enable_teachers:
            score += cfg.w_recruit * (teachers.inspiration(self) - 0.5)
        if cfg.enable_world:
            score += cfg.w_demand * (self.demand - 1)
        if cfg.enable_wealth:
            pay = (1 - wealth) * ~scholarship
            score -= cfg.w_cost * self.cost[None, :] * pay[:, None]
            score += cfg.w_family_prestige * wealth[:, None] * cp[None, :]
            if cfg.enable_world:
                score += cfg.w_family_demand * (1 - wealth)[:, None] * (self.demand - 1)[None, :]
        if cfg.enable_families:
            for c in range(2):   # family pressure toward each alumni parent's magic
                has = app["fam"][:, c] >= 0
                score[np.flatnonzero(has), app["fam"][has, c]] += cfg.w_family_magic
        else:
            recent = [a["dept_idx"] for a in self.alumni[-20 * n:]]
            if recent:
                has_rel = rng.random(n) < cfg.relative_prob
                rel = np.asarray(recent)[rng.integers(0, len(recent), n)]
                score[np.flatnonzero(has_rel), rel[has_rel]] += cfg.w_relative
        major, n_tied = self._choose(score)

        # register outsiders; update legacy children's records
        pid = app["pid"].copy()
        is_out = pid < 0
        k_out = int(is_out.sum())
        if k_out:
            given = [make_given(self.name_rng) for _ in range(k_out)]
            sur = [make_surname(self.name_rng) for _ in range(k_out)]
            pid[is_out] = self.people.add(given, sur, birth=self.year - cfg.entry_age,
                                          origin=ORIGIN["outsider"])
        if self.year <= 4:
            self.founding_houses.update(int(h) for h in self.people.house[pid])
        p = self.people
        p.set(pid, mana=mana, wealth=wealth, prodigy=prodigy, admitted=self.year,
              first_major=major, major=major, legacy=app["legacy"])
        if cfg.enable_families:
            for col in ("parent1", "parent2"):
                par = p.cols[col][pid]
                np.add.at(p.cols["n_children_admitted"], par[par >= 0], 1)
            self.c_legacy += np.bincount(major[app["legacy"]], minlength=N_DEPTS)

        new = Students.new(n)
        new.id = pid
        new.major, new.first_major = major, major.copy()
        new.mana, new.studious, new.sociable, new.wealth = mana, studious, sociable, wealth
        new.prodigy, new.scholarship = prodigy, scholarship
        new.baseline, new.affinity = affinity.copy(), affinity.copy()
        new.admitted = np.full(n, self.year)
        new.names = p.names(pid)
        self._add(new)
        self.c_intake += np.bincount(major, minlength=N_DEPTS)

        for i in np.flatnonzero(prodigy):
            self.event("prodigy_arrives", student=new.names[i], student_id=int(pid[i]),
                       dept=DEPARTMENTS[major[i]], n_tied=int(n_tied[i]), mana=round(float(mana[i]), 1),
                       wealth=round(float(wealth[i]), 2), legacy=bool(app["legacy"][i]))

    # --------------------------------------------------------------- the term
    def _hours(self) -> np.ndarray:
        """This term's subjects: `major_courses_per_term` in the major, plus up to
        `max_electives_per_term` electives (while under the degree's elective cap). Weekly time is
        split evenly between subjects. Returns hours (N, 8); also sets self.E (electives taken)."""
        cfg, s, rng = self.cfg, self.students, self.rng
        n = len(s)
        rows = np.arange(n)
        room = np.maximum(cfg.max_elective_credits - s.elective_credits, 0)
        want = rng.random(n) < s.studious                       # studious students take electives more often
        k = np.where(want, np.minimum(cfg.max_electives_per_term, room), 0)
        score = s.affinity.copy()
        if cfg.enable_social:
            score += cfg.elective_friend_pull * s.sociable[:, None] * social.friend_share(self)
        if cfg.enable_teachers:
            score += cfg.w_recruit * (teachers.inspiration(self) - 0.5)[None, :]
        if cfg.enable_wealth:
            score -= cfg.w_cost * self.cost[None, :] * ((1 - s.wealth) * ~s.scholarship)[:, None]
        score[rows, s.major] = -np.inf
        # pick electives by weighted chance (Gumbel top-k): favorites are likely, but students explore
        if cfg.elective_temperature > 0:
            score = score / cfg.elective_temperature + rng.gumbel(size=score.shape)
        order = np.argsort(-score, axis=1)
        E = np.zeros((n, N_DEPTS), bool)
        for j in range(int(k.max()) if n else 0):
            pick = k > j
            E[np.flatnonzero(pick), order[pick, j]] = True
        s.elective = np.where(k > 0, order[:, 0], -1)          # the (first) elective, for display
        courses = cfg.major_courses_per_term + E.sum(axis=1)
        H = E / courses[:, None]
        H[rows, s.major] = cfg.major_courses_per_term / courses
        self.E = E
        self.c_electives = E.sum(axis=0)
        return H

    def _learn(self, H: np.ndarray) -> None:
        cfg, s = self.cfg, self.students
        q = teachers.quality(self, H)
        rate = cfg.base_learning_rate * (0.5 + s.studious)
        rate = rate * (1 - cfg.stress_learning_penalty * s.stress)
        costf = np.ones_like(H)
        if cfg.enable_wealth:
            over = np.clip((s.wealth - cfg.tutoring_threshold) / (1 - cfg.tutoring_threshold), 0, 1)
            rate = rate * (1 + cfg.tutoring_bonus * over)
            pay = (1 - s.wealth) * ~s.scholarship
            costf = 1 - cfg.cost_learning_penalty * self.cost[None, :] * pay[:, None]
        if cfg.enable_teachers:
            rate = rate * (1 + cfg.mentor_bonus * teachers.mentor_ability(self))
        if cfg.enable_social:
            rate = rate * (1 + cfg.rival_bonus * social.n_rivals(self))
        r = np.clip(rate[:, None] * q[None, :] * H * costf, 0, 0.99)
        gap = np.maximum(s.mana[:, None] - s.skill, 0.0)
        # closed form of `ticks_per_term` weekly steps of skill += r × (mana − skill)
        s.skill = s.skill + gap * (1 - (1 - r) ** cfg.ticks_per_term)

    def _earn_credits(self) -> None:
        """Each term passed: the major subjects and electives taken count toward the degree."""
        s, E = self.students, self.E
        s.major_credits += self.cfg.major_courses_per_term
        s.credits_year += self.cfg.major_courses_per_term
        s.elective_credits += E.sum(axis=1)
        s.elective_by += E

    def _update_affinity(self, H: np.ndarray) -> None:
        cfg, s = self.cfg, self.students
        n = len(s)
        rows = np.arange(n)
        z = np.zeros((n, N_DEPTS))
        is_major = np.zeros((n, N_DEPTS), bool)
        is_major[rows, s.major] = True
        studied = H > 0
        # success: performance vs peers in the same year, same magic, same role
        for y in np.unique(s.year):
            in_year = s.year == y
            for role in (True, False):
                grp = studied & in_year[:, None] & (is_major == role)
                for m in range(N_DEPTS):
                    idx = np.flatnonzero(grp[:, m])
                    if len(idx) < 3:
                        continue
                    vals = s.skill[idx, m]
                    sd = vals.std()
                    if sd > 1e-9:
                        z[idx, m] = (vals - vals.mean()) / sd

        delta = (cfg.eta_success * z
                 + cfg.eta_prestige * self._centered_prestige()[None, :]
                 - cfg.eta_stigma * self.eff_stigma()[None, :]
                 - cfg.eta_inertia * (s.affinity - s.baseline))
        if cfg.enable_social:
            fs = social.friend_share(self)
            has = (self.F > 0).any(axis=1)
            delta += cfg.eta_friends * s.sociable[:, None] * (fs - 1 / N_DEPTS) * has[:, None]
        if cfg.enable_teachers:
            delta += cfg.eta_teacher * (teachers.inspiration(self) - 0.5)[None, :] * studied
            delta += cfg.eta_mentor * is_major * (s.mentor >= 0)[:, None]
        if cfg.enable_incidents:
            delta += cfg.witness_shock * np.minimum(self.witness, 3)[None, :]
        s.affinity = np.clip(s.affinity + delta, 0, 100)
        self.witness[:] = 0

    def _stress_and_dropout(self) -> None:
        cfg, s, rng = self.cfg, self.students, self.rng
        s.stress = s.stress * (1 - cfg.stress_decay)
        if cfg.enable_social:
            s.stress += cfg.rival_stress * social.n_rivals(self)
        if cfg.enable_wealth:
            s.stress += cfg.money_stress * self.cost[s.major] * (1 - s.wealth) * ~s.scholarship
        s.stress = np.clip(s.stress, 0, 1)
        if not cfg.enable_wealth:
            return
        p = cfg.dropout_rate * s.stress ** 2 * (1 - s.wealth) * np.where(s.scholarship, 0.3, 1.0)
        drop = rng.random(len(s)) < p
        if not drop.any():
            return
        for i in np.flatnonzero(drop):
            m = int(s.major[i])
            self.c_dropouts[m] += 1
            self._record_exit(i, "dropout")
            self.event("dropout", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[m],
                       wealth=round(float(s.wealth[i]), 2), stress=round(float(s.stress[i]), 2),
                       prodigy=bool(s.prodigy[i]), year_level=int(s.year[i]))
        self._keep(~drop)

    def _record_exit(self, i: int, reason: str) -> None:
        s = self.students
        pid = int(s.id[i])
        self.people.set(pid, left=self.year, left_reason=LEFT[reason], major=int(s.major[i]),
                        skill=float(s.skill[i, s.major[i]]), fame=float(s.fame[i]),
                        discoveries=int(s.discoveries[i]))
        if self.cfg.enable_families and reason in ("expelled", "dropout", "unfinished"):
            # not followed as adults, but they still live out a lifespan
            self.people.set(pid, death=int(families.lifetime_death_year(self, np.array([self.people.birth[pid]]))[0]))

    def _check_switching(self) -> None:
        cfg, s = self.cfg, self.students
        n = len(s)
        rows = np.arange(n)
        aff = s.affinity.copy()
        own = aff[rows, s.major]
        aff[rows, s.major] = -np.inf
        best = aff.argmax(axis=1)
        lead = aff[rows, best] - own
        eligible = (s.year >= cfg.switch_min_year) & (s.year <= cfg.switch_max_year)
        pulling = eligible & (lead >= cfg.switch_margin)
        same = pulling & (best == s.lead_target)
        s.lead_terms = np.where(same, s.lead_terms + 1, np.where(pulling, 1, 0))
        s.lead_target = np.where(pulling, best, -1)

        switch = pulling & (s.lead_terms > cfg.switch_terms_required)
        for i in np.flatnonzero(switch):
            old, new = int(s.major[i]), int(best[i])
            self.c_switch_out[old] += 1
            self.c_switch_in[new] += 1
            self.event("switch", student=s.names[i], student_id=int(s.id[i]),
                       from_dept=DEPARTMENTS[old], dept=DEPARTMENTS[new],
                       prodigy=bool(s.prodigy[i]), year_level=int(s.year[i]))
            s.major[i] = new
            moved = int(s.elective_by[i, new])          # electives in the new magic now count as major subjects
            s.major_credits[i] = moved
            s.elective_by[i, new] = 0
            s.elective_credits[i] -= moved
            s.credits_year[i] = 0
            s.mentor[i] = -1
            s.lead_terms[i] = 0
            s.lead_target[i] = -1

    def run_term(self) -> None:
        cfg = self.cfg
        if len(self.students) == 0:
            return
        teachers.assign_mentors(self)
        H = self._hours()
        self.H = H
        if cfg.enable_social:
            social.update(self, H)
        self._learn(H)
        self._earn_credits()
        if cfg.enable_incidents:
            incidents.discoveries(self)
            incidents.accidents(self, H)
        self._update_affinity(H)
        self._stress_and_dropout()
        self._check_switching()
        if cfg.save_snapshots:
            self._snapshot()

    # ---------------------------------------------------------- end of year
    def end_of_year(self) -> None:
        cfg, rng = self.cfg, self.rng
        s = self.students
        n = len(s)
        if n == 0:
            self._record_year(np.zeros(0))
            return
        rows = np.arange(n)

        # exams (graded on a curve within each year level)
        km = s.skill[rows, s.major]
        exam = km + rng.normal(0, cfg.exam_noise_sd, n)
        failed = np.zeros(n, bool)
        for y in np.unique(s.year):
            idx = np.flatnonzero(s.year == y)
            k = int(np.floor(len(idx) * cfg.exam_fail_frac))
            if k:
                failed[idx[np.argsort(exam[idx])[:k]]] = True
        failed &= ~s.prodigy
        expel_extra = np.zeros(n, bool)
        if cfg.enable_incidents:
            failed, expel_extra = incidents.exam_cheats(self, failed)
        s.stress = np.clip(s.stress + cfg.exam_fail_stress * failed, 0, 1)
        s.fails = s.fails + failed
        expelled = (failed & (s.fails >= cfg.max_fails)) | expel_extra
        self.c_failed += np.bincount(s.major[failed], minlength=N_DEPTS)

        if cfg.enable_tournament:
            tournament.run(self)

        if cfg.enable_incidents:
            expelled |= incidents.forbidden_magic(self)
        for i in np.flatnonzero(expelled):
            self._record_exit(i, "expelled")
            if not expel_extra[i]:
                self.event("expelled", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[s.major[i]])
        self.c_expelled += np.bincount(s.major[expelled], minlength=N_DEPTS)

        # a failed year's major subjects don't count; they must be taken again
        s.major_credits = np.maximum(s.major_credits - np.where(failed, s.credits_year, 0), 0)
        s.credits_year[:] = 0

        # graduation: enough major subjects passed
        graduating = ~failed & ~expelled & (s.major_credits >= cfg.major_credits_to_graduate)
        enrolled = self.year - s.admitted + 1                # calendar years at the academy, failures included
        unfinished = ~graduating & ~expelled & (enrolled >= cfg.max_years)
        for i in np.flatnonzero(unfinished):
            self._record_exit(i, "unfinished")
            self.event("unfinished", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[s.major[i]],
                       credits=int(s.major_credits[i]), years=int(enrolled[i]))
        masters = graduating & (km >= cfg.master_threshold)
        self.c_graduates += np.bincount(s.major[graduating], minlength=N_DEPTS)
        self.c_masters += np.bincount(s.major[masters], minlength=N_DEPTS)
        grads: list[dict] = []
        for i in np.flatnonzero(graduating):
            g = {
                "id": int(s.id[i]), "name": s.names[i], "graduated": self.year,
                "admitted": int(s.admitted[i]), "dept": DEPARTMENTS[s.major[i]], "dept_idx": int(s.major[i]),
                "first_major": DEPARTMENTS[s.first_major[i]], "prodigy": bool(s.prodigy[i]),
                "master": bool(masters[i]), "mana": round(float(s.mana[i]), 1),
                "studious": round(float(s.studious[i]), 3), "sociable": round(float(s.sociable[i]), 3),
                "wealth": round(float(s.wealth[i]), 3), "scholarship": bool(s.scholarship[i]),
                "skill": round(float(km[i]), 1), "fame": float(s.fame[i]),
                "discoveries": int(s.discoveries[i]), "mentor": int(s.mentor[i]),
                "legacy": bool(self.people.legacy[s.id[i]]),
                "years_enrolled": int(self.year - s.admitted[i] + 1),
                "electives_taken": int(s.elective_credits[i]),
                "career": None, "became_teacher": False,
            }
            grads.append(g)
            self._record_exit(i, "graduated")
            if masters[i]:
                self.people.set(g["id"], master=True)
                teachers.credit(self, i, 2.0)
                self.event("graduate_master", student=g["name"], student_id=g["id"], dept=g["dept"],
                           skill=g["skill"], prodigy=g["prodigy"], switched=g["dept"] != g["first_major"],
                           wealth=g["wealth"])
            elif s.prodigy[i]:
                self.event("graduate_prodigy", student=g["name"], student_id=g["id"], dept=g["dept"],
                           skill=g["skill"])

        world.careers(self, grads)
        if cfg.enable_families:
            families.add_graduates(self, np.flatnonzero(graduating))
        majors_now = np.bincount(s.major, minlength=N_DEPTS)
        by_dept = [[g for g in grads if g["dept_idx"] == m] for m in range(N_DEPTS)]
        teachers.end_of_year(self, by_dept, majors_now)
        self.alumni.extend(grads)

        # reputation
        self.prestige = (cfg.prestige_memory * self.prestige
                         + (1 - cfg.prestige_memory) * (self.glory + cfg.prestige_per_master * self.c_masters))
        self.prestige = np.maximum(self.prestige, -50.0)
        self._familiarity_and_stigma()
        if cfg.enable_world:   # usefulness breeds acceptance: magics the world needs become accepted
            self.shift_stigma(-cfg.demand_acceptance * np.maximum(self.event_demand - 1, 0))
        self.stigma = np.clip(self.stigma + cfg.stigma_reversion * (self.stigma_base - self.stigma), 0, 1.5)
        self._stigma_milestones()
        if cfg.enable_tournament:
            tournament.forget_counters(self)
        self.slot_bonus = np.maximum(self.slot_bonus - 1, 0)
        if cfg.enable_incidents:  # spell pools slowly regrow, so long runs keep discovering
            self.discovered *= 1 - cfg.spell_regen
            self.discovered_pair *= 1 - cfg.spell_regen
        self.last_scandals = self.c_scandals.astype(float)

        self._record_year(km)

        s.year = np.where(failed, s.year, s.year + 1)
        self._keep(~(expelled | graduating | unfinished))

    def _familiarity_and_stigma(self) -> None:
        """How well outsiders know each magic (a friend in it, or taking it as an elective); in
        emergent mode this, and who practices it, is where stigma comes from (DESIGN §7a)."""
        cfg, s = self.cfg, self.students
        n = len(s)
        if n == 0:
            return
        onehot = np.zeros((n, N_DEPTS), bool)
        onehot[np.arange(n), s.major] = True
        knows = (self.H > 0) if self.H.shape == (n, N_DEPTS) else np.zeros((n, N_DEPTS), bool)
        if cfg.enable_social and n > 1:
            knows |= ((self.F > 0).astype(float) @ onehot.astype(float)) > 0
        outsiders = ~onehot
        self.familiarity = (knows & outsiders).sum(axis=0) / np.maximum(outsiders.sum(axis=0), 1)
        if cfg.stigma_mode != "emergent":
            return
        # strangeness: magics few outsiders know become suspect; familiar ones lose stigma (contact)
        self.stigma += cfg.strangeness * (self.familiarity.mean() - self.familiarity)
        # class prejudice: a magic practiced mostly by the poor is looked down on
        if cfg.enable_wealth:
            w_all = s.wealth.mean()
            w_m = np.array([s.wealth[s.major == m].mean() if (s.major == m).any() else w_all
                            for m in range(N_DEPTS)])
            self.stigma += cfg.class_prejudice * (w_all - w_m)
        self.stigma = np.clip(self.stigma, 0, 1.5)

    def _stigma_milestones(self) -> None:
        cfg = self.cfg
        stig = self.eff_stigma()
        for m in range(N_DEPTS):
            if not self.feared[m] and stig[m] >= cfg.stigma_feared:
                self.feared[m] = True
                self.event("stigma_feared", dept=DEPARTMENTS[m], stigma=round(float(stig[m]), 2))
            elif self.feared[m] and stig[m] < cfg.stigma_accepted:
                self.feared[m] = False
                self.event("stigma_fades", dept=DEPARTMENTS[m], stigma=round(float(stig[m]), 2))

    def _record_year(self, km: np.ndarray) -> None:
        cfg, s = self.cfg, self.students
        majors = np.bincount(s.major, minlength=N_DEPTS) if len(s) else np.zeros(N_DEPTS, int)
        total = max(majors.sum(), 1)
        fac = teachers.faculty_counts(self)
        groups = teachers.by_dept(self)
        stig = self.eff_stigma()
        within = np.full(N_DEPTS, np.nan)
        if cfg.enable_social and len(s):
            for m in range(N_DEPTS):
                rows = s.major == m
                tot = self.F[rows].sum()
                if tot > 0:
                    within[m] = self.F[rows][:, rows].sum() / tot
        for m, name in enumerate(DEPARTMENTS):
            in_m = s.major == m
            share = majors[m] / total
            self.yearly.append({
                "year": self.year, "dept": name, "majors": int(majors[m]), "share": share,
                "intake": int(self.c_intake[m]), "legacy_intake": int(self.c_legacy[m]),
                "electives": int(self.c_electives[m]),
                "switch_in": int(self.c_switch_in[m]), "switch_out": int(self.c_switch_out[m]),
                "graduates": int(self.c_graduates[m]), "masters": int(self.c_masters[m]),
                "failed": int(self.c_failed[m]), "expelled": int(self.c_expelled[m]),
                "dropouts": int(self.c_dropouts[m]),
                "faculty": int(fac[m]),
                "teaching_ability": round(float(np.mean([t.ability for t in groups[m]])), 3) if groups[m] else 0.0,
                "prestige": round(float(self.prestige[m]), 3), "stigma": round(float(stig[m]), 3),
                "familiarity": round(float(self.familiarity[m]), 3),
                "duel_edges": int((self.edge[m] > 0).sum()), "duel_weaknesses": int((self.edge[m] < 0).sum()),
                "demand": round(float(self.demand[m]), 3),
                "market_value": round(float(self.last_market_value[m]), 3),
                "discoveries": int(self.c_discoveries[m]), "accidents": int(self.c_accidents[m]),
                "tournament_titles": int(self.tournament_wins[m]),
                "mean_skill": round(float(km[in_m].mean()), 2) if in_m.any() and len(km) == len(s) else 0.0,
                "prodigies": int((s.prodigy & in_m).sum()),
                "friends_within_dept": round(float(within[m]), 3) if not np.isnan(within[m]) else None,
            })
            self._update_state(m, int(majors[m]), share, int(fac[m]))
        self._record_annual()

    def _record_annual(self) -> None:
        """Academy-wide yearly numbers (families, population)."""
        p = self.people
        intake = int(self.c_intake.sum())
        row = {"year": self.year, "intake": intake, "legacy_intake": int(self.c_legacy.sum()),
               "legacy_share": round(self.c_legacy.sum() / max(intake, 1), 3),
               "legacy_applicants": int(self.c_legacy_applicants),
               "alumni_alive": len(self.alumni_pool), "children": len(self.children),
               "marriages": int(self.c_marriages), "births": int(self.c_births),
               "people_total": p.n}
        self.last_legacy_share = row["legacy_share"]
        if self.founding_houses and len(self.students):
            houses = {int(h) for h in p.house[self.students.id]}
            row["founding_houses_at_academy"] = len(houses & self.founding_houses)
        self.annual.append(row)

    def _update_state(self, m: int, majors: int, share: float, faculty: int) -> None:
        cfg = self.cfg
        if self.year <= 4:  # still filling the first four cohorts
            return
        if majors == 0:
            new = "extinct"
        elif share >= cfg.dominant_share:
            new = "dominant"
        elif share < cfg.struggling_share:
            new = "struggling"
        else:
            new = "healthy"
        old = self.dept_state[m]
        if old == "extinct" and new == "struggling":
            return   # a stray student or two is not a revival; it must climb back to health
        if new == old:
            return
        if old == "extinct":
            self.event("revival", dept=DEPARTMENTS[m], majors=majors)
        if new in ("dominant", "struggling", "extinct") or old == "dominant":
            self.event(f"dept_{new}", dept=DEPARTMENTS[m], share=round(share, 3), majors=majors,
                       previous=old, faculty=faculty)
        self.dept_state[m] = new

    # -------------------------------------------------------------- viewer
    def _snapshot(self) -> None:
        """Compact per-term state for the viewer: int32 rows (see SNAP_COLS)."""
        s = self.students
        n = len(s)
        rows = np.arange(n)
        S = np.full((n, len(SNAP_COLS)), -1, dtype=np.int32)
        S[:, 0], S[:, 1], S[:, 2] = s.id, s.major, s.year
        S[:, 3] = np.round(s.skill[rows, s.major])
        S[:, 4] = np.round(s.stress * 100)
        S[:, 5], S[:, 6] = s.mentor, s.elective
        if n > 1 and self.cfg.enable_social:
            k = min(3, n - 1)
            top = np.argpartition(-self.F, k, axis=1)[:, :k]
            fw = np.take_along_axis(self.F, top, axis=1)
            S[:, 7:7 + k] = np.where(fw > 0, s.id[top], -1)
            ri = self.R.argmax(axis=1)
            S[:, 10] = np.where(self.R[rows, ri] > 0, s.id[ri], -1)
        S[:, 11] = s.discoveries
        S[:, 12], S[:, 13] = s.major_credits, s.elective_credits
        # magic stats per student: skill in each of the 8 magics, then affinity for each (0–100 bytes)
        M = np.empty((n, 2 * N_DEPTS), dtype=np.uint8)
        M[:, :N_DEPTS] = np.clip(np.round(s.skill), 0, 100)
        M[:, N_DEPTS:] = np.clip(np.round(s.affinity), 0, 100)
        heads = set(self.head_id)
        # teachers: person id, department, head?, teaching ability, charisma, renown
        TC = np.array([[t.id, t.dept, int(t.id in heads), round(t.ability * 100), round(t.charisma * 100),
                        round(t.renown)] for t in self.teachers], dtype=np.int32).reshape(-1, 6)
        fac = teachers.faculty_counts(self)
        stig = self.eff_stigma()
        Dm = np.array([[(s.major == m).sum(), fac[m], self.prestige[m], stig[m] * 100, self.demand[m] * 100]
                       for m in range(N_DEPTS)], dtype=np.float32)
        self.snapshots.append({
            "y": self.year, "t": self.term, "S": S, "M": M, "TC": TC, "D": Dm,
            "w": [e["name"] + (f" ({e['detail']})" if e.get("detail") else "") for e in self.world_events],
        })

    # ------------------------------------------------------------------ main
    def run(self) -> "Academy":
        self.year = 1
        self.event("academy_opens")
        for year in range(1, self.cfg.years + 1):
            self.year = year
            self._reset_year_counters()
            self.term = 0
            world.update_year(self)
            legacy = families.year_start(self) if self.cfg.enable_families else None
            self.admit(legacy)
            for term in range(1, self.cfg.terms_per_year + 1):
                self.term = term
                self.run_term()
            self.term = self.cfg.terms_per_year
            self.end_of_year()
        return self
