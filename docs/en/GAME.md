# GAME: Instantale Internal Reference

How the game works, as tested in the real game.
This collects the structure, vocabulary and conventions of Instantale itself that you need when writing a MOD.

- For how the loader works and how to write a MOD, see [TECH.md](TECH.md)
- If you only want to play, see [README.md](README.md) and [MODS.md](MODS.md)
- For verification status and unverified items, see [VERIFICATION.md](../VERIFICATION.md);
  for the measurement records, see [VERIFICATION_LOG.md](../VERIFICATION_LOG.md)

TECH.md covers "how to write MODs with this loader" (which also applies to other games).
This file covers "what Instantale does" (facts specific to this game).
Only this file goes out of date when the game updates.

> Everything written here is measured, and the source cannot be read (Nuitka standalone).
> No guesses are written; anything not yet confirmed goes in the unverified items of VERIFICATION.md.
>
> Section numbers are referenced from other md files and from source code. Do not close the gap when a number goes missing.

---

## 1. How to find patch targets

### 1.1 Recon artifacts (`out/recon/`)

The source cannot be read, so the exact patch target names come from here.
`000_recon` writes them out at every injection.

| File | Contents |
| --- | --- |
| `targets.txt` | In `module:qualname(signature)` form. Can be pasted straight into `@ctx.wrap` (1,635 entries; dump of main_025) |
| `game_modules.txt` | Dump of all attributes of the game's own modules (pseudo-source) |
| `modules.json` | Machine-readable inventory of all modules (`bases` / `mro`) |
| `build.json` | Which build this dump was taken from (version and sha256) |
| `summary.txt` | Environment, `sys.path`, module census |
| `bug_sites.txt` | Probes of each crash site in crash_log.txt |

`out/recon/` is overwritten every time, but it is checked against `build.json`.
If even one of the `IDENTITY_KEYS` (`app_version` / `game_version` / `exe_size`) differs, the old dump is moved to `recon_history/<version>_<date>.zip` (outside `out/`, directly under the distribution folder) before being overwritten
(when there is no previous record either, it is treated as "a different build". See `_same_build` in `recon.py`).
Since 2026-10-14 the build identity also includes the version of the bundled llama-server (the folder name under `bin\llama-*`), Python and Kivy.
Since 2026-10-16 it also includes the sha256 of the exe (`exe_sha256`).
This is because with distribution channels other than Epic the version name cannot be obtained, and `exe_size` cannot tell apart an update that does not change the size (a fix to the contents only).
The exe is about 700MB and hashing takes 0.5 to 1 second, so when the location, size and modification time are the same, the cache in `recon_history/exe_digest.json` is used (`recon.exe_digest`).
Older records have no hash, so if either side lacks one, the two are not compared.
If the baseline (below) has no hash, it is added even on runs that do not replace it (the baseline comes from a long play session and is not replaced by the scan right after launch).

The source of the move is `recon_history/current/` (the baseline), which holds the dump that loaded the most modules among those seen with the current build (`recon.update_current`).
In any of the following cases, the baseline is packed into `<version>_<date>.zip` and moved. The reason is in `archive_reason.txt` inside the zip.

| Reason (first line of `archive_reason.txt`) | Condition |
| --- | --- |
| `build changed` | Even one identity key differs (even if the version name is the same, a change in the bundled llama-server, Python or Kivy counts) |
| `functions changed (N)` | The identity is the same, this dump loaded at least as much as the baseline, and among the modules in the baseline a function disappeared, had its arguments changed, or was added. It is not counted when this dump loaded more and only "added" functions appear (the baseline from right after launch is taken while `__main__` is still being assembled) |

Functions are compared with `signatures.json` (`{"module:qualname": "(arguments)"}` for the game's own functions).
Not counted: functions added by MODs or the loader, names placed by the loader (`_instantale…`, such as `__main__._instantale_modloader_bootstrap` at injection), and functions not defined in the place where they appear (those assigned with `Item.set_callback` after play starts, and those imported from the LLM backend's parts such as `llm_manager.send_request`).

Between records of the same build, if every function of one (name and arguments in `targets.txt`) is contained in the other, it is treated as a duplicate (`recon._redundant`).
This applies to a record taken part-way through loading right after launch and a record with the same contents. Before archiving, a duplicate is not created, and pruning also deletes it first.
Runs with different LLM backends (local and cloud) load different parts and have different `send_request` arguments, so both are kept.
One archive is kept per version (the largest zip), and the second and later ones of the same version are kept up to `SNAPSHOT_KEEP = 20`, deleting the oldest first.
Deleting oldest-first regardless of version would lose the records of old versions (the record of main_024 was lost that way. VERIFICATION.md §3.100).
Only `game_version` is obtained by asking the game, so it cannot be obtained by an injection right after launch (None).
If either is None, `game_version` is not compared (VERIFICATION.md §3.100).
Comparing `targets.txt` before and after an update shows which targets were added and which disappeared.

Comparison across versions is done by recon itself each time it replaces the baseline (`recon.build_changes`; since 2026-10-15).
The counterpart is the zip with the most functions among the records of a different build, from the most recently archived version.
The comparison uses `targets.txt` (old zips have no `signatures.json`), and functions of modules that were not loaded are not counted as "disappeared" (`function_diff`).
The result is placed in `recon_history/current/changes.json` (`since`, `identity`, `functions` with `kind` / `key` / `before` / `now`, and `detected_at`).
`detected_at` is carried over as long as the comparison with the same counterpart continues.
When written for the first time, it is the modification time of the last zip archived among the previous version's records (the first launch after the version changed).
This prevents mistaking the day the loader was replaced for the day of the update, when an update was crossed with a loader older than `changes.json`.
Comparing main_025 and main_026 for real gave 10 disappeared, 13 changed and 15 added, and 11 of them were targets hooked by MODs
(the 8 in §1.5, plus the sending-function arguments of 4 parts: `model=None` was inserted before `max_tokens`).

How the roles are divided:

| Owner | What it holds |
| --- | --- |
| recon (`recon.py`, `000_recon`) | Facts about the game: which version it is (`build_identity` / `build_key`), the record of all functions per version, and function changes from the previous version (`changes.json`) |
| drift (`drift.py`) | Matching against MODs and monitoring during play. From `changes.json` it notifies of the update itself and of argument changes in targets hooked by MODs, wrappers that came off, and prompt rewrites that hit nothing (TECH.md §5.13) |

`recon_history/drift/` is drift's record (per-version hit counts of rewrites). recon touches nothing other than the zips and `current/`.

### 1.2 The game's own modules

```python
__main__                       instantale.py、575ターゲット（main_025 のダンプ）
scripts                        scripts.hud.* / scripts.llm.* / items / functions ほか
                               scripts.save_codec, scripts.steam.server_process
Embedding, image_generation, llama_cpp_runtime_completion, sidecar_process
save_area_json, save_world_json, api_key_manager, build_type, sdcpp_cuda
```

`__main__` is included in `sys.stdlib_module_names`.
Simply excluding stdlib would drop the game itself
(`GAME_TOPLEVEL` in `recon.py` is an allowlist).

### 1.3 What a scan cannot find

| What cannot be found | Where to look |
| --- | --- |
| Nested functions (`send_request_on_id` appears 62 times in tracebacks but is not in `vars(module)`) | The enclosing function (`send_request` / `send_request_with_no_structure`) |
| Class methods (`set_ai_models` / `show_world_choice` give 0 hits in a module-level keyword scan) | `game_modules.txt` |
| Attributes searched for by guessing the name | Dump all of `vars(obj)` once. There is a real case where searching for the HUD's drawing target by `texts` / `labels` found nothing (the correct one is `hud.buttons[i].text`. §2.3) |

### 1.4 Basic values of the environment

| Item | Value |
| --- | --- |
| The game | `<Epic library>\Instantaleq6Ve7\instantale.exe` (the library default is `C:\Program Files\Epic Games`. The folder name is set by `MandatoryAppFolderName` in the manifest and is the same even if the location is changed) |
| Runtime | CPython 3.10.11 / Kivy / SDL2 |
| `game_version` | `014` (`__main__.get_game_version()`). Epic's `AppVersion` (`main_025`) is a separate line |
| Loaded modules | 4226 (3212 of them Nuitka-compiled) / the game's own: 67 (dump of main_025) |
| Saves | `%LOCALAPPDATA%\Darmabeko\Instantale\` |
| Crash log | `<game dir>\crash_log.txt`. It may be deleted by an update |
| Record of LLM input and output | `<game dir>\output_data\<world>\<PC>\<manager>\N.json` |

The game's internal version is queried at run time.
Epic's `AppVersion` can be read without starting the game, from `AppVersionString` in
`%PROGRAMDATA%\Epic\EpicGamesLauncher\Data\Manifests\*.item`.
The actual install location is also in `InstallLocation` of the same file.

### 1.5 Update history

`game_version` has stayed at `014` since main_023,
and only Epic's `AppVersion` has gone up (`main_023` → `024` → `025` → `026`).
`python310.dll` did not change before and after the updates, so the injection mechanism is unaffected.

| Version | Change on the game side | MOD side |
| --- | --- | --- |
| main_022 → 023 | `targets.txt` 1466 → 1585. Free-generation facilities (§2.21), `scripts.save_codec`, Steam authentication and equipment upgrade were added | No action needed. 28/28 applied, 0 warnings |
| main_023 → 024 | 68 targets added by two gambling games (High-Low / Russian roulette). Because of a change in startup processing, the time until everything was applied went from 80 seconds to 41 seconds | 6 items were merged as "Reported by ModLoader" (below) |
| main_024 → 025 | Line 876 of `InstantaleApp.start_game` changed from `experience_level=60` to `1` | `123_` now does nothing (VERIFICATION_LOG.md §2.36) |
| main_025 → 026 | `targets.txt` 1644 → 1736 (counted by name: 4 fewer, 96 more). The hire negotiation moved to `ConversationPhaseManager.resolve_employment`, and `ConversationEmployManager` / `EmployEndManager` became just `__init__`. Added were companion growth (`award_companion_growth`), world bulk generation (`scripts.llm.batch_worker`), Russian (`scripts.llm.output_language`) and a new provider, Jev (`scripts.jev`). The bundled llama-server went from b7054 to b10642, and `--checkpoint-every-n-tokens` no longer exists | The `127_` flag made llama-server fail to start, which was fixed in version 4. 136/136 applied (VERIFICATION.md §3.100) |

#### Judging fixes merged into the game

When a symptom no longer appears, you cannot tell whether the game or the MOD fixed it.
The judgment is made from the tag in that MOD's own log.

| MOD | Tag | Judgment |
| --- | --- | --- |
| `107_fix_battle_flag_stuck` | 0 `[FLAGFIX]` entries and `in_battle` is cleared | The game fixed it |
| `106_fix_battle_bgm_restore` | 0 `[BGMFIX]` entries | The game fixed it (with a caveat) |
| `101_fix_npc_employ_price` | Upstream probe plus recon diff | The game fixed it |
| `110_fix_character_name_path` | 0 `[NAMEFIX]` entries in the real game | The game fixed it (§2.15) |
| `103_fix_eventlog_trim` | 0 `[EVENTLOG]` entries (over 5 events) | The game fixed it |
| `108_` | None | Cannot be judged. There is no way to check, so it was disabled (VERIFICATION.md §3.8.1) |

The next three took effort to judge.

- `106_`: The log rotates at every injection, so you cannot compare in the form "a tag that used to appear no longer does".
  The only grounds are two points: "the symptom is not appearing" and "the MOD is not touching it"
- `101_`: You cannot check it just by hiring.
  0 clamps means the difficulty stayed inside the valid range 0..76, which means no input from the breaking side was passed through.
  An NPC above 76 can only be waited for and cannot be prepared actively
- `103_`: The pruning condition is more than `KEEP_TURNS = 3`,
  and a field event is settled in 3 turns by design, so a single event can in principle never reach it.
  The old bug was that the log grows across events, so a difference shows up only after passing through several of them

> **Upstream probe** (§3).
> `101_` keeps the original function from before the hook and, at every injection, brute-forces `0..200`
> and records the upstream state in `upstream:` lines.
> A bug that cannot be triggered actively can only be judged this way.
> However, make the probe itself confirm what it measured.
> On re-injection, the function it kept may be the previous wrapper (the wrapper is removed inside `ctx.wrap`, after the function is kept).
> A function that is already clamped does not crash on any input, so measuring it gives a wrong judgment.
> `101_` follows `__original__` down to the bottom layer and records both the number of wrappers it removed and
> whether any loader mark remains at the bottom.

Whether to disable or keep a MOD depends on whether it rewrites something that stays in the save.
`110_` rewrites names and stores them in the save, so keeping it after the game is fixed would be an unnecessary rewrite.
A clamp like `101_` and detectors like `102_` are idempotent and passive, so keeping them does no harm
(though `102_` / `108_` were both later disabled as `superseded`.
§1.6 / VERIFICATION.md §3.8.1).

> A recon diff gives wrong results unless the time of capture is aligned.
> In the comparison of main_023 → 024, 85 items looked "disappeared",
> but in fact they had just not been imported yet (the archived main_023 was after a long play session,
> and main_024 was 41 seconds after launch).
> Only the "added" side can be trusted. To read the "removed" side, retake the dump after playing for about as long.

> `crash_log.txt` was deleted by the update to main_023.
> The 114 entries that came with it (the count that `100_` / `204_` cite as grounds) were the records of `013`,
> and the original no longer exists. Do not let an argument based on that count cross this boundary.
> It came back in main_024, but its contents are only the 2 entries newly accumulated in this environment
> (both are the shutdown crash that `100_` targets, from sessions before injection).

### 1.6 Overlap between official fixes and MODs (main_023, measured)

Before and after could be compared over a span where `out/prompt_bloat.log` had not rotated.

| MOD | Tag | Before update | After update | Judgment |
| --- | --- | --- | --- | --- |
| `102_fix_prompt_dedup` | `[DEDUP]` | 3 | 0 | Not needed (confirmed through the same operation) |
| `103_fix_eventlog_trim` | `[EVENTLOG]` | 49 | Fires | Still needed |
| `105_fix_schema_compact` | `[COMPACT]` | 359 | Continues | Still needed |

`102_` is fixed at the source.
With the same message as before the update (hash match), the duplicated compressed-schema system messages no longer appear side by side.
`103_` showing 0 for a while was only because its turn had not come,
and since `quest_event_log` grows in the latter half of quest progress, it stays at 0 while in town.
What `105_` trims is the repr of the schema embedded in the prompt body (§2.12),
which is a different thing from the "duplication and amplification on regeneration" that the game fixed.
`105_` was later merged into `127_`, and now shrinks only for a launch that shares the context length (no `--parallel`) (VERIFICATION_LOG.md §2.3).

`102_` was disabled with `superseded: main_023` (`103_` likewise in main_024).
It is disabled rather than deleted so that it remains as a detector.
The evidence just before disabling it was that, on the same `LlamaCppClient` path, `[COMPACT]` appeared 349 times
while `[DEDUP]` appeared 0 times (cloud runs go through neither on this path,
so this comparison holds only for local records).

> 0 entries alone is not evidence that something became unnecessary.
> If the operation was not passed through, it cannot be told apart from its turn simply not having come.

### 1.7 What it looks like when you inject right after launch (unrelated to updates)

If you inject before the game's modules are all in place, targets that cannot be applied are put on hold and re-applied each time more become available.
Looking only at the `patches:` count partway through makes it look as if an update broke something.

The watcher (`tools\watch.bat`) waits for the window to appear before injecting.
All three launches on the same day went through the following three stages, with nearly the same intervals and counts (111 MODs):

| Time since injection | patches | Pending | Contents |
| --- | --- | --- | --- |
| 0 s | 288 / 210 target / 48 mod | 569 | `__main__` is still being assembled. 400 of the pending ones are `__main__` targets |
| 8 s | 881 / 397 / 106 | 9 | The rest wait for the image generation modules (`image_generation.*` / `scripts.image_processing.*`) to be imported |
| 19 s | 908 / 417 / 109 | 0 | Everything applied |

- `boot complete: N/N mod(s) applied` is not evidence that the hooks were placed
  (it reaches that number as long as `apply()` raises no exception).
  What to check is the next line, `patches: N applied on M target(s)`
- Re-injection is safe (`replacing a previous patch layer` appears and nothing is applied twice)
- Functions in `__main__` do not exist yet while it is being assembled.
  `001_crash_recorder` could not find `__main__.report_crash` in its first `apply()` in 77 of 89 sessions.
  In the days when it gave up on the spot, it never got loaded in two pids where the boot happened only once.
  So `001_` waits by itself until it appears

### 1.8 Prompt-related MODs do not work on the cloud LLM path

The path is the per-provider `request_llm_inference_*`, which does not go through `LlamaCppClient` (§2.12).
`111_` was dealt with in v4 by switching to hooking an alias of `llm_manager` that is independent of the provider.
The only MOD where not working does real harm is `103_` (the bloat of `quest_event_log` happens in the manager layer, so it grows in the cloud too).
`102_` is already fixed by the game, and the target of `105_` is specific to local.
`301_` does not use `LlamaCppClient`, so it works in the cloud too.
A single MOD can work in only half of it (the side that hooks `llm_manager:quest_referee*` works).

Paths added by game updates that have not yet been tested are listed in VERIFICATION.md §3.74.

---

## 2. Game internals reference

### 2.1 Threads

`process_choice` is called on the main thread; inside it, it hands `execute` to another thread and returns immediately.

- UI and pygame are touched from Kivy's `Clock`. Do not touch them directly from inside `execute`
- Pressing from the Clock follows the same path as a real button press. There is no need to start your own thread
- Finish long work synchronously inside `execute`.
  If it then hands off to yet another thread and returns immediately, the game decides the action is over and gives control back
- Do not measure work handed off asynchronously from before and after the call.
  The span before and after `process_choice` does not capture "the middle"
  (measured: `process_choice` returned in 2 ms, `elapse_days` came 2 ms later,
  and `execute` returned 5.7 seconds after that. VERIFICATION_LOG.md §2.50)

### 2.2 Choice buttons

```python
app.buttons = [{'text': '会話する', 'spec': PhaseSpec('DisplayTalkChoice', [])},
               {'text': '<NPC名>', 'spec': PhaseSpec('ConversationStartManager', ['73'])},
               {'text': '出る',     'spec': PhaseSpec('MovePhaseManager', ['20','134','7'])}]
app.to_display_buttons    # list of strings being displayed
app.display_button_map    # display position -> index into buttons
app.choice_button_page    # current page of the page turner
app.refresh_choice_buttons(reset_page=True)
```

`PhaseSpec(cls_name, args)` is not a manager instance but the recipe for making one.
When pressed, `getattr(__main__, cls_name)(app, *args)` is built and passed to
`app.process_choice(that, string)`.
The pressed index is looked up again through `display_button_map` (`ui.pressed_entry` does the same thing).
When the choices do not fit on one page (8 slots), the last slot becomes `次` (Next), and that slot of `display_button_map` holds the string `'next'` instead of an index (record of `206_`: `['<int>'×7, 'next']`. `choice_button_page` is 0).
A slot that is not an integer is not a button, so `ui.pressed_entry` returns None, and a press of `次` is passed to the game's processing as it is.
If you pull `buttons[7]` with the index as is, a MOD that shows its own list hijacks the page turning (VERIFICATION.md §3.50).
The strings of the slots on the second and later pages (the going-back side) are not yet measured.

> `app.function_correspond_to_input`, despite its name, is not a correspondence table but a single `PhaseSpec`.
> It holds "what to call if free input were sent right now".

Do not write your own class name in a `PhaseSpec`.
`PhaseSpec.to_dict()` exists, which means buttons can be stored in the save.
If you write your own class name, `getattr(__main__, ...)` fails when the game is started without the MOD
(injection disappears together with the process, so this always happens).

The way to make your own button is to give the spec an existing harmless class (`JustSetButtonToNormalPhase`),
and to intercept the press by hooking `InstantaleApp.on_button_press` and looking at a custom key in the button dictionary
(a MOD does not hook it itself but leaves it to the loader's integration API `choices`. TECH.md §3.3.14).
It looks at a custom key (a mark) rather than the string so as not to catch the game's own button with the same string.

A `PhaseSpec` you build yourself is limited to those whose argument values have been confirmed by measurement.
It runs on the game side at the moment of the press, so it is outside our `try`/`except`.
One wrong argument crashes the game.

#### Only `text` and `spec` are stored in the save

Custom keys (marks) are not stored (confirmed in 8 real saves).
So after returning to the title, loading or re-injection, your own button has been restored without its mark.
If you detect duplicates by the mark, you cannot recognize it as your own, and the same button appears twice.
The restored one has the spec `JustSetButtonToNormalPhase`, so pressing it does nothing,
and although they look the same, only one of them works.

The loader's integration API `choices` records the marked buttons just before saving, and after loading re-applies the marks to the buttons of the same screen (TECH.md §3.3.14).
As a safeguard for when it cannot re-apply them (there is no record in the integration API, or the screen is different), pass `ui.Screen.prune_stale(buttons, list of labels)` before inserting.
It removes only those for which all three hold:
"my label (prefix match)", "no mark of any MOD" and "harmless spec".

> "No mark of my own" is not enough.
> A cleanup hooked into `refresh_choice_buttons` runs whatever the screen is,
> so a button that another MOD is showing right now also looks like "has no mark of my own"
> (`302_`'s `やめておく` (Never mind) was deleting the cancel button of `309_`'s confirmation screen).
> The judgment is made by "there is no key starting with `mod_`" (`ui.MARK_PREFIX` / `marked_by_a_mod`).
> The labels used for cleanup must also be wording that exists only in that MOD.

When the choices do not fit in the four on the left, the right panel (`hud.right_button_layout`) opens.
It is the same rectangle as the battle info panel (`hud.top_info_layout_battle`), and if it stays open when a battle starts, it overlaps the display of the enemy's HP.
A right panel opened after entering battle did not close even when the four battle choices were drawn (`update_ui` → `update_button_texts`, nor `display_button_load(0)`),
and stayed overlapped until the end of the battle (real game, 2026-10-05).
What closed it was the start of the waiting display (the dot advance in `process_choice`) at the start of the next scene.
There is a record of `display_button_load` closing the right panel outside battle (VERIFICATION_LOG.md §2.60).

The reason it does not close is the HUD's own flag (real game, 2026-10-08. VERIFICATION.md §3.91):

- What opens and closes the right panel is the HUD's `update_button_texts` (`new_hud.py:2126`, the caller in the run where it closed after battle).
  However, while the HUD's `in_battle` (a Kivy BooleanProperty with no observer attached; a different thing from `app.in_battle`)
  is set, it does not touch the right panel
- When entering battle, this flag is set before the previous screen's right panel is closed. So if the preceding choices were 5 or more,
  the right panel remains whether the MOD or the game starts the battle (the "happens either way" in VERIFICATION_LOG.md §2.59).
  During one battle move (`攻撃` (Attack)), the opacity never moved, and it closed in `update_button_texts` after the battle ended and the flag came down
- Lowering `app.in_battle` during battle and calling it does not close it. Lowering the HUD's `in_battle` for just that one call and calling
  `update_button_texts(app, current choices)` closes it, and the enemy panel became visible again. Even when the game closes it,
  the buttons inside (`right_buttons`) stay at opacity 1 and enabled, and only the panel's `opacity` goes to 0
- The loader's integration API `choices` waits for the end of drawing at every rebuild and closes it again in this way (TECH.md §3.3.14)

The signal that a scene has ended (`refresh_choice_buttons`) comes from a worker thread, and the game draws the choices through `update_ui` in a later frame.
If a MOD starts the next scene with `process_choice` right after the signal, the late drawing paints the previous scene's choices and the right panel stays open.
Before starting, wait for `ui.choices_painted(app)` (whether the HUD's `button_texts` matches `to_display_buttons`).

#### Where the rebuild (`refresh_choice_buttons`) comes from (real game, 2026-10-06)

The rebuild is sometimes called from inside the game's function that builds the screen.
The rebuild runs earlier than a MOD that hooks that function and rewrites the wording after `orig`.

| Scene | Where the rebuild comes from | What was learned |
|---|---|---|
| The travel-method screen of a land move | Inside `AreaMoveCofirmation.update_button_display` | Processing "before the rebuild" runs before the post-processing of the wording wrapper (`314_`) |
| On arrival at a facility | Inside `MovePhaseManager.move_phase` | What is decided by the arrival (the post-processing of `move_phase`) is not in time for that rebuild and appears in the next one (the bounty hunters of `316_`) |
| The screen restored by a load | Only the rebuild after the load | The wording is what was left in the save. A screen-building function such as `update_button_display` does not run. If the settings were changed after saving, an old amount or number of days appears (`314_`) |

Do not read back the wording you wrote yourself to extract the original value (such as a fare).
After a load, the wording you wrote comes back as the game's wording.
Read the original value only when the wording is in the game's format (`馬車(1000G)`, Carriage (1000G)).

### 2.3 Steps for changing choices

If you miss any of these three points, the data is correct but the screen does not change.

1. Go through `process_choice`.
   Rewriting `app.buttons` and calling `refresh_choice_buttons()` directly does not change the display.
   Make your own phase class (having only `execute(choice_text)`) and put it on the same path
   (do not put that class in a `PhaseSpec`)
2. Do not swap in the middle of the same flow as the press.
   The game draws inside the press handling, so swapping before that gets reverted to the old contents by the later drawing.
   Putting it on `Clock.schedule_once(..., 0)` satisfies both conditions: next frame and main thread
3. What draws is the HUD.
   `refresh_choice_buttons` only goes as far as rebuilding `to_display_buttons` and `display_button_map`.
   What actually draws is `InstanTaleHUD.update_button_texts` (Kivy property observation),
   and the observed target is on the HUD side (`app.to_display_buttons` is not observed).
   Find the HUD by the type `InstanTaleHUD`, not by attribute name

All of these are contained in `ui.Screen.apply_buttons` / `paint`. Do not rewrite them on the MOD side.

A load does not rebuild either.
It only restores the choices stored in `game_variables["buttons"]`,
so a screen whose choices were empty at the moment of saving stays empty after loading and you cannot move on from it.
A MOD that rewrites the standing location also places that location's choices (TECH.md §5.8).

A rebuild (`refresh_choice_buttons`) also runs partway through a load, but at that point the characters (`world.characters`) are still 0
and the roster is still empty (2026-10-06, measured with saves made on the Underground Office and death-penalty verdict screens). The protagonist's belongings and the quest list (`world.quests`) are in place.
It can also run not with 0 characters but with no conversation partner yet (2026-10-18, a save made during a conversation with a companion. VERIFICATION.md §3.102).
Buttons that are shown by looking at characters or companions are not shown in this rebuild. What rebuilds after everything is in place is the loader's integration API `choices` (TECH.md §3.3.14).
Even if a MOD's button is pressed, the game does not save (because the press handling is hijacked).

The party panel has the same structure, and rewriting `app.party` alone does not change it.
What draws it is these two: `InstantaleApp.update_party_member(dt)` and `InstanTaleHUD.update_party_display(*args)`
(`ui.Screen.paint_party`).
A MOD that added or removed party members calls this last
(`348_` calls it after the parting text has finished flowing when parting in conversation. If the member disappears before the text, it looks as if they left before the parting).

#### What is actually shown on screen

| What | Where |
| --- | --- |
| Choice text | `hud.buttons[i].text` on the left (container is `button_layout`) and `hud.right_buttons[i].text` on the right (`right_button_layout`). Both have 4 slots, and together they match the 8 slots per page in §2.2 (there is a real case where `Talk` (`会話する`) was in `right_buttons[0]` on the right. Which index is drawn to which side is not yet measured). A different thing from `app.to_display_buttons` |
| Whether free input is allowed | `hud.text_send_button.disabled` |
| Story text (scene description, LLM response) | `hud.text_display` (`kivy.uix.label.Label`) |

Measurements of the story text label (found by `112_` at run time):
`font_size=27` / `line_height=1.8` (Kivy's default is 1.0, so the game deliberately widens the line spacing) /
`text_size=[1340.8, None]` (only the width fixed) / `texture_size=[1340, 3738]` for a 750-character text.

> `hud.text_display.text` does not exactly match `hud.display_text`.
> In measurement, the relationship was that one contained the end (or start) of the other.
> When searching for the story text label by string, do not assume an exact match.

#### Printing out the story text (typewriter)

`InstantaleApp.add_text_display(self, dt, context, index=-1)`.
Measured (`211_probe_text_speed`):

| | Measured |
| --- | --- |
| Characters advanced per tick | 1 character (average 1.03 to 1.11; rarely 2 to 3) |
| Tick interval | `app.text_speed` seconds. Changes immediately when the setting is changed (no restart needed) |
| `text_speed=0.04` / `0.08` | 48 to 50 ms = 20 chars/s / 80 to 83 ms = 12 chars/s |
| Default for language `ja` | 0.07 (`scripts.functions:get_default_text_speed_for_language`) |

The interval is rounded to frame boundaries (60 fps = 16.7 ms steps. 0.04 is 3 frames, 0.08 is 5 frames).
However small a value you enter, the fastest is "1 character per frame" = 60 chars/s.

The height is re-decided by the game itself with `InstanTaleHUD.update_label_height()`.
After touching the label's `line_height` or `text`, call this after `texture_update()`.

### 2.4 The waiting display (the "…" animation)

The form in which the game stops operation during a long process.

| Element | Value |
| --- | --- |
| `app.is_button_enabled` | `False` |
| `hud.buttons[i].text` | `.` → `..` → `...` (cycle of about 0.3 seconds). Shown in all slots |
| `hud.text_send_button.disabled` | `True` |
| `app.text_input_disabled` | Stays `False` (so this is not the mechanism) |
| `app.buttons` (the list of specs) | Not touched. Only the display is replaced, so no cleanup is needed |

It is the game itself that advances the dots (real game with `234_probe_busy_display`, 2026-09-25. While waiting during a rest at an inn).

```text
process_choice(...)                 is_button_enabled = False
display_button_load(dt)  Clock      advance the dots by one frame, write to to_display_buttons,
    → update_ui → hud.update_button_texts   draw, and re-reserve itself about 0.3 seconds later
    ...（0.3秒ごとに . → .. → ... ）
finish_button_load（ワーカー）       is_button_enabled = True → refresh_choice_buttons
display_button_load(dt)             sees True, draws the current list, and does not reserve (stops)
```

- Calling `display_button_load` while waiting also starts a reservation from that call.
  As many dot advances run side by side as the number of calls, and several frames advance in one cycle (the dots skip).
  When it returns to True, it draws as many times as there are lines and stops (in the real game 4 lines stopped in the same 1 millisecond)
- The dots are written to `to_display_buttons`, so after waiting the dots remain until the list is rebuilt.
  The game calls `refresh_choice_buttons` at the end of waiting and then draws
- The next frame is decided from the characters of the current list (`.`→`..`→`...`→`.`, and after a non-dot character, `.`).
  It does not count frames
- `process_choice` lowers the flag and starts one dot advance of its own.
  Starting a scene while another dot advance is running makes two, and the dots advance fast
  (real game 2026-09-25. Only during the closing scene, it became 0.1-second steps)
- The game itself also starts several dot advances within one wait (real game with version 4 of `234_probe_busy_display`, 2026-10-08).
  What starts the dot advance is `scripts.functions.button_load`, which is called for each waiting process and each time
  adds one `Clock.schedule_once(display_button_load, 0)`. It does not stop one that is already running.
  There were 39 calls that started the second or later line, and all were the game's own `button_load` (0 started from a MOD).
  The processes that were calling it were the start of conversation (one more `_1` from inside `conversation_start_method_0`),
  conversation continuation (`conversation_continued`), the start of battle (`start_battle` → `sb_1`) and the end (`end_phase`),
  the battle turn (`battle`), the referee (`quest_referee_phase`), quest search (`search_quest`) and so on.
  At the close of a battle, 7 lines ran side by side, and the dots advanced about 24 frames per second (about 3.4 frames with one).
  It has not been measured without MODs, but since what calls it is the game's code, it should be the same.
  `152_fix_small_bugs` stops the surplus lines and returns it to one
- The Clock removes a one-shot reservation from the list (`Clock.get_events()`) before calling it
  (`ClockEvent.tick` of Kivy 2.3.0. It is called after `if not self.loop: self.cancel()`).
  Within a `display_button_load` called from the Clock, the `display_button_load` visible in the list is only the other lines
- To end the wait, the worker goes `is_button_enabled = True` → `refresh_choice_buttons`,
  and the next frame draws the current list.
  If you want to cover that, lower the flag at the spot where you assemble it (the worker) and turn the list into dots
- Disabling and enabling the send button is done from inside `scripts.functions` (`disable_text_send_button` /
  `enable_text_send_button`)

Your own processing can show the same thing (`ui.Screen.busy_on` / `busy_off`).
The loader lowers the flag and, if no dot advance is running, starts one just once (it does not advance the frames itself).
If dots are showing in a slot, it writes those dots into the list, and `start_phase` removes the running dot advance before starting.

It can also be used to hide the seam between screens.
Between closing a conversation and opening the next screen, the end processing of `ConversationEndManager`
restores `app.buttons_backup` (the list of conversation partners), so it is visible for a moment.
Connecting with the waiting display kept on hides it:

```text
押下 → busy_on() → 会話を閉じる → in_conversation が落ちるのを待つ
     → busy_off(restore=False) → 次の画面を開く
```

Pass `restore=False` (do not redraw the original choices = do not show the old screen).

### 2.5 Conversation

The conversation screen always lists `Finish Conversation` (`会話を終了する`), and its spec is
`ConversationEndManager(app, in_conversation_id, finisher, end_text)`.

- `args[0]` is the id of the person currently being talked to.
  The partner can be identified just by reading the screen's buttons (there is no need to trace `ConversationStartManager`)
- When you talk to a shop owner, the facility's entrance is attached at the head of the conversation buttons (for a shop, `Trade` (`売買する`)).
  The kinds of facility it adds are hard-coded in `conversation_start_method_3`; the constants in the exe are `general_store` / `specialty_shop` / `medical_facility` → `ShoppingStartManagerRemake`, and `blacksmith` → `EquipmentReinforcementStart`.
  It does not look at the facility's `choices`, so adding `Trade` to the `choices` of an inn or blacksmith does not make it appear in conversation (`340_` inserts it itself. VERIFICATION §3.105 / §3.114)
- During a conversation, `app.buttons` is just the one `Finish Conversation`.
  The conversation screen uses the same choice list as a facility, so your own choices are inserted in front of it
- A conversation is a "state", not a screen.
  Clearing the portrait and updating the relationship values are inside the end processing,
  so it cannot be closed just by swapping the buttons for another screen (`app.in_conversation` remains and the portrait follows you)
- To close it, copy the screen button's `args` as they are and replace only `end_text`.
  That field is free text, so if you write the circumstances there, they remain in the conversation summary and the life log
- Wait until closing finishes (up to about 120 seconds, because the LLM runs for the summary).
  Watch for `app.in_conversation` to come down with the Clock
- When it closes, the choices saved when the conversation began (`app.buttons_backup`) are restored. They are not rebuilt.
  From main_026 on, hiring is decided inside the conversation (`ConversationPhaseManager.resolve_employment`) and the conversation continues after hiring,
  so if you hire at the guild and close the conversation, you return to the adventurer list with the hired person still on it.
  Re-entering the list makes the hired person disappear and the list is rebuilt (real game, 2026-10-15. This is the game's own behavior, not a MOD's effect)

#### Tell screens apart by the spec's class name, not by strings

| Marker | Meaning |
| --- | --- |
| `ConversationEndManager` is present | A conversation screen |
| `DisplayTalkChoice` is present | You can choose a conversation partner = the facility's root menu |

The quest list (where `QuestChoiceManager` entries are lined up) has neither, so they do not nest.

In main_023, `FreeFacilityManager` started to go through `process_choice` (§2.21).
The class itself is in `scripts.free_facility`, not `__main__`, so
it cannot be fetched with `getattr(__main__, cls_name)`.
Neither of the two markers above is present, so it passes through as "a third state that is neither a conversation screen nor a facility root menu".
Write the judgment by the presence of markers, and do not fall back to a default side for anything not known.

The `Actions` (`行動`) menu is a separate system from `app.buttons` (the info layout at the top of the HUD):
`toggle_to_action_in_conversation` / `toggle_from_action_in_conversation` /
`start_battle_with_in_conversation` / `show_npc_item_window`.

To start a conversation phase yourself, put it on the same path as when the player chooses an NPC:

```python
app.process_choice(ConversationStartManager(app, npc_id), npc_name)
```

You do not need to go through `DisplayTalkChoice` (the NPC list).
The game's own implementation runs everything for portraits, conversation history, relationship values and end processing.
The signal that a conversation has begun is `<行動: 話しかける>` (<Action: Talk>),
and to change its direction, replace only a copy of the messages passed to `llm_manager:conversation_starter`.

To replace the whole conversation LLM (`conversation_facilitator` / `_after_retrieval`)
and make several people speak, use `404_party_talk`.
The game reads only `content_violation` from the return value, plus `action.type` / `action.statement` /
`action.call_free_action`, so if you build a type with the same fields using `llm.create_structure` and return it,
the game's display, history and end processing run as they are.
As long as it returns `call_free_action=False`, it does not enter the free-action GM (`master_ai_facilitator_from_conversation`).
The portrait visible during a conversation is the single `hud.character_image` (`center_x` 0.5 / `center_y` 0.43,
`size_hint=(1, None)`, class `NearestNeighborImage`; measured by `212_`).
`hud.character_image_right` is your own portrait, shown only when the character sheet is open, and is not an element of the conversation.
The image is each NPC's `image_src["fullbody"]`.
Inside a quest too (outside battle), pressing a slot in the party list starts a conversation with that member on the same widget. It does not start during a battle.
The image inside a party list slot is the face picture (`image_src["face"]`, `face_image.png`), shown in town, during quests and during battles alike.
The widgets of a closed conversation portrait and of the character sheet stay with their last picture at opacity 0 (VERIFICATION.md §3.167).
The canvas of the partner slot (the crop and the image Rectangle) moves to follow the widget.

### 2.6 Timing of interruptions

If you interrupt in the middle of the cleanup after a move, quest end or conversation end (pouring in text, swapping buttons, summarizing),
things do not mesh.
Watch `ui.IDLE_SIGNALS` = `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` with the
Clock and run only when it is idle (`ui.Screen.when_idle`).

There are six flags for checking whether you are in battle or conversation.
`in_battle` / `in_boss_battle` / `in_colosseum_battle` /
`in_conversation` / `in_free_input` / `in_action_in_conversation`.
For who sets and who clears each, see "Who sets and clears the flags" at the end of this section.

The background currently visible is also saved (`game_variables["location_image"]` holds the full path of the image; confirmed in a real save).
`location_image` is the screen background itself; the game's background change (`change_background_image_*`) writes it, and later `update_ui` draws it through the HUD's `update_image_source` (real game with version 2 of `234_probe_busy_display`. About 2 seconds from the call to the drawing). If you rewrite it only during saving and then restore it, the background looks like it switches every time (real game, during a stay in `330_`).
A load shows it as it is, so a MOD that rewrites the standing location also changes the image together with it (TECH.md §5.8).

For the game's own facilities, this image matches the standing location.
Comparing the standing facility name with the image's folder name in the 7 saves at hand,
all 5 that stand at an original game facility matched (the remaining 2 are an entrance/exit pair, saved in the middle of a move).
It is not updated for facilities added at run time (ids with `mod:`).
The image in a save made inside the dojo of `331_` stayed that of the connected ward
(the original `ward`).
(From v1.24.2, a save made inside a MOD building is written with the entrance as the standing position and the entrance's image. TECH.md §5.8)
Measure separately what is actually shown on screen (this comparison looks only at the contents of the save).

`in_conversation` holds not a boolean but the id of the person being talked to (confirmed in a real save:
an NPC id was stored in `game_variables.in_conversation`). Reading it as a boolean causes no trouble, but
since it is a place where an id is written, a MOD that has an id it does not want to appear in the save also cleans it here (TECH.md §5.7).

The moment a move ends is after `MovePhaseManager.move_phase` returns.
The scene description (`llm_manager:narrator`) is called inside `move_phase`.
So the form "set a flag after it returns and pick it up at the next `narrator`" is off by one step.
To join the scene description, set the flag before calling `orig` and let the nested `narrator` pick it up (`300_`).

> A flag does not necessarily work the way its name suggests. Measure before using it in a condition.
> `in_shopping` stays True even when you merely go back and forth outside the shop
> (whether the shopping window is open is checked with `is_popup_window_opened`).
> `in_battle` also sometimes fails to come down depending on the path (§2.10).

#### Who sets and clears the flags

Real game with `239_probe_game_flags` (2026-10-06: shops, conversation, free input, moves, loading, colosseum win and retreat, battles from free input and from conversation, hiring. VERIFICATION_LOG.md §2.89).
All the flags are instance attributes of `app` (not Kivy properties), all seven are stored in the save's `game_variables`, and `load_game_new` writes them back on load.

| Flag | Set by | Cleared by | Read by the game as a condition |
|---|---|---|---|
| `in_shopping` | `Trade` (`ShoppingStartManagerRemake.shopping_start_method_1`; setting the flag to False and then pressing gives False → True) | Nowhere. None of closing the window (pressing outside the window → `close_shopping_window_process`), leaving the shop or moving writes to it (measured starting from False). The window has no close button. It is False only while the world has never yet opened a trade window | Not read (it is read only when `save_game` saves) |
| `in_conversation` | Start of a conversation (`ConversationStartManager.conversation_start_method_1`. The partner's id) | End of the conversation (`ConversationEndManager.finish_conversation`). When a conversation leads to a battle, the game itself ends the conversation after the battle. After `Hire` the conversation continues | Start and end of a conversation, start of free input, closing the trade window, loading, `update_ui` |
| `in_action_in_conversation` | The `Actions` panel above the conversation (`toggle_to_action_in_conversation`). In this version that panel has size 0 and does not appear on screen | End of the conversation (`finish_conversation` writes False every time) | Not read |
| `in_free_input` | Start of free input (`FreeInputStart.method`) | End of the same processing (`FreeInputStart.end_process`; in a conversation, `end_process_in_conversation`). When free action leads to a battle, it stays set during the battle and comes down when the continuation after the battle finishes | Not read |
| `in_battle` | Start of a battle (`BattleStartManager.start_battle`. The value is a kind such as 'normal') | The game clears it for any of: a colosseum win (`BattleEndInColosseum`), a retreat (`BattleEndManager`) and a free-action battle (`BattleEndInFreeAction`) | Choosing the track on load, and `update_ui` |
| `in_colosseum_battle` | Start of a match (`ColosseumMatchStart.method`) | On a win, the game (`BattleEndInColosseum`). It remains after a retreat (§2.10; `107_` clears it) | Choosing how a battle ends (`BattlePhaseManager.check_battle_end`) |
| `in_boss_battle` | Not measured (§2.10) | Not measured | Not read outside battle |

The game does not use `in_shopping` as a condition, so the game's behavior does not change even if it stays set.
Only a MOD that reads it is affected, so the loader does not put it in `ui.BUSY_FLAGS`, and `tools/check_mods.py` reports an error if a MOD reads it (TECH.md §2.3).
The flag itself is cleared by `107_fix_battle_flag_stuck` version 6 after the window is closed, after a load, and at the time of injection.
Boss battles, and the paths where an arrest ends a conversation or free input, have not been measured (VERIFICATION.md §3.86).

### 2.7 Data structure of the world

The current location hangs off the player's character, not `app`
(the 97 attributes on the `app` side contain nothing like current_facility).

```text
app.player.location      -> Facility   app, characters, choices, config, connections,
                                       description, facility_type, id, name, owner, parent_node
app.player.current_node  -> Node       facilities(dict), entrance_facility, ...
app.player.current_area  -> Area       name, descriptions, bgm, resident_npcs, size, ...
app.world.characters     -> {id: Character}    Facility.owner is this id (str)
```

- Facilities are nested as `areas[id].nodes[nid].facilities[fid]`.
  The `node` of `initial_location` can be null, so search by brute force over the nodes (`ui.find_facility`)
- A `Character` also holds its own `id` (the 55-attribute dump of `210_`:
  the first entry of `world.characters` had `'0'`, the same as its key).
  It has not been confirmed whether this matches the key for every entry.
  It is also copied into shallow clones, so use it to identify a person where a clone may be passed
  (looking up by identity while scanning `world.characters` misses for a clone).
  If you rely on it, check it against the answer found by identity and record any mismatch
- `Facility.characters` can contain duplicates (`['69', '69']`). Make it unique when choosing a speaker
- A guild is `facility_type == 'guild'` (`ui.find_guild`)
- The `facility_type` values that exist: `entrance` / `exit` / `ward` / `guild` / `inn` /
  `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` /
  `administrative_office` / `underworld_office` / `colosseum` / `slave_market` /
  `location` / `dungeon_location`.
  Of these, `ward` / `location` / `entrance` / `exit` are passages with no owner
  (the 3 real-save worlds also have one `training_facility` each. `free` is in §2.21)
- A facility id is unique only within a land (in all 3 real-save worlds the same id exists in different lands).
  To point at a facility across the world, hold the pair `land id/facility id` (`worlds\<world>.json` of `324_` has that form)
- `Area.size` cannot be read at run time (neither `207_` nor `324_` could obtain it in 38/38 real-game runs. VERIFICATION_LOG.md §2.83).
  The kind of land is taken from `save_data_dict["areas"][id]["size"]` (`size_of` in `324_`)

#### The form in the save is not the form at run time

| Item | Right after load | During play |
| --- | --- | --- |
| `player.current_area` | The area id as a string (`"7"`) | An `Area` object |
| `player.location` | The facility id as a string (`'106'`) | A `Facility` object |
| `app.world.characters` (the run-time roster) | Almost empty (1 entry in the record of `224_`. VERIFICATION_LOG.md §2.81) | `{id: Character}` |

> This is the cause of "it works in a new world but not after loading a save".
> A button shown depending on the facility type does not appear only right after a load,
> and it gets fixed after moving somewhere and re-entering, so the cause is hard to see (this actually happened).
> When looking up a facility, do not use `player.location` directly but go through a function that also resolves by id (`ui.current_area` for areas, `ui.current_facility` for facilities).

The same goes for flags; they are saved in the save and sometimes do not come down
(there is a measurement where `app.in_shopping` stayed True even after entering the guild after a load).

> A flag is only an inference that "another screen is showing".
> If you have a way to look at the screen itself, trust the screen.
> If you branch on a flag alone, in a world where it got stuck once the feature never appears again.

### 2.8 Party

Do not assume where the roster is or what shape it has.
In the save, `game_variables['party']` is an id array such as `['player', '63', ...]`,
but at run time the same thing cannot necessarily be read from `app.party`, and it is not necessarily a `list`.
In the real game, `app.party` and `app.escaped_member_in_battle` were `{id: Character}` dictionaries,
and `app.original_party` and `app.surrendered_characters` were lists.

On load, the companions are built from the ids in `game_variables['party']` after `World.__init__`.
The order is that of `world.characters`, not of this array.
A save made in the middle of a conversation looks up the `in_conversation` id in `world.characters`, so if that person is not there the game crashes with a `KeyError` in `update_character_image`.
The loader does not write the rest of a conversation with a MOD's person to the save (TECH.md §5.7, VERIFICATION.md §3.162).
The start of a conversation copies the choices at that time to `buttons_backup`; the end of a conversation puts `buttons` back from there and the free input back from `input_backup` (checked in real saves before and after).
While an offer of employment is open, `pending_employment` holds `{"npc_id", "price"}`.
The case where a person in the party ids is missing from `npcs` has not been tried.

The procedure taken by `ui.party_stores` / `pick_store` (made by `302_`, used by `348_`):

1. Collect all candidates (`app.party` / `game_variables['party']` / `world_dict[...]` /
   `world.party` / `player.party`, plus a scan of attributes with `party` in the name)
2. Look at the contents and choose the real one (the roster always contains `'player'`)
3. Accept both `list` and `dict`
4. Read elements whether they are id strings or `Character` instances
5. When writing, remove from every container that holds the same id
6. If none is found, dump everything the app holds (`dump_census`)

Related `game_variables`: `original_party` (backup for a temporary swap) /
`quest_party_accompany_backgrounds` / `escaped_member_in_battle` /
`is_party_member_talk_enabled`.

#### The party panel on screen is fixed at 3 slots (the constant table of `instantale.exe`)

However many people are in the roster, the HUD creates only three slots.

```text
bottom_info_layout
  party_cells               range(0, 3)  ← fixed at 3 here
    ClickableFloatLayout    size_hint=(1, 0.33) / has member_id
      StencilFloatLayout → Image (portrait)
InstanTaleHUD.update_party_display(*args)          runs when party_members (DictProperty) changes
InstantaleApp.on_member_label_press(label_index)   -> party_cells[i].member_id
                                                   -> process_party_member_choice(id)
```

- The 4th and later members do not appear because there are not enough slots, and `party_members` is not missing anything
  (conversation and battle both proceed including the 4th member). Adding slots makes them appear (`116_`)
- The partner on a press is decided by the index into `party_cells`. If you reorder them, the person pressed and the person talked to no longer match
- The contents of a slot (which key the portrait's `source` comes from) cannot be read.
  Compare the filled slots with `party_members` and treat the places that match as the correspondence
- Duplicating a slot does not bring its border along (canvas drawing instructions are not copied).
  Rather than drawing the line yourself, call `add_border(widget)` / `add_border_before(widget)` of `scripts.hud.new_hud`
- A slot's `size_hint_y` is `0.33`, not 1/3.
  If you apply a ratio recomputed by the number of rows to a stretched band, the original slots shift by a few px because of the difference.
  When rearranging, place by measured coordinates rather than ratios
- `update_party_display` draws each child of the band as a "slot".
  Putting something that is not a slot into this container crashes at that moment (`IndexError`; it occurred when `116_` placed a black panel)
- Do not save the choice buttons' `disabled` and write it back.
  The game disables the choices only while waiting for a response,
  so if you save the value at that moment and write it back later, it stays disabled even after it should return to enabled (this occurred in the real game with `116_`)

#### Do not write your own removal. Call the game's own

```text
InstantaleApp.remove_party_member(member_id)
InstantaleApp.get_party_leave_facility(character_instance)      -> (facility, node)
InstantaleApp.move_npc_to_facility(character_id, character_instance,
                                   target_facility, target_node=None, register_facility=True)
```

- What actually rewrites the roster is inside `remove_party_member`.
  To decide whether to remove, it is enough to pass or not pass through this call, and there is no need to touch the roster
- `get_party_leave_facility` returns a tuple.
  Passing it as is to `move_npc_to_facility` crashes
  (the parting itself succeeds and only the re-placement fails, so it is hard to notice)
- `remove_party_member` itself does not move the NPC. The caller re-places them, after the removal
- Do not remove without deciding where to place them.
  If you remove in a land where the destination cannot be looked up (such as a dungeon), that NPC ends up nowhere in the world
- An NPC that has been moved does not return to their post on their own.
  The game has no behavior of "going back to the original place"

> A MOD that moves NPCs must also return them.
> Save the `location` and `current_node` from before the move, and send them back when the role ends.
> If you move them without saving, the move cannot be undone (even if you delete the MOD, the NPC stays there).
> The transfer originating from the party (`348_`) is no problem
> because the one that moves them is the game, and the MOD only replaces the destination.

#### Dissolving the party on quest clear

```text
add_text('パーティは帰還した...') → rewards / talent
remove_party_member('71')  from QuestEndManager.method_1 (instantale.py:6602)
                           <- QuestEndManager.execute (:6635) <- run (threading.py:953)
add_text('…はパーティから離脱した。')
```

- `QuestEndManager` (`__init__@6508` / `method_1@6511` / `execute@6634`. The dissolution is at line 6602).
  It runs on a separate thread. The abandonment side is `QuestRetireManager`
- Abandonment happens when the referee chooses retire from free input during a quest. After `パーティは撤退した...` (The party retreated...), the companions are dissolved and end up at the area's entrance (real game, 2026-11-07)
- The return comes before the dissolution, so at the time of the dissolution `player.current_area` is already the town
- The game's destination is `initial_location` (the place where they were hired)

Whether you are inside the dissolution is checked by the identity of the code object.
Do not count by stack depth (one `@ctx.wrap` wrapper layer gets in between).
The function name is not enough either (`method_1` / `execute` are names held by 12 managers), so
`frames.owner_of` names the owning class.
Do not look at the stack in `move_npc_to_facility` (it is also called for an NPC's daily moves, so
only look up in a dictionary whether this is "someone just dissolved").

### 2.9 Quests

There are three places with quest dictionaries. Their roles differ, so choose which one to write to before writing (§2.9.1).

```text
app.world.quests              {id: Quest instance}   the list while playing
app.save_data_dict['quests']  {id: dict}                 contents of the save
app.world_dict['quests']      {id: dict}                 the world's template
```

To detect a new id, take the union of the run-time list (`app.world.quests`) and the contents of the save (do not assume which one is registered first).

#### 2.9.1 What appears in the save is `save_data_dict`. `world_dict` is the world's template

What is written to `savedata.json` is `app.save_data_dict['quests']`, neither the run-time list nor the template (`app.world_dict['quests']`).
The game does not copy values written to the run-time list into the contents of the save.

| | Contents | Written to |
| --- | --- | --- |
| `app.world.quests` | All quests of that playthrough (22 measured). The game reads it while playing | Not written out |
| `app.save_data_dict['quests']` | All quests of that playthrough | `saves/<world name>/savedata.json` |
| `app.world_dict['quests']` | Quests at the time the world was created (12 measured) | `worlds/<world name>/world_data.json` |

Measured at the same moment (the record of `206_` and decoding of both files. VERIFICATION_LOG.md §2.66):

- `app.world_dict['quests']` has 12 entries and `savedata.json` has 22.
  Quests made on the board (ids 13 / 19 / 20 / 21) do not appear on the template side
- The states also differ. The same quest is `incomplete` in the template and `completed` in the save
- A difficulty written to the template is stored in `world_data.json`
  and also applies to another character newly started in that world
- A difficulty written to the run-time list (`app.world.quests`) shows on screen but
  does not appear in `savedata.json`
- In the test of deleting a quest (2026-10-10, world F. The procedure is "Deleting a quest" below), only when it was deleted from `app.save_data_dict['quests']` did it stay deleted after reloading.
  Deleting only from the run-time list brought it back on reloading (it was still in `save_data_dict['quests']` then)
- Values written to the run-time list are not copied into the contents of the save even across accepting, clearing and saving (2026-10-10, one real-play save checked against the log).
  `325_` wrote difficulty 74 to the run-time list right after generation and at the time of accepting (the game's own value was 67), the quest was accepted and cleared, and saving and reloading continued after that.
  The contents of the save stayed at 67 and `completed`.
  `config.status` appears in the save, so the game itself seems to write the state change into the contents of the save (the place where it writes was not seen)
- Whether a new quest is in `save_data_dict['quests']` right after generation has not been measured.
  `307_` / `325_` write twice, right after generation and at the time of accepting, so the log's `N store(s)` tells (2 means it is in)
- `get_quest_difficulties(area, world)` reads the run-time list.
  When it returned 5 entries for one land, the template had only 3 quests for that land
  (the 5 returned included 2 ids that do not appear in the template).
  This function is the source of shop lineups, pricing and enemy strength (§2.13.1.1),
  so writing to the run-time list reaches the game's own calculations

So writing from a MOD goes like this.

- If you only want to change how it plays, write only to `app.world.quests`.
  It does not remain in the save, so removing the MOD restores the original.
  What does not remain is rewritten at the next scene that reads it (`318_` takes this form)
- For a value you want to keep after reloading, write to both the run-time list and `save_data_dict['quests']`.
  The loader's `ui.set_quest_value` / `ui.quest_stores` return these two (from v1.15.1. Up to v1.15.0 the second was the template and did not reach the save)
- Do not write quests and difficulty into the template (`world_dict`). It would be stored in the world's file
  (the NPC numbering registry and facilities are different; the procedure for writing them to `world_dict` is settled. §2.23 / §2.28)

Buttons of the board (`DisplayQuestChoice`):
`PhaseSpec('QuestChoiceManager', ('settlement_quest', '2'))` /
`PhaseSpec('QuestSearchManager', ())` / `PhaseSpec('JustSetButtonToNormalPhase', ())`.

- `quest_type` is `'settlement_quest'`.
  It is a different system of values from the `quest_type` field of the quest dictionary (`'normal_quest'` and so on),
  and passing the save's value as it is crashes with `KeyError`
- `QuestChoiceManager.__init__` looks up `world.quests` for `'settlement_quest'`,
  and looks up `story_quests` for every other word (brute force by `206_`. All 12 words went through for story quest ids).
  Story quests on the board come as `'story_quest'` (the real game of 2026-12-11).
  The ids of `story_quests` are 0 to 4 and overlap with the ids of `world.quests`.
  Looking up `world.quests` by id alone mixes up a different quest (this is what `318_` did up to version 3)
- The entrance for quest generation is `QuestSearchManager`.
  `DisplayQuestChoice.generate_random_quest()` is the inner entrance that goes as far as generating the area, numbering and registering.
  To touch the contents, it is enough to just add to the `area_description` of the still-deeper
  `llm_manager_world_generate:random_quest_generator`
  (the output schema does not change)
- Replacing the `quest_difficulty` passed to `random_quest_generator` does not change the difficulty in the quest record
  (2026-10-21, real game of the escape from the execution ground in `336_`. 82 was passed, the record was 4, and the enemy had HP 160 and defense 16).
  It affects only the number in the prompt, so to change enemy strength, write to the record after it is made (both stores of `ui.set_quest_value`) (the form of `307_` / `325_`)
- `Search for a quest` (`クエストを探す`) (`QuestSearchManager`) is lined up only when the town has fewer than 2 uncompleted quests (measured).
  After searching, it returns to the board's list and the new quest is lined up (record of `206_`, 2026-08-26)
- It is safest to let the game build the list.
  If you open `DisplayQuestChoice` with `process_choice`, the game does both assembly and handing over = you do not need to know the argument values
- The board lists the quests in the current area's `quests` (the list of quest ids)
  whose `config['status'] == 'incomplete'`.
  It does not select by the quest's `neighboring_settlement_id` (where you return to)
  (2026-12-08, in the real game with the bundled English world Astergrave: the board in area 1 listed quests whose return area was area 4. VERIFICATION.md §3.150).
  In ordinary worlds the two match (among the bundled and local worlds, only Astergrave had them differ).
  It can be checked against the game's own `get_quest_difficulties(area, world)`
  (observation of 2026-10-06: there was one quest meeting this condition, yet it did not appear in the board's list and only `Search for a quest / Cancel` appeared.
  It has not been checked whether that was because that quest was in progress. That quest was also included in the count for deciding whether to show `Search for a quest`)
- The keys of `config` are the two `status` and `level_of_detail`.
  The only values observed for `status` are `'incomplete'` and `'completed'`
  (census of `206_`. In real data `{'incomplete': 18, 'completed': 9}`).
  Which one it becomes on abandonment has not been measured.
  A finished quest does not disappear from the save and remains in `world.quests`
- `QuestStructure` (the generation output) is `quest_title` / `client_name` / `request_summary` /
  `client_statement` / `area` / `events` / `enemies` / `boss`.
  The game adds `difficulty` / `neighboring_settlement_id` / `id` / `quest_type` /
  `config` / `quest_area_id` to this and stores it
- The `client_name` of the original quests is not tied to a real NPC (a name given at world generation).
  The same goes for quests made on the board. Its forms are mixed: "title, name" / "title name" / "titlename" / "name" / "title only",
  and the same names (Edward, Vargas, Elena and so on) appear many times as clients of quests at different bases (measured in 2 worlds on 2026-10-25. VERIFICATION.md §3.115)
- Do not add your own keys to the quest dictionary (it is stored in the save, and
  there is no guarantee that a `Quest` instance has that key after reloading). Keep records in a separate file under `state/`

#### Quests made on the board, and deleting them (measured 2026-10-10)

In land 7 (a town) of world F, I pressed `Search for a quest` three times, with a deletion test in between.
I wrapped `generate_random_quest` with an in-game script and compared before and after (`tools\drive\`).

- A quest is made as a quest of the land you are in. All three times, `neighboring_settlement_id` was the id of the current land (`'7'`). `generate_random_quest` takes no arguments
- For each quest, one dungeon land is also added (the one `quest_area_id` points to. `size` is None, `connections` is empty)
- The added quest and land go into the running lists (`app.world.quests` / `app.world.areas`) and not into the template (`world_dict`)
- The new id is added to the current land's `Area.quests` (the sequence of quest ids)
- Neither quest ids nor land ids are reused. After deleting quest 37 the next was 38, and after deleting quest 38 and land 47 the next was quest 39 and land 48

For each deletion test, I deleted, then saved (`save` in `setstate.py`), and checked by reloading from the title screen (once each).

| What was deleted | After reloading |
| --- | --- |
| `world.quests` and the sequence in the town's `Area.quests` | The quest came back (`incomplete`). It stayed gone from the sequence of `Area.quests` |
| The above plus `save_data_dict['quests']` | The quest stayed gone. The dungeon land remained |
| The above plus the dungeon land from `world.areas` and `save_data_dict['areas']` | Both the quest and the land stayed gone. No error appeared on reloading, the board or the next generation (no new traceback in `modloader.log`) |

- Before deleting, `save_data_dict['areas']['7']['quests']` did not contain the id of the newly made quest.
  Even so, the result of deleting from the running `Area.quests` remained after reloading
- I have not looked at how it is handled when 911 or another MOD points at the deleted quest in a value it saved

#### The contents of a town and its initial quests are made at the first visit (measured with `225_`)

What world generation makes is only the names, overviews and connections of the 9 towns (`level_of_detail=0`, with `nodes` and `quests` empty).
Facilities, NPCs, the 3 initial quests and the BGM are made when you first move to that town, by
`AreaMoveManager.method_1` → `save_area_json:write_area_data_to_world_dict(world_dict, area_id)`
in the order `create_settlement_detail` → `settlement_quest_generator` → `generate_quest_area` (`level_of_detail` becomes 1).
`Area.update` / `generate_nodes`, which run for all areas at load, do not make contents (0.0s).

The game decides the difficulty of the 3 initial quests first and writes `quest_1:難易度は26/70` (difficulty is 26/70) in the prompt:

```text
random.sample(range(lo, hi), k=3)          save_area_json.py:329
```

`lo` / `hi` are fixed by the town's slot (id). They do not depend on the player's level, the story stage or that town's story quests.
The ranges are adjacent in the order early 0, 1, 4 → middle 2, 5, 7 → late 3, 6, 8
(ids 2, 3 and 8 are the actual arguments of `sample`; the rest are observations of the initial quests of 5 worlds. VERIFICATION_LOG.md §2.84):

| id | 0 | 1 | 4 | 2 | 5 | 7 | 3 | 6 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| `range(lo, hi)` | (1, 6) | (3, 11) | (11, 19) | (19, 28) | (28, 37) | (37, 47) | (47, 57) | (57, 67) | (67, 77) |

Towns added later in the editor (id 9 and later) have no slot and draw from the whole range `range(1, 77)` (`[6, 34, 3]` for id 33, `[13, 30, 40]` for id 21).
`133_ui_area_difficulty` estimates the range of unvisited towns with this table.

The one quest made by `Search for a quest` is also drawn from the same slot (2026-10-31, `225_` version 9 at id 8 of world F. VERIFICATION.md §3.117):

```text
random.randint(lo, hi - 1)                 instantale.py:5957 (DisplayQuestChoice.generate_random_quest)
  → random_quest_generator(..., quest_difficulty)   :5960
  → Quest.__init__ / difficulty in the quest record        :5985
```

At id 8 it is `randint(67, 76)`. The drawn value is passed to the instruction for the LLM and to the record (the side that remains in the save).
The arguments in towns of id 9 and later have not been measured (probably the same whole range as the first visit).
The per-town range of `318_area_difficulty_growth` replaces the range at two places: this `randint` and the `sample` above.

#### Town detail generation does not check that the required facilities are present

In the return type `Area` of `create_settlement_detail`, `settlement_structure` is a list of wards (`Ward`. `type` is only `ward`), facilities (`Facility`) and plain locations (`NonFunctionalLocation`. `type` is only `location`).
A ward's `locations` is also a list of facilities and plain locations.
A facility's `type` is chosen from inn, guild, administrative_office, medical_facility, general_store, blacksmith, specialty_shop, training_facility, underworld_office, slave_market and colosseum.
In a world with free facilities enabled (`include_free_facility=True`), `free` and the facility's `concept` field are added.

The Japanese prompt's `【構造の生成要素】` section says the following.

- It says locations have the three broad kinds `[ward, facility, location]`. `facility` is a value that cannot be written in the type's `type`
- It says the "6 kinds" `[inn, guild, administrative_office, medical_facility, general_store]` must each exist exactly once. Five are listed

The type has neither a rule for required facilities nor an upper limit on the count, and the game builds the town without checking the reply.
Even a reply that writes only plain locations inside the wards becomes a town with no facilities as it is.
When there is no guild, the game only adds an ownerless guild and an exit at the entrance.

- With Claude (Haiku 5.5, no thinking, structured output), it often pours what it cannot write as `facility` into `location` and fills the wards with plain locations only. In the bulk generation of 10-29, 7 of 9 towns lacked all five kinds. Without structured output, it writes facilities inside the wards and then writes `type` as `facility`
- Replies with zero residents and zero adventurers also occur (2 of 9 towns on 10-29)
- With local LLMs (a tuned Gemma 4 26B A4B, Qwen3.5-9B) nothing was missing. The grammar does not force the five kinds; the models did not misread the request. In a large city there are runs that make too many facilities (9 of 43 facilities with the same name)
- With Haiku with thinking, and with Sonnet 5.5, the five kinds were present in one trial each
- The `residents` of the reply do not enter the world data. The town's `resident_npcs` stays empty, and the residents of the reply are not in the character list (`npcs`) either (on 2026-12-12, in the towns of newly made Japanese and English worlds, not one resident of the replies had entered). All `adventurers` enter the character list

The remedy is `153_fix_prompt_errors` (it rewrites the prompt and requests only the missing part again. VERIFICATION.md §3.155).

#### Quest generation can fail with the local LLM by writing the enemy list endlessly

The type for quest generation (`random_quest_generator`; return type `QuestStructure`) has no constraint on array length (`maxItems`) at all.
The prompt says "2 to 3 kinds of normal, 1 kind of miniboss", but the grammar does not enforce it.
If the local LLM starts adding normal after the miniboss, it does not stop, and at the 48th to 54th enemy it uses up the context length (`--ctx-size 16384`; the context runs out before the output limit `n_predict=16384`) and the JSON is cut off midway.
The game discards it and sends the same request again (115 to 127 seconds each time).

- About 15 of 35 times in the `216_` record of real play, and 8 of 12 times in a reproduction without the game
- It is not a timeout (`chat`'s `timeout` is None)
- A request of another shape (8,514 characters of type description; a different entrance of generation) went through in one try about 30 times out of 30
- Putting an upper limit on the count in a copy of the type stops it from happening (`139_fix_quest_generation_runaway`. VERIFICATION.md §3.81)

#### The progress loop (one quest measured from start to finish)

```text
DisplayQuestChoice
  → QuestChoiceManager(app, 'settlement_quest', '28')
  → quest_acceptance_choice   '受ける' = QuestStartManager(app, 'settlement_quest', '28')
  → QuestStartManager.start_quest()   → PhaseSpec('QuestPhaseManager', [])
       app.current_quest_data = <Quest object>
  → BattlePhaseManager / LootPhaseManager                       battle and its loot
  → QuestEventManager(app, event_name, enemies_info, event_turn) field event
  → QuestEncounterFinalBoss(app, [[boss_name]])                  encounter with the final boss
  → LootPhaseManager(app)  '漁る'     loot. Before completion
  → QuestEndManager(app)   '帰還する' ★ completion. Zero arguments
```

`Return` (`帰還する`) and `Scavenge` (`漁る`) do not appear after completion; they are the side that triggers `QuestEndManager`.
`Scavenge` came 14 minutes before `Return` (measured).

Return, rewards and talent are all finished inside `QuestEndManager.execute`,
and the party ends up at the area's entrance (`facility_type='entrance'`).
The area you return to is the quest's `neighboring_settlement_id`, not the area where you accepted it.
The game does not update the player's node (`current_node`) at this point.
If the two areas differ, the save's area and node disagree, and after reloading you are in the facility with the same id in the previous node (VERIFICATION.md §3.150).
The entrance's choices are only `MovePhaseManager` to the adjacent facilities,
with no `DisplayTalkChoice` or `DisplayAreaMoveChoice`.
Judging "have they returned to town" by those two cannot detect it until the player starts walking (this happened in `307_`).

What decides the branch each turn is `QuestPhaseManager.quest_referee_phase` →
`llm_manager:quest_referee_with_free_action`.
The `game_master_statement.turn_resolution` in the return value decides where to go next.

Shape of the return value (from the `203_` records and a live game; VERIFICATION.md §3.165):

```text
game_master_statement
  narration         the narration
  move_to           a spot in the quest's area
  turn_resolution   varies by type
      battle / encounter_final_boss   ... have enemies (a list of names)
      field_event / take_a_rest / retire_from_the_quest / return_after_completion
      / call_free_action / nothing_happens
party_member_statements   [{speaker, statement}]
```

- The final boss comes out through `encounter_final_boss` (the encounter; the on-screen choice is `挑む` in the Japanese display).
  There was also a turn where `battle` came back with the same final boss after the encounter
- What remains is held by the argument `quest_data` (a `Quest`; the same object as `app.current_quest_data`):
  `remaining_miniboss_list`, `remaining_boss_list`, `remaining_event_list` (each a list of names) and `remaining_normal_battle_count` (an integer).
  The prompt lines such as "remaining miniboss battles" are written from these
- A miniboss leaves `remaining_miniboss_list` when its battle starts (the list was already empty when read before winning)
- The prompt says to try, as far as possible, to make battles with remaining ordinary enemies and minibosses happen before the player reaches the last boss, but the type does not enforce it.
  `encounter_final_boss` is in the union even on a turn where a miniboss remains, and goes through if returned (`412_` replaces it)
- If you return a copy (`model_copy(update=…)`) whose `turn_resolution` is replaced with a battle built with the `battle` type in the union, the game starts it as a battle as is
- The final boss of a quest is `Quest.boss`, a single dict `{"type": "boss", "data": {"name": …, "description": …, …}}`.
  The name is inside `data` (it is not a dict keyed by names).
  `Quest.enemies` is a list of the same shape. `Quest.area` is a dict at run time too
- When the referee returns the same final boss twice, the battle has two enemies keyed `<name>1` and `<name>2`.
  The list is complete when `start_battle` returns, and the enemy pictures are drawn after that (seen in the running game; `414_` makes them one in between)
- The order of a quest area's locations is `Quest.area.locations` (a list of names).
  The prompt has the current location ("Current location: '<name>'"), but not the order, and no rule to follow it.
  `move_to` is a name from the list or None, and both skips and returns come back (counts in VERIFICATION.md §3.168; `414_` corrects it to the next one in order)
- The entrance is a facility outside the list, named `<area name> - 入口` (`<area name> - Entrance` in the English display)
- On a turn where `move_to` is the same name as the current location, no move happens.
  When `move_to` and `encounter_final_boss` come back on the same turn, the party moves and then the encounter screen appears
- For a choice during a quest, the text pressed becomes the referee's `player_action` as is.
  That text stays in the input history (`quest_log`) and enters the prompt from the next turn on, so the referee sometimes offers choices in the same wording itself (seen with a heavily quantized local model)
- Five prompts make the model write the choices shown during a quest (`QuestPhaseManager`).
  `quest_starter` at the start of a quest ("Also, provide 1–2 possible actions the player could take in response, each written in 5 words"),
  the referee (`take_a_rest`, "Present 1–2 options for what the player can choose when resuming the quest", and the `next_choices` of a turn where nothing happens),
  `quest_battle_log_summarizer` after a battle ("Set 1–2 options, each only a few words long, for actions the player could take from here to continue the quest"),
  and, at the end of an event, `field_event_evaluator` ("generate 1–2 next options, each only a few words long (such as 'move on')") and
  `quest_referee_event_resolve` ("All options must indicate some movement or action already defined in the quest structure").
  The Japanese prompts after a battle and of `field_event_evaluator` give `先へ進む` (move on) as the example. In English only `field_event_evaluator` gives `'move on'`.
  `414_` replaces these five instructions while a next location remains in the order (VERIFICATION.md §3.168)

#### The referee's model is rebuilt every turn, and one whose candidates ran out is not made

From the record of `203_`, the progression within the same one quest (`Battle.enemies` goes `Literal[7]` → `[6]` → `[1]`,
and `FieldEvent` goes `Literal[2]` → `[1]` → the model itself disappears).

- The contents of the `Literal` are the "remainder" (defeated enemies and used events disappear). It is not the whole `enemies` of the quest dictionary
- A model whose candidates reach 0 is not put into the union by the game (demonstrated with `FieldEvent`).
  There is a branch that avoids an empty `Literal[]`.
  However, 0 candidates was observed only for `FieldEvent`
- `ReturnAfterCompletion` is made every turn from turn 1.
  Whether it is among the candidates of `turn_resolution` is another matter: it was not there on turns where the final boss remains (all 3 turns read in the running game on 2026-12-22, and all 37 turns in the log that lists the candidates. They were TakeARest, NothingHappens, CallFreeAction, Battle, FieldEvent, EncounterFinalBoss and RetireFromTheQuest).
  None of the 1109 recorded referee answers is a `return_after_completion` either.
  The candidates after the final boss is beaten have not been looked at.
  "You cannot return unless you clear it" is also written in the prompt (plain text in the referee's system message)

The idea of making quests other than subjugation work just by replacing the prompt (VERIFICATION.md §2.18) assumes that the return is among the candidates.
Check that it is there on the turn in question before relying on it.

#### Success or failure of a field event (`credibility` and `<確率N%>`)

```text
QuestEventManager(app, event_name, enemies_info, event_turn)
  → quest_referee_event_evaluate_new(...)  = field_event_evaluator
        result_type: certain_success / certain_failure / roll_required
        if roll_required: narration, credibility(1-10), reference_attribute (one of 6 ability scores)
  → the game converts it to a probability and appends `<確率N%: 成功>` to the end of quest_event_log
  → quest_referee_event_resolve(..., outcome, ...)  outcome and effects
```

What `resolve` receives is only the success or failure result; the probability and the ability score are not passed.
The dice are rolled inside `QuestEventManager` (compiled, so it cannot be read).

Measured (8 characters, 121 rolls):

- There was never a roll where the probability exceeded `credibility × 10 + 20` (0 times above).
  Half of them (58) were exactly this value, and the rest carry only a negative difference of -2 to -40 = this formula is an upper limit
- Actual success or failure comes out at the declared probability (the roll itself is honest). The overall success rate is 59.5%
- `reference_attribute` is chosen from the 6 ability scores every time, yet there was no case where a high score in that ability raised the probability
- `roll_required` 121 / `certain_success` 10 / `certain_failure` 1,
  = 92% of the inputs go to the dice (what "mechanical" actually means)
- `credibility` is concentrated at 4 to 6 (86 of 121), and 10 has never appeared
  (the prompt insists "do not go easy")
- No ability score is written in the prompt of `field_event_evaluator`.
  The LLM chooses `reference_attribute` without knowing the ability scores

What the negative difference is tied to has not been identified.
The kind of reference ability, per-character fixed values, HP or stamina, and quest difficulty
all have counterexamples in real data; it correlates loosely with level but does not form a formula.
The value at the moment of the roll remains neither in the save nor in the LLM record, so the only way is to be present in the real game
(`215_probe_event_roll`. VERIFICATION.md §3.17).

Free input outside a quest is a separate system, where the LLM itself gives the probability (§2.26).

### 2.10 Battle and flags

There are three battle-end managers, and their behavior differs by path.

| Manager | Entrance | When `end_phase` completes |
| --- | --- | --- |
| `BattleEndManager` | Normal battles, and a retreat from the colosseum | `in_battle` is 0 (the game itself clears it). `in_colosseum_battle` stays 1 |
| `BattleEndInFreeAction` | A battle entered from free input or conversation | `in_battle` is 1 (forgot to clear it. Resolved in main_024) |
| `BattleEndInColosseum` | When you win in the colosseum | Both 0 (the game itself clears them) |

`in_battle` goes into the save and is used for a branch on load
(`instantale.py:1458` is the battle BGM and `:1460` is the area BGM).
If it is saved while still set, the next load starts with the battle BGM.
MODs also use it in the condition "do not show during battle", so if the flag remains, events no longer appear.
Whether it is a leftover flag can be told by whether `app.current_enemy_dict` is empty.

`in_boss_battle` had returned to 0 in the battle after a boss battle (the colosseum) (observed once; log of `322_`).
`in_colosseum_battle` returns to 0 together with `in_battle` in the cleanup of `BattleEndInColosseum.execute`
(a match in the colosseum of `331_`. 2 seconds apart in the log of `322_`).
However, it returns only on a win, and on a retreat it stays set (real game with `233_probe_colosseum`.
A retreat goes through `BattleEndManager(end_type='escaped')`, where nobody clears it).
It was the same in the version of 2026-10-06 (real game with `239_`. On a retreat only `in_battle` came down, and `107_` cleared `in_colosseum_battle`. VERIFICATION_LOG.md §2.89).
The values of `end_type` of `BattleEndManager(app, end_type)` that have been observed are
`'won'` (when you won a normal battle or a boss battle) and `'escaped'` (when you ran away), two in all.
Both are called from `BattlePhaseManager.check_battle_end`.

If it remains, it affects the next battle. At the end of that battle the game chooses `BattleEndInColosseum`,
and since you are not standing in the colosseum, the facility's `config` has no `current_phase`,
and the worker thread dies with `KeyError: 'current_phase'` (`instantale.py:8070`)
(the screen stays stuck on the waiting display). The measured sequence is
"retreat in the colosseum → `in_colosseum_battle=1` at `battle_start` of a quest battle → exception at the end of that battle".
`107_fix_battle_flag_stuck` also clears this flag (version 2).

#### When you flee and when you fall (the protagonist's list and how it ends)

In the real game with `233_probe_colosseum` version 3, the app was compared before and after `check_battle_end` and `BattleEndManager.execute`
(the colosseum of `331_`. The game's own escape, and a run in which `334_colosseum_custom` closed out a loss as an escape).

| Stage | When you flee | When you fall |
|---|---|---|
| The protagonist leaves the list | `remove_party_member('player')` in `resolve_battle_effect` (`instantale.py:7329`). The removed protagonist is set aside in `app.escaped_member_in_battle` | `remove_party_member('player')` in `check_character_death` (`instantale.py:7361`). Not set aside anywhere |
| Inside `check_battle_end` | Empties the enemy list (`current_enemy_dict` 1 → 0) and reserves one effect that makes the enemies vanish (`fade_effect_cue` 0 → 1). Creates `BattleEndManager(app, 'escaped')` (`instantale.py:7817`) and returns `True` | Creates `GameOverManager` |
| After the judgment | `BattlePhaseManager.battle` runs the ending. Within it the protagonist is returned from the set-aside place to the list (`app.party` 0 → 1, set-aside 1 → 0). The flag `in_battle` comes down (`in_colosseum_battle` remains as in the table above) | Game over |

- When returning from the set-aside place, the protagonist is appended to the end of the list. In a run where only the protagonist went into the set-aside place it becomes `['95', '104', 'player']`, and the screen's companion panel is also in that order (after reloading it goes back to the front. `ui.player_to_front`. VERIFICATION.md §3.126).
- `app.party` is a dictionary whose keys are `'player'` and the companions' ids (such as `['player', '78']` in the real game's log).
  `app.escaped_member_in_battle` is also a dictionary whose values are `Character` (`{'player': 'Character'}` measured).
  In the save's `game_variables`, `escaped_member_in_battle` is an array and `party` is an array of ids.
- When `check_battle_end` returns `True`, `battle` leaves the battle loop.
  When it returns `None`, it does not leave and goes on to process the enemy's next move (ongoing effects and so on).
  Looking up an enemy that has vanished from the list kills the worker thread with `KeyError` (`resolve_opponents`, `instantale.py:7266`).
- If the battle panel is folded up (size 0) while the enemy list remains, the enemy panel update that runs afterwards
  crashes the whole game with `ZeroDivisionError` (`update_enemy_display` at `scripts/hud/new_hud.py:2307`. The divisor is the height of `top_info_layout_battle`).
  The game's own escape empties the enemies first inside the judgment, so this update finishes before the panel is folded.
- Even if you open the bag during the dot advance in battle, the battle panel is folded (`[384, 456.3]` → `[0, 0]`. The same with `333_` disabled).
  The enemy panel update (it runs from `update_enemy_info` through the swapping of `enemy_info`) runs about 1 second after a move, so if they overlap it crashes with the division by 0 above.
  If the update stops on the division, the next move, which looks up by the enemy's name, stops with the `KeyError` of `resolve_opponents` (observed once in a run where I called the update and made it fail midway).
  The fix is `152_fix_small_bugs` ([VERIFICATION §3.123](../verification/3.123.md)).
- A companion who has fallen is likewise only removed from the list by `check_character_death` and is not set aside.
  A companion on the list moves together with the protagonist, so originally has no place of their own (`location` area / node / facility)
  (even in the record before the battle, the places of the companions on the list were all None).
  They are removed from the list in that state, so after the battle they stand nowhere in the world and do not appear in conversation or summoning
  (in the save the HP stays negative, the places are all None, and they are not on the list either. `state` stays empty).
  No death flag is set; their being gone is a consequence of being off the list and having no place.
- If you trigger only the ending without returning the fallen protagonist, you go back to the place screen with the protagonist not on the list.
  The right panel of the screen becomes empty, and the HUD showed defense 0 and negative experience.
  The enemies also remain on the list, so `modfacility` sees "the game is busy" and does not add an exit to the 331 building.

- On an escape move, the referee may attach damage to the enemy together with the escape (real game; `instant_damage` of `extreme`).
  If that one blow defeats the enemy, the judgment sees annihilation before the escape and returns `'won'`, going to the winning ending (`BattleEndInColosseum`).
  The winning ending does not return the protagonist from the set-aside place to the list, so the fled protagonist vanishes from the screen while not on the list, and is written into the save in that state
  (list `['88']`, set-aside `['player']`). `107_fix_battle_flag_stuck` version 4 puts them back at the end of the battle and right after a load.
- `Escape` (`逃げる`) is an action on the protagonist's turn, and companions keep acting in the same round after it.
  If the companions finish off the enemies, even a battle where you pressed Escape ends with `'won'`
  (2026-10-06. 3 pursuers of `316_`, 2 companions. It took about 40 seconds from the press to the end, and the 2 companions defeated the 3).
  To check the result of fleeing, remove the companions from the list before pressing (in the colosseum, fleeing after removing them ended with `'escaped'`).
  Even after fleeing, the protagonist's turn buttons remain lined up (2026-10-21).
  `147_fix_party_flee` moves the companions to the set-aside place right after the move in which the protagonist went there, empties the list, and ends it with the game's own escape.
  The moved companions were also returned to the list all together by the escape ending (once in the real game. VERIFICATION.md §3.110)

If a MOD ends a loss as an escape, it puts this state in order before triggering the ending from outside the judgment
(empty the enemy list, put the removed protagonist into the set-aside place, and leave the return to the game. `prepare_escape` of `334_`).

#### Saving in the middle of a battle

You can also save in the middle of a battle. The save's `game_variables` contains
`in_battle` (a string for the kind of battle such as `"normal"`), `in_colosseum_battle`,
`current_enemy_data` (the enemies) and `buttons` (`Attack` (`攻撃`) and so on).
After loading, I saw two outcomes in the real game: runs where the battle buttons come back and runs where the place buttons (move and so on) appear.
In both, the save's enemies return to `current_enemy_dict`.
So whether the flag is a leftover cannot be told by the presence of enemies. Right after a load, tell by the classes of the buttons lined up
(`BattlePhaseManager` / `SkillChoicePhaseManager` / `UtteranceChoiceInBattleManager` / `CancelBattleActionManager`).

| After load | If the flag is cleared | If the flag is kept |
|---|---|---|
| Battle buttons | The battle panel stays folded with only the buttons left, and after attacking it crashed with the `ZeroDivisionError` above | The battle continues |
| Place buttons | As usual (the leftover enemies are also emptied) | A quest started with the flag and enemies kept, and the colosseum opponent and the quest's enemies got mixed in one battle |

`107_fix_battle_flag_stuck` version 3 uses this distinction and keeps the flag only when it has returned to a battle screen.

#### Breakdown of one move (`BattlePhaseManager`)

```text
battle(command, choice_text)
handle_battle_situation(character_key, character_side, battle_action)   one move
  calculate_battle_effect / resolve_battle_effect / process_battle_text
reduce_status_turns_and_log / check_character_death / check_team_annihilation
check_battle_end / enemy_delete_animation / convert_llm_output_to_instruction_dict
```

`enemy_turn_separate`, which runs the enemy's turn, is not in this list.
On the stack it appears without a class name in the frame below `BattlePhaseManager.battle` (`instantale.py:7720`, VERIFICATION_LOG.md §2.40),
and `__main__:BattlePhaseManager.enemy_turn_separate` becomes `UNRESOLVED` (attribute not found).
It is read as a function defined inside `battle`, and cannot be wrapped with `ctx.wrap`.

Measured (log of `308_`):

- One move = one `handle_battle_situation` (both allied moves and enemy moves pass through here)
- `character_side` is a Japanese string (`'味方陣営'` (the allied side) / `'敵側'` (the enemy side)). It is not an enumeration value
- For an enemy, `character_key` is numbered like `'<enemy name>1'`.
  The `Character.name` side is not numbered, so the key and the display name are different things
- Some moves hit several enemies (skills)
- A defeated enemy leaves `current_enemy_dict` within the one move.
  A MOD that compares enemy states before and after one move misses it unless it picks up these departed enemies separately
  (this was why `308_` missed the finishing blow)

The signature of `resolve_battle_effect` is `(self, character_key, character_side, battle_action, effect_to_enemies, *args)` (recon).
The first argument is `character_key`, not the `battle_action` dict.
`236_probe_enemy_stats` version 5 writes the argument types and main attributes in one `kind: resolve_args` line, once per process.

> The nesting order (`calculate` → `resolve` → `process`) was only read from the signatures and has not been measured.
> `308_` is made in a form that does not depend on this order (measuring the HP difference outside one move).

The damage calculation itself is on the `scripts.functions` side
(`get_base_damage_value` / `get_instant_damage`), but
the arguments are only numbers, and you cannot tell whom the value hit.
If you only want the numbers, comparing HP before and after is more reliable.

| Who | Where the HP is |
| --- | --- |
| Enemy | `app.current_enemy_dict` (key → that enemy. Whether the battle entity exists is also checked here) |
| Player | `app.player` |
| Companion | `world.characters` from the id in the roster (§2.8) |

On the `Character` side, `current_hp` / `max_hp` / `physical_integrity` / `max_physical_integrity` (measured).
`max_hp` is decided by Con (§2.10.4).

#### 2.10.1 Vocabulary of the battle referee LLM (from real records in output_data)

What decides the contents of one move is the referees in `scripts.llm.llm_manager_battle`.
Input and output remain in `output_data/<world>/<PC>/<function name>/N.json` (§1.4), so
both the prompt and the schema can be read after playing (confirmed in real records).

```text
referee_player_attack_new_new(combat_log, actor, party, current_enemy_dict)   normal attack
referee_player_skill_new_new(..., skill, ...)                                 skill
referee_player_any_input_new_new(..., command, ...)                           free input
referee_player_any_input_new_new_with_skill(..., command, skill, ...)         free input plus skill
referee_enemy_new / referee_npc / referee_npc_rewrite                         moves of enemies and companions
```

Even a free-input move has its own dedicated referee = the entrance for roleplay during battle exists in the game without MODs.

The vocabulary of the schema (real record of `referee_player_attack_new_new`) has things other than hitting from the start:

| Type | Contents |
| --- | --- |
| `SkillEffect` | `effect_id` / `targets` (a Literal of names) / `modifications` |
| `PowerModification` | `power_increase` or `power_decrease` × `small` / `medium` / `large` |
| `InstantDamage` / `InstantHeal` | `target` / `power` = `weak` / `normal` / `strong` / `very_strong` / `extreme` |
| `TextStatusEffect` | A named status condition. `duration` 3 to 5, `intensity` 1 to 5, `effects_per_turn` (damage / heal every turn) |
| `RemoveTextStatusEffect` | Removal pointing at a name |
| `AttributeEffect` | `enhancement` / `reduction` × 6 ability scores (str/dex/con/wis/int/cha) × 5 levels of power |

The root of the return is `narration` / `skill_effects` / `additional_effects` / `vfx` (a Literal of 8 kinds. How the effect is chosen is in §2.10.5).

The target Literal also includes the name of the side taking the turn (for the protagonist's normal attack: the protagonist, companions and enemies, everyone).
Only the referee chooses the target, and the move hits the names written in `skill_effects[].targets`.
Enemies are listed by the key of `current_enemy_dict` (when the same names line up, they are numbered like `<name>2`. The `名前` (name) in the prompt's enemy section is not numbered).
There were 389 moves where the referee targeted an enemy whose key and `名前` differ; in 386 the key was used, and in 3 the word was neither.
There are returns where the narration slashes an enemy but the target is only a companion or oneself (values counted from all records in `output_data`):

| Move | Records | No enemy at all among the targets |
| --- | --- | --- |
| Protagonist's normal attack (`referee_player_attack_new_new`) | 1250 | 12 (8 companions, 4 self) |
| Companion's normal attack (an allied-side move of `referee_npc`) | 184 | 8 |
| Enemy's normal attack (an enemy-side move of `referee_npc`) | 937 | 29 (targeted the enemy side) |

For the 20 moves on the allied side, the narration was in every case an attack on an enemy.
For one of them, I even checked against the log of `308_` that the companion's HP decreased (the `ally <name> hp` line).
Among the 29 enemy-side moves are returns whose narration says "an ally slashed an enemy" (a description that mistook who has the turn).
There was no move that targeted both an enemy and a companion.
In the moves where the protagonist's normal attack had the `instant_damage` of `additional_effects` hit the side taking the turn (7 cases), the narration spoke of a counterattack or a weapon's recoil.

A skill has `target_type` for each effect (`single_enemy` / `all_enemies` / `self` / `all_allies`).
For the protagonist's skill referee it is listed in the skill detail section, and for the companion's referee in the section of all skills they have.
Values from checking the direction of the effect against the target's side:

| Move | Records | Effects that missed |
| --- | --- | --- |
| Protagonist's skill (`referee_player_skill_new_new`) | 106 | 1 (the damage of `all_enemies` hit only one companion) |
| Companion's skill (other than a normal attack) | 498 | 2 (a `self` buff hit one enemy, and an `all_allies` buff was put on 2 allies and 1 enemy) |

There are about 560 effects aimed at enemies, and 1 of them missed onto an ally.
What fixes it is `319_` (only moves on the allied side).
The referee produces status conditions even without being told to
(in the record of a normal attack, a real case where the enemy's counterattack put a `TextStatusEffect` (a restraint condition, duration 3,
weak damage every turn) on the player).

The system prompt sets "a role that manages the damage calculation of TRPG battle from a neutral standpoint.
Even the same technique gives different results depending on the situation on the field", and
the player information (HP, profile, traits, weapon, armor), the enemy information and the battle log go on the user side.

The conversion from vocabulary to numbers is in §2.10.2.

#### 2.10.2 Conversion from vocabulary to numbers (measured with `222_`. 1 quest, 6 battles)

The raw log and number tables are in VERIFICATION_LOG.md §2.68. The flow of numbers in one move has three stages:

```text
convert_llm_output_to_instruction_dict     flattens the referee's return
calculate_battle_effect(battle_action)     makes the base score (instantale.py:7057)
resolve_battle_effect                      subtracts defense and applies to HP
  resolve_allies    (instantale.py:7126)   ally hit: get_instant_damage(base score, 500)
  resolve_opponents (instantale.py:7262-4) enemy hit: get_instant_damage(base score, get_npc_defense())
```

The converted `battle_action` is flatter than the referee's schema, and its keys are
`actor` / `narration` / `vfx` / `instant_damage` / `instant_heal` /
`text_status` / `escape_from_battle` / `other_action`.
One `instant_damage` entry is `{target, category(physical|magical), power, multiplier}`
(`multiplier` was observed as 0.67 / 1 / 1.5. The referee's `modifications` are gathered here).
The `intensity` and `effects_per_turn` of `TextStatusEffect` did not appear after conversion.

##### Attack (`calculate_battle_effect`)

- Base value = 2 × geometric mean (character_attack, weapon_attack).
  `get_base_damage_value` calls `statistics.geometric_mean`
  (passing 0 gives StatisticsError. Measured: 390 and 500 → 883.176 = 2×√(390×500) matches)
- For the player (all ability scores 30, weapon 500) the actual arguments are (390, 500) every move and do not change.
  390 is `Character.attack_power` (Str × level coefficient. §2.10.4)
- Only the player's moves pass through `get_base_damage_value`.
  Neither enemies nor accompanying companions pass through it (VERIFICATION_LOG.md §2.68 / §2.69. All companion moves are `base=-`).
  This is by design. There is an official answer that NPCs do not refer to weapons
  (a reply to a past inquiry. It is kept here because it matches the measurements.
  This is the only non-measured source in this document).
  An NPC's base score is 2 × `attack_power` (`magic_power` for magic) × the intensity coefficient (§2.10.4)
- The intensity coefficient is decided by power alone, and `multiplier` does not enter the base score of this processing (§2.10.4).
  Even for the same pairing it scatters by about ±5% (there is randomness on the base-score side)

##### Defense (`get_instant_damage(attack, defense)`)

The form is subtraction:

| | defense ≤ attack/2 | Deeper defense than that |
| --- | --- | --- |
| Damage | attack − defense (matches exactly) | Falls to 1 along a gentle curve. At attack=defense, ≈0.29×attack |

- An enemy's defense is `get_npc_defense()` (average of the 6 ability scores × level coefficient. §2.10.4)
- What is passed as the player's defense is the armor's `Defense` (`防御力`) (500 for a 500 armor, 123 for a 123 armor.
  The value of `get_npc_defense()` is not used)

##### What the coarseness really is (measured in this band)

For a level-60 player with test equipment, base score 816 to 1105 − enemy defense ~100 = damage 701 to 1002,
and enemy HP is 428 to 788, so it is a one-hit kill every time.
Conversely, an enemy's weak is base score 163 − armor 500 = damage 1 (minions do no harm),
and only a boss's extreme gets through, with base score 850 to 1027 − 500 = 389 to 527.
In other words, the coarseness comes from subtraction-based defense and the mismatch of the bands of base score, defense and HP.
The LLM's choice of power has meaning only at the extreme end.

##### What does not take effect (measured)

- `text_status` is only text. A restraint condition (duration 3) was written
  into the `Character.status` dictionary as `{status_name, description, duration}`,
  but the base score on the own side right after did not move and there was no damage every turn (1 observation)
- A defensive stance in free input is not reflected in the numbers. The narration becomes a description of defending but
  the effect lists are all empty (1 observation). What reduced the hits was only the armor's 500
- Enemies have debuff skills (dex down, wis down), but
  in a battle without MODs they fall on the first move so there is no time to use them.
  In an environment where battles became several moves (`319_`), the referee
  actually produced an `AttributeEffect` (Con down. VERIFICATION_LOG.md §2.71).
  That it is discarded in a game without MODs does not change

#### 2.10.3 What the referee actually produces (tally of 2869 records)

I counted all the referee records accumulated in `output_data` (for the procedure of the tally, see
VERIFICATION_LOG.md §2.85).
§2.10.1 is "what it can produce" (the schema), and this is "what it produced" (the distribution).

The return has no field for reasons.
The only thing corresponding to a reason is the text of `narration`, and what remains as numbers is the judgment itself.

##### Intensity (power of `instant_damage`) 878 entries

| Source | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| Overall | 12.2% | 37.8% | 30.2% | 16.5% | 3.3% |
| Normal attack | 6.9% | 60.6% | 21.2% | 9.4% | 1.9% |
| Free input | 3.6% | 22.4% | 47.7% | 21.5% | 4.8% |
| Skill | 28.6% | 54.3% | 2.9% | 14.3% | 0% |
| Enemies and companions | 39.7% | 12.3% | 19.9% | 24.0% | 4.1% |

Free input comes out higher than a normal attack (strong or above is 74% versus 32%).
The skill's lowness can be read as not stacking on the skill's own effect.
By the number of damage entries: 0 entries in 2006 moves, 1 entry in 848 moves, and 2 entries in 15 moves.

##### Modifications (`PowerModification`) 690 entries

They are attached to 23.7% of all moves.

| Modification | Count | Average intensity of that move |
| --- | --- | --- |
| power_increase large | 82 | 2.38 |
| power_increase medium | 356 | 1.45 |
| power_increase small | 143 | 1.00 |
| power_decrease medium | 41 | 0.60 |
| power_decrease small | 41 | 0.31 |
| No modification | | 1.75 |

Average intensity is weak=0 to extreme=4.
Moves with increase small and medium are lower than those with no modification, so
intensity and modification are not independent.
It makes middle values with "lower intensity + an increase modification",
and the only real upward swing is large.

Modifications that are not in the schema also appear (`hit_location_specification` 14 entries,
`duration_change` 12 entries).

##### Additional effects

| Kind | Count | Contents |
| --- | --- | --- |
| `TextStatusEffect` | 205 | Poison 12, mud restraint 11, terror 8, broken stance 7, pinned down 7, and so on. `intensity` is skewed with 130 at 1, and `duration` is almost always 3 |
| `AttributeEffect` | 40 | reduction dex is the most with 15 entries. Next is the increase and decrease of str |
| `InstantHeal` | 14 | |
| `escape_from_battle` | 0 | Never produced by the referee |

##### What moves the intensity

Words in `narration` and the average intensity of that move:

| Word | Average intensity | n |
| --- | --- | --- |
| `崩れ` (collapse) | 2.06 | 34 |
| `致命` (fatal) | 2.00 | 29 |
| `粉砕` (shatter) | 1.86 | 22 |
| `急所` (vital point) | 1.85 | 26 |
| `貫` (pierce) | 1.78 | 95 |
| `隙` (opening) | 1.65 | 106 |
| `渾身` (all-out) | 1.16 | 43 |
| All | 1.61 | 878 |

Vital point, collapse and fatal are above, and opening is about average.
Only all-out is conversely low.
The referee decides intensity by the result (what happened to the opponent) rather than the attacker's enthusiasm,
and uses all-out in contexts that tend to be a miss.

On the situation side, the lower the HP, the higher the intensity
(2.11 with n=9 at 25% remaining or less, 1.79 with n=28 at half or less, 1.69 with n=581 above that,
and 1.47 with n=128 above the maximum).
It goes down as the battle log grows
(1.66 with n=592 right after the start, 1.53 with n=246 in the early stage, 1.31 with n=35 in the middle stage).
Both have few samples at the ends, so the shape of the slope cannot be stated.

#### 2.10.4 Where battle values come from (measured with `236_probe_enemy_stats`)

Enemies, companions and the player hold HP, attack and defense by the same formula.
All are "ability score × level coefficient", and the level affects only the coefficient.

```text
m = (level + 5) ÷ 5                      level coefficient (5.2 at Lv21, 10.4 at Lv47, 13 at Lv60)

max_hp            = Con × 4 × m
attack_power      = Str × m
magic_power       = Int × m
get_npc_defense() = average of 6 ability scores × m     = get_attribute_average() × m
```

- 15 enemies, 2 companions and 1 player (Lv21 to 74) all matched this formula within rounding (HP within ±2)
- There is also an item `Character.defense`, but it was 0 for everyone observed. What is used for defense is `get_npc_defense()`
- Ability scores do not rise with level-ups.
  The player's ability scores are decided at character creation, and the only thing that raises them is training at the training hall
  (in real saves, Lv1 has Str 16 to 17, Con 15 to 16, average 12.5 to 13.2)

##### Enemy ability scores (tier and type)

Enemy ability scores are made by distributing a base point per tier according to a type.

```text
get_enemy_attributes_base_point(tier, difficulty)  -> base point
get_character_attributes(base point, type)         -> 6 ability scores
```

| Tier | Base point (difficulty 20) | Base point (difficulty 46) |
| --- | --- | --- |
| `normal` (minion) | 11.37 | 12.34 |
| `miniboss` (mid-boss) | 13.37 | 14.50 |
| `boss` (boss) | 16.52 | 17.92 |

- An enemy's level is difficulty + 1 (same as the table in §2.20)
- The base point barely grows with difficulty. Enemies get stronger mainly on the side of the level coefficient m
- The observed types are `balanced` (minion), `tank` / `striker` (mid-boss) and `striker` / `juggernaut` (boss).
  The type changes how ability scores are distributed (`tank` has outstanding Con, and `juggernaut` has both high Str and high Con)
- Even among enemies of the same level, HP, attack and defense scatter separately because of the differences in ability scores by tier and type
  (in an existing Lv77 record, the base score had a 2.3x spread, HP 1.9x and defense 1.6x)
- NPC generation too: `get_npc_attributes(value)` gives the base point and `get_character_attributes(base point, type)` distributes it
  (1 observation. Type `scout`)

##### Base score (`calculate_battle_effect`)

```text
NPC (enemy, companion) physical    2 × attack_power × k
NPC (enemy, companion) magical     2 × magic_power × k
Player physical                    2 × √(attack_power × weapon attack) × k   (get_base_damage_value)
Player magical                     2 × √(magic_power × weapon attack) × k
```

| Intensity (power) | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| Coefficient k | 1.0 | 1.2 | 1.5 | about 1.95 | about 2.45 |

- Values obtained by having the game calculate 5 people (3 enemies, 2 companions) × 5 intensity levels × physical and magical, 3 times each (see "How it was measured" below).
  The NPC coefficients matched in the same sequence for all 5 people
- The player's √ form is the game's own `get_base_damage_value` (`statistics.geometric_mean` in `scripts\functions.py`. §2.10.2).
  What a MOD changes is only the weapon value passed in, and with `333_equipment_slots` installed it is replaced by the sum of both hands (if there is no weapon in either hand, the original value stays).
  The measurement of version 3 was with 333 installed, and the weapon back-calculated from the player's base score was 892, while the value passed in that battle was 900 (no replacement).
  The same weapon value is passed for magic moves too
- Companions use the same formula as enemies and do not use weapons (matches the official answer in §2.10.2)
- Physical versus magical only changes which ability is used (`attack_power` or `magic_power`)
- The `multiplier` (2, 0.67 and so on) gathered from the referee's `modifications` does not enter the base score of this processing.
  The base scores for weak with multipliers 2 and 0.67 were the same as with multiplier 1.
  It is not applied in the following `resolve_battle_effect` either. The base score this processing returned becomes the first argument of `get_instant_damage`
  (in the record of `236_`, it matched in all 38 actual moves where the return had a base score).
  In other words, in the game without MODs `multiplier` has no effect on damage
- When there are two `instant_damage` entries on the same opponent, the return's `{opponent: base score}` is overwritten by the base score of the later one.
  The pairing of weak×2 and extreme gave the base score of the single extreme (2592 to 3127 against a basic value of 1185).
  The earlier one does not affect damage
- The fluctuation is 9.8% of the mean (median) over the 3 runs for one pairing, and 19% at most. A random number of around ±5%
- The return value is a sequence of 8 slots, and the damage goes into the first slot as `{opponent's name: base score}`.
  The remaining slots seem to correspond to other keys such as `instant_heal` (only damage moves have been observed)
- This processing moves neither HP, status conditions nor `battle_action` (confirmed in 18 actual moves).
  What hits HP is only the following `resolve_battle_effect`

##### Skill use counts

A skill goes into `Character.skills` as `{name: {..., "current_uses": remaining, "max_uses": limit}}`
(Escape is `-1 / -1`, with no limit). The game decrements the remaining count with each use.
What was learned from the battle-start record of `236_` (2 days, 25 times):

- NPCs (companions and enemies) do not stop even when they run out. A skill with a negative remainder is also listed
  in the referee's (`referee_npc`) list like `uses_left: -23`, and the referee keeps choosing it.
  A companion's self-buff went down to −23 against a limit of 5, and a boss's all-target debuff down to −2 against 2
- The game does not restore a companion's remainder. It kept decreasing across the end of a quest and across two rests at an inn
- The player's remainder is restored. A count that had been 3/4 went back to 4/4 between the end of the quest and the rest at the inn
  (which of the two restored it was not separated out)
- The remainder of the normal attack (`16 / 16`) never decreased for either companions or enemies
- A skill's buffs and debuffs (`type: buff` / `debuff`) are not reflected in the numbers.
  The only keys appearing in the converted `battle_action` are `instant_damage` / `instant_heal` / `text_status` / `escape_from_battle` / `other_action`,
  and in the 990 moves of the `222_` record there was never an item that carried a buff or debuff (same as the referee's additional effect `AttributeEffect`. §2.10.2).
  The only items that moved in the before-and-after differences of those same 990 moves were `current_hp` / entering and leaving the field / `status` / `equipments`, and `ability_scores` never moved.
  Even so, of the 344 records of the NPC referee, 84 buffs and 53 debuffs (40%) chose such skills

`137_fix_npc_skill_uses` hides used-up skills and buffs and debuffs still in effect from the referee, and restores companions' counts by resting.
Making a skill's buffs and debuffs work as status conditions is done by `319_battle_tactics`.

##### How it was measured

When the setting "Trial strike of the base score" of `236_probe_enemy_stats` is ON, at the start of a battle
it makes an action holding just one `instant_damage` for everyone, passes it to the game's `calculate_battle_effect`, and records the base score.
`BattlePhaseManager` could be called with an empty instance holding only `app`.
Comparing everyone's HP and status conditions before and after the call, nothing changed (`dry_abort` did not appear).

The base score includes about ±5% of random numbers, so the trial strike draws the game's random numbers (which random source it is has not been measured).
In versions after version 3, before the call it saves the state of the global `random`, numpy.random (if loaded), and the `random.Random` that `__main__` and
`scripts.functions` hold, and restores it afterwards.
The same opponent (side, name, level) is tried only once per process,
and the two multipliers found not to enter the base score are not tried (12 patterns per person → 10 patterns).
During the trial strike, that thread's id is placed in `sys._instantale_probe_dry_run_thread`, and
`222_probe_battle_mechanics` does not record the calculations during that time.
The mark saves and restores the value from before it was set (even when nested, the outer mark is not erased. 236 version 5).
The same mark is also set by the bulk measurement of `243_probe_value_curves`, the conversion of `215_probe_event_roll` and the trial of `244_probe_ability_reads`, and
`214_` / `215_` / `220_` / `221_` / `222_` / `244_` do not record calls from their own thread while the mark is set (11-03. VERIFICATION.md §3.122).

##### What does not remain in the records

The text of free input itself is not kept.
In all 357 records, the user side has only the 4 blocks player information, party, enemies and battle log,
and the input text is passed as the argument `command` and does not go into the prompt.
To count by words which inputs draw out strong,
you need to wrap `referee_player_any_input_new_new` and record `command`.

#### 2.10.5 Attack effects and sound effects (measured with `342_attack_animations`)

The effect is decided by `BattlePhaseManager.resolve_battle_effect` reading `battle_action["vfx"]`.
The correspondence between the values readable in the exe's constants and the image folders is as follows (inside `resolve_opponents`).

| vfx | Image folder |
|---|---|
| slash | `Assets/effects/battle_dark_/slash1` |
| blow | `Assets/effects/blow` |
| fire / fire_aoe | `battle_dark_/fire2` / `battle_dark_/fire_aoe3` |
| ice / ice_aoe | `battle_dark_/mix_ice_earth1` / `battle_dark_/ice_aoe1` |
| thunder / thunder_aoe | `Thunder_480p` / `Thunder_aoe` |
| earth | `battle_dark_/earth3` |
| water | `485.png_(64x64)` |

- The `vfx` of the referee's types (`<locals>.Structure` of `referee_player_attack_new_new` and others) is
  a Literal of 8: slash / fire / fire_aoe / ice / ice_aoe / thunder / thunder_aoe / earth.
  `blow` and `water` have handling but are not among the options, so they do not appear in the game without MODs.
  In the constants of `referee_member_new_new`, only 5 were lined up: slash / fire / fire_aoe / ice / ice_aoe (not confirmed as a type)
- The free-input referee (`referee_player_any_input_new_new`) passes `<locals>.Structure` to the sending function and then rebuilds the answer with
  `FormattedStructure` inside the function (the same 8-value Literal. A local class, not a module attribute) (`llm_manager_battle.py:821`).
  If you widen only the type passed to the sending function, the added value (`arcane`) becomes a `ValidationError` there and the turn's thread dies (real game, 2026-10-21. The defense turn of `319_`).
  Replacing the module's `FormattedStructure` did not reach it (real game)
- Of the 6230 referee returns kept in `out\*.jsonl`, slash accounts for 5415 (87%)
- Of the 75 image folders in `Assets/effects`, the game uses only the 10 above.
  The only images usable for weapon and body attacks are slash1, slash2 and blow (all 64x64, 8 to 10 frames of white streaks and grains)
- A sound effect is played by passing a name as the second argument of `SoundManager.play_sound(app, sound_src)`. The table of names: click / damage 1 to 3 / slash / blow / fire (small, large) / thunder (small, large) / ice (small, large) / encounter (normal, boss) / trade start (the keys are in Japanese; for example `斬撃` is slash and `打撃` is blow).
  The battle images and sounds are queued on the Clock inside `resolve_battle_effect` and come out a little later (the caller in `235_probe_sound_effects` is `<lambda>`).
  Measured, about 0.4 seconds after the move
- The image for one enemy goes through `InstantaleApp.effect(src, width=192, height=192, pos_hint={enemy position})` → `InstanTaleHUD.start_effect`,
  and the image for all targets goes through `InstantaleApp.window_effect` → `InstanTaleHUD.start_window_effect` (the all-target one once per move).
  Scene transitions (`simple_fadeout` / `frames_gyaku`) and the thunder all-target effect (`Thunder_aoe`, 960x960) also use window_effect
- Images are `NearestNeighborImage`, showing the folder's frames in name order at about 0.07 seconds each. Enlargement is nearest-neighbor, so a 64 image looks coarse like pixel art.
  A folder with an absolute path can be played too
- No image is shown for a move with no damage (only buffs and debuffs) or a move where an enemy strikes an ally (`character_side` is `敵側`, the enemy side)
- The all-target image (window_effect) does not remove its part when playback ends and stays with the last frame showing
  (real game, 2026-10-21. `frames_gyaku\frame_029.png` of the scene transition stayed at opacity 1).
  The images the game uses have an empty last frame so it cannot be seen. The parts of the one-enemy image did not remain after playback.
  Among the images that exist in the game but are unused, the 9 that `342_` uses (`fire_aoe4`, and in `battle/`: `wind2`, `wind_aoe2`, `thunder_aoe2`, `wisp1`, `wisp_aoe1`, `neutral_energy1`, `neutral_energy_aoe1`, `water_aoe1`) have a non-empty last frame.
  Many of the images under `battle_dark_` have an empty `image_end.png` placed at the end

### 2.11 BGM

```text
play_music_from_src(app, src)   replace app.music and play
stop_music(app)                 stop app.music
apply_music_volume(app)         added in main_023
```

`SoundManager` has 6 methods by measurement (the above plus `play_sound` / `play_sound_from_src` / `stop_sound`).
`106_` wraps 4 of them, and `apply_music_volume` is not wrapped because it does not replace `app.music`.

`app.music` is the only reference to "the song playing now".
A song that loses this reference can no longer be stopped and remains until the process ends.
There are only 8 channels, so when they fill up even sound effects cannot be played.
The return call of `BattleEndInFreeAction` passes a different object instead of the app,
so when wrapping a function that receives `app`, check whether what was passed is the app
(record with `getattr(x, k, "<missing>")` so that "no attribute" is distinguished from `None`).

Do not record the sound state yourself; get it from pygame.
`Sound.get_num_channels()` and `pygame.mixer.Channel(i)` tell which sound is playing now.
A song is made as `Sound(path)` each time it plays, so
if you make an exclusion set of `SoundManager.sounds` (the 15 kinds loaded at startup) and those of `play_sound*`,
the remaining looped sounds can be called songs.
`207_probe_battle_bgm` version 4 attaches the sound's name to each playing channel in the `mixer` line.
A sound identical to `app.music` is `app.music`, the opponent's song passed to the play and stop functions is `target.music`,
a sound in `SoundManager.sounds` is `sounds[name]`, and any other sound is `other <length>s`.
The song count `music=N` counts `app.music`, `target.music` and `other` of 30 seconds or more (an example line: `2/8 channel(s) busy: [0, 3]  music=1 (0=app.music, 3=sounds[斬撃])`).
In the quest battle of 11-03, the sound effect came out as `other 3.1s` rather than `sounds[name]` (`342_attack_animations` plays a sound file outside `SoundManager.sounds`).
Songs were `other 104.2s` to `179.8s`, separated at the 30-second boundary.

A song that can no longer be stopped can be put back into `app.music` without stopping it; the sound does not break off,
and from then on the game's own `stop_music` works.

#### Sound effects (measured with `235_probe_sound_effects`)

Sound effects play in two ways.

```text
play_sound(app, name)              a key of `SoundManager.sounds` loaded at startup. Battle '斬撃' / 'ダメージ1' / 'ダメージ3' and so on
play_sound_from_src(app, path)     'Assets/sounds/sounds/ui/拠点/移動(屋外-屋内).wav' / '購入.wav' /
                                   'ui/クエスト/戦闘開始(雑魚).wav' and so on, the sounds of screen operations
```

The equip sounds are `ui/常時/装備する.wav` and `ui/常時/装備を外す.wav` (`play_sound_from_src`),
each playing once per call of `ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item`.
The sound of opening the inventory screen is `ui/常時/アイコン_鞄.wav`.

Neither plays inside the called function; it plays on the main thread from a lambda registered on the Clock
(the caller is `<lambda> (instantale.py:7237)` ← `post_idle`).
A battle move runs on a worker thread, and that move's sound effect plays on the main thread a few hundred milliseconds late.
So a wrapper like "mute the sound only while a certain function is being called" cannot stop it.
To stop a sound you do not want played, do not make the call that is its source (for equipping, `ItemEquipManager.equip_item`)
(version 20 of `333_`).

#### Area BGM

The path is fixed at area generation and written into the save:
`areas["7"]["bgm"] = "Assets/sounds/musics/town/solemn/Ambient 7 Loop.mp3"`.
The two folder levels are the judgment result; the first level is `town|village|city|dungeons|battle` = `area["size"]`,
and below it is the mood (`calm` / `eerie` / `majestic` ...).

- Decide the folder from `area["size"]` and do not take it from the saved path
  (an area that went into a wrong folder would be redistributed within that folder forever)
- Notational variation: the area uses `dungeon` (singular) and the folder uses `dungeons` (plural)
- An area pointing at a single track directly under `musics/` is regarded as an intentional specification and is not touched
- Which hook fixes `bgm` cannot be identified, so
  write it so the result does not change however many times any of them fires, and hook all of them
  (in measurement only `save_world_json:write_obfuscated_json_file` fired. VERIFICATION.md §3.4)

The paths by which a land's song reaches `play_music_from_src` (2 generations of `out\battle_bgm.log` of `207_`, 357 times):

| Caller (lambda in `instantale.py`) | Scene | Count |
|---|---|---|
| `:1464` | Right after a load, or when entering from the title screen | 100 |
| `:10440` | Moving between lands | 55 |
| `:8000` | End of a battle | 154 |
| `:6656` | End of a quest (`QuestEndManager`) | 19 |
| `:6168` | Start of a quest (`QuestStartManager`. The dungeon's song) | 19 |
| `:1027` / `:8038` / `:8102` | Scene not identified | 4 / 3 / 3 |

In all 357 times, what is passed is the app (the "non-app object" at the beginning of this section does not occur in these 2 generations).
0 from `MovePhaseManager`. The game does not replay the song on entering or leaving a facility (`324_` replays it itself after `move_phase` returns).

Use a MOD-only `random.Random` for random numbers (drawing from the global one shifts the game's own random sequence).

#### Battle BGM

The battle song is played by a lambda at `instantale.py:6995` (via the `Clock`, MainThread) that passes the fixed
`Assets/sounds/musics/battle/1. Echoes of Valhalla.mp3` to `play_music_from_src`
(13 times in the real game's log, all identical).
The kind of battle does not appear in the path and is visible only through the flags at the time the song plays:

| Kind | Flags when the song plays | `enemy_type` of `BattleStartManager(app, enemy_type, ...)` |
|---|---|---|
| Normal (an encounter during a quest) | `in_battle=1` | `'in_quest'` |
| Boss (`QuestEncounterFinalBoss`) | `in_battle=1 in_boss_battle=1` | `'in_quest'` (the same word as normal) |
| Colosseum (`ColosseumMatchStart`) | `in_battle=1 in_colosseum_battle=1` | `'colosseum'` |
| Guard | `in_battle=1` | `'guard'` (§2.20) |

(2 battles + 7 battles. The `[BGMPICK]` lines of `322_battle_bgm`)

The colosseum's opponent is made by `scripts.llm.llm_manager:colosseum_enemy_generator(location, area, world, npc_difficulty_level)`,
and accumulates in the facility's `config` as `current_phase` and `enemy_data` (the opponent's raw data. The phase keys are the strings `"0"` / `"2"` / `"4"` ... when read from the save, and the numbers `0` / `2` / `4` ... for matches fought after loading, so they are mixed until the next reload).
The prompt has only four things: the world setting / the area name and overview / the facility name and overview (the `name` and `description` of `location`) / the strength rank,
and previous opponents are not included (`output_data\...\colosseum_enemy_generator\N.json`).
It can converge to the same person at the same facility (in the colosseum of `331_`, all 4 matches had the same name. That side avoids it by adding names that have already appeared to the overview).
If the area overview contains the protagonist's name, the opponent may be given that name (real game. `334_` prevents it).
If the opponent has the same name as the protagonist, the referee looks up the target of an attack by name, so the protagonist's attack also hits themselves (two `get_instant_damage` calls lined up in the same move. VERIFICATION.md §3.126).

The opponent's rank is decided by the difficulty of that land's quests (real game with `233_probe_colosseum`. 16 points over 4 colosseums matched).

    rank(n) = round(D * (9 + 4n) / 18)     D = difficulty of that land's quests, n = current_phase / 2

The first match is half of D, and it increases by 2/9 of D with each match. There is no ceiling.

| Colosseum | D | Rank (`current_phase` 0, 2, 4 ...) |
| --- | --- | --- |
| Original colosseum A | 29 | 14 / 21 / 27 |
| The colosseum built by `331_` | 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| Original colosseum B | 61 | 30 / 44 |
| A colosseum recorded earlier | 70 | 35 / 51 / 66 / 82 / 97 |

`D` is the rounded mean of the list returned by `get_quest_difficulties(area, world)`
(the same source as the shop lineup. §2.13.1.1). It matched in the 4 colosseums, and the median does not fit.

| List of the land's difficulties | Mean | Median | `D` | Measured ranks |
|---|---|---|---|---|
| 61 / 60 / 62 | 61.00 | 61 | 61 | 30 / 44 / 58 |
| 63 / 61 / 57 | 60.33 | 61 | 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| 72 / 70 / 66 | 69.33 | 70 | 69 | 34 / 50 |
| 28 / 34 / 33 | 31.67 | 33 | 32 | 16 / 23 / 30 / 37 |

Rounding down and rounding to nearest were separated by the fourth land; with rounding down it would be 31, giving 16 / 22 / 29 / 36.
It does not depend on the player's level (even a level 1 protagonist started at 30).
In the explanation inside the prompt, rank 1 is a minion and rank 70 is "a powerhouse worthy of a hero or demon king whose name goes down in history, or an avatar of a god",
so in a land where D exceeds 60, the 5th to 6th matches go above that.

The game uses the decided rank separately in 3 places.

| Use | Where |
|---|---|
| Put in the prompt | The 4th argument of `colosseum_enemy_generator` |
| Written into the facility | `config.enemy_data.<phase>.data.rank` (the LLM's response has no `rank`) |
| Make the opponent's numbers | The 2nd argument of `scripts.functions:get_enemy_exp_lvl` / `get_enemy_attributes_base_point` (§2.20) |

Rewriting only the value in the prompt does not make the opponent weaker (real game with `334_colosseum_custom` version 1).
With the upper limit of 70 applied, the prompt was lowered 71 → 70 / 85 → 70,
but the enemy levels stayed 72 and 86, the written `data.rank` also stayed 71 / 85,
and the bounty was also decided by the written rank (different amounts, 426 and 452, in the same run).
To change the strength, align all 3 places.
The enemy's level is `rank + 1`, and HP varies even at the same rank (440 and 640 at rank 44).
Where it was recorded: `snapshot.config.enemy_data.<phase>.data.rank` in `state\modfacility\<world × protagonist>.json`, and
the "opponent's rank" at the end of the prompt in `output_data\...\colosseum_enemy_generator\N.json`.
This is a value the game itself decides, and `331_facility_investment` passes nothing to the difficulty.

A match can end in three ways, and `current_phase` moves differently (real game with `233_`).

| How it ends | Path through | `current_phase` |
| --- | --- | --- |
| Win | `BattleEndInColosseum.execute` → `end_phase` → `colosseum_battle_summarizer` | +2 |
| Escape | `BattleEndManager.end_phase` (`BattleEndInColosseum` does not come) | Unchanged. The next time you apply, an opponent of the same rank is made again |
| Loss | `check_character_death` → `GameOverManager` (`in_colosseum_battle` stays set) | Game over |

The reward is only for a win, and goes into the money inside `end_phase`
(`BattleEndInColosseum.execute` → `instantale.py:8105`, worker thread. Not waiting on the Clock).
No randomness is applied to the amount
(at the same colosseum and the same rank 58, I went through save → win → load → win in the real game,
and even though the opponent's name changed, both times were 359).
But it is not decided by rank alone. Rank 30 was 173 in the first match for both `D` 60 and 61,
but 177 in the third match of `D` 32.

| `D` | Match (`n`) | Rank → amount |
|---|---|---|
| 32 | 0 / 1 / 2 / 3 | 16 → 133 / 23 → 154 / 30 → 177 / 37 → 244 |
| 60, 61 | 0 / 1 / 2 / 3 / 4 / 5 | 30 → 173 / 43 → 282, 44 → 288 / 58 → 359 / 71 → 426 / 85 → 452 / 97 → 454 |
| 69 | 0 / 1 / 2 / 3 / 4 / 5 | 34 → 211 / 50 → 317 / 65 → 393 / 80 → 450 / 96 → 452 / 111 → 454 |

The amount is not decided by the `data.rank` written into the facility (real game with `334_colosseum_custom`).
Even in a match where the upper limit lowered `data.rank`, the amount for the rank the game itself calculated came out
(in the 3rd match of `D` 69, lowering rank 65 to 40 still gave 393, and in the 2nd match lowering 50 to 40 still gave 317).
The game seems to calculate the amount separately from `D` and `n`, but the formula has not been identified.
The growth slows at high ranks and levels off beyond rank 70 (every rank of 80 or above is 450 to 454).
None of the simple formulas (linear, logarithmic, square root, saturating) matches the rank points.
Applying a multiplier on top causes no trouble (`334_colosseum_custom`).
No entry fee is taken (the receptionist's spiel says "the reward is decided by how much the customer bets").
The match summary is made by `colosseum_battle_summarizer`, but
it is saved in `output_data` under the name `guard_battle_summarizer` (a mix-up on the game's side).

`play_music_from_src` accepts absolute paths (a song placed outside the game's folder played).
The battle-song check of `106_` is a partial match on `/musics/battle/`, so a song placed outside is also treated as a battle song if it is placed under that folder name.

### 2.12 LLM path and prompts

```text
llama_cpp_runtime_completion:LlamaCppClient.chat                             upstream
llama_cpp_runtime_completion:LlamaCppClient._apply_chat_template             messages
llama_cpp_runtime_completion:LlamaCppClient._post_with_model_loading_retry   payload
scripts.llm.request_llm_inference_llama_cpp_completion:send_request*         local
scripts.llm.request_llm_inference_gemini_test_streaming:send_request*        Gemini (measured)
scripts.llm.request_llm_inference_openai:send_request*                       OpenAI (measured)
scripts.llm.request_llm_inference_claude:send_request*                       Claude (measured)
scripts.llm.request_llm_inference_any_server:send_request*                   any compatible server
scripts.llm.llm_manager:*                                                    managers
```

#### The sending functions are separate per component (from main_026)

`scripts.llm.llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` each
have their own provider `send_request*`.
Up to main_025, all of them were the same function, from-imported from the provider's function.
From main_026, each component re-wraps it with `scripts.llm.output_language.localized_request` (a wrapper that adds an output-language instruction when the language is Russian),
so each component became a different function (following `__wrapped__` leads to the same provider function. I compared the ids inside the game on 2026-10-15).

| Request | Component that sends |
| --- | --- |
| Conversation, narration, quest progress, trade, epilogue and so on | `llm_manager` |
| Battle referee | `llm_manager_battle` |
| World generation (`create_world_overview` / `create_story` / `create_settlement_detail` / `settlement_quest_generator`) | `llm_manager_world_generate` |
| Character creation (`create_character` / `create_look`) | `llm_manager_character_create` |

Wrapping only `llm_manager:send_request` and replacing the aliases of the same function does not reach the requests for battle, world generation and character creation.
The loader's `llm.MANAGER_SEND_TARGETS` wraps each component (VERIFICATION.md §3.100).
A local (llama.cpp) request passes through `LlamaCppClient` whichever component sends it.
The language-specific modules (such as `scripts.llm.english`) also have the same set of sending functions, and only the one for the screen's language is used (§2.12.3).

The sending functions are rebuilt at every `AIManager.set_ai_models` (I compared the ids before and after inside the game on 2026-10-15).

- `set_ai_models` runs on the main thread each time you enter the title screen's `Start` (`開始する`) or the world generation screen.
  It replaces all seven sending functions with new language wrappers, so a wrapper applied earlier comes off.
  The language wrapper is applied once per component inside `set_ai_models` (`instantale.py:519`)
- In the middle, the sending function still holds the provider's original function.
  If you wrap there and replace the aliases of the same function, even the provider's attribute (`request_llm_inference_*.send_request`) turns into your wrapper.
  The following language wrapper wraps that, so the wrapper stays inside even in later rebuilds
- The language wrapper copies the wrapped function's `__dict__` with `functools.wraps`.
  If it wraps the loader's wrapper, the loader's marks (`__instantale_patch__` and so on) and `__original__` are copied, and the game's function looks like the loader's wrapper
- Up to main_025, the provider function that the loader had replaced went back in at every rebuild, so the wrapper did not come off
- For local (llama.cpp), at the point of starting up and reaching the title screen, the `send_request` of all 4 components was the provider's original function (the same function).
  After `Start`, as with the cloud, it becomes a per-component language wrapper.
  `send_request_with_no_structure` stayed the same function in `llm_manager`, `llm_manager_battle` and the provider's attribute even after `Start` (2026-10-15)

The loader re-wraps right after `set_ai_models` and does not wrap in the middle (TECH.md §5.3).

#### Only one provider is imported

External API keys (cloud) go through the per-provider `request_llm_inference_*` and
do not go through `LlamaCppClient`.
Only the one module in use is imported, and the rest do not appear in `sys.modules`
(in a Gemini session as measured, only gemini was loaded, and llama_cpp and any_server were `[not loaded]`).

This property is also used in the loader's judgment.
When it is known to be cloud, the local-only holds are released (`llm.is_cloud_runtime()` / TECH.md §3.4).
Without releasing them, 14 holds addressed to `llama_cpp_runtime_completion` would remain forever.

Internals per provider (measured):

| | Gemini | OpenAI / Claude |
| --- | --- | --- |
| Boundary | `send_request(manager_name, message, structure, model=None, max_tokens=30000, timeout=None)` | Same form |
| Client | `google.genai`'s `Client` directly | `openai.OpenAI` / `anthropic.Anthropic` directly |
| Default model | `gemini-3.5-flash` | `gpt-5.4-nano` / `claude-sonnet-5` |
| Features | Streaming collection (`_stream_and_collect`), a loop that repairs only the subtree that failed pydantic validation (up to 3 rounds), and `SCHEMA_IN_PROMPT = True`, which adds the schema text inside `send_request` | No repair loop and no schema embedding (the API is left to do the structured output) |

- Any OpenAI-compatible server (`llm_inference` is `any_server`. The destination is the `base_url` and `models` of `cloud_model_setting.any_server`, and the default destination is `http://localhost:1234/v1`) passes a pydantic type as `response_format` to `beta.chat.completions.parse` of `openai.OpenAI` (the exe's constants).
  The SDK converts the type into `response_format.json_schema.schema` and sends it with `SyncAPIClient.post`, so a compatible server (LM Studio and so on) builds a grammar from that type.
  If the type has no upper limit on counts, it keeps adding to the enemy list just like the built-in llama.cpp (`139_`. VERIFICATION.md §3.135).
  The type's text is not embedded in the prompt
- With Claude, quest generation (`random_quest_generator`) does not go through (real game, 2026-10-08. anthropic 0.105.2).
  The type (`QuestStructure`) is carried in `output_config.format` as a JSON Schema of about 9000 characters,
  and the API rejects it with `400 The compiled grammar is too large`.
  It is the same with the game's default `claude-sonnet-5` (with the replacement of `136_` turned OFF) and with `claude-haiku-5-5`.
  The game resends about 30 times in one request, then shows a `Retry Request` (`リクエストを再実行`) button and stops while waiting.
  The type does not depend on the world (17 `$defs`. The `anyOf` of the 6 choices of `ItemData.item_category` and the 3 choices of `Skill.effects`, and nesting of arrays with no upper limit),
  and the board's `Search for a quest` is the same function so it should stop the same way (not tried from the board).
  It goes through with OpenAI (Luna).
  An object with no fixed contents (`{"type": "object"}`) is rejected by the API (set `additionalProperties` to false),
  and a form that gathers the 3 choices into one object and a form that removes the deep choices were also too large for the grammar.
  Making the 3 effect choices (`$defs/Skill/properties/effects/items`) a string field makes it go through.
  `136_` resends in this form and turns the response back into an object before the game reads it with its type (before the SDK's `post_parser`)
- An SDK resource keeps the `post` of the client at the time it was made (common to the Stainless-made openai and anthropic).
  `client.messages` holds `self._post = client.post` in `SyncAPIResource.__init__`,
  so even if you re-wrap the class's `post` later, a resource already made keeps calling the old function.
  The game reuses the client, so the loader has it fetched again at the end of injection (TECH.md §5.3)

#### How to hook independent of the provider (the pattern of `111_` v4)

Do not name the sending module; wrap `llm_manager:send_request` /
`:send_request_with_no_structure`.
These two are aliases from-imported from the sending module in use, so
alias_scan replaces every module that holds the same function, and it works in one place for any provider.
The provider name can be taken from the `__module__` of the wrapped original function.

There are two points to note.

- In a local run, the body must not be touched at this point.
  `send_request` internally drops to another thread (`send_request_on_id`) before calling `LlamaCppClient`,
  so the once-per-thread control does not work and it is applied twice together with the hook on the `chat` side
  (`111_` tells them apart by whether the llama.cpp sending module has been imported, and calls the original function as it is)
- This alias is made at the provider's initialization.
  If you inject right after launch, `llm_manager` is already imported but `send_request` does not exist yet
  (the presence of the attribute, not of the module).
  The loader's pending mechanism is per module, so an alias that did not exist is watched and wrapped at the moment it is made

#### Hook positions and how to read counts

- The streaming path does not go through `_post_with_model_loading_retry`.
  It is the only point where `prompt` and `json_schema` are both available, but what actually flows is on the `chat` side.
  When you are not sure of the position, hook several places while keeping the judgment condition
- As a cost of that, the count in the log does not match the number of calls.
  One inference is recorded from several hook points, so counting lines inflates it to 3 to 4 times the real number
  (measured: 146 lines → 41 distinct seconds). If you count, deduplicate by timestamp first
- The records in `output_data/` are taken upstream of `LlamaCppClient.chat`.
  Saving happens inside `send_request*` (`save_output_log`), so
  what was rewritten by wrapping `chat` does not show in the record.
  Judge a MOD that hooks `chat` by that MOD's own log
  (see also VERIFICATION_LOG.md §2.43)
- If you make `manager_name` your own name, your own prompt also remains in
  `output_data/<world>/<PC>/<manager_name>/N.json`

#### The shape of the body

- The body inside the process is already decoded.
  In the HTTP body the proxy saw, newlines were the 2 characters `\n` and Japanese was `\uXXXX`.
  Strings written assuming the shape of the body (such as replacement rules for the proxy) do not match as they are
- Pass `message` as a list.
  The argument name is singular, but inside it does `your own list + message`,
  so passing a string as it is gives a `TypeError` in `send_request_on_id`. The form is `[{"role": "user", "content": ...}]`

  > This exception does not fly back to the caller.
  > It happens in another thread the game started internally, so it appears only in the form of the call not returning.
  > A MOD that calls `send_request` must handle the "does not return" case itself.
- `send_request_with_no_structure` returns a `str` (the `{"text": ...}` in `output_data/` is the storage-side format)
- `quest_event_log` is a string, not a list. Split it by the delimiter (`〈プレイヤーの入力〉`, the player's input)
- Duplicates in `messages` appear as exact matches and adjacent. They can be removed by comparing `(role, content)`
- The game embeds the same schema as `json_schema` (the actual grammar) in the prompt body
  as the repr of a Python dict.
  The structure is enforced by the grammar token by token, so
  what the body needs is only field names, enum candidates and the type names of references:

  ```
  Before:   {'$defs': {'Location': {'properties': {'name': {'title': 'Name', 'type': ...
  After:    Location: name, kind:∈{shop,inn}
            Area: name, locations:Location[], atomosphere:∈{tense,normal}, note?
  ```

- `ast.literal_eval` cannot be used (it accepts only a single expression and does not return the end position, so
  it cannot start reading in the middle of a prompt and decide the replacement range). A recursive-descent parser is needed

#### Sending and waiting (measured. 2026-10-09, Claude)

`send_request` / `send_request_with_no_structure` have the same form in the sending module of every provider: they put the sending on another thread and wait themselves.
The closures of nested functions could be read from the `__closure__` of the function fetched from gc (the running frame's `f_locals` is empty. TECH.md §6.3).

| Nested function | Closure | Role |
|---|---|---|
| `send_request_on_id` | `abandoned` / `finished_event` / `hide_llm_regenerate_button` / `on_invalid_api_key` / `send_request_on_id_main_body` | The target of the sending thread (thread name `Thread-N (send_request_on_id)`). Calls the body |
| `send_request_on_id_main_body` (the `backoff` wrapper) | `target` / `giveup` / `max_tries` / `wait_gen` / `wait_gen_kwargs` and others | `backoff.on_exception(expo, Exception, max_tries=32, giveup=should_give_up, base=1, factor=1.1)`. `giveup` looks up the sending module's `should_give_up` at each request |
| `send_request_on_id_main_body` (the original body) | `current_request_id` / `message` / `response_from_llm` | Calls the SDK and writes the answer into `response_from_llm` |
| `count_request_wait` | `current_request_id` / `finished_event` / `show_llm_regenerate_button` | If `finished_event` is not set in time, shows `Retry Request` |
| `show_llm_regenerate_button` | `raise_regenerate_flag` | Shows the button. Pressing it calls `raise_regenerate_flag` |
| `raise_regenerate_flag` | `regenerate_flag` | Sets the resend flag |

- What the waiting side watches is `response_from_llm`.
  When I wrote a value into the cell from outside, the wait returned immediately.
  `finished_event` is a flag for the retry button's timer; setting it did not make the wait return and only stopped the button from appearing
- The waiting side fetches the answer by index and then returns it (`request_llm_inference_claude.py:220`. Writing something other than an answer gives `TypeError`)
- If the sending thread dies from an exception, `response_from_llm` stays empty and the wait continues until the retry button is pressed.
  The button resends the same text, so for an error that cannot be fixed it stops at the same place
- `should_give_up` returns false even for 4xx (it is built to resend a 404 `model: ...` up to 32 times).
  The loader's `stalls` cuts off a 4xx at the third time, wakes the wait and interrupts the action (TECH.md §5.12)
- The sending function's `timeout` does not cut off the wait.
  On 2026-10-15 (main_026), when I sent a request that produces a long reply with `timeout=0.5`, the cloud (Haiku 5.5) returned the full reply after 7.86 seconds and local (llama.cpp) after 5.83 seconds.
  In the cloud I sent only once, and there was no resend due to timeout.
  The loader's `llm.ask` and `335_` do not cut off the wait, and log it when `timeout` has passed (TECH.md §5.3)

#### Managers involved in one quest

| Manager | Role | Wording fixed to subjugation |
| --- | --- | --- |
| `random_quest_generator` / `settlement_quest_generator` | Generates the quest structure | Yes |
| `quest_starter` / `_with_party` | Opening narration plus initial choices | No |
| `quest_referee_with_free_action` / `quest_referee` | Progress judgment each turn | Yes |
| `field_event_evaluator` | Sorts input into "certain" or "probability roll" (§2.9) | No |
| `quest_referee_event_resolve` / `_event_rewrite` | Outcome and effects of an event | No |
| `quest_summarizer` and others | Summary after returning | No |

A subjugation premise is written in only two places, generation and progress judgment, and
event handling and description do not depend on the quest type.

#### Sidecar

`LlamaCppSidecar` has 5 methods (`__init__` / `start` / `_kill_existing` /
`_find_free_port` / `_wait_for_ready`).
The `additional_params` of `start` is a list, so adding `--parallel 1` is easy.
When used together with InstantaleLLMProxy, only the suppression of multiple launches conflicts through owner arbitration
(set the proxy side to `singleton_enabled=0`).
DEDUP / COMPACT / EVENTLOG give the same result even if applied twice, so they may be used together,
and if they show up in the proxy side's log, it serves as a detector that the MOD missed something.

#### The game's requests are written in ways that contradict the types (review of 2026-10-31)

All were confirmed against the game's requests and types after the update of 10-14 (requests whose type records are older were checked against the definitions inside the exe).
The quotations are from the Japanese prompts.

- `quest_referee_event_resolve`: it says to write `'miss'` when a failure results in nothing and `'escaped'` when a success results in nothing, but the effect kinds are damage / heal / get_item / text_status_effect / start_battle / no_effect, and neither exists. The list of effects in the same request names `no_effect`
- `quest_referee_with_free_action`: it says to prefer `move_and_battle` to battle and `move_and_event` to field_event, but they are not in `turn_resolution`. The type has `move_to`
- Requests that make items (random_quest_generator, settlement_quest_generator, shop_item_generator_ordinary, master_ai_item_generate): they say part of a liquid creature is `liquid_material`, but it is not among the material kinds (`Material.sub_type`)
- Difficulty and value: the requests say `難易度は N/70` and that the minimum in this world is 1 and the maximum is 70, but the game's limit constant (`QUEST_DIFFICULTY_VALUE_MAX`) is 76, and the difficulty of late towns goes up to 76 (the table in §2.9). When `318_` raises the limit, difficulties above 76 are used too, but only the enemies get stronger; rewards, talent points, and item prices and strength stop at the value for 76 (VERIFICATION.md §3.112). In that case the shop item request asks for a value above 76, such as 83
- `settlement_quest_generator`: `想定段階: ゲーム序盤` (assumed stage: early game) is a fixed string inside the exe and is the same in every town. It contradicts `難易度は70/70` and `現在の段階: 4/5` in the same request
- `get_sentence_sought`: `具体的な休憩内容を含む` has a typo (`休憩` for `求刑`, the sentencing request). The number of the request goes into the type's `sentencing_request`
- Requests that make enemies (random_quest_generator, settlement_quest_generator, colosseum_enemy_generator): they say `trait` "may be absent", but in the type it is a required object
- Requests that make skills (npc_detail_generater, master_ai_npc_generater, skill_train_manager, skill_learn_manager): they say to rate `usefulness` from 1 to 30, but the skill type has no such field. The game computes usefulness (it appears in item data as `skill_usefulness: 21.6`. The exe has `get_item_skill_usefulness` and `new_skill_usefulness`, and 780 of 781 skills in a save have no usefulness)
- `create_skill`: the type has only `effects`, `skill_type`, `max_uses` and `usefulness`, and lacks the `name`, `element` and `description` the request asks for (the name, element and description are saved as requested). The effect branches are instant_damage / instant_heal / text_status, and the buffs and debuffs the request lists do not exist (the type of skill_learn_manager in the same exe has them)
- `epilogue_pre_evaluator`: the request says `weight`, but the type has `weights` (critical_success / partial_success / partial_failure / failure). It does not give the values of `difficulty` (very_easy / easy / normal / hard / very_hard / impossible)
- `epilogue_generator`: it does not give the values of happiness (fulfilled / content / ordinary / unfulfilled / miserable)
- `free_facility_generate`: "item_appearance = one short ENGLISH sentence" stands next to the last line of the same request, which says all text visible to the player must be written in Japanese; in the 8 records of 10-29, the appearance in all 4 steps that hand over an item was in Japanese. The DSL has no step that takes an item from the player, so a buy-back facility is written as a labor payout with neither a cost nor an elapse. There was a run where a refund written after charging was sent back by the check, and all 3 re-requests returned the same program
- `item_craft_generator`: the request says `'byproduct'`, but the type has `byproducts`. It does not explain the type's required `performance` (weak / normal / strong) and `description`. It says to consider the current place, but does not pass the place
- `conversation_facilitator_after_retrieval`: it says to specify True and leave all remaining outputs empty, but `type` is a required enum. The output elements do not mention the type's `new_offer` (added in the update of 10-14)
- `guard_npc_generator`: the output elements ask for `personality` and `look_description`, which the type lacks, and do not explain the type's `race` and `size` (tiny / small / medium / large / huge). It describes `category` as age and gender, but the type has monster / human_female / human_male
- `life_detail_setter`: it says `npcs` may be an empty list except for social events, but the type has `npc` (one person, required)
- `conversation_resolver`: the phrase about writing as a continuation of `今日の現在ログ` (today's current log) can also be read as copying the heading
- `create_settlement_detail`: "Town detail generation does not check that the required facilities are present" in §2.9
- The preamble of the local path, which says to always output in Japanese in the following json format, contradicts the fields specified to be written in English. Of 1,695 English fields, none was in Japanese

Many of the same errors are in the English prompts too (VERIFICATION.md §3.155).
The remedy is `153_fix_prompt_errors`.

#### 2.12.1 Not all launch arguments reach through the settings field (measured)

The "Server parameters" field of the settings screen goes into `ai_setting.server_parameters.<backend name>` of `config.json`
and is connected to the command line of `llama-server`.
However, only `--ctx-size` is removed:

```text
Value written in the field   --n-gpu-layers 999 --parallel 2 --ctx-size 32768 --cache-reuse 256
Actual CLI                   ... --ctx-size 16384 ... --n-gpu-layers 999 --parallel 2 --cache-reuse 256
                                        ^^^^^ the game's value remains          ^^^^^^^^^^ the rest is passed as is
```

It is easy to write in the wrong field. It is two-dimensional (backend × kind), and only one takes effect:

- Row = the backend currently selected (`llama-cpp-completion-cuda` in the real game.
  `self_server` is for "any OpenAI-compatible server" and is not read in a local run)
- Column = `server_parameters` (`environment_setting` is environment variables, so arguments written there are not passed)

There are also two files, and the one the game reads and writes is
`%LOCALAPPDATA%\Darmabeko\Instantale\config.json` (the one in the install location is the initial template).

#### 2.12.2 `--parallel` changes how the KV is held (measured)

If you do not write it, `n_parallel=auto` is chosen and it becomes a unified KV (4 slots share one pool).
If you specify it explicitly, the unification is dropped and each slot takes its own pool (shown as `kv_unified` in the startup log).

| Launch arguments | `kv_unified` | `n_ctx` | `n_ctx_seq` (context length of one request) |
| --- | --- | --- | --- |
| `--ctx-size 16384` (the game's default) | true | 16384 | 16384 |
| `--ctx-size 16384 --parallel 1` | false | 16384 | 16384 |
| `--ctx-size 65536 --parallel 4` | false | 65536 | 16384 |
| `--ctx-size 32768` (no `--parallel`) | true | 32768 | 32768 |

If you do not write `--parallel`, the context length does not shrink (the specified value becomes the context length per slot).
Only when you specify it explicitly is it divided to `n_ctx ÷ parallel`.
To return to unification, you need a state with no flag at all.
For the effect on the allocated amount, see VERIFICATION_LOG.md §2.48.

#### 2.12.3 Prompt modules are separate per language (measured. 2026-12-07, English display, Claude)

For each screen language, the game keeps the functions that build prompts and the sending functions in separate modules.

| Language | Package | Components |
| --- | --- | --- |
| Japanese | `scripts.llm` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` / `llm_manager_free_facility` |
| English | `scripts.llm.english` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` |
| Traditional Chinese | `scripts.llm.traditional_chinese` | The same four as English (exe constants; `llm_manager` has 81 functions). The contents of requests have not been measured |
| Russian | None (uses the English parts) | The same as English |

- With the English display, the functions of the 4 English components are used.
  The Japanese `scripts.llm.llm_manager` and the others are loaded, but their `send_request` / `send_request_with_no_structure` stay None and are not used
- The English sending functions have the same names and the same set as the Japanese ones (two each in `llm_manager`, `llm_manager_battle` and `llm_manager_world_generate`, and only `send_request` in `llm_manager_character_create`).
  Their content is a language wrapper (`scripts.llm.output_language.localized_request`) that holds the provider's `send_request` (what I measured was `scripts.llm.request_llm_inference_claude`) in `__wrapped__`
- The English prompts are not translations of the Japanese ones but separate texts rewritten in English
- `llm_manager_free_facility` has no per-language module
- The English components are loaded even with the Japanese display (in the Japanese-display log of 2026-12-04, `scripts.llm.english.*` was lined up among the aliases of `create_model`).
  The Traditional Chinese package was not in `sys.modules` with either the English or the Japanese display

Number of functions that build prompts (functions in `out/recon/targets.txt`, excluding imports such as `create_model`):

| Component | Japanese | English | Functions missing in English |
| --- | --- | --- | --- |
| `llm_manager` | 85 | 79 | `beginners_hall_facilitator` / `colosseum_battle_summarizer` / `colosseum_enemy_generator` / `quest_referee` / `quest_referee敵対モデルの出力あり` (the variant with hostile-model output) / `russian_roulette_dealer` |
| `llm_manager_battle` | 9 | 6 | `referee_enemy_new` / `referee_member_new_new` / `referee_player_any_input_new` |
| `llm_manager_world_generate` | 9 | 9 | |
| `llm_manager_character_create` | 5 | 5 | |

The arguments of functions with the same name were the same as the Japanese ones within the range I read (`conversation_starter` / `conversation_resolver` / `guard_npc_generator` / `master_ai_item_generate` / `random_quest_generator` / `send_request*`).

Of the functions missing in English, the game also calls three in `llm_manager` in English (measured in English, 2026-12-08).

| Function | Scene that calls it | What happens in English |
| --- | --- | --- |
| `colosseum_enemy_generator` | `Enter Match` → `Sign Up` at the colosseum | Stops with `AttributeError`, and the match does not start |
| `colosseum_battle_summarizer` | The closing step after winning a colosseum match | Stops the same way |
| `russian_roulette_dealer` | Lines of the Russian Roulette host | Not called, because the choice is not implemented in the game (a choice of the facility type `gambling_hall`) |

- None of the three was in `scripts.llm.english.llm_manager` in the real game (`hasattr` was false). The Traditional Chinese module was not loaded and could not be measured
- The caller looks up the module of the display language and calls it. In the exe constants, the function names sit among the constants of the calling code (`colosseum_enemy_generator` just before the colosseum reception text, `colosseum_battle_summarizer` near `BattleEndManager.end_phase`)
- For `beginners_hall_facilitator` / `quest_referee` and the three in `llm_manager_battle`, no scene that calls them in English has been found
- `colosseum_battle_summarizer` sends its request not under the function's name but under `guard_battle_summarizer` (`req.manager_name` of the `on_request` window).
  The prompt is Japanese text and starts with `あなたはダークファンタジーTRPGのゲームマスターである。`

The game's table of facility types and choices (exe constants) lists `スロット` / `ハイ&ロー` / `ブラックジャック` / `ロシアンルーレット` as choices of `gambling_hall`.
No `gambling_hall` facility has been seen in the worlds at hand.

The language code is `scripts.languages.language` (`ja` / `en` / `zh-Hant` / `ru`. §2.29).
With the English display, `app.language` and the world's `language` were also `en`.
Worlds are divided by language, and with the English display only English worlds appear in the list.
Under `ru` display the game loaded and used the english parts, and the eight Japanese senders were None (2026-12-09, the language state on the title screen and the world list).
The english senders are wrapped by `localized_request`, which adds a Russian output instruction (`scripts.llm.output_language.RUSSIAN_OUTPUT_RULE`).
Under `zh-Hant` display `scripts.llm.traditional_chinese` and the Japanese ones were loaded, and english was not (the same day; the contents of the prompts have not been measured).
The prompt language is not held as a value anywhere; it shows only in the parts that the calling modules bound at import time.
A before-and-after comparison of whether `set_ai_models` (the section on sending functions in §2.12) re-places the English sending functions under the English display has also not been measured.

In the version of the loader that wrapped only the Japanese sending functions (`llm.MANAGER_SEND_TARGETS`), under the English display not a single request reached the integration API `llm.on_request`
(after `the window was declared on 7 sender(s)`, the re-wrapping line `the game rebuilt the senders; wrapped N again` did not appear).
The loader also wraps the per-language sending functions (`llm.LANGUAGE_SEND_TARGETS`) in the same way (TECH.md §5.3).

### 2.13 Inventory grid

The inventory and trade screen (twin inventory) is `scripts.hud.new_hud:InventoryGrid`.

```text
InventoryGrid   cols=4  rows=6  len(slots)=24  size=[259, 389]  spacing=[1, 1]
                situation=None (inventory) / 'shop' (trade)
item            width_slots / height_slots / size=[64,64] (1 cell) / [129,129] (2x2)
                current_slots=[17, 21, 18, 22]   ← occupied cells are held as an array of indices
```

`grid_x` / `grid_y` / `slot_size` do not exist as item attributes (`<missing>`).
The position is held as the indices in `current_slots` and pixel coordinates.

The placement functions the game itself has:
`is_valid_placement` / `find_placement_position(w, h)` / `place_new_item(item)` /
`place_existing_item(item, x, y)` (calls `occupy_slots` without checking whether it can be placed) /
`occupy_slots` (`IndexError` when out of range) / `item.clear_current_slots()`.

A restored position does not necessarily fit (the grid's dimensions may differ per screen).
When it sticks out, it is safe to send it to
`find_placement_position` → `place_new_item` without recomputing the coordinates.
The background of an item's picture is painted in the rarity color (`InventoryItem.define_image_color(self, rarity)`).
The color of the name in the detail box is also decided by rarity (`ItemDetailBox.define_text_color(self, rarity)`).
Both can be called with `None` passed, without using `self` (read in world F on 2026-11-23. An unknown rarity gives `KeyError`).

| Rarity | Picture background | Name color |
| --- | --- | --- |
| common | (0.25, 0.25, 0.25) | (1, 1, 1, 1) |
| rare | (0.08, 0.24, 0.08) | (0.2, 0.6, 0.2, 1) |
| magical | (0.08, 0.16, 0.32) | (0.3, 0.4, 1, 1) |
| epic | (0.2, 0.08, 0.28) | (0.6, 0.3, 0.9, 1) |
| legendary | (0.32, 0.2, 0.08) | (0.8, 0.5, 0.2, 1) |
| mythic | (0.24, 0.04, 0.04) | (0.6, 0.1, 0.1, 1) |

The loader's `ui.rarity_fill(rarity)` / `ui.rarity_text_color(rarity)` call these two (the values above are used only when they cannot be called).

For items in the item panel, the background is not filled; instead 6 bands are stacked from the bottom edge in the picture-background color so that it fades (10px of band per 64px cell, with opacities 0.9, 0.72, 0.54, 0.36, 0.18 and 0 from the bottom).
On top of that, a 2px frame is drawn on all four sides in the same color (opacity 0.9). For an equipped item, a gold (0.7, 0.5, 0, opacity 0.6) 2px frame is further overlaid in `canvas.after` (an unequipped item has a transparent frame at the same position).
A 2x2 item also keeps the bands at 10px (the fade covers 60px from the bottom). The loader's `ui.paint_rarity(widget, rarity, mark=color)` draws the same form (only the band height is shrunk to fit the widget's width).

`toggle_twin_inventory_visibility` runs inside a Kivy property dispatch → Clock callback,
so if an exception occurs here it escapes to the app's loop and the whole game crashes.

#### 2.13.1 Shop lineup (`ShoppingStartManagerRemake`)

What is lined up in a shop is the owner's own belongings of that facility.
The trade screen merely places the two inventories of the owner and the player side by side, and
there is no stock dedicated to the shop.

```text
ShoppingStartManagerRemake.execute / .shopping_start_method_1
                          .set_item_from_world_data(shop_owner_instance, next_tier)
                          .generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier)
InstantaleApp.toggle_twin_inventory_window(left, right, left_label_text, situation, *args)
InstantaleApp.buy_item / sell_item / set_shop_price_for_owner / set_shop_price_for_player
InstantaleApp.normalize_shop_inventory_prices(shop_obtainer, player_obtainer)
```

- `execute` runs on a worker thread, and `toggle_twin_inventory_window`, which opens the trade screen, is sent to the main thread by the Clock (the lambda at `instantale.py:3208`).
  The main thread may run this before `execute` returns.
  If you touch the owner's inventory dictionary on the way out of `execute`, it conflicts with `normalize_shop_inventory_prices` (`instantale.py:2660`. It iterates the dictionary directly) and
  the whole game crashes with `RuntimeError: dictionary changed size during iteration` (real game. VERIFICATION.md §3.52).
  If you touch the inventory, do it just before `toggle_twin_inventory_window` (the same thread, before the dictionary is iterated)
- Between pressing `Trade` (`売買する`) and the trade window opening, there can be a wait for the shopkeeper's line to be generated (LLM).
  The choices in the meantime are the waiting display with four `.`, and the choices return after the window opens (once on 2026-10-06. A few seconds to a dozen or so seconds).
  When operating the window from a script, do not wait by time; touch it only after seeing that the window has opened (the state after `toggle_twin_inventory_window`)
- The owner's inventory is `npcs[<id>].inventory` in the save.
  In a real save, only 8 of 51 people had contents (only the owners of facilities that were opened as shops have contents)
- The lineup is made the first time it is opened and then remains as it is.
  No mechanism for replacing it was found.
  Items the player sold are also stacked into the owner's inventory by `sell_item`,
  so once the 24 cells are full, selling is no longer possible
- `next_tier` / `item_stock_tier` are the item's tier. An integer, which is
  passed to `get_area_quest_difficulty_for_tier(area, world, tier)` and
  turned into that land's quest difficulty (§2.13.1.2).
  How it is decided has not yet come out (measured at 1 point), so
  `312_` reuses the value the game passes without interpreting it
- If you empty the owner's inventory and then start trading, the game rebuilds the lineup through the same path as the first time
  (it holds in the real game. `cleared` → `restocked` 6 times at 4 shops, `WARN not refilled` 0 times)

##### 2.13.1.1 The lineup's tier is the difficulty of that land's quests (3 real-save worlds, 23 shops)

The `value` of the items lined up in a shop takes no number other than that land's quest difficulties.
Reading `world_data.json` directly and
matching all the facilities whose owner holds an inventory gave the following:

| World / land | Difficulty of that land's quests | Facility (tier) | `value` of the stock |
| --- | --- | --- | --- |
| World A, land 2 | 27 / 30 / 31 (all 3 completed) | general_store (standard) | 5,5,27,27,30,30,31,31,31 |
| ditto | ditto | medical_facility (basic) | 27,27,27,27,27,30,30,31 |
| ditto | ditto | specialty_shop (basic) | 27,27,27,27,30,30,30,30,31 |
| World A, land 3 | 48 / 54 / 55 (all 3 completed) | specialty_shop (advanced) | 48,48,48,54,54,54,54,54,55,55 |
| World B, land 1 | 5 / 10 / 12 (only 10 completed) | general_store (basic) | 5,5,5,10,10,10,10,12 |
| World B, land 4 | 17 / 18 / 21 | medical_facility (advanced) | 17,17,17,17,18,18,21 |
| World C, land 7 | 42 / 44 / 45 | general_store (advanced) | 42,44,44,44,44,44,45,45 |

- Of the 190 items, 186 have the same value as one of that land's 3 difficulties.
  The 4 outliers are concentrated in 2 shops (including the 5,5 in the table above),
  and all have a difficulty that the land does not have. They can be read as having entered through the path where items the player sold are stacked into the owner's inventory
  (the trade item above)
- Completed quests are also included in the population. In world A, areas 2 / 3 / 8
  all have `config['status'] == 'completed'` for the 3 quests, yet the stock is lined up with those difficulties
  (`include_completed=True` is the default of `get_quest_difficulties`)
- The facility's `tier` does not narrow the stock's tier to one. Even a `basic` shop has items of that land's highest difficulty.
  The values are just three words: `basic` (140) / `standard` (138) / `advanced` (36),
  and no others appeared when counting 1,244 facilities in 6 worlds
  (facilities with no owner, such as `entrance` / `ward` / `dungeon_location`, are `None`)
- The game-side entrances are `get_area_quest_difficulty_for_tier(area, world, tier)` and
  `get_quest_difficulties(area, world, include_completed=True)`

##### 2.13.1.2 The path that makes the lineup (measured. VERIFICATION_LOG.md §2.67)

It runs when a shop with an empty owner inventory is opened:

```text
generate_item_in_shopping(item_data, shop_owner_instance, item_stock_tier=2)
  get_area_quest_difficulty_for_tier(area, world, 2) -> 33
  get_weapon_spec(33) -> 145
  get_equipment_price(33) -> 1021
  get_item_skill_usefulness(33, 'common') -> 10
```

- `tier` is an integer (measured 2). It is not the facility's `basic` / `standard` / `advanced`.
  The returned 33 matches the third of the sequence `[35,34,33,…]` of `get_quest_difficulties`,
  but with a single measured point the formula is not settled
- There are two paths that make the lineup.
  In a shop that has a template (a table of lineups), `set_item_from_world_data` receives the tier and makes it,
  and neither `generate_item_in_shopping` nor `generate_item_from_dict` is passed through (VERIFICATION.md §3.114).
  In other shops `generate_item_in_shopping` makes it.
  The `tier:` record of `312_` appears only on the former path (tiers 1 and 2 have appeared)
- `generate_item_in_shopping` returns `None`.
  The item it made goes into the owner's inventory, not into the return value
  (the same form as `generate_enemy_instance_from_quest_dict`. §2.20)
- The difficulty passed here is the return value of `get_quest_difficulties`, so
  rewriting the run-time list (`app.world.quests`) moves the lineup's tier (§2.9.1)

> The one way to move a land's prices and lineup is the quest difficulty.
> `318_area_difficulty_growth` uses this to grow a town without touching the stock or crafting.
> It starts to take effect only after the lineup is replaced, so it makes sense as a pair with `312_shop_restock`.

##### 2.13.1.3 Every time a shop is opened, sold items are rebuilt (measured. VERIFICATION.md §3.52)

A facility holds the lineup's template in `Facility.config['goods']`
(`stock_tier` and `stock_update_date` are in the same `config`. Some items exist only on the save side).
When the shop is opened, one item that is in the template but not held by the owner is rebuilt and put on the shelf:

```text
品の誕生: id=<n> '<店主名>の予備のランプ' 主=<店主名>(<id>) {'item_detail': 'tool', '買価': <n>}
  呼び出し元: ShoppingStartManagerRemake.shopping_start_method_1 (instantale.py:3159)
           <- ShoppingStartManagerRemake.execute (instantale.py:3281)
```

- The game itself does both the making and the numbering (`index['item']` advances). The key is only a number without `item_` attached
- It runs when the shop is opened. The buy operation is merely `InventoryItem.change_inventory` moving the item from seller to buyer, and no item is born.
  Money moves not at the moment the item is dropped but when the confirmation button that appears is pressed (`227_` version 4. One buy and one sell on 2026-10-04):
  `buy_item` (`new_hud.py:1017`. Not `InstantaleApp.buy_item`) → `Item.buy` (money decreases) → `change_inventory`.
  Selling is `sell_item` (`new_hud.py:1055`) → `Item.sell` → `change_inventory`. Both are called from the button's `on_touch_down`. `Item.sell` moves only the gold, and the item's `obtainer` changes in the `change_inventory` that follows (`Item.buy` also changes `obtainer` inside).
  Even if you right-click a shop item, the game makes an `ItemPopupMenu` (its only button is `Discard` (`捨てる`)) but gives it no parent, so it does not appear on screen (§2.13.3)
- The template does not decrease when you buy, and `stock_update_date` does not move either
- The confirmation window appears at the moment the item is dropped (`InventoryItem.on_touch_up`), in the same parent as the item (the window's `FloatLayout`).
  Its contents are a `Label` `品名:額G` (item name:amount G) and a `Button` `Sell` (`売る`) (when buying, the buying side's wording) and `Cancel` (`キャンセル`) (second real-game run. One sell).
  The names around trading (the list from `227_` version 4. The contents cannot be read):

  ```text
  InventoryItem(Button): buy_item(self, instance) / sell_item(self, instance) / cancel_buy_item(self, instance)
                         _has_pending_trade() / _remove_trade_window() / _clear_trade_state()
                         cancel_trade_confirmation() / cancel_active_trade_confirmation() (no arguments)
  ConfirmationWindow(FloatLayout)(title_text, button_1_text, button_2_text)
  ConfirmationModalView(ModalView)(title_text, button_1_text, button_2_text)
  InstanTaleHUD: popup_confirmation_modalview(*args) / toggle_confirm_window_visibility(instance, value, target_window)
  Item: buy(self) / sell(self)
  ```

  The trade confirmation window is a `ConfirmationWindow` that the game builds in the frame after the item is dropped (directly under it a `FloatLayout` and a `Label` `品名:額G`, and under the `FloatLayout` the `Button`s `Buy` (`買う`) and `Cancel` (`キャンセル`). The buttons work on `on_press`). It is not yet shown inside the call that did the drop. If a MOD makes the same class itself and adds it to the same parent as the item, the buttons inside stay 40×24 rather than lining up and do not appear on screen (real game with `336_`. The game seems to show this window by a different procedure, but this was not measured). `ConfirmationModalView` can be opened, but its buttons are larger than the trade confirmation and the ModalView's overlay darkens the background. You can reuse a window the game showed by replacing its wording (the steal confirmation of `336_`)
- How it closes when the outside of the window is pressed (arguments recorded in the real game on 2026-10-04): `InstanTaleHUD._on_backdrop_touch(instance, touch)` calls `turnoff_window_visibility(instance, the window's visibility dictionary)` (for the trade window it is `hud.visible_twin_inventory_data` itself. `{'TorF': True, 'situation': 'shop', …}`), then does the cleanup with `hud.on_backdrop_callback()` (= `app.on_close_window`). If the cleanup is not called, the window disappears but `is_popup_window_opened` remains. The cleanup restores `app.buttons_backup_for_shopping` (the choices from when the window was opened), so if you start a battle with the window open and close it later, the battle buttons are replaced by the shop's choices.
  `on_backdrop_callback` is the `app.on_close_window` (a bound method) from when the HUD was made, so for a HUD made before injection it does not pass through the wrapper of `InstantaleApp.on_close_window` (real game, 2026-11-03. In a launch with `relaunch.sh`, the wrapper was on the class but what the HUD calls was still the original function). To catch the closing, wrap `InstanTaleHUD.turnoff_window_visibility`, which the HUD looks up on the spot
- Even a facility that is not a shop can open a trade window with `toggle_twin_inventory_window(partner, protagonist, heading, 'shop')` (2026-10-05, the stolen-goods buyer of `336_`. The partner is the owner of the underground office, and the inventory is empty).
  The drag, the confirmation window, the payment of `Item.sell` and "Sold <item>." (`〈品〉を売却した。`) run as the game does, and the sold item is stacked into the partner's inventory.
  Prices are set before opening with `normalize_shop_inventory_prices(partner, protagonist)`.
  The heading shows only short words (when I passed the owner's name, only the last 2 characters appeared).
  With this way of opening, the cleanup on closing did not restore the choices (in a run where I put the office's 6 choices in `buttons_backup_for_shopping` and opened with the choices narrowed to 2, they stayed at 2 after closing).
  The game's `set_buttons_to_normal` worked to restore them (it rebuilds the choices of the facility you are in, and the notification to rebuild MOD choices also goes through).
  Even while the window is open, the game redraws the choices when you sell. If the right panel (§2.2) was open before opening, the redraw brings back only the right panel on top of the window (the left panel stays hidden).
  The list drawn to the screen (`to_display_buttons`) is not rebuilt until it goes through `refresh_choice_buttons`, and when only `app.buttons` was reduced, the redraw drew at the positions of the previous list
- The form of the battle buttons: `Attack` (`攻撃`) = `PhaseSpec('BattlePhaseManager', ('攻撃',))`, `Skill / Guard` (`スキル・防御`) = `SkillChoicePhaseManager()`, `Speak` (`発言する`) = `UtteranceChoiceInBattleManager()`, `Escape` (`逃げる`) = `BattlePhaseManager('逃げる')` (the record of `206_` and the real game when I restored from the mix-up above)
- Equipment is not rebuilt. 7 items measured:

| `item_type` / `item_detail` | Rebuilt |
| --- | --- |
| `weapon` / `small_weapon` | No |
| `wearable` / `body_armor` | No |
| `wearable` / `accessory` | No (stayed missing across 4 visits) |
| `healing_item` / `food`, `drink`, `potion`, `medicine` | Yes |
| `utility` / `tool` | Yes |

  `material` and `utility` / `document` are not measured.
- A rebuilt item is lined up with the values of the game without MODs. `129_` / `134_` / `405_` look only at the return value of the generation entrance,
  so they do not affect items on this path that go directly into the inventory (they are re-applied by the on-sight processing the next time it is opened)

> Only healing items can be bought as many times as you like, and the stock never runs out.
> The "do not let bought items be rebuilt" setting of `312_shop_restock` (default ON) removes the amount that increased in that visit before the window is built.

##### 2.13.1.4 Haggling directly rewrites an item's price (measured. VERIFICATION.md §3.121)

While the trade window is open, the input field becomes haggling (`ShoppingNegotiateManager.execute(choice_text)` → `shopping_negotiate_method` → the LLM's `shopping_negotiator`).
It becomes haggling when the input field's destination `app.function_correspond_to_input` (a `PhaseSpec`) is `ShoppingNegotiateManager` (real game, 2026-11-03).
The game's shop `Trade` swaps it when opening the window (the original destination is saved in `app.input_backup_for_shopping`). Closing the window does not restore it, and it returns to `FreeInputStart` at the next scene (such as `Leave` (`出る`)).
In a window opened by calling `toggle_twin_inventory_window` directly, it is not swapped, and input flows to free action (the stolen-goods buyer of `336_` swaps it itself from version 5 and restores it when closed).
The same `Trade` also sets `in_shopping`, but the game does not read it (§2.6).
`ShoppingNegotiateManager` looks up the partner by the owner of the facility you are in (`Facility.owner`. A string id). In a facility where I put a numeric id, the thread died with `KeyError` (an error from rewriting the facility in a test).
The price passed to the LLM is the price in the `attributes` at that time (for a shop's item `価格` (Price), and for a carried item `参考買取価格` (Reference Purchase Price)). A price written by a pricing MOD is passed as it is.
`player_attempt` is one of `bargaining` / `inspect_item` / `availability_inquiry` / null, and for haggling it returns `trade_direction` (`player_buys` / `player_sells`), `target_item`, `decision` and `new_offer`.

- The game writes `new_offer` directly into the item's `attributes`. On the buying side it is the shop item's `買価` (Buy Price), and on the selling side it is the carried item's `売価` (Sell Price). It writes it even when `decision` is `counter` (the shopkeeper's counteroffer)
- It writes inside `execute` and does not pass through the price points (`set_shop_price_for_*` / `normalize_shop_inventory_prices`). Saving also runs in the same processing
- When you try to sell an uninspected item, it first inspects with `inspect_item` and adds it to `app.inspected_item_ids`. The price is returned in the request after the inspection
- A price written to a shop item's `買価` stays in the save even if the window is closed, you leave the shop or you reload. It is not re-applied even if you reopen the shop window
- A price written to a carried item's `売価` is re-applied by the game the next time the trade window is opened (`set_shop_price_for_player`). Haggling on the selling side lasts only until that window is closed
- The trade confirmation display and the amount that moves follow that price. When the owner changes, the game re-applies the price with the new owner's key (inside `buy_item` / `sell_item`. It does not pass through the price points)

##### 2.13.1.5 What the item-making entrances return is not an item (measured. VERIFICATION.md §3.121)

Measured by calling the entrances directly in world F on 2026-11-03 (the items made were removed and restored):

| Entrance | Return value | Where the item goes |
| --- | --- | --- |
| `generate_item_from_item_data(item_name, description, item_type, item_sub_type, value, item_appearance, rarity, obtainer)` | `(Item, key)` (for example `(<Item>, 'item_91307')`). In the record of `410_` too, all 422 were tuples | `obtainer`'s inventory (the same key) |
| `generate_item_from_dict(item_dict, item_id, obtainer)` | None | `obtainer`'s inventory (the `item_id` passed) |
| `generate_item_from_ready_made_data(obtainer, item_data, *args)` | Not measured | |

- An item made with `generate_item_from_item_data` has no `買価` / `売価` whether made for the protagonist or for a shop owner. The game attaches the price at the price points (`set_shop_price_for_*` / `normalize_shop_inventory_prices`)
- An item made with `generate_item_from_dict` keeps the price in the dictionary passed (an item rebuilt on load has the save's price)
- If you read the return value as an item as it is, it does nothing and falls through. The way to take it out is `items.made_item` in TECH.md §5.7

##### A shop owner's `job` matches the facility type

Matching all 67 facilities that have an owner in the real saves gave:

| | |
| --- | --- |
| `job` matches `facility_type` | 66 |
| Mismatch | Only 1 (the owner of a `general_store` had `job='other'`) |

The one that mismatched was a shop added with the save editor.
But that was not the cause of trading failing to open.
Simply fixing it to `general_store` did not change the symptom,
and it opened only after the raw data was aligned (§2.28).
I have not tried leaving `job` as `other` and aligning only the raw data, so
I cannot go as far as saying it is "unrelated".
The value of `job` uses the same words as `facility_type`
(`inn` / `general_store` / `specialty_shop` / `blacksmith` /
`medical_facility` / `administrative_office` / `underworld_office` / `guild`).

> A MOD that makes an NPC a shop owner should match `job` to the facility type.
> There is no reason not to, and the form the game makes is aligned that way in 66 cases.
> The 13 people who had a lineup (= NPCs that have been opened as a shop) all had a shop-type `job` too.

##### 2.13.1.6 Making goods does not check the free cells on the shelf (actual saves of 6 worlds)

On 2026-12-12, the width × height of the goods in the keepers' belongings were summed and counted:

- Goods have no position (`grid_pos`) when they are made, and are placed in free cells of the shelf (4×6) when the trade screen is opened
- The process that makes goods (`generate_item_in_shopping`) does not check the free cells on the shelf, so 7 shops had a total of more than 24 cells (33 cells at most).
  3 of them went over with the first lineup, and all of them are `340_` blacksmiths (with many 2×2 armors and 1×3 / 1×4 weapons).
  The other 4 grew with the goods added after each trade (some shops went from 8–9 goods to 26–33)
- Goods the hero sold are also stacked on the shelf, but the game stops selling when it is full, so these stopped at 24 cells
- Goods that do not fit stay in the belongings without a position.
  The game makes no widget for them on the trade screen (the actual game on 2026-12-12: two goods without a position were added and the screen opened), so they are not shown and cannot be bought or sold
- One way they grow is the re-making of sold goods (§2.13.1.3).
  This path goes through neither the item-making entrances (`generate_item_in_shopping` / `generate_item_from_*`) nor `set_item_from_world_data`; it builds the items directly inside `shopping_start_method_1` (the keys are bare numbers).
  2 of the 4 shops that grew after each trade had goods whose keys are bare numbers (in the other 2, the keys of the added goods have `item_`, so they went through the item-making entrances)
- Goods without a position are placed after the goods with a position, in the order of the belongings, in the first cell where the top edge of the item fits, looking from the top row and from the left within a row.
  Of the 59 shops with no trace of trades and where every item has a position, 58 matched this order at every position (the 1 that did not has scattered positions, and reads as a shop made by hand)

> The fix is in `152_fix_small_bugs`, which marks the goods built during the trade process and the goods from the item-making entrances, and just before the trade screen opens, tries placing them on the shelf.
> If some goods do not fit, it looks for an arrangement where all of them fit and writes their positions; if they still do not fit, it removes as few marked goods from the belongings as possible (VERIFICATION.md §3.158).
> `930_trade_overhaul` shows the goods of shelves that overflowed before the fix in columns added to the right of the grid.

#### 2.13.2 Item pricing

Classification has two levels. The coarser is `item_type`, and the finer is `item_detail` inside `attributes`.

```text
scripts.items:Item.__init__(self, name, item_type, attributes, description,
                            value, size, image_src, rarity, skill, obtainer,
                            id, grid_pos=None, upgrade_level=0)
```

| Item | Value | Where it is known from |
| --- | --- | --- |
| `item_type` | 6 kinds: `weapon` / `wearable` / `healing_item` / `consumable` / `utility` / `material` | The structured-output schema for generating shop lineups |
| `attributes["item_detail"]` | 32 kinds, such as `small_weapon` `body_armor` `magical_material` … | The `sub_type` of the same schema and the folder names under `Assets\images\item_candidates_dark\` |
| `rarity` | 6 levels: `common` / `rare` / `magical` / `epic` / `legendary` / `mythic` | The same schema |
| `value` | A value tier of 1 to 70 | The same schema (it says "the minimum is 1 and the maximum is 70") |

> The spellings of `sub_type` and `item_detail` do not match (`weapon/small` is `small_weapon`,
> and `herb` is `plant`). If you use one as a table key, take `item_detail` (this is what is written on the item).

The item's image is built from the key returned by `get_similar_embedding_id(appearance text, item_sub_type)` as
`Assets/images/item_candidates_dark/` + item kind + `/` + key + `.png` (from the order of the exe's constants),
and goes into `image_src` as this relative path as it is.
The image dimensions are matched to the item's cell count: weapons are small 32x32, medium 32x64, large 32x96 and long 32x128 (vertical),
`body_armor` and `shield` are 64x64, and most others are 32x32.
`item_candidates` is a bright version with the same numbers and the same count as `_dark`, and only the `_dark` one appears in the exe's constants.
Almost all the materials are medieval-fantasy images, and there are no guns, Japanese-style, modern or SF items (`128_` adds them. VERIFICATION.md §3.26).

The appearance text (`item_appearance`) is a single English sentence the LLM writes together with the item name and description, and it is the only thing used to choose the image (the description is not used).
The embedding model is for English, so every Japanese appearance text becomes the same vector and an image unrelated to the item gets attached.
The prompts for shop lineups, quests and creation instruct "a short English sentence, as an image generation prompt", and none of the more than 1,500 appearance texts in the records was Japanese.
Event judgment (`field_event_evaluator` / `quest_referee_event_resolve`) hands over items with the effect `get_item` but gives no instruction on how to write the appearance text, and it comes back in Japanese like the body text (12 of 12 records. 2026-10-17).

Food mostly goes under `healing_item` rather than `consumable`.
On 2026-10-10 I counted all the belongings (98 items) of everyone in world F:

| `item_type` | Items | `item_detail` |
| --- | --- | --- |
| `healing_item` | 32 | food 8 / potion 8 / plant 7 / drink 5 / medicine 4 |
| `wearable` | 26 | body_armor 18 / clothing 6 / accessory 2 |
| `weapon` | 25 | small_weapon 11 / medium_weapon 10 / long_weapon 2 / large_weapon 2 |
| `material` | 7 | one each of metal, treasure, creature_part, liquid_material, scrap and relic |
| `utility` | 6 | tool 4 / document 2 |
| `consumable` | 2 | food 2 |

To separate "food" from "medicine", look as far as `item_detail` (food / drink) (the price categories of `338_`).

`consumable` food, drink and medicine come from shop lineups, characters' belongings and crafting alike (I counted all 7 saves on 2026-10-19. Most are from shop lineups).
The crafting type (`item_craft_generator`) also has both `HealingItem` and `Consumable`, and the LLM chooses which.
`consumable` items do not have `回復` (Heal) and `疲労負荷` (Fatigue) written (only items rebuilt by `134_` have them).
The right-click `Consume` (`消費`) appears only for `healing_item` (there is no `consumable` in `new_hud`'s constants. In the real game too it appeared only on an item that was changed to `healing_item`), so there is no way to use a `consumable` item.
`409_` changes it to `healing_item` (VERIFICATION.md §3.104).

`value` matches the difficulty of the quest where the item appeared (all 21 kinds in the real saves
correspond to that world's `quests[*].difficulty` or to the difficulty of a deeper land).
The ones that return this tier are `get_equipment_price(quest_difficulty)` / `get_heal_item_price` /
`get_other_item_price`, and it is not gold.
What converts to gold is `get_item_base_price` and `get_randomized_item_price`.

##### A weapon's attack comes from the difficulty (`get_weapon_spec`)

A weapon's `攻撃力` (Attack) is made by `get_weapon_spec(difficulty)` (the lineup path of §2.13.1.2).
The median per difficulty band, over the 108 calls left in the logs of `221_` / `225_`:

| Difficulty | 4 | 7.5 | 16.5 | 27.5 | 34 | 45 | 55 | 63 | 76 | 81.5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `攻撃力` | 26 | 38.5 | 76.5 | 117 | 151 | 203 | 237 | 271 | 327.5 | 314.5 |

- Even at the same difficulty it scatters by about 10% (292 to 353 in the 9 cases at difficulty 76)
- Up to 76 it grows almost straight (around 4.3 per 1). The 4 cases at 77 to 85 are 300 to 336, not stronger than 76
- The difficulty passed goes beyond 70 (observed up to 85). The schema's "1 to 70" is an explanation of the scale shown to the LLM, not a value the game's function clamps to.
  The domain of the price functions is 0..76 (the scan of `get_npc_employ_price` in §3), and the default upper limit of difficulty in `318_` is matched to this.
  `get_weapon_spec` returned a value even at 85
- Armor's `防御力` (Defense) is also made from the same function. In the blacksmith's lineup on 11-03, the `link` of `243_` version 3 showed
  `body_armor value=86 防御力 359 ← get_weapon_spec(86)=359` and `headgear value=83 防御力 341 ← get_weapon_spec(83)=341`
  (for weapons too, at the same time, `long_weapon value=85 攻撃力 363 ← get_weapon_spec(85)=363`. This is with `923_beyond_76` installed, so the part above 76 is the value that 923 extended)
- The return value of the item-making entrance `generate_item_from_item_data` is a tuple `(Item, str)`, and `generate_item_from_dict` returns None (the `link_result` of `243_`).
  A wrapper that reads the entrance's return value as an item picks up nothing. The item is picked up in `Item.__init__` between the entrances (`410_` / `243_` version 3)

##### Prices are written in `attributes`

`買価` (Buy Price) and `売価` (Sell Price) are exclusive, and only one of them is written (no exceptions in 151 items in real saves).
A shop's items have `買価`, and the player's items shown on the trade screen have `売価`.
The description panel (§2.14) also reads here to draw.

The order in `attributes` is `item_detail` → ability values → price.
The ability values differ by kind (`weapon` = `攻撃力` / `wearable` = `防御力` /
`healing_item` = `回復` and `疲労負荷` / none for the others).

##### The numbers of a healing item are decided by `value` alone

`回復` (Heal) is `get_heal_spec(value)` (the correspondence table of `221_`):

| `value` | 3 | 6 | 18 | 26 | 48 | 49 | 50 | 52 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `回復` | 9 | 13 | 59 | 115 | 204 | 211 | 237 | 237 |

`疲労負荷` (Fatigue) can be read as `get_heal_physical_integrity_barden(value)` but has not been measured.
In real items, over the whole range `value` 3 to 52 only 9 to 11 was observed (20 entries in the log of `208_`).
The stamina cap is 10 at level 1 (§2.19), so early on a single healing item uses up the stamina (paying 11 for a Heal of 9).
The subdivisions of `healing_item` are 5: `food` / `drink` / `herb` / `medicine` / `potion`
(the schema for generating shop lineups. `consumable` adds `scroll` to these. In an item's `item_detail`, `herb` is `plant`).

##### What happens when it is used (measured with `226_`. 5 uses)

```text
ItemPopupMenu.on_consume_item          right-click "Consume"
  Item.consume                         the item-side entrance
    (the game decides usable)          physical_integrity >= Fatigue
    ItemConsumeManager.consume_item(item_instance, usable)   runs on a separate thread
```

- `usable` true: `physical_integrity` decreases by the `疲労負荷` amount → `回復` is added to HP →
  one is removed from the inventory → `add_text("…を消費した。HPを N だけ回復した。")` (consumed it; recovered N HP).
  N is the value read from `attributes["回復"]` at the time of use (not fixed at generation)
- `usable` false: only `add_text("駄目だ...体がもたない。")` (No good... my body can't take it.). The item does not decrease
- After the item is removed, `save_game` runs before `consume_item` returns.
  Changing the character's values after it returns leaves a save where only the item is gone (`134_`).
- The text comes out at the start of `consume_item`'s worker thread, and the item is removed about 1 second later.
  The main thread's `ItemConsumeManager.execute` has not returned during that time (if you count without separating the threads, it looks like the text on the `execute` side)
- `max_hp` / `update_max_hp` / `update_max_physical_integrity` do not run in the meantime (the max HP moves at a different point)
- `on_use_item` / `ItemUseManager` is not passed through for healing items (it is the entrance for a different kind)
- `usable` is not among the popup's items (what `ItemPopupMenu` holds is `item`, two buttons and `canvas`)

##### Rarity does not affect the price

Actual amounts picked from real saves:

| Item | `value` | Ability value | Buy price | Sell price |
| --- | --- | --- | --- | --- |
| Dagger, common | 3 | Attack 23 | 72 | - |
| Dagger, common | 20 | Attack 96 | 463 | - |
| Dagger, magical | 48 | Attack 245 | 1,831 | - |
| Magic material, magical | 24 | - | 128 | - |
| Magic material, mythic | 24 | - | - | 19 |
| Treasure, mythic | 66 | - | - | 102 |

- The buy price hardly moves with rarity (a magic material with the same `value` of 24 is 128 as magical and 19 as mythic)
- The sell price is almost the same number as `value` (for items with no ability value, `sell price ≒ value × 0.8 to 1.0`). About one sixth of the buy price
- The buy price curves upward against the ability value (attack 23 → 72 is 3.1 times, and 245 → 1,831 is 7.5 times)

##### A guide to prices

The innkeeper's line (from the log of real play) states this world's prices:
`簡易寝台なら10G、個室なら100G、…高級個室も1000G` (Simple Bed is 10G, Private Room is 100G, ... Luxury Room is also 1000G) (a long stay in units of 3 months, paid in advance).
For comparison, hiring an NPC is 5,045G at difficulty 76.
There is a gap such that two Luxury Rooms at the inn are closer to the upper end of an item's buy price (in the 2,000G range).

#### 2.13.3 Equipment and equipment slots

What was confirmed while building `333_equipment_slots` (VERIFICATION.md §3.70).

- The game reads only two equipment keys in `equipments`: `weapon` and `wearable`. In the save they look like
  `{"wearable": "item_2", "weapon": "item_0"}` (id strings), and at runtime they are `Item` objects.
  The writer is `ItemPopupMenu`; `Item.equip()` does not write them
- A companion's `equipments` always becomes `{}` in the save, whatever you put in. It makes no difference whether you use id strings or real `Item` objects,
  while the items in `inventory` do stay in the save (both were measured in the real game with `407_`. After saving, the runtime
  `equipments` was still there and `408_` could read it). The companions that `333_` writes with strings also came out as `{}` in the save.
  Companion equipment survives a load only when `333_` rebuilds it from its own saved data (`state\equipment_slots\`)
- The equipment type is `attributes['item_detail']` (`weapon`: `small_weapon` / `medium_weapon` /
  `long_weapon` / `large_weapon` / `throwable`; `wearable`: `shield` / `clothing` /
  `body_armor` / `accessory` / `legwear` / `leg_armor` / `gauntlets` / `headgear`).
  `Item` has no `sub_type` attribute; the values of `ITEM_TYPE_SUBTYPES` are stored here
  (`leg_armor` and `legwear` both exist in `Data\item_embeddings\`)
- `ItemEquipManager` / `ItemUnequipManager` are created only once, at load time (from the `223_` records: `__init__` runs
  right after the load), and `execute` is called through the reference bound at that time. So wrapping `execute` as a class attribute
  does not reach calls from the popup. `execute` runs on a worker thread and closes the inventory window.
  `equip_item` / `unequip_item` update the HUD's Atk/Def
- The game's unequip unconditionally deletes the slot for the item type it was given (`equipments[item_type]`).
  Even if you unequip an item other than the equipped one, the slot for that type disappears
- The game shows no popup for items on the companion side (the same goes for shop items). It only creates an `ItemPopupMenu` and gives it no parent
- `InventoryGrid(cols, rows, item_dict, obtainer, ...)` is a `GridLayout` whose only children are the cells (`InventorySlot`).
  The items (`InventoryItem`) are placed on the grid's parent (the window's `FloatLayout`)
  and are not laid out from `item_dict` (the HUD toggle does that). Making an item a child raises `GridLayoutException`
- `InventoryGrid.place_existing_item(widget)` places the item at `widget.item_instance.grid_pos = [x, y from the bottom]`
  (it does not look at the widget's coordinates; if you place in the same frame, the cell positions do not exist yet).
  The `grid_y` of `is_valid_placement(grid_x, grid_y, w, h)` also counts from the bottom.
  The index into `current_slots` is `grid_y * cols + grid_x`. With 64px cells and 1px gaps, an item's position is a fixed unit of grid.x + column × 65
  (it does not follow changes to the size of `InventorySlot` or to the grid's `size`)
- `InventoryItem.on_touch_up`: first it pre-checks with `is_valid_placement` on the grid it was dropped on (new_hud.py:924).
  If that fails it does not call `try_place_item` and returns the item to its original position. If it passes, it runs `target.try_place_item(self, pos)` (:961), then
  `self.change_inventory(target)` (:962) whether or not placement was accepted. On the way it goes through `ItemUnequipManager.unequip_item` and
  `ItemEquipManager.equip_item`. `change_inventory` deletes the key from the source `item_dict` and puts it into the destination
  (a KeyError if it was not in the source). After a rejected drop, stray keys such as `healing_item` can remain in `equipments`
- `InventoryItem.get_all_inventories()` collects every `InventoryGrid` inside the HUD's `FloatLayout`
  (including the ones a MOD added)
- The game sometimes calls `save_game` while it is iterating over the inventory dictionary (partway through building the loot window)
- The choice buttons on the right are `hud.right_buttons` (the container is `right_button_layout`). When the inventory window opens, the game
  shrinks the left `button_layout` to 0×0 and sets the right `right_button_layout.opacity` to 0, but the buttons are still drawn as they were
- The ability bar at the top of the screen is the single string `InstanTaleHUD.status_texts` (`Atk:432(+500)`). The part in parentheses is the equipment value,
  and fixing the `value` of `update_status_texts(instance, value)` redraws it (the same entry point as `130_`).
  The watch callback is called only when the string changes
- Battle numbers are computed inside `resolve_battle_effect` with `get_instant_damage(base points, defense)`. For damage to allies, the defense is
  the armor's defense as is; for damage to enemies, the defense is the value of the immediately preceding `get_npc_defense()` (§2.10.2).
  The player's firepower is `get_base_damage_value(ability, weapon attack)`, and only the player's own actions go through it.
  Both are module functions of `scripts.functions`, so wrappers take effect
- The defense for a companion taking damage is `get_npc_defense(that companion)` (a value derived from their own level. With 3 companions it differs by person, such as 255, 294 and 298, and rises as days pass).
  Only the protagonist is given the armor's defense. Inside `resolve_allies`, `get_npc_defense` is called for each companion
  (from the `222_` records, 160 hits on companions). A companion's attack does not go through `get_base_damage_value`

#### 2.13.4 Equipment upgrades (the blacksmith. Measured with `249_probe_reinforcement`)

On 2026-11-28, at the blacksmith in world F, I upgraded three weapons (2 rare, 1 mythic) and one armor (common), and placed one healing item ([§3.142](../verification/3.142.md)).

Flow:

| Stage | What happens |
| --- | --- |
| Entry | The facility choice `装備の強化` (Equipment Upgrade) only starts a conversation with the owner. The conversation choice `装備の強化を` (Upgrade Gear) is `EquipmentReinforcementStart`, which opens the upgrade window (one save at the opening stage) |
| Window | On the left is the inventory (only the protagonist's item dictionary), on the right is a 4×4 `強化` (Enhance) area, and at the bottom is the price button. The parts are `hud.reinforcement_inventory_layout` / `reinforcement_inventory` (the grid on the inventory side) / `reinforcement_inventory_button` |
| Price | Each time you place or remove an item in the area, `try_place_item` calls `InstantaleApp.get_upgrade_equipment_price`. It returns None; the amount is written to `app.equipment_upgrade_price` and becomes the button text |
| Upgrade | The button runs `InstantaleApp.reinforce_equipment` → `EquipmentReinforcementManager.execute` → `method_1` (a separate thread). It deducts the money, rewrites the item, recalculates the price, and saves. The days do not advance |

What one step does (the same shape in every case):

- `upgrade_level` goes up by 1, and `value` goes up by 1
- `攻撃力` (Attack, weapons) and `防御力` (Defense, armor) are **redrawn** as `get_weapon_spec(new value)` × the rarity multiplier. They are not added to the previous value
- The multipliers come from the sequence of constants in the exe (`1.05 / 1.1 / 1.2 / 1.33 / 1.44` after `common` … `mythic`). The measurements were common 1.0, rare 1.05 and mythic 1.44 (matching at every one of the 5 steps). magical 1.1, epic 1.2 and legendary 1.33 are inferred from the sequence
- `get_weapon_spec` scatters by about 10% even for the same value (§2.13.2), so some steps make the item weaker. All three items raised to step 5 dropped at least once (the rare pistol at step 4, 164 → 151; the mythic sword at step 5, 520 → 455; the common armor at step 1, 240 → 212, and at step 4, 240 → 228)
- Even a throwing weapon with no `攻撃力` field gets one (145 on the rare Molotov cocktail)
- The `売価` (Sell Price) / `買価` (Buy Price) in `attributes` disappear. I have not checked whether the shop screen sets them again
- The cap is 5 steps. The 6th try gives `これ以上の強化はできない。` (It can't be upgraded any further.), and neither the money nor the item changes
- `value` goes past 76 (the mythic's 76 rose to 81. The price function did not raise a KeyError either)
- The name, rarity, skills and ability modifiers (such as `器用: +4`) do not change

Price:

- `get_equipment_price(current value)` × 0.9. Rarity, type and step count do not matter (this is the next amount shown after an upgrade; across 15 steps of rare, mythic and common, the ratio was 0.900 every time)
- With two or more items in the area, the price is their sum (a rare 5-step pistol 1053 and a mythic sword 4182 make 5235). Only the first item in the area is upgraded, and if it is already at step 5 nothing happens
- A price is still shown for an item that has reached step 5

Things that cannot be upgraded:

- Placing a healing item gives a price of 0G, and pressing the button does nothing (`これは強化できない。` (This can't be upgraded.) did not appear either. I have not confirmed where that message appears)
- The inventory side shows only the protagonist's items, so a companion's items cannot be placed. Equipped items do not appear either (if `333_` is installed, items in the equipment slots are held separately, so unequip one first to upgrade it. See "Known quirks" in `333_`'s DOC.md)
- `EquipmentReinforcementManager.calculate_modification(item_type, item_price)` was not called during an upgrade (the function of the same name for crafting is in §2.14.2). `DisplayWeaponEnchantmentChoice` did not appear either

### 2.14 Item detail box

The `ItemDetailBox` shown on hover (measured with window=2560x1387):

```text
ItemDetailBox      size=[333, 500]  size_hint=(None, None)      ← the whole box is fixed
  name_label       height=50   text_size=[316,  50]  pos_hint={'center_x':.5,'top':0.95}
  attributes_label height=225  text_size=[316, 225]  pos_hint={'center_x':.5,'top':0.85}
  desc_label       height=150  text_size=[300, 150]  pos_hint={'center_x':.5,'top':0.40}
                   font_size=27  halign=center  valign=top  max_lines=0
```

- `max_lines=0` means unlimited, so the text is cut off by the height of `text_size`, not by a line limit.
  At 300px wide and `font_size=27` that is 24 half-width characters per line, and 150px gives 3 lines = only 72 characters get drawn
- The children's positions follow the box's height through the `top` fractions of `pos_hint`.
  If you stretch the box, the contents rearrange themselves, so there is no need to recalculate each coordinate
- Converting the fractions to real sizes gives `top margin 25 + 50 + 225 + 150 + bottom margin 50 = 500`.
  The gaps between labels are 0, and the visible margins are held by the labels inside their own heights
- The box is rebuilt on every hover.
  At the time of `update_content` the box's `pos` is already set, but the children have never been laid out.
  Do not read a design from absolute coordinates before layout (work out the margins from the `pos_hint` fractions and the box height)
- The box is placed with its top edge fixed. When you change the height, keep the top edge and stretch downward
- The box has no `pos_hint`; something sets its position directly after `update_content`.
  If you want to keep a stretched box on the screen, do it on the next frame

**How to measure the height the text needs**: set `text_size` to `(original width, None)` and call `texture_update()`;
the wrapped result appears in `texture_size[1]`. Do not choose the width yourself; use the game's value as it is.

#### 2.14.1 The item list for free input (`ToolListPopup`)

The list opened by the icons at the lower left of the input field (`press_item_icon` / `press_skill_icon`).
When you choose an entry, `select_item_to_action_input(btn)` inserts it into the input field.

```text
scripts.hud.new_hud:ToolListPopup(callback, tool_text_list=[...])
    bases = [GridLayout]                     ← can have columns

cols=1  rows=None  spacing=[0,0]  padding=[0,0,0,0]
size_hint=[1,1]  pos=(0,0)  size=[926.64, 78.75]   ← the same size as the parent (the input field's strip)
minimum_height=1026                                 ← the height the contents ask for
18 rows  173x57  bottom edge of rows y=0 → top edge y=1026        ← they are laid out beyond the box
```

- It derives from `GridLayout`, so raising `cols` should make it wrap, but setting `cols=2` changed nothing visible.
  With `size_hint=[1,1]` the box is only 78.75 tall, yet the rows are laid out from 0 to 1026,
  which means this grid does not decide the rows' positions.
  To make columns, set `cols`, remove `rows`, make the box as tall as its contents,
  and if it still does not wrap, set the rows' positions yourself (`115_`)
- The list's width (926.6) is far wider than a row's width (175), so 2 to 4 columns fit
- The list is stacked upward from the input field as its bottom edge, so as the item count grows it pokes through the top of the screen
  (it is not a Kivy `DropDown`, so no automatic shrinking applies either)
- Right after it opens, you can read dimensions from before layout has run.
  There is also a moment when the rows are already laid out while the container's rectangle is still `(0, 0, 926.6, 78.75)`.
  Judge whether it is built by the rows' positions and heights (if you condition on the container's rectangle, it never holds)

#### 2.14.2 The crafting screen (`craft_inventory_*`)

Three grids (inventory, materials, output), with the arrow between them and the `作成` (Craft) button.

```text
hud.craft_inventory_layout                  the whole window
hud.craft_inventory_generate_button         "Craft". Has a border
hud.craft_inventory_generate_arrow_label    "→"
```

| | |
| --- | --- |
| Open/close | `InstanTaleHUD.toggle_craft_inventory_visibility` / `InstantaleApp.toggle_craft_inventory_window` |
| Button binding | `InstanTaleHUD.set_craft_generate_button_callback(callback_function)` |
| Generation | `craft_generate_item` → `ItemCraftManager` → `llm_manager:item_craft_generator(material_list, prompt)` |
| Cleanup | `place_crafted_item` / `remove_craft_materials` |
| In-progress flags | `app.is_crafting_item` / `app.item_craft_lock` |
| Grids | `InventoryGrid(cols, rows, item_dict, obtainer, place_item_callback=None, situation=None)` |

##### The product's stats are decided by the materials' price (measured. VERIFICATION_LOG.md §2.67)

`ItemCraftManager.calculate_modification(item_type, item_price)` returns a
float multiplier. The product's price is the materials' total price multiplied by it:

```text
materials value 2 + 8 (total price 30.75)
  get_equipment_level_from_price(30.75) -> 2
  calculate_modification("weapon", 30.75) -> 24.375
  30.75 × 24.375 = 749.53125
  get_equipment_level_from_price(749.53125) -> 27
  product: value 27 / Attack 116
```

- Price → level is done by three functions: `get_equipment_level_from_price` /
  `get_heal_item_level_from_price` / `get_other_item_level_from_price`.
  They are the inverse functions of `get_*_price(quest_difficulty)` (§2.13.2)
- The byproduct (`material`) is 1/5 of that. Both measured examples fit
  (`30.75 × 9.5122 = 292.5 → 58.5 → value 14` /
  `1.25 × 24.375 = 30.46875 → 6.09375 → value 2`)
- The multiplier changes with both the type and the price (`weapon@30.75` is 24.375,
  `material@30.75` is 9.5122)

The more expensive the materials, the better the product.
A shop's lineup is decided by the difficulty of the land's quests (§2.13.1.1),
so as the land grows, crafted products follow.

##### The multiplier is decided by the protagonist's Dex and level (measured with `250_probe_craft`. VERIFICATION.md §3.143)

Measured in world F on 2026-11-29 (the protagonist was Lv77 with Dex 30), and on 12-04 I confirmed where the numerator comes from in the test world.

| Stage | What happens |
| --- | --- |
| Entry | The `作成` (Craft) button goes `craft_generate_item` → `start_item_craft('特になし')`. Enter in the input field goes `on_text_input_craft` → `start_item_craft(the input text)`. The input text is passed only when you start with Enter |
| Generation | `ItemCraftManager.execute` → `method_1` (a separate thread) → `item_craft_generator(material_list, prompt)`. The reply has `product` and `byproducts` (at most 2), each with `item_name`, `description`, `item_appearance`, `item_category` (`type` / `sub_type`), `performance` and `rarity` |
| Material total | The price of the most expensive material + the sum of the other materials' prices × 0.25. Each material's price is looked up by value in the table for its type (`get_equipment_price` for equipment, `get_other_item_price` for the rest) |
| Multiplier | `calculate_modification` = Dex × level factor × 0.9 ÷ `get_weapon_spec(level of the material total)`. The level factor is (level + 5) ÷ 5 (§2.10.4). The level is `get_equipment_level_from_price` if the resulting item is equipment, and `get_other_item_level_from_price` otherwise |
| Product | The `value` passed to `generate_item_from_item_data` is the total × multiplier converted from a price to a level. The byproduct is total × multiplier ÷ 5 |
| Cleanup | `remove_craft_materials` and `place_crafted_item`. The save is once at the end of `execute`. The days and money do not move |

- If the weapon strength at the total's level is lower than Dex × level factor × 0.9, it is raised, and when it reaches that value the multiplier becomes 1x. At Lv77 and Dex 30 (numerator 443), the multiplier became 1x at a total of around 7,000 for equipment and around 2,000 for other types. Cheaper materials grow more (5.0 to 6.2x for equipment with a total of 401)
- A protagonist with low Dex or level does not grow (in a record from another world, armor with a total of 17.75 got 0.933x)
- I found the source of the numerator by changing the protagonist's values one at a time. With Dex 90 the multiplier is about 3x, with 10 it is about 1/3, and with level 10 / 200 it is 0.18x / 2.5x. Changing Str, Int, Con, Wis, Cha, or the values of `attack_power` / `magic_power` changes nothing. The protagonist of world F had both Str and Dex at 30, and the first run had mistaken it for attack power
- It is undecided whether equipment modifiers (the part a MOD adds at the ability-reading entry point) are applied. In the trial, equipment's Int modifier did not appear at the entry point either
- The material area is 4×4. I placed 6 and all 6 were used. Equipped items can also be materials, and using one makes the game remove it from the equipment slot. The inventory area holds only the protagonist's items
- When I crafted again using the product as a material, a healing item went 94 → 100 → 100, stopping where the multiplier drops to around 1.1
- The multiplier scatters by about 10% even with the same materials (the scatter of `get_weapon_spec`. §2.13.2)
- The product's value does not stop at 76 (88 and 90 were made for consumables)
- Rewriting the reply's quality (`performance`) to weak or strong did not change the multiplier
- Sometimes the product's rarity is made with a value different from the reply (9 of 15 runs since 11-01). Some runs also do not match the highest material rarity, and how it is decided is unknown. The byproduct's rarity is the reply's as is
- If you return a container with the same attributes in place of `item_craft_generator`, the game still makes the item. You can decide the product without calling the LLM

Tell the grids apart not by name but by the ability to place items
(`place_new_item` / `try_place_item` / `occupy_slots` / `find_placement_position` and so on).
The shop and upgrade grids also stay hanging from the same HUD with `opacity=0`,
so count only the visible ones (`124_` checks this by walking up the parents).

The rectangles have not been measured and change with the window size. At 2560x1440,
the border of the `作成` (Craft) button crosses the border of the output grid, and the arrow is buried behind the output grid
(the arrow's home position is inside the grid to begin with, so moving the button does not fix it).

> The arrow is a `Label`, so the widget's rectangle and the box of the visible text are different things.
> A Kivy `Label` without `text_size` draws the text texture at the center of its rectangle.
> Measuring an overlap by rectangles breaks down for builds with large labels.

### 2.15 A character name becomes a file path as it is

```text
worlds/<world>/characters/<character name>/
```

If a name contains a character that cannot be used in a Windows path (`< > : " / \ | ? *`), `os.makedirs` fails.
There really is a route where a quotation mark gets mixed into an LLM-generated name (a form with `"` at the end of the name).

- It happens on a background thread, so the game does not crash.
  The image is simply not generated, with no error shown, and it recurs every time that NPC is involved
- There are five places that build a path from a name (`generate_and_write_character_detail` /
  `generate_character_image` / `generate_character_image_from_enemy` /
  `generate_enemy_image_from_character` / `delete_world_character_images`).
  Sanitizing each one separately makes writing and deleting drift apart and creates another inconsistency
- The only entry point for the name is `scripts.characters:Character.__init__`
  (LLM generation, presets, the player and loading all go through it).
  If you correct `self.name` here, the five places match without touching them
- Windows silently strips trailing spaces and periods, so remove them first if the name is used in a path
- I have not checked the entry point for the world name (`worlds/<world>/`). It can break in the same way

The game fixed it in main_024 (`sanitize_path_name(name)` was added to `scripts.functions` and
`save_world_json`, and the replacement characters are the same full-width ones as `110_`).

> The game and this MOD fix it in different places.
> `110_` rewrites the name itself in `Character.__init__` (it stays in the save and changes the on-screen display too).
> The game appears to be designed to sanitize where it builds the path.
> You should be able to tell which one took effect by looking at the name, but the saved name of the individual I could confirm was unreadable,
> so it is undecided whether "the game fixes the name itself" or "it fixes only the path, and the name passed to `110_` happened to be clean".

### 2.16 Saves

```python
plaintext  = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
cipher[i]  = plaintext[i] ^ b"Instantale_Save_Key_2026"[i % 24]
```

`savedata.json` uses the same scheme. Decoding is gathered in `scripts.save_codec`
(`xor_with_key` / `read_obfuscated_json_file` / `write_obfuscated_json_file` /
`read_json_with_obfuscation_fallback`).

> A tool that rewrites saves should check a decode → re-encode round trip every time before writing,
> and refuse to write if the result does not match.

The date is one per world (`world.days_elapsed`; in the save, `world_data.days_elapsed`).
What advances it is `InstantaleApp.elapse_days(days)` (§2.18).

There is no arbitrary save.
The game overwrites the save with `save_game` every time you take any action (confirmed in the real game).
There is no way to pick a save from any point and go back, so the values saved in `state\` and the save can disagree only when
the game crashes between writing a value and the next save.
A MOD that wants to keep its saved data in line with the save should write after `save_game` returns,
and discard the not-yet-written parts in `World.__init__` (loading and starting a new game) (`327_`).
`save_game` returns after it finishes writing (the `modnpc` form, which removes the roster before and restores it after, does not leak into the save and passes in the real game. §2.23).

### 2.17 Experience, level and training

```text
Character.experience_level / experience_point        values (default 0 / 0)
Character.gain_exp(exp) / check_levelup() / levelup() / calculate_exp()
Character.calculate_current_required_exp_on_display() / _gained_exp_on_display(gained)
```

#### Ability scores do not grow with level

This was measured by following the same player through save backups.
No route by which ability scores grow has been observed so far.
The values set at creation last to the end.

#### The values at creation are decided by talent points (`point_use`), and the default is quite low

| Character | `point_use` | Total | Range of each value |
| --- | --- | --- | --- |
| Characters made with the defaults (2) | 16 | 66 | 11 for all |
| A character with a few talent points added | 31 | 71 | 9 to 15 |
| A character with a large number of talent points added | 300 | 142 | 18 to 26 |

When you start normally, each ability score is 9 to 16.
Values around 24 belong to characters with a large number of talent points.
The upper end I saw in saves was 30.

> An adjustment that sets a threshold on an ability score has to use the 9 to 16 side as its basis,
> or it never fires for a new character (this happened with `313_`).

Other points:

- I cannot tell whether `gain_exp` raises the level internally or the caller runs `check_levelup` → `levelup`.
  Write it so that it works either way (if the level has not moved, ask `check_levelup`)
- What decides the points given is on the `scripts.functions` side
  (`get_training_experience_point` / `get_days_elapsed_experience_point` (a rate, not points) /
  `get_enemy_exp_lvl` / `training_efficiency_ratio`).
  Copying the points that were given is more reliable than reproducing the formula (`306_`)

#### A companion's growth after finishing a quest comes in over days (from main_026)

```text
InstantaleApp.award_companion_growth(difficulty, member_ids)   when a quest ends. Accumulates a pending amount for each companion
InstantaleApp.release_companion_growth(days)                    each time days advance. Applies from the pending amount, pro rata by day
npcs[id].config.companion_quest_growth = {xp, base, days, stage}
```

Measured on 2026-10-15 with a cloud model (Haiku 5.5) (the protagonist at Lv1, one companion, Vault, at Lv8 with 0 experience, and a difficulty-4 quest).

- When the quest ends, `award_companion_growth(4, ['player', '5'])` is called, and the return value is
  `{'xp': 75.5, 'base': 0.42, 'stat_budget': 2.2, 'difficulty': 4, 'next_difficulty': 5}`.
  The experience does not go in at once; it accumulates in `companion_quest_growth = {xp: 75.5, base: 0.42, days: 180, stage: 3}`
- Advancing 30 days makes `release_companion_growth(30)` apply `xp 12.58` (75.5 × 30/180) and `base 0.07`,
  the experience went from 0 to 12.58, and the pending amount fell to `xp 62.9` and `days 150`
- `member_ids` also contains `'player'`, but only the companions' entries were listed in the return value
- `base` is added by the same amount to all six ability scores. After advancing 180 days after the quest above, all six of Vault's ability scores were +0.423 (Str 10 → 10.42, and so on. They are kept as decimals), and the experience was +75.5
- `stat_budget` (2.2) does not match the total handed out to the six (2.54) either, and what it represents is unknown
- With two Lv72 companions (world F, a quest of matching difficulty), both `xp` and `base` were 0 and `stage` was 13. Nothing goes in when the level is high

#### Training and vacation managers (all in `__main__`)

| Class | `__init__` | What it is |
| --- | --- | --- |
| `DisplayVacationChoice` | `(app, period_months)` | The inn's vacation choices = choosing a room |
| `VacationStartManager` | `(app, months, quality)` | Decides the room and starts the stay. `まだ宿泊する` (Stay longer) for a continued stay is the same class |
| `VacationTrainManager` / `VacationRestManager` | `(app, months, quality)` | Training / rest |
| `VacationLaborManager` / `VacationSocializeManager` / `VacationBeggingManager` | `(app, months, quality)` | Work, socializing and begging |
| `VacationEndManager` | `(app)` | Ends the stay |
| `DisplayTrainingChoice` | `(app, training_type)` | The choices for training at a facility |
| `TrainingStartManager` | `(app, training_years, training_price)` | Pay the facility's owner in years and money to be taught |
| `TrainingPhaseManager` | `(app, training_type, remaining_years, training_log)` | Each phase of it |

#### The flow of a stay (measured)

```text
process_choice(DisplayVacationChoice, '宿泊する(4ヵ月)')   period_months is an int
process_choice(VacationStartManager,  '個室(100G)')        args=[1, 'private_room']
    「4ヵ月泊まることにした。」→ change_background_image_to_inn_room(quality)
    elapse_days(months * 30)   ← the days: once, here
    deduct the inn fee          ← the money: once, here too
process_choice(VacationRestManager, '休養をとる')   neither days nor money move. Health is fully restored (no difference by room)
process_choice(VacationStartManager, 'まだ宿泊する') a continued stay. The inn fee and the days once more
process_choice(VacationEndManager,   '宿泊を終える')
```

- There are four rooms. `犬小屋(0G)` (Doghouse (0G)) = `'kennel'` / `簡易寝台(10G)` (Simple Bed (10G)) = `'bunk'` /
  `個室(100G)` (Private Room (100G)) = `'private_room'` / `高級個室(1000G)` (Luxury Room (1000G)) = `'luxury_suite'`.
- The number of months in `宿泊する(Nヵ月)` comes from a formula that varies with the player's age (3 months if young).
  N is the upper limit of the stay, not the length of one stay.
  The first argument of `VacationStartManager` that the room choice passes is always 1 (all 5 real-game runs had `init_args=['1', ...]`).
  If a MOD passes N, the calendar and the inn fee for N months move at once (this happened with `331_`).
  The months by age come from the 160 `display_vacation_choice` records of `218_probe_vacation` (08-18 to 11-01), at these 9 points.
  6 months is not an upper limit (7 at age 49). The candidate formula that fits all 9 points is `max(3, age // 7)`,
  and ages 27 to 30, 35 to 41, 43 to 48 and 50 and over were not measured.

  | Age | Months (`period_months`) | Count |
  | --- | --- | --- |
  | 20 | 3 | 1 |
  | 22 | 3 | 20 |
  | 23 | 3 | 7 |
  | 25 | 3 | 50 |
  | 26 | 3 | 2 |
  | 31 | 4 | 68 |
  | 34 | 4 | 9 |
  | 42 | 6 | 1 |
  | 49 | 7 | 2 |

  The age adjustment of `315_vacation_custom` is not mixed in.
  The wrappers of `DisplayVacationChoice.__init__` are in the order 315 → 218 (218 is outermost), and 218 sees the arguments from before 315 replaces `period_months`
  (the `vacation_custom.log` for the same time has `stay: period_months 7 -> 1`)
- The days and the inn fee each move once inside `VacationStartManager.execute`.
  The whole period advances at once when the stay starts, so no matter how many activities you put in the middle, the calendar does not move
- One stay = one activity. All 54 stays in `out/vacation.jsonl` are
  `VacationStartManager` → one activity → `VacationEndManager`, and the 5 that look like two activities are socializing
  (a pair of `VacationSocializeManager` and `...ResolveManager`).
  The inn fee is the price of one activity, and it pays 30 days of the calendar at the same time (the basis of `327_`)
- The health restored by rest is full regardless of the room. The game also handles healing companions (confirmed in the real game)
- The body of `execute` runs on a worker thread (`process_choice` itself runs on the MainThread)
- The LLM's description prompt embeds the number of months as "in this area, stayed for N months" (in Japanese).
  From the viewpoint of a MOD that changes the length of the stay,
  the game's text carries the number of months, while on the LLM side it is fixed as "several months"
- The conditions of staying are also embedded in the `response_prompt_instruction` of the conversation with the inn's owner (a constant in the exe).
  `宿泊をしたいと伝えられた場合: … Nヵ月単位の宿泊が可能であり、前払いで簡易寝台10G、個室100G、高級個室1000Gが必要な事を説明する。… 犬小屋なら宿泊無料であることも…`
  (In English: when the player says they want to stay, explain that stays are possible in units of N months and that the simple bed costs 10G, the private room 100G and the luxury room 1000G, paid in advance, and also that the doghouse is free.)
  `N` arrives as a number (3 for a 22-year-old in real play. I have not measured where it is decided).
  The amounts go through `scripts.languages:tr`, so a MOD that changes the currency format can make them arrive as `10円`
- `VacationStartManager.ufl_method_1` adds one line to the inn owner's `life_log`.
  `{"day_start": 5388, "day_end": 5418, "summarized_count": 0, "content": "〈生活の記憶〉<主人公>を高級個室に1ヵ月間宿泊させた。\n"}`.
  `day_end` is the day the stay ended, `day_start` is that number of months × 30 days before, and the room uses its original name (270 real records).
  Even if you truncate `elapse_days`, the length of the range does not shrink.
  If you stay only 7 days from day 0, you get a negative date, `-23 to 7`.
  The records of the stay activity in the protagonist's `life_log` (`〈生活の記憶〉…しばらく休暇をとり`, `<生活の記憶>…自己鍛錬に費やした`) have the same form and the same range as the inn owner's record
- That prompt does not contain "where they stayed" (neither the rest's `vacation_rest_overview_generator` nor
  the socializing scene's `vacation_scene_generator`. Measured).
  All that is passed is the sentence above and `【エリアの構造】` (the area structure: the descriptions and NPCs of every location in that area),
  and neither the inn's name nor the standing position is included.
  In the game without MODs, the only place to stay in a town is the inn, so this is no problem,
  but when a MOD adds places to stay, the reader sometimes picks one of those
  (with the houses of `330_real_estate`, 2 of 3 times in the same town. VERIFICATION.md §3.62)
- The prompts for the socializing scene and the closing (constants in the exe, and the records in `output_data`. VERIFICATION.md §3.147):
  - Both the scene (`vacation_scene_generator`) and the closing (`vacation_scene_resolver`) are sent under the request name `vacation_scene_generator`,
    and line up in the same folder in `output_data`.
    Only the scene's request has `【指定された参加予定NPC】` (the NPC specified to take part), and only the closing's request has `【参加NPC】` (the participating NPC) and `【イベントの描写】` (the event description)
  - The text sent is the exe's English constants passed through the translation table into Japanese (headings such as `【イベントの場所】` (the event location) are in Japanese too)
  - `【イベントの場所】` is a single facility name (for example `巡礼者の長屋宿`, a pilgrims' tenement inn).
    The life-description stage (`life_detail_setter`) decides it together with the partner, and the same value is passed to three places: the scene's `location`, the closing manager's `location_name`, and the closing's `location`.
    If you replace only the partner, the location stays as the original partner's facility
  - The choices are the scene's answer `answer_options`.
    The instruction is `最後のstepで必ずNPCの発言を記述し、それに対する10文字程度の簡潔な応答文の例を1-3つ生成する。` (in the last step, always write the NPC's line, and generate 1 to 3 examples of a simple reply of about 10 characters) (the same sentence in all 16 records).
    The English constant is `generate 1–3 example replies to it, each being a simple answer of about four words.`
  - The `【注意】` (note) assumes interaction with someone the player does not know.
    If it is customer service, they take part; for chat or personal interaction they may refuse depending on personality and relationship.
    It does not ask for groundless affection and does not make them unnaturally friendly
  - The number of months goes in the scene and the life-description stage in the form "in this area, stayed for several months", and in the closing in the form "as one day's actions during several months of vacation in this area" (both in Japanese)
  - Only the NPC side mentions the speech style; the protagonist's side gets only the profile and personality fields (the personality field can be empty)
  - The closing instructs `好感度だけが動く雑談なので、具体的な次の行動につながる結論を出さない` (it is chat where only affinity moves, so do not reach a conclusion that leads to a concrete next action).
    Even if a promise is made in the scene, the same topic can repeat in the next socializing

> When you watch "is training in progress" with `frames.MethodWatch`, check that the `execute` is not hooked.
> If it is hooked, the raw `__code__` belongs to the loader's wrapper, which all patches share, so it gives a wrong judgment.
> The loader handles this, so the answer comes out right, but it takes the fallback route that looks up by name, which is heavy.
> If you hook it yourself, it is faster to drop `MethodWatch` and set the flag in your own wrapper (`TECH.md` §6.3).

#### The flow of training (measured, `231_probe_training`)

```text
process_choice(DisplayTrainingChoice, '訓練する')          args=['訓練']（training_type）
    choice: 訓練を受ける(300G)   spec=TrainingStartManager args=[3, 300]   ← years 3, price 300
process_choice(TrainingStartManager, '訓練を受ける(300G)')
    money -300 (the price is paid here). The days do not advance
    「あと3年間。どうする？」
    choices: ただ鍛える(1年) / 基礎を積む(2年) / 技を磨く(2年) / 新たな技を学ぶ(3年)
            spec=TrainingPhaseManager args=[type, remaining_years, training_log]
            type is 'simple' / 'fundamental' / 'train_skill' / 'learn_new_skill'
process_choice(TrainingPhaseManager, '新たな技を学ぶ(3年)')
    elapse_days(1095)    ← 3 years × 365 days. Once, inside this processing
    remaining 3-3=0 → 「訓練を終えた。卒業だ...」
the same facility again                「十分に学んだ。これ以上ここで得るものはないだろう。」 neither price nor days move
```

- 1 year = 365 days (1095 = 3×365. With 360 it would be 1080). The days advance inside each phase's `TrainingPhaseManager.execute`,
  once for the years of that activity. They do not advance in `TrainingStartManager.execute`
- An activity's years come from the button's `(N年)` and `remaining_years`. A 1-year activity is `elapse_days(365)` and a 2-year one is `elapse_days(730)`
  (measured on the second run). When a phase ends, `remaining_years` decreases (3 → 2),
  and only the activities that fit in the remaining years are listed (with 2 years left, the two of 1 year and 2 years). The `training_log` is passed the previous phase's sentence
  (`一年間、ひたすら鍛錬した。0の経験値を得た。`)
- The price is fixed at 300. The years are decided by the choice of training content (1, 2 or 3 years; not measured in the log).
  The 3 in the args of `TrainingStartManager` is the number of years remaining at the start (`remaining_years`),
  and the facility is the `training_facility` (a dojo) of `331_facility_investment`. 331 writes neither the years nor the price.
  Whether the starting years change by facility or grade is unmeasured (the observations were 2 dojos of 331, both 3 years. Facilities a MOD did not build are unobserved)
- At the same facility, a second attempt right after graduating is also refused (`十分に学んだ。` (You have learned enough.) Same at level 60 and with a new protagonist).
  Whether you can leave partway before graduating and come back is unmeasured
- The loader's `durations.TRAINING` holds only this calendar (the days in a year and the years per activity) (`TECH.md` §3.3.2).
  The one using it is `332_training_custom` (the price, the amount of training and the length of one phase).
  The years per activity and how the remaining years decrease do not appear in the arguments, so a MOD cannot touch them

### 2.18 Area travel (from land to land)

```python
process_choice(DisplayAreaMoveChoice, '他の土地へ行く')
process_choice(AreaMoveCofirmation,   '<エリア名>')
process_choice(AreaMoveManager,       '馬車(1000G)' / '徒歩(3ヵ月)')
```

| Class | `__init__` | What it is |
| --- | --- | --- |
| `DisplayAreaMoveChoice` | `(app)` | The list of destinations |
| `AreaMoveCofirmation` | `(app, target_area_id)` | Confirms the means of travel. The spelling is `Cofirmation` |
| `AreaMoveManager` | `(app, target_area_id, mode)` | The actual travel. `method_1` / `show_loading_text` |
| `AreaMoveRestriction` | `(app, target_area_id)` | The screen shown when you cannot go |

- The actual values of `mode` are `'on_foot'` / `'coach'`.
  However, rather than writing the values out and assembling the call, it is safer to copy the `args` of the buttons on the confirmation screen
  (`[target_area_id, mode]`) (`307_` takes this form)
- What advances the days is `InstantaleApp.elapse_days(days)`.
  Travel on foot passes `90` (displayed as `徒歩(3ヵ月)` (On foot (3 months)))
- The display while traveling is `徒歩で目指す。長旅だ...` (You set out on foot. It's going to be a long journey...) → `.` `..` `...` → `辿り着いた。` (You arrived.)
  (all go through `add_text(context)`; the dots are `AreaMoveManager.show_loading_text`).
  For the carriage it is `1000ゴールドを支払った。快適な旅だ...` (You paid 1000 gold. A comfortable journey...) → dots → `辿り着いた。`
  (The amount is embedded in the sentence, and even if a MOD changes the actual deduction, the 1000 in the sentence does not move)
- Carriage measurements: the days are `elapse_days(14)`, and the 1000G fare is collected inside `AreaMoveManager.execute`
- Even when you have less money than the fare, the carriage button is listed normally on the confirmation screen.
  Pressing it runs `execute`, which aborts with the single line `金が足りない...` (Not enough money...)
  (neither days, money nor area move, and it does not go through `AreaMoveRestriction`)
  = the balance check is also inside `execute`
- A refusal by a traveling companion happens inside `AreaMoveManager.execute`, before the fare and `elapse_days`.
  The refusal line is written by the AI through `llm_manager:area_move_rejector(character_life_log, player, character_instance, worldview)` (about 2 to 4 seconds in both measured cases).
  The prompt is fixed on three points: "an NPC hired for a single quest", "it takes months", and "should be refused as a matter of system because the relationship is not deep"
- After a refusal, the game writes two entries to `current_log` (from the exe's constant table, in the order of `AreaMoveManager.method_1`):
  on the NPC side `<会話: 雇い主の〈PC〉が遠い'〈エリア〉'エリアへの移動を試みたので、それには付き合えないことを伝えた。>` (conversation: the employer PC tried to move to the distant area, so I told them I could not go along),
  and on the PC side `<会話: 遠い'〈エリア〉'エリアへの移動を試みたところ、雇用している〈NPC〉にその同行を拒否された。>` (conversation: when I tried to move to the distant area, the NPC I employ refused to come along)
- The branch reads only the companion's `relationship["player"]["relationship"]` array (the real-game record of `228_`. VERIFICATION.md §3.56). It reads neither affinity nor `state`. A hired NPC has `['同行中']` (traveling together)
- Family: choosing `家族になろう` (Let's be family) in conversation (`conversation_become_family_response`) writes `二人は家族になった。` (The two became family.), and from then on `パーティに入れる` (Join Party; `FamilyPartyJoinManager`, no hiring price) is listed in place of `雇いたい` (I'd like to hire you.). Whether someone is family is known by whether `家族` (Family) is in `relationship.player.relationship` (confirmed from the constant table's order and in the real game with `329_` version 3). `Character.state` for a hired NPC is `""` or `None`, and the branch does not read it (that guess failed in `329_` version 2)
- The only attribute names lined up near `area_move_rejector` in the constant table are `target_area` / `target_area_dict` / `mode` / `show_loading_finished`; `relationship` and `party` are folded together and cannot be traced by position. Putting a mark on the reading side and recording it (`228_`) is faster
- The save copies the Character's values into `save_data_dict["npcs"]` before writing. A save also runs partway through a refusal (999 remained in `329_` version 1)
- When you travel, the `life_log` of the protagonist and the traveling companions gets `<旅の記録>[…]は徒歩で、3ヵ月の時間をかけて「A」から「B」へと移動した。` (travel record: […] moved from A to B on foot, taking 3 months) (for the carriage, `は馬車を利用し、14日間の時間をかけて` (used a carriage, taking 14 days)). The sentence about the days is a constant and does not follow a replacement of `elapse_days`. `day_start` / `day_end` are the real values. It is written inside `AreaMoveManager.execute` (the loader's `durations` fixes this. VERIFICATION.md §3.126)

#### Quests do not advance the days (confirmed both in the real game and by counting every record)

`elapse_days` is also one of the 14 kinds of authority handed to the LLM (§2.26),
so I counted every record in which the `response` of `output_data/<world>/<PC>/<manager>/N.json` contains
`{"type": "elapse_days", "days": N}`.

| manager | used / total |
| --- | --- |
| `master_ai_facilitator` (free action) | 128 / 1004 |
| `master_ai_facilitator_from_conversation` | 17 / 161 |
| 8 quest-side managers (`quest_referee_*` / `*_summarizer` and others) | 0 / 2029 |
| the other 40 managers | 0 |

All 2,029 quest-side records had 0.
The total grows every time you play (this table is the numbers at one point in time),
so what carries meaning is "0 on the quest side".
When you want to count again, count the
`{"type": "elapse_days"}` inside `response` (not `messages`) for each manager.

Only free action advances the days, and the days of the 144 steps that were executed were
`0 days 69 / 1 day 69 / 3 days 4 / 7 days 2` (7 days at most).
If the calendar moves during a quest, it is when a free action is inserted.
The design of `307_` is based on this count (VERIFICATION.md §3.13).

### 2.19 Stamina is `physical_integrity`

`Character.physical_integrity` / `max_physical_integrity` (the `__init__` default is 100 for both).
It is a different thing from battle HP (`current_hp` / `max_hp`).

Measured by following the same player through one night:

| `physical_integrity` | `max_hp` | `exhausted` |
| --- | --- | --- |
| 100 | 1560 (same as `original_max_hp`) | `False` |
| 50 | 1365 | `True` |
| 0 | 1170 | `True` |

- It goes down with travel between lands and with quests. Recovery is at a medical facility (`MedicalTreatmentManager(app, treatment_price)`)
- What deducts it when a quest is cleared is `QuestEndManager.method_1` (instantale.py:6617).
  The new value is `round(current value − max/2)` (Python rounding, where .5 goes to even), and the quest's difficulty does not matter.
  Companions are deducted on the same line, and the next line (:6618) sets `exhausted` to True for the protagonist and the companions.
  After the deduction the max HP also drops (1848 → 1612 at Lv72).
  The real-game run of `240_probe_stamina` (2026-10-08, world F, Lv72): 49→24 at both difficulty 76 and difficulty 1, and companions 100→50.
  The same formula also fits before and after save backups (the zips the game leaves in `backups\`):
  11→6 at Lv4 and difficulty 5, 39→20 at Lv49 and difficulty 2, 43→22 at Lv59 and difficulty 66, and 41→18 at Lv85 and difficulty 28 (cap 46).
  The pairs in backups that dropped by more than half (46→18 at Lv66, 53→17 at Lv80) had lost a lot of HP along the way.
  Nothing that uses stamina on the way has happened yet in the real game (the rest choice did not appear)
- You can accept a quest only when stamina is above half the cap. The guild board refuses with `疲労が酷い。クエストを受けられるような状態ではない...` (You are too exhausted. You are not in a state to take a quest...).
  Only the step that opens the board (`DisplayQuestChoice`) refuses; `QuestChoiceManager` and `QuestStartManager` do not check it.
  When the quest buttons are lined up directly, as with the underground jobs of `336_crime_overhaul`, you can accept even at half stamina or below (the real game of 2026-12-10. 20 with a cap of 51).
  The judgment reads the stamina value and does not read the `exhausted` flag (when I set the flag to True and filled stamina, I could accept. With a cap of 49, 24 was refused and 25 was accepted).
  Clearing one quest from full takes you to half or below, so in the game without MODs you cannot accept the next quest until you rest.
  `142_balance_quest_stamina` decides the amount deducted on a clear anew from the difficulty and the damage taken
- What restores the protagonist's stamina is resting at an inn (`VacationRestManager.method`, instantale.py:8994. Full recovery).
  `exhausted` also goes back to False at that point, but it does not go through an attribute assignment (so it is not caught by a watch)
- Companions' stamina is fully restored by advancing days (`InstantaleApp.elapse_days`, instantale.py:2728). The protagonist's stamina is not restored.
  Traveling by carriage (7 days) did not reduce the protagonist's stamina
- When stamina goes down, max HP goes down (`original_max_hp` does not move).
  I have not pinned down the formula, but `physical_integrity` is the side that cuts the cap
- `exhausted` (a bool) is already `True` at 50/100. The threshold, the amount lost and the amount recovered are unidentified
- The cap grows with level (`get_max_physical_integrity(level)`). Measured:
  1→10 / 5→11 / 8→12 / 15→15 / 22→19 / 25→22 / 30→26 /
  41→34 / 49→39 / 50→40 / 55→42 / 58→43 / 73→50.
  `100` is the default and not a value you reach in actual play.
  A save whose cap does not fit its level is a sign that something is broken
  (VERIFICATION_LOG.md §2.36 used this to isolate the level-60 new character)
- I have observed `current_hp` exceeding `max_hp` (2591 > 1560).
  If you use HP in a condition, do not assume `current_hp <= max_hp`

#### 2.19.1 Injuries (`body_parts`)

`Character.body_parts` is a dictionary of six parts, in the order `head` `body` `arms` `legs` `organs` `sanity`.
Each part has `injury` (the severity), `stage`, `state` and `description`.
It stays in the save.

```python
player.body_parts = {"head": {"injury": 0, "stage": "intact", "state": "", "description": ""}, ...}
```

The stage is decided again from `injury` by `InstantaleApp.check_body_damage(character)`.
It moves toward both worse and better (if you lower `injury` and call it, the stage goes back too).

| `injury` | `stage` | Multiplier on the stamina cap |
| --- | --- | --- |
| under 10 | `intact` | none |
| from 10 | `hurt` | ×0.97 |
| from 30 | `damaged` | ×0.95 |
| from 60 | `disabled` | ×0.9 |
| from 100 | `lost` | ×0.85 |

`lost` is simply the stage with the heaviest multiplier; there is no processing for a part being gone and none for death.

After deciding the stage, `check_body_damage` calls `update_max_physical_integrity` `update_max_hp` `update_ability_scores`.
The multiplier on ability scores is decided by the part and the stage.

| Part | `hurt` | `damaged` | `disabled` | `lost` |
| --- | --- | --- | --- | --- |
| `arms` | Dex ×0.95 | Str ×0.95, Dex ×0.85 | Str ×0.85, Dex ×0.75 | Str ×0.75, Dex ×0.75 |
| `legs` | Dex ×0.95 | Con ×0.95, Dex ×0.85 | Con ×0.85, Dex ×0.75 | Con ×0.75, Dex ×0.75 |
| `body` | Con ×0.95 | Str ×0.95, Con ×0.85 | Str ×0.85, Con ×0.75 | Str ×0.75, Con ×0.75 |
| `head` | Cha ×0.95 | Int ×0.95, Cha ×0.85 | Int ×0.85, Cha ×0.75 | Int ×0.75, Cha ×0.75 |
| `organs` | Con ×0.95 | Con ×0.85 | Con ×0.75 | Con ×0.75 |
| `sanity` | Wis ×0.95 | Int ×0.95, Wis ×0.85 | Int ×0.85, Wis ×0.75 | Int ×0.75, Wis ×0.75 |

- Ability scores are recalculated from `original_ability_scores` (they do not stack lower each time it is called).
  When several parts lower the same ability score, they are multiplied in the order of `body_parts`, and the result is rounded with `round` after each multiplication
  (.5 goes to even).
  With a seriously injured arm and a lightly injured leg, Dex goes 30 → 26 → 25.
  With the body at `disabled` and the arms at `damaged`, Str goes 30 → 26 → 25
- The stamina cap is multiplied onto the current cap each time `update_max_physical_integrity` is called (rounded for each part).
  When the cap goes down, the current stamina also goes down to the cap.
  Even if the injury heals and the cap returns, the current stamina does not return
- There is no stage multiplier on max HP.
  It goes down only by the amount stamina has fallen below the cap (§2.19)
- When you reload, the ability scores go back to the original values.
  The stage of `body_parts` stays, but when `Character.__init__` rebuilds `ability_scores`, it does not apply the multipliers.
  Until `check_body_damage` runs next, injuries do not affect the ability scores.
  The stamina cap is kept in the save, so it stays lowered.
  `152_fix_small_bugs` fixes this by calling `update_ability_scores` after loading
- Injuries are applied by the quest event roll (`QuestEventManager.method_1` → `check_body_damage`).
  In one go `injury` rose by 3 or 9 (3 records).
  The battle referee's response also has a `body_part_damage` slot, but all 4 that remain in the records were empty
- The starting value of `injury` is 0 or 9 depending on the protagonist (the reason is unknown).
  A protagonist who starts at 9 becomes `hurt` after one injury that adds 3
- Treatment is the medical facility's `MedicalTreatmentManager` (a 3-month hospital stay).
  I measured it 3 times with `248_probe_medical` (2026-11-21, world F. The fee is displayed as "Receive treatment (200 yen)" (`治療を受ける(200円)`)).
  - The calendar advanced 90 days in all 3 runs (`elapse_days(90)` once). One save, and the life log grows by one entry
  - Every part whose `injury` is under 100 returns to 0 (confirmed with 3, 9, 15, 30, 35, 69 and 99).
    Parts at 100 or more (`lost`) do not return (confirmed with 100 and 129). After the healing, `check_body_damage` runs once
  - The stamina cap returns by the amount of the healed parts (34 → 43, 33 → 37). The current stamina does not return, so the max HP does not return either.
    `exhausted` does not move
  - I have not yet isolated the deduction of the fee alone (during the 90 days rent and the like were deducted, and money dropped by 3,000 to 4,000)
- The health state in the profile field lists the parts whose stage is not `intact` in the form `arms: hurt, `.
  Both the part and the stage stay in English, and a trailing comma is left.
  `121_ui_character_sheet` rewrites it into a Japanese line

The way of measuring was to rewrite the protagonist's `body_parts`, call `check_body_damage`, read the stage and the ability scores, and then restore the original values
(VERIFICATION.md §3.131).
The multiplier table and the thresholds 10, 30 and 100 are also in the exe's constants.

### 2.20 Lawfulness (`lawfulness` in `area_history`)

The standing in terms of public order is kept for each land.

```python
player_data["area_history"] = {
    "0": {"residency": {"total_days": 909, "last_stay_end": 104},
          "achievements": ["…"], "lawfulness": 10},   # ← one for each area id
}
```

| Item | What is known |
| --- | --- |
| Where it lives | An argument of `Character.__init__` (`area_history=None`). The player and NPCs are the same `Character` |
| Key | The area id (the same id as `player.current_area`. A string) |
| `lawfulness` | The normal value without MODs is `10` (confirmed in a real save where all 40 areas were 10). The smaller it is, the heavier the wanted status, and below 0 you are a criminal. I observed down to `-170` in real play (the source logs of `317_`) and did not hit a floor. The upper limit is unidentified |
| `residency` | The cumulative days stayed in that land, and the day you last left |
| `achievements` | An array of sentences (written by the LLM) about what was achieved in that land |

- `achievements` and `residency` are also passed into conversation.
  Three of the five conversation functions receive `area_residency` / `area_achievements` as arguments (§2.24).
  However, these named arguments are always None in measurement (the debug log of `317_`, all 13 runs). The real content goes by another route and is drawn directly into the system message's `【プレイヤーキャラの情報】` (player character information) in the form
  `この土地での活躍: ['<功績の文>']` (achievements in this land: ['<achievement sentence>']) (the repr of a Python array)
- `achievements` gets a 1 to 2 sentence summary for each quest clear,
  and it even writes the change in the state of the land at the granularity of "the marsh mist cleared" (19 decoded real saves)
- There is no helper that reads or writes it (no function has `lawfulness` in its name). You have no choice but to touch the value directly
- What reduces it is the LLM's judgment side (the prompt schema has `lawfulness_loss`).
  Which act reduces it by how much is unidentified
  (one time, 2026-10-06: in a free action of beating an adventurer at the guild, the summary produced `lawfulness_loss` 5, and that land's lawfulness dropped by 20, 10 → -10.
  I did not chase the mismatch between 5 and 20. In the guild afterward there was an adventurer with the same name as the one beaten (the newest id in the world).
  I did not take the guild's lineup before the action, so I cannot tell whether it was created because of the action)
- The connection to the citizenship classes (`DisplayCitizenshipChoice` / `GetCitizenshipManager` and others) is unconfirmed.
  The connection to imprisonment is in "Arrest, trial and prison" below
- Rewriting the lawfulness directly does not break the game's books
  (after rewriting `-10` → `10` I played normally, and both values stayed as they were in the game's own save)

#### Arrest, trial and prison (measured)

The records of `238_probe_prison` (3 times when a guard found me and I chose "Surrender quietly" (`大人しく捕まる`)).

```text
Guard stops you  「大人しく捕まる」→ TrialStartManager(app, '指名手配者としての逮捕', '周辺地域で罪を重ね、指名手配されていた。')
                「抵抗する！」    → BattleStartManager (guard battle)
TrialStartManager     the LLM writes the prosecution's sentencing request → buttons 「わかりました」「濡れ衣だ」
                      args = [{'prosecutor_statement': '<line>', 'sentencing_request': {'type': 'imprisonment', 'years': 15}}, charge, incident]
TrialPhaseManager     the LLM writes the judge's verdict (the text of the pressed button is passed as the plea. Free input goes through too)
   imprisonment → 「はい」「嫌だ...」 both go to ImprisonmentStartManager(app, years, charge, incident)
   death penalty → 「嫌だ！」→ ExecutionPhaseManager →「あなたの処刑は当日中に執行された...」→ GameOverManager
ImprisonmentStartManager   「こうなってはもう、どうしようもない。」→「服役する」
ImprisonmentPhaseManager(app, remaining years, charge, incident, sentence)   1 press = 1 year
   「1年を牢獄で過ごした...」, and if the remainder is 0, 「釈放の時だ。」→「出る」
ImprisonmentEndManager(app, sentence)
   「出口まで同行した看守が、あなたの足元にかつての所持品を投げてよこした。」「自由の身だ...」
```

| Item | What is known |
| --- | --- |
| Plea | On the trial screen, the destination of free input (`function_correspond_to_input`) is `TrialPhaseManager`, and the text you send is passed to `get_sentence` just like a button's text and goes into the request to the judge as `'<protagonist>'の釈明は'<text>'です` (the plea of '<protagonist>' is '<text>') (2026-10-05. `output_data\unknown\unknown\sentence_generator\N.json`). The screen does not show this |
| Missing part of the judge's request | In the request's "overall life log", what is entered is not a sentence but `<scripts.characters.Character object at 0x…>` (the notation of the character object). The life log is not passed to the judge (a game bug. The profile and traits are passed). The request to the prosecution (`get_sentence_sought`) is the same. `336_` replaces it with the sentence from `context_manager.get_life_log_text` |
| Verdict | The sentencing request was 15 years of imprisonment all 3 times. The verdict was the death penalty in 2 of the 3 and 15 years of imprisonment in 1 (the judge took the protagonist's background, "deserted the army", seriously). The prompt to the judge instructs it to give "300 years of imprisonment" or "the death penalty" if the player is joking, and allows leniency if the player shows remorse |
| Verdict type | The type of `sentence_generator` is `Verdict {statement: string, sentence: PrisonSentence | DeathSentence}`. `PrisonSentence` is `{type: "imprisonment", years: integer}`, and the years have no lower bound. `DeathSentence` is `{type: "death"}`. There is no acquittal type (2026-10-08. I made the running game build the request to the judge, stopped just before sending, and copied the type). If 0 years of imprisonment comes back, the game proceeds to a 0-year sentence. Only in a run where `336_` opened the acquittal route does it treat 0 years as an acquittal |
| Death penalty | Even if you type a plea on the `嫌だ！` (No way!) screen, you are executed. At game over `savedata.json` is deleted |
| Passage of a year | One `服役する` (Serve sentence) makes one `elapse_days(365)` and age +1. One `save_game` per stage (the trial stage too) |
| Lifespan | Death in prison is `DieFromOldAgePrison`. The narration prompt says "reached the end of life at 60" (65 for the free state). The actual threshold is unmeasured |
| During the sentence | The location stays where you were caught. Money, items and equipment do not move (the "former belongings" at release are only text). Unmeasured when companions are present |
| Release | You move to that land's entrance, and that land's lawfulness returns to normal (10). The lawfulness values of other lands stay as they are (2026-10-05, lands at -5 and -20 remained) |
| Age muttering | During the sentence `冒険者としてはもう高齢だ...` (I'm already old for an adventurer...) gets mixed in (age 49) |
| Background | The location does not move during the sentence, so even when you go outside the cell the game does not redraw the background and the cell image stays (2026-10-05, the real-game run of `336_`'s jailbreak). Calling the game's own `change_background_image_to_current_location` redraws it |
| Conversation during the sentence | If you pass `ConversationStartManager(app, character id)` to `process_choice`, you can start a conversation even from the yearly screen. When it ends, the game restores the screen from before the conversation (`buttons_backup`), so you return to the yearly screen (2026-10-05, the real-game run of `336_`'s cellmate) |
| Death penalty during the sentence | No trial happens during the sentence, so no death sentence is issued while you are in the cell |

#### The choices at the town office (`administrative_office`) (measured)

```text
Facility.choices = ['労働の募集をみる', '市民権の発行', '出る']
   ↓ the game adds 'Talk' (会話する) to this and lines them up
app.buttons      = ['労働の募集をみる', '市民権の発行', '出る', '会話する']
```

##### Work at the town office (measured)

The records of `247_probe_labor` (2026-11-21, world F. I completed 16 months, and abandoned 32 months in one go).

```text
労働の募集をみる (Browse jobs)  DisplayLongTermLaborChoice     calls get_labor_reward(app.highest_cleared_quest_difficulty) once
  16ヵ月(n) / 32ヵ月(n) / やめる   LaborChoiceManager(app, 4, 4 or 8, wage per round)
する / やめとく                    LaborStartManager(app, 4, rounds, wage per round)       「労働を開始した...」
働く / やめる                      LaborPhaseManager(app, 4, remaining rounds, wage per round, start day, earnings so far)
                                   LaborCancelManager(app, start day)
```

| Item | Measurement |
| --- | --- |
| Wage basis | What is passed to `get_labor_reward` is `app.highest_cleared_quest_difficulty` (514 at 89. Values above 76 were measured by raising the difficulty on my machine) |
| One `働く` (Work) | `elapse_days(120)`, one wage added to the money, one `save_game`. The sentence is `4ヵ月を労働に費やす...` (spend 4 months working...). The LLM is not called |
| Amounts in the choices | 16 months is one wage × 4 × 1.125, 32 months is × 8 × 1.25 (2313 and 5140 at 514) |
| Amount actually received | Only one wage × the number of rounds. The completion sentence is also `務め終えた。2056円を稼いだ。この地に少し馴染んだ...` (You finished your term. You earned 2056 yen. You have settled into this land a little...), and the difference from the amount in the choice (the premium) is not paid |
| After completion | The button becomes `やった` (You did it!) (`JustSetButtonToNormalPhase`) |
| Abandoning | `労働を放棄した...` (You gave up on the job...). There is no penalty, and the wages up to that point remain |
| Life log | One entry `{"day_start": start day, "day_end": end day, "summarized_count": 0, "content": …}` in the protagonist's `life_log`. For completion it is `〈労働の記録〉〈名前〉は長期労働を行い、給与を得た。` (labor record: <name> did long-term labor and earned pay), and for abandoning it is `〈労働の記録〉〈名前〉は長期労働に従事したが、耐えかねて途中で夜逃げした。` (labor record: <name> took on long-term labor but could not bear it and fled in the night) |
| Stay in the land | `area_history[land]["residency"]["total_days"]` increases by the days that passed |
| Button text | In the 32-month job it changes partway to `働く...` (Work...) and `やめる！` (Quit!) |

`labor_choice_generator` / `labor_narration_generator` were not called in this flow.

**It changes with age** (2026-11-21, measured by rewriting only the protagonist's age and reopening the list. `247_probe_labor`).

| Age | One `働く` (Work) at the office | One term at the underworld office |
| --- | --- | --- |
| up to 29 | 3 months | 3 months |
| 30 to 34 | 4 months | 4 months |
| 35 to 39 | 5 months | 5 months |
| 40 to 44 | 6 months | 6 months |
| 45 to 49 | 7 months | 7 months |
| 50 to 54 | 8 months | refused |
| from 55 | refused | refused |

- The number of rounds (4 and 8; 3 terms) and the wage per round do not change with age. The older you get, the longer the same wage takes
- The refusal sentence is `今の体力では、とても働けそうにない...` (With my strength now, I can hardly work...), and the buttons are `乞食をする` (Beg on the street; `BeggingStartManager`) and `やめる` (Cancel).
  It looks at neither stamina (`physical_integrity`) nor injuries (`body_parts`) (it refused on age alone, even at full stamina and with no injuries)
- Even when I rewrote the age, `elapse_days` did not trigger the lifespan scene (advancing 400 days at age 71 caused nothing).
  What triggers the lifespan scene (`DieFromOldAgeManager` and others) is a different point, and there is a route that enters from begging (`DieFromOldAgeBegging`)
- After advancing 400 days at age 70, all 6 parts had `injury` 9 and `stage` `hurt` (9 is in the range of `intact`, so the game assigned the stage for some other reason). I did not look at which process assigned it

- The game without MODs has no choice for clearing a wanted status (it does not duplicate `336_`'s clear-bounty at the office (formerly `309_`))
- `出る` (Leave) comes before `会話する` (Talk).
  Facility choices are not always in the order operation → exit, so do not hard-code a position by string or order
- Only at inns does `出る` come first.
  In the same records a shop is `売買する / 出る / 会話する` (Trade / Leave / Talk) and a blacksmith is `装備の強化 / 出る / 会話する` (Equipment Upgrade / Leave / Talk),
  the town office is as above, but an inn becomes `出る / 宿泊する(Nヵ月) / 会話する` (Leave / Stay for N months / Talk).
  In the 5 inn records that remain, every one has this order.
  It is the same with no MOD applied at all (confirmed in the real game. Same after reinstalling the game), so the cause is on the game's side.
  No MOD touches `Facility.choices`, and the only `PhaseSpec`s born when the screen is built are
  `DisplayVacationChoice` and `DisplayTalkChoice`; `MovePhaseManager` is not included
  (Leave is a choice the facility has from the start).
  Returning `315_vacation_custom`'s stay period to the original 3 months changes nothing (tried directly)
- If you rearrange `game_variables["buttons"]` in the save by hand, it is loaded in that order
  (confirmed by actually doing it).
  The first draw after the load finished came out as the hand-fixed `宿泊する(1週間) / 出る / 会話する` (Stay for 1 week / Leave / Talk).
  This backs up that loading merely restores what was saved and does not rebuild the choices (§2.3).
  However, only that one screen is fixed, and when you leave and enter again, `出る` goes back to the front.
  What decides the order is the route into the facility, which cannot be fixed by hand.
  There is not one record of the game building `宿泊する` (Stay) first
- The cause is the contents of `Facility.choices` (measured with `232_probe_facility_choices`, 2 launches).
  `choices` is a dict (insertion order), not a set, and the inn has only one, `['出る']`.
  A shop has `['売買する', '出る']`, and a district is a list of the names of the facilities it connects.
  The game builds buttons in the order of `choices`, adds the inn's `宿泊する` (`DisplayVacationChoice(app, period_months)`, which has a period argument.
  It is not in the static `choices`) after that,
  and finally adds `会話する`. A shop's operations are in `choices` before `出る`, so they come first.
  Only at the inn is the operation outside `choices`.
  The string hash is unrelated (with `hash_randomization=1`, the slot for `出る` changed from 0 to 3 at each launch, but the order was the same).
  There is no record of the order having been swapped.
  From the first inn in the remaining logs (main_025), `出る` is at the front,
  and none of the game's version diffs (the table above; 023 → 025) touch facility choices either.
  `宿泊する` comes first only at an inn that a MOD built (`331_`'s own inn, whose `choices` is empty,
  so the game's `出る` does not appear; 239 screens in `quest_flow.log`),
  and for the one screen right after rearranging the save's `buttons` by hand.
  What rearranges it just before drawing is `135_fix_inn_button_order` (it acts only when there is no `宿泊する` before `出る`)
- When a conversation is inserted, the facility's choices are rebuilt after you leave it,
  so the custom buttons you added have to be put in again each time they are rebuilt

#### The underworld office's choices (measured)

The records of `232_probe_facility_choices`.

| Choice | spec |
| --- | --- |
| `裏の依頼掲示板` (Underground Request Board) | `NotImplementedManager` (an official unimplemented slot) |
| `闇労働の募集をみる` (View Illegal Jobs) | `DisplayIllegalLaborChoice` (implemented. Contents unmeasured) |
| `情報屋` (the informant) | `NotImplementedManager` |
| `出る` / `会話する` (Leave / Talk) | `MovePhaseManager` / `DisplayTalkChoice` |

- `336_crime_overhaul` uses the `裏の依頼掲示板` slot as the entrance to underworld jobs only while it is officially unimplemented
- The choices do not fit in the four on the left, so the right-hand column opens

#### The guard lottery (when you arrive at a facility)

Inside the processing that moves to a facility (`MovePhaseManager.move_phase`), the game looks at that land's lawfulness and draws a lottery for guards.
If it hits, `大人しく捕まる` (Surrender quietly) and `抵抗する！` (Resist!) are listed in place of the arrived facility's choices (see "Arrest, trial and prison" above).

- It does not look at the facility type. Guards also appeared on a visit to the underworld office (2026-10-04, `232_`'s record `out\facility_choices.log`.
  The choices of the row with `type=underworld_office` are `大人しく捕まる` / `抵抗する！`)
- In the exe's constants, the `move_phase` chunk has `lawfulness`, `0.333333`, `あぁ！衛兵に見つかってしまった！周りを取り囲まれる...` (Ah! The guards found me! I'm surrounded...),
  `<出来事>` (<incident>), and `大人しく捕まる` and `抵抗する！` lined up. If you are wanted, it appears to be about 1 in 3. I have not measured the boundary value (whether it is below 0)
- The scene description (`narrator`) is called inside the same `move_phase`, but the lawfulness is not in that request
- The manager is built as `MovePhaseManager(app, connected_node_id, facility_move_to_id, area_id)` (the records of `205_`),
  and the same names are lined up in the constants (probably held as attributes). `336_`'s "guards and bounty hunters do not come to the underworld office" reads the destination from these attributes
  and makes the lawfulness look normal only during the move processing (the `enter` / `leave` of the `arrivals` integration API. `TECH.md` §3.3.21)
- `336_`'s bounty hunters (formerly `316_`) also draw a lottery when you arrive at a facility, arrive in a land, and when days advance, and they do not look at the facility type.
  Inside the underworld office, a decided bounty hunter is held back until you leave

#### Battle with guards (`enemy_type='guard'`. Every stage measured)

I brought out the game's own guards in a land where I was wanted, and recorded every stage with `220_probe_bounty_hunter`
(VERIFICATION_LOG.md §2.51).

```text
BattleStartManager(app, enemy_type='guard', enemy_content=None)
  .execute -> .start_battle -> sb_1 -> create_guard_enemies      (instantale.py:6895)
      guard_npc_generator(area, world, 20)              -> 1 EnemyData
      generate_enemy_instance_from_quest_dict(
          {'type': 'normal', 'data': ...},
          base_image, pixelated_image, pos_prompt, neg_prompt, 20)   × 3 units
        get_enemy_exp_lvl('normal', 20)                 -> 21
        get_enemy_attributes_base_point('normal', 20)   -> 11.37
  -> app.current_enemy_dict = {'衛兵1': …, '衛兵2': …, '衛兵3': …} (level 21, HP 228 to 248)
  -> BattleEndManager.end_phase -> guard_battle_summarizer(area, world, player, combat_log)
```

| Item | What is known |
| --- | --- |
| `enemy_type` | `'guard'` on the guard route. Battles during a quest (including boss battles) are `'in_quest'`, and the colosseum is `'colosseum'` (the battle BGM table in §2.11) |
| `enemy_content` | `None` on the guard route. The manager builds the contents |
| Difficulty | A single number. The enemy's level and ability scores are all decided from this one (the second argument of `get_enemy_*`) |
| `enemy_tier` | `'normal'` (the first argument of `get_enemy_*`) |
| Number of enemies | 3. `get_enemy_count_in_quest` is not called on this route |
| Enemy name | `衛兵` (Guard). `EnemyData` has no name field, and the manager gives it |
| How the enemy is returned | `generate_enemy_instance_from_quest_dict` returns `None`. The enemies go into `app.current_enemy_dict` |

The `EnemyData` that `guard_npc_generator` returns (it is also kept under `output_data/…/guard_npc_generator/`):

| Item | Actual value |
| --- | --- |
| `description` | The description of that guard (in Japanese. A few hundred characters) |
| `look` | `category` (`monster` / `human_female` / `human_male`) and `image_generation_prompt` (an array of English words) |
| `race` | A free string (`Human`) |
| `size` | `tiny` / `small` / `medium` / `large` / `huge` |
| `archetype` | Fixed to `balanced` (`const`) |

- The source of the difficulty is unidentified. The measurement was `20`, when the player was level 60
  and that land's lawfulness was `-10`. It matches neither,
  so it is linked to neither the player nor the lawfulness (the remaining candidate is the land's average difficulty)
- The correspondence between difficulty and enemy has two measured points (including the run where `316_` passed 75. VERIFICATION_LOG.md §2.52)

  | Difficulty | Level | Base point of ability scores | Number of enemies | HP |
  | --- | --- | --- | --- | --- |
  | 20 | 21 | 11.37 | 3 | 228 to 248 |
  | 75 | 76 | 12.62 | 3 | 776 to 908 |

  The level is difficulty + 1, and the number of enemies does not move with difficulty.
  The base point barely moves, and the difference in strength comes from the level and HP
- Even fleeing the colosseum lowers that land's lawfulness by 10 (the real-game run of `334_colosseum_custom`. One time I pressed `逃げる` (Escape) myself, 0 → -10. It also fits 45 → -5 over 5 escapes).
  The way an escape ends is `BattleEndManager.end_phase`, the same as the guard battle, and the closing summary is also called as `guard_battle_summarizer`.
  -10 per escape and +5 for a win at the colosseum also fit on a different split (from 10, 2 escapes and 2 wins gives 0).
  It goes down after the ending (`BattleEndManager.execute` / `end_phase`) is done, and it is already down at the time of the first screen after that being ready (`refresh_choice_buttons`)
  (measured on a run that lost and was wrapped up as an escape. The same timing at which `316_` picks up the lowered value in a guard battle)
- Fighting guards lowers that land's lawfulness by 10.
  It is uniform whether or not you are wanted, and even in a land where you are not wanted (normal 10) it becomes `0`
  (measured twice. `-10` → `-20` and `10` → `0`)
- The difficulty can be replaced from outside (`316_bounty_hunter` works in the real game).
  If you replace both the third argument of `guard_npc_generator` and
  the last argument of `generate_enemy_instance_from_quest_dict`,
  both the appearance and description and the enemy objects are made with the replaced value
- The enemy names can be renamed afterward. Even if you rewrite the keys of `current_enemy_dict` and `Character.name`
  right after `start_battle` returns, the battle goes through to the end (measured twice. When the dictionary was not rebuilt and only its contents were swapped)
- To start this battle from a MOD, do not write your own building process;
  build `BattleStartManager(app, 'guard', None)` and call `execute`.
  When you want to change the strength, replace the difficulty passed to the two places above (both are called from inside `create_guard_enemies`)

#### Battle with a specific person (`enemy_type='specific'`)

Measured with the assassins of `339_town_factions` (2026-10-21. VERIFICATION.md §3.98, "the faction's assassins").

```text
BattleStartManager(app, 'specific', [<character id>])     # the game's own form for fighting a specific opponent in a free action (the records of 220_)
```

- The enemy is that character themselves (a `Character` in `world.characters`).
  When a save made mid-battle is reloaded, the enemy is a different `Character` built from `current_enemy_data` (keyed by name), and its `id` is None.
  In battle, HP stays below 0 (I measured `-7550/680`)
- When a MOD starts it after closing the conversation, it ends as a battle outside a quest with `BattleEndManager` (`won` / `escaped`),
  and the closing is `guard_battle_summarizer`. The system message of that request is fixed as "The player character is wanted as a criminal in this area.
  They were just spotted by guards and a battle began, and it has ended.", so whoever the opponent is, it is narrated as a battle with guards
- As with the guard battle, the lawfulness drops by 10 whether you win or flee (measured. Win 10 → 0, flee -10 → -20)
- A battle that the free-action GM started from a line in conversation (inside `FreeInputStart`) ends with `BattleEndInFreeAction` and has no `end_type` showing win or loss.
  The lawfulness depends on the `lawfulness_loss` of the closing summary (0 in the one measurement). Even when the protagonist fled, the remaining companions kept fighting and defeated the opponent
- The opponent does not die even if you win (`config['is_dead']` is not set). After a battle entered from a conversation, I could hire the same opponent in conversation (the record of `239_` on 2026-10-06).
  To remove them from play, the MOD sets `is_dead` (§2.22)

### 2.21 The scene-description engine for freely generated facilities (`scripts.free_facility`)

An execution engine for event descriptions that came in with main_023. It interprets a list of JSON steps and runs a scene.
The programs are in the save and can be rewritten from a MOD.

```python
world_dict["free_facility_programs"]     # {program_id: program (dict)}
world_dict["free_facility_enabled"]      # an option at world generation
```

#### 2.21.1 Ties to facilities

The game itself starts the engine for facilities with `facility_type == 'free'`
(in the world I measured, one per settlement, 3 in all).

> However, the engine itself does not look at the facility type.
> If a MOD builds `FreeFacilityManager(app, program_id)` and passes it to `process_choice`,
> it runs the same way at an inn or a guild (confirmed in the real game).
> "There are only three `free` facilities" is not a constraint.

```python
facility.facility_type = 'free'
facility.choices       = {'利用する': …, '出る': …}   # a dict (insertion order). Not a set (measured with `232_`)
facility.config = {"level_of_detail": 0, "concept": "…",
                   "program_id": "free_10",              # = "free_" + facility.id
                   "free_flags": {"visited_fire": 1}}    # ← the flags actually live here
```

`FreeFacilityManager(app, program_id, resume=None, vars=None)` runs it.
It re-enters each time one choice is pressed, and the resume position and the accumulated conversation are passed as arguments.

`FreeFacilityManager` lives in `scripts.free_facility`, not in `__main__`
(you cannot look it up with `getattr(__main__, ...)`. The same caution as §2.5).

#### 2.21.2 Steps and effects

`STEP_TYPES` has 18 kinds. `lint_program(program)` is exposed as the game's own validator,
so you can check that a program is correct before putting it into the real game (the return value is a `list` of findings. Empty means it passes).

| Category | Steps |
| --- | --- |
| Control | `label` / `goto` / `if` / `end` / `random` / `calc` / `var_set` |
| Display and input | `text` / `choice` / `input` |
| State | `flag_set` / `flag_get` / `memory` / `history_clear` |
| External | `llm` / `effect` / `elapse` / `call_phase` |

`effect` has 9 kinds (`gold_add` / `item_add` / `exp_add` / `status_add` / `heal` /
`wait` / `show_character_image` / `play_sound` / `remove_character_image`).
Money, items and experience can be handed out from here.

`call_phase` can hand off to five targets, and `get_phase_class` resolves all of them to `__main__.X`:
`BattleStartManager` / `DisplayQuestChoice` / `DisplayTrainingChoice` /
`DisplayVacationChoice` / `ShoppingStartManagerRemake`.

The `llm` step has two forms, with judgment and description kept separate
(`output.mode` is `"text"` or `"choice"`. In the latter, "the LLM judges the situation and picks one,
and the program jumps to the place that choice leads to").
The specification (`_DSL_SPEC`) states even how to choose between them:

> llm choice mode expresses the judgment of the NPC or the world. Decisions that
> belong to the player (consent, purchases, accepting a price) must be a player
> "choice" step instead.

`memory` puts a summary of the visit into the player's life log and the witnesses' memory.

#### 2.21.3 Flags are local to a facility. World-wide state cannot be held

There are only three sources a condition can read
(`{"type":"if","cond":{"source":"var"|"flag"|"player", ...}}`):

- `flag` … `facility.config['free_flags']`. That facility only. It persists across visits
- `var` … only within that visit
- `player` … only `gold` and `age`

`_flag_store(scope)` takes a scope argument, but the only value I could observe was `'facility'`,
and the generation-side schema has no field to choose the scope either.

So a story that spans facilities cannot be written with the DSL alone.
A MOD that wants to span them keeps its own state and builds the program it hands over each time.

| How to hand it over | Trace |
| --- | --- |
| Add to `world_dict['free_facility_programs']` | It stays in the save. The id remains even if you remove the MOD |
| Hook `_lookup_program` and return your own | Nothing remains (use this one) |

```python
@ctx.wrap("scripts.free_facility:FreeFacilityManager._lookup_program")
def lookup_program(orig, self, *args, **kwargs):
    if getattr(self, "program_id", None) == MY_ID:    # exact match only
        return build_program_for_now()               # build it from the state at that moment
    return orig(self, *args, **kwargs)               # for free_*, call the original function as it is
```

With this form there is no longer any reason to use `flag_set`
(the premise of a branch can be embedded in the program the MOD builds, and `var` is enough on the DSL side).
`flag_set` is written into the facility's `config` and stays in the save, so do not use it if you can avoid it
(measured: `free_flags` was newly created even on an inn that had none).

#### 2.21.4 Limits and prohibitions

| | |
| --- | --- |
| `MAX_STEPS_PER_EXECUTE` | 300 |
| LLM calls | 20 by default, 12 for generated programs. The guideline is 2 to 6 steps each |
| Program size | 15 to 45 steps |
| `SESSION_MAX_CHARS` / `_ENTRIES` | 4000 / 40 |
| `elapse` | Only for the concepts of training and long stays. Once per route, units 1 to 2 |
| `item_add` / `status_add` | At most 2 per visit / up to 2 at a time |
| Prohibited | Facilities themed on gambling, and sexual content |

Do not write amounts directly.
Declare them by name in `prices` / `payouts` and refer to them with `{price.X}` `{payout.X}`
(the engine resolves them at that land's going rate).
`lint_program` rejects an activity that only "takes money and shows text" as a defect.

### 2.22 An NPC's removal is `config['is_dead']`

It is inside `Character.config` (under `config` among the 33 saved fields. It is not at the top level):

```python
character.config = {"level_of_detail": 2, "is_player": False,
                    "is_dead": True, "difficulty_level": 4}
```

Even when the flag is set, the NPC is not removed from the facility's roster.
I scanned all 35 NPCs in the world and confirmed that the one with `is_dead=True` remains as `roster x1`
(`referenced by nothing: 0`).
Even so, they appear neither in conversation nor in calls inside the game.

> It does not remove them from the roster. The reading side looks at the flag and skips them.

No reference is broken, so nothing breaks, and setting it back to `False` brings them back.
A MOD that wants to remove an NPC has no need to relocate them with `move_npc_to_facility`.

It cannot be used on a facility's owner, however (if you remove an NPC listed in `Facility.owner`,
that shop has no one to talk to).
In the world I measured, 24 of the 35 were owners, and 11 were free to use.

`state` has nothing to do with death (all `''`).
HP is `current_hp` / `max_hp` / `original_max_hp`, a different thing from `physical_integrity` (§2.19).

### 2.23 Creating an NPC (write to `save_data_dict['npcs']`, then build)

```python
from instantale_modloader import npcs

npc_id = npcs.make_npc(app, fields, area_id, facility_id, write=write)   # None if it could not be made
```

`make_npc` processes in this order (`TECH.md` §3.2.3. Do not build by hand):

1. `ids.claim(app, "npc")` takes a number from the counter (`index['npc']`) and advances the counter
2. Overwrite `NEW_NPC_TEMPLATE` (a template holding the 33 fields below in the correct order) with `fields`
3. Write the raw data into both `save_data_dict['npcs']` (★ this is the real one) and `world_dict['npcs']`
4. Build the runtime `Character` with `World.generate_character(id, data)`
5. Place it in a facility with `move_npc_to_facility`. If it fails partway, undo what was written

> Numbering is decided by `index['npc']`, not by the maximum of existing ids.
> When the game generates a new town, the ids of shopkeepers and guild members are assigned
> consecutively from `index['npc']`, and they overwrite an NPC that already has the same id.
> If a MOD takes ids with only `max + 1`, the counter does not advance, and the game uses
> the same number in the next town generation. In one world's town (area 2), the raw data of shopkeepers 50 to 57
> was replaced by characters made by a MOD in `local/`, and
> only `world_data.json` kept the correct shopkeepers (
> VERIFICATION_LOG.md §2.77). The loader's `ids.claim` (`TECH.md` §3.2.3)
> reads and advances the counter. A MOD does not decide ids itself.

| Function | Role |
| --- | --- |
| `World.generate_character(id, value)` | Not the creating side. It looks up `save_data_dict['npcs'][id]` by id and builds a `Character`. An id that does not exist gives `KeyError` |
| `save_area_json:generate_npc(...)` | Calling it makes nothing (what it returns is `world_dict` itself) |
| `scripts.characters:Character(...)` | The constructor is exposed with its full signature. You can build directly as a last resort |

> The raw data does not live in one place.
> `app.world_dict['npcs']` and `app.save_data_dict['npcs']` are separate dictionaries with different counts.
> What `generate_character` reads is the latter.
> On a load, the game keeps rebuilding the town's people one at a time with it in frames after `load_game_new` has returned (called from a lambda registered on the Clock ← `post_idle`; real game, 2026-12-17).
> Values written straight onto a `Character` right after the load (`.location` and so on) do not remain on the rebuilt person.
> Find every dictionary keyed by existing character ids and write to all of them.
>
> Do not hard-code the numbering either.
> The game also creates NPCs while you play (generating a new town added 10 at once).
> Those numbers come from `index['npc']` (the box above).

A generated NPC can have empty HP, skills, equipment and portrait
(the game fills them in with `ensure_npc_detail_generated` just before a conversation).

> They are filled in only just before a conversation, and battles do not go through that.
> If an enemy turn arrives with empty skills, an empty `Literal[]` is built and it crashes
> (VERIFICATION_LOG.md §2.40), and if `image_src` stays `None`, the assignment to a
> `StringProperty` crashes (same §2.42).
> The opponent that crashed in measurement was an NPC made by `make_npc` before its details were generated (one suspect made by a MOD under development),
> and there is no record of a resident not made by a MOD crashing (they are filled in just before a conversation).
> If you fix the places where the game does not check for empty values, they are first and second in VERIFICATION.md §3.6 (neither started),
> and on the creating side, either have the conversation go through first or give it `skills` and `image_src`.

> What may be empty is the value; the key is required.
> If `ability_scores` lacks the six keys (strength / dexterity / constitution /
> intelligence / wisdom / charisma), `generate_character` crashes with
> `KeyError: 'constitution'`, and a directly built `Character(...)` also crashes
> reading `original_ability_scores` by subscript
> (real game. VERIFICATION_LOG.md §2.72). The values may be null.
>
> What a real one looks like right after generation (`level_of_detail=1`) (id 41 in a real save, difficulty 48)
> also contains experience_level (an integer. Difficulty 48 → 51), age (a constant 20 for every NPC in the real saves),
> current_area / current_location (the ids of where it was placed), and
> the relationship values (affinity 0, `警戒心がある` (Wary), `初対面` (Stranger)),
> and speech_style is null.
> The template is the loader's `npcs.NEW_NPC_TEMPLATE` (`TECH.md` §3.2.3).

> The name is decided before `generate_character`.
> Because the raw data is written first, even if you correct only `self.name` after building the `Character`,
> the old name remains in `npcs` and comes back on the next save.
> A MOD that fixes names rewrites every dictionary keyed by id (`120_`).

#### The order of the fields must be exactly this, not merely complete

A save writes the dictionary out to JSON as it is, so the order written becomes the line order in the file.
The save editor shows the fields in order from the top.
If the order changes, the display breaks even though all fields are present.

| # | Field | | # | Field | | # | Field |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `name` | | 12 | `experience_point` | | 23 | `look` |
| 2 | `id` | | 13 | `original_max_hp` | | 24 | `memory` |
| 3 | `category` | | 14 | `max_hp` | | 25 | `life_log` |
| 4 | `profile` | | 15 | `current_hp` | | 26 | `current_log` |
| 5 | `personality` | | 16 | `age` | | 27 | `relationship` |
| 6 | `look_description` | | 17 | `skills` | | 28 | `initial_location` |
| 7 | `speech_style` | | 18 | `equipments` | | 29 | `config` |
| 8 | `job` | | 19 | `weakness` | | 30 | `current_area` |
| 9 | `state` | | 20 | `location` | | 31 | `current_location` |
| 10 | `ability_scores` | | 21 | `inventory` | | 32 | `knowledge` |
| 11 | `experience_level` | | 22 | `image_src` | | 33 | `display_position_in_battle` |

The last four (30 to 33) are added after you start playing
(the preset `world_data` has 29 fields, and a `savedata` has 33).
`knowledge` is a list (`[]`), not a dictionary.

> The way to keep the order is "first make a template that has all the fields, and only overwrite it".
> `dict.update` does not move the position of a key that already exists,
> so as long as the template holds all 33 fields without omission, the order is kept.
> If even one is missing, only that field is added at the end and the order breaks.
> When you add a field, insert it at the correct position in the table. Do not append it at the end.

> The way that does not leave anything in the save is the loader's `modnpc` (`TECH.md` §5.7).
> It builds a `Character` directly with a string id with the `mod:` prefix, and removes it from the roster just before saving.
> It does not write raw data, so it goes through neither `generate_character` nor the numbering counter,
> and it does not remain in the places where the game looks up by id (`npcs` / `party` / button arguments / the enemy dictionary).
> The name remains in other residents' memories, and that is not erased (`TECH.md` §5.7).
> The same mechanism can also be laid over the attributes of a regular NPC.
> I took it through a full round of conversation and confirmed no leak into the save in the real game (VERIFICATION.md §3.59).
>
> The facts about the game side that I learned there:
> The save iterates over `world.characters` (if you leave a string-id `Character` there,
> `save_game` crashes with `AttributeError: 'NoneType' object has no attribute 'id'`.
> The save runs on another thread, so if you remove it from the roster only during that time, the game's own id lookup gives `KeyError`).
> The "Talk" (`会話する`) list is built by `DisplayTalkChoice.update_button_display`,
> which iterates over `world.characters.items()` and matches each character's `.location` against the current facility
> (measured by putting a mark on the side being read. `Facility.characters` is only read to look up the owner, and
> adding to it does not make them appear in the list). To make a directly built `Character` appear in the list,
> put the runtime `Facility` in `.location` (`modnpc.place` does this).
> The first line of `ConversationStartManager` is produced by `context_manager.get_life_log_text`, which iterates over
> `life_log` / `current_log` / `memory` / `knowledges`,
> so if you build `Character(...)` directly, pass lists and dictionaries (None gives `TypeError`).
> The detail generation just before a conversation runs only when `config['level_of_detail']` is 1
> (it treats 2 as "already filled in". The list building also reads `config`),
> and the entry is `ConversationStartManager.generate_npc_detail_and_ready` (another thread) →
> `InstantaleApp.generate_npc_detail(character_instance)`. It does not go through `ensure_npc_detail_generated`.
> It writes the LLM's answer (`speech_style` / `archetype` / `skills`) into `save_data_dict['npcs'][id]`,
> so for an id with no raw data it stops that thread with `KeyError`, and the screen stays waiting (the process is alive).
> If raw data exists, it fills in `skills` (`通常攻撃` (Normal Attack) / `逃げる` (Escape)), HP and the portrait (`fullbody` / `face`),
> and sets `level_of_detail` to 2 (measured with a `modnpc` copy).
>
> A companion requires raw data to exist (confirmed in a real save).
> The id in `game_variables.party` points to a key in `npcs`, and that character is
> also listed in `areas/<area>/adventurer_npcs`.
> If you put a character with no raw data into `party`, it cannot be assembled at load time.
> If you call `load_game_new` directly, it skips the LLM setup (`AIManager(app, config).set_ai_models()`),
> and `conversation_starter` crashes with `llm_manager.send_request*` still None.

### 2.24 Giving an NPC in a conversation knowledge

```python
llm_manager:conversation_starter(messages, ...)          # the first line
llm_manager:conversation_facilitator(..., retrieved_knowledge, job_knowledge='')
llm_manager:conversation_facilitator_after_retrieval(..., retrieved_knowledge)
```

- If you want to change only the first line, replace the copy of the messages passed to `conversation_starter` (the method of `300_`)
- If you want it to apply when the player asks by free input too, add to `retrieved_knowledge`
- The requests the other party can respond to are decided by the response types `response_list` (8th in both `conversation_facilitator` and `_after_retrieval`) and
  the explanatory text `response_prompt_instruction` (10th and 9th. It goes as is into the prompt's `【返答の要素】` (response elements)).
  Both are hard-coded by the type of the other party's facility: a shop owner has `["casual_response", "selling_response"]` and
  `売買の提案の場合: selling_responseとして返答を記述。` (for a trade proposal: write the reply as selling_response), a blacksmith owner has `upgrade_response` (equipment upgrade),
  an inn owner has only the explanation of the stay price (the only type is `casual_response`), and a clinic owner has trade and `treat_response`.
  A request that is not listed falls back to `それ以外のあらゆる要求や取引: casual_response` (any other request or deal: casual_response),
  so inn and blacksmith owners answered "this is not a shop" even when asked to trade (2026-10-29, the record of `213_` and output_data).
  `340_` adds trade to both only while talking with the owner (VERIFICATION §3.114)

> Decide the condition for inserting by "who you are talking with".
> Look up the id from `character_instance` (the 4th argument in both) and match against it.
> If you judge by whether it came through a button a MOD prepared,
> nothing happens when you talk the ordinary way with "Talk" (`会話する`) (this happened in the real game).
> Argument positions can move between versions, so look at keywords first and pick by position only if they are absent.

The conversation history and memory are held by the game itself, so the knowledge you inserted stays in memory as a summary of that conversation
(the same partner carries the earlier talk over).
If you want it to be one-time only, narrow it on the side of the inserting condition.

> The three functions `conversation_starter` / `conversation_facilitator` /
> `..._after_retrieval` directly receive the current land's `area_residency` and
> `area_achievements` (§2.20) as arguments (the real signatures in `targets.txt`.
> The two `*_in_quest` ones do not have them).
> The original sentences of the achievements are in the prompt (confirmed).
> From matching 19,415 records of the Epic version's `output_data\`,
> they were drawn every time into the system message's `【プレイヤーキャラの情報】` (player character information) in the form `この土地での活躍: [...]` (achievements in this land: [...])
> (3,119 records in all: `conversation_facilitator` 1,969 /
> `conversation_starter` 924 / `conversation_join_message` 114 /
> `conversation_recruitment_response` 76 / `conversation_facilitator_after_retrieval` 19 /
> `shopping_negotiator` 17). The named argument side is always None (§2.20).
> So if a MOD that inserts knowledge paraphrases the same material and adds it, it is doubled (`317_` injects only
> the result of its compilation for this reason).
> Even when it is in the prompt, it is not mentioned.
> In 775 conversations that contained a subjugation achievement block, the number of times the response spontaneously used a phrase from the achievement was 0/775
> (also 0 for times the player said it first. Paraphrases are not caught, so treat it as a reference value).
> `321_area_chronicle` rewrites the original text of
> `Area.descriptions` on the basis of this measurement.

### 2.25 What conversation memory actually is (`current_log` / `relationship` / `conversation_resolver`)

**The writing side.**
When a conversation ends, `conversation_resolver` runs, and it writes to the NPC in two places:

- `current_log` (a list) … a summary of one conversation is appended.
  The second summary was cumulative and contained the whole of the first
  = the more conversations you have, the more `current_log` holds the same sentence two or three times over
- `relationship` (a dict) … `{"player": {affinity, affinity_text[], relationship[], conversation_count}}`
  The same shape in the runtime `Character` and in the raw data of the save.
  Reading and writing affinity (`affinity`) goes through the loader's `npcs.affinity_value` / `affinity_of` / `set_affinity`

> The summary does not always run.
> The only caller is the single chain `ConversationEndManager.execute → finish_conversation →
> resolve_conversation → llm_manager:conversation_resolver` (another thread).
> No way of leaving that does not go through the "Finish Conversation" (`会話を終了する`) spec runs the summary.
> There were 2 measured misses (a run where the session ended after moving on to action processing partway through a conversation, and a run
> where I left to the title screen or loading another save without closing the conversation).
> A MOD that uses conversation memory should be designed with this in mind
> (processing that runs every turn, like the extraction of `311_`, is the insurance against this miss).

`current_log` is a temporary place.
When the day changes, its contents move into one entry of `life_log`
(`{day_start, day_end, summarized_count, content}`) and `current_log` becomes empty.
`content` is the `current_log` list turned into a string with `str()` as it is.
After the move it still goes into the prompt in full every time as `life_log`, so the route by which "the same partner carries the earlier talk over" is not cut.

`life_log` does not grow without limit.
The game's `life_log_summarizer` recombines an old range into one entry of "about 200 characters", and the combined entry's `summarized_count` goes up 1→2→3.
The request carries the character's profile and traits and the "overall life log" (a dict like `{"460 days ago to 416 days ago": sentence, …}`), and the output is `{"summary": str}`.
I have not measured what triggers the combining.
Short entries such as `〈生活の記憶〉…休暇をとり` (life memory: … took a vacation) often stay and are left out of the combining.

> Reading 98 saves of a world played for 3.5 months from July, the largest was always the protagonist's, and from August on it rose and fell between 5,000 and 9,500 characters (one combining took it from 43 entries, 9,385 characters to 33 entries, 6,772 characters).
> The NPCs' largest was 3,880 characters.
> Among that world's 120 local requests, the largest was `master_ai_facilitator` at 18,773 characters = 10,049 tokens (10,287 with the 238 output added), and conversation (`conversation_facilitator`) was 6,406.
> None exceeded the context length of 16,384.

> The cause of the thin summary is not the transfer (the transfer is a copy made with `str()`, and the content does not shrink).
> It is that the `resolver`'s output size is nearly constant regardless of the conversation's length.
> Measured: 3 turns → 116 characters / 5 turns → 185 characters / 8 turns (a conversation that had grown to 5,597 characters) → 118 characters.
> The longer and richer the conversation, the larger the share that is thrown away.
> The feeling that "a lot of content has fallen away" after the date changes
> comes from the fact that this is the first place the thin summary appears on the permanent side, and the degradation has already happened by then.
> It is compressed to a fixed shortness at every rewrite, so the information on this route only decreases.

The `resolver`'s prompt has no limit on the number of characters (the output schema has only one field, `{"summary": str}`).
The cause of the shortness is that "do not lose any information at all" and "be concise" collide in the same sentence,
and the model chooses the latter.
In addition, what the instruction asks for is "where, and who had what conversation with whom" = the flow of the conversation,
so of the confirmed numbers and conditions only those that rode the flow remain.

> Because there is no limit, a single replacement rule of `111_` can change the wording.
> However, whatever the summary gains is carried in full every time, so before lengthening it, free up room by the duplicate cleanup below.

The game-side memory swells while carrying duplicates (2 kinds measured):

- The cumulative form of `current_log` moves into `life_log` without being combined,
  so there was a real example with a five-fold copy of the same summary inside one entry (3 entries, 911 characters in all, carried in full every time)
- The prompt of `master_ai_facilitator_from_conversation` (measured 6,200 to 8,100 characters)
  contains the NPC's profile line and personality line 4 times each and the emotion line twice (a loss of 262 characters by exact line match).
  This route does not go through the five conversation functions, so `311_`'s injection does not reach it either

> The five-fold copies were not in the 98 saves of the long-played world above (counted by exact match after cutting entries at the summary's delimiters).
> The duplicate cleanup is still valid as a way to make room when lengthening the summary, but it is not needed for the purpose of preventing the context length from being exceeded.

`memory` is a dict of 5 keys (`life_log` / `memory_archive` / `session_log` /
`prior_area_summary` / `brief_summary`), but it did not move at all across two conversations (what triggers an update is unmeasured).
`knowledge` also stays None.

**The reading side.**
According to the containment check at the `send_request*` boundary,
`profile` / `personality` / `current_log` / `relationship` (the `affinity_text` sentences) go
into the prompt in full every time.
The real route of "the same partner carries the earlier talk over" in §2.24 is `current_log`,
which is carried from the first line without waiting for retrieval.

> The consequence when used together with `311_`.
> The same conversation fact lines up in the same prompt in three places: (a) the summary in `current_log`, (b) `311_`'s injected profile, and (c) `about_player`
> (measured: a second conversation was 2,206 characters at the start for an 11-character player input).
> The three are paraphrases of each other and have no exact line match, so `102_`'s adjacent-duplicate removal cannot remove them.

The order of the first four arguments of the five conversation functions is common, and the 5th onward differ by function.
A MOD that reads the 5th onward should not hard-code the position.

#### 2.25.1 The sentence about feelings toward the player (`affinity_text`) comes in two parts

`relationship["player"]["affinity_text"]` is sometimes a string and sometimes an array of sentences
(both existed in real saves. In a 103-person world, str 57 / list 46. `323_`'s `affinity_of`).
When it is an array, the first is the sentence for the affinity stage, and the second onward are sentences for the attraction stage.
There are bands in attraction that get no sentence (the table below), so you do not always get two.
A single function decides it:
`scripts.functions:document_emotion_scores_new(affinity, player_charisma)`.

| Position | Which stage | Input |
| --- | --- | --- |
| 0 | Affinity | `affinity` (the value that NPC holds toward the player) |
| 1 | Attraction of appearance | `player_charisma` (the player's ability score. §2.17) |

The stage wording can be read out of the exe's constant table
(Nuitka turns the code into machine code, but the string constants remain lined up as they are. For three languages: ja / en / zh-Hant).
The order and thresholds cannot be fixed from there (constants with the same number are merged into one), so I list only the order:

- Affinity has 13 stages. From the worst: deeply loathes you (`深く憎悪している`) / loathes you (`憎悪している`) / feels strong disgust (`強い嫌悪感を抱いている`) /
  feels disgust (`嫌悪している`) / feels some disgust (`多少嫌悪している`) / **Wary** (`警戒心がある`) / neither likes nor dislikes (`好きでも嫌いでもない`) / Doesn't dislike (`嫌いではない`) /
  Interested (`興味がある`) / Feels some affection (`多少の好意がある`) / Feels you are a companion (`仲間だと感じている`) / Sees you as an ally (`盟友だと思っている`) / feels like family (`家族同然に感じている`)
- Attraction, from the lowest: Finds you extremely ugly (`ひどく醜く思っている`) / Not really their type (`あまり好みではない`) / feels attracted (`魅力を感じている`) /
  Feels a strong attraction (`強い魅力を感じている`) / **looks unbearably attractive** (`耐え難いほど魅力的に見えている`)

The bold ones are the stages at `affinity` 0 (= a first meeting).

The thresholds were fixed by brute force in the real game (taken from the records of `125_`, which calls
the game's function and rereads it at every launch):

| Attraction | Stage | | Affinity | Stage |
| --- | --- | --- | --- | --- |
| up to 7 | `ひどく醜く思っている` (Finds you extremely ugly) | | up to -41 | `深く憎悪している` (deeply loathes you) |
| 8 to 10 | `あまり好みではない` (Not really their type) | | -40 and up | `憎悪している` (loathes you) |
| 11 to 13 | no sentence (`None`) | | -30 and up | `強い嫌悪感を抱いている` (feels strong disgust) |
| 14 to 16 | `魅力を感じている` (feels attracted) | | -20 and up | `嫌悪している` (feels disgust) |
| 17 to 19 | `強い魅力を感じている` (Feels a strong attraction) | | -10 and up | `多少嫌悪している` (feels some disgust) |
| 20 and up | `耐え難いほど魅力的に見えている` (looks unbearably attractive) | | 0 and up | **`警戒心がある`** (Wary) |
| | | | 10 / 20 / 30 / 40 | `好きでも嫌いでもない` (neither likes nor dislikes) / `嫌いではない` (Doesn't dislike) / `興味がある` (Interested) / `多少の好意がある` (Feels some affection) |
| | | | 60 / 100 / 150 | `仲間だと感じている` (Feels you are a companion) / `盟友だと思っている` (Sees you as an ally) / `家族同然に感じている` (feels like family) |

The attraction stages number 6 including the band with no sentence, which does not match the number of strings (5).
Ability scores at creation are 9 to 16 (§2.17), so if they stay at the creation values they fall around `あまり好みではない` (Not really their type) or
"no sentence", and only a character who put a lot into Charisma reaches the top stage (20 or more).
That every NPC left in the records of real data was at the top stage means that player's Charisma was 20 or more.

> The 6 / 8 / 11 / 14 / 17 that I read from the order of the exe's constants were wrong (off by one stage).

> The attraction side has only one argument.
> Neither the other party nor the depth of the relationship goes in, so for the same player everyone in the world gets the same stage, and it does not move however many conversations you have.
> This sentence is saved and from then on goes in full into every conversation prompt with that person, so responses become unconditionally friendly.

This function is the only place that makes the stage sentences, and the same saved sentences also go into routes that do not pass through the five conversation functions.
Fixing it here reaches every route (`125_`).

It is written twice per conversation (measured. `out/charisma_impression.log`).

```text
conversation start ConversationStartManager.execute -> ..._method_0 -> _1
conversation end   ConversationEndManager.execute -> finish_conversation
           -> resolve_conversation(self, character_id)
```

What remains in the save is the value calculated at the end, and the value from the start is overwritten.
A MOD that touches this has to make it apply to both, or it works only during the conversation and reverts the moment it ends.
`resolve_conversation` receives the other party's id as an argument,
so "who the current conversation is with" can be taken from here (the game's frames have an empty `f_locals` while running,
and walking back up the callers reads nothing. `TECH.md` §6.3).

Affinity (the number) moves with quest clears and barely moves in conversation (the records of `237_probe_affinity` and `213_`).

- On a quest clear, every companion gets a uniform +20 (once, all 16 companions. People not traveling with you do not move).
  It is added inside `QuestEndManager.method_1`, and the function above is called on the spot to rebuild the feelings sentence too
  (the argument at the time of the call is the value after the addition)
- Of the 192 times a conversation was closed, affinity moved in 1 (0 → 4. The cause is unidentified).
  Neither the conversation LLM's reply (`conversation_facilitator`) nor the summary (`conversation_resolver`) has an affinity field
- It does not move with advancing days (`elapse_days`) (once, 122 people)
- The rebuilding of the feelings sentence at the end of a conversation happens after the summary (`conversation_resolver`) returns (inside the same `resolve_conversation`).
  If you hook the summary function and write affinity right after it returns, the sentence at the end of that conversation already has the new value (the real-game run of `337_`. It was rebuilt 2 milliseconds after the write)
- The return type of the summary request is `Result{summary: str}`, one field. The schema sentence is built from the type inside `llm_manager:send_request`
  (4 in the entry's body, 5 in the `output_data` records), so if you replace the type, the added field also appears in the schema sentence and the grammar (`337_` uses this)

#### 2.25.2 The relationship mark `仲間` (companion) is added only when affinity crosses 50 in an inn socializing

`relationship["player"]["relationship"]` is a list of relationship marks, and the values seen in real saves were four: `初対面` (Stranger) / `同行中` (traveling together) / `仲間` (Companion) / `家族` (Family) (the three other than `同行中` line up as values for the `関係` (Relationship) field in the exe's display table).
A hired NPC had `['同行中']`, `[]` after leaving, and a companion who became a party member had `['同行中', '仲間']`.

`仲間` is added at the end of an inn's "Socialize" (`他者と交流`) (`VacationSocializeResolveManager.method`), when affinity crosses 50.
The screen shows `〈名前〉はいまや仲間と呼べる。` (<name> can now be called a companion.) (`add_text` in `out\events.log`. A run where affinity after socializing was 52).
In a run that crossed 100 in the same ending, `〈名前〉とは何よりも親密な関係だ。` (<name> is in the closest relationship.) appeared and the mark did not increase (a run of 98 → 108).
The change in affinity at the ending is the `emotion_changes` the LLM returns (−10 to 10. `vacation_scene_resolver`).

The condition is "crossed inside that processing", not "50 or more and not yet a companion".
A companion whose affinity after socializing was 64 (a single change is within 10, so already 50 or more before socializing) got neither a line nor a mark.

The constants of a quest clear (`QuestEndManager.method_1`, a uniform +20 to companions. §2.25.1) have neither `仲間` nor the line.
Affinity moves most on quest clears, so a character who passed 50 outside socializing first does not cross it when they socialize afterward, and never becomes a companion.
In a real save, 4 companions and former companions with affinity 100 to 168 lacked `仲間`.

| Route by which affinity moves | Judgment of `仲間` |
| --- | --- |
| End of an inn's socializing | Present (real game) |
| Closing a conversation (`ConversationEndManager.resolve_conversation`) | The constants line up `仲間` with `はいまや仲間と呼べる。` and `とはかなり親密になれた。` (we have grown quite close). Affinity barely moves in a conversation in the plain game (§2.25.1), so there is no record of a run that crossed |
| Quest clear | None (not in the constants) |
| Training at a facility (`TrainingPhaseManager.method`. The teacher's affinity goes up) | Not measured |
| A MOD's write (`npcs.set_affinity`) | None |

The line has a row `(.+)はいまや仲間と呼べる。` in the translation table (`scripts.languages:pattern_dict`), and `tr` turns it into ru / en / zh-Hant (§2.29).
I have not measured where in play the `仲間` mark takes effect.
In the prompt for the inn's socializing scene it appears as `プレイヤーとの関係性: ['同行中', '仲間']` (relationship with the player: `['同行中', '仲間']`).
The branch for refusing an area move reads the array twice, and once it looks at `家族` (VERIFICATION.md §3.56). What the other one looks at is unknown.

`150_fix_companion_relationship` adds `仲間` after the socializing ending to those who socialized among the companions whose affinity is 50 or more.

### 2.26 Rolls outside quests (the master AI's `roll_the_dice`)

What processes free input when not in a quest (in a town, at a facility, or during a conversation) is
`master_ai_facilitator` and `master_ai_facilitator_from_conversation`.
It is a separate system from field events (§2.9), and the mechanism differs too.

```text
player's input
  → master_ai_facilitator          think / narration / process[] / finished
       one of the process items is roll_the_dice: {"type": "roll_the_dice", "chance_percent": 70}
  → the game rolls and inserts <結果:成功> into the next turn's prompt
  → master_ai_facilitator handles the continuation (repeats until finished=true)
```

- What decides the probability is the LLM itself (it outputs `chance_percent`).
  It is not built by the game from `credibility` with a formula, as in field events
- Only `<結果:成功>` / `<結果:失敗>` (<Result: Success> / <Result: Failure>) are fed back, and the probability is not written
  (the shape differs from the field event's `<確率N%: 成功>` (<Chance N%: Success>). Code that looks for roll markers should look at both)
- Ability scores are not in the prompt (zero hits for `能力値` (ability scores) / `strength` / `dexterity` /
  `attribute`). There is no field that corresponds to a reference ability score either
  = the character's ability scores do not enter rolls outside quests either
- There are 14 kinds of authority (`roll_the_dice` / `join_to_player_party` / `move_gold` / `get_gold` /
  `elapse_days` / `generate_item` / `move_item` / `deal_damage` / `add_status_effect` /
  `npc_say` / `start_battle` / `arrest_player` / `generate_npc` and others).
  It is instructed to "execute only the first stage of anything with a time sequence and pass the rest to the next turn",
  so a turn on which the dice are rolled always comes back with `finished=false`
- The shape of `start_battle` is
  `{"type": "start_battle", "player_opponents": [<NPC name>], "player_allies": [<NPC name>]}`
  (at most 3 enemies and at most 2 allies. The schema's `maxItems`).
  The candidates for names are a Literal, whose source is the `npc_list` passed to the same call.
  Companions currently traveling with you are also candidates, so the LLM sometimes writes a companion in the enemy field.
  I read the actual shape from the records of `master_ai_facilitator_from_conversation` in `output_data/`

Measured (2,021 `master_ai_*` records in `output_data/`. `roll_the_dice` was 191 times,
and 168 of them could be matched through to the result):

| Probability the LLM specified | Count | Measured success rate |
| --- | --- | --- |
| 30% or less | 10 | 10% |
| 35 to 45% | 18 | 44% |
| 50% | 36 | 47% |
| 60% | 49 | 71% |
| 65 to 70% | 45 | 62% |
| 75% or more | 10 | 60% |

Overall 56.5% (95 wins, 73 losses) = the rolling side is generally honest.
The specified probabilities cluster at 50 / 60 / 70, 134 of 191
(the prompt's example sentence is "first roll the dice at a 50% chance of success", and they are pulled toward it).

> Free input during a quest is received by `quest_referee_with_free_action` (§2.9).
> It has neither an authority equivalent to `roll_the_dice` nor a probability marker,
> and only chooses the progression (battle / field_event / move / retire), without rolling.

`targets.txt` also has `master_ai_facilitator_in_quest` and
`master_ai_faciltiator_from_conversation_in_quest` (the spelling is the game's own),
but they do not appear in `output_data/` (the condition under which they run is unconfirmed).
All four give the same response shape, so a MOD that touches this route should look at all four (`313_`).

### 2.27 World generation (the overview you enter is not saved as is)

The name and overview you enter on the "Generate World" (`世界を生成する`) screen do not become the world's data as they are.

```text
scripts.hud.hud_world_generate:WorldGenerateScreen
  world_name_input.text / world_overview_input.text
    ├ if the overview is not empty: llm_manager_world_generate:check_world_content_violation(name, overview)
    └ save_world_json:generate_new_world(world_name, world_overview, free_facility_enabled)
         ├ with an overview → llm_manager_world_generate:create_world_overview_from_plot(world_name, world_overview)
         ├ without one      → llm_manager_world_generate:create_world_overview()
         │              both give World(world_name, overview, structure_description, structure)
         ├ create_story(world_base, area_name_list)              the story, rumors and 5 story quests
         ├ create_settlement_detail(world_overview=..., ...)     facilities and NPCs for 9 areas
         └ write world_data.json
```

The overview you entered is passed only inside the first prompt:

```text
【予め指定済みの設定】- 世界の名前: {world_name}
- 世界の概要: {world_overview}
```

(The first line is the heading "preset settings" followed by "world name"; the second line is "world overview".)

What becomes `world_data["overview"]` is the response's `World.overview`,
that is, the text the LLM read and rewrote.
All later generation reads that one, and the quests that appear while you play
(`random_quest_generator(world_overview, ...)`) receive the same value.

| `World` field | What goes in |
| --- | --- |
| `world_name` | The world name the LLM wrote. It is undecided whether `world_data["name"]` comes from this or from the name you entered (in real saves they are the same string, so they cannot be told apart) |
| `overview` | The world setting the LLM wrote. `world_data["overview"]` is this |
| `structure_description` | An explanatory text on the geography and the names of each place (about 500 characters) |
| `structure` | A nesting of 3 layers and 9 areas (`StartingArea` → `connected_settlement_1..3` → `MidArea` → `LateArea`) |

The layers and scale are fixed by the prompt.
3 early areas (Town 1 + Village 2, one of which is the starting point) → 3 middle areas (Town 2 + City 1) →
3 late areas (one each of Village / Town / City) spread outward radially from the center.

The saved `world_data` has 5 fields, written in this order (the reason the order affects the display is in §2.23):

```text
name / overview / structure_description / story / days_elapsed
story = {world_situation, story_flow, current_rumor, current_story_phase}
```

> I read the order of calls and the field names from the exe's constant table (the same method as §2.25).
> The order can be read but the branch conditions cannot,
> so for "if the overview is empty, `create_world_overview`", what the constants can tell us is only that the branch exists,
> and the condition itself is an inference taken from the HUD side's `内容ある` / `内容ない` (has content / has no content) branch.
> "What is saved is the rewritten one" can be seen in real saves
> (the `world_data["overview"]` of a real save is a one-paragraph summary).

To make the world exactly the text you entered, use `145_fix_world_overview`.
This MOD rereads `world_data.json` after the replacement and checks it,
so if this reading is wrong, a `WARN` appears in `out\world_overview.log`.
I confirmed in the real game that generation with an overview goes through `create_world_overview_from_plot`, and that the replaced overview reaches the story, settlements and quests (VERIFICATION.md §3.96).

Hooking `generate_new_world` can sometimes fail to be called.
The screen receives this function as an argument and holds it:

```text
scripts.hud.hud_world_generate:WorldGenerateScreen.__init__(
    self, screen_manager, generate_new_world_callback, **kwargs)
```

Replacing the module's attribute after the screen has held it does not reach the held reference.
The screen is already built before the title screen is reached (`app.world_generate_screen` in
`out\events.log`), so a wrapper that waits for the lazy import before applying may not make it in time
(an external run missed by 2 seconds, and the 3 on my machine made it).
If you hook world generation, pick a point where the caller refers to the module's attribute every time
(for saving, `save_world_json:write_obfuscated_json_file`. VERIFICATION.md §3.4).

#### Bulk generation (from main_026)

```text
title screen "World" (`世界`) → "Bulk Generate" (`一括生成`) → InstantaleApp.show_world_bulk_screen
InstantaleApp.run_world_bulk_generation(world_path, stop_event, progress)
  scripts.world_bulk_generation:BulkGenerator.run → _run
    plan_tasks(world, root)                       the order of tasks
    GameGenerationBackend.generate(task, world)   one task (scripts.world_bulk_backend)
    atomic_world_write(path, world)               writes the world after every task
  scripts.hud.hud_world_bulk:WorldBulkScreen.update_progress(state)   the screen's "done / remaining / failed"
scripts.llm.batch_worker (RequestWorker / batch_requests)   throws send failures to the caller
```

`scripts.world_bulk_*` is loaded after you press "Start/Resume" (`開始／再開`).
The loader waits for that and reapplies the MODs, but by then `BulkGenerator.run` is already running.
If you hook the start and end of a run, choose `run_world_bulk_generation`, which exists from startup (`241_` does this).

The screen's explanation reads `既存の世界の存在しない部分を一括で生成します` (generate in bulk the parts of an existing world that do not exist yet).
When you choose a world and press "Start/Resume", it sends requests for the parts not yet made before you play (settlement details, settlement quests, character details and so on) and writes what was made into the world.
I ran it twice on 2026-10-15 (both with cloud Haiku 5.5).

| Run | World | Requests sent |
| --- | --- | --- |
| 01:52 to 01:56 | A verification world (right after it was made) | 58 `npc_detail_generater` (`llm_manager`), 5 `settlement_quest_generator` (`llm_manager_world_generate`) |
| 11:48 to 11:55, interrupted | World K (after 30 days of play with the protagonist) | 6 `create_settlement_detail`, 5 `settlement_quest_generator` (both `llm_manager_world_generate`) |

- When it starts, `set_ai_models` runs and the send function is rebuilt (§2.12). A run with no tasks does not go, and ends without the image generation module being loaded. For a world whose bulk generation is finished, `plan_tasks` is not called either (2026-11-17. VERIFICATION.md §3.132)
- The screen shows the area name and "done N / remaining N / failed N" (`完了 N 件 ／ 残り N 件 ／ 失敗 N 件`). In the second run the remainder grew from 374 to 420 (apparently when settlement details are made, the characters and quests inside them are added to the remainder)
- It stops with "Stop" (`中断する`), and `中断しました。次回は残りから再開できます。` (Stopped. Next time you can resume from the remainder.) appears
- The second run advanced only 6 tasks in about 6 minutes. Running everything is expected to take hours and a corresponding inference cost
- Residents are written into the raw data by the same `save_area_json:write_area_data_to_world_dict` that builds a town, but since this is before play, the building of characters (`World.generate_character`) does not happen. `120_`, which fixes duplicate names at building time, also fixes writes made during bulk generation from version 8 (2 duplicate pairs remained among the 39 people made. VERIFICATION.md §3.101)
- The requests go through the same send function as during play, and MOD rewrites reached them (the one-line role of `144_`, the residents' appearance seeds of `132_`, and the rules of `111_`. VERIFICATION.md §3.100)
- The arguments of `run_world_bulk_generation` are `(self, world_path, stop_event, progress)`. "Stop" sets `stop_event`
- The screen's counts are passed by `progress(state)` (a function inside `WorldBulkScreen.start`, which hands off to `update_progress` through `Clock`, so it may be called from any thread). The keys of `state` are `status` (`running` and so on), `completed`, `remaining`, `failed`, `kind` and `label`. If `kind` is `portrait` and `label` is a name, it becomes the line `NPCの画像: 名前` (NPC image: name) (2026-11-17, confirmed by passing it from `343_`'s draw-only-the-diff. VERIFICATION.md §3.132)

##### Kinds of tasks and time (`241_probe_world_bulk`)

Tasks flow one at a time in order.
The only threading parts in the constants of `world_bulk_generation` are `Event` and `Lock`, and in the real game at most 1 task ran at the same time.
`batch_worker` is not a part for parallelization.
Its description is "Propagate provider worker errors to non-interactive generation jobs", and in place of the retry button during play, it conveys the failure to bulk generation.

On the night of 2026-10-15, I ran the remainder of world L to the end.
The LLM was local (llama-server's `--parallel 1`), images were sdcpp_cuda, and the resolution and sampler overrides of `343_stable_diffusion` (916 at the time) were in effect.
632 tasks in 89 minutes from 21:11 to 22:40. 0 failures.

| Task | Count | Per task | Of which image (GPU) | Number of images | What happens in one task |
| --- | --- | --- | --- | --- | --- |
| `area` | 2 | 44 s | 0 | 0 | Settlement details and quests. One task adds about 60 to the remainder (backgrounds, monsters, characters, shops) |
| `story` | 5 | 15 s | 0 | 0 | The fixed quests. One task adds 5 backgrounds and 4 to 6 monsters |
| `npc` | 71 | 1.5 s | 0 | 0 | A character's details |
| `shop` | 60 | 3.1 s | 0 | 0 | A shop's goods. One shop is split into 3 tasks, `(1/3)` to `(3/3)`. The task's `ids` are `(area, node, facility, stage)`. The requests are the same `shop_item_generator_ordinary` / `shop_additional_item_generator_ordinary` as trading (constants in the exe. `340_` replaces them by shop type. VERIFICATION §3.114) |
| `portrait` | 71 | 12.0 s | 9.0 s | 2 (sketch 1.9 s, finish 7.7 s) | A character's portrait. 5 of them did not need to draw an image |
| `background` | 316 | 7.2 s | 6.3 s | 1 | Backgrounds |
| `monster` | 107 | 14.3 s | 10.3 s | 1 | Monster images |

- Of the 5346 seconds in total, 5107 seconds were inside tasks. Images took 3746 seconds (73%), and outside images (mostly waiting on the LLM) 1361 seconds
- Between tasks was 239 seconds (4%). Reordering was 141 seconds over 632 times (each one gets heavier as the world grows), and saving was 24 seconds
- The order had 410 entries at the start of the 21:09 run (interrupted at 1 area). It grew each time an area and fixed quests were made, and reached a maximum of 638
- The order of `plan_tasks` is not the remainder. Monsters stay in the order even after being drawn (111 even after drawing 107), and the game removes them afterward. Pressing "Start/Resume" on a finished world makes it "done 0 / remaining 0" in 0.9 seconds and does not redraw
- The cloud run (11:48, Haiku 5.5) took 46 to 52 seconds per area, about the same as local

### 2.28 There are two raw-data dictionaries, and additions made during play do not reach one of them

```text
app.world_dict       worlds\<world>\world_data.json
app.save_data_dict   saves\<world>\savedata.json
```

I decoded a real save and compared them:

| | world side | save side |
| --- | --- | --- |
| Facilities (unique ids) | 228 | 230 |
| NPCs | 92 | 100 |
| Areas | 40 | 53 |
| `index` | facility 230 / npc 100 / area 53 | the same |

- The save side is a strict superset of the world side. Facilities and NPCs that exist only on the world side are 0
- What is missing is only what was born during play (2 facilities, 8 NPCs, 13 areas)
- All 13 missing areas are `dungeon_location` with `size=dungeon` (dungeons generated by quests).
  This is by design, and areas that last only for that save go into savedata only.
  They work normally (you can travel there) even though they are not on the world side,
  so "exists only in savedata" is not in itself a bug
- `index` (the numbering) has advanced to the same point on both

Only the numbering reaches both, and the actual objects are added to only one.

#### Dungeons made during play do not advance the `facility` counter

There are two functions that make a quest dungeon.

| | A town's initial quests | Quests searched for during play |
| --- | --- | --- |
| Function | `save_area_json:generate_quest_area` | `World.generate_quest_area` |
| `index['area']` / `index['node']` | advances | advances |
| `index['facility']` | advances | does not advance |

`World.generate_quest_area` starts numbering facilities from `index['facility']`, but does not write back what it used.
The next dungeon also starts from the same number, and facilities in separate dungeons have the same id.
In a real save, 6 dungeons were added between two points in time, `area` and `node` advanced by 6, `facility` did not move, and all 6 started from the same number (VERIFICATION.md §3.153).
In the real game with no MODs at all, making 2 quests also advanced only `area` and `node`.

A facility id is unique only within a land (§2.7), so this alone does not cause an overwrite.
Even if you set the counter to "largest existing + 1", it falls behind again with the next dungeon.
`152_fix_small_bugs` advances the counter before and after a dungeon is made.

The top-level keys
`areas` / `index` / `language` / `npcs` / `quests` / `story_quests` / `version` /
`world_data` are common, and only the save side has `game_variables` and `player_data`.
`free_facility_enabled` and `free_facility_programs` exist only in a world where that flag was set.

#### The fields have the same shape, but the game itself carries irregularities

Neither a copying process nor a comparing process should assume the fields are complete (measured):

| | Complete | Missing |
| --- | --- | --- |
| Facilities | 284 with 8 fields | 18 with 7 fields, lacking `tier` |
| NPCs (save) | 92 with 33 fields | 8 with 32 fields, lacking `speech_style` (all were born during play) |
| NPCs (world) | 81 with 33 fields | 11 with 29 fields (not updated once since generation) |
| Areas | 13 fields | The order of fields comes in 2 ways (44 and 9). `guard_npc` exists in some only on the world side |
| Nodes | 7 fields | Complete |

There are also 81 NPCs with 33 fields on the world side.
`world_data.json` is updated during play too
(the last four fields are in the savedata form. §2.23).
It is written at save time (the last time of 3 saves matched the update time of `world_data.json`.
What writes is `scripts.save_codec:write_obfuscated_json_file`, which `modfacility` hooks to remove `mod:` facilities).
Updates do arrive; only the additions do not.

#### Symptom

Choosing "Trade" (`売買する`) at a facility that was born during play makes the thread crash.

```text
File "instantale.py", line 3080, in shopping_start_method_1
KeyError: '229'
  area_id = '8'   node_id = '32'   facility_id = '229'
```

The three ids are local variables, not arguments.
`shopping_start_method_1` takes no arguments other than `self`
(a MOD that tried to pick them up from the arguments recorded `args=() kwargs=[]`).
I cannot read where they are obtained from, so do not try to reproduce these three from outside.
The player can stand at that facility and press the button,
so the facility does exist on the side of the assembled `Area` / `Node` / `Facility`.

> The lookup target is `app.world_dict` (confirmed).
> When I copied one facility and one owner from `app.save_data_dict` into it,
> the same shop opened on the spot. The copied contents were saved, and the facilities in `world_data.json` grew from 228 to 229.
>
> However, the route of the reference remains unreadable.
> The side that fixes this should not go out to reproduce the route, and should start from the key of the `KeyError`
> (the exception itself holds what it failed to look up).
> Do not assume what kind of id the key is either.
> The numbering is split by kind (`index` has 6 lines: `area` / `node` / `facility` /
> `npc` / `item` / `quest`), and the same number exists in a different kind
> (for a shop where the whole node is missing, it crashes on the node id. Reproduced offline).

### 2.29 Text goes through `scripts.languages:tr` as a single path (except the field at the top of the screen)

`scripts.languages` is the entry point of multilingual support.

```text
scripts.languages:tr(text)          a Japanese sentence → the sentence in the current language
scripts.languages:translate_dict    an exact-match table ({Japanese: {'ja':…, 'en':…, 'zh-Hant':…}})
scripts.languages:pattern_dict      a regular-expression table ([(compiled, {'ja':…, 'en':…, 'zh-Hant':…})])
scripts.languages:language          the current language (measured `'ja'` and `'en'`)
```

The languages in the table are `ja` / `en` / `zh-Hant` / `ru` (measured on 2026-12-07).

`tr` is not a function for the screen only.
Some of the instruction texts the game sends to the LLM are in the same table too
(`recruitment_responseとして返答を記述。…前払いで(\d+)ゴールドの雇用費を提示する。`
(write the reply as recruitment_response. ... present a hiring fee of (\d+) gold paid in advance.)
has `en` and `zh-Hant` entries side by side).
Text shown on screen and text that goes into prompts pass through the same function,
so rewriting the return value changes both at once.
However, the table is mostly short on-screen sentences (602 exact matches and 126 regular expressions; 7 instruction texts exceed 100 characters),
and most of the prompts in English display come not from `tr` but from separate modules rewritten in English (§2.12.3. Measured with English display on 2026-12-07).
A MOD hook that matches the sentences of Japanese prompts needs patterns fitted to the sentences of the per-language module under English display.

`tr` is copied into 25 modules with `from scripts.languages import tr`
(`__main__` and `scripts.*`).
When you hook it, the aliases have to be rebound (the loader's `alias_scan` does this by default. `TECH.md` §4.1).

The numbers are filled in before `tr`.
The `pattern_dict` argument side is `(\d+)ゴールドを稼いだ。`
(earned (\d+) gold) and the return side is `\1ゴールドを稼いだ。`,
so what `tr` receives is a sentence that already has the number in it, and what it returns is a finished sentence.

#### There are two notations for currency

The currency of the game without MODs is "Gold" (`ゴールド`), and it is written in two ways (both measured from strings in the build):

| Form | Actual text |
| --- | --- |
| Long form | `1000ゴールドを支払った。快適な旅だ...` / `務め終えた。(数)ゴールドを稼いだ。` / `(数)ゴールドの報酬を受け取った。` |
| Short form | `馬車(1000G)` / `犬小屋(0G)` `簡易寝台(10G)` `個室(100G)` `高級個室(1000G)` / `自由権(1,000G)` `市民権(10,000G)` `貴族権(1,000,000G)` / `雇う((数)G)` `治療を受ける((数)G)` `訓練を受ける((数)G)` / `<行動>(数)Gを手に入れた。` |

In English display the long form is ` gold` (`You paid 1000 gold.`),
and only the money label is `Gold:`.

Both also appear on the instruction text side:

```text
必ず前払いで(数)ゴールドの雇用費を提示する。
治療依頼の場合: … 前払いで(数)Gの費用を提示する。絶対に値引きはしない。
前払いで簡易寝台10G、個室100G、高級個室1000Gが必要な事を説明する。
市民権を10000G, 貴族権を100000Gで購入できる。
```

The prices of freely generated facilities (§2.21) pass in the form of the template before filling
(`傷薬を煎じてもらう({price.salve}G)`).

An item's `買価` / `売価` (Buy Price / Sell Price) (§2.13.2) is a number only, with no unit.

> The attribute that holds the amount itself is `player.gold` (§2.13.2 / `TECH.md` §5.1),
> and it has nothing to do with the notation.

#### The ability field at the top of the screen does not go through `tr`

This is where the money appears on screen, and only this field is not in the translation table.

```text
scripts.hud.new_hud:InstanTaleHUD.status_texts            <StringProperty>
scripts.hud.new_hud:InstanTaleHUD.update_status_texts(self, instance, value)
```

`status_texts` is one newline-separated string, and the rendered result goes into `status_label`.
Measured (`206_probe_quest_flow` records the first 40 characters):

```text
Atk:<n>(+<n>)\nDef:<n>(+<n>)\nExp:<n>/<n>\nGold:<n>\nAge:<n>\nSta:…\nLocation:…
```

The headings `Atk` `Def` `Exp` `Gold:` `Age:` `Sta` `Location` are
constants that stay in English inside the build, and are in neither `translate_dict` nor `pattern_dict`.
This is why `Gold:` appears even when you play in Japanese.
It does not change when you switch the language.
On the real game's screen too, it showed `Gold:<number>`.
It is an integer with no digit grouping and no unit.

> The name of the currency is spelled three ways.
> `ゴールド` in the text, ` gold` in English display, and `Gold` at the top of the screen.
> The side that replaces the name should catch all three
> (if you catch only the two in the text, only the top of the screen stays in English. This happened with `130_`).

The Japanese `所持金` (Money) is a different thing: it is a heading on the character creation screen
(the side that lines up with `筋力` `器用` `耐久` `知力` `判断` `魅力` `所持金`. The attribute is `gol`).
That one goes through `tr`.

> The watch function renders the `value` it is given (confirmed.
> VERIFICATION_LOG.md §2.64).
> Just replacing `value` changes the screen, and
> `self.status_texts` is not reread.
> It is compiled to native code and unreadable, so
> this was not learned by reading the implementation but by looking at the label after drawing
> (the fallback route of `130_` never ran once).
> It could reverse if the build changes, so the side that rewrites it should keep the fallback.

How `status_label` is laid out (2026-11-07, world F, window 1920×1080, values read at dpi 96):

| Item | Value |
| --- | --- |
| Box | pos (49.9, 61.1), size 361×299.4. `text_size` is the same |
| Alignment | `halign='left'`, `valign='top'` |
| Text | `font_name='MisakiGothic'`, `font_size=20`, one line is 34px at `line_height=1.2` |
| Top of the icon | y=87.8. 272.7px from the label's top of 360.5, which 8 lines reach exactly |

- A long Location wraps at the box's width
- Lines beyond the box's height are not drawn. The height of `text_size` is the same as the box, so building a 10-line string at line spacing 1.2 cuts off at 8 lines and does not remain in `_cached_lines` either. To count lines, build a separate `CoreLabel` with the `text_size` height set to None using `render(real=False)`
- Line spacing does not change the wrapping. The height of one line is 34px at 1.2, 31px at 1.1, 29px at 1.0, 26px at 0.9 and 23px at 0.8

The window size and the UI (2026-11-07, real game on a 2560×1440 main screen):

- The size at launch is `ui_setting.window_size` in `%LOCALAPPDATA%\Darmabeko\Instantale\config.json`. The default of the bundled `config.json` is 1152×864 (4:3)
- The actual window may open at double the setting. Setting → actual: 400×300 → 800×600, 1024×768 → 1536×1152, 1152×864 → 1728×1296, 1280×720 → 1920×1080, 1600×900 → 2400×1350, and 1600×1200, 1920×1080 and 2560×1440 are 1x. I saw only the multipliers 1, 1.5 and 2. How it chooses is unread (`scripts.functions:apply_window_size`)
- The UI is built at the window size at launch. The text of `status_label` is decided by the actual window height: 11 at height 600, 13 at 720, 16 at 864, 20 at 1080, 22 at 1200, and 27 at 1440 (roughly height ÷ 54). Changing the window after launch does not change the text or icon size. To check the look by size, restart at that size
- The width of `status_label` is 0.188 of the window width at 16:9 and the same ratio at 4:3, so 4:3 has a narrow width for the text and more wrapping

#### 2.29.1 Gaps in the English table, and rows hidden by earlier rows (measured in English, 2026-12-08)

Every row of the tables has the four languages `ja` / `en` / `zh-Hant` / `ru` (all 602 exact-match rows and 126 regex rows).
Even so, some text is shown in Japanese in English. There are three causes.

1. The table has no row.
   The game's Russian version fills the gaps in the table with `EXTRA_TRANSLATIONS` (77) and `EXTRA_PATTERNS` (32) in `scripts.russian_text`.
   There is no English fill-in: all 77 exact-match entries and 31 of the regexes are missing from the table.
   The colosseum reception text and `申し込む`, the gambling screens, inn room names (`個室` and others) and record headings (`労働の記録` and others) fall here
2. Hidden by an earlier row.
   `tr` looks up the regex table from the top and, at the first row that hits part of the text, replaces only the part that hit (the same result as `re.sub`).
   If an earlier row also hits the text of a later row, the later row is never used
3. The partial replacement breaks text. By the same mechanism as 2, a row hits part of unrelated text

Hidden rows and broken text (checked by looking up sample text matching each row's regex in the real game's table):

| Text | Earlier row that hits | Result in English |
| --- | --- | --- |
| `14日前-7日前` (row 114 `(.+)日前-(.+)日前`) | Row 113 `(.+)日前` | `14日前-7 days ago` |
| `行動: プレイヤーは雇用費を支払い、〈名前〉はパーティに加入した。` (row 23) | Row 20 `行動: (.+)はパーティに加入した。` | `Action: プレイヤーは雇用費を支払い、〈名前〉 joined the party.` |
| `〈名前〉はいまや仲間と呼べる。` (row 90) | Row 27 (the same regex. Its English translation ends with `。`) | `… can now truly be called a companion。` |
| `<行動: 〈品〉を購入した。>` (row 13) | Row 12 `(.+)を購入した。` | `Purchased <行動: 〈品〉.>` |
| `プレイヤーは〈場所〉から〈場所〉に移動した。` | Row 29 `(.+)は(.+)から(.+)に移動した。` | `プレイヤー moved from … to ….` |
| `必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること` (one line of a prompt) | Row 115 `(.+)日` | `必ず days本語で、以下のjsonスキーマに準拠した構造で出力すること` |

Rows 36 and 48, 19 and 119, and 9 and 118 are also pairs with the same regex or hitting the same text, but their English translations are the same or differ only in wording, so there is no harm.
The fix is `151_fix_language_gaps`.

### 2.30 How NPC images are made (measured with `131_`)

`image_generation.sdcppcuda.image_generation_creature` makes the images of characters, enemies and monsters
through a single route. The 5 files that remain in each NPC's folder
(`%LOCALAPPDATA%\Darmabeko\Instantale\worlds\<world>\characters\<name>\`) are
the order of the process as it is:

| File | Size | Process |
| --- | --- | --- |
| `generated_image.png` | 512x1024 | The SD output. `detect_face_coordinates` runs on this |
| `no_bg_image.png` | 512x1024 | The image with the background removed (`remove_background`. The rembg sidecar) |
| `pixelated_image_original.png` | 165x330 | The second of the return value `(input as is, shrunk image)` of `pixel_art_process(image)` |
| `reduced_color_image.png` | 330x660 | The above stretched 2x and color-reduced with `reduce_image_colors` (64 colors in main_026; it was 16 before). The portrait. This is what you see during conversation |
| `face_image.png` | 165x165 | The face cut out of the portrait |

- The fineness drawn is discarded by `pixel_art_process`. It is shrunk to 165x330 and stretched 2x,
  so the portrait's content is worth 165x330. The pixel-art-leaning style is made by this process
- The 2x stretching is in compiled code between `pixel_art_process` and `reduce_image_colors`, and cannot be hooked
- `image_generation_creature` and `image_generation_background` each hold the functions `pixel_art_process` / `reduce_image_colors` of `scripts.image_processing`
  separately through `from ... import`.
  To hook only one, apply it to the copy's side with `alias_scan=False`.
  The two face functions (`detect_face_coordinates` / `extract_and_save_face`) have the same relationship:
  `image_generation_creature` holds a copy of `scripts.image_processing.face_crop`
- Shrinking, color reduction, face detection and face cutting go through the same functions for NPCs and enemies, so they cannot be told apart on the process side.
  They can be separated only at two entry points:
  `generate_enemy_image(world_name, race, name, appearance, size, positive_prompt=None)`
  (monsters and guards) and
  `generate_enemy_image_from_character(world_name, name, fullbody_path, size)`
  (an NPC's image for battle). `131_` hooks these, sets a flag on the thread, and
  while inside them, skips the portrait processing and the face processing
- The SD process settings (`highres_upscale` / `highres` in `character_generation_quality`) do not change the size that arrives here.
  Even if a proxy MOD draws at 640x1216, what is passed to this route is 512x1024

Enemy and background images remain in other places in the same world's folder (2026-10-28).

| Kind | Where | Background-removed image |
| --- | --- | --- |
| Portrait | `characters\<name>\` | `no_bg_image.png` |
| Enemy / monster | `monsters\<name>\` (`base_image.png`, `pixelated_image_resized.png`, `reduced_color_image.png`, `add_border_image.png`) | `base_image.png` (RGBA. At the size it was drawn) |
| Background | `backgrounds\<place name>\` (`image.png`, `prompts.json`) | `image.png` (backgrounds are not removed. At the size it was drawn) |

The "Regenerate Image" (`画像の再生成`) button on the settings screen (the gear) calls `InstantaleApp.regenerate_current_image`.
What draws is a worker thread (`_regenerate_current_image_thread`), which, depending on the current screen,
branches to one of `_regenerate_conversation_character_image` (the conversation partner), `_regenerate_background_image` (the background) and
`_regenerate_first_enemy_image` (the first enemy in battle) (the recon names. The inside is unreadable).
For the conversation partner, it redraws from `generate_character_image`.
It only rewrites the file of the same name after drawing, and does not delete the current image before drawing (measured with `343_`'s redraw).
After you press it, the game closes the settings screen.

The settings screen is opened and closed with `InstanTaleHUD.toggle_setting_window_visibility` (measured 2026-10-28).
The frame is `setting_window_layout` (a FloatLayout, with `pos_hint` `center_x` 0.5 and `center_y` 0.68), which is 500x525 when open and 0x0 with opacity 0 when closed.
The 3 buttons inside (`setting_window_shutdown_button` / `_return_to_title_button` / `_regenerate_image_button`) are standard Kivy `Button`s (375x100, MisakiGothic 25, empty `pos_hint`), added to the frame each time it opens and removed when it closes (they have no parent while closed).
The order from the top is quit, title, regenerate, with 62.5 margins top and bottom and 50 between.
The button's dark base is `canvas.before` (color 0.07, 0.06, 0.05, 0.5), and the light edge is 4 thin rectangles in `canvas.after` (color 0.8, 0.78, 0.76), drawn the same way as the loader's `ui.popup_button`.
When you open it from a drive script, call `InstantaleApp.toggle_setting_window`. The opened form is built on the next frame, so if you read it in the same call it is not yet laid out.
Calling the HUD's `toggle_setting_window_visibility` directly makes the game crash with `AttributeError: 'InstanTaleHUD' object has no attribute 'close_button_binding'` (2026-10-29).
Whether it is open is judged by the frame's size (the frame stays attached to the screen even when closed).
The button with the book icon at the lower left also opens this settings screen.
The protagonist's character sheet (the portrait appears in `character_image_right`) is opened and closed with `InstantaleApp.toggle_character_sheet_window(0)` (0 is the protagonist). The face frame in the right-hand column is not a pressable part.

An enemy's `monsters\<name>\base_image.png` is the image as drawn, with the background still on.
The form the game removes the background to is in the transparency of `pixelated_image_resized.png` (256x256) and `reduced_color_image.png` (128x128).
If a bright background gets into the drawn image, the background removal erases the subject along with it, and only the outline remains on the battle screen (2 times with `343_`'s redraw. VERIFICATION.md §3.65).
For the inn's doghouse room, no new background is drawn and the game's default background is shown.

#### The enemy image process (measured 2026-11-06)

The order inside `generate_enemy_image` differs from the portrait's.
`size` is `small` / `medium` / `large`, and the shrink target is 96 / 128 / 200.

| Order | Process | Size for a medium enemy |
| --- | --- | --- |
| 1 | `generate_image_real_lcm` | The drawn image (a 512 to 1024 square depending on the preset) |
| 2 | `remove_background` | Same |
| 3 | `pixel_art_process(image, 128, 128, num_colors='16')` | `(input as is, 128x128)`. The game uses the second |
| 4 | `add_border_to_image` | 128x128. Adds a white border of a fixed number of pixels |
| 5 | `apply_dark_fantasy_tone` (no arguments) | 128x128. With the defaults `color=0.3`, `contrast=1.5` and `brightness=0.8`, it lowers color to 30% and raises contrast, and `randomize=35` adds noise (saturation drops to about half for every enemy. VERIFICATION.md §3.43) |
| 6 | `reduce_image_colors(image, 64)` | 128x128 |
| 7 | Stretch 2x and save (cannot be hooked) | 256x256. The `pixelated_image_resized.png` that the battle screen reads |

- The prompt (the log and save of `343_`): the positive is `masterpiece,high quality,full body,creature,(<race>:1.1), <appearance>,(plain background,black background:1.1), <lora:LCM_LoRA_Weights_SD15:1>`, and the negative is `nsfw,human,girl,women,people,(worst quality, low quality:1.4), multiple characters, (sketch, comic, anime)`.
  The negative `human,girl,women,people` goes in even when the race is human.
  Colosseum opponents are human, the race is `human man` for men and `human woman` for women, and the size is `medium` (for women, the sentence sent remained in `current_enemy_data.<name>.config.image_generate_prompts` of the save. Depending on the world, `dark fantasy,` goes before `full body`). The size is a 512x512 square
- The return value is `(the path of base_image.png, the path of pixelated_image_resized.png, the positive prompt, the negative prompt)`
- The 2x in step 7 looks at the actual size of the incoming image. If you pass 1024x1024, it saves 2048x2048
- The `size` of `generate_enemy_image_from_character(world, name, full-body image path, size)` is a dictionary `{"width": …, "height": …}`, and it calls `pixel_art_process` with keywords (`pixelation_width` / `pixelation_height`).
  It does not go through the border, tone and color reduction, stretches 2x, saves to `characters\<name>\opponent_image.png`, and returns that path as a string.
  If the `<name>` folder does not exist, saving gives `FileNotFoundError`
- The battle screen's image is the `scripts.hud.new_hud:NearestNeighborImage` in `hud.enemy_images[enemy name]`.
  `on_texture` sets both `mag_filter` and `min_filter` to `nearest`
- The widget's size is not decided by the real size. It stays 240x240 for both 192x192 and 1024x1024 (`fit_mode` is `contain`).
  The part decided by the screen size and the number of enemies is not measured
- A quest's enemies reuse an image of the same name if one exists, so a new one may not be drawn (the same as the records of VERIFICATION.md §3.65). For redrawing, "Regenerate Image" on the settings screen works on the first enemy in battle

#### The background-removal model (measured 2026-11-06)

`scripts.image_processing.request_remove_background:remove_background(image, use_rembg_alpha_matting=True)` calls `POST /remove` of `bin\rembg_sidecar\rembg.exe`.
The sidecar's port changes at each launch (it goes into `url`), the only argument is `alpha_matting`, and the model is fixed to u2net.
`generate_enemy_image` calls this function on the same thread as the entry point.
The game folder's `runtime\models\u2net\` has `u2net.onnx`, `isnet-anime.onnx`, `u2netp.onnx` and `u2net_human_seg.onnx`.

Enemies are drawn with `(plain background,black background:1.1)`, but which images lose their subject differs by model.

| Model | Tends to remain | Tends to vanish |
| --- | --- | --- |
| u2net | Creatures, machines | Humanoids with many decorations |
| isnet-anime | Humanoids, decorations | Creatures, machines |
| u2net_human_seg | Parts of humanoids | Non-humanoid enemies. Humanoids also lose a lot |

The game's process carries the transparency as it is, so when the subject's transparency is low, only the outline lines remain in an image that has been coarsened.

#### The background process

The order is `generate_image_real_lcm` → `pixel_art_process(image, 512, 256)` → `apply_dark_fantasy_tone` → `reduce_image_colors(image, 16)`.
`pixel_art_process` calls the copy in `image_generation_background`, and the tone and color reduction call the attributes of the `scripts.image_processing` module.
Portraits and enemies hold `from` copies of all three, so hooking each one's location with `alias_scan=False` works on only one of them.
If you pass `randomize=0` to `apply_dark_fantasy_tone`, `np.random.randint` raises `ValueError: high <= 0` and the generation thread dies.
The lower bound of 1 only drops pixel values by at most 1.

#### The face

- `detect_face_coordinates(image, cascade_path, padding=0.25, crop_size=256)` returns
  a box 256 on a side as `(left, top, right, bottom)`. If none is found, `None`.
  The box is positioned at the detected face's center minus 128 (fractions are truncated), and stops at the image's edge
- It is called twice per character. In the order `lbpcascade_animeface.xml` → `haarcascade_frontalface_alt.xml`,
  and `cascade_path` is passed with the folder, as `runtime/models/face_recognition/<name>`.
  If you call it with only the file name, the cascade cannot be read and it gives `None`
- The sensitivity is OpenCV's default (`scaleFactor 1.1` / `minNeighbors 3`). On 364 characters on my machine 16% missed,
  and it differs from 2% to 35% by world (art style). It misses on dark and low-contrast images
- `extract_and_save_face(pixelated_image, coordinates, output_path)` shrinks the box by the constant 330/512 and then
  cuts it from the portrait. It is not derived from the portrait's actual size, so changing the portrait's size shifts the face
- When it was not found, the full body (the portrait passed through `pixel_art_process` again to 16x32 and stretched 2x
  to 32x64) takes the place of the face

### 2.31 Portrait paths and where saves live (from the work on `323_`)

```text
%LOCALAPPDATA%\Darmabeko\Instantale\
├─ saves\<world name>\savedata.json          the world being played (`app.save_data_dict`)
├─ worlds\<world name>\world_data.json       the world's skeleton (`app.world_dict`)
└─ worlds\<world name>\characters\<name>\    portraits
```

The background is `worlds\<world name>\backgrounds\<facility name>\image.png`. The room for a stay is
`backgrounds\<facility name> - room(<grade>)\image.png` (the grade is `luxury_suite` and so on. Confirmed in a real save), and
`change_background_image_to_inn_room(quality)` sets this image into `game_variables["location_image"]`.
Loading shows the image of this value (§2.3).

`change_background_image_from_location_id` always crashes when called.
Inside the function it reads `self.app`, but `InstantaleApp` has no such attribute
(an `AttributeError` at `instantale.py:2349`).
In the game without MODs, the only thing that goes through this route is a socializing scene where the partner is at a different facility,
and a stay that completes inside an inn does not call it.
When a MOD adds places to stay, it goes through here, so hook it, catch only the `AttributeError`, and let it go on.
Only the image does not change, and the description and affinity changes still run (if you do not catch it, none of the processing after it runs).

It is not in the install folder.
Next to the Epic version's `instantale.exe` there was neither `saves` nor `worlds`.

`image_src` is stored as an absolute path of the machine that wrote it.
If you bring in a world made on another machine, it points at someone else's user name and does not exist
(in one world, 93 of 95 people were `C:\Users\<user name>\...`).
If you keep only the part after `worlds` and reconnect it to the location of your own data, it is found (`carryover.local_path` of `323_`).

The game itself also reconnects the path to your local location when you talk to that character (at the start of the conversation), and saves it.
It does not fix them all together at load time (2026-10-06. Twice, with worlds made on another machine. When I talked to a character whose path was still the other machine's, it was the local path by the time the conversation screen appeared. The image was not remade. Of the 98 people in the world, 11 had a local path and the others were still the other user's folder. I did not count whether all 11 were people who had conversed).
Joining the party happens inside a conversation (`雇いたい` (I'd like to hire you.)), so companions in the game without MODs are always fixed before they join.
Only a character put into the roster without going through a conversation stays in a party with the other machine's path, and no bundled MOD has that route
(the only one that calls `add_party_member` is `336_`'s cellmate, who is a character newly made on this side, so the path is local from the start).
When I tried putting one into the roster by script, the face in the game's own party panel became a white frame, and `404_`'s portrait became a white board covering the scene (VERIFICATION_LOG.md §2.90).
It happens only in limited cases, so `404_` is not handled for it (a decision of 2026-10-06).

The size of `face_image.png` is not uniform.
Of 194 real data entries, 144 are 165×165, 40 are 32×64, and the other 10 vary.

#### Facilities do not exist until generated. Once generated, a guild and an inn are both present

Of the 45 non-dungeon areas in 5 worlds,

- the 33 that have facilities all have both a guild and an inn
- the remaining 12 have 0 facilities (not generated yet. They are made on the first visit)

A "town that has an inn but no guild" does not exist in the generated data.

#### NPCs have no equipment

The `equipments` of all 369 characters in 5 worlds are empty.
28 of them (7.6%) hold items in their inventory (`inventory`).

#### The world list screen reads every world's data, and one unreadable file crashes it

"Start" on the title screen (`InstantaleApp.show_world_choice`) builds a new
`scripts.hud.hud_world_choice:WorldChoiceScreen` every time it is pressed.
The order inside `WorldChoiceScreen.__init__` (in the real game on 2026-12-12. Measured by replacing the dict it read with a dict that records the keys looked up):

1. It copies the bundled starter worlds that are missing from `worlds\` out of `presets\worlds\` (`ensure_preset_worlds_installed`).
   After moving a folder away and opening the list, a folder with the same contents was there again
2. For each folder in `worlds\` it reads `world_data.json`.
   The reader is `read_json_with_obfuscation_fallback` of `scripts.save_codec`, which the screen's module imports under the same name.
   Folders without `world_data.json` are not read
3. It looks at `language` in the dict it read (checks with `in`, then looks it up).
   A world whose language differs from the display language ends here and does not appear in the list
4. For a matching world it looks up `name` in `world_data`, and if `saves\<world name>\savedata.json` exists it reads that with the same function and looks up `name` in `player_data`

Worlds in another display language (worlds that do not appear in the list) are still read in step 2.
The bundled starter worlds exist per language, so the files of worlds you never played are read here too.

The reader raises `ValueError` (`セーブデータの読み込みに失敗しました`) when the file can be read neither as plain JSON nor as JSON with the XOR removed.
`__init__` does not catch it, so the game ends with an exception on the main thread.
With one extra folder holding a `world_data.json` whose bytes are all 0, "Start" ended the game even though the other worlds were readable.
The save is read with the same function, so the same happens when `savedata.json` cannot be read.

When step 2 returns a dict whose `language` matches no display language, the game skips that world in step 3 and does not read its save.
`152_fix_small_bugs` uses this to skip unreadable worlds (VERIFICATION.md §3.154).

### 2.32 After the protagonist dies, you can create a new protagonist in the same world (the save is rebuilt from `world_data.json`)

There is one save per world (`saves\<world name>\savedata.json`. §2.31).
When the protagonist dies, you can create a protagonist again in the same world and play.
At that point the game rebuilds `savedata.json` from `worlds\<world name>\world_data.json` (the skeleton).
It becomes the same world in its initial state, with no NPC memories and no progress.

What I saw in real saves (world A. The previous protagonist's backups are 12 zips in `backups\`):

| | Previous protagonist (A) | New protagonist (B) |
| --- | --- | --- |
| `player_data.name` / `experience_level` / `age` | Protagonist A / 80 / 25 | Protagonist B / 1 / 23 |
| `world_data.days_elapsed` | 2175 | 390 (the value on the `world_data.json` side) |
| `index.facility` / `index.item` | 317 / 62 | 318 / 90 |
| `game_variables.quest_log` | 27 entries | 0 entries |

The save has no id that tells playthroughs apart.
Even the fields of `player_data` that look unchanged since creation change while you play:
`original_ability_scores` changed once between Lv1 and Lv60 (only the first of the 12 backups had a different value),
and `age` advances from 22 to 25. What did not change were `name` / `category` / `look_description` / `image_src`.
`memory.brief_summary` stays at "Game Start" (`ゲーム開始`) even at Lv80.

There are three entry points in the game:

| Entry | What it is | Basis |
| --- | --- | --- |
| `InstantaleApp.load_game_new(world_name)` | Continue (the title's Load) | `224_` measured before and after across 6 loads (VERIFICATION.md §1). `107_` / `110_` / `120_` hook it as the load point |
| `scripts.hud.hud_charamake:CharacterCreateScreen.start_story(instance)` | Confirming the creation screen | `214_` hooked it |
| `InstantaleApp.start_game(world_name)` | Called from creation | `123_` hooks it. A continue does not go through it (VERIFICATION.md §3.129. The only caller is `fade_out_step` in `create_world.py` after creation) |

The order inside `start_game` (VERIFICATION.md §3.129 and the records of `214_`):

1. Calls the creation screen's `scripts.create_world:CharacterVM.to_dict()`. The return value has the new protagonist's `name`
2. Builds the save from the skeleton and runs it through `World.__init__`. The save at this point does not yet have the protagonist's name (the loader fills in the playthrough key with the name from step 1. `TECH.md` §5.4)
3. The protagonist's `Character.__init__`

If you recreate without closing the game, at the moment of entering `start_game`, `app.player` still points at the previous protagonist.

The skeleton's NPC inventory contained items that a MOD gave to a companion (the starting equipment of `407_`).
In the new protagonist's world too, they remain in that NPC's inventory without being equipped.

For the same reason, if a MOD rewrites the roster (`adventurer_npcs`), location (`current_area` / `current_location`), level, or affinity in the skeleton (`app.world_dict`), the next protagonist's world starts from those values.
Write changes that belong to one playthrough only on the save side (the loader's `npcs.save_stores` / `set_location`, and `npcs.enroll(..., skeleton=False)`. VERIFICATION.md §3.53).
As for affinity, `npcs.set_affinity` up to v1.22.0 and `npcs.make_npc` up to v1.24.0 also let it reach the skeleton.
The skeleton can also keep relationship marks (such as `同行中`), the conversation count, the records of conversations and events (`current_log` / `life_log`), and a location inside a quest dungeon (confirmed in 5 worlds).
Most of the people with these were residents of towns generated during play, and adventurers who appear to have been recruited by `320_` up to version 9, and the dates of the records cluster around when they were made.
For things generated during play, the game puts one and the same object (the same dictionary or list) in both the skeleton and the save, so changes reach both until the next load (measured without MODs. VERIFICATION.md §3.161).
What becomes the same object: on arriving at an ungenerated town, the whole dictionaries of its people, the town's `nodes`, `adventurer_npcs` and `quests`, and the quests with their dungeons; on generating the details of a person you talk to for the first time, `skills` and `image_src`; on generating a shop's lineup, `goods` in `config`; on generating a colosseum opponent, the entries inside `enemy_data` in `config`.
In every one of these, the empty lists of each town and the empty lists in people's `equipments` and `memory` become the same objects as well.
The numbering counters (`index`) stay the same object from the first save on.
Right after a load and right after a new protagonist starts, nothing is the same object.
A companion's belongings get into the skeleton only when the companion was hired in the session in which you arrived at that town (the belongings of a companion from an already generated town go into the save only).
`152_fix_small_bugs` replaces the skeleton side with copies right before each save (except `index`).
Conversations with residents who were already there, and generating their details, left nothing in the skeleton (VERIFICATION.md §3.53).
The values in the skeleton may also have been written on purpose by the player, for example with a save editor, and cannot be told apart from leftover records.
The loader does not rewrite these in the skeleton. When a new protagonist's world already contains them, it writes one line to the log (`npcs.install_trace_notice`. TECH.md §3.2.3).

If you look up a MOD's saved data (`state\<MOD>\`) by world name alone, the buildings the previous protagonist built and the contracts they made
carry over to the new protagonist (the real-game run of `331_`. The new protagonist was welcomed as an investor in the previous protagonist's facility).
What has the same lifespan as the save is kept by world x protagonist (`state.playthrough_key`. `TECH.md` §5.4).
If you recreate with the same name, the key is the same too, so when a new protagonist is started the loader sets that world's saved data aside (`TECH.md` §5.4, "Setting aside when a new protagonist is started").

### 2.33 Image generation backends and exits (measured with `230_`)

For the image generation modules, only the family of the chosen backend is imported.
The choice is `ai_setting.local_model_setting.sd_backend.name` in `config.json` (the same file as §2.12.1).
I ran all 4 in the real game.

| `sd_backend.name` | Upper layer (shows the kind) | Exit (the generation itself) |
| --- | --- | --- |
| `sdcpp_cuda` | `image_generation.sdcppcuda.stable_diffusion_manager` | `sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_vulkan` | `image_generation.sdcppvulkan.stable_diffusion_manager` | `sdcpp_vulkan.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_cpu` | `image_generation.sdcppcpu.stable_diffusion_manager` | `sdcpp_cpu.stable_diffusion:StableDiffusion.generate_image` |
| `diffusers_openvino` | `image_generation.diffusers_openvino.stable_diffusion_manager` | `optimum.intel.openvino.modeling_diffusion:OVStableDiffusionPipeline.__call__` |

The names cannot be assembled.
Under `image_generation.` the underscore disappears (`sdcpp_cuda` becomes `sdcppcuda`), and on the `sdcpp_*` side it stays.
The exit of `diffusers_openvino` is outside the game's package (optimum).
Only the sdcpp family's `stable_diffusion_manager` holds the class as an attribute,
so the only way that works for all four is to look up the exit's class from the type of the running `txt2img_pipe`.

#### One exit per family

All 6 real-game generations went through the exits in the table above, and `upscale()` and `generate_video()` were called 0 times.
The two stages of the portrait (256x512 of `generate_image_anime` and 512x1024 of `image_to_image_anime`) use the same exit too,
and the "upscale" in `character_generation_quality = 'highres_upscale'` means img2img, not `upscale()`.

The argument names change by family.

| | sdcpp family | `diffusers_openvino` |
| --- | --- | --- |
| Size | `width` / `height` | `width` / `height` |
| Sampler | `sample_method` / `sample_steps` / `cfg_scale` / `scheduler` | `num_inference_steps` / `guidance_scale` |
| Seed | `seed` (measured `-1`) | Not observed in measurement |
| img2img | `image_to_image_anime` goes to the same exit with `init_image`. The exit's `strength` default is 0.75 | The function itself does not exist |
| LoRA | The game adds `<lora:...>` between the upper layer and the exit | The concept does not exist (neither `lora_dir` nor `taesd_path`) |

When you pass `init_image` to an sdcpp-family exit, make the image's size the same as `width` / `height`.
If not, native code inside the exit gives `OSError('exception: access violation writing 0x0000000000000000')` (2026-10-28, all 24 times).
The game does not crash; it comes back as an exception.
If you match the sizes, img2img can be drawn with the txt2img parts as they are, on both SD1.5 and SDXL.

Values without MODs (`sdcpp_cuda`, measured):

| Kind | Size | Sampler / steps / cfg | Function it goes through |
| --- | --- | --- | --- |
| Background | 1024x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| Portrait, stage 1 | 256x512 | `euler_a` / 20 / 8 | `generate_image_anime` |
| Portrait, stage 2 (img2img) | 512x1024 | `dpmpp2m` / 15 / 7 | `image_to_image_anime` |
| Enemy / monster | 512x512 (stage 1 only) | `lcm` / 5 / 1 | `generate_image_real_lcm` |

The quality setting changes the portrait's route.
`highres_upscale` goes through the two stages above (`generate_image_anime` and `image_to_image_anime`),
and `highres_faster` draws in one LCM pass (`generate_image_real_lcm`, 512x1024) (measured).
`highres` is one pass of the stage-1 function (`generate_image_anime`), drawing 512x1024 with `euler_a` / 20 / 8 / `default` (measured 2026-11-25. It does not go through stage 2).
At every quality, the portrait's process was `pixel_art_process(image, pixelation_width=165, pixelation_height=330)` and `reduce_image_colors(image, 64)` (the same day, a saved copy of how `343_` calls it).
The stage-2 arguments of `highres_upscale` are `dpmpp2m` / 15 / 7 / `karras` and seed -1.
If the enemy/monster quality (`monster_generation_quality`) is `highres`, enemies too are drawn in one pass of the stage-1 function, 512x512 with `euler_a` / 20 / 8 / `default` (the same day, 2 enemies through `generate_enemy_image`. It does not go through stage 2).
`343_`'s sampler is looked up by stage, so here the enemy is drawn with the "stage 1" values, not the "LCM stage" ones.
A run that goes through the LCM process has `<lora:LCM_LoRA_Weights_SD15:1>` in the prompt.

Enemies and monsters take a different route from portraits:
they draw a square in one stage, with the same LCM sampler as the background (measured 1.5 seconds).
The entry point is `generate_enemy_image` (it calls `generate_image_real_lcm` from `image_generation_creature.py:235`).

The background prompt already has `<lora:LCM_LoRA_Weights_SD15:1>` at the time it reaches the exit.
It is not in the upper layer's arguments, so swapping the LoRA applies only at the exit.

#### The pipeline is built only once per process (at the first world selection)

```text
AIManager.set_ai_models (instantale.py:510〜516)   the lines that import the family (measured: cuda 510 / vulkan 512 / openvino 514 / cpu 516)
                        (instantale.py:536)        built with load_sd_pipeline()
  how it is called: from AIManager.__init__ (307). Also InstantaleApp.show_world_choice (782), a button's on_touch_up
```

- The build is neither at process start nor at module import time.
  At the moment of entering `set_ai_models`, the family has not been imported yet (0 hits in all 4 measured runs)
- From the import to the start of the build is 0.27 to 0.62 seconds (4 families, 6 measured runs)
- The build itself takes 1.2 to 1.3 seconds for the sdcpp family and 6.3 to 7.4 seconds for `diffusers_openvino`
- The build passes the manager's module variables (measured with `sdcpp_cpu`).
  `model_path_anime` goes to `model_path` and `lora_dir` to `lora_model_dir`,
  and `taesd_path` and `vae_path` are passed under the same names.
  `wtype='default'` / `rng_type='cuda'` (passed as `cuda` even for the CPU backend)

The checkpoint, TAESD and VAE are replaced if you rewrite these module variables before the build
(real game. I built with `taesd_path` emptied, and it was passed to `StableDiffusion.__init__` still empty. VERIFICATION.md §3.65).

If `txt2img_pipe` already exists at the moment of entering `set_ai_models`, `load_sd_pipeline` is not called, so the build happens only once per process.
Even if you return to the title and choose the world again, `set_ai_models` runs but the id of `txt2img_pipe` does not change before and after
(measured 11 times. The 4 with `pipe=null` were built, and the 7 where it already existed were not).
To make a replacement of the module variables take effect, the game must be restarted.

If you build another part in the same process after drawing, native code inside `StableDiffusion.__init__` gives `access violation writing 0x0000000000000000` (2026-10-29. All 8 processes that could not build had drawn one or more images beforehand).
This is because `generate_image` returns with the progress callback it created inside the function (in the exe's plain text, `StableDiffusion.generate_image.<locals>.sd_progress_callback`) still registered in the DLL through `sd_cpp.sd_set_progress_callback`, and that gets called partway through loading the model.
If you unregister it before the build with `sd_cpp.sd_set_progress_callback(None, None)`, the build works (`sd_cpp` is a module attribute of the part's class. VERIFICATION.md §3.65).
If you repeat rebuilding after a crash, the game's own part `generate_image` also becomes unable to draw, with `access violation reading 0x0000000000000048`.
Even without building, if you call `generate_image` from outside the game without passing `progress_callback`, the DLL calls the callback the game registered earlier and that has since vanished, and `access violation writing 0x0000000000000000` occurs inside `generate_image` (2026-11-17, a run where `343_` drew only the diff after bulk generation. The game passes `progress_callback` every time it draws, so it does not happen if you use the game's way of calling as it is. If you unregister it, drawing works. VERIFICATION.md §3.132).

> The quality setting does not follow when you switch backends.
> The `diffusers_openvino` manager has no `image_to_image_anime`,
> so if `character_generation_quality` stays at `highres_upscale` (the setting that draws in 2 stages),
> the game itself crashes with `UnboundLocalError: local variable 'generated_image' referenced before assignment`
> (`image_generation\diffusers_openvino\image_generation_creature.py:83`).
> The bundled initial template combines this family with `lowres_faster`.
>
> This family runs models converted with a fixed shape,
> so changing the size passed to the exit triggers a rebuild of the model.
> In the real game, when I changed the background from 1024x512 to 1536x768 (pixels x2.25),
> it used up the RAM and started paging to the SSD.
> At 1152x576 (pixels x1.27) it passes in 15.1 seconds (1024x512 without MODs is 10.5 seconds),
> but even in the runs that passed, the RAM stayed grown and did not come back until the game was closed.
> It reads as if what was rebuilt for each size stays resident.

> If the separately distributed image-quality MOD (a proxy for `stable-diffusion.dll`) is installed,
> things are rewritten once more behind this exit.
> In its log (`InstantaleSDMod\proxy_resize.log`. An earlier record),
> the exit's `euler_a` / 20 / 8 became `dpm++2mv2` / 15 / 5 on the proxy side.
> The measurements above were recorded without the proxy installed,
> and for all three backends the hash of `stable-diffusion.dll` matched the set-aside `-real.dll`
> (whether it is installed can be told from this comparison. It cannot be told from the presence of `-real.dll`).

### 2.34 The row of icons at the lower left of the screen (`icon_button_layout`)

Four of the game's own icons line up at the bottom edge of the ability field at the lower left of the screen.
On 2026-10-10 in world F, I read the values with a window of 1980×1080 (dpi 96) (read only).

| No. | Image (`Assets/images/icons/interface/`) | What it opens | `pos_hint` |
| --- | --- | --- | --- |
| 0 | `dark_icon_inventory.png` (bag) | Inventory | `{'x': 0.07, 'y': 0.03}` |
| 1 | `dark_icon_book.png` (book) | Settings such as returning to the title | `{'x': 0.30, 'y': 0.03}` |
| 2 | `dark_icon_scroll.png` (parchment) | Character info | `{'x': 0.53, 'y': 0.03}` |
| 3 | `dark_icon_hammer.png` (hammer) | Crafting | `{'x': 0.76, 'y': 0.03}` |

- The container is `InstanTaleHUD.icon_button_layout`. It is a FloatLayout with `size_hint` (1, 1).
  At this time it was pos (39.6, 37.8) and size 396×332.6, the same area as its parent (a FloatLayout. It sits alongside the ability Label)
- The buttons are `icon_buttons` (HoverableButton). `size_hint` is (None, None) and the size is fixed at 40×40.
  The images are three: `normal_image` / `hover_image` / `click_image` (names with `_hover` / `_click` attached), and `icon_button_images` has the same set
- The press is registered by number with `set_icon_button_callback(icon_index, callback)` and arrives at `InstantaleApp.on_icon_btn_press(icon_index)` (`out\recon\game_modules.txt`)
- The position is a ratio (`pos_hint`) and the size is a fixed pixel value. If you narrow the window, only the spacing shrinks.
  At 1980 width the spacing is 51px, and from the right of the hammer to the field's frame there is a 55px gap
- `116_ui_party_expand` counts `icon_buttons` among "things not to touch" (`game_buttons` in `panel.py`)
- The button's type is `scripts.hud.new_hud:HoverableButton(normal_image, hover_image, click_image, **kwargs)`
  (ButtonBehavior + `NearestNeighborImage`. From the recon list). The image is switched by replacing `source`
- The hover image is switched not by the button itself but by the HUD's screen (`on_mouse_pos` of `Screen 'hud'`, bound to `Window.mouse_pos`).
  It switches only its own four, and even if you add a button of the same type to the row, hover enter and exit do not reach it (confirmed on 2026-10-10 by moving `Window.mouse_pos`).
  Whichever of `is_popup_window_opened` / `is_button_enabled` / `is_adding_text` / `in_battle` / `disabled` was set, it switched when hovered
- On `on_press` it becomes the pressed image, and on `on_release` it becomes the hover image if the mouse is over it and the normal image if not (the type switches it itself)
- Pressing makes a sound effect. The sounds are `アイコン_鞄.wav` (inventory), `アイコン_キャラシート.wav` (character info) and
  `アイコン_クラフト.wav` (crafting) in `Assets/sounds/sounds/ui/常時/`. For character info it sounds only when opening and not when closing (once for open and close).
  The function that plays it is `app.sound_manager.play_sound_from_src(app, path)`

### 2.35 The random creation on the character creation screen does not pass the world. The image prefix gets medieval (from the work on `143_`)

The character creation screen is `scripts.create_world:StoryApp(screen_manager, start_game_callback, world_name, generate_character_image_callback)`.
It receives the world name and holds it in `self.world_name` (real game, 2026-10-11. I could read it in a wrapper on the random creation button's press).
`StoryApp` is a subclass of Kivy's `App`, and the screen is `character_create` of the ScreenManager it was given (the game app's `root`).
While the creation screen is shown, `root.current` is `'character_create'`, and pressing "Back" (`戻る`) at the lower left makes it `'world_choice'` (the world list).
"Back" does not go through `InstantaleApp.return_to_title`.
The portrait is drawn by `generate_character_image_callback` (`generate_character_image(world_name, name, category, prompt)` of the image generation module)
into the world's portrait folder `characters\<name>` (real game, 2026-11-18).
What the random creation (`on_dice_press` → `generate_random_character`) calls is
`scripts.llm.llm_manager_character_create:create_character(talent_point_left)`, and its argument is only the talent points.

The prompt seen in 4 records in `output_data\unknown\unknown\create_character\` (2026-09-20 to 10-11):

- The system is the single sentence `あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』のキャラクター生成AIです。` (You are the character generation AI of the adult-oriented, rugged and merciless dark fantasy RPG "Instantale".)
- The user starts with `**1体のプレイヤーキャラクター**を**ランダムに**生成してください` (Generate **one player character** **at random**), followed by the rules for talent points, age, ability scores, skills and traits, and
  `[medieval, masterpiece, high quality, full body, standing, black background] は自動で追加される` ([medieval, masterpiece, high quality, full body, standing, black background] are added automatically)
- No world name, overview or situation is included. The world name and protagonist name levels of the save location are `unknown`
- In all 4 the character was a mercenary from the north, with a scar on the face and wearing leather or iron armor (2 of them were former miners)

About 1 to 2 seconds after the random creation's response, `create_look(name, gender, profile, look)` is sent next (all 4; from the times in `create_look\`).
It is a request that remakes the category and the portrait's English elements (8 elements or fewer) from the Japanese appearance text,
and its system says "based on the world setting and background" (`世界観と背景に基づき`), but what it passes is only name, gender, origin and appearance, and the world is not included.
It says that `[medieval, masterpiece, high quality, full body, standing, black background, {category}]` is added at the head.
What is used for the protagonist's portrait is these elements (the random creation's response also has an `image_generation_prompt`, but what was in the `prompts.json` of the portrait folder was the `create_look` elements. 2026-10-11).

When generating from the creation screen's skill and trait frames, it is `create_skill(character_data, skill_request)` / `create_trait(character_data, trait_request)`.
Neither passes the world. I read the prompts from the exe's constants (there are no records):

- Both systems start with `あなたは大人向けの無骨で無慈悲なダークファンタジーRPGのキャラクター生成AIです。` (You are the character generation AI of an adult-oriented, rugged and merciless dark fantasy RPG.),
  followed by `**キャラクターに追加する1つのアクティブスキル**を生成してください` (Generate **one active skill to add to the character**) / `**キャラクターに追加する1つの特質（…）の獲得に必要な消費ポイント量**を生成してください` (Generate **the amount of points consumed to acquire one trait (...) to add to the character**)
- The user is `【キャラクターのデータ】- …` (character data) and `【スキルのリクエスト】- …` (skill request) / `【特質のリクエスト】- …` (trait request)
- The example for a skill's attribute is `火、水、毒、闇など` (fire, water, poison, darkness and so on) (the random creation prompt is the same)
- The trait's `【その他】` (other) is `この世界の誰もが魔法、精霊、神、悪魔、自然の力を借りた大いなる術を唱えられるわけでは無し、…` (Not everyone in this world can cast great arts that borrow the power of magic, spirits, gods, demons or nature, ...), which assumes a world with magic

The traits of the protagonist in the save (`player_data.traits`) have only 3 fields: `name` / `description` / `severity` (confirmed in 4 worlds. 2026-11-13).
`severity` (-10 to +10) is the talent-point cost or gain that `create_trait` returns, and I found no process that reads it after creation.
The trait functions found in the recon (`StoryApp.generate_trait` / `delete_trait` / `TraitPopup` and so on) are all inside the creation screen, and there is no route by which traits increase or decrease during play.
The description text goes into more than 30 kinds of requests for conversation, battle and quests, but does not affect the numbers.
`346_` replaces traits with effects on ability scores and prices (VERIFICATION.md §3.130).

Pressing the window's "Generate" (`生成`) from a script (both `click` and firing `on_press` / `on_release`) did not send the request (2026-10-11). I have not measured what the press leads to.

How the creation screen holds traits, and the window (`246_probe_charamake_traits` and a reading script. 2026-11-14):

- The character being created is `StoryApp.character_vm` (`CharacterVM`). The values are Kivy properties and do not appear in `vars()` (read them with `properties()`).
  The fields are `name` / `gender` / `age` / `backstory` / `look_description` / `category` / `gold` / `point_use` / the six ability scores (`attribute_*`) / `skill_1` / `skill_2` / `trait_1`
- There is only one trait field, `trait_1`. The properties of `TraitVM` are `name` / `description` / `severity`, and `to_dict()` has the same shape as one entry of the save's `player_data.traits`.
  Even if the random creation returns two traits (8 of 80 in a Haiku sample), only one goes on the screen. The trait can also be empty from the random creation
- The trait frame is `scripts.hud.hud_charamake:TraitButton` (one). Pressing it opens `TraitPopup` (a `ModalView`, 625×500).
  Inside are a `TextInput` for the name and one for the description (both can be rewritten. `trait_popup_name` / `trait_popup_description`), the buttons "Delete" (`削除`) and "Generate" (`生成`), and a `Label` for `消費ポイント: n` (points consumed: n) (`trait_popup_point_label`). The font is `MisakiGothic` at 20
- The description in the window has display line breaks (`insert_newlines`). `trait_1.description` does not have them
- The window's "Generate" remakes the trait with `create_trait`, using the window's name and description as the request, and rewrites `trait_1`. The window stays open while its contents change (real game, 2026-11-14. It went through with a real press after entering a name and description)
- A world card that has a protagonist becomes a continue load even in the "Start" (`開始する`) list. You enter the creation screen from the card of a world that has no protagonist

The talent points passed to the random creation (`talent_point_left`) are exactly the accumulated talent points (`talent_point` in `common_savedata.json`).
On my machine it was 2497, and the prompt gives a guide: "10 is feeble, 30 is a competent adventurer, 60 is a renowned master, 150 is a legend" and "roughly 1/3 each to skills, abilities and age".
In 13 responses, ability modifiers were up to +5, a skill was one with usefulness 5 to 26, and age fell in 31 to 46 (the usable points were 2172 to 2497).
The age guide is 0 points at 44, and the younger, the higher (40 is 1, 33 is 4, 30 is 7, 25 is 23, 20 is 66. From 45 up, 1 point returns per year).
What the points paid for youth buy is a shorter recovery period for rest at an inn and the like (the number of months of a stay comes from a formula that varies with age. See "The flow of a stay" in §2.17).
The younger you are, the shorter the cycle of one activity, and the more times you can play before the end of your lifespan.
The formula the screen actually counts with (`StoryApp.set_point_use`) is unreadable.
The counted result appears only in the text `残り才能: 2497(-61)` (talent left: 2497(-61)) on the creation screen (the part in parentheses is the points this character uses). `StoryApp` does not hold the remainder as an attribute (what exists are `talent_point` / `get_talent_point` / `set_point_use`).
Starting the story did not reduce the accumulated talent points (2026-10-11, a character using 31 points. `common_savedata.json` stayed at 2497).
Even when I added a guide such as "use about N points" to the prompt, the generation AI used only about 10 to 30 points on ability scores, skills and traits (6 runs. VERIFICATION.md §3.93).

#### The image prefix (`image_generation.<method>.image_generation_creature` / `image_generation_background`)

For both portraits and backgrounds, fixed strings from the game are attached before and after the elements (the exe's constants, and the `prompts.json` in the folder drawn).

| Image | Before | After |
| --- | --- | --- |
| A character (`generate_character_image(world_name, name, category, prompt)`) | `full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, watercolor, standing,shabby, ` + category | `empty background,black background,wallpaper` |
| A background (`generate_background_image(world_name, location, prompt)`) | `masterpiece, best quality, watercolor, fantasy setting, medieval, highly detailed, ` | None (the negative has `photoreal, modern, urban, ...`) |

The list the prompt says is "added automatically" (`[medieval, masterpiece, high quality, full body, standing, black background]`) is not the same as the actual prefix.
For a character, it writes the assembled sentence into `prompts.json` and then calls the drawing function for each method (`generate_image_anime` / `generate_upscaled_image_anime` / `generate_image_real_lcm` and so on. The first argument is the sentence including the prefix).
For a background, `generate_and_save_background(world_name, location, positive_prompt, negative_prompt)` writes `prompts.json` and draws.
The system of the background prompt (`background_image_creator`) starts with `あなたは中世ファンタジーRPGビジュアルノベルの背景画像の生成担当です` (You are in charge of generating background images for a medieval fantasy RPG visual novel).

For a quest's destination, the picture of the place is drawn when the protagonist arrives, in this order (real game, 2026-12-10).

1. `scripts.llm.llm_manager.background_image_creator_new_2(area name, None, "<area name> - 入口", "")` returns a pydantic value that has the list of prompt words in `prompt`
2. The words joined with `, ` into one string are passed to `generate_background_image(world_name, "<area name> - 入口", prompt)`.
   If the list is passed as it is, it is written into `prompts.json` in the form `['…', '…']`
3. The return value is the path of `worlds\<world name>\backgrounds\<place name>\image.png`. If the file already exists, it is not drawn on arrival

`入口` (entrance) is a word in the game's translation table, so the place name follows the display language (`- Entrance` in English, `- Вход` in Russian, `- 入口` in Traditional Chinese).
Both functions can be called from a background thread (the loader's `imagegen.draw_background`. TECH.md §5.11).

Enemy and monster images leave no `prompts.json`, and I have not looked at their prefix.

Requests that create NPCs (`create_settlement_detail` and others) carry the world overview and the map structure in `【世界のデータ】` (world data).
The only ones that do not pass it are the two that create the protagonist.

The places for the world's text are `overview` and `story.world_situation` (the situation) of `world_dict["world_data"]`.
The `app.world_dict` at the time of the creation screen was not the world being created (real game, 2026-10-11. The world name mismatched in all 9 runs).
`143_` reads `worlds\<world name>\world_data.json` (the XOR of §2.16) with the `world_name` the screen received.

### 2.36 The world setting hard-coded in prompts (from the work on `144_`)

I read one request of each kind that remains in `output_data` (the newest ones) (2026-10-11. 58 kinds of game requests and 17 kinds of MOD requests).
Among the sentences that go in the same way regardless of the world, those that decide the genre and the way of life in the world came in 5 kinds.

**The role sentence.** 29 kinds of game requests have a genre sentence beginning with `あなたは` (You are). The ways of writing it are as follows.

| Opening | Examples |
| --- | --- |
| `あなたはダークファンタジーTRPGの〜` (You are a dark fantasy TRPG's ...) | Narration (`quest_starter` / `quest_summarizer` / `quest_referee_event_resolve` / `field_event_evaluator` and so on), vacation, training, and internal processing (`life_detail_setter`) |
| `あなたはダークファンタジーRPGの〜` (You are a dark fantasy RPG's ...) | NPC generation (`master_ai_npc_generater` / `npc_detail_generater` / `guard_npc_generator` / `colosseum_enemy_generator`), narration (`narrator` / `narrator_initial`), and world and town generation |
| `あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』の〜` (You are the adult-oriented, rugged and merciless dark fantasy RPG "Instantale"'s ...) | Random creation (`create_character`) |
| `あなたはいわゆる大人向けのダークファンタジーRPGの〜` (You are a so-called adult-oriented dark fantasy RPG's ...) | `create_look` / `check_illegal_content` |
| `あなたは中世ファンタジーRPGビジュアルノベルの〜` (You are a medieval fantasy RPG visual novel's ...) | Backgrounds (`background_image_creator`) |
| `あなたはダークファンタジーTRPGシステムのベースモデルとして` (You, as the base model of a dark fantasy TRPG system) | `quest_referee_with_free_action` |

The bundled MODs also have copies of the same opening (the prompts of `300_` / `330_` / `331_`).
Of the 29 kinds, 20 have no world information anywhere in the request (`世界の概要` (world overview) / `【世界の情報】` (world information) / `world_overview`).
These are narration, quest progression and summaries, vacation, training, NPC details, backgrounds and character screening, so the only world setting the generation AI knows is the role sentence.

**The tone of conversation.** The sentence `この世界は救いのないダークファンタジーであり、優等生的・現代的な言い回しや不要な気遣いはしない。` (This world is a dark fantasy with no salvation, and does not use model-student or modern phrasing or needless consideration.) in the 4 kinds of conversation (`conversation_facilitator` and so on) is not the game's text; it is added by `111_`'s bundled rule (the `生成文言改変` (generated wording rewrite) in `llm_replacements.default.txt`).

**The reason for permission.** Conversation, free action (`master_ai_facilitator`) and the world screening (`check_world_content_violation`) write `ダークファンタジーであるため、窃盗、暴力、暗殺、戦闘などの犯罪行為は許可する。` (Because it is a dark fantasy, criminal acts such as theft, violence, assassination and combat are permitted.).
The character screening (`check_illegal_content`) says `ダークファンタジーであるため、殺人者、盗賊、奴隷、生贄などの設定は許可される。` (Because it is a dark fantasy, settings such as murderers, thieves, slaves and sacrifices are permitted.).

**`【共通世界観】` (common world setting).** World generation (`create_world_overview`), story (`create_story`) and town generation (`create_settlement_detail`) hold the same block.
A `- エリア:` (area) item follows only in town generation, and in world and story generation the `【予め指定済みの設定】` (preset settings) and `【手順】` (procedure) come right after the adventurer item (in the story one, there are also line breaks inside the item).
The adventurer item is `この世界にはギルドとそれに属する職業冒険者たちがいるが、夢のある仕事ではない。社会的立場は低いし…元奴隷。そして多くは…死ぬか、何らかの後遺を負って引退する。…` (In this world there are guilds and the professional adventurers who belong to them, but it is not a dream job. Their social standing is low, and ... former slaves. And many ... die or retire with some lasting aftereffect. ...), and the area item (one base per area) is an explanation of the game's mechanics.

**The image prefix.** The table in §2.35. `medieval, dark fantasy, ... shabby` for characters, `fantasy setting, medieval` for backgrounds, and `modern, urban` in the negative.

---

## 3. Investigation methods

For a pure function, find the domain by brute force.
A side-effect-free lookup function can be called directly in the running process to identify its valid range
(`get_npc_employ_price` was scanned over `0..150` and found to be `0..76`).
The values usable as arguments can be settled the same way (pass real ids and look for values that raise no exception
= `'settlement_quest'` of `QuestChoiceManager`). It is faster than waiting for a reproduction.

The same method can also measure "is that MOD still needed".
Keep the original function from before the MOD wraps it, brute-force it at every injection, and record the upstream state
(the `upstream:` line of `101_`. §1.5).
A bug you cannot trigger actively can be judged only in this form.

- Only record it; do not use it for the judgment.
  If a single observation of "it no longer crashes" disables the MOD automatically,
  then when the measurement was wrong, the fix is removed without anyone noticing
- It cannot be used on targets with side effects (`place_existing_item` occupies a cell, so it cannot be brute-forced).
  For such defensive MODs, make them record when they fire, and take the continued absence of records as the evidence

Looking for the game's own helpers saves you from deciding values yourself.
Search `targets.txt` for `clamp` / `max` / `validate` / `generate` / `get_`.
If a fix comes down to "just apply what the game itself does on another route to the route that missed it",
you can avoid extra balance adjustments.

Read the `PhaseSpec` the game itself made.
It holds the arguments the constructor actually received, so you do not have to guess which values can be used as arguments.

Catch attribute errors with a `__getattr__` tripwire.
Python calls `__getattr__` only after the normal lookup fails,
so the moment it is called is where the crash occurs.
You can get the reader's frame, line number and local variables without changing behavior.

For a dict, record the keys and the types of the keys, not the values (`frames.repr_value`). It helps in tracking down the cause of a `KeyError`.
However, if you want to see "what it is" rather than "whether it exists", output the whole value
(the default summary is aimed at tracebacks, and there was a real case where the truth value of `is_dead` could not be read).

For state, pick up only changes, at high frequency.
If you watch at 20Hz and write only when something changes, you can get the intermediate progress of asynchronous processing without increasing the volume.

Prompt-related work can be verified with real data in `output_data/`.
It stores the `messages` the game itself sent to the LLM (12,067 records, 66 manager kinds).
A MOD that touches prompts can be run offline over all the records without launching the game, and then injected.
However, the records from after `111_` was installed are post-application (VERIFICATION_LOG.md §2.43).

Write the judgment condition from the symptom side.
Sometimes you can fix it without pinning down which route is breaking it
(ask pygame about the sound being played, or avoid needing to know the values usable for `quest_type`).

Do not wait for a reproduction of a low-frequency bug. Design the measurement that takes data from normal calls first.

Build offline verification with a fake app / `PhaseSpec` / manager / Clock.
Make the fake `on_button_press` the same shape as the real one too
(build `getattr(__main__, cls_name)(app, *args)` and pass it to `process_choice`).
For a MOD that judges by looking at the stack, make the test call it from the same caller as in production.

<!-- ja-source: 0=da39a3ee5e 1=e6d82a48a2 2:1=ecfb875388 3:1.1=42d598e0a1 4:1.2=17433667fd 5:1.3=e65e7b4a5e 6:1.4=192f1e5169 7:1.5=e5774fb3ed 8=b57e7e09d2 9:1.6=36fe0eda32 10:1.7=129d35e1f7 11:1.8=a095e9384f 12:2=19fc378e6a 13:2.1=c03a173a41 14:2.2=c26444eac6 15=af2d762e1a 16=526864b257 17:2.3=c8da566b0c 18=9deaf1eb34 19=bc6184bb7e 20:2.4=8a7d2b6ac1 21:2.5=1a47da8682 22=ebb8d107e3 23:2.6=07071b1b0a 24=570939e323 25:2.7=d64fcda6e7 26=293a029464 27:2.8=70aadb6c58 28=e68afcea98 29=8c73bc383b 30=6c15697d37 31:2.9=ea176275f0 32:2.9.1=1a4b1379d5 33=607af89003 34=deb15d7f4f 35=e1585df847 36=91c40af472 37=b68615299b 38=b8d8f74ad9 39=abd3b43762 40:2.10=bdcadf0b9c 41=3d3fc85717 42=e1640cea7a 43=daa5ee413b 44:2.10.1=25376284f7 45:2.10.2=16d26cd702 46=6af9bbd404 47=ce9a576d90 48=62ad22703a 49=11332bcc81 50:2.10.3=ae4d570aa9 51=57c321c860 52=42b7421d26 53=7dc596f979 54=c85489b266 55:2.10.4=c2b12a9cd0 56=8b0ef65a9c 57=92d45e7e81 58=bd0b959ebb 59=e21c0f29df 60=aa3e0c41a5 61:2.10.5=311f8f4106 62:2.11=16f0d8ec6e 63=eaa41e2a4a 64=bec6640652 65=bdcd4e584c 66:2.12=6d5ff93e94 67=82a2d4ae7f 68=42ceaff4cc 69=dc260219e7 70=cd414873ac 71=e3e41881d3 72=66476f9b42 73=1723a0142f 74=22ffcea2f3 75=c7eae61d4e 76:2.12.1=8cd2e60e67 77:2.12.2=f5b276c317 78:2.12.3=80129c4b64 79:2.13=995af1de76 80:2.13.1=ebf0d3f535 81:2.13.1.1=e6a128252e 82:2.13.1.2=8fef64efab 83:2.13.1.3=2d14e4ff44 84:2.13.1.4=2b1671077c 85:2.13.1.5=d70060187c 86=32ca49674d 87:2.13.1.6=c1151df6e7 88:2.13.2=ae77ec3e19 89=c6994f78be 90=216ca8ad7e 91=61c96a9292 92=a96593b663 93=b0375b2028 94=b27f2bb514 95:2.13.3=3ecb1f69fa 96:2.13.4=63c740c945 97:2.14=36bc54be86 98:2.14.1=2bf97f9640 99:2.14.2=146877bc21 100=7b114b3863 101=da71307930 102:2.15=7b6139e231 103:2.16=e9790fec97 104:2.17=75d6b25746 105=ebbaedeb44 106=6bb0e05719 107=8e0366282b 108=1d5b3ce7ca 109=1713e6bf0f 110=34990afd82 111:2.18=ab8cd4d211 112=62cd2a5ee8 113:2.19=36a8ff7795 114:2.19.1=5f07c07ad1 115:2.20=1a945c3cde 116=f1d5f7f312 117=cb997dc1a3 118=045416239e 119=d93d536d7b 120=e04726ea38 121=4e63f5ad9b 122=aa05b6ba38 123:2.21=b7b4b91a4f 124:2.21.1=68e54ef03c 125:2.21.2=cd7b803383 126:2.21.3=f7720da412 127:2.21.4=38ac46d62a 128:2.22=c82f4450bb 129:2.23=ffd6e4c619 130=0cfafe9ed7 131:2.24=c1201ad7dd 132:2.25=68aa826a5e 133:2.25.1=efefae96d0 134:2.25.2=932babdbbd 135:2.26=47d497d448 136:2.27=68f843a702 137=498c73f6e7 138=8da2250bd9 139:2.28=9bf59028ee 140=3156cfc214 141=bd0441bb20 142=ed443f5580 143:2.29=34408fd1b6 144=a94ffbb839 145=664c36a317 146:2.29.1=3ca4849716 147:2.30=de747a3def 148=33d21ea6ad 149=1045ad2cd8 150=584da19ff8 151=b5ebbaea45 152:2.31=1f9038d354 153=098c647f3f 154=e55321601a 155=ba29f8a649 156:2.32=cb2e9cf794 157:2.33=a167838055 158=3be8d45ad4 159=c893dd3f87 160:2.34=5195a2af97 161:2.35=efc5c52b99 162=422e028de0 163:2.36=7e05c95abe 164:3=8098405c80 -->
