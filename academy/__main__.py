"""Command line entry point.

    python -m academy run [config.toml] [--seed N] [--years N] [--set key=value ...] [--name NAME]
    python -m academy sweep experiments/<file>.toml [--workers N] [--no-plots]
    python -m academy plot runs/<dir>
    python -m academy view [runs/single/<run>] [--person NAME|ID] [--from Y --to Y]
    python -m academy follow NAME|ID [--run DIR] [--heir child|protege] [--generations N]
    python -m academy notable [--run DIR]
    python -m academy settings [--update-readme]
"""

from __future__ import annotations

import argparse
import json
import secrets
import tomllib
import webbrowser
from pathlib import Path

from .config import load_config


def _parse_value(text: str):
    try:
        return tomllib.loads(f"v = {text}")["v"]
    except tomllib.TOMLDecodeError:
        return text


def _file_sets_seed(path) -> bool:
    """Does a config file pin the seed (top level or under [settings])?"""
    if not path:
        return False
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return "seed" in data or "seed" in data.get("settings", {})


def _parse_sets(pairs: list[str]) -> dict:
    out = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--set expects key=value, got {pair!r}")
        k, v = pair.split("=", 1)
        out[k.strip()] = _parse_value(v.strip())
    return out


def cmd_run(args) -> None:
    from .plots import plot_run
    from .runner import run_one

    overrides = _parse_sets(args.set)
    if args.seed is not None:
        overrides["seed"] = args.seed
    random_seed = "seed" not in overrides and not _file_sets_seed(args.config)
    if random_seed:  # no seed anywhere → a fresh history every time
        overrides["seed"] = secrets.randbelow(1_000_000)
    if args.years is not None:
        overrides["years"] = args.years
    overrides.setdefault("save_snapshots", not args.no_viewer)
    cfg = load_config(args.config, overrides)
    if random_seed:
        print(f"Random seed: {cfg.seed}  (re-run this exact history with --seed {cfg.seed})")
    name = args.name or (Path(args.config).stem if args.config else "baseline") + f"__seed={cfg.seed}"
    out = Path(args.out) / name
    summary = run_one(cfg, out, name)
    png = plot_run(out)
    if args.summary:   # outcomes are spoilers, so only on request
        print(json.dumps(summary, indent=2))
    print(f"\nChronicle: {out / 'chronicle.md'}   (spoilers: the whole history)\n"
          f"Chart:     {png}   (spoilers)")
    if cfg.save_snapshots:
        from .viewer import build_viewer

        html = build_viewer(out)
        print(f"Viewer:    {html}")
        if args.open:
            webbrowser.open(html.resolve().as_uri())


def cmd_sweep(args) -> None:
    from .runner import run_sweep, setting_table

    df = run_sweep(args.experiment, workers=args.workers)
    print()
    print(setting_table(df).to_string())
    if not args.no_plots:
        from .plots import plot_sweep
        from .runner import plan_sweep

        out_root, _ = plan_sweep(args.experiment)
        for p in plot_sweep(out_root):
            print(f"Chart: {p}")


def _run_dir(arg):
    from .follow import latest_run

    return Path(arg) if arg else latest_run()


def cmd_view(args) -> None:
    from .viewer import build_viewer

    args.dir = args.dir or args.run_opt
    focus = None
    if args.person:
        from .follow import History

        h = History(_run_dir(args.dir))
        pid = h.find(args.person)
        focus = h.chain(pid, args.generations, args.heir)
    html = build_viewer(_run_dir(args.dir), focus=focus, start=args.start, end=args.end)
    print(f"Viewer: {html}")
    if not args.no_open:
        webbrowser.open(html.resolve().as_uri())


def cmd_follow(args) -> None:
    from .follow import follow

    run_dir = _run_dir(args.run)
    out, chain, h = follow(run_dir, args.who, args.generations, args.heir)
    for i, pid in enumerate(chain):
        r = h.p(pid)
        what = r["major"] if isinstance(r["major"], str) else (r["teacher_dept"] or "never attended")
        print(f"{'  ' * i}{'└─ ' if i else ''}{h.name(pid)} [{pid}]  {h.lifespan(pid)}  {what}")
    print(f"\nBiography: {out}")
    if not args.no_viewer and (run_dir / "snapshots.npz").exists():
        from .viewer import build_viewer

        html = build_viewer(run_dir, focus=chain, out_name=f"follow/{out.stem}.html")
        print(f"Viewer:    {html}")
        if args.open:
            webbrowser.open(html.resolve().as_uri())


def cmd_settings(args) -> None:
    from .settings_doc import settings_markdown, update_readme

    if args.update_readme:
        changed = update_readme("README.md")
        print("README.md settings reference " + ("updated." if changed else "already up to date."))
    else:
        print(settings_markdown())


def cmd_notable(args) -> None:
    from .follow import notable

    print(notable(_run_dir(args.run), args.limit))


def cmd_plot(args) -> None:
    from .plots import plot_run, plot_sweep

    d = Path(args.dir)
    if (d / "summary.csv").exists():
        for p in plot_sweep(d):
            print(f"Chart: {p}")
    elif (d / "yearly.csv").exists():
        print(f"Chart: {plot_run(d)}")
    else:
        raise SystemExit(f"{d} has neither summary.csv (sweep) nor yearly.csv (run)")


def main() -> None:
    p = argparse.ArgumentParser(prog="academy", description="Magic Academy simulation")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run one simulation")
    r.add_argument("config", nargs="?", help="TOML config (defaults used if omitted)")
    r.add_argument("--seed", type=int,
                   help="same seed + same settings = same history (default: a random seed, printed)")
    r.add_argument("--years", type=int)
    r.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help='override a setting, e.g. --set w_prestige=2 --set stigma.Necromancy=0')
    r.add_argument("--name", help="run folder name")
    r.add_argument("--out", default="runs/single")
    r.add_argument("--no-viewer", action="store_true", help="skip snapshots and the browser viewer")
    r.add_argument("--open", action="store_true", help="open the viewer in your browser when done")
    r.add_argument("--summary", action="store_true", help="print the run's outcome metrics (spoilers)")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("sweep", help="run a grid of settings × seeds in parallel")
    s.add_argument("experiment", help="experiment TOML (see experiments/)")
    s.add_argument("--workers", type=int)
    s.add_argument("--no-plots", action="store_true")
    s.set_defaults(func=cmd_sweep)

    pl = sub.add_parser("plot", help="(re)draw charts for a run or sweep folder")
    pl.add_argument("dir")
    pl.set_defaults(func=cmd_plot)

    v = sub.add_parser("view", help="build and open the browser viewer for a single run")
    v.add_argument("dir", nargs="?", help="run folder (default: most recent run)")
    v.add_argument("--run", dest="run_opt", help="run folder (same as the positional argument)")
    v.add_argument("--person", help="start in follow mode on this person (name or id)")
    v.add_argument("--heir", choices=["child", "protege"], default="child")
    v.add_argument("--generations", type=int, default=5)
    v.add_argument("--from", dest="start", type=int, help="first year to include")
    v.add_argument("--to", dest="end", type=int, help="last year to include")
    v.add_argument("--no-open", action="store_true")
    v.set_defaults(func=cmd_view)

    f = sub.add_parser("follow", help="biography + family & mentor trees, continuing with heirs")
    f.add_argument("who", help="a name (or part of one) or a person id")
    f.add_argument("--run", help="run folder (default: most recent run)")
    f.add_argument("--heir", choices=["child", "protege"], default="child",
                   help="who to follow next: children first (default) or protégés first")
    f.add_argument("--generations", type=int, default=5, help="how many lives to follow")
    f.add_argument("--no-viewer", action="store_true")
    f.add_argument("--open", action="store_true", help="open the follow viewer when done")
    f.set_defaults(func=cmd_follow)

    nb = sub.add_parser("notable", help="people worth following")
    nb.add_argument("--run", help="run folder (default: most recent run)")
    nb.add_argument("--limit", type=int, default=10)
    nb.set_defaults(func=cmd_notable)

    st = sub.add_parser("settings", help="print every setting with its default and meaning (Markdown)")
    st.add_argument("--update-readme", action="store_true", help="refresh the reference in README.md")
    st.set_defaults(func=cmd_settings)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
