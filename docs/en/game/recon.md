# How to investigate the game

The game's source code cannot be read, so investigation uses lists and records written out from the running game.

## 1.1 The recon lists (`out/recon/`)

`000_recon` writes them at every injection.
Search `targets.txt` for the name of a hook target.

| File | Contents |
| --- | --- |
| `targets.txt` | A list in the form `module:qualname(signature)`. Use the `module:qualname` part as the argument of `@ctx.wrap` |
| `game_modules.txt` | All attributes of the game's own modules |
| `modules.json` | List of all modules (including `bases` / `mro`) |
| `signatures.json` | `{"module:qualname": "(arguments)"}` for the game's own functions |
| `build.json` | The game build the lists were written from (version and sha256) |
| `summary.txt` | Environment, `sys.path`, module counts |
| `bug_sites.txt` | Functions and classes of the modules involved in the crashes in `crash_log.txt`, and keyword search results |

A list taken right after launch does not contain modules that have not been imported yet.
To decide whether a function missing from the list has been removed, use a list taken after playing for a while.

### History per version (`recon_history/`)

Records for comparing before and after a game update, directly under the distribution folder.

| Path | Contents |
| --- | --- |
| `current/` | The baseline list: the one with the most loaded modules for the current build |
| `current/changes.json` | Function changes since the previous version. `since` / `identity` / `functions` (`kind` / `key` / `before` / `now`) / `detected_at` |
| `<version>_<date>.zip` | An archived earlier baseline. The reason for archiving is in `archive_reason.txt` inside the zip |
| `drift/` | The records of `drift`. recon does not read or write them |

The baseline is archived under two conditions.

| Reason | Condition |
| --- | --- |
| `build changed` | Any of the identity values (`IDENTITY_KEYS`) differs: Epic's version, `game_version`, the size and sha256 of the exe, the bundled llama-server, Python, Kivy |
| `functions changed (N)` | The identity values are the same, but in a module contained in the baseline, a function was removed or added, or its arguments changed |

| Module | Role |
| --- | --- |
| recon (`recon.py`, `000_recon`) | Recording information about the game: identifying the version (`build_identity` / `build_key`), all functions per version, changes since the previous version |
| drift (`drift.py`) | Checking against the MODs: notifies of an update, and detects changed arguments of hooked targets, removed wrappers and prompt rewrites that no longer match (TECH.md [§5.13](../tech/game-data.md#513-watching-for-game-updates-instantale_modloaderdrift)) |

### Design reasons

Refer to this when you change `recon.py`.

| Design | Reason |
| --- | --- |
| An identity value that is None on either side is not compared (except `app_version`) | An injection right after launch cannot obtain `game_version` and others, which increased the archives for the same version (VERIFICATION.md [§3.100](../../verification/3.100.md)) |
| The sha256 of the exe is compared. The value is cached in `recon_history/exe_digest.json` (`recon.exe_digest`) | Outside Epic the version name cannot be obtained, and an update that keeps the size cannot be detected. The exe is about 700 MB and hashing takes 0.5 to 1 second |
| The baseline is not archived when the new list has more loaded modules and the only change is added functions (`update_current`) | The baseline was simply a list written while modules were still being imported |
| Functions added by MODs or the loader, and functions not defined in the module they are listed under, are not compared | Some are assigned after play starts, and some change with the LLM backend |
| A record whose contents are fully contained in another is not kept (`_redundant`) | Records from right after launch would keep accumulating |
| One record per version is always kept, and the second onward of the same version up to `SNAPSHOT_KEEP = 20` | Deleting oldest-first would lose the records of old versions |
| Comparison between versions uses `targets.txt` and excludes modules that were not loaded (`build_changes` / `function_diff`) | Old zips have no `signatures.json` |

## 1.2 The game's own modules

```python
__main__                       instantale.py. Most classes of the game itself are defined here
scripts                        scripts.hud.* / scripts.llm.* / items / functions and others
                               scripts.save_codec, scripts.steam.server_process
Embedding, image_generation, llama_cpp_runtime_completion, sidecar_process
save_area_json, save_world_json, api_key_manager, build_type, sdcpp_cuda
```

`__main__` is included in `sys.stdlib_module_names`.
Excluding all standard library modules also excludes the game itself.

## 1.3 What the lists do not show

| Not found | Where to look |
| --- | --- |
| Functions defined inside functions (such as `send_request_on_id`, seen only in tracebacks) | The outer function (`send_request` / `send_request_with_no_structure`) |
| Class methods (such as `set_ai_models` / `show_world_choice`; searching only module attributes misses them) | `game_modules.txt` |
| An attribute you searched for by guessing its name | Print all of `vars(obj)`. The HUD's choice text is in neither `texts` nor `labels` but in `hud.buttons[i].text` ([§2.3](ui.md#23-steps-for-changing-choices)) |

## 1.4 Basic values of the environment

| Item | Value |
| --- | --- |
| The game | `<Epic library>\Instantaleq6Ve7\instantale.exe`. The folder name is fixed, and the default library is `C:\Program Files\Epic Games` |
| Runtime | CPython 3.10.11 / Kivy 2.3.0 / SDL2. Compiled with Nuitka |
| `game_version` | `014` (`__main__.get_game_version()`). A different value from Epic's `AppVersion` (such as `main_026`) |
| Epic's version and install location | `AppVersionString` and `InstallLocation` in `%PROGRAMDATA%\Epic\EpicGamesLauncher\Data\Manifests\*.item`. Can be obtained without starting the game |
| Saves | `%LOCALAPPDATA%\Darmabeko\Instantale\` |
| Crash log | `<game dir>\crash_log.txt`. A game update may delete it |
| Records of LLM input and output | `<game dir>\output_data\<world>\<PC>\<manager>\N.json` |

## 3. Investigation methods

### Functions and arguments

| Method | Procedure |
| --- | --- |
| Determine the domain of a pure function by brute force | Call a function without side effects directly in the process of the running game, with each argument value in turn. This is how the valid range `0..76` of `get_npc_employ_price` was found. Do not use it on functions with side effects (such as `place_existing_item`) |
| Look for the game's own helper functions | Search `targets.txt` for `clamp` / `max` / `validate` / `generate` / `get_`. If you call a function the game uses on another path, you do not need to decide values yourself |
| Read a `PhaseSpec` built by the game | It holds the arguments the manager actually receives |
| Verify with the records in `output_data/` | The `messages` the game sent to the LLM are stored there. You can apply a prompt rewrite to all of them and verify it without starting the game. Records made after installing `111_` and the like contain the text after rewriting (VERIFICATION_LOG.md [§2.43](../../verification/2.43.md)) |

### Tracking down a bug

| Method | Procedure |
| --- | --- |
| Locate an `AttributeError` with `__getattr__` | It is called only after a normal attribute lookup fails, so you can get the frame and line number of the code that accessed the attribute |
| Record a dictionary's keys and key types (`frames.repr_value`) | It shows the cause of a `KeyError`. If you want to check the values, output the values too |
| Record a state only when it changes | Even checking about 20 times a second does not increase the size of the log, and you can capture intermediate states of asynchronous processing |
| Write the detection condition from the symptom | You can fix it without knowing which process causes it (for example, get the sounds that are playing from pygame) |
| For a bug that occurs rarely, record data from normal calls | You do not have to wait for it to be reproduced |

### Determining whether a MOD is still needed

Keep the original function from before the hook, call it by brute force (with each argument value in turn) at every injection, and record the results (for an example implementation, see the `upstream:` lines of `101_`).

- Only record; do not disable the MOD automatically. If the method of determination is wrong, the fix is disabled without any notice
- On re-injection, the function you kept may be the previous wrapper. Follow `__original__` to the innermost layer before calling
- For a target you cannot call by brute force, record each time the fix is executed

### Checks without starting the game

Build them with a fake app / `PhaseSpec` / manager / Clock.
Make the fake `on_button_press` do the same processing as the real one (pass `getattr(__main__, cls_name)(app, *args)` to `process_choice`).
Call a MOD that inspects the call stack from the same caller as in the actual game.

<!-- ja-source: 0=da39a3ee5e 1=f06c83b41a 2:1.1=9b8b174a79 3=4c877482f7 4=4f3b6e9b56 5:1.2=e100b2e165 6:1.3=74210571a0 7:1.4=299cc1fb2d 8:3=5325d2dea1 9=813ed83384 10=a365825d71 11=cc67b75fa4 12=67c75f5dff -->
