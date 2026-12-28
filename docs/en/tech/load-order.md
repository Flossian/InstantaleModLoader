# Application order, and several MODs modifying the same processing

## 3.2 Application order

The wrappers of MODs applied earlier are inner (closer to the game's original function), and those of MODs applied later are outer.
The order affects the result only when two or more MODs hook the same target.

### 3.2.1 `load_order.json`

```json
{"order": ["000_recon", "001_crash_recorder", "100_fix_kivy_shutdown", "..."],
 "disabled": ["000_recon"]}
```

`"disabled"` is the list of MODs turned OFF with the GUI checkboxes.
The loader decides the order from this file, and does not refer to the numbers in folder names.
If `load_order.local.json` exists, only that file is used ([§1.3](architecture.md#13-discover-decides-discovery-and-application-order)).

| Situation | Behavior |
|---|---|
| A MOD not in the order file | Applied at the end (in folder-name order) and reported in `problems`. 9xx MODs and MODs in `local/` are not loaded ([§2.6](workflow.md#26-mods-under-development-the-900-range)) |
| Listed in the order file, but the MOD does not exist | The entry is ignored, and reported in `problems` |
| The order file is missing or cannot be read | MODs are applied in folder-name order |
| Listed in `"disabled"` | Not loaded. Not reported in `problems` either |

### 3.2.2 Number ranges of the bundled MODs

| Range | Category | Criterion |
|---|---|---|
| `000` | The foundation | Recon and crash recording. Records the state before other MODs change it |
| `100` | Fixes to the game's own behavior | Fix or adjust existing behavior |
| `200` | Probes | Do not change values. Applied after (outside) the fix MODs, to record the arguments before the fix MODs change them |
| `300` | New features | Add functions that the game did not have |
| `400` | Contributions | MODs contributed by others. Only this range classifies by origin, not by function |
| `900` | In development | [§2.6](workflow.md#26-mods-under-development-the-900-range) |

The number ranges only organize the folders; a MOD declares its category in `"kind"` of `mod.json` (`core` / `fix` / `probe` / `feature`).
The GUI shows this declaration as the kind.

- Do not change the number of a MOD you have distributed. If you do, players' data in `state/` and their settings can no longer be found
- Whether a MOD was contributed is decided by `author`, not by number. The first name is the origin, and the names after it are the people who proposed changes (PRs). Some contributed MODs are not in the 400s
- If a contributor's name is not in `NOTICE`, `check_mods.py` reports a problem

### 3.2.4 Declaring assumptions about the order

The order file can be rearranged freely in the GUI.
A MOD that depends on a specific order declares it in `mod.json`.

```json
{"after":  ["103_fix_eventlog_trim"],      apply after this MOD (outside)
 "before": ["105_fix_schema_compact"],     apply before this MOD (inside)
 "conflicts": ["104_balance_area_bgm"]}    does not work correctly if enabled at the same time
```

`discover()` takes the order in `load_order.json` as the base and rearranges it to satisfy the declarations.
The order between MODs not involved in a declaration does not change.

| Situation | Behavior |
|---|---|
| The declared MOD does not exist | The declaration is ignored, and reported in `problems` (to detect a typo in the name) |
| The declared MOD is disabled or hidden | The declaration is ignored. Not reported in `problems` either |
| The declarations form a cycle | MODs are applied in the order of `load_order.json`, and the cycle is reported in `problems` |
| The MOD declared in `conflicts` is also enabled | Only reported in `problems`. Neither is disabled |

Do not re-sort `load_order.json` by number.
Some declarations do not agree with number order, so `check_mods.py` would report problems.

### 3.2.5 MODs that are normally not loaded (debug mode)

The following MODs are loaded only while debug mode is ON.

| Condition | Which MODs |
|---|---|
| `"debug": true` | Probe MODs (2xx). Not needed for normal play |
| `"superseded": "main_024"` | A MOD whose fix has been incorporated into the game itself. The value is the game version that incorporated it |
| `"superseded": "127_llm_response_speed"` | A MOD merged into another MOD. The value is the name of that MOD |
| A 9xx number | A MOD under development ([§2.6](workflow.md#26-mods-under-development-the-900-range)) |

Switch debug mode in the GUI.
The value is saved in `"debug"` of `settings/loader.json`.
While it is OFF they are still included in `listed` of `discover()`, so saving in the GUI does not remove them from the order file.
`check_mods.py` checks every MOD regardless of the debug mode setting.

#### Handling fixes that were incorporated

- Do not delete the MOD; keep it with `superseded`. It can be used for verification if the bug returns in a later game version
- Before adding `superseded`, confirm from that MOD's own logs that the game fixed it. If the symptom merely does not appear, you cannot tell whether the game or the MOD fixed it (GAME.md [§1.5](../game/versions.md#15-game-update-history) / [§1.6](../game/versions.md#16-overlap-between-official-fixes-and-mods))
- Always disable a MOD that rewrites values stored in the save. If it stays enabled after the game is fixed, the MOD rewrites values that are already correct
- While debug mode is ON, the MOD that was merged is applied too. If its processing duplicates that of the MOD it was merged into and causes a problem, disable it in `load_order.local.json`

#### Settings of the whole loader (`settings/loader.json`)

`debug`, `log_rotate` and `gc_tuning` are switched from the `Run` menu of the GUI. Write the other items directly in the file.

| Item | Behavior | Default |
|---|---|---|
| `debug` | Debug mode | OFF |
| `log_rotate` | Log rotation ([§1.5](architecture.md#15-log-rotation)) | ON |
| `modnpc_lift_roster` | Excludes MOD NPCs from iteration over `world.characters` while the game is saving ([§5.7](modnpc.md)) | ON |
| `stall_guard` | Ends the game's waiting state when a worker thread exits with an exception ([§5.12](jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls)) | ON |
| `gc_tuning` | Shortens the pauses caused by Python's full GC ([§5.19](jobs.md#519-shortening-the-pauses-caused-by-the-full-gc-instantale_modloadergctuning)) | ON |
| `drift_watch` / `drift_heal` | Watches for game updates / reapplies hooks that were removed ([§5.13](game-data.md#513-watching-for-game-updates-instantale_modloaderdrift)) | ON |

Do not make a value that affects the whole loader a setting of an individual MOD.

## 3.3 When several MODs modify the same processing

- If the outer wrapper does not call `orig`, the wrappers of the inner MODs do not run. When you do not change the processing, always call `orig`
- For events and numbers that several MODs use, do not hook the game directly; share them through the loader's integration APIs (listed in [§3.2.3](shared-code.md))
- Use a different button mark key for each MOD. With the same key, a MOD also handles presses of another MOD's buttons ([§5.1.1](ui.md#511-creating-a-screen))

### 3.3.1 When two MODs write the same value

The value written later remains.
Which one is later depends not only on the application order but also on whether each MOD writes before or after calling `orig`.

| When the outer MOD writes | When the inner MOD writes | The last MOD to write |
|---|---|---|
| After `orig` | After `orig` | Outer |
| Before `orig` | After `orig` | Inner |

If the other MOD writes at different points depending on the situation, swapping the application order does not solve it (VERIFICATION.md [§3.19](../../verification/3.19.md)).
In that case, put the writing in one hook of the loader, and have each MOD register only a function that computes the value.

Item prices are an example: neither the MOD that registers the formula nor the MOD that registers a multiplier hooks the game's functions ([§5.9](prices.md#59-item-prices-prices)).

```python
prices.install(ctx, write)                      # the common hook. Only one is installed, no matter how many MODs call this
prices.declare_base(owner, base_for)            # the price formula. Only one is in effect (129)
prices.adjust(owner, fn, temporary=True)        # adjustments. Several MODs can register one (405)
```

Do not link MODs through a function stored in an attribute of `sys`.
If the other MOD changes and the function is no longer called, no error is raised, so it goes undetected.

<!-- ja-source: 0=da39a3ee5e 1=ae29a863af 2:3.2=7d35f7698b 3:3.2.1=796db1e421 4:3.2.2=c9f77dd8c1 5:3.2.4=c8cb69fd01 6:3.2.5=9960c4e489 7=324c00e549 8=cbd763d632 9:3.3=a44d898757 10:3.3.1=7f74c72746 -->
