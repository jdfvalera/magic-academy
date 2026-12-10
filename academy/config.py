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
    seed: int = 0  # random-number seed: same seed + same settings = same history (`run` picks a random one if unset)
    years: int = 150                  # sweeps stay ~150; single runs can go to 1000

    # --- time (§1) ---
    ticks_per_term: int = 15  # weeks per term
    terms_per_year: int = 2  # terms per year

    # --- admissions (§3, §4.1) ---
    students_per_year: int = 50  # new students admitted each year (seats)
    min_mana: float = 30.0  # minimum mana to be admitted
    prodigy_rate: float = 0.01             # share of admitted students (outsiders) who are prodigies
    child_prodigy_rate: float = 0.001      # chance a child born to alumni is a prodigy (families layer)
    mana_mean: float = 50.0  # average mana of outside applicants
    mana_sd: float = 15.0  # spread of applicants' mana
    affinity_base_mean: float = 35.0  # base affinity for every magic before favorites
    affinity_base_sd: float = 10.0  # spread of base affinity
    favorite_boost_mean: float = 30.0      # each student has 1–2 favorite magics
    favorite_boost_sd: float = 10.0  # spread of the favorite-magic boost
    second_favorite_prob: float = 0.35  # chance of a second favorite magic (boost × 0.8)
    cousin_spill: float = 0.4              # share of a favorite's boost that spills to its cousins
    n_scholarships: int = 3                # per year, to high-mana students from poor families
    scholarship_max_wealth: float = 0.3  # only students at or below this wealth can get a scholarship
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
    near_tie_band: float = 0.10  # departments within this share of the best score count as tied at major choice
    tie_temperature: float = 4.0  # how randomly ties are broken (lower = always the top score)

    # --- switching (§4.2) ---
    switch_margin: float = 15.0  # affinity points another magic must lead the major by before a switch
    switch_terms_required: int = 1  # term-ends the lead must hold after first appearing
    switch_min_year: int = 2  # earliest academic year a student may switch
    switch_max_year: int = 3  # latest academic year a student may switch

    # --- learning (§8.1, §8.2) ---
    base_learning_rate: float = 0.035  # weekly share of the gap to mana closed by a full-time student at quality 1
    major_courses_per_term: int = 2        # major subjects taken each term (time is split evenly between subjects)
    max_electives_per_term: int = 1        # elective subjects allowed per term
    major_credits_to_graduate: int = 16    # major subjects to pass to graduate (2 a term × 8 terms)
    max_elective_credits: int = 8          # electives allowed over a whole degree
    max_years: int = 6                     # students still short of major subjects after this many years leave unfinished
    elective_temperature: float = 8.0      # how adventurous elective picks are, in score points (0 = always the top choice)
    elective_friend_pull: float = 20.0     # points toward friends' departments when picking electives
    faculty_per_dept: int = 3              # starting faculty (fixed forever if teachers are off)
    teaching_ability: float = 0.6          # used when teachers are off
    ideal_load: float = 8.0                # student-hours per teacher before crowding hurts
    crowding_strength: float = 1.0  # how sharply teaching quality falls when classes are over capacity
    untaught_quality: float = 0.15         # teaching quality in a department with no teachers
    tutoring_threshold: float = 0.6        # wealth above this buys private tutoring
    tutoring_bonus: float = 0.3            # max learning boost from tutoring
    material_cost: dict[str, float] = field(  # cost of each magic's materials (0–1); hurts poorer students unless on scholarship
        default_factory=lambda: _per_dept(
            0.1, Conjuration=0.6, Necromancy=0.6, Evocation=0.3, Transmutation=0.3
        )
    )
    cost_learning_penalty: float = 0.4     # learning lost at cost 1 and wealth 0 (no scholarship)
    stress_learning_penalty: float = 0.3  # learning lost at stress 1

    # --- affinity dynamics, each term (§5) ---
    eta_success: float = 2.0  # affinity points per term per standard deviation of performance vs peers
    eta_prestige: float = 0.02  # affinity points per term per prestige point above the mean
    eta_stigma: float = 1.0  # affinity points lost per term at stigma 1
    eta_inertia: float = 0.10  # per-term pull of affinity back toward a student's innate baseline
    eta_friends: float = 1.5               # points per term at sociability 1, all friends in one magic
    eta_teacher: float = 2.0               # points per term per unit of (charisma − 0.5)
    eta_mentor: float = 1.0                # points per term toward a protégé's major
    witness_shock: float = 1.0             # everyone, toward a magic with a new discovery
    tournament_shock: float = 1.0          # everyone, toward the tournament winner's magic
    upset_shock: float = 0.5               # everyone, toward a magic that pulled off an upset

    # --- social life (§7), updated each term ---
    friend_form_rate: float = 0.03  # base chance per term that two students in contact become friends
    contact_major: float = 1.0  # contact between students of the same major
    contact_elective: float = 0.6  # contact from sharing a class
    contact_year: float = 0.3  # contact between students in the same year
    contact_base: float = 0.02  # contact between any two students
    contact_fof: float = 0.5               # friends of friends
    homophily: float = 3.0                 # wealth similarity in friendship (needs wealth layer)
    friend_start: float = 0.3  # strength of a new friendship
    friend_gain: float = 0.3  # how fast friendships strengthen with contact
    friend_decay: float = 0.35  # how fast friendships fade without contact
    friend_min: float = 0.05  # friendships weaker than this end
    rival_rate: float = 0.04  # chance per term that close peers in the same major and year become rivals
    rival_skill_band: float = 6.0  # skill gap (points) within which classmates can become rivals
    rival_decay: float = 0.15  # how fast rivalries fade per term
    rival_bonus: float = 0.08              # learning boost per rival (max 3)
    rival_stress: float = 0.04             # stress per rival per term (max 3)

    # --- teachers (§8.3, §8.4) ---
    founder_ability_min: float = 0.4  # lowest teaching ability of a founding teacher
    founder_ability_max: float = 0.7  # highest teaching ability of a founding teacher
    ability_growth: float = 0.04           # per year: ability += growth × (1 − ability)
    slots_base: int = 2  # teaching slots every department has
    students_per_slot: float = 20.0  # majors per extra teaching slot
    hire_min_skill: float = 55.0  # minimum skill for a graduate to be hired
    max_hires_per_year: int = 2  # most hires per department per year
    head_preference: float = 10.0          # skill points of favor for the head's lineage
    outside_hire_prob: float = 0.15        # a wandering master fills a vacancy no graduate can
    retire_min: int = 25  # fewest years before retiring (families off)
    retire_max: int = 35  # most years before retiring (families off)
    max_proteges: int = 2  # most protégés a teacher mentors at once
    mentor_prob: float = 0.3               # per term, a teacher with room takes a protégé
    mentor_bonus: float = 0.25             # learning boost × mentor's teaching ability

    # --- stress & dropout (§6, §8.5) ---
    stress_decay: float = 0.3  # share of stress that eases each term
    exam_fail_stress: float = 0.4  # stress added by failing an exam
    money_stress: float = 0.15             # per term × cost of major × (1 − wealth), no scholarship
    dropout_rate: float = 0.25             # per term at stress 1 and wealth 0

    # --- exams & graduation (§8.5) ---
    exam_noise_sd: float = 5.0  # luck on exam day (skill points)
    exam_fail_frac: float = 0.05  # bottom share of each year that fails
    max_fails: int = 2  # failing this many times means expulsion
    master_threshold: float = 65.0  # major skill at graduation needed to be called a master

    # --- tournament (§9) ---
    champions_per_dept: int = 3  # duelists each department sends
    matchup_advantage: float = 1.3  # duel power multiplier with an edge over the opponent's magic
    matchup_disadvantage: float = 0.75  # duel power multiplier against a magic you are weak to
    counter_power: float = 0.5             # elective magic used at this share of power
    duel_sharpness: float = 3.0            # higher = skill matters more, fewer upsets
    tournament_glory: float = 40.0         # winner; runner-up half, semifinalists a quarter
    slot_bonus_years: int = 3              # winner gets +1 faculty slot for this many years
    favoritism_prob: float = 0.1  # chance a head picks a protégé or rich student over a better one
    favoritism_caught: float = 0.3  # chance that favoritism is exposed as a scandal
    duel_accident_rate: float = 0.01  # chance per duel of a serious injury (× the winner's magic risk)
    counter_spell_prob: float = 0.2        # chance a discovery is a counter-spell that gets a magic past a
                                           # weakness (or wins back a lost edge); 0 = fixed matchups
    counter_forget: float = 0.02           # yearly chance a counter-spell is forgotten (×3 if its magic struggles)

    # --- reputation (§7) ---
    prestige_memory: float = 0.7  # share of last year's prestige kept each year
    prestige_per_master: float = 10.0  # glory per master graduated (becomes prestige)
    discovery_glory: float = 8.0  # glory per spell discovered
    scandal_glory: float = 25.0            # glory lost per scandal
    stigma: dict[str, float] = field(  # starting stigma per magic (preset mode)
        default_factory=lambda: _per_dept(
            0.0, Necromancy=0.8, Enchantment=0.4, Divination=0.15, Illusion=0.15
        )
    )
    stigma_reversion: float = 0.02         # yearly pull of stigma back toward its starting value
    stigma_mode: str = "preset"            # preset: start from `stigma` above; emergent: every magic starts
                                           # at 0 and stigma comes only from what practitioners do (§7a)
    scandal_stigma: float = 0.05           # emergent: stigma per scandal by a practitioner
    strangeness: float = 0.05              # emergent: yearly stigma per unit of below-average familiarity
    class_prejudice: float = 0.1           # emergent: yearly stigma per unit of practitioners' wealth below average
    stigma_feared: float = 0.5             # chronicle: a magic becomes "feared" at this stigma…
    stigma_accepted: float = 0.25          # …and is accepted again below this

    # --- outside world (§10) ---
    world_event_rate: float = 0.12         # chance per year a new world event begins
    demand_acceptance: float = 0.01        # "usefulness breeds acceptance": lasting yearly stigma drop per unit of
                                           # world-event demand above 1 (also lowers the stigma baseline)
    long_night_weight: float = 0.5         # how often The Long Night is picked vs other world events (others = 1)
    long_night_demand: float = 1.0         # demand boost for the magic the realm turns to in The Long Night
    long_night_relief: float = 0.2         # lasting stigma drop when that magic is honored as the realm's savior
    event_min_years: int = 2  # shortest world event
    event_max_years: int = 10  # longest world event
    market_window: int = 10                # years of alumni competing for the same jobs
    saturation_strength: float = 0.8       # how much a crowded job market lowers each graduate's value
    alumni_glory: float = 4.0              # glory per unit of graduate career success
    famous_threshold: float = 2.4          # career success that makes a famous alumnus
    famous_glory: float = 20.0  # glory a famous alumnus brings their department
    famous_stigma_drop: float = 0.05  # stigma removed when an alumnus becomes famous
    discovery_demand: float = 0.1          # demand boost (fading) from a major discovery

    # --- incidents (§11) ---
    discovery_rate: float = 0.12  # base chance per term that a strong student discovers a spell
    spell_pool: float = 40.0               # discoveries get harder as a magic is explored
    hybrid_rate: float = 0.05  # base chance per term of a hybrid (two-magic) discovery
    hybrid_min_skill: float = 25.0  # skill needed in the second magic for hybrid discoveries
    cousin_synergy: float = 2.0  # hybrid discovery multiplier for cousin magics
    accident_rate: float = 0.02  # base chance per term of an accident (× risk × mana × lack of control)
    risk: dict[str, float] = field(  # how dangerous each magic is to practice (accidents, duel injuries)
        default_factory=lambda: _per_dept(
            0.2, Evocation=1.0, Necromancy=1.0, Conjuration=0.8, Transmutation=0.5
        )
    )
    serious_accident_prob: float = 0.2  # share of accidents that are serious
    accident_stigma: float = 0.02  # stigma added by a serious accident or duel injury
    bribery_rate: float = 0.3  # chance a failing student bribes their way through (× wealth²)
    bribery_caught: float = 0.25  # chance a bribe is discovered
    cheating_rate: float = 0.15  # chance a failing student with a rival cheats
    cheating_caught: float = 0.5  # chance cheating is discovered
    forbidden_rate: float = 0.05  # yearly chance of a forbidden-magic scandal (× stigma × strong practitioners)
    spell_regen: float = 0.01              # yearly share of each spell pool that "regrows" (long runs)

    # --- families & lifespans (v6.5, DESIGN §11a) ---
    entry_age: int = 16  # age at which students enter the academy
    median_lifespan: float = 75.0  # median age at death
    mortality_doubling: float = 8.0        # years for the yearly death rate to double (Gompertz)
    retire_age_min: int = 62               # teachers retire by age when families are on
    retire_age_max: int = 72  # latest retirement age for teachers
    founder_age_min: int = 30              # age of founding / outside teachers when they arrive
    founder_age_max: int = 55  # oldest age of an arriving founder or wandering master
    marry_age_min: int = 20  # youngest marrying age
    marry_age_max: int = 40  # oldest age for a first marriage
    marriage_rate: float = 0.12            # per year, for unmarried alumni in the age window
    p_alumni_spouse: float = 0.3           # partner is a fellow alumnus (else an untracked outsider)
    friend_spouse_pref: float = 0.6        # …and when so, chance they marry a school friend if one is free
    fertile_age_max: int = 42  # couples have children until this age
    birth_rate: float = 0.15               # per fertile couple per year (~2.2 children per couple)
    max_children: int = 6  # most children per person
    mana_heritability: float = 0.5  # child mana = h × parents' mean + (1 − h) × fresh draw (+ noise)
    mana_child_noise: float = 8.0  # extra randomness in a child's mana
    affinity_heritability: float = 0.5     # child baseline = h × parents (at conception) + (1 − h) × fresh draw
    wealth_inheritance_noise: float = 0.08  # drift between parents' and child's family wealth
    surname_rule: str = "random"           # random | famous (the more famous parent's surname)
    child_apply_prob: float = 0.4          # base chance an eligible child of the family applies to the academy
    tradition_parent: float = 0.15         # family tradition: + apply chance per parent who attended the academy
    tradition_grandparent: float = 0.05    # … and per grandparent who attended
    max_apply_prob: float = 0.95           # cap on the apply chance
    legacy_bonus: float = 5.0              # entrance-score points for children of alumni
    outsider_applicants: int = 100         # outsiders applying each year (mana ≥ min_mana)
    entrance_mana_weight: float = 0.3      # entrance score = weight × mana + legacy bonus + noise
    entrance_noise: float = 8.0  # luck in the entrance score
    w_family_magic: float = 8.0            # major-choice points toward each alumni parent's magic
    skip_generation: bool = True           # non-admitted children of alumni may still have children who apply
    adult_career_drift: float = 4.0        # yearly affinity points per unit of (career success / average − 1)
    adult_prestige_drift: float = 0.02  # yearly adult affinity points per prestige point above the mean
    adult_stigma_drift: float = 1.0  # yearly adult affinity points lost at stigma 1
    adult_demand_drift: float = 3.0  # yearly adult affinity points per unit of job demand above 1
    adult_scandal_drift: float = 2.0  # yearly adult affinity points lost per recent scandal in a magic
    adult_fame_drift: float = 0.5  # yearly affinity points toward their own magic at full fame
    adult_inertia: float = 0.1             # pull back toward their affinity at graduation
    wealth_career_drift: float = 0.02  # yearly family-wealth change per unit of relative career success

    # --- metrics ---
    dominant_share: float = 0.25  # share of students above which a department is dominant
    struggling_share: float = 0.05  # share of students below which a department is struggling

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
            elif key == "stigma_mode":
                if value not in ("preset", "emergent"):
                    raise ValueError("stigma_mode must be 'preset' or 'emergent'")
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
