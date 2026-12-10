# Magic Academy — Design Document

An agent-based simulation of a single magic academy with 8 departments. Nobody scripts the plot:
students enroll, learn, befriend, compete, switch majors, graduate, and become teachers. We watch
**which types of magic flourish, decline, die out, or come back** — and why.

> **Design principles**
> 1. **Local rules, not outcomes.** No rule says "Evocation becomes popular." Popularity must emerge.
> 2. **Every rule is a feedback loop.** Flourishing = positive loops (success → more success)
>    fighting negative loops (success → its own limits). Each rule below is tagged ➕ / ➖.
> 3. **Measure first.** "Flourishing" is defined in numbers (§12) before code is written.
> 4. **Add one layer at a time** (§14). Every new rule should change behavior in an explainable way.
>
> All numbers here are **starting placeholders** to be tuned, not commitments.

---

## 1. Time

| Unit | Length |
|---|---|
| Tick | 1 week |
| Term | 15 ticks |
| Year | 2 terms = 30 ticks |
| Study length | 4 years normally (16 major subjects); up to 6 |

**Yearly calendar**
- **Start of year:** world events → families (deaths, adult lives, marriages, births, coming of age) →
  admissions → major choice → elective sign-up
- **Each week:** classes, electives, socializing, tutoring, mentorship, discoveries, accidents
- **End of term 1:** elective re-sign-up, switching check
- **End of term 2:** exams → **Interdepartmental Tournament** → graduation → alumni enter job market → hiring/retirement → prestige update

---

## 2. The 8 departments

| Department | Vibe | Cost of materials | Starting stigma |
|---|---|---|---|
| **Abjuration** | Wards, shields, protection | low | none |
| **Conjuration** | Summoning, teleportation, creation | **high** | none |
| **Divination** | Foresight, scrying, knowledge | low | low |
| **Enchantment** | Charm, influence over minds | low | medium |
| **Evocation** | Raw energy: fire, lightning, force | medium | none |
| **Illusion** | Deception, false senses | low | low |
| **Necromancy** | Life, death, undeath | **high** | **high** |
| **Transmutation** | Reshaping matter | medium | none |

### 2.1 Cousin magics
Cousins have **correlated affinities** at birth and **bonus synergy** for hybrid spell discoveries.

- Enchantment ↔ Illusion (mind magic)
- Conjuration ↔ Transmutation (matter magic)
- Necromancy ↔ Transmutation (body magic)
- Abjuration ↔ Divination (careful, defensive)

### 2.2 Duel advantage matrix (used by the Tournament, §9)
Balanced: every magic **beats 2**, **loses to 2**, is **neutral vs 3**.

| Magic | Beats | Loses to |
|---|---|---|
| Abjuration | Evocation (shields absorb force), Necromancy (wards repel undead) | Divination, Enchantment |
| Conjuration | Divination (a swarm can't be out-foreseen), Illusion (real summons ignore fakes) | Evocation, Necromancy |
| Divination | Illusion (sees through it), Abjuration (finds gaps in wards) | Conjuration, Transmutation |
| Enchantment | Abjuration (mind bypasses wards), Transmutation (charm the shapeshifter) | Evocation, Necromancy |
| Evocation | Conjuration (blasts summons), Enchantment (force overwhelms subtlety) | Abjuration, Illusion |
| Illusion | Evocation (blasts hit nothing), Transmutation (reshaping a phantom) | Divination, Conjuration |
| Necromancy | Enchantment (undead have no minds), Conjuration (drains the summoner) | Abjuration, Transmutation |
| Transmutation | Divination (changes what was foreseen), Necromancy (restores flesh) | Enchantment, Illusion |

No magic is strictly best → expect **cycling tournament metas** (➖ on dominance). These are the
*inherent* matchups; counter-spells (§9.1) can temporarily get a magic past one of its weaknesses.

---

## 3. Agents

### 3.1 Student

| Attribute | Range | Notes |
|---|---|---|
| `affinity[8]` | 0–100 | How drawn they are to each magic. Mostly innate (`baseline_affinity`), but shifts (§5). |
| `skill[8]` | 0–100 | What they've actually earned. Capped by mana. |
| `major` | 1 of 8 | Their department. Sticky (§4). |
| `studiousness` | 0–1 | Skill gain rate, number of electives taken. |
| `sociability` | 0–1 | Number of friends, strength of friend influence. |
| `wealth` | 0–1 | Family background. Skewed: most students modest, few rich (Beta(2,5)). |
| `mana` | 0–100 | Raw magical capacity. Caps skill: `skill_cap = mana`. |
| `stress` | 0–1 | Rises from failed exams, injuries, money trouble, rivalry; drives dropout. |
| `friends`, `rivals` | weighted ties | See §7. |
| `mentor` | teacher or none | See §8. |
| `fame` | ≥ 0 | From tournaments and discoveries. |
| `year` | 1–4 | |

### 3.2 Prodigies
- **1 in 100** admitted students (≈ one every 2 years).
- `mana` 95–100, `affinity` 80–95 in **all** magics.
- Because their affinities are nearly tied, **their major is decided almost entirely by social factors**
  (prestige, teacher charisma, family, friends). Departments effectively *compete* for prodigies.
- Prodigies are far more likely to discover spells, win tournaments, and become legendary teachers →
  a single prodigy can kick off a department's golden age (➕).

### 3.3 Teacher

| Attribute | Notes |
|---|---|
| `department` | The magic they teach. |
| `skill[8]`, `affinity[8]` | Carried over from their student days (most teachers are alumni). |
| `teaching_ability` | 0–1. Grows with years taught: `+= rate × (1 − teaching_ability)`. |
| `charisma` | 0–1. Drives inspiration, recruitment, mentorship pull. |
| `renown` | From discoveries, tournament wins of their students, famous protégés. |
| `years_taught` | Retire after ~25–35 years (randomized). |
| `mentor` | Their own former mentor → **lineages**. |

---

## 4. Major choice and switching

### 4.1 At admission
Each newcomer scores every department:

```
score[m] = affinity[m]
         + w_prestige   × prestige[m]
         − w_stigma     × stigma[m]
         − w_cost       × material_cost[m] × (1 − wealth)        # poor avoid expensive magic…
                                            (waived if scholarship)
         + w_family     × family_pressure[m]                       # §6
         + w_recruit    × best_teacher_charisma[m]                 # open-day impression
```

- If the top score leads by more than the **near-tie band** (10%), they pick it.
- Otherwise, among the near-tied departments, choose by **social pull**: relatives/alumni from their
  hometown, a charismatic teacher met at open day, friends made during orientation, prestige.

### 4.2 Switching
- Allowed only from **year 2** onward and never in the final year.
- A student switches if another magic's affinity beats their major's by **≥ 15** and stays ahead for
  **a full term** (hysteresis — keeps students loyal unless something truly pulls them).
- Switching costs time: electives already taken in the new magic count as major subjects, but the old
  major's subjects don't, so switchers must make up the rest (§8.5). Late switchers often need 5–6
  years; switchers average ~5.9 years to graduate vs ~4.05 for everyone else.

---

## 5. Affinity dynamics (the core engine)

Each term, for every student and magic `m`:

```
Δaffinity[m] = η_success  × (performance[m] − expected)             # success breeds liking        ➕
             + η_friends  × sociability × friend_share[m]            # friends nudge you            ➕
             + η_teacher  × charisma_of_teachers_you_had[m]          # inspiring teacher           ➕
             + η_prestige × (prestige[m] − mean_prestige)            # reputation colors liking     ➕
             − η_stigma   × stigma[m]                                                               ➖
             + event_shocks[m]                                       # witnessed a discovery/duel
             − η_inertia  × (affinity[m] − baseline_affinity[m])     # slow pull back to nature     ➖
```

Clamp to 0–100. Inertia keeps innate nature meaningful; everything else lets the social world reshape it.

---

## 6. Family wealth

| Effect | Rule | Loop |
|---|---|---|
| **Private tutoring** | `wealth > 0.6` → skill gain bonus | ➕ inequality |
| **Materials** | Expensive magics (Conjuration, Necromancy) penalize poor students in major choice, electives, and practice — unless on scholarship | ➖ for expensive magics |
| **Family pressure** | Rich families push toward **prestigious** magics; poor families push toward **employable** magics (high job demand, §10) | links prestige & demand into choice |
| **Homophily** | Friendship formation favors similar wealth | segregation |
| **Dropout risk** | Low wealth raises dropout probability under stress | ➖ for poor talent |
| **Scholarships** | Fixed number per year for high-mana, low-wealth admits; covers materials | counteracts above |

**Experiment hook:** does wealth decide which magics flourish more than talent does?

---

## 7. Social life

- **Friendship formation** (weekly chance): higher if same department, shared electives, both sociable,
  similar wealth, and friends-of-friends (triadic closure).
- **Friendship decay:** ties weaken without contact; dropped below a threshold → gone.
- **Rivalries:** form between students in the **same department with similar skill**, especially
  after tournament selection or close exam rankings. Rivals push each other's skill gain up (➕)
  but raise stress (➖). Rivalries can become chronicle storylines.
- Friends influence affinity (§5) and elective choice; electives in turn create cross-department friends.

---

## 7a. Stigma: preset or emergent (`stigma_mode`)

**Preset** (default): magics start with the stigma in §2 (Necromancy 0.8, Enchantment 0.4,
Divination and Illusion 0.15, the rest 0). Events nudge it and it drifts back toward those values.

**Emergent** (`stigma_mode = "emergent"`): every magic starts at **0**. Stigma is created only by what
practitioners do and how the rest of the academy relates to them:

| Builds stigma | Erodes stigma |
|---|---|
| **Harm** by practitioners: serious accidents and tournament injuries (`accident_stigma`), and every scandal — cheating, bribery, favoritism, forbidden magic (`scandal_stigma`) | **Contact:** outsiders who have a friend in that magic or take it as an elective (`familiarity`) |
| **Strangeness:** a magic few outsiders know becomes suspect — `strangeness` × (average familiarity − its familiarity) per year | **Forgetting:** stigma fades back toward 0 (`stigma_reversion`) |
| **Class prejudice:** a magic practiced mostly by poorer students — `class_prejudice` × (average wealth − its practitioners' wealth) | **Famous alumni** (`famous_stigma_drop`) |

**Lasting change (both modes).** Stigma drifts back toward a *baseline*; big societal shifts move the
baseline itself, so stigma is path-dependent:
- **Usefulness breeds acceptance:** each year a magic is in demand because of world events, its stigma
  and baseline fall by `demand_acceptance` × (demand − 1). (Demand from discoveries doesn't count.)
- **The Long Night** (a rarer world event, `long_night_weight`): darkness falls and the realm turns to
  one magic — Necromancy in preset mode, the most stigmatized magic in emergent mode. Its demand soars
  (`long_night_demand`) and its stigma eases while the night lasts; when it ends, the magic is honored
  as the realm's savior (−`long_night_relief`, lasting).
- **Moral panics**, political intrigue (Enchantment) and **forbidden-magic scandals** push the baseline
  up. Since forbidden-magic scandals are likelier the more stigmatized a magic is, fear can sustain
  itself: a feared magic goes underground and stays feared; an accepted one tends to stay accepted.

In preset mode over 1000 years, Necromancy ends anywhere from fully accepted to still feared,
depending on the history (8 seeds: stigma 0.01–0.96 in the last 50 years).

Feedback loops: stigma makes forbidden-magic scandals likelier (a self-fulfilling prophecy), and a
**moral panic** turns on whichever two magics are already most distrusted (in preset mode it targets
Necromancy and Enchantment). What still differs between magics is physical, not social: accident
**risk** and material **cost** (§2), which shape who practices what and how often things go wrong.

The chronicle marks when a magic becomes **feared** (stigma ≥ `stigma_feared`, 0.5) and when that
fear **fades** (below `stigma_accepted`, 0.25).

Findings (`experiments/stigma_origins.toml`, 6 seeds × 150 years): emergent stigma reaches about the
preset's overall level (mean 0.16 vs 0.19), but *which* magic becomes the outcast varies by history —
usually risky, expensive magics (Necromancy 0.29, Conjuration 0.23, Evocation 0.20 on average).
Harm alone spreads stigma thinly; strangeness and class prejudice alone barely create any (0.05).
Costly materials keep poorer outsiders out of their electives, so few outsiders know them, and risky
magic causes the accidents.

---

## 8. Learning, teachers, and their influence

### 8.1 Weekly skill gain
```
gain[m] = base_rate
        × studiousness
        × teacher_quality[m]                      # avg teaching_ability of dept, reduced by crowding
        × (1 − skill[m] / mana)                    # room left under mana cap
        × hours[m]                                 # time split evenly between the term's subjects
        + tutoring_bonus (wealth) + mentor_bonus + rival_bonus
```

**Crowding:** `teacher_quality[m]` drops as `(majors + elective students) / faculty[m]` rises (➖).

### 8.2 Subjects and electives
- Each term a student takes **2 major subjects** (`major_courses_per_term`) and **at most 1 elective**
  (`max_electives_per_term`), up to **8 electives over the whole degree** (`max_elective_credits`).
  Weekly time is split evenly between the term's subjects: ⅔ major + ⅓ elective, or all major.
- More studious students take electives more often (chance per term = studiousness).
- Which elective: scored by affinity, friends in that department, the department's teacher charisma,
  and material cost — then picked **by weighted chance** (`elective_temperature`, in score points),
  so favorites are likeliest but students explore. `elective_temperature = 0` always takes the top.
- Electives build cross-magic skill → hybrid spells (§11), tournament counters (§9), familiarity
  that erodes emergent stigma (§7a), and the credits a student keeps if they switch into that magic.

### 8.3 Teacher influence
| Influence | Rule |
|---|---|
| **Teaching** | Better `teaching_ability` → faster student skill gain. |
| **Inspiration** | Charismatic teachers nudge the affinity of students in their classes — **including elective students from other departments** (poaching ➕). |
| **Mentorship** | Each teacher takes 1–3 protégés (high skill + personal fit). Protégés get bonus skill and affinity lock-in to the department. Recorded as **lineage**. |
| **Recruitment** | Teacher charisma shapes newcomers' major choice at open day (§4.1). |
| **Department head** | The most renowned teacher. Picks **tournament champions** and leads **hiring**. Heads favor their own protégés → **dynasties** (➕), and a head's retirement can trigger a decline. |
| **Favoritism** | Small chance a head picks a protégé or wealthy student over a better one for the tournament → scandal hook (§11). |

### 8.4 Hiring and retirement
- **Faculty slots** per department = `2 + majors / 15` (grows with popularity, ➕ but lagged).
- Open slots are filled from **top graduates of that department** (head's preference weighs in).
- If no qualified graduate exists, the slot stays empty → understaffed departments decline (➖ spiral).
- Teachers retire after ~25–35 years.

### 8.5 Exams and progression
- End of each year: exam score = major skill + noise, graded on a curve within each year level.
- Fail → that year's major subjects don't count and the year is repeated (stress ↑). Fail twice → expelled.
- **Dropout:** chance per term ∝ stress² × (1 − wealth).
- **Graduate** once **16 major subjects** are passed (`major_credits_to_graduate`) — normally after 4
  years. Switching or failing means staying longer; anyone still short after **6 years** at the
  academy (`max_years`) leaves without finishing. Graduates become alumni (§10) or faculty (§8.4).

---

## 9. The Interdepartmental Tournament (yearly)

The academy's biggest event, and a major driver of prestige.

**Selection.** Each department head sends **3 champions**, normally the highest-skill students in the
major (favoritism possible, §8.3). Being selected → fame; being passed over → rivalry/stress.

**Format.** 8 departments → **round-robin group stage** (each department duels every other: 7 matches,
best champion vs best, 2nd vs 2nd, 3rd vs 3rd), top 4 → **single-elimination finals**.

**Duel resolution.**
```
power = skill[major] × (0.5 + mana/200)
      × matchup_modifier                           # 1.3 if major beats opponent, 0.75 if loses (§2.2)
      + counter_bonus                              # if the duelist has elective skill in a magic that
                                                   # beats the opponent, they can use it at 50% power
win_prob = power_A / (power_A + power_B)           # plus noise → upsets are possible
```
Electives therefore have strategic value: a well-rounded champion can cover bad matchups.

**Consequences.**
| Effect | Loop |
|---|---|
| Winning department gains **prestige** and a temporary **faculty-slot bonus** (funding) | ➕ |
| Champions gain **fame** → better job outcomes (§10) | ➕ |
| **Spectators** (everyone) get an affinity shock toward the winning magic, and toward any spectacular upset | ➕ |
| Dominant departments get countered by the matchup matrix | ➖ |
| **Accidents** possible during duels (injury → stress, stigma ↑ for risky magics) | ➖ |
| Close matches create **rivalries** across departments | story |

### 9.1 Counter-spells: getting past a weakness

Magic keeps its inherent strengths and weaknesses, but a discovery (§11) is sometimes a
**counter-spell** (`counter_spell_prob`, 20%). It targets the matchup that has hurt that department
most in recent tournaments (losses are remembered and fade 30% a year):

- a **weakness** becomes an even match (e.g. Evocation finds a way past Illusion's tricks), or
- an **edge that was countered** is won back.

A magic can never exceed its inherent advantages, so counters only undo disadvantages. Each year a
counter may be **forgotten** (`counter_forget`, 2%; three times as likely while its magic is
struggling or extinct), restoring the original matchup. The tournament uses these live edges for
both the matchup bonus and for which elective magics can counter an opponent.

Finding (`experiments/tournament.toml`, 6 seeds × 150 years): counter-spells **don't help underdogs**.
Discoveries come mostly from large, skilled departments, so it is usually the dominant magic erasing
its own weaknesses: the top department's titles rise from ~35 to ~50 of 150 with Necromancy
stigmatized (default), and from ~45 to ~51 without.

---

## 10. The outside world: job demand

Each magic has a **demand** level (0–2, baseline 1). Demand affects:
- **Alumni employment & success** → alumni success feeds department **prestige** (➕ with lag).
- **Family pressure** of poor families (§6).

### 10.1 What changes demand
**World events** (random onset, last 2–10 years, fade gradually):

| Event | Demand up | Demand down / other |
|---|---|---|
| War | Evocation, Abjuration, Conjuration | Illusion (entertainment) |
| Plague | Necromancy, Transmutation, Divination | Necromancy **stigma ↓** while it lasts |
| Famine / drought | Transmutation, Conjuration, Divination | |
| Trade boom | Illusion (entertainment), Enchantment (diplomacy), Transmutation (crafting) | |
| Political intrigue | Enchantment, Divination, Illusion | Enchantment **stigma ↑** |
| Monster incursion | Evocation, Abjuration, Necromancy | |
| Age of exploration | Conjuration (teleport), Divination (scrying) | |
| Moral panic | — | stigma ↑ for Necromancy / Enchantment |
| Royal patronage | one random magic favored by the ruler | |
| The Long Night (rarer) | one magic: Necromancy (preset) or the most stigmatized (emergent) | stigma eases while it lasts; afterwards that magic is honored as the realm's savior (lasting stigma drop) |

**Endogenous effects** (driven by the academy itself):
- **Market saturation:** too many alumni of one magic → each graduate's job value drops (➖).
- **Industrial spillover:** a major spell discovery raises demand for that magic (➕).
- **Famous alumni:** a legendary graduate raises public opinion of their magic (prestige ➕, stigma ➖).

---

## 11. Events (also the chronicle's raw material)

| Event | Trigger | Effects |
|---|---|---|
| **Spell discovery** | Weekly chance ∝ skill × mana × studiousness. Each magic's spell pool gets harder to mine as it's explored (➖ saturation). **Hybrid spells** need skill in 2 magics (cousins get a synergy bonus) and come from electives. | Prestige ↑, fame ↑, affinity shock for witnesses, demand ↑ |
| **Magical accident** | ∝ high mana × low skill × risky magic (Evocation, Necromancy, Conjuration) | Injury, stress ↑, possible dropout, stigma ↑ |
| **Tournament** | Yearly (§9) | Prestige, fame, rivalries, spectator shocks |
| **Scandal** | Cheating (rivalry + low skill), bribery (wealth), forbidden magic (stigma), favoritism (§8.3) | Prestige ↓, head may be replaced |
| **Prodigy arrives** | Admission (§3.2) | Chronicle headline; departments compete |
| **Major switch** | §4.2 | Story beat; trend alarms ("transfers out of X doubled") |
| **Dropout / expulsion** | §8.5 | |
| **Head retires / dynasty ends** | §8.4 | |
| **World event** | §10.1 | |
| **Department milestones** | Share crosses thresholds, extinction, revival | |

Every event is logged as structured data (tick, type, actors, department, numbers) so the chronicle
can render it as prose ("Year 23: the last Necromancy master retired. Nobody enrolled the next year.").

---

## 11a. Families & lifespans (v6.5, `enable_families`)

The goal: watch **one person's life**, then follow their line — both **blood family** and
**teaching lineage** — across runs of up to 1000 years. Everything here sits behind
`enable_families`, so v0–v6 comparisons still work.

### Lifespan
- Everyone has a **birth year**. Students enter at `entry_age` = 16 and graduate around 20.
  Outsiders get birth year = admission year − 16; founders and wandering masters arrive aged 30–55.
- **Death** follows an age-based Gompertz hazard (median `median_lifespan` ≈ 75, rate doubling every
  `mortality_doubling` = 8 years). Students can die too (rarely).
- **Teachers retire by age** (62–72), or die in office.
- **Alumni don't vanish at graduation.** They live on as lightweight yearly records (vectorized):
  career progress, marriage, children, death. (Expelled students and dropouts are not followed as
  adults; their records stop when they leave.)

### Adult affinity drift (so inheritance at conception matters)
Each year, for every living alumnus (career success = skill × job-market value × luck × fame):
```
Δaffinity[own magic] += adult_career_drift × (success / average success − 1)     # success reinforces
                     +  adult_fame_drift × fame
Δaffinity[all]       += adult_prestige_drift × prestige − adult_stigma_drift × stigma
                     +  adult_demand_drift × (job demand − 1)                       # spirit of the age
                     −  adult_scandal_drift × last year's scandals in that magic
                     −  adult_inertia × (affinity − affinity at graduation)
```
Family wealth drifts with career success too.

### Marriage & children
- Unmarried alumni aged 20–40 marry with `marriage_rate` per year. With `p_alumni_spouse` the
  partner is a fellow alumnus — a **school friend** (from the v1 network, recorded at graduation)
  when one is free, else someone similar in age, wealth and magic (assortative mating). Otherwise the
  partner is an **untracked outsider** whose traits are drawn from the general population.
- Couples are abstract (no sexes are modeled). Fertile couples (both ≤ `fertile_age_max` = 42) have a
  child with `birth_rate` per year (≈ 2.2 children per couple), up to `max_children`.
- Widowed alumni may remarry (the registry keeps the most recent spouse).
- **Child mana** = `mana_heritability` × mean(parents' mana) + (1 − h) × fresh draw + noise.
- **Child baseline affinity** = `affinity_heritability` × mean(parents' affinity **at conception**)
  + (1 − h) × fresh random draw. The fresh draw is essential: without it, many generations of
  averaging collapse diversity.
- **Surname & family line**: from a random parent (`surname_rule = "random"`) or the more famous one
  (`"famous"`). Each family line has a unique **house id** (names can repeat; houses can't), and
  repeated given names within a house get regnal suffixes ("… II").
- **Wealth** inherits from the parents with drift. **Family pressure**: at admission, a child gets
  `w_family_magic` points toward each alumni parent's magic — the real source of §6's family pressure
  and §4.1's "relatives" tie-breaker (the random-relative rule is used only when families are off).
- A child of alumni is a prodigy with `child_prodigy_rate`.

### Admissions with families
- At 16, children with mana ≥ `min_mana` apply with a chance that starts at `child_apply_prob`
  and rises by `tradition_parent` per parent who attended and `tradition_grandparent` per
  grandparent who attended, capped at `max_apply_prob` (prodigies always apply).
- `students_per_year` stays the cap. Legacy applicants compete with `outsider_applicants` on an
  entrance score = `entrance_mana_weight` × mana + `legacy_bonus` (legacy only) + noise.
  Prodigies are always admitted; the outsider prodigy rate is scaled so `prodigy_rate` stays the
  share of admitted outsiders who are prodigies.
- Children who don't get in (or don't apply) live on outside the academy and receive a lifespan.
  With `skip_generation` (on by default), a non-admitted child of alumni may still have children
  who apply (one skip only), and only while that parent is still alive.
- Students who leave without graduating (expelled, dropout, unfinished) are not followed as adults,
  but they still receive a lifespan.
- **The key number** is the branching number: expected *admitted* children per alumnus
  (`admitted_children_per_alumnus`). Below 1, outsiders persist; above 1, old families take over.

### Long runs (up to `years = 1000`)
- Spell pools slowly regrow (`spell_regen`), so discoveries don't die out.
- Everything is written to **SQLite** (`academy.db`): `people` (parents, spouse, mentor, birth/death,
  admission, graduation, teaching), `events`, and `event_people` (indexed by person).
- The chronicle switches to **one entry per decade** for runs over 150 years; full detail lives in
  biographies. Sweeps stay at ~150 years by default.
- Measured: a 1000-year run simulates in ~12 s (≈20 s with database, chronicle, chart and viewer),
  ~440 MB peak memory, ~117,000 people, 39 MB database.

### Watching
- `python -m academy follow <name|id>` → biography (Markdown) + family tree + teaching lineage.
  When they die it continues with an **heir**: a child who attended the academy → another child →
  a protégé (`--heir protege` puts protégés first). Writes `follow/<id>_<name>.md` and a viewer.
- `python -m academy notable` → people worth following: prodigies, family founders, teaching
  dynasties, the most eventful lives, famous alumni.
- The v7 viewer is built around **follow mode** (§13).

### Questions
- Does magic become hereditary (noble houses)? → `experiments/noble_houses.toml`
- Do old families crowd out outsiders? → `experiments/old_families.toml`
- How many founding families survive 1000 years? → `experiments/millennium.toml`

---

## 12. Metrics: what "flourishing" means

Per department, per year:
1. **Intake share** and **total majors** (headline)
2. **Elective demand** (non-majors taking its classes)
3. **Masters produced** (graduates with major skill ≥ `master_threshold`, 65)
4. **Spells discovered** (solo + hybrid)
5. **Faculty count** and **average teaching ability**
6. **Prestige**, **stigma**, **job demand**
7. **Tournament results**

**States:** *dominant* (> 25% of majors), *healthy*, *struggling* (< 5%), *extinct* (no majors and no
faculty), *revival* (extinct → healthy).

Academy-wide: wealth vs. outcome correlations, network modularity (do departments segregate?), lineage
depth, number of active rivalries.

Stigma & matchups: mean stigma per magic, the **most stigmatized** magic, episodes of a magic
becoming **feared**, **counter-spells** discovered and forgotten, weaknesses overcome at the end.

Families (v6.5): **legacy share** of each year's intake, **admitted children per alumnus** (the
branching number), **hereditary major rate** (legacy students choosing a parent's magic; 12.5% would
be chance), **founding houses surviving** (family lines from the first four classes still sending
students in the last 20 years), **largest house**, mean lifespan.

**Headline plot:** stacked area chart of majors by department over 100+ years.

---

## 13. Outputs and architecture

```
engine (Python) ──► yearly.csv, annual.csv, summary.json ──► sweeps: summary.csv + comparison charts
                ├─► academy.db (SQLite: people, events, event_people) ──► follow / notable / biographies
                ├─► events.jsonl ──► chronicle.md (yearly; by decade for long runs)
                └─► snapshots.npz (per-term campus state) ──► viewer.html (self-contained)
```
Engine and viewer are separate so visuals never slow down the science. Sweeps skip the database and
snapshots to stay fast.

**Viewer (v7):** one HTML file, no server. Campus map (8 halls, students as dots that walk between
halls when they switch, teachers, friendship / rivalry / mentor lines), a live share-of-students
chart, department table and chronicle feed — all organized around **follow mode**: search or pick
someone (or click a dot), and a panel shows their status this year, a clickable life timeline,
their family (parents, spouse, children ★ attended) and teaching lineage (mentors, protégés). Their
lineage (family line, teaching line, or both) wears a ring on campus; prodigies are drawn as stars.
When they die, the viewer can continue automatically with their heir
(children first or protégés first). Clicking anyone shows their skill and affinity in all 8 magics,
term by term (snapshots store 16 bytes of magic stats per student). **Lineage rings** mark everyone in
the followed person's line (rooted on the person you chose, even as you follow their heirs); lines can
be pinned to compare, with a panel tracking how many of each line are at the academy and across which
departments over time. The viewer covers the whole run by default (one frame per year beyond 250
years) and hides the future unless "show the future (spoilers)" is ticked: charts draw only up to the
playhead and people's timelines, families and heirs appear as they happen.

---

## 14. Build milestones

All versions are implemented; each layer has an `enable_*` switch (v0 = all off).

| Version | Adds | Question it answers |
|---|---|---|
| **v0** | Admissions, prodigies, major choice, learning, exams, graduation, affinity from success + prestige, switching, basic chronicle | With no social life, do departments stay balanced? |
| **v1** | Friendships, rivalries, friend influence, homophily | Does social influence create dominance or clusters? |
| **v2** | Teachers: ability, charisma, mentorship, lineages, hiring, heads, retirement | Do dynasties form? Does losing a great teacher kill a department? |
| **v3** | Wealth: tutoring, materials, scholarships, family pressure, dropout | Does wealth or talent decide what flourishes? |
| **v4** | Tournament + duel matrix | Do tournament metas cycle? |
| **v5** | Outside world: demand, world events, alumni, saturation | Does external demand prevent a fixed equilibrium? |
| **v6** | Discoveries, accidents, scandals, full chronicle | Golden ages and collapses |
| **v6.5** | Families & lifespans (§11a): aging & death, adult lives, marriage, children, inheritance, legacy admissions, SQLite, `follow` / `notable` | Does magic become hereditary? Do old families crowd out outsiders? |
| **v7** | Browser viewer built around follow mode | Make it watchable, one life at a time |
| **Then** | Parameter sweeps, phase diagrams, write-up / video | |

---

## 15. Open questions
- Exact tuning of all weights (η's, w's) — to be found by experiment.
- Should faculty-slot growth be capped by an academy-wide budget? (Would make departments compete
  for funding directly.)
- Should alumni ever return as guest lecturers or donors (wealthy alumni funding their department)?
- Tournament: fixed 3 champions, or scale with department size?
- Families: should expelled students and dropouts also live on as adults (and have children)?
- Families: model sexes / partnership more concretely, or keep couples abstract?
- Should a "house" be able to found its own tradition (e.g. a family spell passed down)?
