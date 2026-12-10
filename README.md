# Magic Academy

An agent-based simulation of a magic academy with 8 departments (the 8 classic schools of magic).
Students enroll, learn, befriend and rival each other, switch majors, graduate, teach, marry, have
children who apply in turn — and die. Nobody scripts which magic flourishes or which families rise.
The full ruleset is in [DESIGN.md](DESIGN.md).

**Layers** (each has an `enable_*` switch, so you can compare them):

| | Layer | What it adds |
|---|---|---|
| v0 | core | admissions, prodigies, major choice, learning & crowding, electives, affinity, switching, exams, prestige |
| v1 | `enable_social` | friendships, rivalries, friends' influence |
| v2 | `enable_teachers` | teaching ability, charisma, mentors, department heads, hiring, teaching lineages |
| v3 | `enable_wealth` | tutoring, material costs, scholarships, family pressure, dropout |
| v4 | `enable_tournament` | the yearly Interdepartmental Tournament and its duel matrix |
| v5 | `enable_world` | job demand, world events, alumni careers, market saturation |
| v6 | `enable_incidents` | spell discoveries, accidents, scandals |
| v6.5 | `enable_families` | lifespans, adult lives, marriage, children, inherited mana & affinity, legacy admissions |
| v7 | viewer | a browser viewer built around following one life, then their heirs |

## Setup

Python 3.11+ with numpy, pandas, matplotlib (SQLite is built in):

```bash
pip install numpy pandas matplotlib
```

Run everything from the repo root.

## Watch one academy

```bash
python -m academy run --seed 3 --open          # 150 years; opens the viewer when done
python -m academy run --years 1000 --seed 7     # a millennium (~20 s)
python -m academy run --set w_prestige=3 --set "stigma.Necromancy=0"
```

A run writes `runs/single/<name>/`:

| File | What it is |
|---|---|
| `viewer.html` | The browser viewer: campus, charts, chronicle, **follow mode** (open it directly; no server) |
| `chronicle.md` | The academy's history: eras, legends, great houses, then year by year (by decade for long runs) |
| `shares.png` | Share of students, prestige, teachers, job demand and legacy share over time |
| `academy.db` | SQLite: `people`, `events`, `event_people`, `yearly`, `annual` |
| `yearly.csv`, `annual.csv` | Per year × department metrics; academy-wide yearly numbers |
| `alumni.csv`, `teachers.csv`, `events.jsonl`, `summary.json`, `config.json` | Raw data |

## Follow a life

```bash
python -m academy notable                         # people worth following (latest run)
python -m academy follow "Ela Glenfell"           # or a person id
python -m academy follow 6 --heir protege --generations 8   # follow a teaching line instead
python -m academy view --person 85                # open the viewer already following someone
```

`follow` writes `follow/<id>_<name>.md` — a biography with a dated life timeline, a family tree
(★ = attended the academy), and a teaching lineage — then continues with an **heir** when they die
(a child who attended → another child → a protégé; `--heir protege` puts protégés first, and heirs
whose own line continues are preferred). It also builds a viewer for exactly those lives.

In the **viewer**, click any student or teacher (or search a name, or pick from "People worth
following"). The follow panel shows their status this year, their timeline (click an entry to jump
there), their family and teaching lineage (click anyone to follow them instead), and an heir picker.
With "continue with heir at death" on, playback hands off to the heir automatically. Their relatives
glow gold on campus. Long runs show a window of years (`--from` / `--to`).

## Compare many runs (sweeps)

An experiment file lists the settings to vary; every combination runs once per seed, in parallel:

```toml
# experiments/my_experiment.toml
[experiment]
name = "my_experiment"        # output folder: runs/my_experiment/
seeds = 3                     # runs per combination
base = "../configs/baseline.toml"

[settings]                    # fixed for every run
years = 150

[sweep]                       # every combination of these lists
w_prestige = [0.0, 2.0, 5.0]
"stigma.Necromancy" = [0.0, 0.8]   # per-department settings use quotes + a dot

[variants.no_families]        # optional named scenarios, crossed with the sweep
enable_families = false
```

```bash
python -m academy sweep experiments/my_experiment.toml
python -m academy plot runs/my_experiment          # redraw charts later
```

Output in `runs/<name>/`: `summary.csv` (one row per run: settings + outcome metrics),
`shares_grid.png` (share of students over time per setting × seed), `diversity.png` (effective
number of departments), `final_shares.png` (who ends up big), and each run's raw files.
Sweeps skip the database, snapshots and viewer to stay fast (~1–2 s per 150-year run).

### Included experiments

| File | Question |
|---|---|
| `layers.toml` | What does each layer (v0 → v6.5) change? |
| `rich_get_richer.toml` | Can prestige let one department take over, and can crowding stop it? |
| `necromancy_stigma.toml` | How much does stigma keep Necromancy small? |
| `loyalty.toml` | How easily do students switch, and does it matter? |
| `wealth_vs_talent.toml` | Does family wealth decide who masters magic more than talent? |
| `teachers.toml` | How much do charismatic teachers and favoritism shape what flourishes? |
| `world_events.toml` | Does a turbulent world prevent one magic from settling in? |
| `tournament.toml` | Why some magics win more titles despite a balanced duel matrix |
| `noble_houses.toml` | Does magic become hereditary? |
| `old_families.toml` | Do old families crowd out outsiders? (300 years) |
| `millennium.toml` | How many founding families survive 1000 years? (slow) |

## Settings

Every setting and its default lives in [`academy/config.py`](academy/config.py), grouped by the
DESIGN.md section it implements. Any of them can go in a config file, an experiment's
`[settings]` / `[sweep]` / `[variants.*]`, or `--set` on the command line. Unknown names are
rejected, so a typo fails loudly.

## Outcome metrics (per run, in `summary.csv`)

- **Flourishing:** `effective_depts_mean` (diversity: 8 = even, 1 = one department),
  `max_share_mean`, `leader_changes`, `years_with_dominant`, `extinctions`, `revivals`, `share_<Dept>`
- **Students:** `switches`, `masters`, `prodigies`, `dropouts`, `expelled`
- **Incidents & world:** `discoveries`, `hybrid_discoveries`, `serious_accidents`, `scandals`,
  `world_events`, `famous_alumni`, `tournament_top_titles`
- **Teachers:** `max_lineage_generation`, `largest_dynasty`, `outside_hires`
- **Wealth vs talent:** `master_rate_rich`, `master_rate_poor`, `wealth_master_corr`, `mana_master_corr`
- **Families:** `legacy_share_mean`/`_final`, `admitted_children_per_alumnus` (the branching
  number: < 1 outsiders persist, > 1 old families take over), `hereditary_major_rate` (12.5% = chance),
  `founding_houses_surviving`, `largest_house`, `mean_lifespan`

## Layout

```
academy/
  config.py        all settings (rule weights) with defaults
  constants.py     departments, cousin magics, duel matrix, colors
  sim.py           the engine: admissions, terms, exams, graduation, records
  social.py        v1 friendships & rivalries
  teachers.py      v2 teachers, mentors, heads, hiring, lineages
  tournament.py    v4 the Interdepartmental Tournament
  world.py         v5 job demand, world events, careers
  incidents.py     v6 discoveries, accidents, scandals
  families.py      v6.5 lifespans, adult lives, marriage, children, legacy applicants
  people.py        registry of everyone who ever lived (person id = row)
  database.py      SQLite output
  follow.py        biographies, family & mentor trees, heirs, notable people
  chronicle.py     event log → readable history
  viewer.py        builds viewer.html from viewer_template.html
  runner.py        single runs, sweeps, metrics
  plots.py         charts
configs/           scenario files
experiments/       sweep files
runs/              outputs (git-ignored)
```
