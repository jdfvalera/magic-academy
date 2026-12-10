"""The registry of everyone who ever existed in a run (students, teachers, alumni, children).

Person id = row index. Columns are growable numpy arrays; names live in Python lists.
Founders and outside teachers are people too, so every teacher id is a person id.
"""

from __future__ import annotations

import numpy as np

ORIGINS = ["outsider", "legacy", "child", "founder", "outside_teacher", "grandchild"]
ORIGIN = {name: i for i, name in enumerate(ORIGINS)}
LEFT_REASONS = ["", "graduated", "expelled", "dropout", "died", "unfinished"]
LEFT = {name: i for i, name in enumerate(LEFT_REASONS)}

# column name → (dtype, fill value)
_COLUMNS = {
    "birth": (np.int32, 0),
    "death": (np.int32, -1),
    "origin": (np.int8, 0),
    "parent1": (np.int32, -1),
    "parent2": (np.int32, -1),          # -2 = an untracked outsider
    "spouse": (np.int32, -1),           # -2 = an untracked outsider
    "married": (np.int32, -1),          # year
    "generation": (np.int16, 0),        # 0 = first of their family at the academy
    "mana": (np.float32, 0),
    "wealth": (np.float32, 0),
    "prodigy": (np.bool_, False),
    "admitted": (np.int32, -1),
    "first_major": (np.int8, -1),
    "major": (np.int8, -1),
    "left": (np.int32, -1),             # year they left the academy as a student
    "left_reason": (np.int8, 0),
    "master": (np.bool_, False),
    "skill": (np.float32, 0),           # major skill when they left
    "mentor": (np.int32, -1),           # teacher (person id) who mentored them
    "teacher_dept": (np.int8, -1),
    "hired": (np.int32, -1),
    "retired": (np.int32, -1),
    "head_years": (np.int16, 0),
    "teacher_root": (np.int32, -1),     # founder of their teaching lineage
    "teacher_gen": (np.int16, -1),
    "fame": (np.float32, 0),
    "discoveries": (np.int16, 0),
    "career": (np.float32, 0),          # cumulative career success
    "n_children": (np.int16, 0),
    "n_children_admitted": (np.int16, 0),
    "legacy": (np.bool_, False),        # applied as a child of alumni
    "house": (np.int32, -1),            # family line: a surname as inherited, unique per origin
}


class People:
    def __init__(self, capacity: int = 4096):
        self.n = 0
        self.cap = capacity
        self.cols = {k: np.full(capacity, fill, dtype=dt) for k, (dt, fill) in _COLUMNS.items()}
        self.given: list[str] = []
        self.surname: list[str] = []
        self.suffix: list[str] = []
        self._name_count: dict[tuple[str, int], int] = {}
        self.next_house = 0

    def __getattr__(self, key: str) -> np.ndarray:
        cols = self.__dict__.get("cols")
        if cols is not None and key in cols:
            return cols[key][: self.n]
        raise AttributeError(key)

    def _grow(self, need: int) -> None:
        if need <= self.cap:
            return
        new_cap = max(need, self.cap * 2)
        for k, (dt, fill) in _COLUMNS.items():
            arr = np.full(new_cap, fill, dtype=dt)
            arr[: self.cap] = self.cols[k]
            self.cols[k] = arr
        self.cap = new_cap

    def new_houses(self, k: int) -> np.ndarray:
        h = np.arange(self.next_house, self.next_house + k)
        self.next_house += k
        return h

    def add(self, given: list[str], surname: list[str], house=None, **fields) -> np.ndarray:
        """Register k new people; returns their ids. Without `house`, each starts a new family line."""
        k = len(given)
        self._grow(self.n + k)
        ids = np.arange(self.n, self.n + k)
        houses = self.new_houses(k) if house is None else np.broadcast_to(np.asarray(house), (k,))
        self.cols["house"][self.n:self.n + k] = houses
        for key, val in fields.items():
            self.cols[key][self.n:self.n + k] = val
        for g, s, h in zip(given, surname, houses):
            c = self._name_count.get((g, int(h)), 0) + 1   # "II", "III" only within a family line
            self._name_count[(g, int(h))] = c
            self.given.append(g)
            self.surname.append(s)
            self.suffix.append(_roman(c) if c > 1 else "")
        self.n += k
        return ids

    def set(self, ids, **fields) -> None:
        for key, val in fields.items():
            self.cols[key][ids] = val

    def name(self, pid: int) -> str:
        if pid < 0 or pid >= self.n:
            return "an outsider" if pid == -2 else "?"
        sfx = self.suffix[pid]
        return f"{self.given[pid]} {self.surname[pid]}" + (f" {sfx}" if sfx else "")

    def names(self, ids) -> list[str]:
        return [self.name(int(i)) for i in ids]


def _roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
            (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, sym in vals:
        while n >= v:
            out += sym
            n -= v
    return out
