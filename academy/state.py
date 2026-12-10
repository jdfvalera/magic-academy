"""Agent state: students as parallel numpy arrays, teachers as small objects."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .constants import N_DEPTS


@dataclass
class Students:
    id: np.ndarray            # (N,) int
    year: np.ndarray          # (N,) academic year 1..4
    fails: np.ndarray         # (N,) int
    major: np.ndarray         # (N,) dept index
    mana: np.ndarray          # (N,)
    studious: np.ndarray      # (N,) 0..1
    sociable: np.ndarray      # (N,) 0..1
    wealth: np.ndarray        # (N,) 0..1
    prodigy: np.ndarray       # (N,) bool
    scholarship: np.ndarray   # (N,) bool
    baseline: np.ndarray      # (N, 8) innate affinity
    affinity: np.ndarray      # (N, 8)
    skill: np.ndarray         # (N, 8)
    stress: np.ndarray        # (N,) 0..1
    fame: np.ndarray          # (N,)
    mentor: np.ndarray        # (N,) teacher id, -1 if none
    elective: np.ndarray      # (N,) dept index of this term's elective, -1 if none
    lead_target: np.ndarray   # (N,) dept pulling them away, -1 if none
    lead_terms: np.ndarray    # (N,)
    admitted: np.ndarray      # (N,) calendar year admitted
    first_major: np.ndarray   # (N,)
    discoveries: np.ndarray   # (N,) int
    major_credits: np.ndarray     # (N,) major subjects passed in the current major
    elective_credits: np.ndarray  # (N,) electives taken (counts toward the degree's elective cap)
    elective_by: np.ndarray       # (N, 8) electives taken per magic (credited if they switch into it)
    credits_year: np.ndarray      # (N,) major subjects earned this year (lost if they fail the year)
    names: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.id)

    def arrays(self) -> dict[str, np.ndarray]:
        return {k: v for k, v in self.__dict__.items() if isinstance(v, np.ndarray)}

    def select(self, mask: np.ndarray) -> "Students":
        idx = np.flatnonzero(mask)
        return Students(**{k: v[idx] for k, v in self.arrays().items()},
                        names=[self.names[i] for i in idx])

    @staticmethod
    def concat(a: "Students", b: "Students") -> "Students":
        return Students(**{k: np.concatenate([v, getattr(b, k)]) for k, v in a.arrays().items()},
                        names=a.names + b.names)

    @staticmethod
    def new(n: int) -> "Students":
        z = lambda dt=float: np.zeros(n, dtype=dt)  # noqa: E731
        zz = lambda: np.zeros((n, N_DEPTS))  # noqa: E731
        return Students(
            id=z(int), year=np.ones(n, int), fails=z(int), major=z(int), mana=z(), studious=z(),
            sociable=z(), wealth=z(), prodigy=z(bool), scholarship=z(bool), baseline=zz(),
            affinity=zz(), skill=zz(), stress=z(), fame=z(), mentor=np.full(n, -1),
            elective=np.full(n, -1), lead_target=np.full(n, -1), lead_terms=z(int),
            admitted=z(int), first_major=z(int), discoveries=z(int), major_credits=z(int),
            elective_credits=z(int), elective_by=np.zeros((n, N_DEPTS), int), credits_year=z(int),
            names=[""] * n,
        )


@dataclass
class Teacher:
    id: int                   # person id
    name: str
    dept: int
    skill: float
    ability: float            # teaching ability 0..1
    charisma: float           # 0..1
    hired: int                # calendar year
    retire_at: int            # calendar year
    birth: int = 0
    renown: float = 0.0
    mentor_id: int = -1       # the teacher who mentored them as a student
    root: int = -1            # founder of their lineage
    generation: int = 0
    student_id: int = -1      # their id as a student (-1 for founders / outside hires)
    origin: str = "founder"   # founder | graduate | outside
