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

## Agents and their traits

Everyone who ever lives in a run is a person with a birth year and a permanent id. People play
different roles over a lifetime: child → student → alumnus (and maybe teacher) → death.
Defaults below; every number is a setting in [`academy/config.py`](academy/config.py).

### Students

| Trait | Range · where it comes from | What it does |
|---|---|---|
| **Mana** | 0–100. Outsiders: normal(50, 15), and at least 30 to be admitted. Children: half their parents' average, half a fresh draw, plus noise | Raw magical power. **Caps skill** (skill can never pass mana) and boosts dueling power, discoveries and accident risk |
| **Affinity** (one bar per magic) | 0–100. A base level (~35) plus 1–2 favorite magics (+~30), with some spilling to cousin magics. Children inherit half from their parents' affinity at conception, half fresh | How drawn they are to each magic. **Top affinity = major**; near-ties are settled by prestige, friends and family. Shifts every term (success, friends, teachers, prestige, stigma, big events); a strong enough lead in another magic for a full term makes them **switch majors** |
| **Skill** (one per magic) | 0 to mana, earned | What they've actually learned, through classes, electives, tutoring, mentors and rivals. Decides exams, mastery (≥ 65 at graduation), tournament selection and discoveries |
| **Studiousness** | 0–1, Beta(2, 2) | Learning speed, chance of taking an elective, chance of discovering spells; becomes teaching ability if hired |
| **Sociability** | 0–1, Beta(2, 2) | How many friends they make and how much friends sway their affinity and electives; becomes charisma if hired |
| **Family wealth** | 0–1, skewed toward poor, Beta(2, 5). Children inherit their parents' wealth with some drift | Over 0.6 buys **private tutoring**; poor students struggle with **material costs** (Conjuration, Necromancy) and **drop out** more; rich families push toward prestigious magics, poor families toward magics with job demand; friends tend to have similar wealth |
| **Scholarship** | 3 per year, to the highest-mana poor applicants (wealth ≤ 0.3) | Waives material costs and money stress; much lower dropout risk |
| **Prodigy** | 1% of admitted outsiders, 0.1% of alumni children. Mana 95–100, affinity 80–95 for **every** magic | Nearly tied between all magics, so their choice is decided socially. Always admitted |
| **Stress** | 0–1 | Rises from failed exams, rivals, money trouble and injuries; eases 30% each term. Slows learning and drives dropout |
| **Fame** | 0 and up | From tournament selection, duel wins and discoveries. Boosts their career after graduation |
| **Relationships** | friendship and rivalry ties, a mentor, a major, an elective | Friends pull affinity and electives; rivals push skill up but add stress; a mentor speeds learning and anchors them to their major |

### Teachers

| Trait | Range · where it comes from | What it does |
|---|---|---|
| **Teaching ability** | 0–1. Founders 0.4–0.7; graduates start at 0.25 + 0.3 × studiousness; grows every year | How fast their students learn (lower when classes are crowded) |
| **Charisma** | 0–1. Graduates: half their sociability, half luck | **Inspires** students toward their magic, including students taking it as an elective; sways newcomers at open day |
| **Renown** | 0 and up | Grows with years of teaching, protégés who become masters or teachers, discoveries and tournament wins. **The most renowned teacher heads the department**: they pick tournament champions and hire, favoring their own lineage. Halved if caught playing favorites |
| **Lineage** | mentor → founder of the line, generation | Teaching dynasties: who taught whom, across generations |
| **Origin** | founder, academy graduate, or wandering master (an outside hire for a vacancy) | |
| **Retirement** | at age 62–72, or they die in office | A head's retirement can start a department's decline |

### Alumni (adult life, families layer)

| Trait | What it does |
|---|---|
| **Career success** | Every year: skill × job-market value of their magic × luck × fame. Builds a lifetime career and slowly moves their wealth |
| **Adult affinity** | Keeps drifting. Success in their magic strengthens it; the era's prestige, stigma, job demand and scandals shift all magics. This is what their children inherit |
| **Marriage** | Between ages 20 and 40. 30% marry a fellow alumnus (often a school friend), the rest an outsider |
| **Children** | About 2.2 per couple, up to age 42 |
| **Lifespan** | Median about 75 (age-based mortality) |

### Children of alumni

| Trait | Where it comes from |
|---|---|
| **Mana, affinity, wealth** | Inherited as above, mixed with fresh randomness so diversity never fully collapses |
| **Surname and house** | From a random parent (or the more famous one, with `surname_rule = "famous"`). Each family line keeps a unique house id; repeated names within a house get "II", "III" |
| **Family magic** | Their alumni parents' majors: +8 toward each at major choice |
| **Applying** | At 16, 40% of children with enough mana apply (prodigies always do). They compete with outsiders for the 50 seats (+5 entrance bonus); those who don't get in become leaves of the family tree |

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
