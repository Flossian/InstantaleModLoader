# `332_training_custom`: Change the training hall's fee, the amount of training, the length of one step, and whether you can retrain

At the training hall, the fee is fixed at 300G and one training session is 3 years.
When you choose one training option, the calendar advances by that many years at once (1 year = 365 days).
If you choose `Learn new skills (3 years)` (`新たな技を学ぶ(3年)`) it is 1095 days, and even `Train only (1 year)` (`ただ鍛える(1年)`) is 365 days.
The protagonist ages 3 years, and the world also advances 3 years.
This MOD lets you change those three things from the settings.

The default values are all the values of the game without MODs (300G, 3 years, and a base period of 1 year with multipliers 1/2/2/3),
so with the defaults this MOD does not change behavior.
Only the items whose settings you move away from the default take effect.

## The length of one step is "base period × multiplier"

The base period is the calendar that advances with one session of the shortest training (`Train only`), and
you choose it from `1ヵ月 / 2ヵ月 / 3ヵ月 / 6ヵ月 / 1年` (1 month / 2 months / 3 months / 6 months / 1 year).
The other training options are decided by their multiplier, and the multiplier can be changed per training option.
The default multipliers (1/2/2/3) are the same as the number of years in the game without MODs, so
if the base period stays at "1 year", nothing shifts by even a day.

```text
[Plain game = base 1 year]   Train only (1 year)    Build fundamentals (2 years)   Hone techniques (2 years)   Learn new skills (3 years)
                             365 days               730 days                       730 days                    1095 days
[Base 1 month]               Train only (1 month)   Build fundamentals (2 months)  Hone techniques (2 months)  Learn new skills (3 months)
                             30 days                60 days                        60 days                     90 days
[Base 3 months]              3 months               6 months                       6 months                    9 months
[Base 1 month, Train only ×6] Train only (6 months)                                The others stay at 2/2/3 months
```

The buttons show the period that actually passes, so the display and the reality do not disagree
(the same promise as `314_area_move_custom`).
With the default settings, that string matches the game's display (`Train only (1 year)`), so nothing changes by even one character.

## The number of actions you can take is counted separately from the calendar

The amount of action available in one training session is fixed (3 in the game without MODs),
each action's cost is subtracted from it, and you graduate at 0.
The costs are `Train only` 1, `Build fundamentals` 2, `Hone techniques` 2, and `Learn new skills` 3.
What is decided is the count, not the period.
So with 3, "`Learn new skills` once" and "`Train only` three times" end the same way.

The cost, and the check that lists only the actions you can pay for with what remains,
are inside the game and do not even appear in the arguments.
So this MOD does not touch them and changes only the calendar.

As a result, the number of actions you can take in one training session does not change even if you change the multipliers.
Even if you set `Learn new skills` to ×1, the game treats it as having used 3, so you graduate on the spot.

The game states this number in years (`Three years remain`).
The setting that rewrites the on-screen wording to the actual period is in the section below.

When you change the count, the game writes the original count only on the single line right after training starts.
From the second line on, the game also counts with the new count, so that part is correct.
This MOD knows the count it passed, so it rereads only that one line with the setting value
(both the screen and the "remaining training years" in the prompt sent to the AI).
When it rereads, `the start line still said N year(s)` is left in `out\training_custom.log`.

## The wording "N years" also becomes the actual period

The game states both the remaining amount and the result of one step in years.
As it is, when you shorten the base period, the calendar shrinks while only the wording stays in years.

```text
[The game's phrasing]                   [With base 1 month]
Three years remain.                     Three months remain.
You trained relentlessly for a year.    You trained relentlessly for 1 month.
Two years remain.                       Two months remain.
```

Only the wording that appears during the training screens is fixed, and the wording of other scenes is not touched.
With the default settings, the result is the same string, so nothing changes by even one character.
If you do not want it fixed, turn OFF the setting "Also fix the wording 'N years' to the actual period"
(then only the calendar shrinks and the wording stays in the game's phrasing).

The 3 in `あと3年間` (three years remain) is the amount of training the game counts, so converting to the calendar can produce a range.
If you have changed the multipliers from the default ratio (1/2/2/3),
the length differs depending on whether the remaining 3 years are filled by "one 3-year session" or "three 1-year sessions",
so in that case the shortest and longest are shown, like `あと3ヵ月〜18ヵ月。どうする？` (Three to 18 months remain. What will you do?).
If the multipliers stay at the default ratio, it is a single length.

The text the AI wrote is not touched.
Sentences such as `これからの三年間、私が責任を持って…` (For the next three years, I will take responsibility...) also state years,
but those appear in kanji numerals in the middle of a sentence, and they refer to the whole training rather than one step,
so rewriting them by the step length would make the numbers disagree (confirmed with four measured sentences. VERIFICATION.md §3.64).
What is fixed is the prompt before it is passed to the AI (next section).

## Retrain at a facility you have already graduated from (default ON)

The game without MODs refuses a second session at a facility you have already graduated from
(`十分に学んだ。これ以上ここで得るものはないだろう。` (You have learned enough. There is nothing more to gain here.) Neither the fee nor the days move).
With this MOD installed, you can take it (unlike the other settings, only this one has a default that is not the value of the game without MODs).
If you want it to refuse as the game does, turn the setting OFF.

The cause of the refusal is the trained flag on the facility (`config["trained"]`).
In the record of the training hall you graduated from (`state\modfacility\<世界×主人公>.json`),
`snapshot.config.trained = True` is set (measured.
There is no item with the same name on the `savedata.json` side; the facility itself holds it).

While "Retrain at a facility you have already graduated from" is ON, that flag is deleted together with its key.
Putting in `False` is not enough (it kept being refused in the real game).
In the config of a training hall you have never graduated from (`<別の道場名>` (another training hall's name) in the same world), the key itself does not exist,
so what the game looks at appears to be the presence of the key, not the value. The facility is put in the same state as an untrained one.

```text
[Plain game]  Take training (300G) → You have learned enough. There is nothing more to gain here.
[ON]          Take training (300G) → (since the flag is not set) training starts as usual
```

If the flag is not set, the game goes through the same processing as a facility you have not graduated from.
The fee, the preparation (the master's image and the background), the choices, and the wording are all the game's.
This MOD does just two things: deleting the flag at the moment you press the button, and
deleting the flag that is set again by graduating before the next session.
When the facility cannot be read, a WARN is left in `out\training_custom.log`.

## The years in the prompt sent to the AI are also fixed

The game also writes the number of years into the prompt.
If the prompt is not fixed, even when the screen says `Three months remain`, only the master's lines keep saying "three years".
The following four places in the prompt are fixed (measured. `output_data\<世界>\<PC>\training_conversation_starter\N.json` and others).

```text
- Remaining training years: 3 years      →  - Remaining training period: 3 months
...in exchange for spending the cost and 3 years of time...  →  ...the cost and 3 months of time...
- If they ask to enroll: spend 3 years...  →  ...: spend 3 months...
Spent 3 years mastering a new skill...   →  Spent 3 months mastering a new skill...
```

The markers for replacement are phrases that appear only in the training prompt.
If `N年` (N years) alone were the marker, it would also rewrite what is in the same prompt:
`…は指導者<相手の名>のもとで3年間の過酷な基礎訓練を終え` (finished 3 years of harsh basic training under the instructor <name>) (the life log. It is written after the training and carried into every later prompt), and
`この土地に合計2年暮らしている` (has lived on this land for 2 years in total) (ties to the land).
Both are records of the past, so rewriting the period afterward would make them wrong.
It is left in `out\training_custom.log` as `prompt at <経路>`, and
when it is a training prompt but nothing matched, that passage appears in `kept as is`.

| Setting | Meaning |
| --- | --- |
| Training fee | Default 300G (the game's value; fixed regardless of facility). If it stays 300, nothing is touched. 0 is free. If you lack money, it refuses at the moment you press, with "(Not enough for the training fee ...)" |
| Actions per training session | Default 3 (the game's value). Each action's cost (1/2/2/3) is subtracted from this, and you graduate at 0. What is decided is the count, not the period. The game states this number in years, so the screen shows "Three years remain" |
| Base period of one step | Default "1 year" (the game's value = 365 days). Choose from `1ヵ月 / 2ヵ月 / 3ヵ月 / 6ヵ月 / 1年` (1 month / 2 months / 3 months / 6 months / 1 year) |
| Multiplier per training option ×4 | Default 1 / 2 / 2 / 3 (the same as the game's years). How many times the base period |
| Display of the take-training button | Default `{name}({price}G)`. Redisplayed in this form only when you change the fee |
| Display of the training option buttons | Default `{name}({length})`. `{length}` is the period that actually passes (`3ヵ月` (3 months), `2年` (2 years)). `{days}`, `{factor}`, and `{base}` can also be used |
| Retrain at a facility you have already graduated from | Default ON. It deletes the facility's trained flag (`config["trained"]`), so training starts the same as at a facility you have not graduated from. If you turn it OFF, it refuses as in the game without MODs ("You have learned enough. ..." and neither the fee nor the days move). A facility where you started training while ON has had the flag deleted, so it does not refuse even if you turn it back OFF |
| Also fix the wording "N years" to the actual period | Default ON. Fixes `あと3年間` (Three years remain) and `一年間、ひたすら鍛錬した。` (You trained relentlessly for a year.) shown during training to the actual period. With the default settings, nothing changes by even one character |
| Also fix the years in the prompt sent to the AI | Default ON. Fixes things like `残り訓練年数: 3年` (Remaining training years: 3 years) in the prompt to the actual period. If OFF, only the master's lines keep speaking in years. The life log and ties to the land (records of the past) are not touched |
| Line for when the fee is not enough | Default `（訓練の代金{price}Gに足りない ― 手持ち{gold}G）` (Not enough for the {price}G training fee: you have {gold}G) |

There are two kinds of settings (the same form as `314_` / `130_`).
The settings in mod.json are the all-world settings,
and if you open "Per-world training hall settings" (`ワールド別の訓練所設定`) on the loader's settings screen, you can override them per world.
You can use it like this: make the training hall cheaper only in that world, or make training shorter only in that world.
The per-world settings go into `state\training_custom\<世界名>.json`,
containing only the items that differ from the all-world settings (if everything is the same, the file is deleted).

> The training options are told apart by the game's internal type names (`simple` / `fundamental` / `train_skill` /
> `learn_new_skill`. Values observed in the real game).
> In a build where a game update has changed those names,
> the number of years the game itself states (the `(N年)` on the button, and the days that came in `elapse_days` ÷ 365) is
> used in place of the multiplier, so the base period setting still takes effect.

## Integration with other MODs

The training calendar is placed in the loader's integration API `durations` (TECH.md §3.3.2).
The integration API holds "days per step = years of the activity × days per year", so
the base period goes into `days_per_year` and the multipliers go into `activity_years` (the multiplication has the same form).
A MOD that wants to match the length of training obtains it from there.
This MOD does not know who obtains it. If you remove this MOD, the integration API's values also return to the formula of the game without MODs.

The side that changes the days also submits its wish to the loader's common hook (there is only one wrapper that hooks the day advance), so
even if another MOD is involved in the same day advance, the decision is made in one place in the loader.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The fee is not deducted as set | The `price:` line in `out\training_custom.log`. If "the game charged its own 300" appears, your build decides the fee somewhere other than the arguments (the difference is returned on the spot, so your money adds up). Install `231_probe_training` in debug mode, record, and please report with the log |
| The period does not change | The `phase:` and `days:` lines in the same log. If `WARN phase: no elapse_days call` appears, your build's training day advance does not go through `elapse_days`. Please record with `231_probe_training` and report |
| You lowered the multiplier but graduation did not come sooner | By design. What decides the number of steps is the number of years the game counts, and the multiplier changes only the length of the calendar (see the note above) |
| The button display does not change | If the fee is the default 300G, the base period is "1 year", and the multipliers are default, the display stays original (by design; in effect nothing changes) |
| Only the training option buttons' display does not change | The `no activity and no years in the phase label` line in the same log. In a build where neither the type nor the years can be read, nothing is touched |
| The wording stays in years | If "Also fix the wording 'N years' to the actual period" is OFF, that is by design. If it is ON but not fixed, look at the `text passing through` line in `out\training_custom.log`. If the game's phrasing has changed from the four measured sentences, that sentence appears there |
| The AI's description keeps saying "three years" | Check that "Also fix the years in the prompt sent to the AI" is not OFF. If it is ON but not fixed, look at the `prompt at ... kept as is:` line in `out\training_custom.log`. If the game's phrasing has changed from the four measured ones, that passage appears there. Note that life logs written in the past (`3年間の過酷な基礎訓練` (3 years of harsh basic training)) are carried as they are, so descriptions of earlier training stay in years (by design) |
| You cannot take training when you have little money | If it is less than the fee you set, that is by design. If you are refused with less than the original 300G, it is the game's own check |
| You cannot take it because of "You have learned enough" | If "Retrain at a facility you have already graduated from" is OFF, that is by design (the same as the game without MODs). If it is ON but refused, check whether `retrain: dropped the 'trained' mark` appears in `out\training_custom.log`. If it does not, your build decides the refusal somewhere else (please record with `231_probe_training` and report) |
| You are told `<エリア>の風は今日はここまでのようだ。` (The wind of <area> seems to be done for today.) and it does not progress | The game is refusing that training. In the real game it appeared only with the construction of versions 5 to 7 (the runs that skipped the preparation processing), and has not appeared in version 9. If it appears, install `231_probe_training` (version 2), record, and report with where in the step it turned back |

<!-- ja-source: 0=da39a3ee5e 1=afaa5b7d57 2=ffd0e5889a 3=ad8eab4293 4=07ee9cd233 5=7b608f0b30 6=35fc4a73cc 7=25c31defa0 8=5b1de52d1e -->
