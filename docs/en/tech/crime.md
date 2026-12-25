# Wanted status, guards, confinement, and rumors

Integration APIs through which crime-related MODs pass values and events without referring to each other directly.

| Purpose | Integration API | Section |
|---|---|---|
| Calculate the wanted weight, and pass the nationwide wanted threshold, the end of a pursuer's battle, and the shop price change rate | `wanted` | §3.3.9 |
| Start a guard battle with a specified strength | `guards` | §3.3.10 |
| Determine whether the protagonist is confined in a cell | `confinement` | §3.3.13 |
| Send and receive rumors of deeds without proof | `rumors` | §3.3.45 |
| Record and read the crimes the protagonist committed | `crimes` | §3.3.47 |

All registrations are made inside `apply()`, one per registering MOD (`owner`).
Registrations are ignored if the generation of their `ctx` has ended.
If a registered function raises an exception, it is treated as if there were no registration.

## 3.3.9 Wanted weight and pursuers (`wanted`)

### Weight

The weight is a number that represents how far below 0 the lawfulness is.
It is 0 for an area where the character is not wanted.

| Function | Return value |
|---|---|
| `wanted.weight_of(lawfulness)` | The weight of one area |
| `wanted.total_of({area: lawfulness})` | The total weight |
| `wanted.total_weight(character)` | The total weight over all areas for that character |

### The nationwide wanted threshold

When the total weight is at or above the threshold, pursuers appear even in an area where the protagonist is not wanted.
A MOD that restores the lawfulness over time refers to this value, so that the restoration does not bring the total weight below the threshold.

```python
wanted.declare_hunted(owner, ctx, fn)       # the side that provides the threshold. fn(app) -> threshold of the total weight / None (nationwide wanted status is currently disabled)
line, by = wanted.hunted_line(app)          # the reading side. (None, None) if there is no threshold
```

- If there are several registrations, the lowest value is used
- When there is no threshold, treat it as if there were no nationwide wanted status at all
- With settings where pursuers do not appear, the side that provides the threshold returns `None`

### The end of a pursuer's battle

```python
wanted.on_hunt_end(owner, ctx, fn)          # the side that receives the notification. fn(app, hunt)
wanted.hunt_ended(app, hunt)                # the side that started the pursuer's battle. Called after BattleEndManager.end_phase
```

`hunt` is `{"by", "outcome", "difficulty", "here", "total"}`.
`outcome` is passed the `end_type` of `BattleEndManager` (`'won'` / `'escaped'`).

Only the MOD that started the pursuer's battle calls `hunt_ended`.
A pursuer's battle uses the same battle as the game's guards, so other MODs cannot determine from the battle data whether it is a pursuer's battle.
The MOD that started it sets a flag to `True` in `start_battle` of the manager it built, and notifies once when the battle ends.
When another battle starts, it sets the flag back to `False`.

### The shop price change rate

The size of the change in shop prices in a wanted area (the change rate) and whether prices go up or down (the direction) can be decided by separate MODs.

```python
wanted.declare_shop_pressure(owner, ctx, fn) # the side that provides the change rate. fn(app) -> the change rate in the current area (0 to 1) / None
taker = wanted.shop_pressure_taker()        # checked by the side that provides the change rate. The registering MOD that took over applying it to prices / None

wanted.take_shop_pressure(owner, ctx)       # the side that decides the direction and applies it to prices
rate, by = wanted.shop_pressure(app)        # gets the change rate. (0.0, None) if there is none
```

- While a MOD has taken over the application, the side that provides the change rate does not change prices or show messages. If no MOD has taken it over, the providing side applies the rate to prices by its own rules
- If several change rates are registered, the largest value is used
- If several MODs take over the application, the first in order of name is used

The test is `test_wanted.py`.

## 3.3.10 Starting a guard battle (`guards`)

Starts the game's guard battle with only the strength specified.

```python
guards.install(ctx)                      # call inside apply(). Hooks only once, no matter how many MODs call it
phase = guards.build(app, difficulty)    # returns the battle's manager. If difficulty is None, the strength is not changed. Returns None if it cannot be built
screen.start_phase(app, phase, "衛兵")   # the MOD starts the battle
guards.arm(phase, difficulty)            # change the strength after building. None clears the setting
```

The enemies' names and when to start the battle are decided by the MOD.

| Design | Reason |
|---|---|
| The loader installs only one hook on each of the two functions called from `create_guard_enemies` (GAME.md [§2.20](../game/crime.md)) | If each MOD hooked them, which MOD's strength is applied would be decided by the order in which the wrappers stack |
| The difficulty is replaced only while `start_battle` of a manager whose strength was set with `guards` is running. The setting is cleared when it ends | So that the strength of guard battles started by the game itself is not changed |
| The difficulty argument is the keyword argument `difficulty` if there is one. Among positional arguments, it is the only number if there is one, or the 5th if there are several; if not found, the game's function is called without replacement | Enemy generation does not stop if a game update adds or removes arguments |

## 3.3.13 Determining whether the protagonist is confined (`confinement`)

The game does not change the protagonist's location during a sentence, and has no flag that indicates confinement (GAME.md [§2.20](../game/crime.md)).
The MOD that confines the protagonist registers a function that returns whether the protagonist is currently confined.

```python
confinement.declare(owner, ctx, fn)   # the confining side. fn(app) -> a reason string / None
why, by = confinement.why(app)        # the reading side. (None, None) if not confined
```

- While the protagonist is confined, the reading side does not add choices that switch the location or the screen (quests, movement, hiring, and so on), and does not trigger events that do so (pursuers and so on). If added, the protagonist could get out of the cell
- The confining side returns a reason on those screens inside the cell where the game's sentence buttons are not shown. The screen shown for each year of the sentence can be identified by the presence of those buttons

## 3.3.45 Rumors of deeds without proof (`rumors`)

Crimes for which the protagonist was not wanted are treated as rumors, and change reputation and how factions regard the protagonist.
The sending side does not refer to the receiving MODs, and the receiving side does not branch on which MOD sent the rumor.

```python
rumors.listen(owner, ctx, heard, preview=None)       # the receiving side
heard(app, rumor) -> truthy if it was accepted
preview(app, rumor) -> [(heading, contents, tone), ...] / None (not accepted)

rumors.spread(app, area_id, weight, what, by)        # sends a rumor. Returns a list of the registering MODs that accepted it
rumors.preview(app, area_id, weight, what, by)       # rows describing the result if it is sent / None (no registration accepts it)
```

| Key of `rumor` | Contents |
|---|---|
| `area` | The id of the area where the rumor spreads (a string) |
| `weight` | The weight of the deed (an integer of 1 or more). On the same scale as the lawfulness lost when the protagonist is wanted for it |
| `what` | The name of the deed (a noun). Passed in the language of the prompts |
| `by` | The name of the MOD that sent it (for logs) |

- The size of a rumor's effect is decided by the receiving side
- `preview` is called many times, so it must not change any state. If it accepts the rumor but has no row to show, it returns an empty list
- The rows of `preview` are in the language of the screen. The tone is the same as in `rows` of `board` ([§3.3.12](quests.md#3312-quests-not-shown-on-the-board-and-additional-quest-information-board))
- A rumor whose area is unknown, or whose weight is not an integer of 1 or more, is not passed to any receiving side

The test is `test_rumors.py`.

## 3.3.47 The record of the protagonist's crimes (`crimes`)

All the game keeps is the lawfulness of each area, and a crime that did not get the protagonist wanted is kept nowhere.
MODs that cause crimes record them here, and MODs that change their behavior by crimes read them here.

```python
crimes.install(ctx, write)                                       # inside apply()
crimes.record(app, what, stage, spread=crimes.SECRET, area=None, target="", seen=None, by=OWNER)
crimes.settle(app, area=None, how="fine")                        # marks them as atoned for. Returns the number changed
crimes.leak(app, npc_id)                                         # turns secret crimes that character witnessed into rumors
crimes.rows(app) / crimes.known_to(app, npc_id) / crimes.public(app, area=None)
crimes.weight(app, since_id=0)                                   # the total weight of known crimes not yet atoned for
crimes.rumor_weight(row)                                         # the weight to pass to rumors.spread
crimes.story(app, rows, lang)                                    # text for a prompt
```

| Stage | Crimes | Weight (`weight`) | Weight as a rumor (`rumor_weight`) |
|---|---|---|---|
| `PETTY` | Leaving without paying, minor violence, and so on | 1 | 5 |
| `THEFT` | Theft, smuggling, grave robbing | 3 | 10 |
| `SABOTAGE` | Sabotage, helping a jailbreak | 5 | 20 |
| `ROBBERY` | Robbery | 8 | 20 |
| `KILLING` | Killing | 12 | 30 |

The weight in `rumors` uses the same unit as the drop in lawfulness, so the value of `weight` is not passed to it.

| `spread` | Meaning | Characters who know |
|---|---|---|
| `FOUND` | It was found out | Everyone |
| `RUMOR` | It has become a rumor | Everyone |
| `SECRET` | No one noticed | The companions who were there, listed in `seen` |

- `what` and `target` are passed by the recording side in the language of the prompts
- With `unsettled=True`, `known_to`, `public`, `witnessed`, and `rows` return only crimes not yet atoned for
- Crimes atoned for also stay in the record. `weight` does not count them
- Crimes from before the record began are carried over with `crimes.import_once(app, owner, build)`. It calls `build` only once per save data and `owner`
- When an earlier save data is loaded, crimes, atonements, and rumors dated after it are treated as never having happened ([people.md](people.md)). `last_id` does not go back, so processing that counts crimes after a saved number keeps working
- The record is `state/crimes/<世界>×<主人公>.json`. Nothing is written to the game's `memory` or `knowledge`
- It is a record, not a registration, so it stays even if the MOD that wrote it is disabled

The test is `test_crimes_bonds.py`.

<!-- ja-source: 0=da39a3ee5e 1=c11fff0900 2:3.3.9=6eae7e2058 3=8d8a474433 4=739e1cd239 5=7ab940a69d 6=190709f69f 7:3.3.10=fe7fc0a18f 8:3.3.13=ae4d3449e4 9:3.3.45=a7e498c4f9 10:3.3.47=757d155ac0 -->
