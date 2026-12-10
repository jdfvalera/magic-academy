"""v6 — incidents (DESIGN §11): spell discoveries, magical accidents, and scandals."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from . import teachers, tournament
from .constants import COUSINS, DEPARTMENTS, IDX, N_DEPTS
from .names import make_spell

if TYPE_CHECKING:
    from .sim import Academy

_COUSIN = np.zeros((N_DEPTS, N_DEPTS), dtype=bool)
for _a, _b in COUSINS:
    _COUSIN[IDX[_a], IDX[_b]] = _COUSIN[IDX[_b], IDX[_a]] = True


def discoveries(ac: "Academy") -> None:
    """Students sometimes discover new spells; each magic's spell pool gets harder to mine."""
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    n = len(s)
    if n == 0:
        return
    rows = np.arange(n)
    km = s.skill[rows, s.major]
    pool = 1.0 / (1.0 + ac.discovered / cfg.spell_pool)
    p = cfg.discovery_rate * (km / 100) ** 3 * (0.5 + s.studious) * (s.mana / 100) * pool[s.major]
    for i in np.flatnonzero(rng.random(n) < p):
        m = int(s.major[i])
        spell = make_spell(ac.spell_rng, DEPARTMENTS[m], s.names[i])
        _credit(ac, i, m, cfg.discovery_glory)
        counter = None
        if cfg.enable_tournament and rng.random() < cfg.counter_spell_prob:
            counter = tournament.counter_spell(ac, m)   # a way past a weakness, or a lost edge regained
        ac.event("discovery", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[m],
                 spell=spell, prodigy=bool(s.prodigy[i]), n_in_magic=int(ac.discovered[m]),
                 counter_against=DEPARTMENTS[counter[0]] if counter else None,
                 counter_kind=counter[1] if counter else None)

    # hybrid spells: major × strongest other magic (built through electives)
    other = s.skill.copy()
    other[rows, s.major] = -1
    c = other.argmax(axis=1)
    kc = other[rows, c]
    ok = kc >= cfg.hybrid_min_skill
    pair_pool = 1.0 / (1.0 + ac.discovered_pair[s.major, c] / (cfg.spell_pool / 4))
    synergy = np.where(_COUSIN[s.major, c], cfg.cousin_synergy, 1.0)
    ph = cfg.hybrid_rate * (km / 100) * (kc / 100) * synergy * pair_pool * ok
    for i in np.flatnonzero(rng.random(n) < ph):
        m, m2 = int(s.major[i]), int(c[i])
        spell = make_spell(ac.spell_rng, DEPARTMENTS[m], s.names[i], DEPARTMENTS[m2])
        ac.discovered_pair[m, m2] += 1
        ac.discovered_pair[m2, m] += 1
        _credit(ac, i, m, cfg.discovery_glory * 0.75)
        ac.glory[m2] += cfg.discovery_glory * 0.5
        ac.witness[m2] += 1
        ac.event("hybrid_discovery", student=s.names[i], student_id=int(s.id[i]),
                 dept=DEPARTMENTS[m], dept2=DEPARTMENTS[m2], spell=spell,
                 cousins=bool(_COUSIN[m, m2]))


def _credit(ac: "Academy", i: int, m: int, glory: float) -> None:
    s = ac.students
    ac.discovered[m] += 1
    ac.glory[m] += glory
    ac.witness[m] += 1
    ac.spill[m] += ac.cfg.discovery_demand if ac.cfg.enable_world else 0.0
    ac.c_discoveries[m] += 1
    s.fame[i] += 3
    s.discoveries[i] += 1
    teachers.credit(ac, i, 2.0)


def accidents(ac: "Academy", H: np.ndarray) -> None:
    """Risky magic + high mana + poor control = accidents."""
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    n = len(s)
    if n == 0:
        return
    risk = np.array([cfg.risk[d] for d in DEPARTMENTS])
    control = 1 - s.skill / np.maximum(s.mana, 1)[:, None]
    p = cfg.accident_rate * risk[None, :] * (H > 0) * (s.mana / 100)[:, None] * np.clip(control, 0, 1)
    for i, m in np.argwhere(rng.random((n, N_DEPTS)) < p):
        serious = rng.random() < cfg.serious_accident_prob
        ac.c_accidents[m] += 1
        if serious:
            s.stress[i] = min(1.0, s.stress[i] + 0.4)
            ac.stigma[m] += cfg.accident_stigma
            ac.glory[m] -= 5
            ac.event("accident", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[m],
                     own_major=bool(s.major[i] == m))
        else:
            s.stress[i] = min(1.0, s.stress[i] + 0.15)


def exam_cheats(ac: "Academy", failed: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Some failing students bribe (rich) or cheat (with rivals). Returns (failed, expel)."""
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    failed = failed.copy()
    expel = np.zeros(len(s), dtype=bool)
    has_rival = (ac.R > 0).any(axis=1) if cfg.enable_social and len(s) else np.zeros(len(s), bool)
    for i in np.flatnonzero(failed):
        m = int(s.major[i])
        if cfg.enable_wealth and rng.random() < cfg.bribery_rate * s.wealth[i] ** 2:
            failed[i] = False
            if rng.random() < cfg.bribery_caught:
                expel[i] = True
                ac.glory[m] -= cfg.scandal_glory
                ac.event("scandal", kind="bribery", student=s.names[i], student_id=int(s.id[i]),
                         dept=DEPARTMENTS[m])
            else:
                ac.event("secret_bribe", student=s.names[i], student_id=int(s.id[i]), dept=DEPARTMENTS[m])
        elif has_rival[i] and rng.random() < cfg.cheating_rate:
            failed[i] = False
            if rng.random() < cfg.cheating_caught:
                expel[i] = True
                ac.glory[m] -= cfg.scandal_glory / 2
                ac.event("scandal", kind="cheating", student=s.names[i], student_id=int(s.id[i]),
                         dept=DEPARTMENTS[m])
    return failed, expel


def forbidden_magic(ac: "Academy") -> np.ndarray:
    """Powerful students in stigmatized magics sometimes go too far. Returns expel mask."""
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    expel = np.zeros(len(s), dtype=bool)
    stig = ac.eff_stigma()
    for m in range(N_DEPTS):
        strong = np.flatnonzero((s.major == m) & (s.mana >= 70))
        if len(strong) == 0 or stig[m] <= 0:
            continue
        if rng.random() < cfg.forbidden_rate * stig[m] * min(len(strong), 5) / 5:
            i = int(rng.choice(strong))
            bump = np.zeros(N_DEPTS)
            bump[m] = 0.05
            ac.shift_stigma(bump)   # a lasting shock: fear of a magic gone underground feeds itself
            ac.glory[m] -= cfg.scandal_glory
            gone = rng.random() < 0.5
            expel[i] = gone
            ac.event("scandal", kind="forbidden", student=s.names[i], student_id=int(s.id[i]),
                     dept=DEPARTMENTS[m], expelled=bool(gone))
    return expel
