# `313_event_ability_check`: Make ability scores count in action success checks

In the mini-events that occur on the road during a quest (dodging a rockfall, spotting a trap,
climbing a cliff, and so on), whether an action you type freely succeeds
is decided only by the persuasiveness that the LLM assigns.

```text
chance = persuasiveness (1 to 10) x 10 + 20
```

The LLM also chooses "the ability score most relevant to this check" at the same time, but the game does not use it.
In 121 real data samples (8 characters), there was not a single case where a high ability score raised the chance (`GAME.md`
§2.9).
Whether you invested in agility or in strength, the same input gives the same chance.

This MOD raises or lowers the persuasiveness by the actual value of the ability score the LLM chose.

```text
chance = (persuasiveness + ability adjustment + flat bonus) x 10 + 20
```

By default it works in steps of 3 starting from 15, with a cap of +20%.

| Referenced ability score | Bonus |
| --- | --- |
| up to 15 | none |
| 16 to 18 | +4% |
| 19 to 21 | +8% |
| 22 to 24 | +12% |
| 25 to 27 | +16% |
| 28 to 30 | +20% |

A low ability score does not subtract anything.
By default it is never worse than the game without this MOD (to subtract, set the "Cap on the ability penalty (%)" to
1 or more).

The ability score referenced is the value with adjustments from equipment and temporary buffs (such as `411_equipment_bonuses`) added.
If the status screen shows `Str: 30(+4)`, the check uses 34.

The baseline is set at 15 because ability scores do not grow with level.
Following the same character's save from level 3 to level 73, the total only moved from 142 to
149 (the only growth is from training at inns),
and the values assigned at creation continue almost unchanged to the end.
If the average (around 24) were used as the baseline, "I invested in agility but the adjustment is 0" would become normal.
The cap at 28 is because the upper end of ability scores seen in real saves is around 30.

The flat bonus (default 0) is an amount added every time regardless of the ability score.
By default the success rate stays as in the game without this MOD, and only the differences in ability scores matter.
To make everything easier, set it to 10 for a uniform +10% (the 59.5% of the game without this MOD becomes roughly 70%).

> A freshly created character sees nothing happen for a while.
> With default talent points, each ability score is 9 to 16 (`GAME.md` §2.17),
> and only one or two exceed the baseline of 15.
> Until you raise them through training, no bonus appears, and that is the default state.
> To make it work right away, lower "Ability score where the bonus starts" or set the flat bonus to 10.
> Even occasions with a bonus of 0 are left in the log in the form `補正なし: dexterity=12 (基準 15 以下)` (no adjustment: dexterity=12, at or below the baseline of 15),
> so you can tell there whether it is working.

| Setting | Meaning |
| --- | --- |
| Ability score where the bonus starts | Default 15. No adjustment up to this value. Exceeding it by even 1 point gives the first step |
| Ability points per step | Default 3 |
| Bonus per step (%) | Default 4. The percentage added directly to the success rate |
| Cap on the ability bonus (%) | Default 20 (capped at ability score 28 and above). With 0, ability scores have no effect |
| Cap on the ability penalty (%) | Default 0 (even a low ability score is never worse than the game without this MOD). With 1 or more, the amount below the baseline decreases by the same step |
| Flat bonus for every roll (%) | Default 0 (stays at the level of the game without this MOD, with only ability differences mattering). With 10, a uniform +10% |
| Allow steps finer than 10% | Default ON. See "Steps finer than 10%" below |
| Which score to read | Default `raw` (the original ability score). With `condition`, it is the value reduced by injury and stamina |

## Steps finer than 10%

The game's chance is `persuasiveness x 10 + 20`, so as long as persuasiveness is passed as an integer,
it moves only in 10% steps.
To produce a step such as 4%, a fractional persuasiveness must be passed (`5.4` gives 74%),
and this MOD does that by default.

If the build does not accept fractions, it automatically rounds to an integer and puts it in again (the step becomes
10%, but the bonus itself still works).
The fact that it rounded appears only once in `out\event_roll.log`.
If you want to run in 10% steps from the start, turn "Allow steps finer than 10%" OFF.

This fractional route has been confirmed in the real game.
The game receives `persuasiveness 5.6` / `7.6` as they are,
and the line indicating rounding has never appeared.
I have not checked whether the chance really moves in 4% steps,
so if something seems off, please turn this setting OFF.

## It also applies to free input in towns and conversations

The game has two systems of checks.
Free input in towns, facilities, and conversations uses a different mechanism, and the chance is decided by
the LLM itself (ability scores are not in that prompt either).
This MOD adds the same bonus there too.

However, the LLM does not say "which ability score this check is for" there.
So it is inferred from the action text:

| Setting | How it works |
| --- | --- |
| `llm` (default) | The action text is passed and the LLM is asked just one question, to choose one of the six. Each check adds one short inference |
| `keywords` | Decided only by a table of phrases. No extra inference occurs, but only about half get decided (56% in 190 real samples). When it is not decided, there is no bonus |
| `off` | This route is not touched |

The question and answer of `llm` remain in `output_data\<world>\<PC>\mod_ability_for_action\`.
A timeout is provided in case no answer comes back.
If it fails, it falls back to `keywords` (stopping the response to free input would do more harm).
The same action text is not asked again.

The meaning of action input does not change.
The scoring of "how plausible the action is" is left to the LLM,
and only the character's strength is added from here.
It also does not touch the occasions where the LLM judged "certain success" or "certain failure" (8% of all inputs).

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| I can't tell whether it is working | `out\event_roll.log`. Each check outputs one line in the form `能力値補正: dexterity=26 -> +16%(能力値) +10%(底上げ) \| 説得力 5 -> 7.6 \| 確率の見込み 70% -> 96%` (ability adjustment: dexterity=26 -> +16% (ability) +10% (flat bonus) \| persuasiveness 5 -> 7.6 \| expected chance 70% -> 96%) |
| `能力値を読めなかった` (could not read the ability score) appears | That character holds ability scores in a form different from usual. Only the flat bonus is working. Please report it with this line attached |
| `説得力を書き換えられなかった` (could not rewrite the persuasiveness) appears | A game update changed the type of the return value and it no longer accepts assignment. The check proceeds as in the original game, so there is no harm |
| It is too easy | Set "Flat bonus for every roll (%)" to 0, and if it is still easy, lower "Cap on the ability bonus (%)" to 1 |
| I still fail all the time | Look at `能力値=` (ability score=) in the log above. At 15 or below, no adjustment is added (the same chance as the game without this MOD). Ability scores grow only through training at inns, so train there if you want to raise them |
| Only `補正なし` (no adjustment) appears | The character's ability scores are at or below the baseline (default 15). Right after creation, 9 to 16 is normal, so this is expected. To make it work right away, lower "Ability score where the bonus starts" |
| Actions in towns became heavy | Setting "Also apply to free actions" to `keywords` removes one inference per check. `off` returns to the original |
| It is checked with a wrong ability score | The `mod_ability_for_action:` line in `out\event_roll.log` shows the ability score the LLM chose. `keywords` is sometimes more straightforward |
| The chance still moves in 10% steps | Check whether `説得力に端数を入れられないビルド` (a build that cannot take a fractional persuasiveness) appears in the same log. If it does, the step is 10% (the bonus is working) |

<!-- ja-source: 0=da39a3ee5e 1=a24d8d2e44 2=88da56122c 3=bc6d5686c3 4=ed2036ed3f -->
