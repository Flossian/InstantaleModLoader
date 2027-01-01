# Experience, training and stamina

The formula for battle HP is in [§2.10.4](battle.md#2104-formulas-for-battle-values).

## 2.17 Experience, level and training

### Key points

- Ability scores do not grow with level. Only training and a companion's growth after a quest raise them
- A protagonist created without adding a large number of talent points has ability scores of 9 to 16
- In both stays and training, the passage of days and the payment each run once inside the processing
- One stay has one activity and advances the date by N × 30 days, where N is the number in `宿泊する(Nヵ月)` (Stay for N months). One year of training is 365 days

### Experience and level

```text
Character.experience_level / experience_point        values (default 0 / 0)
Character.gain_exp(exp) / check_levelup() / levelup() / calculate_exp()
Character.calculate_current_required_exp_on_display() / _gained_exp_on_display(gained)
```

- `gain_exp` also handles leveling up (confirmed with copies of an NPC. VERIFICATION.md [§3.191](../../verification/3.191.md))
- `calculate_current_required_exp_on_display()` returns `(needed for the next level, current)`. These are the same values as `Exp:current/needed` at the left of the screen. It works for both the protagonist and NPCs, and does not change the character
- The level goes up before the displayed value is full. At levels 28 to 90 it goes up when the current value reaches about 87% of the needed value (`6635/7632` at level 76)
- The `experience_point` of a generated NPC starts at 0 regardless of level, so the displayed current value is negative (`-257/79` at level 28). The level does not go up until this is made up
- The experience given is calculated in `scripts.functions` by `get_training_experience_point`, `get_days_elapsed_experience_point` (returns a rate, not experience), `get_enemy_exp_lvl` and `training_efficiency_ratio`
- A MOD that uses the experience given should not reproduce the formula but obtain the value that was actually given (example: `306_`. VERIFICATION.md [§3.12](../../verification/3.12.md))

### Ability scores at creation

They are decided by the talent points spent at creation (`point_use`).

| Protagonist | `point_use` | Total of the 6 ability scores | Each value |
| --- | --- | --- | --- |
| Left at the defaults | 16 | 66 | 11 |
| A few talent points added | 31 | 71 | 9 to 15 |
| A large number of talent points added | 300 | 142 | 18 to 26 |

The highest value seen in saves is 30.
If you set a threshold on an ability score, base it on 9 to 16.
With a threshold around 24, the condition is never met for a newly created protagonist.

### A companion's growth after a quest

From main_026 on, a companion's growth is added in portions as days pass.

```text
InstantaleApp.award_companion_growth(difficulty, member_ids)   called when a quest ends. Records, for each companion, the amount to add later
InstantaleApp.release_companion_growth(days)                    called each time days pass. Adds the recorded amount pro rata by day
npcs[id].config.companion_quest_growth = {xp, base, days, stage}
```

- The amount added each time is `amount not yet added × days passed ÷ days remaining`. The initial value of the days remaining is 180
- `xp` is experience. `base` is added equally to all 6 ability scores, which are kept as decimals
- `member_ids` also contains `'player'`, but the return value of `award_companion_growth` contains only companions
- Nothing is added for a high-level companion (at Lv72 both `xp` and `base` are 0)
- What `stat_budget` in the return value of `award_companion_growth` represents is unconfirmed

In one example, a Lv8 companion who finished a difficulty-4 quest got `xp` 75.5 and `base` 0.42 (VERIFICATION.md [§3.171](../../verification/3.171.md)).

### Managers for stays and training

All of them are defined in `__main__`.

| Class | `__init__` | Role |
| --- | --- | --- |
| `DisplayVacationChoice` | `(app, period_months)` | Shows the choices of rooms at the inn |
| `VacationStartManager` | `(app, months, quality)` | Starts the stay in the chosen room. The same class handles `まだ宿泊する` (Stay longer) |
| `VacationTrainManager` / `VacationRestManager` | `(app, months, quality)` | Training / rest |
| `VacationLaborManager` / `VacationSocializeManager` / `VacationBeggingManager` | `(app, months, quality)` | Work / socializing / begging |
| `VacationEndManager` | `(app)` | Ends the stay |
| `DisplayTrainingChoice` | `(app, training_type)` | Shows the choices for training at a facility |
| `TrainingStartManager` | `(app, training_years, training_price)` | Pays the facility's owner and starts training |
| `TrainingPhaseManager` | `(app, training_type, remaining_years, training_log)` | Processes each phase of training |

### The flow of a stay

```text
process_choice(DisplayVacationChoice, '宿泊する(4ヵ月)')
process_choice(VacationStartManager,  '個室(100G)')        args=[4, 'private_room']
    change_background_image_to_inn_room(quality)
    elapse_days(months * 30)   ← the days pass here, only once
    the inn fee is deducted     ← money is also reduced here, only once
process_choice(VacationRestManager, '休養をとる')   neither days nor money change. Stamina is fully restored
process_choice(VacationStartManager, 'まだ宿泊する') a continued stay. The fee is deducted and the days pass once more
process_choice(VacationEndManager,   '宿泊を終える')
```

| Room | `quality` | Inn fee |
| --- | --- | --- |
| Doghouse | `'kennel'` | 0 |
| Simple bed | `'bunk'` | 10 |
| Private room | `'private_room'` | 100 |
| Luxury room | `'luxury_suite'` | 1000 |

- One stay has one activity. All the days pass at the start of the stay, so the date does not change during the activity
- N in `宿泊する(Nヵ月)` (Stay for N months) is the length of one stay. The game puts N in the `args` of the room button and passes it to `months` of `VacationStartManager`. While `315_vacation_custom` sets the stay to weeks or one month, 1 is passed
- N is decided by age: 3 at ages 20 to 26, 4 at 31 and 34, 6 at 42, 7 at 49. `max(3, 年齢 // 7)` (`年齢` is the age) matches them all, but the game's formula is unconfirmed
- A rest restores stamina fully in any room. Companions recover too
- `execute` runs on a worker thread (`process_choice` itself runs on the main thread)

For a MOD that checks whether training is being processed, reading a flag set in its own wrapper is faster than using `frames.MethodWatch` (TECH.md [§6.3](../TECH.md#63-measuring-and-observing)).

#### Text that contains the period of a stay

A MOD that changes the period, rooms or fee of a stay also rewrites this text to match the new values (example: `315_`. VERIFICATION.md [§3.28](../../verification/3.28.md)).

| Text | What it contains |
| --- | --- |
| The prompt that describes the activity | A fixed sentence, `このエリアで数ヵ月の宿泊をし` (stayed in this area for several months). The number of months is not included |
| `response_prompt_instruction` in a conversation with the inn's owner | That stays are possible in units of N months, and the fee for each room. Amounts are converted by `scripts.languages:tr`, so the currency notation may have changed |
| The inn owner's `life_log` | `〈生活の記憶〉<主人公>を高級個室に1ヵ月間宿泊させた。` (had the protagonist stay in the luxury room for 1 month). `VacationStartManager.ufl_method_1` adds it |
| The protagonist's `life_log` | The record of the activity (`〈生活の記憶〉…しばらく休暇をとり` (took a vacation for a while) and so on) |

In `life_log`, `day_end` is the day the stay ended, and `day_start` is that number of months × 30 days before.
Reducing the days passed to `elapse_days` does not shorten this range.

The prompt that describes the activity does not include the facility of the stay.
It includes only the sentence above and the descriptions of every facility in the area (`【エリアの構造】`, the area's structure).
When a MOD adds a facility where the player can stay, the generated description may be about a stay at a different facility (VERIFICATION.md [§3.62](../../verification/3.62.md)).

#### Prompts for socializing

| Stage | Function | Heading that identifies it |
| --- | --- | --- |
| Decide the partner and the place | `life_detail_setter` | |
| Generate the scene | `vacation_scene_generator` | `【指定された参加予定NPC】` (the NPC specified to take part) |
| End processing | `vacation_scene_resolver` | `【参加NPC】` (the participating NPC) and `【イベントの描写】` (the event description) |

- The request for the end processing is also sent under the name `vacation_scene_generator` and saved in the same `output_data` folder. Tell them apart by whether the prompt contains the headings in the table
- The place is a single facility name, passed to three destinations: the `location` of the scene generation, the `location_name` of the end processing manager and the `location` of the end processing. If you replace only the partner, the place stays the original partner's facility
- The choices are `answer_options` in the response of the scene generation. The prompt instructs the LLM to generate 1 to 3 replies of about 10 characters
- The notes in the prompt assume a partner whom the protagonist meets for the first time, and forbid groundless affection and unnatural friendliness
- The protagonist's information has no field for speech style. The personality field can be empty too
- The prompt of the end processing instructs the LLM not to reach a conclusion that leads to a concrete next action. A promise made in the scene does not carry over to the next socializing

### The flow of training

```text
process_choice(DisplayTrainingChoice, '訓練する')          args=['訓練'] (training_type)
process_choice(TrainingStartManager, '訓練を受ける(300G)')  args=[3, 300] (years, price)
    money -300 (the price is paid here). The days do not advance
process_choice(TrainingPhaseManager, '新たな技を学ぶ(3年)')  args=[type, remaining_years, training_log]
    elapse_days(1095)    ← 3 years × 365 days. Only once, inside this processing
    remaining 3-3=0 → 「訓練を終えた。卒業だ...」
```

| Activity | `type` | Years |
| --- | --- | --- |
| `ただ鍛える` (just train) | `'simple'` | 1 |
| `基礎を積む` (build the basics) | `'fundamental'` | 2 |
| `技を磨く` (polish a skill) | `'train_skill'` | 2 |
| `新たな技を学ぶ` (learn a new skill) | `'learn_new_skill'` | 3 |

- The initial value of the remaining years is 3, and the price is 300. Both are arguments of `TrainingStartManager`, so a MOD can replace them
- `remaining_years` goes down with each phase, and only activities whose years do not exceed the remaining years are shown as choices
- `training_log` receives the text shown in the previous phase
- The years per activity and the amount subtracted from the remaining years are not in the arguments, so a MOD cannot change them
- A facility that the protagonist graduated from refuses further training (`十分に学んだ。`, You have learned enough.). The price is not charged and no days pass
- Whether training can be resumed after leaving the facility partway, and whether the years differ by facility, are unconfirmed

The loader's `durations.TRAINING` holds the number of days in a year and the years per activity (TECH.md [§3.3.2](../tech/durations.md#332-durations-the-game-decides-durations)).
An example that changes the price and period is `332_` (VERIFICATION.md [§3.64](../../verification/3.64.md)).

## 2.19 Stamina

Stamina is `Character.physical_integrity`, and its cap is `max_physical_integrity`.
It is a separate value from battle HP (`current_hp` / `max_hp`).

### Key points

- Clearing one quest costs half the cap
- With stamina at half the cap or below, the guild board cannot be opened
- The protagonist's stamina is fully restored by a rest at an inn. The passage of days does not restore it
- When stamina goes down, max HP goes down too

### Gains and losses

| Processing | Protagonist | Companions |
| --- | --- | --- |
| Clearing a quest (`QuestEndManager.method_1`) | `round(今の値 − 上限/2)` (current value − cap/2). Difficulty has no effect | Same |
| A rest at an inn (`VacationRestManager`) | Full | Full |
| Passage of days (`elapse_days`) | Not restored | Full |

- `round` is Python's rounding (.5 goes to even)
- Clearing a quest sets `exhausted` to True for the protagonist and companions. A rest sets the protagonist's back to False. The change made by a rest does not go through attribute assignment, so monitoring assignments to the attribute does not detect it
- In some quests where HP fell a lot along the way, more than half the cap was lost. The cause of the extra loss is unconfirmed (VERIFICATION.md [§3.171](../../verification/3.171.md))
- Traveling by carriage does not reduce it. Travel on foot is unconfirmed
- `142_` changes the amount lost on a clear to a value calculated from the difficulty and the damage taken

### When you can accept a quest

Stamina must be above half the cap.
Only `DisplayQuestChoice`, which opens the board, checks this; `QuestChoiceManager` and `QuestStartManager` do not.
If a MOD shows quest buttons directly, a quest can be accepted even at half or below.
The check uses the stamina value and does not read `exhausted`.

### The cap and max HP

The cap grows with level (`get_max_physical_integrity(level)`).

| Level | 1 | 5 | 8 | 15 | 22 | 25 | 30 | 41 | 49 | 50 | 55 | 58 | 73 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cap | 10 | 11 | 12 | 15 | 19 | 22 | 26 | 34 | 39 | 40 | 42 | 43 | 50 |

The default in `Character.__init__` is 100, but normal play does not reach that value.
Apart from reductions by injuries, a save whose cap does not match the value for its level has corrupted data (VERIFICATION_LOG.md [§2.36](../../verification/2.36.md)).

When stamina goes down, `max_hp` goes down.
`original_max_hp` does not change.

| Stamina (cap 100) | `max_hp` | `exhausted` |
| --- | --- | --- |
| 100 | 1560 (same as `original_max_hp`) | `False` |
| 50 | 1365 | `True` |
| 0 | 1170 | `True` |

The formula is unconfirmed.
`current_hp` can also exceed `max_hp` (2591 against 1560).
When you use HP in a condition, do not assume `current_hp <= max_hp`.

### 2.19.1 Injuries (`body_parts`)

```python
player.body_parts = {"head": {"injury": 0, "stage": "intact", "state": "", "description": ""}, ...}
```

There are 6 parts, in the order `head` `body` `arms` `legs` `organs` `sanity`.
They are stored in the save.

`InstantaleApp.check_body_damage(character)` recalculates the stage (`stage`) from `injury` (the severity).
If you lower `injury` and then call it, the stage gets lighter too.

| `injury` | `stage` | Multiplier on the stamina cap |
| --- | --- | --- |
| under 10 | `intact` | none |
| from 10 | `hurt` | ×0.97 |
| from 30 | `damaged` | ×0.95 |
| from 60 | `disabled` | ×0.9 |
| from 100 | `lost` | ×0.85 |

`lost` is only the stage with the largest reduction. There is no processing that removes the part or causes death.

Multipliers on ability scores:

| Part | `hurt` | `damaged` | `disabled` | `lost` |
| --- | --- | --- | --- | --- |
| `arms` | Dex ×0.95 | Str ×0.95, Dex ×0.85 | Str ×0.85, Dex ×0.75 | Str ×0.75, Dex ×0.75 |
| `legs` | Dex ×0.95 | Con ×0.95, Dex ×0.85 | Con ×0.85, Dex ×0.75 | Con ×0.75, Dex ×0.75 |
| `body` | Con ×0.95 | Str ×0.95, Con ×0.85 | Str ×0.85, Con ×0.75 | Str ×0.75, Con ×0.75 |
| `head` | Cha ×0.95 | Int ×0.95, Cha ×0.85 | Int ×0.85, Cha ×0.75 | Int ×0.75, Cha ×0.75 |
| `organs` | Con ×0.95 | Con ×0.85 | Con ×0.75 | Con ×0.75 |
| `sanity` | Wis ×0.95 | Int ×0.95, Wis ×0.85 | Int ×0.85, Wis ×0.75 | Int ×0.75, Wis ×0.75 |

After recalculating the stage, `check_body_damage` calls these three functions.

| Function | Calculation |
| --- | --- |
| `update_ability_scores` | Recalculates from `original_ability_scores`. When several parts lower the same ability score, it multiplies in the order of the parts and rounds with `round` after each |
| `update_max_physical_integrity` | Multiplies onto the current cap every time it is called. When the cap falls, current stamina falls too, and it does not come back when the cap does |
| `update_max_hp` | Has no stage multiplier. It falls only by the amount stamina is below the cap |

- An example: with `body` at `disabled` and `arms` at `damaged`, Str goes 30 → 26 → 25
- After a load the stage remains but the ability scores return to the original values. Injuries are not reflected in them until `check_body_damage` is called next. `152_` fixes this
- What raises `injury` is the field event roll (`QuestEventManager.method_1`). In the records it rose by 3 or 9 at a time
- The response of the referee (the LLM call that judges a battle) also has a `body_part_damage` field, but it was empty in every record
- The initial value of `injury` is 0 or 9 depending on the protagonist. The reason is unconfirmed
- The profile panel shows them in English, like `arms: hurt, `. `121_` changes this to Japanese

How this was measured is in VERIFICATION.md [§3.131](../../verification/3.131.md).

### Treatment

This is `MedicalTreatmentManager(app, treatment_price)` at a medical facility (VERIFICATION.md [§3.134](../../verification/3.134.md)).

- The date advances by 90 days
- Every part with `injury` under 100 returns to 0. Parts at 100 or more (`lost`) do not change
- The stamina cap comes back by the amount for the healed parts. Current stamina, max HP and `exhausted` do not change

<!-- ja-source: 0=da39a3ee5e 1=a712098f35 2:2.17=2db60e3082 3=95047a99e1 4=7316d064c8 5=dd6987889d 6=1335e60cca 7=6ba044f717 8=a7f56bb0cd 9=41547a050f 10=13d99743a6 11=50fee08b2b 12:2.19=2a8e6b94de 13=7fc5b463d8 14=aac329f150 15=248a70c3ce 16=3bbf491890 17:2.19.1=dc93153b09 18=6e568f7e68 -->
