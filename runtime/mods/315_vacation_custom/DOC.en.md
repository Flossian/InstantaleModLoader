# `315_vacation_custom`: Change the length of inn stays, the rooms, and the room prices

For inn stays, the length is left to the game, and the rooms are fixed at four.
The length is shown on the button as `Stay (3 months)` (`宿泊する(3ヵ月)`), but it is a variable formula that grows from
3 months with the player's age (7 months at age 49 in what I measured).
The rooms are `Doghouse (0G)` / `Simple Bed (10G)` / `Private Room (100G)` / `Luxury Room (1000G)`.
This MOD lets you change the stay length, the room names, and the room prices from the settings.

All defaults are the values of the game without this MOD (the names of the four rooms and 0/10/100/1000G.
The length is "Default" = as in the game), so left at the defaults, this MOD changes no behavior.
Only the items whose settings you moved from the defaults take effect.

The stay length is a choice:
`Default / 1 week / 2 weeks / 1 month / 2 months / 3 months / 4 months / 6 months`.
You can also choose short weekly stays that the game does not have (staying only 7 or 14 days for one room charge).
Furthermore, to match the game's own length being a variable formula by age,
an age-based addition can be applied to the chosen length (ON/OFF, default ON):

```text
Up to your 20s  as is            30s      +1 week / +1 month
40s      +2 weeks / +2 months    50s and over  +3 weeks / +3 months
The cap is 4 weeks / 6 months. The weekly addition applies when a weekly length (1 or 2 weeks) is chosen,
and the monthly addition when a monthly length (1 month or more) is chosen.
```

```text
[Vanilla game]          Stay (3 months) -> Doghouse (0G) / Simple Bed (10G) / Private Room (100G) / Luxury Room (1000G)
[1 week, 30s]           Stay (2 weeks) -> "You decided to stay for 2 weeks." It ends in 14 days
[1 month, 40s]          Stay (3 months) -> The same number of months as the game, so effectively nothing changes
[Rooms changed example] Corner of the stable (5G) / Shared room (10G) / Private Room (100G) / Royal Chamber (300G)
```

The display and the reality never disagree (the same promise as `314_area_move_custom`).
The length and price shown on the button are the set values themselves,
and the values passed to the game are the same set values (computed from the same calculation, including the age addition).
Even if you change a name, the contents of the room (how restful it is, the background of each room) stay as they were.
For weekly lengths, the game's "You decided to stay for 1 month." is also replaced with the actual length.

The room price change uses the prepaid adjustment method (the same as `314_`): before the game deducts the original room price, the money is shifted by the difference.
The deduction becomes exactly the set amount in one go.
You can stay even when your money is "at least the set room price and less than the original room price".
If you have less than the set amount, it is refused at the moment you press the button with "(Not enough for the room price of ...G ...)".

| Setting | Meaning |
| --- | --- |
| Stay length | Default "Default" = as in the game (the game without this MOD grows from 3 months by age). Weekly lengths become short stays for one room charge |
| Age-based length bonus | Default ON. Adds 30s +1, 40s +2, 50s and over +3 (weeks/months) to the chosen length. Has no meaning with "Default" |
| Room names (x4) | Default `Doghouse`, `Simple Bed`, `Private Room`, `Luxury Room` (the game's values). Goes into the button display |
| Room prices (x4) | Default 0 / 10 / 100 / 1000 (the game's values). Not touched if left at the default. With 0, it is free. You cannot stay if your money is below this amount. You can also make the free doghouse paid |
| Room button label / Stay button label | Default `{name}({price}G)` / `Stay for {length}`. Redisplayed in this form only when you changed an item |
| Stay-start line (week stays) | Default `You decided to stay for {length}.`. Empty means the game's own (the wording then stays at 1 month) |
| Match the text sent to the AI to these settings | Default ON. For weekly lengths, aligns "a stay of several months" in the description, the length, room names, and room prices spoken by the innkeeper, and the innkeeper's memory of the stay to the current settings. When OFF, only the description and the innkeeper keep stating the original length and price |

> Rooms are told apart by the game's internal room names (`kennel` / `bunk` / `private_room` /
> `luxury_suite`; values observed in the real game).
> In a build where a game update changed those names,
> they are told apart by the label's price (0/10/100/1000).
> A room that cannot be told apart either way is not touched (to avoid creating the mismatch where only the display changes and the reality does not).
> In that case `unknown room` is left in `out\vacation_custom.log`.
>
> With weekly lengths, the AI's description is aligned too.
> The game writes the number of months into the text it passes to the AI, as in "stayed several months in this area" (measured),
> so left as is, even a two-week stay would be described as "a stay of several months".
> Only during weekly stays, this MOD
> corrects that number of months to the actual length ("Match the text sent to the AI to these settings". Default ON,
> and when OFF it stays as in the game).
> It also corrects "during a vacation of several months" in the closing of the interaction.
> If you load a save made in the middle of a stay and choose an activity right away, it is corrected with the length of the current settings too.
> For monthly stays, nothing is done to the description text.
>
> The innkeeper also speaks according to the settings.
> With a 1-week setting, they say "an inn by the week", and tell you the changed room names and room prices (including amounts changed by town incidents).
> The innkeeper's memory of the stay is also kept with the actual contents, such as "1 week" or "shared room".
> Memories that already exist and conversations already held are not corrected.
> The memories are aligned only when the game's language is Japanese.

## Integration API for other MODs (version 5)

The current stay length (the months and days decided by the settings and age) is placed in the loader's integration API
`durations` (`TECH.md` §3.3.2).
A MOD that wants to match stays at your own house to the inn (`330_real_estate`) gets it from there.
This MOD does not know who gets it. For "Default" it returns None, and
the integration API falls back to the game's formula. If you remove this MOD, the integration API's value goes away too.

The set room price is placed in the same way in the loader's price integration API `prices` (`TECH.md` §3.3.4).
MODs that make stays at your own buildings free (`330_real_estate` / `331_facility_investment`)
add the amount obtained there beforehand.
So whether you raise or lower the room price with this MOD, their free stays are never off by even 1G.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button display does not change | A room whose name and price are both at the defaults keeps the original display (by design). A monthly length that becomes the same number of months as the game through the age addition also stays original (by design, because effectively nothing changes). If you changed it and it does not change, look for a `label:` line in `out\vacation_custom.log` |
| The room price is not deducted as set | The `price:` lines in the same log. If "the game did not charge" appears, your build collects the room price elsewhere (money is never off by even 1G, but the setting has no effect). Please install `218_probe_vacation` in debug mode, record it, and report with the log attached |
| I chose a weekly length but the days did not shrink | The `days:` lines in the same log. If there is not a single one and `WARN stay: ... no elapse_days call` appears, the day advance of the stay in your build does not pass through `elapse_days`. Please record with `218_probe_vacation` and report |
| The age addition has no effect | If the same log has `age: cannot read app.player.age`, it is a build where the age cannot be read (it runs without the addition). Please report it with the log attached |
| I cannot stay with little money | If you have less than the set room price, this is by design ("(Not enough for the room price of ...G ...)" is shown). If the room button itself does not appear with less than the original room price, your build may be checking the balance before the room choice. `218_probe_vacation` records the money at the time of the room choice |
| Staying on charges the room price and the days twice | By design (the game itself is built that way. `Stay longer` (`まだ宿泊する`) collects the room price and advances the days one more time. Measured in the real game) |
| The weekly length is set, but the description says "several months" | Check that "Match the text sent to the AI to these settings" is not OFF. If it is ON and still not corrected, look at the `prompt at` lines in `out\vacation_custom.log`. If `kept as is:` appears, that activity's prompt uses a phrasing not yet known (the passage appears in the log, so if you report it with that attached, it can be added) |
| The innkeeper states a length or price different from the settings | Check that "Match the text sent to the AI to these settings" is not OFF. If it is ON and still not corrected, look at the `keeper:` lines in the same log. If `WARN keeper: the inn terms did not match` appears, a game update changed the instruction text |

<!-- ja-source: 0=da39a3ee5e 1=34ba26977e 2=7d58008c25 3=d14bff5a20 -->
