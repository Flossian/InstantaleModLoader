# Events of loads, days, and saves

## 3.3.21 Adding processing before and after the game's events (`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`)

Functions that many MODs add processing before and after are hooked only by the loader.
A MOD registers just the handlers to run before and after, inside `apply()`.
If a MOD hooks these functions directly, `check_mods.py` reports it.

```python
loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), after=fn)        # after a load or a new game starts
loads.on(owner, ctx, (loads.WORLD,), before=fn, after=fn)           # before and after the world is constructed (call.save_data)
loads.on(owner, ctx, (loads.TITLE,), after=fn)                      # after returning to the title
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,))               # once after a load, when all the characters exist
durations.on_days(owner, ctx, before=fn, after=fn)                  # before and after days advance (call.granted / call.moved)
arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)             # after arriving at a facility
arrivals.on(owner, ctx, (arrivals.AREA,), before=fn, after=fn, always=True)   # before and after a move between areas is executed
arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=fn)          # before and after a move between areas is set up
quest_ends.on(owner, ctx, before=fn, after=fn)                      # before and after a quest ends (call.quest_id / call.quest)
quest_ends.on_retire(owner, ctx, before=fn, after=fn)               # before and after a quest is abandoned (call has the same attributes)
saving.on(owner, ctx, before=fn, after=fn, always=True)             # before and after the game saves
```

### Kinds

| Kind | Function hooked by the loader | Notes |
|---|---|---|
| `loads.LOAD` / `NEW_GAME` / `WORLD` | `InstantaleApp.load_game_new` / `start_game` / `World.__init__` | `loads.KINDS` is these three |
| `loads.TITLE` | `InstantaleApp.return_to_title` | Use it to discard values kept across playthroughs. All kinds including this one are `loads.ALL_KINDS` |
| Days | `InstantaleApp.elapse_days` | `before` runs before the number of days is decided, `after` once they have advanced ([§3.3.3](durations.md#333-passage-of-days-and-processing-before-and-after-it)) |
| `arrivals.FACILITY` | `MovePhaseManager.move_phase` | The arrival number ([§3.3.7](arrivals.md#337-selecting-the-mod-that-starts-a-conversation-arrivalsoffer)) has already been incremented in both `before` and `after` |
| `arrivals.AREA` | `AreaMoveManager.execute` | `call.target_area_id` / `call.mode` can also be read |
| `arrivals.AREA_SETUP` | `AreaMoveManager.__init__` | The id of the destination area (`call.target_area_id`) and the means of travel (`call.mode`, such as `walk`). Each is a string or None. Outside the handlers, get them with `arrivals.move_of(manager)`. All kinds are `arrivals.ALL_KINDS` |
| `quest_ends.on` | `QuestEndManager.execute` | The data of the ending quest is cleared inside `orig`, so the loader gets it before `orig` and passes it in |
| `quest_ends.on_retire` | `QuestRetireManager.execute` | Registered separately from quest end. To handle both, register with both. `call.kind` is `"quest_retire"` |
| `saving.on` | `InstantaleApp.save_game` | Two uses: restoring the original values of what the MOD changed only during the save, and writing the MOD's own data once the save succeeds. Contents kept by `WorldStore.hold` ([§5.4](state.md)) are written here by the loader without any registration |

To remove a registration, use `loads.off(owner)`, `arrivals.off(owner)` (both default to all kinds), or `quest_ends.off_retire(owner)`.
`quest_ends.retire_owners()` returns a list of the owners registered for abandonment.

### Rules shared by before and after handlers

The rules here also apply to the APIs of the same mechanism in [§3.3.33](battle.md#3333-hooks-on-battle-events-battles) to [§3.3.40](items.md) (`battles`, `shopping`, `stays`, `talks`, `hud`, `twin_windows`, `items`).
Only `status_text` ([§3.3.38](hud.md#3338-rewriting-the-ability-score-panel-status_text)) has a different form: it applies functions that rewrite a string, in the order of `order`.

A handler is called as `fn(call)`.

| Attribute of `call` | Contents |
|---|---|
| `call.app` / `call.obj` | The running app / `self` of the hooked function |
| `call.args` | The arguments of the hooked function. Rewriting them does not change what `orig` receives |
| `call.result` / `call.error` | The return value of `orig` / the exception `orig` raised (read in `after`) |
| `call.memo` | The return value of `before` of the same owner. Use it to pass a value from before to after |
| `call.kind` / `call.label` | The kind / the name of the hooked function (for logs) |

| Argument | When it is called | Order |
|---|---|---|
| `before` | Before `orig` | Newest registration first |
| `after` | After `orig` returns. With `always=True`, on an exception too | Oldest registration first |
| `enter` | After every `before`, immediately before `orig` | Oldest registration first |
| `leave` | Immediately after `orig`, before any `after`. On an exception too. `call.memo` is the return value of `enter` | Newest registration first |

- There is one registration per `owner`, and registering again replaces it. A handler whose `ctx` is no longer valid (`ctx.superseded()`) is not called, except while it is carried over during a reapplication
- Handlers cannot change arguments or return values. To change them, use the API for that purpose (days: `claim_days`, prices: `prices`, quest generation: `quest_generation` ([§3.3.30](quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation)), story text: `text_filters` ([§3.3.31](llm.md#3331-rewriting-one-line-of-the-story-text-text_filters)))
- Exceptions raised in handlers are logged. The handlers of other MODs and `orig` still run
- To change a game value only while `orig` runs, use `enter` / `leave`. If you restore it in `after`, the `after` of a MOD applied earlier reads the still-changed value
- Only `arrivals.on`, `battles.on`, `stays.on`, `talks.on`, and `items.on` accept `enter` / `leave`
- A MOD that does not call `orig`, calls it more than once, or rewrites its arguments cannot be implemented with this mechanism, so it hooks the target function directly
- To add text to the `profile` of a conversation partner, use `notes` of `modnpc` instead of hooking the conversation functions ([§5.7](modnpc.md))

### Called once after a load, when all the characters exist (`loads.on_settled`)

Right after a load, the list of characters (`world.characters`) is sometimes not complete yet.
Register processing that matches characters against the MOD's saved data with `loads.on_settled`, not with `after` of `loads.on`.

```python
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,), write=write, catch_up=False)   # inside apply()
fn(call)    # call.app / call.kind (LOAD or NEW_GAME) / call.label == "settled"
loads.off_settled(owner)
```

- After a load, if all the characters exist when the choices are about to be rebuilt (`choices.ready` is `True` and there are two or more characters), it is called once before that rebuild
- `fn` may be called from a worker thread. The MOD acquires any lock it needs
- Registered after `choices.provide`, it is called before that MOD's `refresh`; registered before it, it is called after
- Even if injection is redone in the middle of a load, it is called once after all the characters exist
- The same owner may register with both `loads.on` and `loads.on_settled`

### Handling a load that finished before injection (`catch_up=True`)

Right after startup, the load of the world sometimes finishes before the loader installs its hook.
With `loads.on(..., catch_up=True)`, the loader checks one second later (`loads.CATCH_UP_DELAY`, on the main thread).
If the world is loaded and no load has passed through the hook since the registration, `after` is called once.

- `call.label` is `"inject"`. `before` is not called
- `after` is required, and the kinds must include `LOAD` or `NEW_GAME`. Otherwise a `ValueError` is raised
- Without Kivy (a test outside the game), nothing happens
- With `catch_up=True` of `on_settled`, if the world is already loaded at registration, it is called once all the characters exist

### Checks

- `check_mods.py` emits a note when a MOD other than a probe (the 200s) hooks a target function directly, and names the API to use instead (a failure under `--strict` in CI). The targets are listed in the `GATE_TARGETS` table
- Targets that some MODs hook directly because before and after handlers cannot implement them (`QuestEndManager.execute`, `InstantaleApp.add_text`, and so on) are not in the table
- A test that recreates a mock `ctx` and runs `apply()` again calls `gates.reset_all()` before `apply()`. There is one loader wrapper per generation, so without this the second `ctx` gets no wrapper

The tests of this section are `test_gates.py`, `test_quest_ends.py`, and `test_saving.py`.

### Positions of the wrappers

For developers who change the loader.
The shared module is `gates.py`.

| Position | API | Reason |
|---|---|---|
| Installed outermost, after all MODs are applied | `quest_ends`, `saving`, `quest_generation` ([§3.3.30](quests.md#3330-adding-instructions-to-quest-generation-and-replacing-the-difficulty-quest_generation)), `text_filters` ([§3.3.31](llm.md#3331-rewriting-one-line-of-the-story-text-text_filters)), `shopping` ([§3.3.34](shops.md#3334-starting-to-trade-in-a-shop-and-laying-out-goods-shopping)), `items` ([§3.3.40](items.md)), `arrivals.opening` ([§3.3.41](arrivals.md#3341-the-first-line-of-a-conversation-a-mod-starts-arrivalsopening)), `llm.on_request` ([§3.3.42](llm.md#3342-rewriting-requests-llmon_request)), the list kinds of `choices` ([§3.3.14](choices.md)) | Installed while the MODs are being applied, they would be inside the wrappers of MODs applied later and the loader's own save hooks. Processing that restores values during a save would run after `modnpc` writes its data |
| Installed when the first MOD to register is applied | `loads`, `arrivals.on`, `durations.on_days`, `battles` ([§3.3.33](battle.md#3333-hooks-on-battle-events-battles)), `stays` ([§3.3.35](shops.md#3335-the-start-rest-and-end-of-a-stay-stays)), `talks` ([§3.3.36](talk.md#3336-adding-processing-before-and-after-conversation-events-talks)), `hud` ([§3.3.37](hud.md#3337-processing-after-the-hud-is-repainted-hud)), `status_text` ([§3.3.38](hud.md#3338-rewriting-the-ability-score-panel-status_text)), `twin_windows` ([§3.3.39](panels.md#3339-the-two-column-inventory-screen-twin_windows)) | Keeps the nesting order of the wrappers relative to MODs that hook the same function directly. See each section |

`gates.defer_outermost` and `_install_outer_windows` install the outermost wrappers.
Calling `on` / `install` while MODs are being applied does not install a wrapper at that point.

The order of `before` and `after` matches the nesting of the wrappers when each MOD hooks directly (a MOD applied later is further outside).

## 3.3.20 Making facilities and characters that exist only in the save accessible (`save_lookup`)

For trading, generating character details, and colosseum matches, the game gets facilities and characters from `app.world_dict` (VERIFICATION.md [§3.106](../../verification/3.106.md)).
Those added with the save editor exist only in `app.save_data_dict`, so getting them raises a `KeyError`.
`save_lookup` replaces `app.world_dict` with the save-side dict only while that processing runs.
`146_` uses the replacement (off by default), and other MODs check with `covered` whether the processing is fixed.

```python
save_lookup.install(ctx, write)               # installs the hook that protects saves. Inside apply()
save_lookup.cover(owner, ctx, site, targets)  # registers that it fixes the processing site. targets are the hook targets for that processing
with save_lookup.redirected(app, why, write): # during this, app.world_dict is the save-side dict
    orig(...)
save_lookup.covered(site)                     # the owner that fixes it / None
save_lookup.in_world(app, *keys)              # whether the original app.world_dict can be traversed by the keys. True / False / None (the dict cannot be obtained)
```

`site` is `"shopping"` / `"npc_detail"` / `"colosseum"`.

- Replace the dict only for targets where `in_world` returns False. For those in `app.world_dict`, the game also writes lineups and details to `world_data.json`
- Check `covered` before replacing. Replacing without the hook that protects saves writes the protagonist's progress into `world_data.json`
- MODs that show a choice only for fixed processing (such as `340_`) also check `covered`

| Implementation | Reason |
|---|---|
| When the save-side dict is about to be written to `world_data*` during a replacement, the original `app.world_dict` is written instead | The replacement affects every thread, and a save may run in the meantime |
| The name to hook is `save_world_json:write_obfuscated_json_file` | The name in `scripts.save_codec` is overwritten by the re-application right after startup, and the wrapper is lost |
| The nesting depth of replacements is counted, and the dict is restored when the last one ends. If `app.world_dict` was replaced with another dict in the meantime, it is not restored | So that concurrent processing, or the result of a load in between, is not broken |
| `in_world` reads the original `app.world_dict` even during a replacement | Reading the save side would always return `True` |
| Each time it is called, `covered` checks through `ctx.patches()` that `targets` and the hook that protects saves are all applied | A wrapper with `required=False` raises no error when it cannot be applied |

The test of this section is `test_save_only_entities.py`.

<!-- ja-source: 0=da39a3ee5e 1=adb8c4445b 2:3.3.21=38bfd5b0db 3=4dd027d47e 4=9c471c6176 5=06fe131894 6=eaa17106f4 7=6993d97084 8=30df77b87e 9:3.3.20=0853686992 -->
