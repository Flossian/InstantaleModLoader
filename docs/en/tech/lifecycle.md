# Applying, reapplying, and reverting

The loader calls `apply(ctx)` more than once within one process.

| Purpose | How to write it | Section |
|---|---|---|
| Hook a target that has not been imported yet | Write `ctx.wrap` / `ctx.patch` normally. The loader waits until the target appears | §3.4 |
| Use a module's functions or constants inside `apply()` | `patch.await_module(…)`. `return` if the return value is None | §3.4 |
| Run initialization with side effects only once | `ctx.on_ready(…)` | §3.6 |
| Keep a watcher or a thread running | Include the generation in the key, and end when `ctx.superseded()` becomes `True` | §3.6.1 |
| Keep values across re-injections | `state.process_store(…)` | [§5.4](state.md) |

## 3.4 Waiting for targets that do not exist yet (deferral and reapplication)

The game does not import `llama_cpp_runtime_completion` and `scripts.llm.llm_manager` until the first LLM request.
So the loader defers hooks on targets that do not exist yet, and when they appear it runs `boot()` again and reapplies all the MODs.
`apply()` is called at every reapplication, so write it so that the result is the same however many times it runs.

| Situation | Behavior |
|---|---|
| The module has not been imported, or its import is still running | Deferred regardless of `required` (the log line is `defer wrap ...`) |
| The class that defines the target does not exist yet in `__main__` | Deferred regardless of `required`. Once the construction of `__main__` is complete (the `InstantaleApp` instance exists), `required` applies |
| Neither of the above, and the attribute does not exist | Follows `required`. The cause is a wrong target or a game update, so the loader does not wait |

### Using the contents of a module in `apply()`

```python
functions = patch.await_module("scripts.functions", "get_npc_employ_price")
if functions is None:
    return          # the loader reapplies once it is imported
```

| Function | Return value |
|---|---|
| `patch.await_module(name, *needed attributes)` | The module if all needed attributes exist. If it has not been imported, or a needed attribute is missing while its import is still running, adds a deferral and returns None. If the import has finished and the attribute is missing, returns the module |
| `patch.still_loading(name)` | `True` while the import of the module is still running. Call this before the MOD decides what to do about a missing attribute |

- Do not check `sys.modules` yourself and `return`. The hook is then not registered as a deferral, and may never be applied in that startup
- Classes in `__main__` can be waited for with the same function (`patch.await_module("__main__", "FreeInputStart")`)
- For a function that only some image generation backends define, skip the hook only when `still_loading` is `False` and the attribute is missing (`144_`). Hooking a missing target makes the GUI show a warning that the game may have been updated

### The waiting interval and limits

While there are deferrals, a watcher thread checks every 5 seconds whether the targets have appeared.
It reapplies up to 8 times and waits up to 1 hour.

| Registry kind | Meaning | Shown in the GUI |
|---|---|---|
| `deferred` | The watcher thread is waiting | "Injection in progress (N left)" (`注入の途中（残り N 件）`) |
| `on_demand` | The target's module is first imported when a screen is opened. Waits with no time limit | The count, in debug mode only |
| `skipped` | Stopped waiting. The reason is recorded in detail (`not used with openai` / `gave up after 3600s`) | The count, in debug mode only |

- When it is determined that a cloud LLM is in use (`llm.is_cloud_runtime()`), deferrals of local-only targets move to `skipped`. The game imports only the send module of the selected provider (GAME.md [§2.12](../game/llm.md))
- `is_cloud_runtime()` is not the negation of `is_local_runtime()`. Both return False until the first LLM request
- The modules treated as `on_demand` are those listed in the loader's `ON_DEMAND_MODULES`. Currently these are `scripts.hud.hud_world_bulk` and `scripts.world_bulk_backend` of world bulk generation
- When the reapplication limit is reached, the remaining deferrals move to `skipped`, including `on_demand`

### Design rationale

| Implementation | Reason |
|---|---|
| A running import (`__spec__._initializing`) is checked separately | An import registers in `sys.modules` first and then runs the body. In between, the module exists but its functions do not |
| `__main__` is checked separately | It is the startup script, so it has no `__spec__`. It defines its classes from top to bottom, so after an early injection even `World` does not exist yet |
| Modules are checked with `patch.pending_modules`, defining classes with `patch.owners_ready` (whether `resolve()` succeeds) | `__main__` is in `sys.modules` from the start. Treating a module whose import is still running as ready would waste the limit on the number of reapplications |
| `on_demand` is kept apart (`patch_registry.mark_on_demand`) | Otherwise a normal startup looks as if it stopped partway, and a screen opened after `DEFERRED_TIMEOUT` (1 hour) would not get its hooks |

## 3.5 Wrappers are not duplicated on re-injection (generation management)

Each `boot()` is assigned a generation ID, and applying a hook to a target removes only the wrappers of other generations.
Wrappers that a later MOD stacked within the same `boot()` stay.
Nothing needs to be done on the MOD side.

| Log | Meaning |
|---|---|
| `boot #N gen=xxxxxxxx` | The generation ID of this `boot()` |
| `replacing a previous patch layer on ...` | Removed a wrapper of the previous injection (normal behavior). Not shown for stacking within the same `boot()` |
| `dropped N layer(s) left by earlier injections: ...` | Removed previous-generation wrappers of MODs not applied this time (OFF, hidden, or `apply()` failed) |
| `replaced N patch layer(s) left by the earlier boot(s) of this injection` | The number of wrappers from earlier boots of the same injection that a reapplication replaced |
| `N line(s) same as an earlier boot of this injection were not repeated` | The number of lines (INFO only) with the same text as an earlier boot that a reapplication left out. ERROR, WARN, UNRESOLVED, and `defer` are written every time |
| `skip wrap ... from a superseded boot` | A `ctx` of an old generation tried to install a hook late, so the hook was not installed |

- Every injection reloads the loader itself, the entry of each MOD, and the modules inside a MOD (those imported with `from . import panel`)
- Registrations of MODs turned OFF (durations, days, prices, and so on in [§3.3.2](durations.md#332-durations-the-game-decides-durations) to [§3.3.4](prices.md#334-inn-prices-inn_room-of-prices), bottom-left buttons in [§3.3.15](hud.md#3315-the-list-at-the-bottom-left-hudicons)) are removed at the end of the application
- The shared save hooks (`modnpc` / `modfacility` / `prices`) stay even if every MOD that uses them is OFF. If they were removed, NPCs and facilities added to the world would be written into the save file at the next save

| Implementation | Reason |
|---|---|
| `patch.drop_stale_layers` is called at the end of the application | Reapplication removes an old wrapper only when the current generation applied a hook to the same target |
| The previous generation's shared save hooks are reinstalled before the MODs are applied (`_keep_save_gates`) | When another MOD hooks `save_game`, all wrappers of the previous generation are removed together, including the common hooks. Reinstalling them after the application would leave about one second without the common hooks |
| Shared hooks get a function that forwards log lines to the MOD's log function (`patch.gate_writer` / `patch.note_gate_writer`) | The lines of a common hook appear in the MOD's log even when the loader reinstalled it |
| `boot()` and `unload()` are mutually exclusive through a lock kept in `sys` | If two `boot()` calls ran in parallel and overwrote each other's generation and registries, hooks would be applied twice |
| `ctx.wrap` / `ctx.patch` pass the generation of the `boot()` that created the `ctx` | If a wrapper from an old `apply()` that ran late were given the current generation's ID, the next `boot()` could not remove it (VERIFICATION.md [§3.65](../../verification/3.65.md)). `patch.reapply`, which passes no generation, applies with the current one |

## 3.6 One-time initialization (`ctx.on_ready`)

Runs processing with side effects, such as cleaning up files, initializing state, or starting threads, only once per process.
Written directly in `apply()`, it would run at every re-injection and reapplication.

```python
def apply(ctx):
    @ctx.wrap("...")            # hooks are applied inside apply()
    def hook(orig, *a, **kw):
        return orig(*a, **kw)

    ctx.on_ready(lambda: sweep_orphan_tracks(ctx))   # the cleanup runs only once
```

| Item | Behavior |
|---|---|
| Thread and timing | On the main thread (Kivy's `Clock`), after all MODs have been applied. Without `Clock`, it is called directly without scheduling |
| `delay=` | Seconds to delay the call (default 0) |
| `key=` | The key used to decide whether it has already run. The default is "MOD name + function name" |
| Exceptions | Caught and logged |
| Return value | `True` if queued. `False` if the same key has already run or is already queued in the same generation |
| `force=True` | Ignores the "already run" record and queues it. For development; do not use it in a distributed MOD |
| `reset_once("300_")` | Clears the "already run" record from the loader side. For development. Side effects that already happened are not undone |

The "already run" record and the reservation are kept in `sys` and recorded when the function is queued.
If the next `boot()` starts before it runs, only what the new generation queued runs, and an old reservation that was not queued again is removed with its record.
The log lines for this are `was still waiting from an earlier boot; queued again` and `from an earlier boot skipped`.

### 3.6.1 Writing watchers and threads

For a watcher that should be replaced by the new code at every re-injection, include the generation in the key when starting it, and end the one of the old generation with `ctx.superseded()`.
One without the other does not replace it.

```python
def apply(ctx):
    def start_poll():
        def poll(_dt):
            if ctx.superseded():
                return False                # there was a new boot(), so end the Clock schedule
            ...
            return True
        Clock.schedule_interval(poll, 1.0)

    ctx.on_ready(start_poll,                # include the generation in the key (without it, the second and later are not queued)
                 key="213_probe_npc_memory:poll:{}".format(ctx.generation))
```

- In your own threads, repeat the processing in a `while not ctx.superseded():` loop
- With the default key, the old generation's watcher keeps running. Not even `revert_all()` can cancel a `Clock` schedule. `force=True` does not stop the old watcher, so two would run
- Do not build your own end check with a flag in `__main__` or `sys`. `ctx.superseded()` detects both the next `boot()` and the loader being reloaded by a re-injection
- Do not add this check to a worker used across generations ([§5.5](jobs.md#55-a-background-worker-instantale_modloaderjobs)). The job in progress would be lost

#### Carrying over registrations during a reapplication

A reapplication takes a few seconds.
During that time, for a MOD whose `apply()` has not been called yet, the functions the previous generation registered with an integration API keep being called.
Otherwise a load that occurs in the middle of the reapplication would not be processed by that MOD (VERIFICATION.md [§3.144](../../verification/3.144.md)).

- State held only in module variables is not carried over to the new generation. A MOD that keeps the result of a load in memory obtains it again with `loads.on(..., catch_up=True)`
- Functions hooked directly with `ctx.wrap` are not carried over, and there is no hook until that MOD's `apply()` is called
- Registering again replaces the function at that point. Functions of owners that did not register again are no longer called from the end of the application
- Only the one previous generation whose application finished is carried over. Nothing is carried over when a manual re-injection reloaded the loader

When implementing an integration API, check with these functions of `instantale_modloader` before calling a registered function.

| Function | Returns `True` for | Use |
|---|---|---|
| `current(ctx)` | A `ctx` of the current generation (the inverse of `ctx.superseded()`) | Deciding whether to install a hook or a watcher |
| `graced(ctx)` | A `ctx` of the previous generation, during a reapplication | Deciding the order of registrations |
| `alive(ctx)` | Either of the above | The check before calling a registered function |

In an API where the order of registrations decides the result, carried-over registrations are placed on the side of the MODs whose `apply()` has not been called yet (`window_entries` / `graced_last` / `gates.Gate.entries` / `choices.providers`).

## 3.7 Which MOD hooked where (the registry)

Hooks of several MODs can be stacked on one target, so the loader records which MOD applied a hook to which target (`patch_registry.py`).

### 3.7.1 The report at the end of `boot()`

```text
patches: 881 applied on 397 target(s) by 106 mod(s)
overlapping targets (171):
  __main__:AreaMoveCofirmation.update_button_display <- 314_area_move_custom, 307_area_move_dungeon, 217_probe_area_move
  ...
deferred (9): waiting for the module to be imported
  <module being waited for>: <count> hook(s) <- <MOD>, ...
UNRESOLVED (1): target not found in the running build
  __main__:BattlePhaseManager.enemy_turn_separate <- 334_colosseum_custom (attribute not found)
```

| Section | Meaning | What to do |
|---|---|---|
| `overlapping targets` | Two or more MODs applied hooks to the same target | Often normal. Compare with the order of the number ranges in [§3.2.2](load-order.md#322-number-ranges-of-the-bundled-mods) |
| `deferred` | The module has not been imported. The per-target lines appear earlier as `defer wrap <target> (<MOD>; <reason>)` | No action is needed. The loader waits (§3.4) |
| `UNRESOLVED` | The module exists but the target does not. Also recorded when `required=True` raised an exception | Check for a game update first, and look up the current name in `out/recon/`. If the recon version is the same, the target is specified wrong (a function defined inside a function, or a typo) |

### 3.7.2 Querying from inside the process

```python
instantale_modloader.patches()      # {target: [MOD, ...]}
instantale_modloader.mod_patches()  # {MOD: [target, ...]} (reverse lookup)
instantale_modloader.conflicts()    # only targets hooked by two or more MODs
instantale_modloader.status()       # a dict that contains all of the above
```

Inside `apply()`, use `ctx.patches()` (it contains only the MODs applied before your own).

| Key of `status()` | Contents |
|---|---|
| `["mods"]` | The result per MOD. `ok` / `no-entry` / `load-error` / `apply-error` / `no-apply` / `api-too-new` / `api-too-old` |
| `["manifests"]` / `["settings"]` / `["problems"]` / `["api"]` | Contents of `mod.json` / applied setting values / mismatches between declarations and the actual configuration / the loader API number ([§3.9](api-contract.md)) |
| `["patches"]` | `by_target` / `by_mod` / `conflicts` / `deferred` / `unresolved` / `counts` / `gates` |

`by_target` and `by_mod` contain only MODs that hooked a target directly, for example with `ctx.wrap`.
A MOD that registered its processing with a common hook of an integration API ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)) is contained in `gates`.
To find the MODs affected by a game update, check both.

```python
status()["patches"]["gates"]
# {"__main__:InstantaleApp.elapse_days": {"durations.days": ["316_...", "317_...", ...]}, ...}
```

- The values are lists of the `owner` names given at registration (oldest registration first). They are a folder name or `<folder name>:<purpose>`, so use the part before `:` when counting per MOD. The owners of the loader's own modules have names like `(durations)`
- APIs that are contained: `loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving` / `battles` / `shopping` / `stays` / `talks` / `hud` / `twin_windows` / `items`
- APIs that are not contained: those with their own registration table, such as `choices` / `prices` / `abilities` / `llm.on_request`
- `patch_registry.format_report()` returns a list of the lines of the report shown at the end of `boot()`

### 3.7.3 `out/status.json`

At the end of `boot()`, the loader writes the contents of `status()` to this file.
The GUI reads this file and shows the result per MOD, separately from whether the injection succeeded.
Because it is a file, it can be read even after the game has ended.

- It is overwritten at every reapplication, so its contents are always those of the latest `boot()`. Past contents are not kept
- A MOD that installs a hook after `apply()` has returned calls `ctx.refresh_status()` once the hook is in place (`001_crash_recorder`). Do not call it inside `apply()`

## 3.10 Reverting patches (`unload`)

```powershell
python tools/injector.py --unload      # In the GUI: "Remove MODs"
```

Reverts the patches without ending the game.
Use it to determine whether a MOD is the cause of a problem.

Reverting does not restore the original state completely.
What remains is the side effects of functions run by `on_ready`, values that MODs wrote into the game's state, and threads and `Clock` schedules that MODs started.
To check the behavior of the game without MODs, restart the game and do not inject.

1. Remove the MODs' NPCs and facilities from the world (`modnpc.purge` / `modfacility.purge`). If they stayed, the next save would write them into the save file
2. Restore the original values of the attributes and of the bindings copied by `from x import y` ([§4.1](architecture.md#41-calls-that-hooks-apply-to-and-calls-they-do-not)). The record of the original values is in `sys`, so this works even if the loader has been reloaded
3. Delete all registrations of durations, days, prices, and so on ([§3.3.2](durations.md#332-durations-the-game-decides-durations) to [§3.3.4](prices.md#334-inn-prices-inn_room-of-prices))

Steps 1 and 2 run consecutively on the main thread.
If the world's dicts were rewritten from another thread, they could change while the main thread is iterating over them ([§6.2](../TECH.md#62-the-games-screens-and-choices)).
While the main thread is running other processing, it waits, and logs the function the main thread is running every 10 seconds.
If the main loop has stopped, or the work has not started after 5 minutes, it aborts without reverting anything and records the failure in `bootstrap.log`.

<!-- ja-source: 0=da39a3ee5e 1=58760a5f6e 2:3.4=905bdd47db 3=8a68aa7086 4=5d046e0201 5=446a981a2c 6:3.5=c0fba90dc1 7:3.6=408b27d1a7 8:3.6.1=dc5a5d29fe 9=ab7221feb2 10:3.7=9a629c16a0 11:3.7.1=4d482fd32e 12:3.7.2=453b1fd18e 13:3.7.3=8aa6e9b7b1 14:3.10=e02fb7408c -->
