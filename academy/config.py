"""Simulation settings. Every rule weight lives here so runs can be compared.

A config is built from defaults, then a TOML file, then overrides (e.g. from a sweep).
Nested per-department settings use dotted keys: ``"stigma.Necromancy" = 0.9``.

Units: "points" are affinity points on the 0–100 affinity scale.
"""

from __future__ import annotations

import copy
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from .constants import DEPARTMENTS


def _per_dept(default: float, **overrides: float) -> dict[str, float]:
    d = {name: default for name in DEPARTMENTS}
    d.update(overrides)
    return d


@dataclass
class Config:
    # --- layers (DESIGN §14): switch whole systems on/off to compare them ---
    enable_social: bool = True        # v1 friendships, rivalries, friend influence
    enable_teachers: bool = True      # v2 hiring, teaching ability, charisma, mentors, heads
    enable_wealth: bool = True        # v3 tutoring, materials, scholarships, family pressure, dropout
    enable_tournament: bool = True    # v4 yearly interdepartmental tournament
    enable_world: bool = True         # v5 job demand, world events, alumni careers
    enable_incidents: bool = True     # v6 spell discoveries, accidents, scandals
    enable_families: bool = True      # v6.5 lifespans, adult lives, marriage, children, legacy admissions
    save_snapshots: bool = False      # per-term state for the browser viewer (on for `run`)

    # --- run ---
    seed: int = 0
    years: int = 150                  # sweeps stay ~150; single runs can go to 1000

    # --- time (§1) ---
    ticks_per_term: int = 15
    terms_per_year: int = 2

    # --- admissions (§3, §4.1) ---
    students_per_year: int = 50
    min_mana: float = 30.0
    prodigy_rate: float = 0.01             # share of admitted students (outsiders) who are prodigies
    child_prodigy_rate: float = 0.001      # chance a child born to alumni is a prodigy (families layer)
    mana_mean: float = 50.0
    mana_sd: float = 15.0
    affinity_base_mean: float = 35.0
    affinity_base_sd: float = 10.0
    favorite_boost_mean: float = 30.0      # each student has 1–2 favorite magics
    favorite_boost_sd: float = 10.0
    second_favorite_prob: float = 0.35
    cousin_spill: float = 0.4              # share of a favorite's boost that spills to its cousins
    n_scholarships: int = 3                # per year, to high-mana students from poor families
    scholarship_max_wealth: float = 0.3
    relative_prob: float = 0.3             # newcomer has an alumni relative (needs alumni)
    w_relative: float = 8.0                # points toward the relative's department

    # --- major choice (§4.1) ---
    w_prestige: float = 0.5                # points per prestige point above the mean
    w_stigma: float = 20.0                 # points lost at stigma = 1
    w_recruit: float = 10.0                # points per unit of (best teacher charisma − 0.5)
    w_demand: float = 10.0                  # points per unit of job demand above 1
    w_cost: float = 30.0                   # points lost at material cost 1 and wealth 0
    w_family_prestige: float = 0.4         # rich families: points per prestige point × wealth
    w_family_demand: float = 15.0          # poor families: points per demand unit × (1 − wealth)
    near_tie_band: float = 0.10
    tie_temperature: float = 4.0

    # --- switching (§4.2) ---
    switch_margin: float = 15.0
    switch_terms_required: int = 1
    switch_min_year: int = 2
    switch_max_year: int = 3

    # --- learning (§8.1, §8.2) ---
    base_learning_rate: float = 0.035
    major_hours: float = 0.8
    elective_hours: float = 0.2
    elective_friend_pull: float = 20.0     # points toward friends' departments when picking electives
    faculty_per_dept: int = 3              # starting faculty (fixed forever if teachers are off)
    teaching_ability: float = 0.6          # used when teachers are off
    ideal_load: float = 8.0                # student-hours per teacher before crowding hurts
    crowding_strength: float = 1.0
    untaught_quality: float = 0.15         # teaching quality in a department with no teachers
    tutoring_threshold: float = 0.6        # wealth above this buys private tutoring
    tutoring_bonus: float = 0.3            # max learning boost from tutoring
    material_cost: dict[str, float] = field(
        default_factory=lambda: _per_dept(
            0.1, Conjuration=0.6, Necromancy=0.6, Evocation=0.3, Transmutation=0.3
        )
    )
    cost_learning_penalty: float = 0.4     # learning lost at cost 1 and wealth 0 (no scholarship)
    stress_learning_penalty: float = 0.3

    # --- affinity dynamics, each term (§5) ---
    eta_success: float = 2.0
    eta_prestige: float = 0.02
    eta_stigma: float = 1.0
    eta_inertia: float = 0.10
    eta_friends: float = 1.5               # points per term at sociability 1, all friends in one magic
    eta_teacher: float = 2.0               # points per term per unit of (charisma − 0.5)
    eta_mentor: float = 1.0                # points per term toward a protégé's major
    witness_shock: float = 1.0             # everyone, toward a magic with a new discovery
    tournament_shock: float = 1.0          # everyone, toward the tournament winner's magic
    upset_shock: float = 0.5               # everyone, toward a magic that pulled off an upset

    # --- social life (§7), updated each term ---
    friend_form_rate: float = 0.03
    contact_major: float = 1.0
    contact_elective: float = 0.6
    contact_year: float = 0.3
    contact_base: float = 0.02
    contact_fof: float = 0.5               # friends of friends
    homophily: float = 3.0                 # wealth similarity in friendship (needs wealth layer)
    friend_start: float = 0.3
    friend_gain: float = 0.3
    friend_decay: float = 0.35
    friend_min: float = 0.05
    rival_rate: float = 0.04
    rival_skill_band: float = 6.0
    rival_decay: float = 0.15
    rival_bonus: float = 0.08              # learning boost per rival (max 3)
    rival_stress: float = 0.04             # stress per rival per term (max 3)

    # --- teachers (§8.3, §8.4) ---
    founder_ability_min: float = 0.4
    founder_ability_max: float = 0.7
    ability_growth: float = 0.04           # per year: ability += growth × (1 − ability)
    slots_base: int = 2
    students_per_slot: float = 20.0
    hire_min_skill: float = 55.0
    max_hires_per_year: int = 2
    head_preference: float = 10.0          # skill points of favor for the head's lineage
    outside_hire_prob: float = 0.15        # a wandering master fills a vacancy no graduate can
    retire_min: int = 25
    retire_max: int = 35
    max_proteges: int = 2
    mentor_prob: float = 0.3               # per term, a teacher with room takes a protégé
    mentor_bonus: float = 0.25             # learning boost × mentor's teaching ability

    # --- stress & dropout (§6, §8.5) ---
    stress_decay: float = 0.3
    exam_fail_stress: float = 0.4
    money_stress: float = 0.15             # per term × cost of major × (1 − wealth), no scholarship
    dropout_rate: float = 0.25             # per term at stress 1 and wealth 0

    # --- exams & graduation (§8.5) ---
    exam_noise_sd: float = 5.0
    exam_fail_frac: float = 0.05
    max_fails: int = 2
    master_threshold: float = 65.0

    # --- tournament (§9) ---
    champions_per_dept: int = 3
    matchup_advantage: float = 1.3
    matchup_disadvantage: float = 0.75
    counter_power: float = 0.5             # elective magic used at this share of power
    duel_sharpness: float = 3.0            # higher = skill matters more, fewer upsets
    tournament_glory: float = 40.0         # winner; runner-up half, semifinalists a quarter
    slot_bonus_years: int = 3              # winner gets +1 faculty slot for this many years
    favoritism_prob: float = 0.1
    favoritism_caught: float = 0.3
    duel_accident_rate: float = 0.01

    # --- reputation (§7) ---
    prestige_memory: float = 0.7
    prestige_per_master: float = 10.0
    discovery_glory: float = 8.0
    scandal_glory: float = 25.0            # glory lost per scandal
    stigma: dict[str, float] = field(
        default_factory=lambda: _per_dept(
            0.0, Necromancy=0.8, Enchantment=0.4, Divination=0.15, Illusion=0.15
        )
    )
    stigma_reversion: float = 0.02         # yearly pull of stigma back toward its starting value

    # --- outside world (§10) ---
    world_event_rate: float = 0.12         # chance per year a new world event begins
    event_min_years: int = 2
    event_max_years: int = 10
    market_window: int = 10                # years of alumni competing for the same jobs
    saturation_strength: float = 0.8       # how much a crowded job market lowers each graduate's value
    alumni_glory: float = 4.0              # glory per unit of graduate career success
    famous_threshold: float = 2.4          # career success that makes a famous alumnus
    famous_glory: float = 20.0
    famous_stigma_drop: float = 0.05
    discovery_demand: float = 0.1          # demand boost (fading) from a major discovery

    # --- incidents (§11) ---
    discovery_rate: float = 0.12
    spell_pool: float = 40.0               # discoveries get harder as a magic is explored
    hybrid_rate: float = 0.05
    hybrid_min_skill: float = 25.0
    cousin_synergy: float = 2.0
    accident_rate: float = 0.02
    risk: dict[str, float] = field(
        default_factory=lambda: _per_dept(
            0.2, Evocation=1.0, Necromancy=1.0, Conjuration=0.8, Transmutation=0.5
        )
    )
    serious_accident_prob: float = 0.2
    accident_stigma: float = 0.02
    bribery_rate: float = 0.3
    bribery_caught: float = 0.25
    cheating_rate: float = 0.15
    cheating_caught: float = 0.5
    forbidden_rate: float = 0.05
    spell_regen: float = 0.01              # yearly share of each spell pool that "regrows" (long runs)

    # --- families & lifespans (v6.5, DESIGN §11a) ---
    entry_age: int = 16
    median_lifespan: float = 75.0
    mortality_doubling: float = 8.0        # years for the yearly death rate to double (Gompertz)
    retire_age_min: int = 62               # teachers retire by age when families are on
    retire_age_max: int = 72
    founder_age_min: int = 30              # age of founding / outside teachers when they arrive
    founder_age_max: int = 55
    marry_age_min: int = 20
    marry_age_max: int = 40
    marriage_rate: float = 0.12            # per year, for unmarried alumni in the age window
    p_alumni_spouse: float = 0.3           # partner is a fellow alumnus (else an untracked outsider)
    friend_spouse_pref: float = 0.6        # …and when so, chance they marry a school friend if one is free
    fertile_age_max: int = 42
    birth_rate: float = 0.15               # per fertile couple per year (~2.2 children per couple)
    max_children: int = 6
    mana_heritability: float = 0.5
    mana_child_noise: float = 8.0
    affinity_heritability: float = 0.5     # child baseline = h × parents (at conception) + (1 − h) × fresh draw
    wealth_inheritance_noise: float = 0.08
    surname_rule: str = "random"           # random | famous (the more famous parent's surname)
    child_apply_prob: float = 0.4          # share of eligible children who apply to the academy
    legacy_bonus: float = 5.0              # entrance-score points for children of alumni
    outsider_applicants: int = 100         # outsiders applying each year (mana ≥ min_mana)
    entrance_mana_weight: float = 0.3      # entrance score = weight × mana + legacy bonus + noise
    entrance_noise: float = 8.0
    w_family_magic: float = 8.0            # major-choice points toward each alumni parent's magic
    skip_generation: bool = False          # non-admitted children of alumni may still have children who apply
    adult_career_drift: float = 4.0        # yearly affinity points per unit of (career success / average − 1)
    adult_prestige_drift: float = 0.02
    adult_stigma_drift: float = 1.0
    adult_demand_drift: float = 3.0
    adult_scandal_drift: float = 2.0
    adult_fame_drift: float = 0.5
    adult_inertia: float = 0.1             # pull back toward their affinity at graduation
    wealth_career_drift: float = 0.02

    # --- metrics ---
    dominant_share: float = 0.25
    struggling_share: float = 0.05

    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def with_overrides(self, overrides: dict[str, Any]) -> "Config":
        new = copy.deepcopy(self)
        for key, value in overrides.items():
            new._set(key, value)
        return new

    def _set(self, key: str, value: Any) -> None:
        names = {f.name for f in fields(self)}
        if "." in key:
            head, sub = key.split(".", 1)
            if head not in names or not isinstance(getattr(self, head), dict):
                raise KeyError(f"Unknown setting: {key}")
            target = getattr(self, head)
            if sub not in target:
                raise KeyError(f"Unknown key {sub!r} in {head} (expected one of {list(target)})")
            target[sub] = float(value)
        elif key in names:
            current = getattr(self, key)
            if isinstance(current, dict):
                unknown = set(value) - set(current)
                if unknown:
                    raise KeyError(f"Unknown keys in {key}: {sorted(unknown)}")
                current.update({k: float(v) for k, v in value.items()})
            elif key == "surname_rule":
                if value not in ("random", "famous"):
                    raise ValueError("surname_rule must be 'random' or 'famous'")
                setattr(self, key, value)
            elif isinstance(current, bool):
                if not isinstance(value, bool):
                    raise TypeError(f"{key} must be true or false, got {value!r}")
                setattr(self, key, value)
            else:
                setattr(self, key, type(current)(value))
        else:
            raise KeyError(f"Unknown setting: {key}")


def flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Turn TOML tables into dotted keys: {"stigma": {"Necromancy": 1}} → {"stigma.Necromancy": 1}."""
    out: dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, f"{key}."))
        else:
            out[key] = v
    return out


def load_config(path: str | Path | None = None, overrides: dict[str, Any] | None = None) -> Config:
    cfg = Config()
    if path is not None:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        for section in ("experiment", "sweep", "variants"):
            data.pop(section, None)
        data.update(data.pop("settings", {}))
        cfg = cfg.with_overrides(flatten(data))
    if overrides:
        cfg = cfg.with_overrides(overrides)
    return cfg
