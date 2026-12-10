"""Charts for single runs and sweeps (static PNGs via matplotlib)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .constants import COLORS, DEPARTMENTS  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
GRID = "#e4e3df"
BLUES = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "text.color": INK,
    "xtick.color": INK_2, "ytick.color": INK_2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "legend.frameon": False,
})


def _shares(yearly: pd.DataFrame) -> pd.DataFrame:
    return yearly.pivot(index="year", columns="dept", values="share")[DEPARTMENTS]


def _stack(ax, shares: pd.DataFrame, labels: bool = True) -> None:
    years = shares.index.to_numpy()
    ax.stackplot(years, shares.T.to_numpy(), colors=[COLORS[d] for d in DEPARTMENTS],
                 edgecolor=SURFACE, linewidth=0.8)
    ax.set_xlim(years.min(), years.max())
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.grid(False)
    if labels:  # direct labels at the right edge, nudged apart so they never collide
        last = shares.iloc[-1]
        centers = last.cumsum() - last / 2
        min_gap = 0.075
        prev = -1.0
        for d in DEPARTMENTS:
            if last[d] < 0.02:
                continue
            y = max(centers[d], prev + min_gap)
            ax.annotate(d, (1.01, y), xycoords=("axes fraction", "data"),
                        va="center", fontsize=7, color=INK_2, annotation_clip=False)
            prev = y


def _legend(fig, **kw) -> None:
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[d]) for d in DEPARTMENTS]
    fig.legend(handles, DEPARTMENTS, ncol=8, loc="upper center", fontsize=8,
               handlelength=1.0, columnspacing=1.2, **kw)


# ------------------------------------------------------------ single run
def plot_run(run_dir: str | Path) -> Path:
    run_dir = Path(run_dir)
    yearly = pd.read_csv(run_dir / "yearly.csv")
    shares = _shares(yearly)
    panels = [("prestige", "prestige"), ("stigma", "stigma"), ("faculty", "teachers")]
    if "demand" in yearly and yearly["demand"].nunique() > 1:
        panels.append(("demand", "job demand"))

    annual = pd.read_csv(run_dir / "annual.csv") if (run_dir / "annual.csv").exists() else None
    if annual is not None and annual["legacy_share"].max() > 0:
        panels.append(("legacy_share", "legacy share"))
    k = len(panels)
    fig, axes = plt.subplots(1 + k, 1, figsize=(10, 5 + 1.5 * k), height_ratios=[3] + [1.2] * k,
                             sharex=True)
    fig.subplots_adjust(top=1 - 0.75 / (5 + 1.5 * k), bottom=0.06, right=0.86, hspace=0.14)
    _legend(fig, bbox_to_anchor=(0.5, 1 - 0.25 / (5 + 1.5 * k)))
    fig.suptitle(f"{run_dir.name}", y=0.995, fontweight="bold")
    _stack(axes[0], shares)
    axes[0].set_ylabel("share of majors")
    for ax, (col, label) in zip(axes[1:], panels):
        if col == "legacy_share":  # one academy-wide series: share of newcomers who are alumni children
            ax.plot(annual["year"], annual["legacy_share"], color=INK_2, linewidth=1.5)
            ax.set_ylim(0, 1)
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        else:
            wide = yearly.pivot(index="year", columns="dept", values=col)[DEPARTMENTS]
            for d in DEPARTMENTS:
                ax.plot(wide.index, wide[d], color=COLORS[d], linewidth=1.5)
        ax.set_ylabel(label)
    axes[-1].set_xlabel("year")
    out = run_dir / "shares.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


# ----------------------------------------------------------------- sweeps
def _load_sweep(sweep_dir: Path) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    summary = pd.read_csv(sweep_dir / "summary.csv")
    yearly = {}
    for run in summary["run"]:
        yearly[run] = pd.read_csv(sweep_dir / run / "yearly.csv")
    return summary, yearly


def plot_sweep(sweep_dir: str | Path, max_seeds: int = 3) -> list[Path]:
    sweep_dir = Path(sweep_dir)
    summary, yearly = _load_sweep(sweep_dir)
    order = ["setting_order", "seed"] if "setting_order" in summary else ["setting", "seed"]
    settings = list(dict.fromkeys(summary.sort_values(order)["setting"]))
    outs = [_plot_grid(sweep_dir, summary, yearly, settings, max_seeds),
            _plot_diversity(sweep_dir, summary, yearly, settings),
            _plot_heatmap(sweep_dir, summary, settings)]
    return outs


def _plot_grid(sweep_dir, summary, yearly, settings, max_seeds) -> Path:
    """Small multiples: one row per setting, one column per seed."""
    seeds = sorted(summary["seed"].unique())[:max_seeds]
    nr, nc = len(settings), len(seeds)
    fig, axes = plt.subplots(nr, nc, figsize=(3.6 * nc + 1.6, 1.9 * nr + 1.0),
                             sharex=True, sharey=True, squeeze=False)
    h = 1.9 * nr + 1.0
    fig.subplots_adjust(top=1 - 0.75 / h, bottom=0.55 / h, left=0.08, right=0.88,
                        hspace=0.45, wspace=0.08)
    _legend(fig, bbox_to_anchor=(0.5, 1.0))
    for i, setting in enumerate(settings):
        for j, seed in enumerate(seeds):
            ax = axes[i, j]
            row = summary[(summary.setting == setting) & (summary.seed == seed)]
            if row.empty:
                ax.axis("off")
                continue
            _stack(ax, _shares(yearly[row.iloc[0]["run"]]), labels=(j == nc - 1))
            ax.set_title(f"{setting}  ·  seed {seed}", fontsize=8, loc="left")
    for ax in axes[-1]:
        ax.set_xlabel("year")
    out = sweep_dir / "shares_grid.png"
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return out


def _effective(yearly: pd.DataFrame) -> pd.Series:
    p = _shares(yearly).clip(lower=1e-12)
    return np.exp(-(p * np.log(p)).sum(axis=1))


def _plot_diversity(sweep_dir, summary, yearly, settings) -> Path:
    """Effective number of departments over time; mean across seeds with min–max band."""
    many = len(settings) > 8
    if many:  # too many settings for distinct colors → one panel each
        nc = 3
        nr = int(np.ceil(len(settings) / nc))
        fig, axes = plt.subplots(nr, nc, figsize=(11, 2.2 * nr + 0.6), sharex=True, sharey=True,
                                 squeeze=False)
        axes = axes.ravel()
    else:
        fig, ax = plt.subplots(figsize=(10, 4.5))
    palette = list(COLORS.values())
    for k, setting in enumerate(settings):
        runs = summary[summary.setting == setting]["run"]
        curves = pd.concat([_effective(yearly[r]) for r in runs], axis=1)
        mean, lo, hi = curves.mean(axis=1), curves.min(axis=1), curves.max(axis=1)
        a = axes[k] if many else ax
        color = palette[0] if many else palette[k]
        a.fill_between(mean.index, lo, hi, color=color, alpha=0.15, linewidth=0)
        a.plot(mean.index, mean, color=color, linewidth=2, label=setting)
        if many:
            a.set_title(setting, fontsize=8, loc="left")
    targets = axes[: len(settings)] if many else [ax]
    for a in targets:
        a.set_ylim(0, 8.3)
        a.axhline(8, color=INK_2, linewidth=0.8, linestyle=":")
    if many:
        for a in axes[len(settings):]:
            a.axis("off")
        fig.suptitle("Effective number of departments (8 = perfectly even, 1 = one department)",
                     fontweight="bold")
    else:
        ax.set_title("Effective number of departments (8 = perfectly even, 1 = one department)", loc="left")
        ax.set_xlabel("year")
        ax.legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    out = sweep_dir / "diversity.png"
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def _plot_heatmap(sweep_dir, summary, settings) -> Path:
    """Mean share per department over the last 20 years, averaged across seeds."""
    cols = [f"share_{d}" for d in DEPARTMENTS]
    m = summary.groupby("setting")[cols].mean().loc[settings].to_numpy()
    fig, ax = plt.subplots(figsize=(10, 0.5 * len(settings) + 1.6))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blues", BLUES)
    vmax = max(0.3, float(m.max()))
    ax.imshow(m, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
    ax.grid(False)
    ax.set_xticks(range(len(DEPARTMENTS)), DEPARTMENTS, rotation=0, fontsize=8)
    ax.set_yticks(range(len(settings)), settings, fontsize=8)
    ax.xaxis.tick_top()
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            v = m[i, j]
            ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=8,
                    color="white" if v / vmax > 0.55 else INK)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Mean share of majors, last 20 years (averaged over seeds)", loc="left", pad=24)
    fig.tight_layout()
    out = sweep_dir / "final_shares.png"
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out
