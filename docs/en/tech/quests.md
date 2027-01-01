# Quests

For quest data see GAME.md [§2.9](../game/quest.md). For the events of a quest ending or being abandoned see [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving).

Registrations in `board`, `quest_claims`, `quest_clients`, and `quest_bands` share these rules.

- Register inside `apply()`, one per registering MOD (`owner`). Registering again replaces the previous registration
- A registration is ignored if the generation of its `ctx` has ended (`ctx.superseded()`)
- If `fn` raises an exception, it is treated as having returned nothing (recorded in `errors`)
- Text shown on a screen is translated into the screen's language by the registering side

Inside the `fn` of `quest_claims` and `quest_clients`, do not wait for the lock of the MOD's own saved data.
The MOD on the reading side also calls `fn` while holding its own lock, so waiting causes a deadlock.
Read the saved data and keep a copy only when `lock.acquire(blocking=False)` acquires the lock; otherwise return values from the previous copy.

## 3.3.12 Quests not shown on the board, and additional quest information (`board`)

Exposes to other MODs the quests that are not shown on the guild board and are accepted from a MOD's own screen, and additional information such as a reward changed by a MOD.
A MOD that selects quests from the world's quest list checks `kept_off`.
Otherwise hidden quests are processed too.

```python
board.declare_kept_off(owner, ctx, fn, secret=True)   # hiding side. fn(app) -> a list of ids of quests not shown on the board
board.kept_off(app)                      # reading side. A set of string ids (empty if none)
board.secret(app)                        # reading side. The ids in `kept_off` whose doer is not revealed

board.declare_notes(owner, ctx, fn, story=False)   # side that registers additional information. fn(app, quest_id) -> a dict of additional information / None
board.notes(app, quest_id, story=False)            # reading side. A dict combining the additional information of all MODs

board.declare_listing(owner, ctx, fn)    # side that shows a quest list on its own screen. fn(app) -> {"title": title, "search": text of the search button} / None
board.listing(app)                       # reading side. The MOD's list currently shown (with `owner` added) / None
board.fee(reward, pct)                   # both sides. The amount deducted from the reward at `pct` (%) (rounded down)
```

Every key of the registered dict may be omitted.
The dict returned by `notes` has all the keys.

| Key | Contents | When several MODs register it |
|---|---|---|
| `mult` | Reward multiplier | Multiplied together |
| `stamina` | Amount of stamina the protagonist loses on completing the quest (the lower bound) | The later registration is used |
| `kind` | Name of the kind of quest | The later registration is used |
| `summary` | Text shown instead of the quest summary. An empty string means there is no summary to show | The later registration is used |
| `days` | Days until the quest is withdrawn | The smallest value is used |
| `rows` | A list of `(heading, contents, tone)`. The tone is `"gain"` / `"loss"` / `None` | Concatenated |
| `options` | A list of items that can be switched on and off before accepting the quest. One entry is `{"text", "note", "pct", "on", "press"}` | Concatenated |

`pct` in `options` is the percentage deducted, while the item is on, from the reward after the multiplier (0 if omitted).
`press(app)` only switches the state on the registering side, so the reading side calls `notes` again after the press and redraws.

- The reading side does not select quests in `kept_off`, hide them itself, or subtract them from the count of uncompleted ones. The MOD that registered them implements the hiding and the count adjustment, so subtracting on the reading side too would count them twice
- Register quests whose doer may be known to be the protagonist (the personal requests of `358_`) with `secret=False`. `339_` excludes only the quests in `secret` from the factions' regard
- Both the registering side and the reading side compute the deducted amount with `board.fee`, so the amount shown and the amount deducted match
- Story quests have ids that overlap with those of town quests (GAME.md [§2.9.1](../game/quest.md#291-where-the-data-is)). Register them separately with `story=True`, and call the reading function separately too. A MOD that returns information for both registers twice
- Completed quests may also be included in `kept_off`. For quests not shown on the board, `301_` generates rumors that do not say who carried them out

The test is `test_board.py`.

## 3.3.18 Quests targeted or completed by someone other than the protagonist (`quest_claims`)

Passes the status of quests between MODs that add characters who complete quests (such as rival adventurers) and MODs that change the state of the world according to the outcome of quests.
Do not read the other MOD's saved-data file directly.

```python
quest_claims.declare(owner, ctx, fn)          # completing side. fn(app) -> [{"quest", "area", "title", "by", "state", "day"}]
quest_claims.declare_urgent(owner, ctx, fn)   # side that registers urgent quests. fn(app) -> [{"quest", "area", "why", "kind", "note"}]. The last two may be omitted
rows = quest_claims.claims(app, state=None)   # reading side. state is AIMING (targeting) / DONE (completed)
row = quest_claims.claim_of(app, quest_id)    # the row for that quest; a DONE row takes precedence. None if there is none
rows = quest_claims.urgent(app)               # the rows of urgent quests
quest_claims.declare_reserved(owner, ctx, fn) # side that registers quests only for the protagonist. fn(app) -> quest ids
ids = quest_claims.reserved(app)              # the set of ids (strings) of quests only for the protagonist
```

Register with `declare_reserved` a quest that is shown on the board but must not be completed by anyone other than the protagonist.
This is for quests that only make sense when the protagonist completes them, such as a quest that moves the protagonist when completed.
A MOD that adds characters who complete quests excludes the quests in `reserved` when it chooses a target.
Quests not shown on the board are registered with `board.declare_kept_off`.

- Returned rows have the registering MOD (`owner`) added, and the quest and area ids are converted to strings
- `by` is the name of the character who completes the quest. The character may be replaced later, so the reading side copies the name into its own saved data
- `why` is only the name and stage of the event. Text to show on a screen goes in `kind` (the kind of reason for the urgency) and `note` (the result if the quest is left alone)

The test is `test_quest_claims.py`.

## 3.3.23 Quest clients (`quest_clients`)

A quest's `client_name` is only a name string, and matching by name may match a different character with the same name (GAME.md [§2.9](../game/quest.md), VERIFICATION.md [§3.115](../../verification/3.115.md)).
A MOD that made a character existing in the world the client registers that relation with this API.

```python
quest_clients.declare(owner, ctx, fn)       # registering side. fn(app) -> [{"quest", "npc_id", "npc_name"}]
rows = quest_clients.clients(app)           # reading side. Returns the rows with the registering MOD (owner) added
row = quest_clients.client_of(app, quest_id)   # the row for that quest. None if there is none
quest_clients.decline(owner, ctx, fn)       # side that registers characters who cannot be clients. fn(app, npc_id) -> a reason string / None
why, by = quest_clients.declined(app, npc_id)  # reading side. (None, None) if no registration returns a reason
quest_clients.hold(owner, ctx, fn)          # side that registers characters from whose conversation no other quest may be created. fn(app, npc_id) -> a reason string / None
why, by = quest_clients.held(app, npc_id)   # reading side. (None, None) if no registration returns a reason. ignore=OWNER skips your own registration
```

- Quest and character ids are converted to strings. Rows without `quest`, and rows with neither `npc_id` nor `npc_name`, are dropped
- Keep returning the rows of completed quests. The MOD that tells the client the result (`301_`) reads them
- Do not include whether the quest is completed in the row. The reading side reads it from the save
- A MOD that adds a character who later leaves the world excludes that character from being a client with `decline`. `301_` then does not show the choices to create or accept a quest in a conversation with that character
- A character who is asking the player to complete a quest (requests from townspeople in `338_`) is registered with `hold`. Creating a quest from that conversation would make two quests about the same matter. `301_` hides only the choice to create a quest and still shows the choice to accept one
- Whether a quest is one that does not reveal who carried it out is determined with `board.kept_off` (§3.3.12)

The test is `test_quest_clients.py`.

## 3.3.25 Difficulty range for each town (`quest_bands`)

The game randomly selects the difficulty of a town's quests from a range fixed for each town id (GAME.md [§2.9](../game/quest.md). From id 9 on, the whole range 1 to 76).
With this API, a MOD that changes the range (`318_`) passes it to a MOD that shows it (`133_`).
Registering does not change the difficulty the game selects, so the side that changes the range implements the replacement of the game's processing.

```python
quest_bands.provide(owner, ctx, fn)          # side that changes the range. fn(app, area_id) -> (lower, upper) (both ends inclusive) / None
band, by = quest_bands.band_of(app, area_id)   # reading side. by is the registering MOD that returned the range. (None, None) if no MOD returns anything
```

- The registrations are called from the newest, and the first range obtained is used
- If the lower and upper bounds are reversed, they are swapped. Anything that is not two integers is treated as having returned nothing
- On `(None, None)`, the reading side uses the game's range (a table held by the MOD on the reading side)

A MOD that decides the difficulty of the quests it generates also registers those values.
A MOD that changes the difficulty of a whole town (`318_`) keeps the registered quests at those values.

```python
quest_bands.declare_fixed(owner, ctx, fn)     # side that decided the difficulty. fn(app) -> {quest id: difficulty}
values = quest_bands.fixed(app)               # side that changes the difficulty. {quest id (string): difficulty}
```

The tests are `test_town_quest_bands.py` and `test_area_difficulty_growth.py`.

## 3.3.30 Adding instructions to quest generation and replacing the difficulty (`quest_generation`)

Adds instructions to the `area_description` passed to the generation function (`random_quest_generator`) and replaces `quest_difficulty` (GAME.md [§2.9](../game/quest.md)).
MODs do not hook this function themselves.

```python
quest_generation.install(ctx, write)            # a MOD that uses offer calls this inside apply()
# Applied only to the next generation. Register right before calling the generation, and cancel when the call ends (even on failure)
quest_generation.offer(owner, ctx, brief="…", difficulty=12, rewrite=None, after=fn, tag="road", write=write)
quest_generation.cancel(owner)
# Has the game generate one quest and returns the id of the added quest (offer and cancel are done inside)
quest_id = quest_generation.make(app, owner, ctx, brief="…", difficulty=12, after=fn, tag="road", write=write)
# Applied to every generation. Register inside apply(), and decide whether to change anything by looking at the arguments each time
quest_generation.on(owner, ctx, rewrite, write=write)
# When the board is opened, has quests generated first and then shows the board. Register inside apply()
quest_generation.on_board(owner, ctx, plan, write=write)
# Opens the board without having the on_board quests generated (when opening it narrowed down to certain quests)
app.process_choice(quest_generation.as_is(DisplayQuestChoice(app)), text)
rewrite(request)    # request.get(name) / request.set(name, value)
after(result)       # the return value of the generation
plan(app)           # returns a function without arguments if there is a quest to generate, otherwise None
```

The order of application in one generation is as follows.

| Order | Processing applied | Example |
|---|---|---|
| 1 | `rewrite` of `on` (newest registration first) | `328_` hides the three fields of a town |
| 2 | `rewrite` of `offer` (reverse of the registration order) | `318_` adds to the difficulty according to the area |
| 3 | Appends `brief` to `area_description` and replaces `quest_difficulty` with `difficulty` (in registration order) | The nature of the road and the selected difficulty in `325_` |
| 4 | The game's generation | |
| 5 | `after` of `offer` (in registration order) | `301_` records the title of the generated quest |

The processing that hides fields is applied first, so `brief` is not lost.
`difficulty` is applied after the addition, so it matches the difficulty shown on the screen.

- `make` waits for the LLM's answer, so call it from the thread of an action's `execute`. It returns None when the generation fails, when no quest was added, and when another save data was loaded while waiting (1.25.0)
- The caller of `make` also creates `state.other_save(app)` before the call. If it returns a reason, leave with `Screen.busy_leave(app)` without recording or showing anything ([§5.4](state.md))
- If another save data was loaded while waiting for the answer, the generation function raises `quest_generation.SaveChanged`, and the game does not write the quest. `after` is not called. The exception is caught by `make` and by the wrapper on `Find quests` (`クエストを探す`, `QuestSearchManager.execute`). Code that calls the generation function directly catches it itself (1.25.0)
- `on_board` calls `plan` each time the button that opens the board (`DisplayQuestChoice.execute`) is pressed. The function returned by `plan` is called while the waiting indicator is shown, and uses `make` inside. It returns one line to show in the story text (an empty string is allowed) if a quest was added, and None if not (1.26.0)
- When a quest was added, the loader removes the waiting indicator, shows the returned lines, and opens the board again. Even if several MODs add quests, the waiting indicator and the reopening happen once. On the reopened board `plan` is not called, and a MOD whose generation failed is called again the next time the board is opened. If the board button is pressed again during generation, the press is ignored. If another save data was loaded during generation, the loader stops without running the remaining MODs or showing anything
- `as_is` puts a flag on a `DisplayQuestChoice` instance, meaning "open without generating quests", and returns it. `301_` uses it when it opens the board narrowed down to the quests of the person you are talking to, because a generated quest would not be shown there (1.26.0)
- `offer` is one per registering MOD (`owner`), and its registration is removed once applied. One older than `ttl` seconds (default 300) is discarded without being applied, and one line is written to the log
- `difficulty` must be an int. Otherwise it is ignored with a WARN and only the instruction is applied
- Arguments are passed in the form they were received (positional or keyword), and arguments that were not passed are not added (the default of `frames.replace_arg`)
- Exceptions in `rewrite` and `after` are logged, and the processing of other MODs and the generation continue
- A MOD that uses `on_board` does not hook the board button, and does not implement the waiting indicator or the reopening. It does not need to call `install`, or `state.other_save(app)` before `make`, either (the loader does both)
- `offer` is called outside `apply()`, so it does not install a wrapper. Normally the loader installs the wrapper after all MODs are applied ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)). `install` exists for tests and for the case where the loader could not install the wrapper

The test is `test_quest_generation.py`.

<!-- ja-source: 0=da39a3ee5e 1=5f6fcf7707 2:3.3.12=30370e81f4 3:3.3.18=fc693221b8 4:3.3.23=05ff508aa3 5:3.3.25=ea26a7d98d 6:3.3.30=7e335c3d7f -->
