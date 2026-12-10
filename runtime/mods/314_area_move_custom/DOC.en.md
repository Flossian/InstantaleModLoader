# `314_area_move_custom`: Change the days, fare, and wording of area travel

Travel from land to land is fixed at `On foot (3 months)` (`徒歩(3ヵ月)`) and `Carriage (1000G)` (`馬車(1000G)`).
This MOD lets you change those days, the carriage fare, and the wording during travel from the settings.

The buttons show the actual days.
If you set walking to 14 days, the button on the confirmation screen becomes `On foot (14 days)`, and you really arrive in 14 days.
The value used for display and the value that advances the calendar are the same setting, so the display and the reality never disagree.

All defaults are the values of the game without this MOD (walking 90 days, carriage 14 days, 1000G),
so left as is, this MOD changes no behavior.
Only the items whose settings you moved from the original values take effect.
The one exception is the display of the carriage button: the game without this MOD shows the carriage's required days nowhere (while walking shows
`3 months`), so even by default it shows the days as `Carriage (1000G, 14 days)`.
The 14 added is the measured original value and is the same as the days it actually takes.

```text
[Vanilla game]        On foot (3 months)  /  Carriage (1000G)
[Default = installed] On foot (3 months)  /  Carriage (1000G, 14 days)  <- display only. Behavior is vanilla
[Walking 14 days]     On foot (14 days)   /  Carriage (1000G, 14 days)
[Everything changed]  On foot (30 days)   /  Dragon cart (500G, 7 days)  <- name, fare, and days all changed
```

If you change the name (`{name}`), it affects both the button and the wording during travel.
The wording is a template,
and you can use `{name}` (the name of the means), `{target}` (the destination), `{origin}` (the starting point), `{days}` (days), and `{price}` (fare).
If you leave it empty, the game's wording is used.

## Currency notation (pairs with `130_`)

Templates are written in the game's own way of saying it without this MOD (`G` / `Gold`).
If `130_currency_unit` has replaced the notation, the loader's shared module (`ui.rewrite_coins`) fixes it to that notation after assembly
(`Carriage (1000G, 14 days)` -> `Carriage (1000 yen, 14 days)`).
When reading the fare from an on-screen label, the shared module (`ui.parse_coin`) also reads both notations.
This MOD holds no notation of its own and does not read the values `130_` saved.

For walking, if the days are still the original value, the button display is also the game's (the `3 months` notation remains.
Only the name is replaced).
If you change the days, it takes the form `On foot (14 days)`.
For the carriage, as above, it always appears in the form `{name} ({price}G, {days} days)`.

The fare change uses a prepaid adjustment method: before the game deducts the fare (the original 1000G),
the money is shifted by the difference.
The deduction becomes exactly the set amount in one go,
and no confusing action such as "deduct 1000 and then refund" appears on screen.
Even when your money is "at least the set fare and less than the original 1000G",
the adjustment lets you board without being rejected by the balance check.

## Distance adjustment for far towns (pairs with `325_`)

A road opened with `325_road_opening` (Find a new road) looks to the game like a road to a neighboring town,
so however far away it is, it stays at 90 days on foot and 1000G by carriage.
This MOD makes the days and carriage fare heavier according to the opened road's "number of towns in between" (the value `325_` recorded when it was opened). The button also shows the adjusted values.

```text
[Neighboring town]                       On foot (3 months)  /  Carriage (1000G, 14 days)  <- no adjustment applies
[Road opened with 2 towns between, multiply] On foot (3 months)  /  Carriage (3000G, 30 days)  <- x(1+1.0x2)=3. Days are capped (walking 90 days, carriage 30 days)
[Same, add (7 days/500G)]                On foot (3 months)  /  Carriage (2000G, 28 days)
```

- Multiply (default): both days and carriage fare are x (1 + factor x number of towns in between)
- Add: a constant is added to the days and the carriage fare for each town in between
- off: no adjustment (as before)

Ordinary travel between neighbors has 0 towns in between, so it does not change. If `325_` is not installed, nothing happens.

A cap is applied to the days increased by the adjustment (walking 90 days, carriage 30 days; changeable in the settings).
Since travel without this MOD is a uniform 3 months, by default it does not exceed that.
The value after the cap is shown on the button (with multiply and 4 towns in between, walking is 90 rather than 450, and the carriage is 30 rather than 70). There is no cap on the fare.

## Settings

| Setting | Meaning |
| --- | --- |
| Days on foot | Default 90 (the original value = 3 months). Not touched if left at 90 |
| Days by coach | Default 14 (the original value). If left at 14, the actual days are not touched (the button shows the days even by default) |
| Coach fare | Default 1000 (the original value). Not touched if left at 1000. With 0, it is free. You cannot board if your money is below this amount |
| Name for walking / Name for the coach | Default "On foot" and "Carriage". Goes into `{name}` in the buttons and wording |
| Walk button label / Coach button label | Default `{name} ({days} days)` / `{name} ({price}G, {days} days)`. Walking takes this form only when you change the days; the carriage always does |
| Departure and arrival lines | By default the two departure lines are templates (the content is the same text as the game without this MOD). Empty means the game's own. The carriage text has the amount embedded in the sentence by the game, so when you change the fare, the default template aligns the amount in the sentence with the actual deduction |
| Distance scaling for far towns | Default "multiply". Applies only to roads opened by `325_`. Off returns to the previous behavior |
| Multiply factor per settlement | Default 1.0 (x2 for 2 towns away, x3 for 3 towns away) |
| Days added per settlement / Fare added per settlement | Default 7 days and 500G. Used only for "add" |
| Cap on days on foot / Cap on days by coach | Default 90 days and 30 days. Caps the days increased by distance scaling here |

There are two kinds of settings.
The Per World settings incorporate a proposal by MoririnJP (PR #11).
Both are changed from the bundled screen (`tool.py`) opened with `Settings…` in the settings column.

| Kind | Scope | Location |
| --- | --- | --- |
| All Worlds | All worlds | `settings\mod_settings.json` (same as other MODs) |
| Per World | That world only | `state\area_move_custom\<world name>.json` |

Per World settings hold only the items that differ from All Worlds settings.
If everything is the same, no file remains and that world follows the All Worlds settings.
In the game, each time the confirmation screen opens, it identifies the world (`state.world_key`) and overlays that world's Per World settings,
and when you leave the world it returns to the All Worlds settings.
When you change the All Worlds settings, inject again. Per World settings are reread the next time the confirmation screen opens.
Nothing is written to the save.

It can be used together with `307_area_move_dungeon` (Take the dangerous road).
The move after completing the road borrows the walking route,
so if you shortened the walking days, that applies there too (you arrive in the smaller number of days. The direction of increase by distance scaling does not break the cap of `307_`).

## Integration API for other MODs (version 3)

The current days and fare of town travel (the effective value per destination, with distance scaling applied to the settings)
are placed in the loader's integration API `durations` (`TECH.md` §3.3.2).
A MOD that wants to match the length of town travel reads from there. This MOD does not know who reads it.
If the settings are at their defaults, the returned values are also the original values (walking 90 days, carriage 14 days, fare 1000G),
and if you remove this MOD, the integration API returns to the original values.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The button display does not change | For walking, if the days stay at the original value (90), the display also stays original (by design). The carriage should show `Carriage (1000G, 14 days)` even by default, so if it does not, look for a `label:` line in `out\area_move_custom.log` |
| The days do not advance as set | The `days:` lines in the same log. If there is not a single one, the day advance of your build does not pass through `elapse_days` |
| The amount in the carriage wording is wrong | The game without this MOD says "paid 1000 gold" however you change the fare. The default template aligns the amount with the actual deduction, so if you emptied "Departure line by coach", put it back |
| The fare is deducted oddly | The `fare:` lines in the same log list the breakdown of the prepaid adjustment and the deduction. If `WARN fare:` appears, please report it with that line attached |
| I cannot board the carriage with little money | If you have less than the set fare, this is by design ("(Not enough for the carriage fare of ...G...)" is shown). If you cannot board with less than the original 1000G, your build may check the balance before the confirmation screen. Please install `217_probe_area_move` in debug mode and record it |
| An opened road gets no adjustment | Check whether there is a `hops:` line in `out\area_move_custom.log`. If not, `325_`'s record (`state\road_opening\<world name x protagonist name>.json`) has no road for that section, or the record has no `hops` (a road opened with an older version of `325_`). Also check that the distance scaling setting is not off |

<!-- ja-source: 0=da39a3ee5e 1=bf45636518 2=21054c4533 3=4adca1fdf2 4=630930d2ca 5=1718cef650 6=181bf2383e -->
