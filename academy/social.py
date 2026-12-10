"""v1 — social life (DESIGN §7). Friendship and rivalry are symmetric (N, N) weight matrices,
updated once per term with term-level probabilities."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .constants import N_DEPTS

if TYPE_CHECKING:
    from .sim import Academy


def _sym_uniform(rng: np.random.Generator, n: int) -> np.ndarray:
    u = np.triu(rng.random((n, n)), 1)
    u = u + u.T
    np.fill_diagonal(u, 1.0)
    return u


def contact(ac: "Academy") -> np.ndarray:
    """How much each pair of students sees each other this term (0–1)."""
    cfg, s = ac.cfg, ac.students
    same_major = s.major[:, None] == s.major[None, :]
    el = s.elective
    shared = ((el[:, None] == s.major[None, :]) | (s.major[:, None] == el[None, :])
              | ((el[:, None] == el[None, :]) & (el[:, None] >= 0)))
    same_year = s.year[:, None] == s.year[None, :]
    c = (cfg.contact_base + cfg.contact_major * same_major + cfg.contact_elective * shared
         + cfg.contact_year * same_year)
    c = np.clip(c, 0.0, 1.0)
    np.fill_diagonal(c, 0.0)
    return c


def update(ac: "Academy") -> None:
    cfg, s, rng = ac.cfg, ac.students, ac.rng
    n = len(s)
    if n < 2:
        return
    F, R = ac.F, ac.R
    C = contact(ac)
    eye = np.eye(n, dtype=bool)

    # --- friendships: form, strengthen with contact, fade without it
    A = (F > 0).astype(float)
    fof = np.minimum(A @ A, 3.0) / 3.0
    soc = 2.0 * np.sqrt(np.outer(s.sociable, s.sociable))
    p = cfg.friend_form_rate * (C + cfg.contact_fof * fof) * soc
    if cfg.enable_wealth:
        p *= np.exp(-cfg.homophily * np.abs(s.wealth[:, None] - s.wealth[None, :]))
    new = (_sym_uniform(rng, n) < p) & (F == 0) & ~eye
    existing = (F > 0) & ~new
    F = np.where(existing, F + cfg.friend_gain * C * (1 - F) - cfg.friend_decay * (1 - C) * F, F)
    F = np.where(new, cfg.friend_start, F)
    F[F < cfg.friend_min] = 0.0

    # --- rivalries: same major, same year, similar skill
    km = s.skill[np.arange(n), s.major]
    diff = np.abs(km[:, None] - km[None, :])
    peers = (s.major[:, None] == s.major[None, :]) & (s.year[:, None] == s.year[None, :]) & ~eye
    pr = cfg.rival_rate * np.clip(1 - diff / cfg.rival_skill_band, 0, 1) * peers
    new_r = (_sym_uniform(rng, n) < pr) & (R == 0)
    R = R * (1 - cfg.rival_decay)
    R[new_r] = 0.5
    R[R < 0.05] = 0.0
    F = np.where(new_r, F * 0.5, F)

    np.fill_diagonal(F, 0.0)
    np.fill_diagonal(R, 0.0)
    ac.F, ac.R = F, R


def friend_share(ac: "Academy") -> np.ndarray:
    """(N, 8): share of each student's friendship weight that sits in each department."""
    s = ac.students
    n = len(s)
    onehot = np.zeros((n, N_DEPTS))
    onehot[np.arange(n), s.major] = 1.0
    w = ac.F @ onehot
    tot = w.sum(axis=1, keepdims=True)
    return np.divide(w, tot, out=np.zeros_like(w), where=tot > 0)


def n_rivals(ac: "Academy") -> np.ndarray:
    return np.minimum((ac.R > 0).sum(axis=1), 3)


def add_rivalry(ac: "Academy", i: int, j: int) -> None:
    ac.R[i, j] = ac.R[j, i] = max(ac.R[i, j], 0.6)
