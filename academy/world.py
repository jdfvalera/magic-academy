"""v5 — the outside world (DESIGN §10): job demand, world events, alumni careers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .constants import DEPARTMENTS, IDX, N_DEPTS

if TYPE_CHECKING:
    from .sim import Academy

# demand: change in job demand while active. stigma_temp: stigma change while active.
# stigma_lasting: stigma change applied once when the event begins.
WORLD_EVENTS = {
    "War": {"demand": {"Evocation": 0.8, "Abjuration": 0.6, "Conjuration": 0.4, "Illusion": -0.3}},
    "Plague": {"demand": {"Necromancy": 0.8, "Transmutation": 0.5, "Divination": 0.3},
               "stigma_temp": {"Necromancy": -0.4}},
    "Famine": {"demand": {"Transmutation": 0.7, "Conjuration": 0.5, "Divination": 0.3}},
    "Trade boom": {"demand": {"Illusion": 0.5, "Enchantment": 0.5, "Transmutation": 0.4}},
    "Political intrigue": {"demand": {"Enchantment": 0.6, "Divination": 0.5, "Illusion": 0.4},
                           "stigma_lasting": {"Enchantment": 0.1}},
    "Monster incursion": {"demand": {"Evocation": 0.6, "Abjuration": 0.6, "Necromancy": 0.3}},
    "Age of exploration": {"demand": {"Conjuration": 0.7, "Divination": 0.5}},
    "Moral panic": {"demand": {}, "stigma_lasting": {"Necromancy": 0.15, "Enchantment": 0.1}},
    "Royal patronage": {"demand": {}},  # a random magic, chosen when it begins
    # darkness falls and the realm turns to one magic (Necromancy, or in emergent mode the most
    # stigmatized one); when it ends, that magic is honored as the realm's savior (rarer: long_night_weight)
    "The Long Night": {"demand": {}},
}


def _vec(d: dict[str, float]) -> np.ndarray:
    v = np.zeros(N_DEPTS)
    for k, x in d.items():
        v[IDX[k]] = x
    return v


def update_year(ac: "Academy") -> None:
    cfg, rng = ac.cfg, ac.rng
    if not cfg.enable_world:
        return
    # end finished events
    for ev in [e for e in ac.world_events if ac.year >= e["end"]]:
        ac.world_events.remove(ev)
        saved = ev.get("savior")
        if saved is not None:   # the realm remembers who held back the dark
            relief = np.zeros(N_DEPTS)
            relief[saved] = -cfg.long_night_relief
            ac.shift_stigma(relief)
        ac.event("world_event_ends", name=ev["name"], detail=ev.get("detail"),
                 savior=DEPARTMENTS[saved] if saved is not None else None)
    # maybe begin a new one (not one already happening)
    if rng.random() < cfg.world_event_rate:
        active = {e["name"] for e in ac.world_events}
        options = [k for k in WORLD_EVENTS if k not in active]
        if options:
            w = np.array([cfg.long_night_weight if k == "The Long Night" else 1.0 for k in options])
            name = str(options[rng.choice(len(options), p=w / w.sum())])
            spec = WORLD_EVENTS[name]
            demand = _vec(spec.get("demand", {}))
            detail = None
            if name == "Royal patronage":
                m = int(rng.integers(N_DEPTS))
                demand[m] = 0.8
                detail = DEPARTMENTS[m]
            years = int(rng.integers(cfg.event_min_years, cfg.event_max_years + 1))
            lasting = _vec(spec.get("stigma_lasting", {}))
            if name == "Moral panic" and cfg.stigma_mode == "emergent":
                # with no preset villains, a panic turns on whichever magics are already distrusted
                top = np.argsort(-ac.stigma)[:2]
                lasting = np.zeros(N_DEPTS)
                lasting[top[0]], lasting[top[1]] = 0.15, 0.1
                detail = f"against {DEPARTMENTS[top[0]]} and {DEPARTMENTS[top[1]]}"
            temp_stigma = _vec(spec.get("stigma_temp", {}))
            savior = None
            if name == "The Long Night":
                savior = (int(np.argmax(ac.stigma)) if cfg.stigma_mode == "emergent"
                          else DEPARTMENTS.index("Necromancy"))
                demand[savior] = cfg.long_night_demand
                temp_stigma[savior] = -cfg.long_night_relief
                detail = DEPARTMENTS[savior]
            ev = {"name": name, "start": ac.year, "end": ac.year + years, "demand": demand,
                  "stigma_temp": temp_stigma, "detail": detail, "savior": savior}
            ac.world_events.append(ev)
            ac.shift_stigma(lasting)                 # big societal shifts move the stigma baseline too
            ups = [DEPARTMENTS[i] for i in np.argsort(-demand) if demand[i] > 0]
            ac.event("world_event", name=name, years=years, detail=detail, demand_up=ups)

    # current demand and temporary stigma shifts (events fade in their last 2 years)
    world = np.ones(N_DEPTS)
    temp = np.zeros(N_DEPTS)
    for e in ac.world_events:
        intensity = min(1.0, (e["end"] - ac.year) / 2)
        world += intensity * e["demand"]
        temp += intensity * e["stigma_temp"]
    ac.event_demand = np.clip(world, 0.3, 3.0)             # what the world needs (for acceptance)
    ac.demand = np.clip(world + ac.spill, 0.3, 3.0)         # plus the pull of new discoveries
    ac.stigma_temp = temp
    ac.spill *= 0.7


def market_value(ac: "Academy") -> np.ndarray:
    """What a new graduate of each magic is worth: demand ÷ crowding of the job market."""
    cfg = ac.cfg
    recent = np.sum(ac.market[-cfg.market_window:], axis=0) if ac.market else np.zeros(N_DEPTS)
    total = recent.sum()
    if total == 0:
        return ac.demand.copy()
    share = recent / total
    crowd = ((1 / N_DEPTS) / np.maximum(share, 0.02)) ** cfg.saturation_strength
    return np.clip(ac.demand * crowd, 0.2, 2.0)


def careers(ac: "Academy", grads: list[dict]) -> None:
    """Each graduate's career success; successful alumni bring their department glory."""
    cfg, rng = ac.cfg, ac.rng
    counts = np.zeros(N_DEPTS)
    for g in grads:
        counts[g["dept_idx"]] += 1
    if cfg.enable_world:
        value = market_value(ac)
        ac.last_market_value = value
        for g in grads:
            m = g["dept_idx"]
            success = (g["skill"] / 100) * value[m] * (1 + 0.1 * min(g["fame"], 5))
            success *= float(rng.lognormal(0, 0.25))
            g["career"] = round(success, 3)
            ac.glory[m] += cfg.alumni_glory * success
            if success >= cfg.famous_threshold:
                ac.glory[m] += cfg.famous_glory
                ac.stigma[m] = max(0.0, ac.stigma[m] - cfg.famous_stigma_drop)
                ac.event("famous_alumnus", student=g["name"], student_id=g["id"],
                         dept=DEPARTMENTS[m], success=round(success, 2))
    ac.market.append(counts)
