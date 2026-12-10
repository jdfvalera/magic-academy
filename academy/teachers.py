"""v2 — teachers (DESIGN §8.3–8.4): teaching quality, inspiration, mentorship, department heads,
hiring, retirement, and lineages. With the teacher layer off, the founding faculty stay forever
with fixed ability and neutral charisma (the v0 behavior).

Every teacher is a person in the registry; a teacher's id is their person id.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .constants import DEPARTMENTS, N_DEPTS
from .names import make_given, make_surname
from .people import ORIGIN
from .state import Teacher

if TYPE_CHECKING:
    from .sim import Academy


def _new_teacher(ac: "Academy", dept: int, pid: int, birth: int, **kw) -> Teacher:
    cfg, rng = ac.cfg, ac.rng
    retire_age = int(rng.integers(cfg.retire_age_min, cfg.retire_age_max + 1))
    if cfg.enable_families:
        retire_at = birth + retire_age
    else:
        retire_at = ac.year + int(rng.integers(cfg.retire_min, cfg.retire_max + 1))
    t = Teacher(id=pid, name=ac.people.name(pid), dept=dept, hired=ac.year, retire_at=retire_at,
                birth=birth, **kw)
    if t.root < 0:
        t.root = t.id
    ac.teachers.append(t)
    ac.all_teachers[t.id] = t
    ac.people.set(pid, teacher_dept=dept, hired=ac.year, teacher_root=t.root, teacher_gen=t.generation)
    return t


def _register_outsider_teacher(ac: "Academy", origin: str) -> tuple[int, int]:
    cfg, rng = ac.cfg, ac.rng
    age = int(rng.integers(cfg.founder_age_min, cfg.founder_age_max + 1))
    birth = ac.year - age
    pid = int(ac.people.add([make_given(ac.name_rng)], [make_surname(ac.name_rng)],
                            birth=birth, origin=ORIGIN[origin], mana=float(rng.normal(80, 8)))[0])
    ac.elders.append(pid)
    return pid, birth


def init_founders(ac: "Academy") -> None:
    cfg, rng = ac.cfg, ac.rng
    for m in range(N_DEPTS):
        for _ in range(cfg.faculty_per_dept):
            if cfg.enable_teachers:
                ability = rng.uniform(cfg.founder_ability_min, cfg.founder_ability_max)
                charisma = float(rng.beta(2, 2))
            else:
                ability, charisma = cfg.teaching_ability, 0.5
            pid, birth = _register_outsider_teacher(ac, "founder")
            t = _new_teacher(ac, m, pid, birth, skill=float(rng.normal(72, 6)),
                             ability=ability, charisma=charisma, origin="founder")
            if not cfg.enable_families:  # stagger founders' retirements so they don't all leave at once
                t.hired = -int(rng.integers(0, 20))
                t.retire_at = t.hired + int(rng.integers(cfg.retire_min, cfg.retire_max + 1))
    ac.head_id = [h.id if h else -1 for h in heads(ac)]


def by_dept(ac: "Academy") -> list[list[Teacher]]:
    out: list[list[Teacher]] = [[] for _ in range(N_DEPTS)]
    for t in ac.teachers:
        out[t.dept].append(t)
    return out


def heads(ac: "Academy") -> list[Teacher | None]:
    out = []
    for ts in by_dept(ac):
        out.append(max(ts, key=lambda t: (t.renown, ac.year - t.hired)) if ts else None)
    return out


def faculty_counts(ac: "Academy") -> np.ndarray:
    return np.array([len(ts) for ts in by_dept(ac)], dtype=float)


def quality(ac: "Academy", H: np.ndarray) -> np.ndarray:
    """Teaching quality per department this term, after crowding."""
    cfg = ac.cfg
    groups = by_dept(ac)
    ability = np.array([np.mean([t.ability for t in ts]) if ts else 0.0 for ts in groups])
    n = np.array([len(ts) for ts in groups], dtype=float)
    load = H.sum(axis=0) / np.maximum(n, 1e-9)
    over = np.maximum(0.0, load / cfg.ideal_load - 1.0)
    q = ability / (1.0 + cfg.crowding_strength * over)
    return np.where(n > 0, q, cfg.untaught_quality)


def inspiration(ac: "Academy") -> np.ndarray:
    """Best teacher charisma per department (0.5 = neutral, 0.3 if nobody teaches it)."""
    if not ac.cfg.enable_teachers:
        return np.full(N_DEPTS, 0.5)
    return np.array([max((t.charisma for t in ts), default=0.3) for ts in by_dept(ac)])


def mentor_ability(ac: "Academy") -> np.ndarray:
    s = ac.students
    out = np.zeros(len(s))
    for i, tid in enumerate(s.mentor):
        if tid >= 0 and tid in ac.all_teachers:
            out[i] = ac.all_teachers[tid].ability
    return out


def assign_mentors(ac: "Academy") -> None:
    """Each term, teachers with room may take a protégé: a strong major without a mentor."""
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    if not cfg.enable_teachers or len(s) == 0:
        return
    active = {t.id for t in ac.teachers}
    s.mentor = np.where(np.isin(s.mentor, list(active)), s.mentor, -1)  # departed mentors
    counts = {tid: 0 for tid in active}
    for tid in s.mentor[s.mentor >= 0]:
        counts[int(tid)] += 1
    km = s.skill[np.arange(len(s)), s.major]
    for t in ac.teachers:
        if counts[t.id] >= cfg.max_proteges or rng.random() >= cfg.mentor_prob:
            continue
        cand = np.flatnonzero((s.major == t.dept) & (s.mentor < 0) & (s.year >= 2))
        if len(cand) == 0:
            continue
        score = km[cand] + rng.normal(0, 8, len(cand))   # strong students, plus personal fit
        i = int(cand[np.argmax(score)])
        s.mentor[i] = t.id
        counts[t.id] += 1
        ac.people.set(int(s.id[i]), mentor=t.id)
        ac.event("mentorship", teacher=t.name, teacher_id=t.id, student=s.names[i],
                 student_id=int(s.id[i]), dept=DEPARTMENTS[t.dept])


def remove(ac: "Academy", pid: int, reason: str) -> bool:
    """A teacher leaves the faculty (retired or died). Returns False if they weren't teaching."""
    t = ac.all_teachers.get(pid)
    if t is None or t not in ac.teachers:
        return False
    ac.teachers.remove(t)
    ac.people.set(pid, retired=ac.year)
    was_head = ac.head_id[t.dept] == t.id
    ac.event("teacher_retires" if reason == "retired" else "teacher_dies", teacher=t.name,
             teacher_id=t.id, dept=DEPARTMENTS[t.dept], head=was_head,
             years=ac.year - max(t.hired, 0), renown=round(t.renown, 1),
             age=int(ac.year - t.birth))
    return True


def end_of_year(ac: "Academy", grads_by_dept: list[list[dict]], majors: np.ndarray) -> None:
    """Teaching ability growth, retirement, then hiring into open slots."""
    cfg, rng = ac.cfg, ac.rng
    if not cfg.enable_teachers:
        return
    for t in ac.teachers:
        t.ability += cfg.ability_growth * (1 - t.ability)
        t.renown += 0.1
    for h in heads(ac):
        if h is not None:
            ac.people.cols["head_years"][h.id] += 1

    for t in [t for t in ac.teachers if ac.year >= t.retire_at]:
        remove(ac, t.id, "retired")

    # hiring
    groups = by_dept(ac)
    hd = heads(ac)
    for m in range(N_DEPTS):
        bonus = 1 if ac.slot_bonus[m] > 0 else 0
        slots = cfg.slots_base + int(majors[m] // cfg.students_per_slot) + bonus
        vacancies = min(slots - len(groups[m]), cfg.max_hires_per_year)
        if vacancies <= 0:
            continue
        head = hd[m]
        cands = [g for g in grads_by_dept[m] if g["skill"] >= cfg.hire_min_skill]

        def score(g: dict) -> float:
            favored = False
            if head is not None and g["mentor"] >= 0 and g["mentor"] in ac.all_teachers:
                favored = (g["mentor"] == head.id
                           or ac.all_teachers[g["mentor"]].root == head.root)
            return g["skill"] + (cfg.head_preference if favored else 0.0)

        cands.sort(key=score, reverse=True)
        hired = 0
        for g in cands[:vacancies]:
            mentor = ac.all_teachers.get(g["mentor"]) if g["mentor"] >= 0 else None
            t = _new_teacher(
                ac, m, g["id"], int(ac.people.birth[g["id"]]), skill=g["skill"],
                ability=0.25 + 0.3 * g["studious"],
                charisma=float(np.clip(0.5 * g["sociable"] + 0.5 * rng.random(), 0, 1)),
                mentor_id=mentor.id if mentor else -1,
                root=mentor.root if mentor else -1,
                generation=mentor.generation + 1 if mentor else 0,
                student_id=g["id"], origin="graduate",
            )
            g["became_teacher"] = True
            if mentor:
                mentor.renown += 3
            ac.event("hired", teacher=t.name, teacher_id=t.id, dept=DEPARTMENTS[m],
                     mentor=mentor.name if mentor else None, mentor_id=mentor.id if mentor else None,
                     generation=t.generation, lineage=ac.all_teachers[t.root].name)
            hired += 1
        for _ in range(vacancies - hired):
            if rng.random() < cfg.outside_hire_prob:
                pid, birth = _register_outsider_teacher(ac, "outside_teacher")
                t = _new_teacher(ac, m, pid, birth, skill=float(rng.normal(70, 6)),
                                 ability=float(rng.uniform(0.4, 0.65)), charisma=float(rng.beta(2, 2)),
                                 origin="outside")
                ac.event("outside_hire", teacher=t.name, teacher_id=t.id, dept=DEPARTMENTS[m])

    update_heads(ac)


def update_heads(ac: "Academy") -> None:
    hd = heads(ac)
    for m in range(N_DEPTS):
        new_id = hd[m].id if hd[m] else -1
        if new_id != ac.head_id[m]:
            if hd[m] is not None:
                ac.event("new_head", teacher=hd[m].name, teacher_id=new_id, dept=DEPARTMENTS[m],
                         lineage=ac.all_teachers[hd[m].root].name, generation=hd[m].generation)
            else:
                ac.event("no_teachers", dept=DEPARTMENTS[m])
            ac.head_id[m] = new_id


def credit(ac: "Academy", student_row: int, amount: float) -> None:
    """Give renown to a student's mentor (protégé became a master, made a discovery, …)."""
    tid = int(ac.students.mentor[student_row])
    if tid >= 0 and tid in ac.all_teachers:
        ac.all_teachers[tid].renown += amount
