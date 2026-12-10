# Magic Academy

An agent-based simulation of a magic academy with 8 departments (the 8 classic schools of magic).
Students enroll, learn, befriend and rival each other, switch majors, graduate, teach, marry, have
children who apply in turn — and die. Nobody scripts which magic flourishes, which magic is feared,
or which families rise: it all emerges from simple rules interacting. The design rationale for every
rule is in [DESIGN.md](DESIGN.md).

**Contents:** [Quick start](#quick-start) · [How a year works](#how-a-year-works) ·
[The 8 magics](#the-8-magics) · [Agents and their traits](#agents-and-their-traits) ·
[The systems](#the-systems-layers) · [Stigma](#stigma-preset-or-emergent) ·
[The tournament & counter-spells](#the-tournament--counter-spells) ·
[Families & lineages](#families--lineages) · [Watching](#watching-viewer-follow-notable) ·
[Experiments](#compare-many-runs-sweeps) · [Findings so far](#findings-so-far) ·
[Metrics](#outcome-metrics) · [All settings](#all-settings) · [Layout](#code-layout)

---

## Quick start

Python 3.11+ with numpy, pandas, matplotlib (SQLite is built in):

```bash
pip install numpy pandas matplotlib
cd magic-academy                     # run everything from the repo root

python -m academy run --open                       # a new random history (150 years) + viewer
python -m academy run --seed 3 --open              # a specific history again
python -m academy run --years 1000                 # a millennium (~20 s)
python -m academy run --set stigma_mode=emergent   # change any setting
python -m academy run --summary                    # also print the outcome metrics (spoilers!)
```

**Seeds:** the same seed with the same settings replays the exact same history — every name,
marriage and duel. Without `--seed`, each run picks a random seed and prints it so you can come back.
Changing any setting (or the code) gives a different history even with the same seed. Sweeps always
use fixed seeds (0, 1, 2, …) so settings are compared fairly.

A run writes `runs/single/<name>/`:

| File | What it is |
|---|---|
| `viewer.html` | The browser viewer: campus, charts, chronicle, follow mode (open directly; no server) |
| `chronicle.md` | The history: eras, legends, great houses, stigma, then year by year (by decade for long runs) |
| `shares.png` | Share of students, prestige, stigma, teachers, job demand and legacy share over time |
| `academy.db` | SQLite: `people`, `events`, `event_people`, `yearly`, `annual` |
| `yearly.csv`, `annual.csv` | Per year × department metrics; academy-wide yearly numbers |
| `alumni.csv`, `teachers.csv`, `events.jsonl`, `summary.json`, `config.json` | Raw data |
| `snapshots.npz` | Per-term campus state (feeds the viewer) |

---

## How a year works

A tick is a week; a term is 15 weeks; a year is 2 terms. A degree is **16 major subjects** — 2 a
term, so normally 4 years — plus **up to 8 electives** (at most 1 a term). Switching majors or failing
a year means staying longer; anyone still short after 6 years leaves without finishing.

1. **The world** — world events begin or end; job demand shifts.
2. **Families** — people age and may die; alumni build careers, drift in affinity, marry and have
   children; children turning 16 decide whether to apply.
3. **Admissions** — 50 seats. Outsiders and children of alumni compete; each newcomer picks a major.
4. **Two terms**, each: mentors take protégés → students take 2 major subjects and maybe 1 elective
   (time split evenly between them) → friendships and rivalries form and fade → learning → subjects
   count toward the degree → spell discoveries (some are counter-spells) and accidents → affinities
   shift → stress, dropouts → major switches.
5. **End of year** — exams (graded on a curve; failing means that year's major subjects must be
   retaken; bribery and cheating happen) → the **Interdepartmental Tournament** → graduation (16 major
   subjects passed) and careers → teachers retire, die or are hired → prestige and stigma update → the
   year is recorded.

---

## The 8 magics

| Magic | Vibe | Material cost | Accident risk | Preset stigma | Beats | Loses to |
|---|---|---|---|---|---|---|
| **Abjuration** | Wards, shields | 0.1 | 0.2 | — | Evocation, Necromancy | Divination, Enchantment |
| **Conjuration** | Summoning, teleportation | **0.6** | 0.8 | — | Divination, Illusion | Evocation, Necromancy |
| **Divination** | Foresight, scrying | 0.1 | 0.2 | 0.15 | Illusion, Abjuration | Conjuration, Transmutation |
| **Enchantment** | Charm, mind influence | 0.1 | 0.2 | 0.4 | Abjuration, Transmutation | Evocation, Necromancy |
| **Evocation** | Fire, lightning, force | 0.3 | **1.0** | — | Conjuration, Enchantment | Abjuration, Illusion |
| **Illusion** | Deception, false senses | 0.1 | 0.2 | 0.15 | Evocation, Transmutation | Divination, Conjuration |
| **Necromancy** | Life, death, undeath | **0.6** | **1.0** | **0.8** | Enchantment, Conjuration | Abjuration, Transmutation |
| **Transmutation** | Reshaping matter | 0.3 | 0.5 | — | Divination, Necromancy | Enchantment, Illusion |

- **Cousin magics** (correlated affinities at birth, bonus hybrid discoveries): Enchantment–Illusion,
  Conjuration–Transmutation, Necromancy–Transmutation, Abjuration–Divination.
- **The duel matrix is balanced:** every magic beats 2, loses to 2, is even with 3. Counter-spells
  can temporarily erase a weakness ([below](#the-tournament--counter-spells)).
- **Material cost** burdens poorer students (unless on scholarship); **risk** drives accidents and
  duel injuries. These are the only built-in differences besides the preset stigma.

---

## Agents and their traits

Everyone who ever lives in a run is a person with a birth year and a permanent id, playing
different roles over a lifetime: child → student → alumnus (and maybe teacher) → death.

### Students

| Trait | Range · where it comes from | What it does |
|---|---|---|
| **Mana** | 0–100. Outsiders: normal(50, 15), at least 30 to be admitted. Children: half their parents' average, half a fresh draw, plus noise | Raw magical power. **Caps skill** (skill can never pass mana); boosts dueling, discoveries and accident risk |
| **Affinity** (one bar per magic) | 0–100. A base level (~35) plus 1–2 favorite magics (+~30), some spilling to cousin magics. Children inherit half from their parents' affinity at conception, half fresh | How drawn they are to each magic. **Top affinity = major** (near-ties settled by prestige, friends, family). Shifts every term (success, friends, teachers, prestige, stigma, big events); a strong enough lead in another magic for a full term makes them **switch** |
| **Skill** (one per magic) | 0 to mana, earned | What they've actually learned through their major subjects, electives, tutoring, mentors and rivals. Decides exams, mastery (≥ 65 at graduation), tournament selection, discoveries |
| **Subjects passed** | major subjects (16 to graduate) and electives (at most 8) | 2 major subjects a term, plus an elective in about as many terms as their studiousness (a 0.7-studious student takes one ~70% of terms). The elective is picked by weighted chance from their favorites (affinity, friends there, charismatic teachers, cost), so they explore. If they switch majors, only electives already taken in the new magic count toward it |
| **Studiousness** | 0–1, Beta(2, 2) | Learning speed, chance of taking an elective each term, chance of discovering spells; becomes teaching ability if hired |
| **Sociability** | 0–1, Beta(2, 2) | How many friends they make and how much friends sway their affinity and electives; becomes charisma if hired |
| **Family wealth** | 0–1, skewed toward poor, Beta(2, 5). Children inherit their parents' with drift | Over 0.6 buys **private tutoring**; poor students struggle with **material costs** and **drop out** more; rich families push toward prestigious magics, poor families toward magics with job demand; friends tend to share wealth |
| **Scholarship** | 3 per year, to the highest-mana poor applicants (wealth ≤ 0.3) | Waives material costs and money stress; much lower dropout risk |
| **Prodigy** | 1% of admitted outsiders, 0.1% of alumni children. Mana 95–100, affinity 80–95 in **every** magic | Nearly tied between all magics, so their choice is decided socially. Always admitted |
| **Stress** | 0–1 | Rises from failed exams, rivals, money trouble and injuries; eases 30% each term. Slows learning; drives dropout |
| **Fame** | 0 and up | From tournament selection, duel wins and discoveries. Boosts their career |
| **Relationships** | friendship and rivalry ties, a mentor, a major, an elective | Friends pull affinity and electives; rivals push skill up but add stress; a mentor speeds learning and anchors them to their major |

### Teachers

| Trait | Range · where it comes from | What it does |
|---|---|---|
| **Teaching ability** | 0–1. Founders 0.4–0.7; graduates start at 0.25 + 0.3 × studiousness; grows every year | How fast their students learn (lower when classes are crowded) |
| **Charisma** | 0–1. Graduates: half their sociability, half luck | **Inspires** students toward their magic, including elective students; sways newcomers at open day |
| **Renown** | 0 and up | Grows with years, protégés who become masters or teachers, discoveries and tournament wins. **The most renowned teacher heads the department**: picks tournament champions and hires, favoring their own lineage. Halved if caught playing favorites |
| **Lineage** | mentor → founder of the line, generation | Teaching dynasties: who taught whom, across generations |
| **Origin** | founder, academy graduate, or wandering master (outside hire) | |
| **Retirement** | at age 62–72, or they die in office | A head's departure can start a department's decline |

### Alumni (adult life)

| Trait | What it does |
|---|---|
| **Career success** | Every year: skill × job-market value of their magic × luck × fame. Builds a lifetime career and slowly moves their wealth |
| **Adult affinity** | Keeps drifting: success in their magic strengthens it; the era's prestige, stigma, job demand and scandals shift all magics. This is what their children inherit |
| **Marriage** | Ages 20–40. 30% marry a fellow alumnus (often a school friend), the rest an outsider |
| **Children** | About 2.2 per couple, up to age 42 |
| **Lifespan** | Median about 75 (age-based mortality) |

### Children of alumni

| Trait | Where it comes from |
|---|---|
| **Mana, affinity, wealth** | Inherited as above, mixed with fresh randomness so diversity never fully collapses |
| **Surname and house** | From a random parent (or the more famous one, `surname_rule = "famous"`). Each family line keeps a unique house id; repeated names within a house get "II", "III" |
| **Family magic** | Their alumni parents' majors: +8 toward each at major choice |
| **Applying** | At 16, children with enough mana apply with a chance that starts at 40% and rises with **family tradition**: +15 points per parent who attended, +5 per grandparent who attended, capped at 95% (prodigies always apply). They compete with outsiders for the 50 seats (+5 entrance bonus for children of alumni). Those who don't get in live on outside the academy; a child of alumni who stays out may still have children who apply |

---

## The systems (layers)

Each system can be switched off (`enable_* = false`) so you can see what it changes.

| | Layer | Key rules |
|---|---|---|
| v0 | **core** | Admissions, major choice, weekly learning (skill closes the gap to mana; **crowding** lowers teaching quality when a department has too many students per teacher), **2 major subjects + up to 1 elective a term**, affinity dynamics, switching (costs time), exams on a curve, graduation after 16 major subjects, **prestige** (memory of masters, titles, discoveries, famous alumni) |
| v1 | `enable_social` | Friendships form from contact (same major, shared classes, same year, friends of friends, similar wealth) and fade without it; **rivalries** between close classmates; friends pull affinity and electives |
| v2 | `enable_teachers` | Teaching ability and charisma; **mentorship**; the most renowned teacher is **head**; hiring top graduates (heads favor their own line); slots grow with enrollment; empty departments can hire a **wandering master** |
| v3 | `enable_wealth` | Tutoring, material costs, scholarships, family pressure (rich → prestige, poor → job demand), money stress, **dropout** |
| v4 | `enable_tournament` | The yearly **Interdepartmental Tournament** (below): glory, fame, spectators' affinity shifts, injuries, rivalries, **counter-spells** |
| v5 | `enable_world` | **Job demand** per magic, **world events** (war, plague, famine, trade boom, political intrigue, monster incursion, age of exploration, moral panic, royal patronage, and the rare **Long Night**), **market saturation** (a flood of graduates in one magic lowers each one's value), alumni careers and famous alumni |
| v6 | `enable_incidents` | **Spell discoveries** (pools get harder to mine, then slowly regrow; hybrid spells from two magics), **accidents**, **scandals** (bribery, cheating, forbidden magic, favoritism) |
| v6.5 | `enable_families` | Lifespans, adult lives, marriage, children with inherited mana/affinity/wealth, **legacy admissions**, houses, SQLite, follow mode |
| v7 | viewer | A browser viewer built around following one life, then their heirs |

---

## Stigma: preset or emergent

Stigma (0–1.5) makes newcomers avoid a magic (−20 affinity points at stigma 1 when choosing a
major), slowly lowers everyone's affinity for it, and makes forbidden-magic scandals likelier.

**Preset** (default, `stigma_mode = "preset"`): magics start with hand-picked stigma — Necromancy
0.8, Enchantment 0.4, Divination and Illusion 0.15, the rest 0 — and drift back toward it.

**Emergent** (`--set stigma_mode=emergent`): every magic starts at **0**. Stigma is created only by
what practitioners do and how the rest of the academy relates to them:

| Builds stigma | Erodes stigma |
|---|---|
| **Harm** by practitioners: serious accidents and tournament injuries (`accident_stigma`), and every scandal — cheating, bribery, favoritism, forbidden magic (`scandal_stigma`) | **Contact**: outsiders who have a friend in that magic, or take it as an elective |
| **Strangeness**: a magic few outsiders know becomes suspect (`strangeness`) | **Forgetting**: stigma fades back toward 0 (`stigma_reversion`) |
| **Class prejudice**: a magic practiced mostly by poorer students is looked down on (`class_prejudice`) | **Famous alumni** |

Feedback loops: stigma makes forbidden-magic scandals likelier (a self-fulfilling prophecy), and a
**moral panic** turns on whichever two magics are already most distrusted.

**Stigma can change for good (both modes).** Stigma drifts back toward a baseline, and big shifts move
that baseline: **usefulness breeds acceptance** (while world events make a magic needed, its stigma
falls for good), **The Long Night** (a rare world event: darkness falls and the realm turns to
Necromancy — or, in emergent mode, the most stigmatized magic — which is honored as the realm's savior
when it ends), versus **moral panics** and **forbidden-magic scandals**, which push it back up. Since
feared magics have more forbidden-magic scandals, fear can sustain itself — so some histories redeem
Necromancy and others never do. The chronicle marks when a
magic becomes **feared** (stigma ≥ 0.5) and when the fear **fades** (below 0.25).

```bash
python -m academy run --set stigma_mode=emergent --open
python -m academy sweep experiments/stigma_origins.toml     # preset vs emergent vs harm-only vs social-only
```

---

## The tournament & counter-spells

Every year each department head sends **3 champions** (normally their best students; sometimes a
favored protégé or rich student, which can become a scandal). A round-robin group stage → top 4 →
semifinals → final. A duel's power = skill × mana bonus × **matchup** (×1.3 with an edge, ×0.75
against a magic you're weak to); a duelist can use an elective magic that beats their opponent at
half power. The winner gains prestige, a temporary extra teaching slot, and a spectator effect
(everyone's affinity tilts toward the winning magic); upsets, injuries and new rivalries happen.

**Counter-spells:** magic keeps its inherent strengths and weaknesses, but 20% of spell discoveries
(`counter_spell_prob`) are counter-spells aimed at the matchup that has hurt that department most in
recent tournaments — turning a **weakness into an even match**, or **winning back an edge** that was
countered. A magic can never exceed its inherent advantages. Counters are **forgotten** over time
(2% a year, three times faster if the magic is struggling), restoring the original matchup.
Set `counter_spell_prob = 0` for fixed matchups.

---

## Families & lineages

- **Lifespans:** everyone has a birth year; mortality rises with age (median ~75). Teachers retire
  at 62–72 or die in office. Graduates live on as alumni; expelled students and dropouts are not
  followed as adults.
- **Marriage & children:** described in [Agents](#alumni-adult-life). Couples are abstract (no sexes
  modeled); widowed alumni can remarry.
- **Inheritance:** child mana and baseline affinity = `heritability` × parents (affinity measured at
  conception) + the rest a fresh random draw — the fresh part is essential, or diversity collapses.
- **Legacy admissions:** alumni children compete with outsiders on an entrance score
  (`entrance_mana_weight` × mana + `legacy_bonus` + luck). The key number is the **branching number**
  — admitted children per alumnus: below 1, outsiders persist; above 1, old families take over.
- **Family tradition:** a child's chance of applying starts at `child_apply_prob` (0.4) and rises by
  `tradition_parent` (0.15) for each parent who attended and `tradition_grandparent` (0.05) for each
  grandparent who attended, up to `max_apply_prob` (0.95). Established houses keep sending students;
  newer families apply less often.
- **Houses:** each family line has a unique house id (surnames can repeat, houses can't).
  `skip_generation` is on by default: a child of alumni who didn't get in may still have children
  who apply. People who never attend, and students who leave without graduating, still receive a
  lifespan, so they do not stay "alive" for centuries.
- **Long runs:** spell pools slowly regrow; everything goes to SQLite; the chronicle switches to one
  entry per decade over 150 years. A 1000-year run: ~12 s to simulate, ~20 s with all outputs,
  ~117,000 people, ~480 MB peak memory.

---

## Watching: viewer, follow, notable

```bash
python -m academy notable                          # people worth following (latest run)
python -m academy follow "Ela Glenfell"            # or a person id
python -m academy follow 6 --heir protege --generations 8   # follow a teaching line instead
python -m academy view --person 85                 # open the viewer already following someone
python -m academy view --from 400 --to 600         # choose which years the viewer covers
```

- **`follow`** writes `follow/<id>_<name>.md`: a biography with a dated life timeline, a family tree
  (★ = attended the academy), and a teaching lineage — then continues with an **heir** when they die
  (a child who attended → another child → a protégé; `--heir protege` puts protégés first; heirs who
  outlive them and whose own line continues are preferred). It also builds a viewer for those lives.
- **`notable`** lists prodigies, family founders, teaching dynasties, the most eventful lives and
  famous alumni, with ids to follow.
- **The viewer** (one HTML file, no server): campus map with the 8 halls, students as dots (size =
  skill) that walk between halls when they switch, teachers (◆ = head), friendship / rivalry /
  mentor lines; a share-of-students chart (click to jump), department table (students, teachers,
  prestige, stigma, demand, titles) and chronicle feed. **Follow mode:** click anyone, search a name,
  or pick from "People worth following" — the panel shows their status this year, a clickable life
  timeline, their family and teaching lineage (click anyone to follow them instead) and an heir
  picker. With "continue with heir at death", playback hands off to the heir automatically.
  **Prodigies are drawn as ★ stars.**
- **Magic stats:** clicking anyone shows their **skill and affinity in all 8 magics** (bars, with
  their mana cap marked), updating every term as they take classes — or, for graduates, as of
  their last term. Teachers also show teaching ability, charisma and renown.
- **Lineage rings:** rings mean one thing — lineage. When you follow someone, everyone in their
  **family line** (all descendants) gets a ring on campus — or their **teaching line** (protégés of
  protégés…), or both (choose in the follow panel). Following their heirs keeps the ring rooted on
  the person you chose, so you watch the whole line spread. **📌 Pin this ring** keeps a line ringed
  (in another color) while you follow someone else — up to 3 pinned lines to compare. The *Lineages
  on campus* card shows how many of each line are at the academy right now, how they're spread
  across departments (colored bar), and a chart of the line's presence over the whole window.
- **No spoilers by default.** You only see what has happened up to the current year: the share chart
  and lineage charts draw up to the playhead, a followed person's timeline, death year, spouse,
  children and heirs appear only once they happen, and search and "People worth following" only
  offer people alive so far (prodigies so far, current heads, this year's first-years). Tick
  **show the future (spoilers)** to see everything; the viewer remembers your choice. `run` prints no
  outcomes either (`--summary` does); `chronicle.md`, `shares.png` and `notable` are full of spoilers.
- Controls: Play/Pause (space), ◀ ▶ (arrow keys), timeline slider, speed 0.5×–8×. The viewer covers
  the whole run (a 1000-year run is ~30 MB); windows longer than 250 years use one frame per year.
  `--from` / `--to` pick a narrower window.

---

## Compare many runs (sweeps)

An experiment file lists settings to vary; every combination runs once per seed, in parallel:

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
`shares_grid.png`, `diversity.png` (effective number of departments), `final_shares.png`, and each
run's raw files. Sweeps skip the database, snapshots and viewer to stay fast (~1–2 s per 150-year run).

| Experiment | Question |
|---|---|
| `layers.toml` | What does each layer (v0 → v6.5) change? |
| `rich_get_richer.toml` | Can prestige let one department take over, and can crowding stop it? |
| `necromancy_stigma.toml` | How much does stigma keep Necromancy small? |
| `stigma_origins.toml` | Where does stigma come from when nothing starts stigmatized? |
| `loyalty.toml` | How easily do students switch, and does it matter? |
| `wealth_vs_talent.toml` | Does family wealth decide who masters magic more than talent? |
| `teachers.toml` | How much do charismatic teachers and favoritism shape what flourishes? |
| `world_events.toml` | Does a turbulent world, or a saturated job market, prevent one magic from taking over? |
| `tournament.toml` | Who wins titles, and do counter-spells help underdogs? |
| `noble_houses.toml` | Does magic become hereditary? |
| `old_families.toml` | Do old families crowd out outsiders? (300 years) |
| `millennium.toml` | How many founding families survive 1000 years? (slow) |

---

## Findings so far

From the experiments above (150 years, 4–6 seeds per setting unless noted; "diversity" = effective
number of departments, 8 = perfectly even, 1 = a single department). Re-run any experiment to check.

| Question | What happened |
|---|---|
| **What each layer does** | Diversity 7.6 (core) → 7.5 (social) → 7.4 (teachers) → 7.3 (wealth) → **6.9 (tournament)** → 6.5 (world) → 6.3 (incidents) → **4.1 (families)**. The largest department grows from 18% to 55% of students; the lead changes hands 54 → 6 times per run. Families are the biggest step toward dominance: old houses keep their magic in the family |
| **Courses & time to degree** | ~83% graduate in 4 years (90% with only the core layer); the rest take 5–6 years, mostly **switchers, who average ~5.9 years** against ~4.05 for everyone else. Graduates take ~4 of their 8 possible electives |
| **What keeps the academy plural** | **Job-market saturation.** Without it, one magic takes 69–76% of students and the lead rarely changes; world events alone don't prevent this (more frequent events lower diversity, 3.3 → 2.7). **Crowding** also holds prestige in check: with no crowding penalty, prestige gives one department 75–78% |
| **Loyalty** | Easier switching means *more* diversity (switch margin 5 → diversity 6.2–6.5; margin 30 → 2.3–2.7) — but also longer degrees (4.5 vs 4.1 years) and many more students leaving unfinished (~190–360 vs ~12–45 per run) |
| **Wealth vs talent** | **Talent wins.** Mana predicts mastery strongly (correlation ~0.60); wealth barely (~0–0.04). Without scholarships the rich master more often (12% vs 10%); with 10 scholarships a year poor students pull slightly ahead (12.6% vs 12.0%) |
| **Teachers** | At ordinary charisma, heads who favor their own line build larger dynasties (19 → 27 teachers). Very charismatic teachers plus favoritism concentrate students a little (diversity 4.3 → 4.0) |
| **Stigma origins** | Emergent stigma reaches about the preset's overall level (0.14 vs 0.17), but *who* becomes the outcast varies by history — often risky magics (Necromancy 0.22, Evocation 0.20, Conjuration 0.17 on average). Harm alone concentrates stigma more; strangeness and class prejudice alone create less |
| **Necromancy's stigma** | Lowers its share (3.3% with no stigma → 2.5% at 0.8, and 1.5% at 1.2) |
| **Counter-spells** | They **don't help underdogs**: discoveries come mostly from big, skilled departments, so the dominant magic erases its own weaknesses (top department's titles ~52 → ~63 of 150 with Necromancy stigmatized; ~46 → ~65 without) |
| **Hereditary magic** | Children follow a parent's magic **35%** of the time from family pressure alone, **59%** with inherited affinity at the default strength, and **65%** when inheritance is strong (12.5% would be chance). Inherited affinity is what lowers diversity (6.0 → 4.1 at the default apply rate) |
| **Old families** | The branching number stays below 1 (outsiders persist, legacy share about 38–45%) unless a big legacy bonus pushes it to **1.5** — then the academy closes: nearly 100% legacy, diversity ~2.4–3.0, and with the "famous parent's surname" rule **~32 founding houses survive 300 years**, the largest with ~185 members |
| **Founding families** | By default about **8 of the 200** founding families still send students after 150 years. After 1000 years, none of them do |
| **Family lines** | With skipped generations and family tradition, **40%** of first-generation lines still have a student at the academy after 50 years and **19%** after 150 (15% and 1.6% under the earlier rules). Legacy students are about 39% of later admissions, so outsiders still matter. The cost is a less plural academy: inherited majors let a few houses entrench their departments |
---

## Outcome metrics

Per run, in `summary.csv` (and `summary.json`):

- **Flourishing:** `effective_depts_mean` (diversity), `max_share_mean`, `max_share_peak`,
  `leader_changes`, `distinct_leaders`, `years_with_dominant`, `extinctions`, `revivals`,
  `final_leader`, `share_<Magic>` (last 20 years)
- **Students:** `switches`, `masters`, `prodigies`, `dropouts`, `expelled`, `unfinished`,
  `graduated_on_time` (share in ≤ 4 years), `mean_years_to_graduate`, `electives_per_graduate`
- **Incidents & world:** `discoveries`, `hybrid_discoveries`, `serious_accidents`, `scandals`,
  `world_events`, `famous_alumni`
- **Tournament:** `tournament_top_dept`, `tournament_top_titles`, `counter_spells`,
  `counters_forgotten`, `weaknesses_overcome_final`
- **Stigma:** `most_stigmatized`, `stigma_mean`, `stigma_max_mean`, `feared_episodes`, `stigma_<Magic>`
- **Teachers:** `max_lineage_generation`, `largest_dynasty`, `outside_hires`
- **Wealth vs talent:** `master_rate_rich`, `master_rate_poor`, `wealth_master_corr`, `mana_master_corr`
- **Families:** `legacy_share_mean` / `_final`, `admitted_children_per_alumnus` (branching number),
  `children_per_alumnus`, `hereditary_major_rate`, `founding_houses` / `_surviving`, `largest_house`,
  `mean_lifespan`

Per year × magic, in `yearly.csv`: students, share, intake (and legacy intake), electives, switches,
graduates, masters, failures, expulsions, dropouts, teachers and their ability, prestige, stigma,
familiarity, job demand and market value, discoveries, accidents, tournament titles, duel edges and
weaknesses, prodigies, friendships within the department.

---

## All settings

Every setting with its default, generated from [`academy/config.py`](academy/config.py) by
`python -m academy settings --update-readme`. Use any of them in a config file, an experiment's
`[settings]` / `[sweep]` / `[variants.*]`, or `--set name=value`. Per-magic settings use a dot:
`--set "stigma.Necromancy=0"`. Unknown names are rejected, so typos fail loudly.

<!-- settings:start -->
**Layers (DESIGN §14): switch whole systems on/off to compare them**

| Setting | Default | What it does |
|---|---|---|
| `enable_social` | true | v1 friendships, rivalries, friend influence |
| `enable_teachers` | true | v2 hiring, teaching ability, charisma, mentors, heads |
| `enable_wealth` | true | v3 tutoring, materials, scholarships, family pressure, dropout |
| `enable_tournament` | true | v4 yearly interdepartmental tournament |
| `enable_world` | true | v5 job demand, world events, alumni careers |
| `enable_incidents` | true | v6 spell discoveries, accidents, scandals |
| `enable_families` | true | v6.5 lifespans, adult lives, marriage, children, legacy admissions |
| `save_snapshots` | false | per-term state for the browser viewer (on for `run`) |

**Run**

| Setting | Default | What it does |
|---|---|---|
| `seed` | 0 | random-number seed: same seed + same settings = same history (`run` picks a random one if unset) |
| `years` | 150 | sweeps stay ~150; single runs can go to 1000 |

**Time (§1)**

| Setting | Default | What it does |
|---|---|---|
| `ticks_per_term` | 15 | weeks per term |
| `terms_per_year` | 2 | terms per year |

**Admissions (§3, §4.1)**

| Setting | Default | What it does |
|---|---|---|
| `students_per_year` | 50 | new students admitted each year (seats) |
| `min_mana` | 30 | minimum mana to be admitted |
| `prodigy_rate` | 0.01 | share of admitted students (outsiders) who are prodigies |
| `child_prodigy_rate` | 0.001 | chance a child born to alumni is a prodigy (families layer) |
| `mana_mean` | 50 | average mana of outside applicants |
| `mana_sd` | 15 | spread of applicants' mana |
| `affinity_base_mean` | 35 | base affinity for every magic before favorites |
| `affinity_base_sd` | 10 | spread of base affinity |
| `favorite_boost_mean` | 30 | each student has 1–2 favorite magics |
| `favorite_boost_sd` | 10 | spread of the favorite-magic boost |
| `second_favorite_prob` | 0.35 | chance of a second favorite magic (boost × 0.8) |
| `cousin_spill` | 0.4 | share of a favorite's boost that spills to its cousins |
| `n_scholarships` | 3 | per year, to high-mana students from poor families |
| `scholarship_max_wealth` | 0.3 | only students at or below this wealth can get a scholarship |
| `relative_prob` | 0.3 | newcomer has an alumni relative (needs alumni) |
| `w_relative` | 8 | points toward the relative's department |

**Major choice (§4.1)**

| Setting | Default | What it does |
|---|---|---|
| `w_prestige` | 0.5 | points per prestige point above the mean |
| `w_stigma` | 20 | points lost at stigma = 1 |
| `w_recruit` | 10 | points per unit of (best teacher charisma − 0.5) |
| `w_demand` | 10 | points per unit of job demand above 1 |
| `w_cost` | 30 | points lost at material cost 1 and wealth 0 |
| `w_family_prestige` | 0.4 | rich families: points per prestige point × wealth |
| `w_family_demand` | 15 | poor families: points per demand unit × (1 − wealth) |
| `near_tie_band` | 0.1 | departments within this share of the best score count as tied at major choice |
| `tie_temperature` | 4 | how randomly ties are broken (lower = always the top score) |

**Switching (§4.2)**

| Setting | Default | What it does |
|---|---|---|
| `switch_margin` | 15 | affinity points another magic must lead the major by before a switch |
| `switch_terms_required` | 1 | term-ends the lead must hold after first appearing |
| `switch_min_year` | 2 | earliest academic year a student may switch |
| `switch_max_year` | 3 | latest academic year a student may switch |

**Learning (§8.1, §8.2)**

| Setting | Default | What it does |
|---|---|---|
| `base_learning_rate` | 0.035 | weekly share of the gap to mana closed by a full-time student at quality 1 |
| `major_courses_per_term` | 2 | major subjects taken each term (time is split evenly between subjects) |
| `max_electives_per_term` | 1 | elective subjects allowed per term |
| `major_credits_to_graduate` | 16 | major subjects to pass to graduate (2 a term × 8 terms) |
| `max_elective_credits` | 8 | electives allowed over a whole degree |
| `max_years` | 6 | students still short of major subjects after this many years leave unfinished |
| `elective_temperature` | 8 | how adventurous elective picks are, in score points (0 = always the top choice) |
| `elective_friend_pull` | 20 | points toward friends' departments when picking electives |
| `faculty_per_dept` | 3 | starting faculty (fixed forever if teachers are off) |
| `teaching_ability` | 0.6 | used when teachers are off |
| `ideal_load` | 8 | student-hours per teacher before crowding hurts |
| `crowding_strength` | 1 | how sharply teaching quality falls when classes are over capacity |
| `untaught_quality` | 0.15 | teaching quality in a department with no teachers |
| `tutoring_threshold` | 0.6 | wealth above this buys private tutoring |
| `tutoring_bonus` | 0.3 | max learning boost from tutoring |
| `material_cost` | Conjuration 0.6, Evocation 0.3, Necromancy 0.6, Transmutation 0.3; others 0.1 | cost of each magic's materials (0–1); hurts poorer students unless on scholarship |
| `cost_learning_penalty` | 0.4 | learning lost at cost 1 and wealth 0 (no scholarship) |
| `stress_learning_penalty` | 0.3 | learning lost at stress 1 |

**Affinity dynamics, each term (§5)**

| Setting | Default | What it does |
|---|---|---|
| `eta_success` | 2 | affinity points per term per standard deviation of performance vs peers |
| `eta_prestige` | 0.02 | affinity points per term per prestige point above the mean |
| `eta_stigma` | 1 | affinity points lost per term at stigma 1 |
| `eta_inertia` | 0.1 | per-term pull of affinity back toward a student's innate baseline |
| `eta_friends` | 1.5 | points per term at sociability 1, all friends in one magic |
| `eta_teacher` | 2 | points per term per unit of (charisma − 0.5) |
| `eta_mentor` | 1 | points per term toward a protégé's major |
| `witness_shock` | 1 | everyone, toward a magic with a new discovery |
| `tournament_shock` | 1 | everyone, toward the tournament winner's magic |
| `upset_shock` | 0.5 | everyone, toward a magic that pulled off an upset |

**Social life (§7), updated each term**

| Setting | Default | What it does |
|---|---|---|
| `friend_form_rate` | 0.03 | base chance per term that two students in contact become friends |
| `contact_major` | 1 | contact between students of the same major |
| `contact_elective` | 0.6 | contact from sharing a class |
| `contact_year` | 0.3 | contact between students in the same year |
| `contact_base` | 0.02 | contact between any two students |
| `contact_fof` | 0.5 | friends of friends |
| `homophily` | 3 | wealth similarity in friendship (needs wealth layer) |
| `friend_start` | 0.3 | strength of a new friendship |
| `friend_gain` | 0.3 | how fast friendships strengthen with contact |
| `friend_decay` | 0.35 | how fast friendships fade without contact |
| `friend_min` | 0.05 | friendships weaker than this end |
| `rival_rate` | 0.04 | chance per term that close peers in the same major and year become rivals |
| `rival_skill_band` | 6 | skill gap (points) within which classmates can become rivals |
| `rival_decay` | 0.15 | how fast rivalries fade per term |
| `rival_bonus` | 0.08 | learning boost per rival (max 3) |
| `rival_stress` | 0.04 | stress per rival per term (max 3) |

**Teachers (§8.3, §8.4)**

| Setting | Default | What it does |
|---|---|---|
| `founder_ability_min` | 0.4 | lowest teaching ability of a founding teacher |
| `founder_ability_max` | 0.7 | highest teaching ability of a founding teacher |
| `ability_growth` | 0.04 | per year: ability += growth × (1 − ability) |
| `slots_base` | 2 | teaching slots every department has |
| `students_per_slot` | 20 | majors per extra teaching slot |
| `hire_min_skill` | 55 | minimum skill for a graduate to be hired |
| `max_hires_per_year` | 2 | most hires per department per year |
| `head_preference` | 10 | skill points of favor for the head's lineage |
| `outside_hire_prob` | 0.15 | a wandering master fills a vacancy no graduate can |
| `retire_min` | 25 | fewest years before retiring (families off) |
| `retire_max` | 35 | most years before retiring (families off) |
| `max_proteges` | 2 | most protégés a teacher mentors at once |
| `mentor_prob` | 0.3 | per term, a teacher with room takes a protégé |
| `mentor_bonus` | 0.25 | learning boost × mentor's teaching ability |

**Stress & dropout (§6, §8.5)**

| Setting | Default | What it does |
|---|---|---|
| `stress_decay` | 0.3 | share of stress that eases each term |
| `exam_fail_stress` | 0.4 | stress added by failing an exam |
| `money_stress` | 0.15 | per term × cost of major × (1 − wealth), no scholarship |
| `dropout_rate` | 0.25 | per term at stress 1 and wealth 0 |

**Exams & graduation (§8.5)**

| Setting | Default | What it does |
|---|---|---|
| `exam_noise_sd` | 5 | luck on exam day (skill points) |
| `exam_fail_frac` | 0.05 | bottom share of each year that fails |
| `max_fails` | 2 | failing this many times means expulsion |
| `master_threshold` | 65 | major skill at graduation needed to be called a master |

**Tournament (§9)**

| Setting | Default | What it does |
|---|---|---|
| `champions_per_dept` | 3 | duelists each department sends |
| `matchup_advantage` | 1.3 | duel power multiplier with an edge over the opponent's magic |
| `matchup_disadvantage` | 0.75 | duel power multiplier against a magic you are weak to |
| `counter_power` | 0.5 | elective magic used at this share of power |
| `duel_sharpness` | 3 | higher = skill matters more, fewer upsets |
| `tournament_glory` | 40 | winner; runner-up half, semifinalists a quarter |
| `slot_bonus_years` | 3 | winner gets +1 faculty slot for this many years |
| `favoritism_prob` | 0.1 | chance a head picks a protégé or rich student over a better one |
| `favoritism_caught` | 0.3 | chance that favoritism is exposed as a scandal |
| `duel_accident_rate` | 0.01 | chance per duel of a serious injury (× the winner's magic risk) |
| `counter_spell_prob` | 0.2 | chance a discovery is a counter-spell that gets a magic past a weakness (or wins back a lost edge); 0 = fixed matchups |
| `counter_forget` | 0.02 | yearly chance a counter-spell is forgotten (×3 if its magic struggles) |

**Reputation (§7)**

| Setting | Default | What it does |
|---|---|---|
| `prestige_memory` | 0.7 | share of last year's prestige kept each year |
| `prestige_per_master` | 10 | glory per master graduated (becomes prestige) |
| `discovery_glory` | 8 | glory per spell discovered |
| `scandal_glory` | 25 | glory lost per scandal |
| `stigma` | Divination 0.15, Enchantment 0.4, Illusion 0.15, Necromancy 0.8; others 0 | starting stigma per magic (preset mode) |
| `stigma_reversion` | 0.02 | yearly pull of stigma back toward its starting value |
| `stigma_mode` | "preset" | preset: start from `stigma` above; emergent: every magic starts at 0 and stigma comes only from what practitioners do (§7a) |
| `scandal_stigma` | 0.05 | emergent: stigma per scandal by a practitioner |
| `strangeness` | 0.05 | emergent: yearly stigma per unit of below-average familiarity |
| `class_prejudice` | 0.1 | emergent: yearly stigma per unit of practitioners' wealth below average |
| `stigma_feared` | 0.5 | chronicle: a magic becomes "feared" at this stigma… |
| `stigma_accepted` | 0.25 | …and is accepted again below this |

**Outside world (§10)**

| Setting | Default | What it does |
|---|---|---|
| `world_event_rate` | 0.12 | chance per year a new world event begins |
| `demand_acceptance` | 0.01 | "usefulness breeds acceptance": lasting yearly stigma drop per unit of world-event demand above 1 (also lowers the stigma baseline) |
| `long_night_weight` | 0.5 | how often The Long Night is picked vs other world events (others = 1) |
| `long_night_demand` | 1 | demand boost for the magic the realm turns to in The Long Night |
| `long_night_relief` | 0.2 | lasting stigma drop when that magic is honored as the realm's savior |
| `event_min_years` | 2 | shortest world event |
| `event_max_years` | 10 | longest world event |
| `market_window` | 10 | years of alumni competing for the same jobs |
| `saturation_strength` | 0.8 | how much a crowded job market lowers each graduate's value |
| `alumni_glory` | 4 | glory per unit of graduate career success |
| `famous_threshold` | 2.4 | career success that makes a famous alumnus |
| `famous_glory` | 20 | glory a famous alumnus brings their department |
| `famous_stigma_drop` | 0.05 | stigma removed when an alumnus becomes famous |
| `discovery_demand` | 0.1 | demand boost (fading) from a major discovery |

**Incidents (§11)**

| Setting | Default | What it does |
|---|---|---|
| `discovery_rate` | 0.12 | base chance per term that a strong student discovers a spell |
| `spell_pool` | 40 | discoveries get harder as a magic is explored |
| `hybrid_rate` | 0.05 | base chance per term of a hybrid (two-magic) discovery |
| `hybrid_min_skill` | 25 | skill needed in the second magic for hybrid discoveries |
| `cousin_synergy` | 2 | hybrid discovery multiplier for cousin magics |
| `accident_rate` | 0.02 | base chance per term of an accident (× risk × mana × lack of control) |
| `risk` | Conjuration 0.8, Evocation 1, Necromancy 1, Transmutation 0.5; others 0.2 | how dangerous each magic is to practice (accidents, duel injuries) |
| `serious_accident_prob` | 0.2 | share of accidents that are serious |
| `accident_stigma` | 0.02 | stigma added by a serious accident or duel injury |
| `bribery_rate` | 0.3 | chance a failing student bribes their way through (× wealth²) |
| `bribery_caught` | 0.25 | chance a bribe is discovered |
| `cheating_rate` | 0.15 | chance a failing student with a rival cheats |
| `cheating_caught` | 0.5 | chance cheating is discovered |
| `forbidden_rate` | 0.05 | yearly chance of a forbidden-magic scandal (× stigma × strong practitioners) |
| `spell_regen` | 0.01 | yearly share of each spell pool that "regrows" (long runs) |

**Families & lifespans (v6.5, DESIGN §11a)**

| Setting | Default | What it does |
|---|---|---|
| `entry_age` | 16 | age at which students enter the academy |
| `median_lifespan` | 75 | median age at death |
| `mortality_doubling` | 8 | years for the yearly death rate to double (Gompertz) |
| `retire_age_min` | 62 | teachers retire by age when families are on |
| `retire_age_max` | 72 | latest retirement age for teachers |
| `founder_age_min` | 30 | age of founding / outside teachers when they arrive |
| `founder_age_max` | 55 | oldest age of an arriving founder or wandering master |
| `marry_age_min` | 20 | youngest marrying age |
| `marry_age_max` | 40 | oldest age for a first marriage |
| `marriage_rate` | 0.12 | per year, for unmarried alumni in the age window |
| `p_alumni_spouse` | 0.3 | partner is a fellow alumnus (else an untracked outsider) |
| `friend_spouse_pref` | 0.6 | …and when so, chance they marry a school friend if one is free |
| `fertile_age_max` | 42 | couples have children until this age |
| `birth_rate` | 0.15 | per fertile couple per year (~2.2 children per couple) |
| `max_children` | 6 | most children per person |
| `mana_heritability` | 0.5 | child mana = h × parents' mean + (1 − h) × fresh draw (+ noise) |
| `mana_child_noise` | 8 | extra randomness in a child's mana |
| `affinity_heritability` | 0.5 | child baseline = h × parents (at conception) + (1 − h) × fresh draw |
| `wealth_inheritance_noise` | 0.08 | drift between parents' and child's family wealth |
| `surname_rule` | "random" | random / famous (the more famous parent's surname) |
| `child_apply_prob` | 0.4 | base chance an eligible child of the family applies to the academy |
| `tradition_parent` | 0.15 | family tradition: + apply chance per parent who attended the academy |
| `tradition_grandparent` | 0.05 | … and per grandparent who attended |
| `max_apply_prob` | 0.95 | cap on the apply chance |
| `legacy_bonus` | 5 | entrance-score points for children of alumni |
| `outsider_applicants` | 100 | outsiders applying each year (mana ≥ min_mana) |
| `entrance_mana_weight` | 0.3 | entrance score = weight × mana + legacy bonus + noise |
| `entrance_noise` | 8 | luck in the entrance score |
| `w_family_magic` | 8 | major-choice points toward each alumni parent's magic |
| `skip_generation` | true | non-admitted children of alumni may still have children who apply |
| `adult_career_drift` | 4 | yearly affinity points per unit of (career success / average − 1) |
| `adult_prestige_drift` | 0.02 | yearly adult affinity points per prestige point above the mean |
| `adult_stigma_drift` | 1 | yearly adult affinity points lost at stigma 1 |
| `adult_demand_drift` | 3 | yearly adult affinity points per unit of job demand above 1 |
| `adult_scandal_drift` | 2 | yearly adult affinity points lost per recent scandal in a magic |
| `adult_fame_drift` | 0.5 | yearly affinity points toward their own magic at full fame |
| `adult_inertia` | 0.1 | pull back toward their affinity at graduation |
| `wealth_career_drift` | 0.02 | yearly family-wealth change per unit of relative career success |

**Metrics**

| Setting | Default | What it does |
|---|---|---|
| `dominant_share` | 0.25 | share of students above which a department is dominant |
| `struggling_share` | 0.05 | share of students below which a department is struggling |

<!-- settings:end -->

---

## Code layout

```
academy/
  config.py        all settings (rule weights) with defaults
  constants.py     the 8 magics, cousin magics, duel matrix, colors
  sim.py           the engine: admissions, terms, exams, graduation, stigma, records
  social.py        v1 friendships & rivalries
  teachers.py      v2 teachers, mentors, heads, hiring, lineages
  tournament.py    v4 the Interdepartmental Tournament, matchups, counter-spells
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
  settings_doc.py  generates the settings reference above
configs/           scenario files
experiments/       sweep files
runs/              outputs (git-ignored)
```
