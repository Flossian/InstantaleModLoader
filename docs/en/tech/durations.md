# Durations and days

Only the loader hooks `elapse_days`. MODs register functions that return the number of days they want, and processing before and after days advance.

## 3.3.2 Durations the game decides (`durations`)

A MOD that changes a duration registers a function that returns the duration with the loader.
A MOD that refers to that duration can get it with a loader function, without knowing which MOD changes it.

```python
from instantale_modloader import durations

# A MOD that changes a duration. Return None to leave the game's value
durations.declare(durations.INN_STAY, stay_for,
                  owner=ctx.mod_name, write=write)

# A MOD that refers to a duration. The return value is always a dict. If nothing is registered, the value of the game's formula
plan = durations.inn_stay(app)          # {"months", "days", "length", "source"}
days = durations.inn_stay_days(app)     # months * 30 if there is no days
```

| Kind | Items of the return value | Function to register | Function to refer with | Value without MODs |
|---|---|---|---|---|
| `INN_STAY` | `months` / `days` / `length` | `fn(app)` | `inn_stay(app)` | 3 months plus an addition by age, capped at 6 months (GAME.md [§2.17](../game/growth.md#217-experience-level-and-training)) |
| `AREA_MOVE` | `walk_days` / `coach_days` / `coach_fare` | `fn(app, target_area_id=None)` | `area_move(app, target_area_id)` | 90 days / 14 days / 1000G |
| `TRAINING` | `days_per_year` / `course_years` / `activity_years` | `fn(app)` | `training(app)` | 1 year = 365 days, 3 years at the start, activities are 1/2/2/3 years (GAME.md [§2.17](../game/growth.md#217-experience-level-and-training)) |

- `source` is the name of the MOD that returned the value. `""` for the value of the game's formula
- `durations.ask(kind, app, **values to pass)` returns the return value of the registered function as it is. None if nothing is registered
- If the registered function raises an exception, if its return value is not a dict, or if `months` of `INN_STAY` cannot be converted to an integer, a `WARN` is logged and the value of the game's formula is used. For `AREA_MOVE` and `TRAINING`, only the items that are missing or cannot be converted take the game's value
- If two MODs register for the same kind, the later registration takes effect, and this is logged ([§3.3.1](load-order.md#331-when-two-mods-write-the-same-value))
- To remove a registration, use `durations.forget(owner)`. The loader removes the registrations of disabled MODs and MODs that failed in `apply` at the end of the application in `boot()`

If there is a value that can actually be observed from the game (such as the number of months in the spec of the inn room's choices), prefer that.

| Implementation | Reason |
|---|---|
| A function is registered, not a value | The value changes with age and settings. With a function, there is no need to register again each time it changes |
| The loader holds the game's formula | A value can be returned even when no MOD changes the duration. Copies of the formula are not scattered over several MODs |

The test of this section is `test_durations.py`.

## 3.3.3 Passage of days, and processing before and after it

If each MOD hooked `elapse_days`, the inner MOD would receive the number of days after the outer MOD had changed it.
So there is only one hook, in the loader (the common hook), where the numbers of days the MODs want are compared and decided.

### Changing the number of days that advance

```python
# Inside apply()
durations.install(ctx, write)          # the common hook. Only one is installed, no matter how many MODs call this
durations.claim_days(owner, days_wish, note=days_note, write=write)

def days_wish(app, days):              # returns the number of days wanted for this call. None if there is no wish
    return {"days": 14, "since": record["moving_at"]}

def days_note(app, days, granted):     # called after the days are decided, also when the wish was not granted
    ...                                # add up the total of the days used here
```

- If there is one wish, that value is used. The number of days can also be increased
- If there are several wishes, the value of the wish with the earliest `since` is used. The remaining wishes are applied only when they are shorter than that value
- `since` is the time the event that caused the wish started (`time.time()`). A wish without `since` comes last in the order. You may also return only the number of days instead of a dict
- If the function raises an exception or the number of days cannot be converted to a number, a `WARN` is logged and that wish is ignored
- For a call in which the game passed 0 days or less, `days_wish` is not called
- When the number of days changed or there were several wishes, the result of the decision is written in one line to the logs of the MODs that made a wish (`days: 90 -> 14 (307_… decided 14; 314_… wanted 30)`)

`since` is compared because the event that started first can be regarded as the cause of that passage of days.
The arrival processing of an area move may run on another thread, and the nesting of calls cannot show which started first.

### Processing before and after days advance

Use `durations.on_days(owner, ctx, before=fn, after=fn)` ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)).
`before` is called before the days are decided, and `after` is called after `orig`.
In `after` you can refer to `call.granted` (the days passed to `orig`) and `call.moved` (the days the in-game date advanced).

### Quests that move you to another area after completion

With a MOD that moves the player to another area after a quest is completed, days advance through that move.
So that a MOD that advances days after a quest is completed does not advance them twice, the MOD that moves the player registers a function that returns whether there is a move, and the MOD that advances days queries the result.

| Function | MOD that uses it |
|---|---|
| `durations.declare_quest_travel(owner, fn)` | The MOD that moves the player. `fn(app, quest_id)` returns whether there is a move as a boolean |
| `durations.quest_travels(app, quest_id)` | The MOD that advances days. Call it before the completion processing of the quest (before `QuestEndManager.execute`) |

### Correcting the days in travel records

The number of days that the game writes in the record of a move (`<旅の記録>` (`<Travel log>`) in `life_log`) is a constant, and does not match the days that actually passed.
If the common hook is installed, `durations.correct_travel_records(app)` is called automatically after an area move and corrects the text, so no processing is needed in the MOD (VERIFICATION.md [§3.126](../../verification/3.126.md)).

When the display language is not Japanese, the text is corrected into text in that language (in English, `5 months` / `20 days`).
The formats of the text come from `TRAVEL_RECORD_FORMS`, and the translations from `i18n.game_patterns` and `i18n.game_translations` ([§5.17](i18n.md)).
Text in a language with no matching format in the table (such as Traditional Chinese) is not changed.

The wrappers of probes (200s) are applied outside the common hook, so they can record the days before they are changed.

## 5.6 The in-game date (`ui.game_day`)

```python
day = ui.game_day(app)      # None if it cannot be obtained
```

There is one date per world (`world.days_elapsed`; GAME.md [§2.16](../game/world-save.md#216-saves)), and the function that advances it is `InstantaleApp.elapse_days`.
Besides `app`, a `World` instance can also be passed.
In a hook on `World.__init__`, `app.world` does not exist yet, so pass the `World` instance.
When there is no `app.world` in the middle of a load, the date is obtained from `world_dict["world_data"]`.

Before the world is built (`before` of `loads`), `app.world` is still the previous world.
Get the date of the save being loaded by passing the save dict: `ui.save_day(call.save_data)`.
A MOD that keeps dated records in its own file removes the records later than this date (for when a save with an earlier date is loaded).

<!-- ja-source: 0=da39a3ee5e 1=572da8bd73 2:3.3.2=ac61849337 3:3.3.3=e580d10685 4=efedeb74ad 5=b2fb55caac 6=d89e1217f5 7=0bec94ec3c 8:5.6=7108d1dee6 -->
