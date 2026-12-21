# TECH: MOD Development Reference

A mechanism that injects Python from outside into Instantale (Epic version / Nuitka standalone / CPython 3.10) and monkeypatches the running game.
This is a reference for people who are about to write MODs.

## 0. Where this document fits

| Document | What it covers |
|---|---|
| TECH.md (this document) | How to write MODs with this loader. Facts and rules. Applies to other games too |
| [GAME.md](GAME.md) | What Instantale does. Facts specific to this game |
| [README.md](README.md) | For people who only want to play. How to use the loader and the GUI |
| `en/` | English versions, under the same names as the originals ([README.md](README.md), [TECH.md](TECH.md), [GAME.md](GAME.md), [MODS.md](MODS.md), [MODLIST.md](MODLIST.md), [CONTRIBUTING.md](CONTRIBUTING.md)). Section numbers match the originals, and they follow the originals at each release (§2.7). VERIFICATION is Japanese only |
| [CONTRIBUTING.md](CONTRIBUTING.md) | For when you want a MOD you made to be bundled. The license, what to prepare before sending, and what happens when it is merged |
| [MODS.md](MODS.md) | A description, settings, and troubleshooting for each bundled MOD. `tools/build_mods.py` builds it by joining each MOD's `DOC.md` |
| [MODLIST.md](MODLIST.md) | A quick-reference table of the bundled MODs. `tools/list_mods.py` builds it from `mod.json` |
| [VERIFICATION.md](../VERIFICATION.md) | Verification status, an index of unconfirmed items, and operating rules (§1 / §3 / §4) |
| [VERIFICATION_LOG.md](../VERIFICATION_LOG.md) | An index of verification records from the real game and real data (§2) |
| [verification/](../verification/) | The body text of §2 and §3. One file per section (`§3.88` is `3.88.md`). `tools/build_verification.py` builds the § links between the index and the body |

GAME.md is kept separate because, when the game is updated, only that side goes out of date.
For the same reason, content is placed as follows:

| Content | Where it goes |
|---|---|
| Facts and rules (the loader's conventions) | This document |
| "How the game works", confirmed in the real game | `ui.py` / `frames.py` and GAME.md |
| A per-MOD description, settings, and troubleshooting from the player's side | That MOD's `DOC.md` (§2.7) |
| Design decisions for individual MODs | The docstring of that MOD's entry file |

> Section numbers are referenced from other md files and from the source. Do not close up the gaps when a number goes missing.

### Contents

| Item | Section |
|---|---|
| Why injection / file layout / discovery and application order / injection timing / log rotation | §1 |
| Check, offline verification, and injection commands / CI / MODs in development / MOD documents | §2 |
| Writing your first MOD (getting the target name -> template -> check -> injection -> confirmation) | §3.0 |
| The minimal form (`mod.json` and `ctx`) / `safe=True` | §3.1 |
| Application order and declaring dependencies / overlap between multiple MODs / how to hide a MOD | §3.2 / §3.3 |
| Why `apply()` is called many times and how to write it (deferral, generations, `on_ready`) | §3.4 / §3.5 / §3.6 |
| Registry / settings / API numbers / how to unhook / `out/` and `state/` | §3.7 to §3.11 |
| A settings screen bundled with a MOD (`"tool"`. For settings that do not fit in the settings dialog) | §3.12 |
| What works and what does not under Nuitka | §4 |
| Ready-made parts for: screens, choices, conversation, LLM, per-world saved data, background workers, MOD-owned NPCs and facilities, item prices / waiting when a worker thread dies / watching for game updates / the one-line version on the title screen / reading a character's state / reading the on-disk save and the world skeleton / translating MOD text (multilingual support) | §5 |
| A list of cautions (rules to follow) | §6 |
| Finding existing MODs with a similar technique | §7 |
| What this loader cannot do | §8 |

---

## 1. Mechanism and structure

### 1.1 Why injection

The game is a Nuitka standalone build, and all pure Python modules are compiled to native code inside `instantale.exe` (716MB).
There are no `.pyc` files, and neither decompiling nor replacing files is possible.

On the other hand, the CPython runtime is still dynamically linked as `python310.dll`, and 1607 C-API functions are exported.
So we feed code into the interpreter that is already running:

```c
PyGILState_STATE s = PyGILState_Ensure();
PyRun_SimpleString(bootstrap);
PyGILState_Release(s);
```

This is run as a 74-byte x64 stub through `VirtualAllocEx` + `CreateRemoteThread`.
No C compiler or administrator rights are needed. The game folder is only read.
The injected code calls `instantale_modloader.boot()`,
which applies each folder under `runtime/mods/` in the order of `load_order.json`.

> The injected code must not leave names in the game's `__main__`.
> `PyRun_SimpleString` runs the string in the dictionary of the game's `__main__`.
> If you write an `import` or an assignment at module level,
> it overwrites whatever the game had bound to that name.
>
> For example, the single line `import sys, os, datetime, traceback` overwrites the game's
> `from datetime import datetime` (a class binding) with the module.
> Then the game's `make_crash_log` fails with
> `AttributeError: module 'datetime' has no attribute 'now'`,
> and in the injected session neither `crash_log.txt` nor sending is performed (VERIFICATION.md §3.33).
>
> The whole thing is now placed inside a function; the only thing left at module level is that one function, and it is also removed with `del`.
> `tools/tests/test_injector_bootstrap.py` checks that structure using `ast`.
> If you feel like rewriting it flat, read that test first.

### 1.2 File layout

```text
InstantaleModLoader.bat   Opens the GUI (the only entry point of the distribution)
make_dist.bat             Builds the distribution into dist\<version>\ (three zips: full, lite, assets. Writes hashes of the large assets to runtime\assets.json)
tools/gui.py              MOD list, application order, enable/disable, settings, adding, launch and injection, result display
tools/watch.bat, watcher.py  Watches for the game to start and injects automatically (no GUI)
tools/injector.py         PE parsing -> x64 stub -> CreateRemoteThread (--unload unhooks)
tools/logrotate.py        Generation management of out/*.log and *.jsonl (injection = one generation boundary)
tools/check_mods.py       Static check (decorators, mismatches between declaration and implementation, mismatches between translation tables and source)
tools/i18n_extract.py     Aligns and checks the translation tables (lang/<language>.json) against the source text (§5.17). check_mods shares its judgment
tools/prompt_map.py       Builds the prompt map (data/prompt_map.json) from the exe (§5.18). Run it after recon when the game's version goes up
tools/check_tool_screens.py  Actually opens and photographs the bundled settings screens (§3.12). Not included in the distribution
tools/modtool.py          The foundation shared by MOD-bundled settings screens (§3.12). Included in the distribution
tools/build_mods.py       Joins docs/MODS.md from each MOD's DOC.md (--check compares)
tools/list_mods.py        Builds docs/MODLIST.md from mod.json (--check compares)
tools/build_verification.py  Builds the index of VERIFICATION*.md and the links between sections, and checks where § references point (--check compares)
tools/llm_ctx_probe.bat, llm_ctx_probe.py  Measures the context length of the local LLM and gives the optimal value (for 127_)
tools/epithet_probe.py    Draws epithets with the local LLM and measures the bias (for 317_)
tools/npc_variety_probe.py  Has the local LLM generate NPCs and measures the bias in appearance, personality, and background (the prompt copies are in npc_variety_prompts.json)
tools/item_image_probe.py  Has Claude or the local LLM create items, and records the language of the appearance text and the images 128_ picks, across worlds of 10 genres (for 128_ / 312_)
tools/rebalance_saved_bgm.py  Retroactively fixes the bias of BGM in existing saves all at once (for 104_)
tools/mods_meta.py        How to read the author in mod.json. Shared by build_mods / list_mods / check_mods
tools/tests/test_*.py     Checks that run without the game. For development, not included in the distribution
tools/drive/              Tools that operate the running game from outside (pressing, waiting, building state, backup and restore, screenshots. §2.2). For development, not included in the distribution
assets/item_images/       The original single images for 128_ (made with an image-generation AI). Read by the tool that builds them. Repository only, not included in the distribution
runtime/instantale_modloader/
    __init__.py   boot() / discover() / logging / generation issuing / watching deferred installation / on_ready
                  / API contract / writing status.json / unload()
    patch.py      @patch / @wrap / alias rebinding / generation management / not-yet-imported deferral / safe / revert
    patch_registry.py  Registry of which MOD hooked where, overlaps, and reports of unresolved targets
    config.py     Per-MOD settings / the loader's own switches (debug mode)
    frames.py     Frame-local capture, value summaries, identifying the caller
    i18n.py       Translation of MOD and loader text (a translation function that looks up lang/<language>.json using the Japanese source text as the key. §5.17)
    lang/         The loader's own translation tables (looked up by i18n.py. May be absent)
    prompts.py    The window that rewrites the game's prompts regardless of language (looks up a Japanese marker as the line in the current language. §5.18)
    data/         The prompt map prompt_map.json (built by tools/prompt_map.py) and the hand-fixed table prompt_map_fixes.json (§5.18)
    ui.py         Choices / screen redraw / how to close a conversation / idle waiting / identifying facilities /
                  the function that draws choices (`paint_choices`). Rebuilding after a load is the `choices` integration API (§3.3.14).
                  The backward-compatible `refresh_choices_after_load` (an old function that waits for the roster to be restored and then rebuilds; calling it prompts migration with a WARN) is also kept
    state.py      How to tell worlds apart and decide where to save, per-world saved data (§3.2.3 / §5.4)
    jobs.py       A worker that handles heavy processing serially in the background (§5.5)
    llm.py        How to capture text going out to the LLM, a single-question entry point, how to read replies (§5.3).
                  An integration API (on_request. §3.3.42) that dispatches by request name and rewrites messages and the return type
    npcs.py       How NPCs are made (where raw data lives, templates, placement. GAME.md §2.23)
    items.py      Reading and writing inventory (converts items from containers into dicts and has the game itself rebuild them. §5.7).
                  An integration API for the moments when an item is made or shown on screen (on_made / on_sight / on) and the rarity tiers (§3.3.40)
    modnpc.py     NPCs owned only by MODs, and a layer onto regular NPCs (§5.7)
    modfacility.py  Facilities owned only by MODs (built in a town and managed by the MOD. §5.8)
    _savecopy.py  The ordered stages that take what is not written to the save file out of the copy being written, keep it, and put it back on load (internal. §5.7, §5.8)
    durations.py  An integration API for game durations (such as the length of one inn stay). The MOD that changes it places the answer, and MODs that want to match it ask (§3.3.2).
                  This is also the one place that hooks day advancement (elapse_days), and MODs only state their wishes (§3.3.3). Processing before and after days advance is also called from here (on_days. §3.3.21)
    prices.py     Two kinds of prices. An integration API for amounts the game decides (inn rooms and so on) with an inn-price adjustment and a common hook (§3.3.4), and
                  a common hook that builds item trade amounts (one formula plus N adjustments. It hooks only one point where the game touches prices. §5.9)
    combat.py     An integration API for combat numbers. The MOD that owns equipment places each character's equipment attack and defense, and the MOD that builds combat asks. Also each enemy's HP and per-hit rate (§3.3.5)
    equipment.py  The equipment-slot integration API. The MOD that owns the equipment slots answers with putting items in and out of a companion's gear and what they are wearing,
                  and the MOD that handles companion equipment asks (§3.3.6)
    arrivals.py   An integration API through which MODs that start conversations share who speaks to you when you arrive at a facility (§3.3.7). Processing before and after arriving at a facility or town is also called from here (§3.3.21).
                  Reserving the first line of a conversation a MOD starts (opening. §3.3.41)
    loads.py      An integration API that hooks load, new game start, world assembly, and return to title in just one place and calls processing before and after. Also a one-time reconciliation after a load (on_settled) (§3.3.21)
    quest_ends.py  An integration API that hooks in just one place and calls processing before and after a quest ends (`QuestEndManager.execute`) and is abandoned (`QuestRetireManager.execute`). The ending quest is read before `orig` and passed along (§3.3.21)
    saving.py     An integration API that hooks in just one place and calls processing before and after the game's save (`save_game`) (§3.3.21). Separate from `saves.py`, which reads saves
    gates.py      The shared module for common hooks (hook in just one place and call MODs' before/after processing in order). Used by loads / durations / arrivals / quest_ends / saving / battles / shopping / stays / talks / hud / twin_windows / items (§3.3.21)
    quest_generation.py  An integration API for instructions and difficulty added to quest generation (`random_quest_generator`). One-shot instructions and per-generation rewriting (§3.3.30)
    text_filters.py  An integration API for rewriting or suppressing a single line of story text (`add_text`). There is only one wrapper, here (§3.3.31)
    battles.py    An integration API that hooks in just one place and calls processing before and after combat setup, start, each move, and end (§3.3.33)
    shopping.py   An integration API for processing before and after the moment trading starts in a shop and the process of lining items up on shelves (§3.3.34)
    stays.py      An integration API for processing before and after the start, rest, and end of a stay. The loader keeps the number of months and the room and passes them along (§3.3.35)
    talks.py      An integration API for processing after one turn of conversation, at `Finish Conversation` (`会話を終了する`), and before and after the end processing. The other party is read before `orig` and passed along (§3.3.36)
    hud.py        An integration API for processing after the HUD's story text and choices are repainted and after the character panel is opened or closed. Reserving a re-decision of the story text's height (§3.3.37)
    status_text.py  An integration API through which MODs rewrite, in turn, the strings in the ability scores panel on the left of the screen (§3.3.38)
    sheet_text.py  An integration API that adds a MOD's entries (one line plus a description on mouse hover) to the skills box and the health status box of the character panel. The MOD that shows them registers, and the MOD that draws the character panel reads (§3.3.43)
    shop_info.py  An integration API that passes a shop's circumstances (how the shopkeeper responds, days until the next restock, stealing, items it will not buy) to the MOD that makes a trading screen (§3.3.44)
    twin_windows.py  An integration API for processing before and after opening the screen that lists inventory in two columns, moving items, and closing it (§3.3.39)
    talk_affinity.py  An integration API for the cap on affinity that conversation can raise. The MOD that owns the other party narrows it, and the MOD that moves affinity through conversation asks (§3.3.8)
    talk_summary.py  An integration API that attaches a MOD's judgment items to the game's summary request when a conversation is closed. There is one wrapper pair, here (§3.3.16)
    wanted.py     How to count how heavily you are wanted, and an integration API for the nationwide wanted line, the end of a pursuer battle, and price pressure in shops. The MOD that sends pursuers places the line and reports the end, and the MOD that moves the wanted status asks. The MOD that counts the wanted weight places the rate for shop prices, and the MOD that decides how shopkeepers respond takes it up (§3.3.9)
    guards.py     An integration API through which MODs trigger the game's guard battles. It only replaces the strength (difficulty) of the battle that was built (§3.3.10)
    defeat.py     An integration API that ends a defeated battle the same way as an escape, without killing anyone. A MOD that owns a battle it wants to continue even on defeat registers a handler (§3.3.11)
    board.py      An integration API for the quest board: quests not to be shown on the guild board, notes attached to a quest (reward multiplier, stamina cost, etc.), and quest lists shown by MODs. The MOD that hides them places them, and the MOD that picks up the board's quests removes them. A MOD that conveys quests in conversation hides who went (§3.3.12)
    quest_claims.py  An integration API for quests that someone other than the protagonist targets or clears, and for urgent quests. The MOD that owns the characters who clear them and the MOD that owns events place them, and each asks the other (§3.3.18)
    quest_clients.py  An integration API for a quest's client (a real character). The MOD that made the quest places it, and the MOD that handles conversation with the client asks (§3.3.23)
    confinement.py  An integration API for the fact that the protagonist is confined (in a cell, etc.). The MOD that confines places it, and the MOD that adds choices pulls it (§3.3.13)
    choices.py    The integration API for choice buttons. Wrappers for rebuilding and pressing, carrying marks over, rebuilding after a load, saving after a press, and the declarative API (§3.3.14)
    hudicons.py   An integration API that places one button for MODs and a list at the bottom left of the screen. MODs add rows and notification marks (§3.3.15)
    panels.py     A part that draws a MOD's window in the same construction as the game's screens (background and frame, four text sizes, cards, gauges, scrolling. §3.3.17)
    holdings.py   An integration API that lines up 330's houses and 331's facilities in one window, "Houses and Facilities" (`家と施設`). The two just hand over the contents of the cards (§3.3.19)
    save_lookup.py  An integration API that lets facilities and characters absent from the world skeleton be looked up from the save side only for the duration of that process, plus protection of the save process. The MOD that fixes this registers, and other MODs ask whether it is fixed (§3.3.20)
    shop_lineup.py  An integration API for a one-sentence tendency of a shop's lineup. The MOD that decides the tendency provides it, and the MOD that rebuilds the lineup asks (§3.3.22)
    quest_bands.py  An integration API for the range of quest difficulty per town. The MOD that decides the range provides it, and the MOD that shows the band asks (§3.3.25)
    value_limits.py  An integration API for the cap up to which an item's value and difficulty affect numbers. The MOD that makes them count beyond 76 provides it, and the MOD that makes items uses it for clipping (§3.3.26)
    abilities.py  An integration API for ability score adjustments. The MOD that places adjustments provides an answer or a time-limited adjustment, and it is added and shown only while the game reads the ability scores. Shows (+n) on the status screen (§3.3.27)
    battle_effects.py  An integration API for combat effects (critical hits, damage reduction, tenacity, etc.). The MOD that owns the effects answers per character, and the loader applies them to each combat hit (§3.3.28)
    expressions.py  An integration API for expression variants of the conversation portrait. The MOD that shows expressions declares them, and the MOD that draws images draws and places the variants. The showing side only pulls variants whose marks match the original image (§3.3.29)
    outfits.py    An integration API that swaps a character's pictures for the outfit of the scene. The MOD that decides the outfit answers, and the side that shows pictures looks it up (§3.3.46)
    rumors.py     An integration API for deeds without proof becoming rumors. The MOD where crimes happen spreads them, and the MODs that move how you are regarded listen (§3.3.45)
    town_events.py  An integration API for events happening in a town. The MOD that owns the events answers, and MODs involved through actions in that town read and advance the stage (§3.3.32)
    sounds.py     How to find where tracks are kept, how to recognize battle tracks, and how to read weights (§5.10)
    imagegen.py   Hides the image-generation method (sdcpp's cuda / vulkan / cpu and diffusers_openvino) and hooks the function that draws character images. Drawing a place's picture on a background thread is also here (§5.11)
    stalls.py     When a worker thread dies, shows it in the story text panel and ends the wait. Cuts off LLM 4xx retries early (§5.12)
    drift.py      Finds MODs that have stopped working because of a game update (detached wrappers, changed arguments, rewrites that did nothing. §5.13)
    title_version.py  Shows one line with the loader version at the top right of the title screen (§5.14)
    migrations.py  Cleanup after an update. Moves old folders left by renames and merges, lines in the order file and setting values to the current version's form (`drop_renamed`)
    ids.py        How to take ids through the game's numbering counter (`index`) (§3.2.3)
    saves.py      How to read the on-disk save (location, obfuscation, list of worlds. §3.2.3)
    recon.py      Runtime recon (module structure dump)
runtime/mods/     The MODs themselves (1 bug / 1 feature = 1 folder. The entry point is named by mod.json)
    <folder>/DOC.md      The description from the player's side (§2.7). Joined into docs/MODS.md
    <folder>/lang/       The translation tables for that MOD's text (<language code>.json. §5.17). May be absent
    load_order.json        Application order ("order") and the list of disabled MODs ("disabled")
    load_order.local.json  An application order for your machine only. If present, it takes priority (outside git)
settings/         Only what you changed (may be absent)
                  mod_settings.json / gui.json / loader.json (debug mode. §3.2.5)
out/              Logs, recon artifacts, status.json (the result of the last boot). Safe to delete
state/            Persistent data owned by MODs (§3.11). Deleting it rolls play back
discontinued/     MODs whose development has ended (§2.6.1). They remain in git but are invisible to the loader, the distribution, and
                  CI
local/            MODs not planned for distribution (§2.6.2). Read only by the loader. Outside git
docs/             README.md / MODS.md / MODLIST.md / TECH.md / GAME.md
                  / VERIFICATION*.md / CONTRIBUTING.md
docs/en/          English versions (README, MODS, MODLIST, TECH, GAME, CONTRIBUTING under the same names as the originals)
docs/verification/  The body text of the verification records (§2 / §3). One file per section
```

### 1.3 Discovery and application order are decided in one place, `discover()`

The loader, the GUI, and the static check all call the same function.
If the rules were written in three places, fixing only one of them would make the GUI list and the actual application order drift apart.

```python
found = instantale_modloader.discover()      # same result inside and outside the game
found["order"]      # enabled MODs. Application order (dependency constraints already resolved)
found["listed"]     # order for the list. Disabled ones are also included at their declared positions
found["manifests"]  # metadata, api, settings, dependencies (does not import the MOD's code)
found["debug"]      # MODs with "debug": true. If debug mode is off, they are not in order
found["debug_mode"] # whether debug mode is on (§3.2.5)
found["superseded"] # {MOD name: the version it was merged into}. Hidden the same way as debug
found["wip"]        # in development (9xx). Not loaded unless the name is in the order file (§2.6)
found["local"]      # what was read from local/ (not planned for distribution. §2.6.2)
found["dirs"]       # {MOD name: location}. runtime/mods or local/. Entry points are built from here
found["problems"]   # mismatches between declaration and implementation. Lines for humans to read
found["notes"]      # notices that are not mismatches to fix (e.g. using a machine-local order file)
found["installed"]  # everything that exists (in folder-name order. Includes hidden and disabled ones)
found["disabled"]   # "disabled" in the order file. The actual state behind the GUI checkboxes
found["mods_dir"]   # the location of runtime/mods
```

`problems` and `notes` are separated
so that a MOD not yet published does not keep showing red the whole time you run it locally
(if red becomes the normal state, real mismatches get buried).
`check_mods.py --strict` promotes `notes` to problems as well.

#### An application order for your machine only (`load_order.local.json`)

This is for running a MOD you are not publishing yet on your own machine.
If it exists, only this file is used instead of `load_order.json`
(the order file in effect is decided in one place by `instantale_modloader.order_path`).

`load_order.json` is itself the configuration that gets distributed, so writing a MOD under development into it would leave an entry with no actual MOD at the destination,
the GUI rewrites the order file on every save, so deleting the entry would not stop it from coming back,
and the name of the unpublished MOD would remain in commits.

The mechanism has three parts, and if even one is missing it leaks:

| Place | What it does |
|---|---|
| `.gitignore` | Excludes `load_order.local.json` (the MOD's own folder is excluded in `.git/info/exclude`) |
| `tools/gui.py` | Asks `ml.order_path()` where to write back |
| `make_dist.bat` | Removes MOD folders not listed in `load_order.json` from staging. The last place that stops a leak |

The two files are not mixed
so as not to add rules for building an order from a diff.
What is actually running is shown in `notes` and `modloader.log`.

### 1.4 Injection timing

For a new pid, `tools/watcher.py`
confirms interpreter initialization by calling `Py_IsInitialized` directly in a remote thread,
and then waits for a visible window to appear
(the signal that Kivy has started and the run of `__main__` has finished).
Injecting earlier than this finds the patch targets not yet existing.

> Even right after the window appears, `CreateToolhelp32Snapshot` can fail with `ERROR_BAD_LENGTH`.
> The game is in the middle of loading torch / arrow / onnx and the like, so the DLL list is changing.
>
> ```
> pid 21260: injection error: PermissionError: [WinError 24]
> CreateToolhelp32Snapshot(module, pid=21260) failed
> ```
>
> It is raised as `PermissionError` on the Python side, so you are tempted to suspect permissions or multiple launches,
> but it is the kind of failure for which MSDN says to retry until it succeeds, and it passes if you wait.
> `injector._snapshot()` retries every 0.1 seconds up to 20 times, only on `ERROR_BAD_LENGTH`.
> Permission errors and a missing process do not change by waiting, so they are raised on the first attempt.
> `tools/tests/test_injector_snapshot.py` checks both behaviors.

### 1.5 Log rotation

All logs are written by "open, append, close", so if nothing is done they pile up across plays.
Just before injection, `tools/logrotate.py` moves the `*.log` and `*.jsonl` files directly under `out/` to `name.log.1` / `name.jsonl.1`
(`KEEP_GENERATIONS` generations are kept, default 1).

There are two reasons the swap is not done inside the game process (`boot()`).
It would run while `boot()` itself is writing to `modloader.log`,
and `boot()` is also called by the re-application of deferred installation (§3.4),
so one play's record would be cut in the middle.
Injection is itself the generation boundary, so doing it once on the injecting side avoids both problems.
The exception is a game that was already running when `watcher.py` started watching: it is injected but not rotated
(it may already have been injected from the GUI, and that would split the record of that play in the middle. `--once` is an injection that was requested, so it rotates).

The targets are only `*.log` and `*.jsonl` directly under `out/` (`ROTATED_SUFFIXES`); `out/test/`, `out/recon/`, and `status.json` are not touched.
When you want to count across injections, turn generation rotation OFF, as with `*.log`.
Persistent data owned by MODs never goes to `out/` in the first place (it goes to `state/`. §3.11).

---

## 2. Development flow

### 2.1 Procedure

```powershell
# 1. Static check (looks not only at syntax but also at consistency of decorators and arguments)
python -m compileall -q runtime tools
# Unused imports and variables, and undefined names. Keep it at 0 (§2.5). tools/drive is excluded because it is exec'd inside the game
python -m pyflakes runtime tools | Where-Object { $_ -notmatch '^tools[\\/]drive[\\/]' }
python tools/check_mods.py
python tools/build_mods.py --check   # whether docs/MODS.md has drifted from DOC.md (§2.7)
python tools/list_mods.py --check    # whether docs/MODLIST.md has drifted from mod.json
python tools/build_verification.py --check  # the verification index and where § references point

# 2. Offline verification (no game needed). Run everything, as CI does
Get-ChildItem tools/tests/test_*.py | Sort-Object Name | ForEach-Object {
  python $_.FullName > $null 2>&1
  if ($LASTEXITCODE -ne 0) { Write-Host "  FAIL  $($_.BaseName)" }
  else                     { Write-Host "  ok    $($_.BaseName)" }
}
# While fixing, it is enough to run only the tests for the MOD you touched directly (you can read what failed)

# 3. Check that the whole loader can be read (most hooks are deferred, but import and apply() failures show up)
python -c "import sys; sys.path.insert(0,'runtime'); import instantale_modloader as l; print(l.boot('out/test/bootcheck'))"

# 4. Injection (with the game running)
python tools/injector.py
python tools/injector.py --dry-run   # address resolution only. Writes nothing
python tools/injector.py --unload    # unhooks the applied patches (§3.10)

# 5. Read the result (whether injection succeeded and whether the MODs got in are separate matters)
type out\status.json                 # application results, registry, settings in effect
```

### 2.2 The edit loop

Loop on "edit the MOD -> `python tools/injector.py`".
`boot()` removes `instantale_modloader` from `sys.modules` and imports it again,
so edits take effect (wrappers do not stack up. §3.5).

> Injection disappears together with the process. Inject again every time you start the game.

One-time initialization entrusted to `on_ready` (§3.6) does not run again when you re-inject.
While you are fixing that initialization itself, either use `ctx.on_ready(fn, force=True)` temporarily
or clear the flag with `reset_once("300_")`.
Both are development-only measures, and you must not write `force=True` in a MOD you distribute.

Pressing the screen, waiting, and building play state (lawfulness, money, a MOD's settings values) for checks in the real game is done with the tools in `tools/drive/`.
The backup before trying (`backup.sh`) and the restore (`relaunch.sh restore`) are in the same place. For usage, see `tools/drive/README.md`.

### 2.3 Always pass the static check (`tools/check_mods.py`)

`compileall` only looks at syntax, but what actually crashes the game is code that is correct as syntax.
A mismatch like "the target name of `@ctx.wrap` disagrees with the argument order of the decorated function" can be caught statically
(the first argument of a function decorated with `@ctx.wrap` is `orig`, and for a method target the second argument is `self`).

By the same idea, it also catches a missing `"entry"`, an unsupported `"api"`, a mismatch with `load_order.json`,
a cycle in `"after"`/`"before"`, and a drift between the default values in `"settings"` and the constants in the code.

It also treats as an error any code that reads a game flag that does not behave as its name says (`UNTRUSTED_FLAGS`. Currently only `in_shopping`).
It looks at both MODs and the loader itself.
What it catches are attribute reads and name strings (`getattr`, adding to the flag table, subtracting from the table); assignments pass.
Probe MODs (`"debug": true`) are not checked, since recording flags is their job.
A line that only lowers the flag and puts it back passes with `# untrusted-flag-ok` attached (before and after saving in `330_`).
If you read `in_shopping` as "busy", the feature no longer shows up after the player visits a shop.
It happened in `300_` / `404_` / `309_` / `336_` / ModFacility, so it is stopped at the moment of writing (§6.4).

Code that iterates over `sys.modules` directly is also an error (`check_module_scan`. It looks at MODs, probe MODs, and the loader itself).
When it overlaps an import on another thread, it raises `RuntimeError: dictionary changed size during iteration`.
`list(sys.modules.items())` can also be interrupted partway, so it is not a safe copy.
Use `patch.loaded_modules(match)` instead (it copies the names first and returns the modules for which `match(name)` is true as `(name, module)`).
For the background, see VERIFICATION.md §3.160.

A MOD that hooks the choice rebuild and press (`InstantaleApp.refresh_choice_buttons` / `on_button_press`) itself, and a MOD that uses the old arguments of the `choices` integration API (`presses=` / `trim=` of `choices.provide`), are shown in `note` (`check_choice_ways`. Since 2026-10-21).
What it catches are the target strings of hooks (`ctx.wrap(...)` and strings passed to the hooking function), calls that take out the original function with `unwrap`, and the two arguments of `provide`.
Hooking it yourself means you cannot remove the buttons the integration API built (they remain even with `claim`), and the old arguments lose their marks at load (§3.3.14).
Probe MODs (`"debug": true`) are not checked, since observation is their job.

A MOD that hooks, on its own, a function that the loader's integration API hooks in only one place (`GATE_TARGETS`: load, days, arrival, save, combat, shop, stay, conversation, HUD, items, and so on) is also shown in `note` (`check_gate_targets`).
The list of targets, and the targets that are hooked by an integration API but not included in the check, with the reasons, are in §3.3.21.
Probe MODs are likewise not checked.

For MODs and the loader that have translation tables (`lang/*.json`), mismatches between the table and the source text (missing entries, unneeded keys, empty translations, differences in placeholders, unreadable tables) are shown in `MISMATCH` (`check_lang`. The judgment is shared with `tools/i18n_extract.py`. §5.17).
MODs without a table are not checked.

| Output | Meaning |
|---|---|
| `MISMATCH` | Must be fixed. Exit code 1 |
| `note` | A missing display-only item (`name` and the like are optional by specification). Exit code 0 |
| `--strict` | Counts `note` as a failure too. The bundled MODs pass this |

### 2.4 Environment rules

| Rule | Reason |
|---|---|
| The game side is Python 3.10. Do not use syntax from 3.11 or later | The Python on the dev machine is 3.13 or later (CI is 3.13), so `compileall` alone cannot guarantee 3.10 compatibility. `check_mods.py` rejects syntax using `feature_version=(3,10)` of `ast`, CI compiles `runtime/` with a real 3.10, and vermin rejects use of standard library functions, attributes, and modules from 3.11 or later |
| `.bat` is ASCII only | It is read with the console's code page at the time, so putting Japanese in it breaks parsing depending on the environment |
| Do not write numbers when a tool reads a MOD | Look it up with the folder name without the number, like `find_mod("_balance_area_bgm")`, and build the entry point from `"entry"` in `mod.json`. So that nothing breaks when the classification is revised and numbers are reassigned |

### 2.5 CI (`.github/workflows/ci.yml`)

On push and pull request, it runs the same commands as §2.1 in the same order (there is no CI-only trickery).
It runs on Windows because this project is Windows-only (injection calls the Win32 API directly).

| Job | Python | What it looks at |
|---|---|---|
| `game-python` | 3.10 | `compileall runtime` and `vermin --target=3.10- runtime`. Whether the code that goes into the game passes on a real 3.10, and whether it uses features from 3.11 or later (a cheap substitute for running the checks on 3.10. It does not catch differences in behavior between versions) |
| `checks` | 3.13 | `compileall` / `pyflakes` / `check_mods.py --strict` / comparison of generated files (`build_mods.py --check` / `list_mods.py --check` / `build_verification.py --check`) / all of `tools/tests/test_*.py` |
| `packaging` | 3.13 | That `make_dist.bat` passes; that the three zips contain `LICENSE` / `NOTICE` and do not contain the machine-local versions (the name of `*.default.*` with `.default` removed); that in the unpacked full, all the distributed tools can be imported and `check_mods.py --strict` passes |

- No exclusion list is kept. If even one test fails, CI fails
  (if you make a "known failures" slot, nobody checks whether what piled up there has been fixed)
- For a failed test, the entire output is shown (one collapsed section). For a passed test, only one line.
  If only the name were kept, a failure that does not reproduce locally would leave no clues (VERIFICATION.md §4)
- `pyflakes` fails on even a single warning.
  Undefined names are caught by neither `compileall` nor `check_mods.py`, and inside a hook they do not show up until you inject and play that path.
  Unused imports do no harm to behavior, but if they remain, every time you touch the file you have to check again whether they were there before.
  Names that are re-exported are not silenced by `# noqa` (pyflakes does not read noqa), so place them with an assignment of the form `name = module.name`.
  `tools/drive/` is excluded because those are scripts exec'd inside the game (names such as `app` are passed in by the game side)
- Only `check_mods.py` differs from §2.1 in that it gets `--strict` (the bundled MODs also pass notes. §2.3).
  Locally, notices about `load_order.local.json` appear in `note`, so §2.1 does not add it. The CI working tree does not have that file
- The reason `packaging` looks even inside the zips is that nobody can legally redistribute a distribution without `LICENSE`.
  The reason it unpacks and imports the tools is that make_dist's list of what to distribute is allow-list based, so a forgotten dependency becomes an ImportError only in the distribution
- Only MODs under development (9xx) and `test_wip_*.py` are excluded (§2.6).
  This is an exclusion by a fixed form, a number range, and the moment it is renumbered to a regular number it returns to being checked

> "What passes locally also passes on CI" means the commands are the same; it does not mean the environment is the same.
> Things whose result changes with the runner's speed, such as waiting on a background thread, can still occur.

### 2.6 MODs under development (the 900 range)

A MOD that will be distributed eventually but cannot be distributed yet is numbered `900` to `999`,
and when it is decided to distribute it, it is renumbered to a regular number according to its number range.
Any one of "unfinished", "not tested in the real game", or "specification not settled" is a reason to be in this range.

Something that was never planned for distribution does not belong in this range.
Things that are specific to your own circumstances, things that do not occur in the game without MODs, and things that turned out not to be fun when played
go in `local/` (§2.6.2).
If both kinds are put in the same range, you cannot count the remaining work by looking at the range.

The reason for not distributing is written at the top of that MOD's `DOC.md` in either case.

| | Included | Not included |
|---|---|---|
| Git | ○ Committed as usual | |
| `load_order.local.json` (your machine) | ○ If written here, it runs on your machine | |
| `load_order.json` / distribution / CI / the 8 books of `docs/` | | × |
| When development ends | Move to `discontinued/` (§2.6.1) | |
| When it is decided not to distribute | Move to `local/` (§2.6.2) | |

For every MOD, the documentation goes in the folder's `DOC.md` (§2.7).
The only way 9xx differs from the others is that it is not listed in `load_order.json`, so it is not joined into `docs/MODS.md`.
If how to play is written in that one file, then at the moment it is renumbered to a regular number and put in the order file,
it appears in MODS.md (no work of moving it over is needed).

What cannot go into the 8 books of `docs/` (the line to put in the verification list, unconfirmed items and how to confirm them)
is likewise written in that same file, and only that part is put back at release time.
Which section goes back where is kept as a table at the top of `DOC.md`.

On the loader's side, handling is in one place, `is_wip()`: if the name is in the order file it is loaded, and if not it is left out without a warning
(warning on the destination's screen about something that is not in the distribution would be something nobody can fix).
The judgment only takes effect inside `runtime/mods`.
A MOD moved to `local/` keeps its 9xx number (§2.6.2),
so `discover()` does not count it as `wip`.

> Why a number range rather than a flag in `mod.json`?
> `debug` and `superseded` mean "distribute but hide", so with the flag set they ship for years.
> 9xx is the opposite: the folder name is changed when it is released.
> With a flag you would forget to remove it and distribute the MOD, but a number does not go into the distribution unless it is changed, so there is no accident.

#### 2.6.1 MODs whose development has ended (`discontinued/`)

A MOD you stop making is moved to `discontinued/<original folder name>/` rather than deleted.
It is not deleted because what was learned up to that point (the verification record in DOC.md) is the most valuable asset.
The number stays 9xx and is not changed (DOC.md, checks, past logs, and git history all point to each other by that number).

The destination is outside `runtime/` because that avoids adding a new flag for excluding it.
The four parties that look for MODs (`discover()` / `make_dist.bat` / CI's `compileall` / `check_mods.py`)
all look only under `runtime`.
It does not match `.gitignore`, so tracking continues. Tests are moved together so that the folder is self-contained.

CI does not look at it, so syntax errors are not detected either.
Until it is brought back, treat that folder as reading material.

The history of the termination is written as one section at the top of DOC.md.
The four points to write are "why it ended / how far it worked / the remaining symptoms / where to start if resuming".
If even one is missing, someone reading it half a year later will redo the same investigation.

#### 2.6.2 MODs not planned for distribution (`local/`)

A MOD you decide not to distribute is placed in `local/<folder name>/` directly under the root of the distribution folder.
The number is carried over as is,
because `DOC.md`, the bundled tests, past `out/` logs, and keys in `settings/`
point to each other by that name (the same reason as §2.6.1).
Some MODs sit in `local/` with their 9xx number still attached.
What distinguishes them is the location, not the number, so `discover()` does not treat what it read from `local/`
as "in development".

The location is outside `runtime/` because that avoids adding a mechanism for excluding it.
Three of the four parties that look for MODs look only under `runtime`.

| Looking party | Does it look at `local/`? | Reason |
|---|---|---|
| `discover()` | ○ | `_local_mods_dir()` points directly under the root. If it does not exist, it does nothing and skips |
| `make_dist.bat` | × | The robocopy target is `runtime\mods` |
| CI (`compileall -q runtime tools`) | × | Only `runtime` and `tools` are passed |
| `tools/check_mods.py` | × | Removes `local` of `discover()` from `installed` |

In `.gitignore`, a single line `/local/` is enough (the same section as `out/` and `work/`).
The distribution does not have this folder, so at the destination `os.path.isdir` is false and nothing happens.

The only condition for loading is that the name is in the order file.
Unlike 9xx, debug mode is not required,
because these are not unfinished but placed there to run in everyday play.
The GUI shows "Local" (`ローカル`) in the list, and ON/OFF, settings, and the bundled tools are usable.
The row's background color is different from what goes into the distribution, and they are always listed regardless of debug mode (`local_bg` in `gui.py`).

| | Included | Not included |
|---|---|---|
| Git | | × (`/local/`) |
| `load_order.local.json` (your machine) | ○ If not written, it is not loaded | |
| `load_order.json` / distribution / CI / the 8 books of `docs/` | | × |
| Debug mode | | Not required |

It does not remain in git, so for a MOD whose record you want to keep, put one copy in
`discontinued/` before moving it to `local/` (§2.6.1).
The copy stays as of the day it was moved, and does not follow when the `local/` side is edited.
When re-publishing, take from the `local/` side.

### 2.7 MOD documents (`DOC.md`)

The per-MOD description from the player's side is placed in `DOC.md` in that MOD's folder.
`docs/MODS.md` is the joined version of those, built by `tools/build_mods.py`.

```text
runtime/mods/300_event_facility_arrival/
    mod.json
    event_facility_arrival.py
    DOC.md      ← description, settings, troubleshooting
```

```powershell
python tools\build_mods.py            # writes docs\MODS.md
python tools\build_mods.py --check    # exits with 1 if it has drifted (CI calls this)
```

`docs/MODS.md` is a generated file. If you rewrite it by hand, it is erased by the next generation (the same as MODLIST.md).
The place to fix is that MOD's `DOC.md`.

It is placed next to the code so that adding one MOD does not require finding the right position in 2000 lines.
When renumbering, moving the whole folder brings the document along.

#### How to write it

The first line declares the folder name and the title, and generation stops if it does not match the folder name.

```markdown
# `300_event_facility_arrival`: NPCs talk to you at facilities

(body)

| Setting | Meaning |
| --- | --- |

## Troubleshooting

| Symptom | What to do |
|---|---|
```

When joined, headings go down by two levels (`#` -> `###`, `##` -> `####`),
so write the subheadings inside as `##`. The inside of code fences is not touched.

Only probes (2xx) become one table row rather than a section. Do not follow the heading with an explanation; write just one line of body.

```markdown
# `217_probe_area_move`

Records the not-yet-measured part of area movement. ...
```

#### Title and body

The title in `name` of `mod.json` and in the heading of DOC.md says in one sentence what happens when the MOD is installed.
Before giving a title, write in one sentence "what happens when you install this MOD", and shorten that into the title.
"Make inn room grades take effect" does not tell what takes effect.
"Pursuers come when you are wanted" and "Companions also grow through inn training" are the models.
Keep it short enough to fit in the GUI list, and put the explanation of how it works in `description` and the body.

The folder name and the title match the goal of the MOD, not the part handled in the first version.
Naming an item-effect MOD that started with healing items `134_balance_healing_items` would make the name no longer match its contents once the next category is added (it is now `134_balance_item_effects`).
Changing a number or name makes `state\` and settings impossible to find (§3.2.2), so it is hard to fix later.
The scope of each version is written in the body and `description` as "this version ...".

DOC.md contains only what the player needs.
Three things are enough: what changes, settings, and troubleshooting.
Do not write "how it works", such as the functions hooked, keys of saved data, or the history of fixing things in the real game.
Those go in the sections of VERIFICATION.md (decided specifications and findings), facts about the game side go in GAME.md, and how the code is divided goes at the top of the source.
A MOD with a settings screen (`"tool"`) also does not need a table of all its settings (the screen shows them with defaults and descriptions).

The writing style is decided by where the text appears.
Notices and results shown on the tool, settings, and loader screens are in polite form; text shown in the game's story panel, explanatory text on screens, `description`, and `note` are in plain form (the game writes "You gained 156 experience." in plain form in that panel, so making only MODs polite would make the style uneven).
Short labels (`保存` "Save", `閉じる` "Close") are neither.
In body text, do not use `―` as a delimiter for an inserted phrase, and do not make a whole sentence bold (keep emphasis to words and phrases).

#### Order

The order of joining into `docs/MODS.md` is held in `BANDS` of `tools/build_mods.py`.
`1xx` is arranged by hand in reading order, not in folder-name order, so it cannot be derived from a rule.

When you add a MOD, add it to both `load_order.json` and `BANDS`.
If only one of them is updated, `--check` stops (it compares them using `load_order.json` as the universe).

#### English versions

The English docs are `README.md`, `TECH.md`, `GAME.md`, `CONTRIBUTING.md`, `MODS.md`, and `MODLIST.md` under `docs/en/` (the same names as the originals), and each MOD's `DOC.en.md`.
`docs/en/MODS.md` and `docs/en/MODLIST.md` are generated files; `build_mods.py` and `list_mods.py` build them together with the Japanese versions.
File names and links in the English docs are written as seen from `docs/en/`. `GAME.md` means the English GAME, and a Japanese-only document is one level up, as in `../VERIFICATION.md`.
A `DOC.en.md` is also bound into `docs/en/MODS.md`, so it is written the same way.
For a MOD without a `DOC.en.md`, its section is filled from the English name and description in `mod.json`.
VERIFICATION is Japanese only.

The English versions follow the Japanese originals and are updated at each release (not every time the Japanese is edited).
make_dist runs `tools/check_docs_en.py`, and stops without building the release if any of the following is found. CI does not run it.
- An English version is missing
- Headings, code blocks, alphanumeric inline code, links, §, or table row counts do not match the original, or Japanese remains in the prose
- A section of the original changed after it was translated

When a translation is finished, `--stamp` writes a mark for each section of the original at the end of the English version.
The check compares that mark with the current original, and lists the changed sections in the form `5:1.2` (the section of the 5th heading, numbered 1.2).
Retranslate only those sections, then write the mark again.

```powershell
python tools\check_docs_en.py                                   # check every pair
python tools\check_docs_en.py docs\TECH.md docs\en\TECH.md      # one pair only
python tools\check_docs_en.py --stamp docs\en\TECH.md           # write the mark if the structure matches
```

Translate in step with the original.
Keep the section numbers and the line breaks (one sentence per line) the same as the original, and use the English names from the English game and `tools/lang/en.json` for on-screen names.
Japanese that has to stay (such as strings the code matches) goes in inline code.

#### Release notes

Release notes are written in Japanese, and the translations are made together at the end, just before the release.
They live in `dist\<version>\`: the original is `release_notes_v<version>.md`, and a translation is `release_notes_v<version>.<code>.md`.
The code is the same as the loader's `i18n.locale()` (`en` / `zh-Hant` / `ru` ...).
Which languages get a translation can be decided per version.
Translations are made from the Japanese original (not from the English translation).
As in the English docs, on-screen names follow the English game and `tools/lang/en.json`, and MOD titles follow the names in `mod.json`.

`tools/release_body.py` joins the original and the translations, and writes the body of the GitHub Release, `release_body_v<version>.md`.
The translations come first, folded with `<details>`, and the Japanese comes last, unfolded. Every section starts with a `<!-- lang:<code> -->` line.
Each translation is checked against the original for headings, the number of list items, three-digit numbers, inline code, and leftover kana; on a mismatch it stops without writing the body.

The What's New window of the GUI (`note_in_language` in `tools/gui.py`) picks a section in the order screen language → `en` → `ja`.
A body without markers (before v1.24.0) is shown whole as Japanese.
The body limit is GitHub's 125,000 characters, and the tool warns past 80%. If it gets close, consider moving to one attached file per language.

```powershell
python tools\release_body.py 1.24.0       # join the versions in dist\1.24.0\
```

---

## 3. How to write a MOD

### 3.0 Making your first MOD

What you get stuck on first when writing for the first time is what to put in the `"..."` of `@ctx.wrap("...")`,
and the target name is taken from the running game, not guessed.

#### Step 0. Get the list of target names

The bundled `000_recon` (enabled by default) dumps the game's contents to `out/recon/` when injected.
All you need is to "run the game once and inject":

```powershell
InstantaleModLoader.bat        # start the game from the GUI and inject
```

| File | What it is for |
|---|---|
| `out/recon/targets.txt` | This is the main one to use. About 1,600 entries in `module:qualname(signature)` form (main_025) |
| `out/recon/game_modules.txt` | A dump of all attributes of the game's own modules. Read it as pseudo-source |
| `out/recon/modules.json` | A machine-readable inventory |
| `out/recon/build.json` | Which build this dump looked at |

How to read it, and what a scan cannot find (nested functions and class methods), are in [GAME.md §1](GAME.md).

`out/recon/` is overwritten every time, but if the game has been updated, before the overwrite it is saved to
`recon_history/<version>_<date>.zip` (compared against `build.json`).
The save destination is outside `out/`, directly under the distribution folder (at the same level as `out/`). It holds a per-version history that cannot be taken again, so it is not put in a place that is "safe to delete".
What remained in the previous save destination `out/recon_snapshots/` is moved to `recon_history/` at the next injection (`recon.migrate_old_snapshots`).
By comparing `targets.txt` before and after an update, you can see targets that were added and targets that disappeared.
Besides when the version changes, it is also saved when the bundled llama-server, Python, or Kivy changes, and when functions change even with the same version (the rules are in [GAME.md §1.1](GAME.md)).

One save (the largest zip) is kept per version, and from the second onward of the same version up to 20 are kept (`recon.SNAPSHOT_KEEP`. The oldest are deleted first).
The version judgment errs on the safe side, and a launch whose origin cannot be read is regarded as "a different build",
so two or more can be made from one launch even with the same version (in measurement, up to 109 files / 23MB had piled up).
When only `game_version` cannot be obtained at injection right after launch, no comparison is made (VERIFICATION.md §3.100).

> Do not use a difference in contents as the trigger.
> Recon looks at `sys.modules`, so even with the same version the contents differ between right after launch and after long play (3452 and 4235).
> If a difference in contents triggered saving, zips of the same version would increase every time and the one that matters would be buried.

#### Step 1. Copy the template

```powershell
xcopy /e /i runtime\mods\_template runtime\mods\900_my_mod
```

`_template/` starts with `_`, so it is not loaded. It becomes a MOD when you copy it and give it a name.
The folder name and the entry file name are both free, and the number is only for classification (§3.2.2).

`900` to `999` is the number range for development (§2.6), and it is not loaded unless the name is in the order file.
Add it to `"order"` of your `load_order.local.json` (if it does not exist, make it by copying `load_order.json`. §1.3).
Do not write it into `load_order.json` (since that is itself the configuration that gets distributed).

If you write the screen text or prompts in a language other than Japanese (English, for example), add `"source_lang": "en"` to `mod.json` (§5.17 "MODs whose source text is not Japanese").

#### Step 2. Decide the target

```powershell
findstr /i "employ_price" out\recon\targets.txt
```

Paste the line you found into `@ctx.wrap` (do not paste the `(signature)` part):

```text
scripts.functions:get_npc_employ_price(npc_difficulty_level)
        ↓
@ctx.wrap("scripts.functions:get_npc_employ_price")
```

If you have no lead on the name, it is faster to skim all of `game_modules.txt`
(scanning by guessing attribute names comes up empty. GAME.md §1.3).

First, only hook it and print a log.
Confirm whether the target is really called and what arrives in the arguments, and then write the contents
(this is why the template only hooks `add_text` and prints the length).

#### Step 3. Pass the static check

```powershell
python -m compileall -q runtime
python tools\check_mods.py
python tools\build_mods.py --check
python tools\list_mods.py --check
```

If `MISMATCH` appears, fix it (`note` can wait).
What is caught here is all syntactically correct, so `compileall` does not report it (§2.3).

The last two look at document drift.
While a MOD is 9xx, it is listed in neither `load_order.json` nor `BANDS`, so these pass without adding anything.
When renumbering to a regular number, write `DOC.md` and add it to both (§2.7).

#### Step 4. Inject and check

```powershell
python tools\injector.py       # with the game running
type out\status.json           # whether mods[folder name] is "ok"
type out\modloader.log         # applied / wrapped lines, failure tracebacks
```

That injection succeeded and that the MOD took effect are separate matters.
After that, loop on "edit the MOD -> `injector.py`" (§2.2. Leave the game running).

#### When you get stuck

| Symptom | Where to look |
|---|---|
| Does not appear in the GUI list | Whether the folder name starts with `_` / `.`. Whether `mod.json` exists (§3.1.1) |
| `no-entry` | `"entry"` in `mod.json` does not match the entry file name |
| `load-error` / `apply-error` | The traceback in `modloader.log`. Even if one breaks, the others work |
| `UNRESOLVED` in the registry | The target name is wrong. Take it again from `targets.txt`. Suspect a game update too (§3.7) |
| `DEFERRED` in the registry | It has just not been imported yet. It is re-applied when it appears (§3.4) |
| Nothing happens and no log either | Injection was missed. Look at `boot_count` in `status.json` |
| Old behavior remains after the fix | A copied binding from `from x import y`, or already resolved inside a compiled function (§4.1) |
| One-time initialization does not run | The flag remains in the process. `force=True` or `reset_once()` (§2.2 / §3.6) |

Read through §6 (the list of cautions) before adding more.
Existing MODs with similar techniques can be found from the catalog in §7.

### 3.1 The minimal form

#### 3.1.1 Folder and entry point

One MOD = one folder, and a folder with `mod.json` is a MOD:

```text
runtime/mods/
    load_order.json
    area_move_dungeon/
        mod.json                Metadata and the declaration of the entry point. The loader reads this first
        area_move_dungeon.py    The entry point. Defines apply(ctx)
        journey.py              Split-out contents (from . import journey)
        data/quest_table.json   Bundled data (read from ctx.mod_dir)
```

Discovery goes only this one level and does not recurse
(going deeper would pick up helper modules inside a MOD as MODs too, and the rules would grow).
Even a small MOD is made a folder
(allowing a mix with single files would add branches to all four places:
discovery, static check, GUI, and "how to make a new MOD").

#### 3.1.1.1 Split it when one gets large

When the entry point exceeds a few hundred lines, it may be split.
The loader loads the entry point as a package, so `from . import world` works as is.

The line for splitting is drawn by "what it knows" (an actual example is `307_`, 1205 lines into 756 + 143 + 191):

| File | What it knows | What it does not know |
|---|---|---|
| Entry point | This MOD's policy, settings, wording, placement of hooks | - |
| `journey.py` | How it holds its own state (stages, saving) | Anything about the game |
| `world.py` | What is where in the game | This MOD's policy |

| Rule | Reason |
|---|---|
| Keep the setting constants in the entry point | The loader writes to the globals of the entry module (§3.8). If moved to another file, changing them from the GUI has no effect |
| The split-out side does not read settings | It receives the values it needs as arguments. If it read them, "which value is in effect" would exist in two places |
| If the split-out side touches the game, do not give it policy | The conditions for refusing, probabilities, and wording stay in the entry point |
| Pass the log function (`write`) as an argument | Do not hand out `ctx`. The split-out side does not decide the log format on its own |

The part of `tools/tests/test_*.py` that loads a mod must also be in the same form as the loader
(if you forget to register in `sys.modules`, `from . import ...` fails).

> Keep a MOD's own parts self-contained inside the MOD's folder.
> The only things allowed to go outside are the logs in `out/` and the persistent data in `state/` (§3.11).
> Data files edited by hand are also placed in `mods/<that MOD>/`,
> and do not go looking for the distribution folder's `settings/` or an external tool's location
> (so that copying one folder makes it work, and deleting it leaves nothing behind).
> Only settings changed from the GUI are an exception and are gathered in `settings/mod_settings.json` (§3.8).
>
> A file edited by hand is named separately from the name the distribution carries:
> `llm_replacements.default.txt` (the distribution's default; overwritten by updates) and
> `llm_replacements.txt` (the local file; if present, this one is read).
> The local side may be placed in `state\<that MOD>\` (`111_` does this.
> Hand-written rules are a continuation of play, and the MOD's folder is a place overwritten by updates.
> The lookup order is "specified -> `state\` -> the MOD's folder (the old location; read only) -> the bundled default",
> so a file written in a previous version does not stop working the moment you update).
> A MOD update is an overwrite merge, so anything the distribution does not carry under the same name is not erased by an update.
> `npc.default.json` / `npc.json` of `120_` and `seeds.default.json` / `seeds.json` of `132_` are split the same way.
> A per-language default is placed under the name `.default.<language>.<extension>`, and the local name is the same with `.default` removed
> (`npc.default.en.json` / `npc.en.json` of `120_`, and `incidents.default.en.json` / `incidents.en.json` of `338_`).
> If you used the default after rewriting it, the GUI update renames it to the local name and keeps it
> before overwriting (`keep_edited_default` in `tools/gui.py`.
> For each `*.default.*` it keeps the contents of the distributed versions as a whitespace-stripped sha1, and if the file differs from all of them it is judged to have been rewritten.
> When you change a default and distribute it, add it to `SHIPPED_DEFAULTS`. If you forget, `test_update.py` fails).
> For a newly added default, at the time you add it, put the contents of the version to be distributed next in `SHIPPED_DEFAULTS` (the version mark is the next version).
> `test_update.py` also counts untracked defaults by their current contents, so the answer does not change before and after a commit.
> If you change the contents before the release, add that fingerprint too (all committed versions are cross-checked against git history).
> `make_dist.bat` excludes the local-side names with `/XF`, and `.gitignore` also excludes the same names
> (`test_llm_prompt_replace.py` derives the local names from `SHIPPED_DEFAULTS` and checks both).
>
> When you rename the folder of a distributed MOD, add it to the loader's `RENAMED_MODS` (old name -> new name).
> Neither the update zip nor manual extraction deletes the old folder, so if it remains, both are loaded as "a MOD not in the order file".
> `drop_renamed()` deletes the old folder when a folder with the new name exists, and moves the ON/OFF in the order file to the new name.
> It is called in three places: GUI startup, extraction in a GUI update, and watcher startup.
> The extraction in an update is run by the GUI of the previous version, so when upgrading from the previous version, it is sorted out by the startup of the reopened GUI.

The entry point is specified in `mod.json`:

```json
{"entry": "timings.py", "api": 1,
 "name":        {"en": "Timings KeyError fix", "ja": "timings 欠落の修正"},
 "description": {"en": "Swallows the KeyError ...", "ja": "..."},
 "version": "1", "author": "R01/Flossian"}
```

A MOD whose text is written in a language other than Japanese puts the source language in `"source_lang"` (for example `"source_lang": "en"`. §5.17).
Without it, the source text is treated as Japanese.

#### 3.1.2 The entry file

```python
# -*- coding: utf-8 -*-
"""What this MOD does. Why it is built that way."""

def apply(ctx):
    @ctx.wrap("scripts.llm.request_llm_inference_llama_cpp_completion:send_request")
    def send(orig, *args, **kwargs):
        try:
            return orig(*args, **kwargs)
        except KeyError as exc:
            if str(exc) != "'timings'":
                raise
            ctx.log("swallowed KeyError 'timings'")
            return None
```

#### 3.1.3 The `ctx` API

| Member | What it does |
|---|---|
| `@ctx.patch(target)` | Full replacement. The replacement function can access the original through `__original__` |
| `@ctx.wrap(target)` | A wrapper that receives the original function as its first argument |
| `ctx.resolve(target)` | Returns `(owner, name, value)`. For investigation |
| `ctx.log(...)` / `ctx.log_exc(...)` | To `out/modloader.log` |
| `ctx.out_path(name)` | The absolute path of `out/<name>` (§3.11) |
| `ctx.logger(name)` | A log function dedicated to that MOD. Do not write your own `open`. `cap=N` cuts it off. With `span="injection"`, it counts across boots that re-apply late (§3.11.2) |
| `ctx.warner(tag)` | Makes a function that emits a warning with the same key only once (§3.11.2) |
| `ctx.once(write, prefix="", limit=None, *, store=None)` | Makes a function `fn(key, text=None) -> bool` that writes a line with the same key to `write` only once. A `warner` whose destination can be the MOD's log (§3.11.2) |
| `ctx.state_path(name)` | The absolute path of `state/<name>`. Put data needed to continue play here (§3.11) |
| `ctx.read_json(path, default)` | `default` if it does not exist; if it exists but cannot be read, record it and then `default` (§3.11.1) |
| `ctx.write_json(path, data)` | Writes so that it is not corrupted even on a crash. Returns success or failure. Write data you keep with this |
| `ctx.write_text(path, text)` | Same as above. For things that are not a single JSON document (one record per line, etc.) |
| `ctx.mod_dir` | The folder of the MOD currently in apply(). `None` outside `apply()` |
| `ctx.mod_name` | The folder name of the MOD currently in apply() (in the form `307_area_move_dungeon`). Used as the owner name announced to an integration API. `None` outside `apply()` |
| `ctx.out_dir` / `ctx.state_dir` | The locations of `out/` and `state/` (parents of `out_path` / `state_path`. §3.11). `state/` is one level above `runtime/`, i.e. directly under the distribution folder |
| `ctx.game_dir` | The folder where the game's exe (`sys.executable`) lives |
| `ctx.runtime_dir` | The location of `runtime/` (the parent of the loader and MODs) |
| `ctx.on_ready(fn)` | Runs only once per process on the main thread (§3.6) |
| `ctx.run_on_main_thread(fn)` | From your own thread, runs `fn()` on the main thread and waits until it finishes. `(whether it ran, return value)`. For calling functions the game calls on the main thread (building parts, rebuilding the send function). If the main loop is stopped, or it is not picked up after waiting 30 times `timeout` (default 5 seconds), it is not run and returns `(False, None)` |
| `ctx.superseded()` | Whether a newer injection than yours has arrived. Your own threads and repeating `Clock` callbacks should watch this and stop (§3.6.1) |
| `ctx.wait_booted(timeout=60)` | If a re-application (boot) is running, waits until it finishes. True if none is running or the wait succeeded, false on timeout. Call it from a background thread of the game before counting other MODs' declarations or registrations (during re-application, declarations of MODs later in the application order temporarily look absent). It does not wait on the main thread, and returns false if one is running |
| `ctx.refresh_status()` | Rewrites `out/status.json`. Only when you installed something after leaving `apply()` (§3.7.3) |
| `ctx.patches()` | Target -> list of MODs that applied. The ones before yours are visible (§3.7) |
| `ctx.config` / `ctx.setting(name)` | The setting values in effect for this MOD (§3.8) |
| `ctx.api` / `ctx.version` | The loader's API number and version (§3.9) |
| `ctx.generation` | The generation of this injection. For mixing into the key of `on_ready` (§3.6.1) |
| `ctx.describe()` | A summary of the environment (Python, exe, module count, write destinations) as one string. For printing at the head of a log |

`target` is in `module:qualname` form
(`llm_manager:quest_referee_event_resolve` / `llama_cpp_runtime_completion:LlamaCppClient.chat`).

#### 3.1.4 Keyword arguments of `@ctx.patch` / `@ctx.wrap`

| Argument | Effect |
|---|---|
| `required=False` | Even if the target is not found, does nothing instead of raising an exception (the default is to raise) |
| `safe=True` | Does not let the hook's exception flow to the game, and falls back to the original behavior (§3.1.5) |
| `alias_scan="all"` | Extends alias rebinding to all modules (the default is only the relevant range. §4.1) |
| `create=True` (`@ctx.patch` only) | Creates the name only when it does not exist. If the game has the name, it steps aside without replacing it |

`@ctx.patch` raises an exception if the target name does not exist.
This is because `setattr` creates a new name without an error,
so a MOD that mistyped the target name would count as "applied"
(only when you want to create a new name, state `required=False` explicitly).

To fill in a function that is missing in some game versions or languages, use `create=True` (`151_` adds three functions missing from the English prompt module. GAME.md §2.12.3).

- If the game's function exists, it writes one line `patch <target> not created: the game has it` and steps aside. If a later game version has the function, that one is used
- The creation is recorded in the ledger as `patch create`, and the log shows `created <target>`. It is neither `UNRESOLVED` nor `WARN`
- When only a layer that the previous generation created this way is in place, it treats the name as missing and creates it again
- It does no alias rebinding (no module holds a copy of a name that did not exist)
- When the owning module is missing, it follows `required`. While the module is still loading, it is held and applied once the module arrives

#### 3.1.5 The fallback of `safe=True`

`safe=True` can be used instead of writing a `try`/`except` each time just to "not crash the game".
How it falls back depends on how far the original function ran:

| Situation | Fallback |
|---|---|
| It broke before calling `orig` | Calls the original function and returns its result (the same behavior as the game without MODs) |
| It broke after `orig` returned an answer | Returns that result (only the post-processing failed) |
| `orig` itself raised an exception | Lets that exception through (it is not a hook failure. Leaves just one `WARN` line) |

The original function is not called again in the second and third cases because, if you simply write "on failure, call the original again",
the original function's side effects (adding text, saving, updating state) happen twice. When wrappers stack, it doubles each time (2^N times for N layers. VERIFICATION.md §3.46).
`safe=True` protects only against hook failures, not against the game's own failures.
Even if a hook catches `orig`'s exception and raises a different exception, it does not call again and re-raises the original exception.
The record is one thing, "the result of the last `orig` called". If a second `orig` after an answer was returned raises, that exception goes through.

The `WARN` that was let through is one line per exception (it does not increase even when wrappers stack):

```text
safe hook on __main__:AreaMoveManager.execute: the original raised KeyError: '37' at <file>:<line> in <function>; passing it through
```

The original function here is the next function inside, and is not necessarily the game itself.
If another MOD's non-safe hook sits inside, even that bug passes through on this line (it does not appear in `safe hook failed`). If the file name in the location belongs to a MOD, it is that one.

The exception is left in the log as `ERROR`, so fix it when you see `safe hook failed`
(`safe=True` can also hide a bug that should be fixed).

The table above is for `wrap`. In `wrap`, the loader passes `orig`, so it can see how far it ran.
In `patch(safe=True)`, the loader cannot see whether the replacement function called the original through `__original__`, so on breakage it always
treats it as "before calling `orig`" and calls the original function. If the replacement function raises after calling the original, the original function runs twice.
Write a replacement that calls the original with `wrap`, not `patch`.

#### 3.1.6 Metadata (`mod.json`)

Everything other than `entry` is optional.
Of these, `api` / `after` / `before` / `conflicts` / `kind` / `settings` / `tool` /
`debug` / `superseded` affect behavior,
and `name` / `description` / `version` / `author` are for display only.
`tool` is the declaration of a MOD-bundled settings screen (§3.12).
`debug` / `superseded` are flags to distribute but hide (§3.2.5).
`shares` is a key the loader does not read (`_manifest()` copies only the keys it knows),
and `tools/check_mods.py` reads `mod.json` directly.

Metadata is placed in JSON.
The GUI can build the MOD list without running a single line of code
(MODs being disabled and MODs that are broken can both be listed with names).
If it were placed in module variables, someone else's MOD would have to be imported just to display the list.

`status()["manifests"]` returns a uniform shape so that you do not have to write per-language branches
(if only one language is written it is filled in with the other, so `name["ja"]` always returns something).
It can also be written as a single string such as `"name": "Some mod"`.

`name` is the name lined up in the list, so keep it short (a guideline is 12 full-width characters / 30 half-width characters).
What the MOD does goes in `description`, how to play goes in `DOC.md` (§2.7), and design decisions go in the docstring of the entry file.

> This is a writing convention, and it is not checked.
> The name column stretches, so it is never cut at a fixed width,
> and what is drawn in the row is not the `mod.json` name itself either (`superseded` gets `〔main_024 で本体が取込〕` (merged into the game in main_024) attached).
> Checking the length would reject exact names and push toward making names worse in order to pass.

The log shows the folder name (not the `mod.json` name).
The folder name is unique per installation, does not get garbled even in a cp932 console, and is easy to grep.

### 3.2 Application order

#### 3.2.1 `load_order.json`

```json
{"order": ["000_recon", "001_crash_recorder", "100_fix_kivy_shutdown", "..."],
 "disabled": ["000_recon"]}
```

The MODs applied earlier are inner, and the MODs applied later are outer.
`"disabled"` is the actual state behind the GUI checkboxes, and lets you disable a MOD without changing the folder name
(if disabling were done with a `_` prefix, the moment you disabled it the name would disagree with the name in `"order"`).

The order is not decided from folder names so that folder names can be chosen freely.
The loader does not look at the numbers of the bundled MODs.

| Situation | Behavior |
|---|---|
| A MOD not in the order file | Not discarded; moved to the end (in folder-name order). It runs just by being placed. Only 9xx is not loaded (§2.6) |
| In the order file but no actual MOD | Skipped without reporting |
| The order file is broken / missing | Runs in folder-name order. Raising an exception here would wipe out all MODs |
| In `"disabled"` but no actual MOD | Does nothing |
| Disabled through `"disabled"` | Not loaded. Not reported (disabling is normal use, and is visible from the GUI check) |

#### 3.2.2 Number ranges of the bundled MODs

| Range | Category | Criterion |
|---|---|---|
| `000` | The foundation of operation | Recon and crash recording. Records the original state before others touch it |
| `100` | Fixes to the game's own behavior | Fix or adjust existing behavior (not limited to bug fixes) |
| `200` | Probes (read only) | Do not change values. It matters that they come after the fixes |
| `300` | New features | Add something that did not exist originally |
| `400` | Contributions | MODs taken in after being contributed. This range alone expresses the origin, not the contents |

Probes are placed after the fixes so that the probe records the raw arguments from before the fix
(the effect of a fix is logged by the fixing MOD itself).

Order matters only when two MODs hook the same target, and that relation is decided by range order:

```text
204_ wraps 103_ / 206_ wraps 104_ / 300_ wraps 205_
215_ wraps 313_ (the probe records the value after 313_ has run)
111_ wraps 102_ / 103_ / 105_ (replacement sees the body text before compression)
```

The range is not an axis of classification (if it changes the game's own behavior, it can be in the 100s even as a feature addition.
`400` is a range for origin, and if a contributed MOD is a probe it goes in 2xx. In fact `223_` is like that).

> There are contributed MODs that are not in `400`.
> Those taken in before this range was made are in the ranges matching their kind
> (`117_` / `118_` / `119_` are fixes, `311_` is an addition, `223_` is a probe),
> and they are not moved because renumbering would make the `state/` and settings of people playing impossible to find.
> Do not count contributions by number.
> What to count is `author` in `mod.json`,
> and the list is built from `author` in "MODs contributed by others" (`提供を受けた MOD`) in MODLIST.md.
> Where the rights lie is held by NOTICE, and `tools/check_mods.py` stops on a mismatch between the two.
>
> A contribution of a MOD itself and a proposal (PR) to our MOD are counted separately.
> What distinguishes them is the first name in `author` (= the origin):
> if the first is ours it is self-made, and the names that follow are the people who made the proposal (the top of `tools/mods_meta.py`).
> Proposals appear in "MODs that took in proposals" (`提案を取り込んだ MOD`) in MODLIST.md.

So each MOD declares its kind itself in `"kind"` of `mod.json`
(four words: `core` / `fix` / `probe` / `feature`).
The GUI only displays this declaration and does not derive it from the number range of the folder name.
In the display, state takes priority over kind (`superseded` appears as "merged" (`取込済`), and 9xx as "in development" (`開発中`)).

#### 3.2.3 MODs do not import each other. The loader's shared modules are shared

The loader registers a MOD as `instantale_mod_<folder name>` (by the MOD's folder name, even if "entry" points to a folder below it).
Importing by name would break the moment a number is reassigned, so a MOD does not import another MOD.
MODs connect by reading the same file, and if the other is not installed, nothing happens.

The party it is fine to share with is, from the start, the loader (`instantale_modloader.*`), which does not depend on numbers.

| Where it lives | Examples |
|---|---|
| The loader (shared) | How to read the game (`ui` / `frames`), how to decide where to save (`state`), writes that do not corrupt (`ctx.write_json`) |
| MODs (not shared) | Judgments specific to that MOD: what to show on which screen, how to rewrite a prompt |

##### What is shared among things that run outside the game goes in `tools\modtool.py`

A MOD-bundled settings screen (`tool.py`. §3.12) does not run inside the game.
It is a tkinter script that the loader's settings screen opens in a separate process, and what you want to share
is also GUI-side material such as how to decide locations, remembering windows, and color schemes.

| Where it runs | Where it is shared | Why |
|---|---|---|
| Inside the game (the hook side) | `instantale_modloader.*` | The only place reachable from an injected module |
| Outside the game (`tool.py` / GUI) | `tools\modtool.py` | The loader package is read by the game at boot. Do not add a tkinter dependency there |
| What is needed by both | `instantale_modloader.*` (e.g. `saves`) | Reachable from both inside and outside the game |

Conversely, code inside the game does not import `tools\`.
In the distribution it is included only in the loader-side package, and it is not on `sys.path` at injection either.

When something is being copied into several MODs, make it a shared module of the loader.
Copies eventually drift apart:

- The normalization of file names was copied into 4 MODs, and in `312_` alone the order of `strip` and `sub` was reversed, and it had neither the 120-character truncation nor the exclusion of `"."`
- Handling of Windows reserved device names (`CON` / `NUL`) existed only in `110_`, and the 3 copies did not have it

What has been moved into the loader so far.
In every case the reason for moving was that "the same thing had been copied into two or more":

| What | Where | Number of copies |
|---|---|---|
| How to tell worlds apart, and the file names made from it | `state.world_key` / `world_key_of_dict` / `world_filename` | 5 / 4 |
| The place that text going out to the LLM passes through | `llm.wrap_outgoing` (§5.3) | 2 |
| A way to ask the LLM just one question | `llm.ask` / `create_structure` / `as_dict` (§5.3) | 3 |
| Watching for aliases that appear later | `llm.watch_aliases` (§5.3) | 2 |
| A MOD-specific log | `ctx.logger` (§3.11.2) | 49 |
| Reading that expects a string | `frames.text_of` (§5.2) | 3 had each mixed it up in a different way |
| How to find the running app | `ui.find_app` | 7 |
| The two storage locations of quests, and how to order ids | `ui.quest_stores` / `id_sort_key` and others (§5.1.3) | 3 |
| How to build buttons added to the HUD, and their look | `ui.make_icon_button` / `paint_icon` and others | 3 |
| Money, and the "do not show now" flag | `ui.gold_of` / `add_gold` / `money` / `BUSY_FLAGS` | 3 / 2 |
| Unwrapping wrappers to take out the original function | `patch.unwrap` / `original_of` | 4 (2 of them removed only one layer) |
| Writes and reads that do not corrupt | `ctx.write_json` / `read_json` (§3.11.1) | 3 |
| How to make NPCs (raw data, templates, placement) | `npcs.make_npc` and others (GAME.md §2.23) | 2 (`320_` and a MOD in `local/`). `320_` (from version 10) and `323_` (from version 9) use `modnpc.create` (§5.7) |
| NPCs owned only by MODs, and a layer over regular NPCs | `modnpc` (§5.7) | 1 (`make_holder` of `330_`). The only one placed before a second was written; the reason is at the end of §5.7 |
| Facilities owned only by MODs (building, recording, rebuilding, roads, choices, and exits) | `modfacility` (§5.8) | 1 (`estate` of `330_`). Placed before the second one (an investment MOD) was written, for the same reason. If each MOD held its own common hook, the places that leak would increase by the number of copies |
| How to take ids through the game's numbering counter | `ids.claim` / `next_id` / `advance` / `audit` | 2 (`npcs` and `402_`). `npcs` numbered with `max + 1` and did not advance the numbering counter, so when the next town was generated the game overwrote the same id (VERIFICATION_LOG.md §2.77) |
| A place to put things on the HUD | `ui.overlay_host` (§5.1.3) | 2 |
| Truncation for display and logs | `frames.short` | 6 |
| How to look up a character, and the display name | `ui.character_of` / `character_name` | 5 |
| Re-reading a picture redrawn under the same file name (discarding Kivy's image cache) | `ui.reload_image` | 2 places (`138_` and the `expressions` integration API) |
| At the end of a battle, returning from custody (`escaped_member_in_battle`) to the list | `ui.put_back_party` / `return_escaped` / `player_to_front` | 4 places (`107_` / `147_` / `334_` / the `defeat` integration API). Only `107_` put the protagonist back at the front, and the others appended at the end. When the game itself put them back it was also at the end, so `defeat` rearranges with `player_to_front` |
| A capped record, and a one-time warning | `ctx.logger(cap=)` / `ctx.warner` (§3.11.2) | 5 / 4 |
| Running on the next frame | `ui.scheduler` | 5 |
| Calling the game's own save once after updating saved data (if called repeatedly, only the last one) | `ui.saver` (§5.1.3) | 2 (`330_` and `402_`, which holds two within one MOD) |
| Reading and writing per-world saved data (location, reading, cache, writing, lock) | `state.WorldStore` (§5.4) | 9. It had branched in three ways: whether it creates the folder, whether it holds a lock, and where it falls back to when it cannot read; and the side that reads another MOD's saved data was creating the other party's folder |
| Handling heavy processing serially in the background | `jobs.Worker` (§5.5) | 4. Even how to discard overflow, avoid duplicates, and batch had been copied the same |
| Picking JSON out of a model's reply | `llm.parse_json` / `strip_fence` (§5.3) | 5. How to strip code fences had branched into three ways |
| How to read a boolean the model returned | `llm.truthy` (§5.3) | 3. Which way unknown words should be treated differs per item, but the function side had hardcoded it |
| The in-game date | `ui.game_day` (§5.6) | 5. Only `312_` had a fallback during loading |
| One JSON per line (a table counted later) | `ctx.jsonl` (§3.11.2) | 9. Every time one probe was written, one more copy was added |
| A record that is not written if the content is the same as the previous one | `ctx.logger(dedup=True)` (§3.11.2) | 6. A sibling of `cap` and `warner`, and their docstrings referred to each other |
| Watching changes in window size (handlers do not pile up even on re-injection) | `ui.window_watcher` | 3. The same code, comments included, existed |
| Registering with the adventurer roster (both at runtime and in the save) | `npcs.enroll` | 2. The docstring of `323_` said it was a copy of `320_`'s `enroll` (both now use `modnpc.create`). By default it also writes to the world skeleton. For a registration that belongs to one playthrough, pass `skeleton=False` (GAME.md §2.32) |
| Rewriting an NPC for one playthrough only (nothing is written to the world skeleton) | `npcs.save_stores` / `set_location` (GAME.md §2.32) | 4. `326_` / `336_` / `911_` also wrote to the skeleton, and the values carried over to the next protagonist |
| Logging when a new protagonist's world already contains records toward a protagonist | `npcs.player_traces` / `install_trace_notice` (GAME.md §2.32) | The loader sets it up on every injection. MODs do not call it. It looks at the relationship toward the protagonist (affinity, marks, conversation count), the records of conversations and events, and people in a dungeon or in an area that does not exist. These cannot be told apart from values the player wrote to the skeleton on purpose, so neither the skeleton nor the save is rewritten |
| Listing a world's playthrough records | `state.playthrough_files` / `retired_playthroughs` (§5.4) | Used by `326_`, which reads the records of other playthroughs |
| How to read the on-disk save (location, obfuscation, list of worlds) | `saves.data_dir` / `decode` / `read_save` / `list_worlds` / `world_names` | 5. The key (`SAVE_KEY`) was scattered across `tool.py` of `130_` / `314_` / `324_`, `carryover.py` of `323_`, and `tools\rebalance_saved_bgm.py` |
| Infrastructure for bundled settings screens (location, settings, remembering windows, writing, color scheme) | `tools\modtool.py` (§3.12) | 6. `save_window` had branched into 4 variants, and one of them corrupted the dimensions of a maximized window |
| A declaration-driven per-world settings screen | `modtool.world_settings_main` (§3.12.1) | 2 were byte-identical copies of 501 lines |
| Writing money while preserving its type | `ui.set_gold` (`add_gold` was also changed to the same way of writing. §5.1.3) | 3. Only the loader's `add_gold` changed float money into int |
| Repainting the money on the left of the screen | `ui.refresh_status` / `set_gold(refresh=True)` (§5.1.3) | 6. Ones that route to the main thread and ones that do not were mixed, and 7 MODs did not repaint at all |
| Reading and writing an argument that can arrive by position or by keyword | `frames.arg` / `replace_arg` (§5.2) | 5 / 2. Behavior when it did not arrive differed between `327_` and `324_` |
| Judging whether the origin of a call is a MOD | `frames.mod_caller` / `passes_to_orig` (§5.2) | 2 (`214_` / `219_`). They were verbatim copies |
| Where tracks are kept and how to recognize battle tracks | `sounds` (§5.10) | 4. The docstrings referred to each other as "the same judgment as `106_`" |
| Reading the image-generation method and where to hook | `imagegen` (§5.11) | 4. The method table and the reading of `config.json` were copied character for character, and only `131_` was hardcoded to cuda and did not work on vulkan / cpu |
| How to walk the widget tree | `ui.walk_widgets` / `children_of` (§5.1.3) | 5 / 3. There were two orders for emitting siblings, and since both were orders confirmed in the real game, they were kept as an argument |
| Dimensions and telling widgets apart | `ui.rect_of` / `same_rect` / `numbers` / `close_enough` / `is_label` / `is_scroller` (§5.1.3) | 2 to 3 |
| The position of the game's `Cancel` (`やめる`) button | `ui.Screen.back_button_index` | 3 |
| Filling in a settings template | `ui.fill_template` | 3 |
| The id of the quest in progress, and the world-setting text | `ui.current_quest_id` / `world_overview` (§5.1.3) | 2 / 2 |
| Judging whether something can be made JSON, and how to connect saved data per playthrough | `state.jsonable` / `SysWorldStore` (§5.4) | 3 inside the loader / 2 (`modnpc` and `modfacility`) |
| How to read the JSON of a settings screen | `modtool.read_json` (§3.12) | 2 (`tool.py` of `322_` / `324_`) and 4 places inside `modtool` |
| Judging whether it is a facility's choice screen, and resolving the facility you are in | `ui.is_facility_screen` / `current_facility` | 6 / 10. It had split into a version that resolves the facility id only as str and a version that also resolves int, and a version that returns None when not found and a version that returns the id |
| Reading and writing affinity (the runtime character and the raw data of the save) | `npcs.affinity_value` / `affinity_of` / `set_affinity` (GAME.md §2.25) | 9 places / 2. It had split into a version that passes float, an int-only version, and a version that truncates to int, and a version that looks only at the runtime roster and a version that also looks at the raw data |
| Checking whether the ctx of a registration held by an integration API is spent | `instantale_modloader.alive` (`gates.alive` is the same function) | 17 (14 modules of integration APIs, plus `gates`, `holdings`, and `hudicons`). It was copied every time a new integration API was made. Only the registration for `llm`'s watching treated a ctx for which `superseded` raised an exception as spent. During re-application the ctx of the previous generation is also true (§3.6.1) |
| Putting in and taking out of the registries of small integration APIs (replacing the same owner, the order of live registrations, calling `fn` and the last 20 of `errors`) | `instantale_modloader.window_put` / `window_entries` / `window_call` | 9 (`quest_bands` / `quest_claims` / `quest_clients` / `rumors` / `shop_lineup` / `talk_affinity` / `town_events` / `value_limits` / `wanted`). It had split into integration APIs that move a replaced registration to the back and ones that leave it in the original position, so it was aligned to moving it to the back (after re-injection the order becomes the order of the current generation's registrations) |
| Building the screen for declared settings, and getting settings in and out, the footer, and the records page | `modtool.SettingsWindow` / `SettingsFooter` / `RecordsPage` (§3.12) | 6 (`tool.py` of `331_` / `336_` / `338_` / `342_` / `343_` / `911_`). How to handle items not placed on the screen and what to compare against when judging unsaved changes had split into three ways, and `343_` had no unsaved-changes confirmation on closing |
| The game's display language | `ui.language` | 5 (`134_` / `346_` / `409_` / `410_` / `411_`) and the loader's `battle_effects`. They were verbatim copies. In 1.24.0, the text that `134_`, `410_`, `411_` and `battle_effects` write is decided by the world's language, and the screen text of `346_` by the screen language, falling back to English for anything other than Japanese (§5.17 "The language context"). The `language` of `409_` keeps its name and points to `ui.language`. `ui.language` and `battle_effects.language` keep working as before and emit a WARN urging the move when called from a MOD (removed in v2.0.0. §3.9) |
| Resolving an area's guild | `ui.guild_of` | 2 (`320_` / `336_`) |
| Smoothing the NPC fields written by the LLM (name, kind and words of appearance, description of the land, experience level) | `npcs.clean_text` / `clean_name` / `clean_category` / `clean_look` / `area_notes` / `exp_level`, `npcs.NAME_MAX` / `LOOK_CATEGORIES` | 3 (`320_` / the cellmate of `336_` / the pursuer of `339_`). Only the `area_notes` of `339_` emptied a string description, so it was aligned to the side that returns the string as is |
| The unsaved-changes confirmation on closing | `modtool.close_window` / `confirm_unsaved` (§3.12) | 6 (`tool.py` of `111_` / `322_` / `324_` / `318_`, and `modtool`'s per-world settings screen and `SettingsFooter`) |
| A record written only once per key | `ctx.once` (§3.11.2) | 7. It had split into a form that holds the key separately from the text and a form that uses the text itself as the key, and a form that holds the memory per apply and a form that puts it in `sys` |
| A truncation notice, and a record that does not write the line of a previously written setting | `ctx.logger(cap_notice=, unrepeated=, span="injection")` (§3.11.2) | 5 / 5. The count and memory were put in `sys`, so they did not show up in the log after a manual re-injection |
| Reading and writing one field from either a dict or an attribute | `frames.field` / `set_field` (§5.2) | 12 / 1. It had split into three ways: plain `getattr`, a form that returns only the sentinel `MISSING`, and a form that returns the return value of `attr()` as is |
| Judging a number excluding bool, and reading the number in a string | `frames.is_number` / `to_number` (§5.2) | 9 plus the loader's `guards` / 7. It had split into copies that always return float and copies that make integer values int |
| Collapsing whitespace and then truncating | `frames.short(collapse=True)` (§5.2) | 4 |
| Filling in a format while keeping unknown names | `frames.safe_format` (§5.2. `ui.fill_template` also uses it internally) | 4 |
| Arranging one saved-copy entry in a fixed key order | `state.ordered` (§5.4) | 7. It had split into copies that discard unknown keys and copies that keep them |
| A per-process container placed in `sys` | `state.process_store` (§5.4) | `129_` checked the type and refilled it, and `338_` / `410_` / `411_` and others did `setdefault` without checking the type |
| Overlaying per-world settings inside the game | `state.WorldSettings` (§5.4) | 7. Some copies accepted swapping int and float and some did not |
| The protagonist's name | `ui.player_name` (§5.1.3. `talk_summary.player_name` also uses it internally) | 9 |
| The busy flags that are set, and battle flags | `ui.busy_flags` / `battle_flags` (§5.1.3) | 8 / 5 |
| The size and name of a land | `ui.area_size` / `area_name` (§5.1.3) | 9 / 9. The range of the save tables looked at, and whether to return an empty string or None when unreadable, had diverged |
| The state of a quest | `ui.quest_status` (§5.1.3) | 7 |
| The owner of a facility | `ui.facility_owner` (§5.1.3) | 9. Whether an empty string, dict, or list owner counts as no owner had diverged |
| A throwaway phase that runs the handling of a pressed button | `ui.Screen.run_phase` (§5.1.3) | 10 |
| The height and number of lines of laid-out text | `ui.text_height` / `text_lines` (§5.1.3) | 3. The format copied from the label was missing different parts in each copy |
| The mark of death, the affinity column, and the life record | `npcs.is_dead` / `player_row` / `life_log` / `life_log_text` (§5.15) | 5 / 4 / 3. Only the rescue of `336_` looked at the mark of death all the way to modnpc characters |
| Items being worn | `equipment.worn` (§3.3.6) | 3 (`408_` / `410_` / `411_`) |
| The path to the world skeleton and how to read it | `saves.world_data_path` / `read_world` (§5.16) | 3 (`143_` / `tool.py` of `318_` / `343_`) |
| A handle for a screen opened and closed with an HUD button | `panels.Toggle` (§3.3.17) | 5 |
| How to read an integer the LLM answered | `llm.whole` (§5.3) | 4 (`336_` / `337_` / `339_` / `341_`) |

```python
from instantale_modloader import state
worlds = state.WorldStore(ctx, "npc_profiles")  # location, reading, holding, and writing (§5.4)
key, bucket = worlds.of(app)

from instantale_modloader.llm import wrap_outgoing
wrap_outgoing(ctx, rewrite, label="my mod")     # rewrite(texts, site) -> list / None
```

##### When sharing a name, declare it in `mod.json` (`"shares"`)

MODs do not import each other, so when they connect, they look at the same name.
`122_` looks up the button that `113_` saved on the HUD by attribute name,
and `301_` and `403_` read the saved data of `311_` by the folder name in `state\`.
This way of connecting is not forbidden.

The trouble is when the same name appears without any intent to connect.
No exception is raised, and one side's feature stops working:

| What | When they collide |
|---|---|
| Marks of your own buttons (those starting with `mod_`) | The other party's `on_button_press` swallows your button |
| Attributes of widgets or `sys` (those starting with `_instantale`) | Two MODs write the same attribute over each other |
| Folder names in `state\` (the `*_DIRNAME` constants) | Two MODs write the same saved data over each other |

All that can be distinguished is whether it has been declared, so the writing side is made to declare:

```json
"shares": ["npc_profiles"]
```

A declaration that "this name is not mine".
Among the MODs that use the same name, if exactly one has not declared it, the owner is decided.
Zero (no owner) or two or more (a tug of war) are stopped by `tools/check_mods.py`.

It looks only at string constants directly under the module,
and does not follow names built inside functions.
Having this check lose trust because of false positives costs more.

##### Ids are taken with `ids.claim`. Do not decide them yourself

The game assigns the ids of `area` / `node` / `facility` / `npc` / `item` / `quest` sequentially
from `index` in the save, and overwrites them even if the same id already exists (GAME.md §2.23).
If a MOD decides an id with `max + 1` or by searching for a free slot from `0`, the numbering counter does not catch up,
and at the next generation the game uses the same number.
There is a case where a shopkeeper's raw data was replaced
(VERIFICATION_LOG.md §2.77).

```python
from instantale_modloader.ids import claim
npc_id = claim(app, "npc", write=write)        # takes the larger of the numbering counter and what actually exists, and advances the numbering counter
item_key = claim(app, "item", write=write)     # returned in the format "item_<n>"
```

`ids.audit(app)` lists the kinds where the numbering counter has not caught up with what exists (`make_npc` calls it
before numbering, and leaves `ids: index behind existing ids:` in the log).
When `facility` is behind in a real save (for example counter 230 against 234 existing), it is a bug in the game:
making a dungeon during play does not advance the counter. `152_fix_small_bugs` fixes it (GAME.md §2.28).

> Import the function directly, not `import state`.
> `301_` has a local variable `state = {...}` inside `apply()`.
> If the module were imported by that name, that assignment would make `state` local inside the function
> and the reference would become `UnboundLocalError`.

##### `state.py` is a compatibility surface, not an internal helper

The moment it was imported from a MOD, this became a promise on a par with `API = 1`.
If the output of `world_filename()` is changed, the existing `state/` of all MODs would become impossible to find at once
(`ctx.write_json()` only changes how it writes, but this is the location of the files themselves).

| What may change | What must not change |
|---|---|
| Internal implementation, comments | The name that comes from the same key |
| Adding a new argument with a default | Default behavior (including `suffix=".json"`) |

If you must change it, make it readable under the old name first.

`world_filename()` must be injective.
If it only normalizes to usable characters, there are pairs that end up with the same name (`"a/b"` and `"a\b"`, `"CON"` and `"_CON"`),
which leads to an accident of reading another world's saved data as your own.
So only when the normalized result differs from the original key, a short hash made from the key is appended
(ordinary world names get no hash, so existing files can still be found). The check is `test_state.py`.

#### 3.2.4 Make the MOD itself declare ordering assumptions

The order file is something touched by hand, and it does not know such assumptions
(dragging a row in the GUI can break it). Writing it only in prose does not protect it:

```json
{"after":  ["103_fix_eventlog_trim"],      should be applied after this (= outside)
 "before": ["105_fix_schema_compact"],     should be applied before this (= inside)
 "conflicts": ["104_balance_area_bgm"]}    makes no sense if enabled at the same time
```

`discover()` satisfies these with a stable topological sort.
The base order stays that of `load_order.json`, and the relative order of MODs not touched by constraints is not moved
(the intent of the rearrangement is kept within what satisfies the constraints).

| Situation | Behavior |
|---|---|
| A constraint points to a MOD that does not exist | Discarded. But reported in `problems` (a typo in the name) |
| A constraint points to a MOD that is disabled | Discarded. Not reported either (if the other party is not running, the order has no meaning) |
| A constraint points to a MOD that is hidden | Discarded. Not reported either (§3.2.5) |
| The constraints form a cycle | Runs in the order of `load_order.json` (does not wipe everything out here). Reported |
| The other party of `conflicts` is enabled at the same time | Only reported, and neither is disabled |

`conflicts` does not disable one of them
because in this loader, stacking several MODs on the same target is normal use,
and the loader cannot decide which should be removed.

> Do not mechanically re-sort `load_order.json` by number.
> Number order breaks `after`/`before` in 12 places (`A`→`B` is a declaration that A is placed before B, and `A`←`B` that A is placed after B):
> `117`→`112` / `213`←`311` / `215`←`313` / `217`←`314`, `307` / `218`←`315` / `223`←`402` /
> `231`←`306` / `233`←`331` / `314`→`307` / `323`←`403` / `333`←`402`.
> It does not break (the loader rearranges and runs), but the declaration and application drift apart,
> and `check_mods.py` reports it as a problem. The judgment is whether `python tools/check_mods.py` reaches 0 problems.

#### 3.2.5 Hiding developer-oriented MODs (debug mode)

Probe MODs (`2xx`) are tools for measuring causes, and are not needed just for playing.
Attach `"debug": true` to `mod.json`, and they run only while in debug mode.

The switch is `{"debug": true}` in `settings/loader.json`.
It is not the GUI's `gui.json` (that one is read only by the GUI, but this value is read by `discover()` inside the game).
It is not mixed into `mod_settings.json` either (the form there is "MOD folder name -> value").

`loader.json` also has `log_rotate` (log rotation), `modnpc_lift_roster` (whether to hide MOD NPCs from the roster iteration during saving. §5.7), `stall_guard` (whether to end the wait when a worker thread dies. §5.12), and `drift_watch` / `drift_heal` (watching for game updates, and re-applying detached hooks. §5.13).
All of these are values that affect the whole loader, and are not put in a single MOD's settings (in the version that put them in the settings of `229_`, while 229 was installed it affected every MOD that used ModNPC).

Controlling operation is done just by removing it from `order`. The following three points matter for hiding:

| Place | What it does | Reason |
|---|---|---|
| `discover()` | Removes from `order` but keeps in `listed` | The order of the list is written back to `order` when saved. If removed from `listed`, the moment you save in the GUI the entry itself disappears from the order file |
| `_order()` | Excludes from the report of "MODs not listed" | The loader disabled it, not `disabled` |
| `_sort_dependencies()` | Does not report constraints that point to a hidden party | Treated the same as a disabled party. So that `"after": ["205_"]` of `300_` does not show up as a warning every time |

`tools/check_mods.py` is called with `discover(debug=True)`.
The static check looks at all installed MODs,
so the range of the check must not change between debug mode ON and OFF.

If the presence of `load_order.local.json` were used as a substitute,
it would become an implicit judgment that "having placed a machine-local order file = a developer".
With an explicit flag, you can ask in a bug report, "please turn on debug mode and reproduce it".

##### Disabling a fix that the game itself has taken in (`superseded`)

This game sometimes takes in MOD-side fixes in updates (6 in main_024).
A fix that has been taken in becomes unnecessary, but if it is deleted, you cannot notice a regression.
So it is hidden in the same way as `debug`: `{"superseded": "main_024"}` (the value is the version it was merged into).

When another MOD takes in the same function, it is treated the same way, and the value is the name of that MOD
(`105_fix_schema_compact` is `{"superseded": "127_llm_response_speed"}`.
127 looks at the launch arguments, and applies the same compression only at a launch that shares the context length).
In debug mode the hidden side is also loaded, so if running twice together with the side that took it in is a problem, disable it in your machine-local order file.

How loading is handled is the same as `debug`, and they are kept separate because the reason for hiding differs
(if they looked the same, "things made for measurement" and "fixes that became unnecessary" would be mixed,
and the next time the game is updated you would not know which to bring back to try).

Before disabling, check with that MOD's own marker.
If the symptom merely does not appear, you cannot tell whether the game or the MOD fixed it (GAME.md §1.5 / §1.6).
The grounds used for the judgment are left on the GAME.md side (what can be written in `mod.json` is only the conclusion).

A MOD that rewrites something that remains in the save has a stronger reason to be disabled.
`110_` rewrites names and stores them in the save, while the game sanitizes on the path side,
so if it is kept after the game is fixed, only this side ends up on the side that changes things unnecessarily.
Idempotent things (clamping, trimming) and passive things (only recording when fired) do no harm if kept.

### 3.3 When several MODs ride on the same scene

If the outer one stops processing, the call does not reach the inner one.
When `304_` (merged) stopped the dissolution itself, `303_` (merged. Changes where a removed companion is placed) did not receive
`remove_party_member`.
If you stack them, make it so that "when the outer wrapper does not intervene, the inner one works as it originally did".

Change the mark key for each MOD (with the same key, presses fight over it. §5.1.1).

#### 3.3.1 If two MODs write the same value, the winner is decided by whether it is before or after `orig`

It is not decided by application order. The one that writes later wins, so even the outer one loses if it writes before calling `orig`.

| When the outer writes | When the inner writes | The last to write |
|---|---|---|
| After `orig` | After `orig` | Outer |
| Before `orig` | After `orig` | Inner |

If the timing is not uniform within the same MOD, the other party loses whether it is outside or inside
(`129_balance_item_price` writes before `orig` at only 2 places that go to the screen, and after at the remaining 8. The conflict with `405_regional_economy` is VERIFICATION.md §3.19.1).

Swapping the application order does not solve it. Bring the writing side into one place (the loader hooks it, and MODs only give answers).

Prices are held by the loader's common hook (`prices`. §5.9). Neither the side that places the formula nor the side that applies a multiplier hooks anything.

```python
prices.install(ctx, write)                      # the common hook. One, no matter how many MODs call it
prices.declare_base(owner, base_for)            # the formula. Only one wins (129)
prices.adjust(owner, fn, temporary=True)        # adjustments. Any number can be registered (405)
```

> The conflict can also be resolved in a form where the writing side (129) holds the entry point of post-processing as an attribute of `sys` (`sys._instantale_item_price_post`).
> But the entry point is visible only through a string in `sys` and `"shares"` in `mod.json`,
> and when the other party (405) was rewritten, the call came loose (PR#12).
> Connecting with `import` is more visible to the next person who rewrites it.

#### 3.3.2 Game durations are held by the loader's integration API (`durations`)

There are MODs that change a duration the game decides, such as the length of one inn stay
(`315_vacation_custom`), and MODs that want to match that duration (the stay at your own house in `330_real_estate`).
MODs do not import each other (§3.2.3), so the two are connected through the loader's integration API.
Neither knows the other's name.

```python
from instantale_modloader import durations

# The changing side (places the answer). If "leave it as the game has it", make it a function that returns None
durations.declare(durations.INN_STAY, stay_for,
                  owner=ctx.mod_name, write=write)

# The side that wants to match (asks). Always returns a dict. If nobody has placed one, the game's formula
plan = durations.inn_stay(app)          # {"months", "days", "length", "source"}
days = durations.inn_stay_days(app)     # months * 30 if there is no days
```

| Rule | Reason |
|---|---|
| The default is the game's own formula, and the loader holds it | An answer comes out even with no changing MOD. Do not put copies of the formula in each MOD |
| What is placed is a function, not a value | It changes with age and settings. Do not push the responsibility of placing it again onto the reader |
| A broken answer (not a dict, months unreadable, an exception) falls back to the game's formula with a `WARN` | So that you do not stop because of the other party's bug |
| If two MODs place the same kind, the later one wins and it is left in the log | The same as §3.3.1. Treated as the result of having both installed |
| The owner's name goes into `source` | So you can read later which value came from where |
| When you remove a MOD, `forget(owner)`. For MODs that were disabled or failed in apply, `boot()` removes them at the end | So that answers left in place do not remain (the registry survives across injections) |

Make the value of an integration API a last resort.
If you can get a value that can actually be observed from the game
(for `330_`, the number of months in the spec of the inn room's choices),
prefer that.
The integration API is for "the first time, before it has been observed".

> A form where MODs directly share an attribute of `sys` (`_instantale_vacation_length`) is
> allowed by convention (declared in `shares`), but then 315, which had been distributed first, would end up holding
> the name for 330, which came later. In line with "the party it is fine to share with is, from the start, the loader" (§3.2.3),
> the integration API and the default formula are placed in the loader.

The kinds, and the shape of the function to place.

| Kind | Answer | Function to place | Value without MODs (measured) | MOD that places it |
|---|---|---|---|---|
| `INN_STAY` | `months` / `days` / `length` | `fn(app)` | 3 months plus age, capped at 6 (GAME.md §2.17) | `315_vacation_custom` |
| `AREA_MOVE` | `walk_days` / `coach_days` / `coach_fare` | `fn(app, target_area_id=None)` | 90 days / 14 days / 1000G (`217_probe_area_move`) | `314_area_move_custom` |
| `TRAINING` | `days_per_year` / `course_years` / `activity_years` | `fn(app)` | 1 year = 365 days, 3 years at the start, activities are 1/2/2/3 years (`231_probe_training`. GAME.md §2.17) | `332_training_custom` |

For durations that change with the destination (distance adjustment), the asking side passes `target_area_id`.
What is passed is fixed for each kind, and `ask` passes it to the function.

> Training holds only the calendar (days in a year, years at the start, years per activity). The price (fixed at 300) is
> not a duration, so it is outside the integration API (the flow of training in GAME.md §2.17).
> When adding more, put the default formula here and make the names constants. Do not write values that have not been measured.
> `332_training_custom` puts the base duration of one stage into `days_per_year` and the multiplier for each training content into
> `activity_years` and places them here (the form of the multiplication is the same, so the answer is correct).
> For the price, it replaces the arguments of `TrainingStartManager.__init__` itself.
> The number of years the game counts (how the remaining years decrease) does not appear in the arguments, so neither touches it.

#### 3.3.3 Day advancement is hooked by the loader in just one place (the common hook of `durations`)

Even once a duration value is decided, making it take effect in the game means replacing the number passed to `elapse_days`.
If each MOD hooked this, the inner one would receive the number after the outer one had replaced it.
The only clue to tell them apart is "is it the same as the value without MODs (90 / 14)",
and that would require knowing the other MOD's name and behavior
(which goes against "the party it is fine to share with is, from the start, the loader" in §3.2.3).

```python
# The side that applies it (inside apply())
durations.install(ctx, write)          # the common hook. One per generation, no matter how many MODs call it
durations.claim_days(owner, days_wish, note=days_note, write=write)

def days_wish(app, days):              # the number of days wanted for that one time. None if not interested
    return {"days": 14, "since": record["moving_at"]}

def days_note(app, days, granted):     # always called after it is decided (whether it won or lost)
    ...                                # accumulating budgets goes here
```

| Rule | Reason |
|---|---|
| The hook is in one place in the loader. MODs only state their wishes | One place knows who wanted what. You do not need to know the other party's name |
| If there is one wish, that value. Increasing is also allowed | Distance adjustment (90 -> 270) takes effect |
| If there are several, the circumstance that started first decides, and the rest only apply a cap | The one that started first caused that day advancement. A general setting that overlaps later takes the stance of "do not extend beyond this" |
| `since` is `time.time()`. A wish that does not state it goes last | To be the deciding side, say "when it started" |
| A broken wish (exception, not a number) is ignored with a `WARN` | So that you do not stop because of the other party's bug |
| `note` also reaches the side that lost | So the accumulated budget does not disagree with the days that actually passed |
| Days of 0 or less are not asked of anyone | Do not make days in a round where the game passed 0 |
| `orig` is always called | Do not skip even the cleanup other than days (daily processing) |
| The decided line goes to the log of the MOD that stated the wish | `days: 90 -> 14 (307_… decided 14; 314_… wanted 30)` |

Processing before and after days advance (opening a commission whose due date has come in `325_`, settling rent in `330_`, and so on) is also called inside the same common hook.
A MOD passes it with `durations.on_days(owner, ctx, before=fn, after=fn)` and does not hook `elapse_days` itself (§3.3.21).
The before-processing comes before the days are decided, and the after-processing comes after `orig`. The after-processing can read `call.granted` (the days actually passed) and `call.moved` (the difference of the calendar before and after).

A quest that moves you to another land when cleared (`307_` / `325_`) advances days through the move.
So that a MOD that advances days after a quest (`344_`) does not overlap, the moving side answers with `durations.declare_quest_travel(owner, fn)`, and the advancing side asks with `durations.quest_travels(app, quest_id)`.
`fn(app, quest_id)` returns a boolean. Ask before the quest is cleared (before `QuestEndManager.execute`). Once cleared, the stage of the record advances.

The days that the game writes in the record of a move (`<旅の記録>` (`<Travel log>`) in `life_log`) are a constant, so if the days are changed by the common hook, the text disagrees.
When the common hook is installed, after moving to another town (the `after` of `AREA` in the `arrivals` integration API) `durations.correct_travel_records(app)` runs and fits the text to the days of the record's range.
A MOD that changes the days of a move does not need to fix it itself (VERIFICATION.md §3.126).

When the display is not Japanese, the record text in that language is also fixed (put into `TRAVEL_RECORD_FORMS` the source text of the translation table of the game's regular expressions, and the source text of how the days are phrased inside the text).

- If the record is in that language's form (for English, `<Travel log>… taking 3 months to go from …`. Told apart with `i18n.game_patterns`. §5.17), rewrite how the days are phrased
- If the record is in the form of the Japanese source text, first turn it into that language's text with the game's translation table and then rewrite it (a Japanese sentence with rewritten days does not match the game's translation table and would appear on screen still in Japanese)
- The phrasing of days is the translation (`i18n.game_translations`) of the source text "N months" (`Nヵ月`, a multiple of 30 days) or "N days" (`N日`). In English, `5 months` / `20 days`
- Languages with no form in the table (such as Traditional Chinese, where the spacing of the translated phrasing differs from the record's text) are not rewritten

Whether the game in an English world writes English text into `life_log`, or writes Japanese text and translates it on screen, has not been measured (either form becomes English text with up to the second of the above).
How to fix it in Japanese display is the same as before.

Probes (200s) are applied after the common hook = outside it,
so the property that they can record the raw days before a MOD replaces them is unchanged (`217_` / `218_` / `231_`).

> "The one that started first decides" is held with `since` because the start of a MOD's circumstance
> cannot be expressed by the nesting of calls. The arrival of `307_` may run on
> another thread beyond `process_choice` (the comment in `depart()`), and is not within a range you can enclose with `with`.
> The record (`moving_at`) already has that time, so no new lifetime needs to be added.

#### 3.3.4 Prices the game decides are also held by an integration API (`prices`)

In the same form as durations, the loader also holds in one place the amounts the game decides.
The location is `instantale_modloader/prices.py`, and the registry is the same single one as `durations`,
so cleanup is a single `durations.forget(owner)`, which removes both durations and prices.

```python
# The side that changes prices (`315_vacation_custom`)
prices.declare(prices.INN_ROOM, room_price_for, owner=owner, write=write)
prices.install_inn(ctx, write)                       # the common hook for inn prices (below)

# The side that applies a multiplier to the amount (the town events of `338_town_incidents`). Any number can stack
prices.adjust_inn(owner, fn, write=write)            # fn(app, quality, price) -> new amount | None
prices.install_inn(ctx, write)

# The side that wants to know the price in advance (`330_real_estate` / `331_facility_investment`)
price = prices.inn_room(app, quality, write=write)   # the amount after adjustments. int or None
base = prices.inn_room_base(app, quality)            # the amount before adjustments (the inn_room up to v1.15.0)

# The side that writes the name of a room in text (`327_inn_quality`)
name = prices.inn_room_name(app, quality)            # "name" of the answer, otherwise the game's name. str or None
name = prices.inn_room_name(app, quality, lang="en") # the game's name in English form (names given by a MOD are left as they are)
```

If `lang` of `inn_room_name` is omitted, the game's name is the Japanese source text (as before).
If a language code is passed, the game's name becomes the form in that language in the loader's table (`lang/<language>.json`. The same spelling as the room buttons).
If that language's table does not have it, it falls back to the English form (the same fallback as a MOD's translation table. §5.17).
A MOD that writes the room name into a prompt (`327_`) passes the prompt's language.

| Kind | Answer | Value without MODs (measured) | MOD that places it |
|---|---|---|---|
| `INN_ROOM` | `{"price": int}`. `"name"` (the name of the room) and `"label"` (the shape of the button. Default `{name}({price}G)`) may be added | Doghouse 0 / Simple bed 10 / Private room 100 / Luxury room 1000 (GAME.md §2.17) | `315_vacation_custom` |

**The common hook for inn prices** (`install_inn`. v1.15.1).
The loader holds the processing that makes inn prices take effect in the game.
If `315_` held it, nobody would make it take effect when only a MOD that applies adjustments to inn prices is installed.
There is one set of hooks per generation, the same no matter how many MODs call it.

| What the common hook does | Contents |
|---|---|
| Room buttons | Rewrites the `text` of the buttons in the spec of `VacationStartManager` with the name and the amount after adjustments. With the name without MODs and the amount without MODs, the game's wording is left as is. Does not touch the spec and `args` (the rebuild of the `choices` integration API) |
| Refusal for lack of money | If the amount differs from the amount without MODs and the money on hand is less than the amount, it refuses at the moment of pressing (the room selection remains. `intercept` of the `choices` integration API) |
| Prepayment adjustment | Before the game deducts, adds "the amount without MODs minus the decided amount" to the money. The deduction becomes exactly the decided amount in one go. In builds where the game did not deduct, it is returned |
| Telling rooms apart | The real value of `quality` (`GAME_ROOM_PRICES`). For builds where the vocabulary changed, it also records pairs of the screen label's amount without MODs and `quality`. If it matches neither, both the display and the amount are entirely the game's |

The `quality` that an adjustment function receives has been converted to the game's vocabulary (`kennel` / `bunk` / `private_room` / `luxury_suite`).
To remove an adjustment, use `durations.forget(owner)` (removed together with item adjustments and durations) or `prices.forget_inn_prices(owner)`.
Adjustments of MODs that were disabled, deleted, or renamed are removed by `boot()` and `unload()`, which also count the owners of inn price adjustments (`prices.inn_price_sources()`).

For an unknown `quality`, None is returned.
"Do not know" and "0" are made different answers
so that an estimated amount is not prepaid when the vocabulary changes with a game update.

> The reason to want to know the amount beforehand.
> A stay at your own building causes the game's stay, so the game deducts the inn price.
> The game writes money directly to `player.gold`, and there is no function where you can hook the moment of deduction
> (the recon list also has no payment function, and the only things you can hook are `__init__` / `execute` / `method` of
> `VacationStartManager`).
> In a form where you let it deduct and then return the difference in money, the calendar also advances within the interval where the difference is taken,
> so it would also catch the amount of a MOD that moved money in the same interval.
> If you add it beforehand, it is deducted and returns to the original, and in a normal round the subtraction itself is not needed
> (prepayment adjustment. The same method as the fare of `314_` and the inn price of `315_`).
> Only in a round where the books do not balance, a WARN is output and the difference is returned.

#### 3.3.5 The equipment numbers for each character are also held by an integration API (`combat`)

The MOD that owns the equipment slots (`333_equipment_slots`) and the MOD that builds the combat numbers (`319_battle_tactics`)
do not import each other. Only "how much attack and how much defense this character's equipment has"
is handed over through `instantale_modloader/combat.py`.

```python
# The placing side (333). The answer is only the equipment-side value (if summed, that result). None if there is no equipment
combat.declare(combat.ATTACK, lambda app, holder: ..., owner=owner, write=write)
combat.declare(combat.DEFENSE, lambda app, holder: ..., owner=owner, write=write)

# The asking side (319). None if nobody has placed one = as in the game
weapon = combat.attack(app, attacker)      # companion's attack = conventional + 2×√(ability × weapon) × rate
armor = combat.defense(app, defender)      # companion's defense = the game's value + armor × rate

```

The rate (%) of each enemy's HP and strength of a hit is also handed over through `combat`. The MOD that multiplies enemy HP and hits by a rate (319) asks, and a MOD that handles a specific enemy
(the assassin of `339_town_factions`) answers. The answer is per enemy, so any number of MODs may answer (they are asked in turn, and the first answer that returns a number is used).

```python
# The side that applies the rate (319). Registers in the integration API as the MOD that applies the rate, and asks for the rate per enemy. If nobody answers, its own default
combat.declare(combat.ENEMY_SCALER, lambda app, holder: True, owner="319_battle_tactics")
percent = combat.enemy_percent(combat.ENEMY_HP, app, enemy, ENEMY_HP)
percent = combat.enemy_percent(combat.ENEMY_DAMAGE, app, attacker, ENEMY_DAMAGE)

# The answering side (339). None for enemies it does not handle. Whether there is a MOD that applies the rate is enemy_scaler() (if none, it increases the HP itself)
combat.declare_enemy(combat.ENEMY_HP, lambda app, enemy: ..., owner="339_town_factions")
combat.declare_enemy(combat.ENEMY_DAMAGE, lambda app, enemy: ..., owner="339_town_factions")
combat.enemy_scaler()                      # the name of the MOD applying the rate / ""
```

All owners are MOD folder names (at each launch the loader removes entries under this name for MODs that were not applied).

`combat` holds only numbers. Putting items in and out of the equipment slots and the items being worn are in `equipment` (§3.3.6).

| Rule | Reason |
|---|---|
| The answer is the equipment value. Turning it into the number for one hit is up to the asking side | Ability, HP, bands, and level difference belong to the combat MOD. If the integration API held the formula, the formula would exist in 2 places |
| A companion's equipment only adds on top | The game without MODs does not read companions' weapons (the official answer). If it were a form where giving a weak weapon makes them weaker, the equipment slots would become a penalty. "The larger one" is also bad, because the companion's original value (from HP and level) is always larger than the equipment formula and never takes effect (real game). Multiply the original value by a rate and add |
| The player does not go through the integration API | The game itself passes the equipment value to `get_base_damage_value` / `get_instant_damage`. 333 hooks there. 319 uses the value passed |
| An exception, a negative number, or a non-numeric answer is None | The asking side leaves it as in the game. A broken answer does not stop combat |
| After a load, it also answers for owners whose window has not been opened yet | The game does not save companions' `equipments`. If it did not answer until the window was opened, a companion's equipment would not take effect in a battle right after loading (VERIFICATION.md §3.77). The equipment slots are not rebuilt in order to answer (it is called from inside the combat calculation) |
| `boot()` and `unload()` remove the entries of MODs that were disabled or failed in apply (connected to the cleanup of `durations.forget`) | The registry survives across injections. If left, it would keep asking the old function of the disabled MOD, and the companion's equipment value would keep riding on the combat numbers (VERIFICATION.md §3.80) |

The reason the official game does not let NPCs reference weapons is "writing everyone's equipment into the referee LLM's context breaks small models",
not a reason on the numbers side (`401_` holds it down with a character-count budget). The decision to add only numbers is VERIFICATION.md §3.70.

#### 3.3.6 Putting items in and out of equipment slots is also held by an integration API (`equipment`)

The MOD that owns the equipment slots (`333_equipment_slots`) and the MODs that handle companion equipment (the hand-over of `402_`, the text to the referee in `401_`,
the initial equipment of `407_`, and the appearance of `408_`) do not import each other. Putting a companion's item into the equipment slots and returning it,
and answering which items are being worn, are handed over through `instantale_modloader/equipment.py`.
It is kept separate from the combat numbers (§3.3.5).

```python
# The placing side (333)
equipment.declare(equipment.TOGGLE, npc_toggle, owner=owner, write=write)
equipment.declare(equipment.EQUIP, npc_equip, owner=owner, write=write)
equipment.declare(equipment.EQUIPPED, npc_equipped, owner=owner, write=write)
equipment.declare(equipment.GEAR, worn_of, owner=owner, write=write)

# The asking side. None means there is no equipment-slot MOD (or it cannot answer)
done = equipment.toggle(app, npc, item)     # put in / return on the open window (402's `Equip` / `Unequip`)
done = equipment.equip(app, npc, item)      # put in without opening the window (407's initial equipment). "equipped" / a string with the reason for refusal / None
flag = equipment.equipped(app, npc, item)   # True / False / None
worn = equipment.gear(app, holder)          # [(slot, item), ...] / None. Also answers for the protagonist
```

The game does not save companions' `equipments` (GAME.md §2.13.3). What keeps a companion's equipment across loads is
only the saved data of the equipment-slot MOD, so a MOD that wants to equip a companion goes through `equip`.
The `Equip` / `Unequip` (`装備` / `外す`) in the hand-over window of `402_` is also shown only when the equipment-slot MOD has placed `TOGGLE` (`equipment.source_of(equipment.TOGGLE)` is non-empty).
When `equip` is None (there is no equipment-slot MOD), `407_` ends by only passing the item to the inventory.

Only the equipment-slot MOD writes a companion's `equipments`. When `equipped` is not None (the equipment-slot MOD
has that owner), 402 does not release or clean up references even in a hand-over drag. When there were two writers, an item pulled from the equipment slots
to the protagonist's side remained in the companion's inventory too (VERIFICATION.md §3.70).

| Rule | Reason |
|---|---|
| `equip` goes through the same path as when the window is opened | It writes the position in the saved data, rebuilds the equipment-slot dict, and matches `equipments`. If the paths were separate, it would disagree with the rebuild done when the window is opened |
| `equip` first builds the protagonist's equipment slots | If only the companion's is built, the flag "built in this round" is set, and the protagonist's empty dict is read as no equipment and the game's weapon and armor are removed (333 version 22) |
| An exception or a malformed answer is None | The asking side goes back to the original way of reading (`equipments`) |
| `boot()` and `unload()` remove the entries of MODs that were disabled or failed in apply (the same as `combat`) | If left, the asking side would keep reading and writing the saved data of the disabled equipment-slot MOD |

##### Reading worn items even when there is no equipment-slot MOD (`worn`)

The way of reading that goes back to the game's `equipments` when `gear` is None is held by `equipment.worn`:

```python
items = equipment.worn(app, holder)               # [(slot, item), ...]. [] if there is nothing
items = equipment.worn(app, holder, free=False)   # removes the free slots of the equipment slots (slots whose name starts with "free" of equipment.FREE_PREFIX)
bare = [item for _region, item in equipment.worn(app, holder)]    # when only the items are needed
```

- If `gear` has an answer, use that slot's names and order (priority)
- If the answer is None, read weapon / wearable of the game's `equipments`, and make the slot `""`.
  The game's two slots are containers for kinds of equipment and not slots of the equipment slots, so they are not passed to the LLM or the screen as slot names
- If a value of `equipments` is an id string right after a load, resolve it from the inventory, and if it cannot be resolved, do not count it.
  A boolean is not regarded as an item
- The same item is returned only once, at the slot where it first appeared
- If `gear` returns `[]`, it does not go back to the game's slots.
  If `holder` is None, `[]`

Use it in place of the form where each MOD wrote "ask `gear`, and if None, read `equipments`".
For uses that do not want to count plain equipment (things that take effect only when the equipment-slot MOD is present), use `gear` directly.

##### Lending (fighting with a different item only for the duration of that scene)

The jailbreak execution of `336_` fights with improvised weapons and armor in place of the confiscated equipment.
Without touching the inventory or the equipment slots, it replaces only the two entries of `equipments` that the game reads, for the duration of the scene.

```python
# The lending side (336)
equipment.install(ctx)                                   # inside apply(). Hooks save writing and loading once per generation
item = items.make_loose(app, player, item_dict, "jailbreak_weapon")   # made by the game's generation, not put into the inventory
equipment.lend(app, player, {"weapon": item, ...}, owner=owner)
equipment.end_loan(app, player)                          # return it when the scene ends

# The asking side
equipment.loan(app, holder)      # {"weapon": item, ...} / None
equipment.lender(app, holder)    # the name of the MOD that lent / None
```

| Rule | Reason |
|---|---|
| Point weapon / wearable of `equipments` at the lent items, and redraw the Atk/Def at the top of the screen with the game's `ItemEquipManager.equip_item` | The game's damage, defense, and the `weapon: 名前(説明)` (`weapon: name(description)`) sent to the referee read `equipments`. If you change this, the numbers and the text agree (real game) |
| During the loan, `gear` and `combat` answer with the lent items (before asking the MOD that placed them) | The text of slots to the referee in `401_` and the numbers of `319_` do not read the real contents of the equipment slots (in the real game, not one real item name appeared in the request to the referee) |
| During the loan, the equipment-slot MOD does not rebuild the game's equipment and does not sum | `333_` rebuilds `equipments` from the equipment slots at every move of combat. If it rebuilt during the loan too, it would go back to the real equipment from the second move, and the equipment sound effect would also play every move |
| The save writes the id of the original equipment (a hook on `write_obfuscated_json_file`) | The lent items are not in the inventory, so if their ids remained in the save they could not be resolved at load. Even if it crashes midway, loading returns the original equipment (real game) |
| Loading (`World.__init__`) discards the loan. When returning to the scene, the lending side lends again | A loan is held per owner entity. Loading swaps the entity. 336 looks at the record of the execution (`jail_break`) and lends again only when returning to the continuation of combat |
| When returning, only the kinds that point at the lent items are put back | If you also put back the kinds the owner changed during the loan, the change would be erased |
| Even if lent repeatedly, the destination of the return is the equipment before the first loan | If it returned to the value before the second loan (the first lent item), the lent item would remain |
| When the lending MOD is disabled, `forget` returns it | If left, the player would keep fighting with the disabled MOD's items |

#### 3.3.7 Who speaks to you on arrival at a facility is also shared through an integration API (`arrivals`)

If two MODs begin the game's original conversation right after arriving at a facility (`300_event_facility_arrival` and others),
two conversations start on the same arrival and do not mesh.
`instantale_modloader/arrivals.py` decides which one speaks.

```python
arrivals.install(ctx, write)                 # inside apply(). One wrapper that counts moves per generation
arrivals.offer(app, owner, priority)         # when it decides to speak (right after the move)
if arrivals.winner(app) not in (None, owner):   # right before starting the conversation (after hands are free)
    return                                   # yield
arrivals.withdraw(app, owner)                # only when called off before starting (left the facility, etc.)
```

| Rule | Reason |
|---|---|
| An arrival is told apart by the move number (`install` counts it before the `orig` of `move_phase`) | If told apart by facility and time, when you re-enter the same facility the previous arrival's offer remains and it keeps yielding |
| An offer is made right after the move, and checked right before starting the conversation | Right before starting (after `when_idle`), the offers for the same arrival are all in |
| The offer is not withdrawn after the conversation starts | If withdrawn, the side that checks later would see no offer and a second conversation would start |
| With the same priority, the one that offered first | The priority of `300_` is 0 (it yields if another MOD speaks) |
| The form that adds one line to the movement narration (the narration mode of `300_`) does not take part in the sharing (neither offers nor checks) | The one line comes out first inside `move_phase` and cannot yield. If only the offer were made, a MOD that offered later with the same priority would yield to this one, which does not start a conversation, and stay silent. Overlapping with another MOD's conversation on the same arrival is accepted |

Only when no MOD calls `install` is it told apart by facility and time (`WINDOW_SECONDS`).
A MOD that offers also calls `install` (the hook mark from a previous generation also remains, so with `offer` alone the number does not advance and the offer carries over to the next arrival).
When the prioritized side gives up the conversation (could not wait until hands were free, etc.), withdraw with `withdraw`. If not withdrawn, the side that yielded also does not speak on that arrival.

The processing before and after arrival (`move_phase` for a facility, `AreaMoveManager.execute` for a town) is also hooked in just one place and called by this integration API (§3.3.21).
Registering with `arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)` also installs the number hook (the same as having called `install`).
The before and after of building a town move (`AreaMoveManager.__init__`) and how to read the destination (`AREA_SETUP` / `move_of`) are also in §3.3.21.
A reservation for the MOD that decided to speak to replace the first line of the conversation is `arrivals.opening` (§3.3.41).

#### 3.3.8 The cap on affinity that conversation can raise is also shared through an integration API (`talk_affinity`)

MODs that raise or lower affinity based on the contents of a conversation all use the same cap.
On the other hand, there are MODs that use affinity as a gauge of how far a relationship has progressed (such as a character whose attitude softens as affinity rises).
If that character could be raised to the cap through conversation alone, the relationship would advance skipping the opportunity that MOD prepared.
`instantale_modloader/talk_affinity.py` lets the MOD that owns the character narrow that character's cap.

```python
talk_affinity.limit(owner, ctx, fn)          # the side that owns the character. Inside apply(). fn(app, npc_id) -> cap / None
value, by = talk_affinity.ceiling(app, npc_id, your_own_cap)   # the side that raises affinity. Right before raising
```

| Rule | Reason |
|---|---|
| What is returned is the lowest of your own cap and the caps specified by other MODs (`by` is the owner that decided it, None if it stayed your own cap) | It only narrows and never widens. If there were an API that widens, other MODs could break the balance decided by the raising side |
| It does not concern the lowering side | The side that owns the character has no reason to stop being disliked |
| One registration per owner, and the same owner replaces it | Each re-injection, the new generation registers again |
| A registered ctx that is spent (`ctx.superseded()`) is not counted | So that when that MOD is removed in a new generation, the previous generation's registration does not remain and keep taking effect |
| If `fn` raises an exception, it is regarded as not specifying a cap (left in `errors`) | Not being able to ask for the cap must not stop the whole affinity judgment |

#### 3.3.9 The nationwide wanted line and the pursuer's battle are also shared through an integration API (`wanted`)

The pursuer of `336_crime_overhaul` (formerly `316_bounty_hunter`) has a line: "if the total wanted weight of all lands is at or above this, they chase you even in a land where you are not wanted".
A MOD that returns the lawfulness over time wants to know the line, so that it does not return it beyond the line and thereby lift the nationwide wanted status.
In `instantale_modloader/wanted.py`, the MOD that has the line places it and the MOD that moves the wanted status asks.
How to count weight (how far below 0 the lawfulness is. Lands that are not wanted are not counted) is held by the same module, and the pursuer's conditions and strength are also counted with it.
The pursuer that places the line and the expiry that reads the line are both features inside `336_`, but they read through the integration API (it works in the same form when another MOD places the line).

```python
wanted.declare_hunted(owner, ctx, fn)       # the side that has the line. Inside apply(). fn(app) -> total line / None (does not chase from everywhere now)
line, by = wanted.hunted_line(app)          # the asking side. (None, None) if nobody has placed one
wanted.weight_of(wanted_level) / wanted.total_of({land: wanted_level}) / wanted.total_weight(character)
wanted.on_hunt_end(owner, ctx, fn)          # the side that receives the end of the pursuer's battle. fn(app, hunt)
wanted.hunt_ended(app, hunt)                # the side that sent the pursuer. The end of the battle (after BattleEndManager.end_phase)
wanted.declare_shop_pressure(owner, ctx, fn) # the side that places the shop price rate. fn(app) -> the rate in the current land (0 to 1) / None
rate, by = wanted.shop_pressure(app)        # the side that reads the rate. (0.0, None) if nobody has placed one
wanted.take_shop_pressure(owner, ctx)       # the side that takes over the rate and applies it to prices. Inside apply()
taker = wanted.shop_pressure_taker()        # the side that placed the rate checks. The owner that took it over / None
```

When there are two or more owners that take over, the first in the order of owner names (`sorted`) that is still alive takes over.
In the bundle, only `341_` takes over.

`hunt` is `{"by", "outcome", "difficulty", "here", "total"}`.
`outcome` is passed the `end_type` of the game's `BattleEndManager(app, end_type)` (win `'won'`, escape `'escaped'`. GAME.md §2.10).
Which battle is the pursuer's battle can be known only by the MOD that sent the pursuer (it uses the same battle as the game's own guards, so it cannot be told apart from the battle side).
So the notifying side is limited to the MOD that sent the pursuer.
The pursuer (`hunter.py` of `336_`) sets a flag in `start_battle` of the manager it built, and notifies only once at the end (`by` is `336_crime_overhaul:hunter`).
When another battle starts, the flag is discarded (so that it is not confused with the battle after losing to a pursuer and getting a game over).
The advance payment for defeating them is paid by the pursuer feature itself at the same end (it is a feature that does not work unless a pursuer comes).
There is currently no bundled MOD that receives the end, but the notification continues as an entry point for other MODs to add something to the pursuer's battle.

The shop price pressure is an API for separating how much to move shop prices in a wanted land (the rate) from which way to move them (the direction) (2026-10-20).
The rate is held by `336_crime_overhaul`, which counts the wanted weight (wanted weight × per-point amount, with a cap), and the direction is held by `341_shopkeeper_attitude`, which decides from the shopkeeper's personality.
While a MOD that took it over exists, the MOD that placed the rate does not output prices or messages itself (so it is not applied twice in the same shop).
If none exists, the MOD that placed the rate applies it by its own rules.

| Rule | Reason |
|---|---|
| If no MOD placing the line is installed, `(None, None)`. The asking side treats it as if there were no nationwide wanted status at all | In a way of playing with the pursuer MOD disabled, you are not stopped by a line that does not exist |
| The pursuer does not place a line (`None`) with settings that turn it off, set the occurrence rate to 0, or turn off all the scenes where it comes | Settings where pursuers do not come are the same as not being installed |
| If several place one, the lowest line (`by` is the owner that placed it) | You are chased if any one condition is met |
| One registration per owner. A registered ctx that is spent is not counted. If `fn` raises an exception, it is regarded as not placing a line (left in `errors`) | The same as `talk_affinity` (§3.3.8) |
| Settings are read when asked (this is why `fn` is a function) | If you change the line in the GUI, it takes effect from the next query |
| A copy of `hunt` is passed to the end receivers, and even if a receiver raises an exception it is delivered to the remaining receivers (left in `errors`) | A receiver's bug must not stop the pursuer MOD's cleanup (restoring the lawfulness) |
| If several place a shop price rate, the largest. Stops at 1, and a function that returns None, a boolean, or raises an exception is regarded as not placing one | Being wanted in any one land puts the shop on guard |
| The owner that took over the rate returns only while its registered ctx is not spent | In an injection where the MOD that took it over is disabled, it goes back to the MOD that placed the rate applying it itself |

#### 3.3.10 Triggering the game's guard battles is also done through an integration API (`guards`)

The pursuer of `336_crime_overhaul` (formerly `316_bounty_hunter`) and the jailbreak execution both borrow the game's guard battle and trigger it with only the strength changed.
The strength is decided by a single number that reaches two places called from within `create_guard_enemies` (the difficulty of `guard_npc_generator` and the difficulty of `generate_enemy_instance_from_quest_dict`) (GAME.md §2.20).
If each MOD hooked the same two places, which replacement wins would be decided by the order the wrappers stack, so `instantale_modloader/guards.py` hooks them just once.

```python
guards.install(ctx)                      # inside apply(). Hooks only once per generation no matter how many MODs call it. The record is in modloader.log
phase = guards.build(app, difficulty)    # builds BattleStartManager(app, 'guard', None). If difficulty is None, the strength is as in the game
screen.start_phase(app, phase, "衛兵")   # it is the MOD that triggers it
guards.arm(phase, difficulty)            # re-decide the strength after building / remove it with None
```

| Rule | Reason |
|---|---|
| The replacement is only inside `start_battle` of the manager that was built | If left open for a time, it would also strengthen guards the game itself sent in the meantime (it happened in `316_`) |
| The built manager is marked with a weak reference, and the mark is removed on leaving `start_battle` | Do not leave marks on a manager that was discarded without being triggered. It is used up in one battle |
| The position of the difficulty in an enemy entity is that one if there is a single number, or the 5th measured if there are several | It follows even if arguments increase or decrease. If not found, it lets the original be made as is |
| Renaming and when to trigger belong to the MOD | The integration API is only the strength. The pursuer's renaming and the jailbreak body text (both in `336_`) differ by scene |

#### 3.3.11 Ending a defeated battle without killing is also done through an integration API (`defeat`)

When the protagonist falls, the game creates a `GameOverManager` inside `BattlePhaseManager.check_battle_end` (game over deletes the save).
`334_colosseum_custom` (losses in the colosseum) wants to continue the story even after falling.
The procedure for wrapping up (restoring HP, making it the same state as the game's own escape, triggering `BattleEndManager(app, 'escaped')`, skipping the remaining moves, and catching the division by zero in the enemy panel right afterward)
was passed in the real game of `334_`, and `instantale_modloader/defeat.py` hooks just once, and MODs register only "I take on this battle".
`336_crime_overhaul` makes it a game over if you fall in the jailbreak execution, so it does not use this (2026-10-05).

```python
defeat.install(ctx)                      # inside apply(). Hooks only once per generation. The record is in modloader.log
defeat.declare(owner, ctx, decide)       # decide(app) -> None (a battle it does not know) / {"text": one line of body text, "hp": HP to leave, "then": fn(app)}
defeat.surrendering()                    # whether it is in the middle of triggering the wrap-up ending (seen from the end_phase that runs inside it)
```

| Rule | Reason |
|---|---|
| It asks only when the protagonist's HP is 0 or less. It wraps up as the battle of the first registration that returns a dict | Which battle is its own can be known only by the MOD (the colosseum flag, the mark of a battle it triggered) |
| The `BattlePhaseManager` that was wrapped up is marked, later judgments return "decided", and the remaining moves (`handle_battle_situation` / `reduce_status_turns_and_log`) are skipped | Even after wrapping up, the game's battle loop processed the enemy's next move, pulled a vanished enemy, and the worker thread died with `KeyError` (real game of `334_`) |
| It records the protagonist's value that is removed from the list during combat, and puts it back only when the game did not | A fallen protagonist cannot be placed in custody anywhere. If put in custody, the game puts it back as in an escape (GAME.md §2.10) |
| Fallen companions are not handled | Whether to put them back in the list is up to the MOD (`334_` puts them back) |
| Since it is an escape-type ending, the game lowers the lawfulness of that land by 10 | Whether to put it back is up to the MOD (`334_` has a setting to put it back) |
| One registration per owner. A registered ctx that is spent is not counted. If `decide` / `then` raises an exception, it is regarded as returning nothing | The same as `wanted` (§3.3.9) |

#### 3.3.12 Quests not shown on the board, and notes attached to quests, are also handled through an integration API (`board`)

Some MODs create quests with the game's own quest generation, hide them from the guild board, and have them taken from their own entry point (the underground jobs and escape from the execution ground of `336_crime_overhaul`).
A MOD that picks up and clears the board's quests selects "uncompleted quests of that land" from the list of the world's quests.
Without the integration API, it would also pick up the hidden quests, treat them as cleared, and even remove them from the `Underground Request Board` (`裏の依頼掲示板`) (the real game of 2026-10-05).

```python
board.declare_kept_off(owner, ctx, fn)   # the hiding side. Inside apply(). fn(app) -> a list of ids of quests not shown on the board
board.kept_off(app)                      # the reading side. A set of string ids (empty if nobody has placed one)

board.declare_notes(owner, ctx, fn)      # the side that places notes. fn(app, quest_id) -> a dict of notes / None
board.declare_notes(owner, ctx, fn, story=True)   # the side that places notes on story quests. fn has the same form
board.declare_listing(owner, ctx, fn)    # the side that shows a list. fn(app) -> {"title": title, "search": text of the search button} / None
board.notes(app, quest_id)               # the reading side. The combined notes (every key in the table below is present)
board.notes(app, quest_id, story=True)   # the reading side. The notes on a story quest
board.listing(app)                       # the reading side. The MOD's list being shown now (with `owner` added) / None
board.fee(reward, pct)                   # both sides. The amount the `pct` of `options` takes from the reward (rounded down)
```

A MOD that shows the board on its own screen (`931_quest_board`) reads the quests lined up in the game's choices and draws them.
The choices hold only titles, so it cannot know a reward or stamina cost changed by another MOD, nor tell a list a MOD shows from its own entry point (the underground board of `336_`) from the guild board.
So the MOD that made the change places the notes, and the MOD that shows the list places the title.

| Note key | Contents | When two MODs place it |
|---|---|---|
| `mult` | Reward multiplier | Multiplied together |
| `stamina` | Stamina the protagonist loses on clearing it (the minimum loss) | The later registration |
| `kind` | Name of the kind of quest | The later registration |
| `summary` | A replacement for the quest summary (such as the text without a line a MOD added to it). An empty string means there is no summary to show | The later registration |
| `days` | Days until it is withdrawn | The smaller one |
| `rows` | A list of `(heading, contents, tone)`. The tone is `"gain"` / `"loss"` / None | Listed together |
| `options` | A list of things that can be turned on and off before taking the quest. One entry is `{"text", "note", "pct", "on", "press"}` | Listed together |

The side that places them passes the text already translated into the screen's language.
`options` is for changing the terms in exchange for part of the reward, like the cover-up of `336_`.
`pct` is the share (%) taken from the reward (after the multiplier) while it is on, and is 0 if omitted.
`press(app)` only switches the state on the side that placed it, and the reading side asks for the notes again after the press and redraws.
Both sides compute the amount with `board.fee` (so that the amount shown and the amount taken on clearing never differ, not even by 1 gold).
The test is `test_board.py`.

| Rule | Reason |
|---|---|
| The reading side does not target the placed quests, does not hide on its own, and does not subtract from the count of uncompleted ones | The MOD that placed them hides them from the board and subtracts from the count. If both did, it would subtract twice |
| One registration per owner. A registered ctx that is spent is not counted. If `fn` raises an exception, it is regarded as having placed nothing | The same as `wanted` (§3.3.9) |
| Notes on story quests are registered and read separately with `story=True`. A MOD that answers for both registers twice (`142_`) | Story quests are in a separate table, and their ids overlap with those of the town's quests (GAME.md §2.9.1). If the same function were asked, a MOD that knows only the town's quests would answer with the notes of a different quest that has the same id |
| Cleared quests may also be placed (`336_` also places cleared underground jobs) | `301_quest_from_conversation` turns quests not shown on the board into a rumor that hides who went (§3.3.23). The board does not show cleared quests, so it does not affect the hiding side's count |

#### 3.3.13 The protagonist being confined is also handled through an integration API (`confinement`)

The game does not move your location during a sentence, and does not hold a flag saying you are confined (GAME.md §2.20).
`336_crime_overhaul` starts a conversation with a cellmate inside the cell. When `301_quest_from_conversation` adds "make a quest from this story" and "accept the quest (end the conversation)" to that conversation,
you can accept the quest and walk out of the cell (the real game of 2026-10-05. Both were lined up).
The jailbreak list of `336_` does not have the game's sentence buttons, so `316_bounty_hunter`, which reads "serving a sentence" from the choices, mistook that screen for being outside the cell and triggered a pursuer (the code review of 2026-10-06).

```python
confinement.declare(owner, ctx, fn)   # the confining side. Inside apply(). fn(app) -> a reason string / None
why, by = confinement.why(app)        # the reading side. (None, None) if nobody is confining
```

| Rule | Reason |
|---|---|
| While confined, the reading side does not add choices that move the scene (quests, movement, hiring, etc.) and does not trigger events that move the scene (pursuers, etc.) | The confining MOD does not know other MODs' choices and events. The side that adds and the side that triggers withdraw on their own |
| The confining side returns a reason on the screens inside the cell where the game's sentence buttons are not lined up (336 does so while talking with a cellmate and during the jailbreak list) | The annual screen of the sentence has the game's sentence buttons lined up, so the reading side can tell from them. It is not a facility screen, so choices added to facilities do not appear in the first place |
| One registration per owner. A registered ctx that is spent is not counted. If `fn` raises an exception, it is regarded as not confining | The same as `wanted` (§3.3.9) |

#### 3.3.14 Choice buttons are handled through an integration API (`choices`)

A MOD that adds buttons to the choices has many things to obey, and if even one is missed it breaks.
- The rebuild (`refresh_choice_buttons`) goes only as far as `to_display_buttons` and does not draw to the screen (GAME.md §2.2)
- The save writes only the `text` and `spec` of buttons, and the MOD's marks disappear. On load, remnants without marks come back (`ui.Screen.prune_stale`)
- In a rebuild in the middle of a load, characters (`world.characters`) are still 0 or nearly empty, and the roster is still empty.
  Buttons that are shown based on characters do not appear there (2026-10-06, `336_`'s `Sell stolen goods` (`盗品を売る`) and `Bet on <name>'s guidance` (`〈名前〉の手引きに賭ける`)).
  When the conversation partner is not yet there, a button that identifies and removes companions fails to be removed and appears (2026-10-18, `301_`. VERIFICATION.md §3.102)
- Pressing a MOD's button does not make the game save. A state where only the amount paid or the record advanced disagrees with the load (the guard bribery and trial of `336_`)

The integration API takes this on in one place. All a MOD registers is "what to do when rebuilt" and "what to do when a button with its mark is pressed".

```python
screen = ui.Screen(ctx, write, tag="…", mark=MARK)        # the mark key differs per MOD (start it with `mod_`)
choices.provide(ctx, screen, refresh=fn, after=fn2, presses={"mark_prefix": handler, ...}, intercept=fn3, trim=fn4)
#   refresh(app, buttons)  before the rebuild. You may rewrite the game's list (`app.buttons`) directly. Called even if the list is empty or None
#   trim(app, buttons)     after the refresh of all MODs (before the rebuild). Narrows the list including buttons added by other MODs.
#                          Added for the assassin's conversation of `339_` (`301_` later added "accept the quest (end the conversation)",
#                          and you could get out without fighting. Real game). To make the screen only your own buttons, the declarative API's claim (below) is now the way
#   after(app)             after the rebuild (after `to_display_buttons` has been assembled)
#   handler(app, action)   a button whose `screen.mark_of(entry)` starts with "mark_prefix" was pressed. Not passed on to the game's press.
#                          If it returns True, the integration API calls the game's own save (something was paid / saved data was changed)
#   intercept(app, entry, button_index)
#                          called before the mark dispatch, whichever button is pressed (for MODs that look at the game's own buttons by spec and refuse them /
#                          do something beforehand). If it returns True, it stops the press (not passed on to the game),
#                          and the integration API calls the game's own save (because the game does not save on a press that was grabbed. It was not called up to v1.23.0)
choices.pressed()          # the button whose press is being dispatched now (read inside handler / intercept)
choices.refreshing()       # the (args, kwargs) of the rebuild being dispatched now (read inside refresh / after. `reset_page`, etc.)
choices.from_save()        # whether it is a rebuild of choices restored by a load (read inside refresh). True from when the world is swapped until the first rebuild after the characters are in place.
                           # The wording is what was stored in the save, and a MOD may have rewritten it in a previous launch. A MOD that records the original value as the game's wording does not record while this is true (the inn price of prices)
choices.ready(app)         # whether the characters are in place (False in the middle of a load). During a conversation, it also checks that the partner is among the characters
```

The call order is the same as when MODs stacked wrappers themselves (migrating does not change the order).
Wrappers stack more outward for MODs loaded later, so `refresh` / `intercept` go to the later-loaded MOD first,
and `after` goes to the earlier-loaded MOD first.
`trim` comes after all `refresh` calls, and like `refresh`, the later-loaded MOD goes first.
The loader's parts (owners starting with `loader:`. `loader:modfacility`) are lined up as if loaded before MODs at any launch.
`modfacility` registers from inside the apply of MODs (330 and 331) on the first launch, and from the rebuilding of common hooks before MODs (§3.5) from the second,
so if it were appended at the end, the call order would change at each launch (the review of v1.18.0).

| What the integration API takes on | Contents |
|---|---|
| There is only one wrapper, in the integration API | Hooks `refresh_choice_buttons` / `on_button_press` / `save_game` only once per generation and distributes to the registered MODs |
| Carrying marks over | Right before saving, writes the `(text, spec, mark)` of buttons with marks into the world x protagonist saved data (`state\choices\`). At the first rebuild after the load, re-attaches marks to buttons with the same `(text, spec)`. For marks starting with `MARK_PREFIX` (`mod_`), the marks of MODs not registered with the integration API also come back |
| After a load | If a rebuild ran with characters not in place (= in the middle of a load. 0 characters, or in a conversation but the partner is not among the characters. `ready`), it sets up a watch, waits until the characters are fully in place (the count is the same twice in a row), waits a little for the roster, and if hands are free rebuilds once and draws. If the world is swapped again in succession, it waits again |
| Saving after a press | If `handler` returns True, calls the game's own save through `ui.saver` |
| Re-closing the right panel | At every rebuild, waits for drawing to finish and hands to be free (at most 30 seconds. Replaced at the next rebuild), and if the choices fit in the left panel but the right panel remains open (`ui.right_panel_left_open`), lowers the HUD's `in_battle` for just that once and re-closes it with the game's own `update_button_texts` (`ui.fold_right_panel`). Rebuilding the choices goes through here for both MODs and the game, so it does not matter who triggered the battle |

| Rule | Reason |
|---|---|
| Do not tell loads apart with a wrapper on `load_game_new` | In a load that started before the wrapper was attached, the processing behind the wrapper does not run (the real game of 2026-10-06. The round where launch re-application and the load overlap). `ui.refresh_choices_after_load` was in this form, and there were rounds where it did not run |
| The watch after a load does not end even if a re-application arrives while waiting | If it ended, the new generation would not have seen the rebuild in the middle of the load, and nobody would rebuild (real game). It is a one-time thing of at most 60 seconds, so it does not pile up |
| Marks are re-attached only at the first rebuild after the load. Moreover, only when it is the same screen as when saved (the order of the button wordings is all the same) | If a mark is attached when a game button with the same `(text, spec)` lines up later (such as `Surrender quietly` (`大人しく捕まる`) in the next guard scene), it steals the press of a different scene. If you remake a protagonist with the same name in the same world, the saved data key becomes the same, and the previous playthrough's marks get attached to a different screen |
| The watch after a load is not set up merely because the world was swapped | If the world changes with the characters in place, there is no reason to add a rebuild. If a watch cuts in during reading, a MOD's processing runs at the moment the world and the saved data key disagree (in 331's check, buildings of the previous world leaked into another world's saved data) |
| State that affects which buttons are shown is not held in memory | Marks come back, but memory state is erased by a load. Put it in the world x protagonist saved data (§3.11) |
| Avoid putting characters into button conditions as much as possible | During a load there are 0 characters. The button appears because the integration API rebuilds after they are in place, but it does not appear for a moment until then |
| One registration per owner. Re-injection replaces it. If the registered ctx is spent and has not been replaced, it is not called | The same as `wanted` (§3.3.9) |
| The right panel is not fixed per MOD that triggered the scene, but closed in one place in the integration API | When combat starts, the HUD's `in_battle` goes up first, and the game does not close the previous screen's right panel. It happens whoever triggers it (GAME.md §2.2), and it happened separately with the pursuer of `316_` and the jailbreak execution of `336_`. The "`display_button_load(0)` at the first signal" that `316_` had works only when it passes before the flag is raised, and does not work after drawing has finished (real game). Removed in version 4 |
| The re-closing touches neither coordinates nor `opacity` and leaves it to the game's `update_button_texts` | So that it does not disagree with the shape in which the game closes it (only the panel's `opacity` is 0 and the buttons inside stay as they are). `in_battle` is a BooleanProperty with no watchers, and is lowered only during one call and put back right away |
| Not looked at when the right panel is unreadable or waiting | The frame while waiting is drawn as dots. With an unreadable HUD (a check without the game), nothing is done |

##### The declarative API (from 2026-10-21)

The API above (`refresh` / `presses` / `trim`) places a MOD's buttons as objects in the game's list (`app.buttons`) and remembers marks outside the save.
It records right before saving and re-attaches after the load, so it came loose from the timing of saving and screen drift, and the same kind of bug kept appearing (the classification of 35 cases after the integration API was made is VERIFICATION.md §3.109).
The declarative API does not carry a MOD's buttons over into the save.
It rebuilds from the MOD's state at every rebuild, and a press calls the processing held by the button.

```python
key = choices.provide(ctx, screen, offer=fn, claim=fn2, screens={"name": fn3}, labels=(...), priority=0)
#   offer(app, view)            the sequence of Choices to add to the current screen (None if none). Called at every rebuild
#   claim(app, view)            a sequence of Choices if you make this screen only your own buttons. Neither other MODs' buttons nor the game's buttons are shown.
#                               The registration with the larger priority wins (if equal, the MOD registered first)
#   screens[name](app, view, data)
#                               the sequence of Choices of a MOD-only screen opened with open_screen. Returning None closes it
#   labels                      the wording of own buttons that a previous version saved in the save (removes ones with a harmless spec and no mark. Prefix match).
#                               A sequence, or a function fn(app) that returns the wordings that may appear now (wording that moves, like a building's name)
choices.Choice(text, on_press=fn, place=choices.before("ConversationEndManager"), base=None, marks=None, replace=False)
#   on_press(app)               pressed. If it returns True, the integration API calls the game's own save. If None, it only stops the press (if there is a base, it is passed on to the game)
#   place                       choices.FIRST / LAST (default) / before(class name of spec) / after(class name of spec) /
#                               at(n) (before the n-th of the game's buttons. Declarative buttons are not counted). If absent, the end
#                               Places where another MOD replaced something with replace, in both position and kind, are counted as the original game's button
#   base                        the game's button. Shown with that spec as it is, with only the wording changed to text
#   replace                     if true, shown at the place of the base game button and the original button is not shown (it is not removed from the game's list)
#   marks                       marks used when other MODs tell buttons apart by mark key ({"mod_…": value})
choices.open_screen(app, key, "name", data)   # opens a MOD-only screen (data is a value that can be made JSON). Rebuilds and draws on the next frame.
                                              # Records the shape (signature) of the game's list underneath, and closes if the game changes the shape
choices.close_screen(app, key)                # closes. Returns to the game's list underneath
choices.opened(app)                           # the screen currently open {"owner", "name", "data"}
choices.game_buttons(app)                     # the game's current list (with declarative buttons removed, returned to the list under claim / the MOD-only screen)
choices.repaint(app)                          # rebuilds and draws on the next frame
#   view.buttons / view.partner / view.end_entry / view.find(class name of spec) / view.from_save / view.refreshing
#   view.listing                the kind of the current list ("The kind of the current list" below)
```

| What the integration API takes on | Contents |
|---|---|
| Remove, then build | At every rebuild, removes the buttons built before (mark key `mod_choices`), returns to the game's list, calls `refresh` / `trim` of the API above, and then builds. Looks in the order: MOD-only screen -> `claim` -> `offer` |
| Remove only during saving | Only during the game's `save_game`, swaps `buttons` / `buttons_backup` / `buttons_backup_for_shopping` for lists with the declarative buttons removed, then puts them back. With `claim` and a MOD-only screen, the game's list underneath remains in the save |
| Replacement | The `replace` copy is placed at the place of the original game button, and is returned to the original button during saving and at the start of a rebuild |
| Press | Calls the `on_press` of the `Choice` that the pressed button holds. The `intercept` of the API above is called first (for any button) |
| MOD-only screen | Holds "which screen of which MOD it is now", `data`, and the shape of the game's list underneath when it was opened (`signature`. The sequence of class names of the specs of the game's own buttons) in the world x protagonist saved data (`state\choices\`). Even after a load, that screen's function builds the buttons. It closes if the game changes the shape of the list |
| Not called until the characters are in place | In the middle of a load (`ready` is false), the MOD's function is not called. The rebuild after they are in place is done by the same watch as the API above |
| Wait for the roster to return | If at the first rebuild after a load the characters are in place but the roster (companions) is still empty, the same watch waits a little for the roster and rebuilds once (it is not set up again by the watch's own rebuild) |
| Rebuild at the end of re-application | The loader calls `choices.settle` when it finishes re-applying. If there is a declarative registration, and it is a screen being played (the HUD is attached) and not waiting, it rebuilds and draws once on the next frame |

| Rule | Reason |
|---|---|
| Dispatch presses by the processing the button holds, not by marks | The form that re-attaches marks can restore them only when the order of the screen's wordings is all the same as when saved. Information that was carried on the button, like the companion id in `302_`, was also lost |
| Remove only during saving | If a MOD's button remains in the save, in a launch without the MOD the harmless spec (`JustSetButtonToNormalPhase`) returns you to the original screen even in the middle of a conversation (in the assassin's conversation of `339_`, the conversation was left half-finished. Real game). How to remove is the same as `modfacility` / `modnpc` (GAME.md §2.16) |
| `claim` does not rewrite the game's button, and shows a copy of `base` | In a form that rewrites the wording of the game's `Finish Conversation` (`会話を終了する`), that wording remains in the save. With a copy, in a launch without the MOD it works as the original button |
| A MOD-only screen leaves the game's list underneath | In a form that holds the place to return to in memory, if you save and reload on that screen there is nowhere to return (VERIFICATION.md §3.85). If the screen's function returns None, it closes (do not keep showing a screen whose premise has collapsed) |
| Rebuilding and saving take the same lock (give up after 2 seconds and go on) | Rebuilds also come from workers. Do not save a list in the middle of being removed and built. If the wait runs out, go on without stopping the game |
| For a button with no owner, stop the press and rebuild | If the button of a MOD that was turned OFF or is in the middle of re-injection is passed to the game, the harmless spec returns you to the original screen |
| Remnants of the previous version are removed before re-attaching marks | If re-attached, the previous version's marked buttons would line up twice with the declarative buttons. After removal the order of the screen's wordings changes, so re-attaching marks on that screen is skipped (just that once) |
| If the game changes the shape of the list underneath, close the MOD-only screen | If you press a quest in the list and proceed to the game's quest-accept screen, the premise of the MOD-only screen is gone (the underground quest list of `336_`). The shape is compared only by the class names of specs, and buttons with a MOD's mark and buttons with a harmless spec are not counted (marks disappear on load, and MOD buttons also use the harmless spec). It is the same shape even if arguments like the number of years change (the jailbreak list of `336_` opens on top of the screen for each year) |
| `replace` does not remove from the game's list | If removed, the original button would not remain in the save, and could not be pressed in a launch without the MOD. The `Surrender quietly` (`大人しく捕まる`) of `336_`'s guards and the frame of the office's board were marking the original button in the previous version, and that mark disappeared on load |
| `marks` is used neither for dispatching presses nor for carrying marks over | Marks only for MODs of the API above to tell them apart (`404_` removes `348_`'s `Part ways here` (`ここで別れる`) with `mod_party_action` during party conversation) |
| `offer` / `claim` are built before `orig` | A button that the `after` of the API above adds after `orig` (`402_`) is not removed even by `claim`. Solved by migrating |
| Processing that fixes the game's list itself stays in `refresh` | Rewriting the number of years of a sentence (`336_`. Puts the fixed sentence button into the save), thinning out the board (`301_` / `336_`), and the game's choices hidden by a building (`hide` of `modfacility`) are processing that fixes the game's data, not MOD buttons |
| For buttons built by looking at the roster, wait for the roster too after a load | In the rebuild right after reading, even with the characters in place the roster was still empty, so `404_`'s own `Talk` (`会話する`) (shown when there are 2 or more companions) was not built and did not appear until the next rebuild (real game). In the form that re-attaches marks, marks returned to remnants of the save and appeared |
| Rebuild once at the end of re-application | In the middle of re-application (boot #2, about 6 seconds after launch), calls for MODs that have not re-registered yet are not made, since their registration belongs to a spent generation. A rebuild that came in the meantime (including the rebuild of the watch after a load) had no button for that MOD and it did not appear until the next rebuild (real game. `404_`). It does not rebuild on the title screen or while waiting. After v1.23.0, rebuilds in the middle also build with the previous generation's registration (§3.6.1), but this is kept in order to rebuild with the new generation's registration |
| The declarative API also builds while the story text is flowing | It only builds inside the game's own rebuild, and does not cut in and redraw (it does not fall under "interruption" in GAME.md §2.6). The `330_` / `331_` / `modfacility` of the API above waited before redrawing for the flow of the story text to end, and if the wait leaked, the office's buttons stayed missing (VERIFICATION.md §3.62) |

What has been migrated is the following (stages 1 to 3. 2026-10-21). The bundled MODs that use `presses=` / `trim=` and the ones that hook choice rebuilding and presses themselves are, apart from observation-only probes (2xx), none (`check_choice_ways` of `check_mods.py`. §2.3).

| Which | What |
|---|---|
| `301_` | The two quests added to conversation (the narrowing of the board stays in `refresh`) |
| `348_` (formerly `302_`) | `Part ways here` (`ここで別れる`) and the confirmation screen |
| `339_` | `Accept the challenge` (`受けて立つ`) in the assassin's conversation (`claim`) |
| `modfacility` | Choices inside a building, exits, and roads to buildings. Dropped its own rebuild and press wrappers (§5.8) |
| `330_` / `331_` | The buttons of the office window (`offer`), and the screens beyond (`screens`. 330's window, 331's investment window and grade screen) |
| `336_` | 7 features. Guard bribery (`Surrender quietly` after being rebuffed is `replace`), the stolen goods buyer, underground jobs (the board's frame is `replace`, the list is `screens`), jailbreak (the list is `screens`), cellmates, escape from the execution ground, and trial intervention (acquittal is `claim`) |
| `307_` | `Take the dangerous road` (`危険な道を行く`) on the confirmation screen (`offer`. Dropped the wrapper at the end of building the confirmation screen) |
| `309_` (merged into `336_`) | The office's `Pay the fine and clear the lawfulness` (`罰金を納めて手配を解く`) (`offer`) and the confirmation screen (`screens`). After merging, it rides on `336_`'s declarative entry |
| `314_` | The on-foot and carriage wording on the movement confirmation screen (a `replace` copy of the game's button. The original wording remains in the save. Refusing when the fare is short is `intercept`) |
| `319_` | `Defense` (`防御`) in the combat skill list (`offer`) |
| `320_` | `Recruit adventurers` (`冒険者を募集する`) in the guild's adventurer list (`offer`) |
| `325_` | `Look for a new path` (`新たな道を探す`) and a copy of the open road that the game failed to line up (`offer`), and the screen of candidates and means (`screens`) |
| `402_` | `<Item hand-over>` (`＜アイテムの受け渡し＞`) in conversation (`offer` + `marks`) |
| `404_` | Party conversation (`claim`. A copy of the game's button and a copy of `End the discussion` (`話し合いを終了する`)), the buttons of the partner list and the root menu (`offer`), and its own list (`screens`). Dropped the post-processing that called the original rebuild with `unwrap` |
| `902_` (in development) | The accusation screen (`claim`), and the buttons for rumors, accusation, and progress (`offer`) |
| `106_` / `333_` | Stopped hooking the rebuild themselves and moved to `after` of the integration API (no buttons are added) |
| `326_` / `327_` | Removed from the game's spec buttons the marks that nothing reads (they remain in the save as the game's buttons) |

The migration was finished on 2026-10-06. MODs that handle choice buttons (`135_` `301_` `302_` `307_` `309_` `314_` `315_` `316_` `319_` `320_` `323_` `325_` `326_` `327_` `330_` `331_` `332_` `334_` `336_` `402_` `404_`) all do not hook rebuilds or presses themselves.
The ones that still hook themselves are only observation-only probes (2xx), `106_`, which uses rebuilding as one signal of having returned to the original scene, and MODs that are in development and turned OFF on your machine.
Carrying marks over also works for the marks of MODs that have not migrated.
`ui.refresh_choices_after_load` (an API that waits for the roster to be restored using a wrapper on `load_game_new`) is not used by the bundled MODs (the rebuild after a load is taken on by the integration API).
It is a public interface, so it is kept for backward compatibility. Removing it is a breaking change, so if it is done it would be v2.0.0 (listed in "What will be removed in the next API (v2.0.0)" in §3.9).
A MOD newly written uses the integration API. Even if the old API and the integration API run in the same load, the rebuild just happens twice.
Each time the old API is called, it outputs a WARN to `modloader.log` and tells the name of the MOD that called it and the destination of migration (`choices.provide`).

In the migration, the wrapper's contents were merely split into a before part and an after part and made into functions, and the processing was not changed.
Presses that look at the game's own buttons by spec and refuse them (the carriage of `314_`, the room of `315_`, and the training fee of `332_`) are `intercept`,
and presses that remove a scene's mark beforehand for any button (the board of `301_` and the skill list of `319_`) were split into `intercept` and `presses`.

##### The kind of the current list (`view.listing` / `choices.listing()`)

The partner list of `Talk` (`会話する`) and the guild's adventurer list have the same shape (`ConversationStartManager` x number of people + `Cancel` (`やめる`)), and cannot be told apart by spec alone.
`320_` / `326_` / `404_` each hooked the game's function that shows the list and held a flag.
The screen judgment is placed in the loader, so the kind of list is held by the integration API.

```python
view.listing          # inside offer / claim / screens
choices.listing()     # outside the integration API (the old entry of refresh, press handling)
#   "talk"         (choices.LISTING_TALK)        the partner list of `Talk`
#   "adventurer"   (choices.LISTING_ADVENTURER)  the guild's adventurer list
#   None                                         neither
```

| Rule | Reason |
|---|---|
| The mark is raised before the `orig` of the game's functions that show the list (`DisplayTalkChoice.execute` / `DisplayAdventurerTalkChoice.execute`. `choices.LISTING_TARGETS`) | The rebuild of the list runs inside `orig` |
| If even one spec that appears in neither list (`choices.LISTING_OTHER_SPECS`) is seen in the game's list of the rebuild, the mark is lowered | It has moved to a different screen |
| The mark is lowered before the MOD's `refresh` | To show the same answer to a MOD that reads `listing()` inside `refresh` and to `view.listing` of `offer` |
| The wrapper is set up by `boot()` after all MODs are applied (`choices.install_listing`). A MOD that reads `view.listing` may also call it inside `apply()`, and in the same generation only once | It only raises a mark and has no before or after processing, so the answer is the same at whichever layer it is set up |

A MOD that hooks these two functions itself is shown in a note by `tools/check_mods.py` (§3.3.21).
The MODs that read it are 320 / 326 / 404.

#### 3.3.15 Adding an entry point for MOD features at the bottom left of the screen is also done through an integration API (`hudicons`)

The game lines up four icons, inventory, settings, character info, and crafting, at the bottom edge of the ability scores panel (`InstanTaleHUD.icon_button_layout`. GAME.md §2.34).
The entry points for MOD features are gathered into one button for MODs, placed to the right of them.
When pressed, a list opens above the button, and pressing a row (a MOD's image and name) calls that MOD's processing.
A list is shown even with just one registration.

Where to place a screen or button is decided by what it shows (decided on 2026-11-02).
The entry point that opens a screen of information newly owned by a MOD is only a row of this list.
If buttons that open your own screen were placed inside the game's screens, entry points would be scattered per MOD.

| What it shows | Where to place it | Examples |
|---|---|---|
| A screen of information newly owned by a MOD (a situation you look at any time) | A row of this list | `338_`'s events in each place, `339_`'s factions and situation, the loader's houses and facilities, `317_`'s reputation |
| Something that redraws or extends the game's existing display | Next to that display | `113_` widening the story text panel, `116_`'s party panel, `122_`'s re-reading of story text that has scrolled away |
| An operation on what is currently shown | Next to that display | `121_`'s re-draw of epithets, `335_`'s redrawing of portraits |
| A screen tied to a scene | The choices of that scene (`choices`. §3.3.14) | `314_`'s destinations, `334_`'s colosseum, `336_`'s fence |

```python
hudicons.add(ctx, key, on_press, strokes=None, images=None, order=0, write=None, label=None)
#   on_press(app)   when a row of the list is pressed
#   images          the image paths of (normal, on hover, when pressed). The first is shown small at the head of the row
#   label           the name of the row. key if absent. A function that returns a string with no arguments can also be passed (below)
#   order           the order of rows (smaller is higher). If equal, key order
#   strokes         a remnant of the v1.15.1 form. Not shown in the row
hudicons.notify(key, on=True, playthrough=None)   # the "there is something to look at" mark. Disappears when the row is pressed. May be called from a background thread
hudicons.withdraw(key)
hudicons.settle()                # called by the loader at the end of injection (removes registrations of spent generations)
hudicons.remove_all()            # called when removing the loader
hudicons.menu_entries()          # registrations lined up in the list (live ones only, in order)
hudicons.positions(left, count, layout_width, icon_width)   # the x ratios to line up (also exposed for checks)
hudicons.label_text(entry)       # the name of the row (if label is a function, it is called and looked up again)
```

If a string is passed to `label`, it is fixed to the string at the time of registration (the translation for the language at the time of `apply()`).
If the name to be translated is passed as a function (`label=lambda: t(TITLE)`), it is called each time the list is opened and looked up again in the current language (§5.17).
When the function raises or returns something other than a string, the last string obtained (an empty string if none) is shown.

The three `images` are drawn in the same tone as the game's icons.
The game's images are 32x32 colored pixel art, with muted colors, dark borders, and surface unevenness, and come as a set of three: normal, on hover (a 1-dot white border), and when pressed (a white silhouette) (`Assets\images\icons\interface\`).
Black-and-white line-only images stand out next to colored images.
An example of a drawing tool is `tools\make_town_incidents_icon.py`.

If one icon were lined up per MOD, the row would get crowded as MODs increase, and at 1280x720 the 40px boxes would overlap at the 6th (the spacing at the left edge is 36px).
So the form was made so that the row does not change regardless of the number of MODs (2026-10-13).

| How it is lined up | Contents |
|---|---|
| What is placed | One button for MODs if there is even one registration. If none, it is removed and the game's four are returned to the original `pos_hint`. If buttons that a previous generation placed per MOD remain, they are removed |
| When all registered MODs are turned OFF | In that generation nobody calls `add`, so the wrapper that rearranges is not set up either. The loader calls `settle()` at the end of injection, removes registrations of spent ctx, and rearranges (if there are none, removes the button and returns the four). If not called, a button that opens nothing when pressed and four icons shifted to the right would remain |
| When the loader is unloaded | `unload` calls `remove_all()`. It empties registrations and marks, removes the button and returns the four, and removes the handlers bound to the window's mouse position and the row width |
| Margin | The same margin as the left margin of the row (the x ratio of the game's leftmost icon) is also taken on the right |
| Order | In between, the game's four and the button for MODs are placed in that order so that the gaps between the visible parts of the images are equal. The visible part is, in the file of the normal image (`normal_image`), the columns that have dots bright enough not to melt into the dark background (counted once per image and remembered. It is not counted with the hover image, so the order does not wobble with the mouse position). If unreadable, the boxes of the buttons are equally spaced. The size matches the game's icons |
| Window size | The size is fixed in px and the position is a ratio, so the ratio is recomputed every time the row width changes (bound to the row's `width`). Only one binding, and if a previous generation's module handler remains, it is removed and bound again (the same for redrawing the dots. If left, it keeps working with the previous generation's processing even after re-injection) |
| Redraw | After the HUD's `update_button_texts` / `update_status_texts`, it rearranges only when the materials of the arrangement (the rows to show, the row width, the cast of buttons and the current `pos_hint`, the icon size, whether to show the notification dot) have changed from before (one set of wrappers per generation). `update_button_texts` comes about every 0.3 seconds, so rearranging every time would just trace the same shape. `visible(app)` decides showing and hiding, so it is asked just once each time |
| Button type and images | The same `HoverableButton(normal, on hover, when pressed)` as the game. The images are the loader's `assets\hud_mods*.png` (drawn by `tools\draw_hud_icons.py`) |
| On hover | The game's HUD notifies hover entering and leaving only for its own four (GAME.md §2.34). It binds only one to the window's mouse position, and calls the MOD button's `on_hover` only when it changes. As with the game, it does not stop in scenes (a window is open, in the middle of processing) |

| List | Contents |
|---|---|
| How it is shown | Stretches a transparent `ModalView` over the whole window, and shows a frame directly above the button on top of it. If it would stick out of the window, it is moved inward. It is closed by pressing outside the frame, pressing the button again, or ESC (neither presses nor ESC are passed to the game's screen underneath) |
| ESC | `ModalView` is `auto_dismiss=False` (to receive presses outside the frame itself), and Kivy 2.3.0's `_handle_keyboard` does not look at ESC then. After the list is opened, it binds to the window's `on_keyboard` (a handler bound later is called first), closes on ESC and returns true. Removed when closed |
| Row | The image (the first of `images`), the name, and the notification dot. The row brightens when hovered. When pressed, the list is closed, the mark is removed, and then `on_press(app)` |
| Appearance | The same black background and white frame as the window of `338_`. The text is the game's body text (the font and size of the HUD's `status_label`) |
| Notification dot | If there is even one registration with a mark, a red square dot at the upper right of the MOD button. The same dot in the row too. The dot is drawn on the main thread (`Clock.schedule_once`). Redrawn when the button moves (bound to `pos` / `size`). The position is computed from `x + width` / `y + height` (within the notification of `pos`, `right` / `top` still returned the values before the move, and after loading the dot remained outside the frame. VERIFICATION.md §3.99) |
| Playthrough of marks | A mark passed a `playthrough` (`state.playthrough_key`) shows its dot only while that playthrough is being played. A mark not passed one is shown in every playthrough. Pressing a row removes the marks of the current playthrough and the marks regardless of playthrough. Even if another save is read while background processing waits for the LLM, the notification is attached to the playthrough that accumulated it (if no playthrough is passed, world A's notification appears in world B) |
| Sound | When the list is opened, the same sound as when opening a window with the game's icons. The sound after pressing a row is decided by the MOD |

The storage is an attribute of `sys` (`_instantale_hud_icons`), and it survives across re-injections. The same `key` is replaced (marks remain even when replaced).
Marks are `{key: {playthrough key or "*"}}`. The previous version's form (the set of keys that have marks) is moved to marks regardless of playthrough when read.
The checks are `tools\tests\test_hudicons.py` (list, notifications, per-playthrough marks, placement, cleanup, frame) and `test_town_incidents.py` (the ratios to line up).

#### 3.3.16 Attaching judgments to the conversation summary is also handled through an integration API (`talk_summary`)

When the game closes a conversation, it has the full text of the conversation summarized (`llm_manager:conversation_resolver` -> `send_request("conversation_resolver", message, Result{summary})` on the same thread. GAME.md §2.25).
That request already carries the other party's character profile, their current feelings toward the player, and the full text of the conversation, so a MOD that wants to judge something from the contents of the conversation can add items without calling the LLM separately.
The game does not fully close the conversation until the summary is done (GAME.md §2.5), so calling separately extends that wait by that much (measured in version 1 of `337_`).
If two MODs ride on it, each hooks `send_request` and rewrites the request's type and body on top of each other, and the resend for when the extended form fails also runs as many times as there are MODs.
The wrapper is gathered into one pair in `instantale_modloader/talk_summary.py`.

```python
talk_summary.install(ctx, write)                          # the wrapper. One pair per generation, no matter how many MODs call it
talk_summary.ride(owner, ctx, begin, settle, fields)      # inside apply()
#   begin(talk) -> the rule text to append / None (does not ride on this conversation)
#   settle(talk, answer)   after the summary has returned. answer is a dict of only that MOD's items / None (no answer)
#   fields      {"item name": type} (int / str)
```

`talk` is one dict per summary, and the same one is passed to all MODs that ride on it.
The keys are `app` / `character` / `messages` (the arguments of the summary function), `npc_id` / `name` / `player`, `status`, `detail`, and `lang`.
`lang` is the language of the module of the wrapped summary function (decided the same way as `llm.Request.lang`: `ja` for the Japanese one, `en` for the English display's `scripts.llm.english`), and the MODs that ride on it choose the language of the rule text with it.
`status` is `"answered"`, or the reason there was no answer (`"not_sent"` / `"no_structure"` / `"no_system"` / `"cannot_extend"` / `"retried"` / `"unreadable"`).
A part used to tell conversations apart (`player_engaged`: whether the player said anything, or took any action other than opening and closing) is also placed in the integration API.

`player_engaged` tells the opening and closing lines apart in two ways.
One is the Japanese notation (a line for which `action_of` returns one of `TRIVIAL_ACTIONS`. Full-width marks are also accepted).
The other is the game's translation (`i18n.game_forms`. §5.17) of `TRIVIAL_LINES` (`<行動: 話しかける>` (`<Action: Talk>`) / `<行動: 会話を終了する>` (`<Action: Finish Conversation>`) / `<行動: 取引を終了する>` (`<Action: End Trade>`)), compared with whitespace removed.
The game passes the notation through the translation table before writing it to the conversation log, so in an English world they become `<Action: Talk>` / `<Action: End Conversation>` / `<Action: End Trade>`.
The translation of the button text (`Finish Conversation`) and the translation inside the notation (`End Conversation`) differ, so the notation is looked up with the notation's source text.
The values of `action_of` and `TRIVIAL_ACTIONS` are as before (`action_of("<Action: Talk>")` is None).

| Rule | Reason |
|---|---|
| The rule text is appended to the first system message, in the order they ride on | Some chat templates can place system only at the beginning |
| The request's type is one child type of "the original type + all the riding MODs' items". It is reused if the cast is the same | The added items appear in both the schema text and the grammar (they are built from the type inside `send_request`) |
| If the extended form fails, resend once with the original request | Not losing the summary comes first. The resend is once regardless of the number of riding MODs |
| It returns to the game in the original type's form (the added items are removed) | So that judgments do not get mixed into the summary record, conversation memory, or the save |
| A MOD whose item name overlaps with a MOD that rode earlier does not ride that time (left in `errors`) | The owner of the answer would not be decided |
| `settle` is called after the `orig` of `conversation_resolver` | The game rebuilds the feelings text afterward within the same `resolve_conversation`. A value that affects the feelings text, like affinity, is reflected at the end of that conversation if written here (`337_`) |
| One registration per owner. A registered ctx that is spent is not counted. If `begin` / `settle` raises an exception, only that MOD is removed | The same as `talk_affinity` (§3.3.8) |

The storage is an attribute of `sys` (`_instantale_talk_summary`), and it survives across re-injections.
The check is `tools\tests\test_talk_summary.py` (the English notation is `tools\tests\test_i18n_game_match.py`).

#### 3.3.17 MOD windows use parts built the same way as the game's screens (`panels`)

Parts that draw, in the same construction as the game's screens, windows for situations opened from the list at the bottom left of the screen (§3.3.15) and the like.
`338_`'s events in each place, `339_`'s factions and situation, and the loader's houses and facilities (§3.3.19) use the same parts, so fixing one aligns the others.

```python
view = panels.open_window(app, "Factions and situation", build, subtitle="Current location  …", on_dismiss=…, log_exc=…)
#   build(kit) returns the body widget. The heading, the close button, the background and frame, and the opening sound are held by the integration API
kit.label(text, size, color, wrap=True, use_markup=False)   # size is TITLE / NAME / BODY / META / TICK
kit.card()                                   # a card surrounded by a frame (stacked vertically)
kit.head(name, sub=caption, badge=(text, color), caption="Attitude toward the protagonist")   # the top row of a card
                                             # with wrap_sub=True, a long caption wraps before the tag on the right, and the top row grows (v1.24.0)
kit.gauge(list_of_stage_names, current_position, color, lit=whether_to_draw_stages_faintly)          # a scale
kit.barred(text, color)                      # a vertical bar on the left (quoted rumors, lines of caution)
kit.dated(date, contents)                    # a date of fixed width on the left
kit.section(heading, list_of_rows, when_empty)        # a frame with a heading. The contents scroll
kit.labeled(heading, contents, color)                  # one line of a light heading and contents
kit.meter(ratio, color, left=left_caption, right=right_caption)   # a bar for an amount with no stages (deadline, accumulation)
kit.flowing(list_of_cards)                         # fills the left column from the top, and moves cards that do not fit to the right column. If it does not fit on the right, only the right scrolls
kit.column() / kit.stack() / kit.scroller(contents) / kit.framed(widget)
panels.border(widget)                # only a 2px frame (the frame of the list at the bottom left is also this)
panels.markup([(text, color or key)], key->color)         # markup with a color for each word
panels.hover_tip(kit, widget, function_that_returns_text)   # while the mouse is over it, shows the markup text in the explanation window
panels.hide_tip()                                # hides the explanation window (when closing the window or redrawing)
panels.kinsoku(wrapping_label)                   # wraps without putting punctuation or closing brackets at the start of a line (Kivy wraps text without spaces at any character; not for markup labels)
panels.settle(view or rebuilt_container)         # lays out from the outside in without waiting for the next frame, so that text is not drawn at a provisional width (the default 100px). A window built with kit does not need to call it (kit schedules one pass before the frame is drawn). A window that makes its text without kit calls it after view.open() and after rebuilding the contents while it is open
panels.settle_soon(widget)                       # the scheduled pass above. kit's label / framed / column / stack / scroller call it. Lays out only from the container common to the parents of the widgets made. Only widgets inside a mod window (ModalView); widgets added to the HUD are left alone
mover = panels.DragDrop(kit, ghost=function_that_returns_picture, on_press=fn, on_drop=fn, home=("grid",), lit=color)
                                                 # if you also need the cell where it was released, use on_drop_at=fn instead of on_drop
mover.item(item_dict, original_place, size=…, pos=…)    # a container for an item that can be pressed and carried (FloatLayout. The caller puts the picture on it)
mover.zone(name, widget, color=Color_of_frame, lit=color, cells=(number_of_columns, number_of_rows, px_per_cell))
                                                 # a place to put things. Registered again at every redraw. cells is only for grid-cell places
mover.clear() / mover.close() / mover.moving         # before redrawing / when closing / whether something is being carried
```

| Rule | Contents |
|---|---|
| Background and frame | A black ground separated by a 2px gray-white (199,199,199) frame (the value measured from the frame of the game's screens). The frame is drawn on four sides with filled rectangles (`panels.border`. Kivy's `Line` has a mismatch between the specified thickness and the screen's px, and 1.2 became 1px and 1.5 became 3px). The background is opaque (at 0.96 the white text underneath showed through 4% and could be read). The frame of the list at the bottom left is also drawn with the same part |
| Text | The game's body text (the font and size of the HUD's `status_label`). Four sizes (heading 1.5, name 1.25, body 1.0, caption 0.85) and the text of the scale 0.75 |
| Color | Body is white, captions are gray. The colors of stages are decided and passed by the MOD (the integration API does not hold them) |
| Icons | Not added. Distinguished by text size, color, scale, and frame (decided on 2026-10-13) |
| Kivy | Read only inside functions. The part that builds the contents (the MOD's `view` and so on) does not touch Kivy and is tested |
| Explanation window | The `hover_tip` window has a black ground and a frame, and appears at the lower right of the mouse (if it would stick out, it goes to the left or above. `tip_pos`). The width is up to 32% of the screen, and short text is tightened. It is drawn above the open window (ModalView). The text is built only once when the mouse is over it. The registration disappears when the widget is gone, and it is not shown while not attached to the screen. There is only one watcher on `Window`, and when re-injected, the previous generation's watcher is removed and tied again |
| Heading part | The `subtitle` of `open_window` is a string or a sequence of `[(text, color or None)]`. Parts without a color are in faint text (in the houses and facilities window, only the town name and the total sales are made dark). If `subtitle_inline=True` is passed, `subtitle` is shown on the same line to the right of the heading instead of on the line below the heading (the body widens vertically by the amount of the missing line. The default is the line below) |
| Carry and place | `DragDrop` is a part that grabs an item and carries it to a place (used by the workbench of `352_` and the forge of `351_`). What it reads from the item dict is only `accepts` (the names of the places where it can be placed), and if empty it can be pressed but not carried. At the moment of pressing, `on_press(item, original place)`; if released without moving, nothing happens. When the sum of vertical and horizontal movement exceeds 6upx, carrying begins, the picture of `ghost(item)` is shown under the finger at opacity 0.8, and the frames of places where it can be placed are lit with `lit` (the default is gold). When released, how to place is decided by `drop_choice` and `on_drop(item, original place, place or None)` is called: on a place where it can be placed, that name; if carried from a place to outside any place, None (remove); on a place where it cannot be placed, and when carried from `home` (the original place such as the inventory grid) and released outside, it is not called. The screen may be redrawn at the moment of pressing (Kivy holds the destination of a grabbed touch as a weak reference, so the part holds the pressed item until release). The position is `touch_pos` (the grabbed touch has been converted to the parent's coordinates, so it is derived from the window's ratio), and hit testing is `hit` (looked at in the parent's coordinates). For a place registered with grid cells (`zone(..., cells=…)`), the cell at the released position is also given: if `on_drop_at(item, original place, place or None, cell or None)` is passed, it is called instead of `on_drop`. The cell is (column, row from the top), matched to the nearest cell in the placement where the middle of the item comes to the released position, and shifted so as not to stick out of the place (`drop_cell`. The item's size is `w`, `h` of the item dict, or 1 if absent). For a place not registered with cells, and when removed, the cell is also None (the workbench of `352_` uses it for the position inside a place) |
| Flowing | The split point of `kit.flowing` is decided after the heights of the cards are settled, and decided again every time the window size changes. The two columns have the same width, so the height does not change whichever column a card is placed in, and the split point does not go back and forth. The calculation of the split point is `panels.flow_split` (tested without Kivy) |

##### A screen opened and closed with each press (`panels.Toggle`)

A handle that holds just one screen opened from a row of the list at the bottom left (§3.3.15) and closes it when pressed again.
Use it in place of the form where each MOD wrote `close_view` / `toggle_view` itself.

```python
view = panels.Toggle(store, log_exc=lambda text: ctx.log_exc("town factions: " + text))

def opener(app, on_dismiss):
    return panels.open_window(app, "Factions and situation", build, on_dismiss=on_dismiss)

hudicons.add(ctx, ICON_KEY, view.on_press(opener), ...)   # on_press(opener) returns fn(app)
view.close()                                             # closes it if open, such as at load time
```

| Argument / method | |
|---|---|
| `Toggle(store, key="view", log_exc=None)` | Holds the open screen (None if none) in `store[key]`. So that it points to the same screen across re-applications, pass a container placed in `sys` (`state.process_store`. §5.4) as `store` |
| `opener(app, on_dismiss)` | Written by the MOD. Opens the screen and returns it. If it has `on_dismiss` called when the screen closes (pass it on as is to `open_window(on_dismiss=)`), `store[key]` becomes empty |
| `toggle(app, opener)` | If open, closes it and returns None. If not open, opens it and returns the opened screen. If `app` is None, it does not open |
| `open(app, opener)` | Closes any remaining screen, then opens, and returns the opened screen (reopen). None if it could not be opened |
| `close()` | Closes the open screen. True if there was a screen to close |
| `current()` | The open screen. None if none |
| `on_press(opener)` | The `fn(app)` to pass as `on_press` of `hudicons.add`. Each press calls `toggle(app, opener)` |

`on_dismiss` empties `store[key]` only when the screen that closed is the screen currently held (even if a notice about the previous screen arrives late after a reopen, it does not let go of the new screen).
If opening fails, `store[key]` is returned to None, and if closing fails it is also made None, and in both cases it does not raise but passes one line to `log_exc`.
The text passed is `"could not open the window"` / `"could not close the window"` and does not carry the MOD's name, so the caller prefixes it.
If `log_exc` is None, it is passed to the loader's `log_exc` with `"panels: "` attached.
It opens and closes a screen, so call it from the main thread.

#### 3.3.18 Someone other than the protagonist targeting or clearing quests is also handled through an integration API (`quest_claims`)

There are MODs that own characters who clear board quests (such as rival adventurers), and MODs that watch the fate of quests and move the world (such as town events).
If the latter reads the former's saved-data file directly, then when the shape of the saved data changes or the characters who clear quests increase, it becomes unreadable without any error.
In `instantale_modloader/quest_claims.py`, matters in either direction go through here.

```python
quest_claims.declare(owner, ctx, fn)          # the side that clears. fn(app) -> [{"quest", "area", "title", "by", "state", "day"}]
quest_claims.declare_urgent(owner, ctx, fn)   # the side that places urgent ones. fn(app) -> [{"quest", "area", "why", "kind", "note"}]. The last two may be omitted
rows = quest_claims.claims(app, state=None)   # the reading side. state is AIMING (targeting) / DONE (cleared)
row = quest_claims.claim_of(app, quest_id)    # the row for that quest (the cleared row first)
rows = quest_claims.urgent(app)               # the urgent rows
```

| Rule | Reason |
|---|---|
| The owner (`owner`) is added to a row when returned, and the quest id and land are made strings | So the reading side can write the log by "whose MOD placed it" and does not drop anything because of a difference in id types |
| If a targeting row and a cleared row overlap for one quest, `claim_of` returns the cleared row first | The fact of having cleared is stronger. A targeting row may be old |
| Text to show on a screen goes in `kind` (what the urgency is about) and `note` (what happens if it is left alone), already translated into the screen's language by the placing side | `why` is only the name and stage of the event, and showing it alone does not tell why the quest is urgent. `931_quest_board` puts no tag on a row without `kind` |
| The placing function does not wait for the saved-data lock. Only when it could be taken without waiting (`lock.acquire(blocking=False)`. It can be taken if the same thread holds it) does it read the saved data and keep a copy. If it could not be taken, it answers with the previous copy | The reading side comes to ask while holding its own saved-data lock (such as while a rival is deciding its target). If the placing side waited for the lock, two MODs on different threads would take each other's locks in opposite order and freeze. If the saved data is read without taking the lock, iterating over a dict that is being written can crash |
| The reading side copies the name of the one who cleared into its own saved data | Even if the character who clears is replaced later (rival re-selection), the way a finished event is described does not change |
| One registration per owner. A registered ctx that is spent is not counted. If `fn` raises an exception, it is regarded as having placed nothing (left in `errors`) | The same as `talk_affinity` (§3.3.8) and `board` (§3.3.12) |

#### 3.3.19 Lining up houses and facilities in one window is also handled through an integration API (`holdings`)

The houses of `330_real_estate` and the invested facilities of `331_facility_investment` are both scattered per town, and their deadlines and stored sales move with days.
We want to line the two up in one window, but if one of the MODs owned the window, the other's cards could not be shown when that MOD is turned OFF.
The window is owned by the loader (`instantale_modloader/holdings.py`), and the two only hand over the contents of cards (decided on 2026-10-14).

```python
holdings.provide(ctx, holdings.HOUSES, build, write=write)       # 330. build(app) -> the shape of a side or None
holdings.provide(ctx, holdings.FACILITIES, build, write=write)   # 331
holdings.notify(playthrough=key)     # a red dot on the `Houses and Facilities` (`家と施設`) row (a notice of a house's deadline, facility sales reaching the storage cap)
holdings.collect(app)                # {side: the shape of the side or None} (used when opening the window and in checks)
holdings.subtitle(model, town_name)    # the sequence of pieces of the top column
holdings.remove_all()                # called when removing the loader
```

The shape of a side is `{"cards": [card], "count": number of buildings, "income": receivable sales or None, "here": [your own buildings in the current town]}`.
A card is `{"name", "where", "badge": (text, color stage), "caption", "meter": {"ratio", "tone", "left", "right"}, "meter_after": number of rows to place before the scale, "rows": [(heading, contents)], "notes", "cautions": [(text, color stage)], "frame", "title_tone"}`.
The color stages are `good`, `fair`, `warn`, `bad`, `plain`. The order of the cards (houses in order of nearest deadline, facilities in order of nearest to the sales storage cap) is decided by the MOD.

| Rule | Contents |
|---|---|
| Entry point | One `Houses and Facilities` (`家と施設`) row in the list at the bottom left of the screen (§3.3.15) (placed after 338 and 339). Shown only when either side has been placed and a world is being played. The row's image (houses) is drawn by `tools\draw_hud_icons.py` |
| Layout | When both exist, houses on the left and facilities on the right, and both columns scroll. When only one exists, the window's width is used as 2 columns, the left column is filled from the top, cards that do not fit go to the right column, and if they do not fit in the right column either, only the right column scrolls (`panels.Kit.flowing`). The window's name is `Houses and Facilities` (`家と施設`) even with only one side |
| Top column | The current location, the names of your own buildings in that town, the number of buildings (`家 3軒・施設 3軒` (`3 houses, 3 facilities`)), and the total receivable sales |
| Currency | Text on cards may be written in the original game's way of saying it (`G`). It is passed through `ui.rewrite_coins` before drawing |
| Spent side | The side of a MOD that was not applied in that generation is identified with `ctx.superseded()` and not shown. The row is registered with the ctx of the MOD placed last, so if both are turned OFF, `hudicons.settle()` removes the row |
| Failed side | If `build` raises an exception, that side becomes a single line `記録を読めなかった。` (`Could not read the record.`), and the other is shown. `WARN holdings:` is written to that MOD's log |
| View only | From the window, neither receiving sales nor paying rent is done. The saved data is only read and not written |

The checks are `tools\tests\test_holdings.py` (sides, list, contents, top column, layout, notifications) and the items on the houses and facilities window in `test_real_estate.py` and `test_facility_investment.py`.

#### 3.3.20 Having targets absent from the world skeleton looked up from the save side for just that duration is also handled through an integration API (`save_lookup`)

In some processing during play, the game looks up the facility or character currently being played from the world skeleton (`app.world_dict`) (trading, generating character details, colosseum matches. VERIFICATION.md §3.106).
Facilities and characters added with the save editor exist only in `app.save_data_dict`, and `KeyError` occurs there.
The fix is `146_fix_save_only_entities` (setting `ENABLED`, default OFF. When OFF, it neither hooks nor declares), and the replacement of the lookup destination and the protection of saving are held by this integration API.
A MOD that changes behavior depending on "whether that scene is fixed", like `340_shop_lineup`, asks the integration API.

```python
save_lookup.install(ctx, write)               # protection of the save writer (one pair per generation)
save_lookup.cover(owner, ctx, site, targets)  # registers that it is fixing the scene site ("shopping" / "npc_detail" / "colosseum"). targets are the hook targets of that scene
with save_lookup.redirected(app, why, write): # for that duration, makes app.world_dict the save-side dict
    orig(...)
save_lookup.covered(site)                     # the owner that is fixing it / None (spent ctx, and scenes whose hooks are not applied, are not counted)
save_lookup.in_world(app, *keys)              # whether the original world's dict can be traversed by the sequence of keys. True / False / None (unreadable)
```

| Rule | Reason |
|---|---|
| Replace only when the target is not on the world side | Facilities and characters on the world side, as in the game, also write shop lineup templates, character details, and colosseum opponents to the world side (2026-10-20) |
| Hook the save writer, and if the save-side dict is passed to `world_data*` during a replacement, swap it for the original world's dict | A replacement is visible from any thread. If a save runs in the meantime, the protagonist's progress is written into the skeleton |
| The name to hook is `save_world_json:write_obfuscated_json_file` | The name of `scripts.save_codec` is overwritten by an alias of `save_world_json` at the re-application right after launch, and the wrapper came off (measured in `242_`) |
| Replacements are counted and nested, and restored when the last one exits. If the dict has been swapped at restoration, it is not restored | Even if two processes overlap, the side that exits first does not restore. When a load comes in between, the new world is not overwritten with an old dict |
| `in_world` looks at the original world's dict even during a replacement | So that a nested judgment does not look at the save side and answer "it exists" |
| `covered` looks at the registry (`ctx.patches()`) every time it is asked, and returns the owner only when `targets` and the save protection are all applied as that MOD's wrappers. The fixing side also looks at the same `covered` before replacing | A wrapper with `required=False` passes through without an error even if not applied. If only the declaration remained, `340_` would show an entry point in a scene that is not fixed and get the same `KeyError` as the game without MODs. Replacing without protection would write progress into the skeleton |

The storage is an attribute of `sys` (`_instantale_save_lookup`). The check is `tools\tests\test_save_only_entities.py`.

#### 3.3.21 For functions that many MODs want to run code around, the loader hooks only one (`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving`)

More than a dozen MODs run code after a load, after days advance, or after the protagonist arrives at a facility or town.
(In the 2026-10-22 registry: 13 MODs on `elapse_days`, 12 on `load_game_new`, 10 on `move_phase`, 9 on `World.__init__`. VERIFICATION.md §3.113.)
If every MOD hooks the same function, a change to its name or arguments in a game update has to be fixed in as many places as there are MODs.
The loader makes the single hook, and each MOD passes in only its before and after handlers. The shared module for this is `instantale_modloader/gates.py`.

The same mechanism is used by the integration APIs in §3.3.33 to §3.3.40 as well (battles, shops, stays, talks, the HUD, the ability score panel, twin windows, and items).
The call order of the before and after handlers, `call.memo`, `always`, and exception handling follow the rules table in this section. The other sections describe only the differences for each integration API.
Only `status_text` (§3.3.38) works differently: it passes a string through functions that rewrite it, in `order`. Its call order is described in that section.

```python
loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), after=fn)        # after a load or a new game starts
loads.on(owner, ctx, (loads.WORLD,), before=fn, after=fn)           # before and after the world is built (call.save_data)
loads.on(owner, ctx, (loads.TITLE,), after=fn)                      # after returning to the title
loads.on(owner, ctx, (loads.LOAD,), after=fn, catch_up=True)        # also picks up once a load that finished before the wrapper was installed (see below)
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,))               # once, at the first rebuild after a load when the characters are in place (see below)
durations.on_days(owner, ctx, before=fn, after=fn)                  # before and after days advance (call.granted / call.moved)
arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)             # after arriving at a facility
arrivals.on(owner, ctx, (arrivals.AREA,), before=fn, after=fn, always=True)   # before and after moving to another town
arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=fn)          # before and after the town move is set up (call.target_area_id / call.mode)
arrivals.on(owner, ctx, (arrivals.FACILITY,), enter=fn, leave=fn) # only during the move processing (inside the other before and after handlers)
quest_ends.on(owner, ctx, before=fn, after=fn)                      # before and after a quest ends (call.quest_id / call.quest are read before orig)
quest_ends.on_retire(owner, ctx, before=fn, after=fn)               # before and after a quest is abandoned (also read before orig)
saving.on(owner, ctx, before=fn, after=fn, always=True)             # before and after the game saves
fn(call)    # gates.Call: call.app / call.obj (self of the hooked function) / call.args / call.result / call.error / call.memo
```

| Kind | Hooked function | Where it is exposed |
|---|---|---|
| `loads.LOAD` / `NEW_GAME` / `WORLD` | `InstantaleApp.load_game_new` / `start_game` / `World.__init__` | the new integration API `loads` |
| `loads.TITLE` | `InstantaleApp.return_to_title` | The integration API `loads`. It is the other boundary between playthroughs. MODs that discard backup copies carried across playthroughs or restore hidden buttons (333 / 401 / 402 / 404 / 910) use it. `loads.KINDS` stays the original three, and all of them including `TITLE` are `loads.ALL_KINDS`. The default of `loads.off(owner)` is `ALL_KINDS` |
| days | `InstantaleApp.elapse_days` | The shared hook for advancing days (§3.3.3). The before handler runs before the number of days is decided, and the after handler runs after `orig` |
| `arrivals.FACILITY` | `MovePhaseManager.move_phase` | A wrapper that counts arrivals (§3.3.7). The arrival number has already advanced when the before and after handlers run |
| `arrivals.AREA` | `AreaMoveManager.execute` | The integration API `arrivals`. `call.target_area_id` / `call.mode` are also provided (see the `AREA_SETUP` row). Registering `AREA` also installs the setup wrapper |
| `arrivals.AREA_SETUP` | `AreaMoveManager.__init__` | The integration API `arrivals`. `execute` receives no arguments, so the destination and the means of travel can only be read from the arguments of the setup. The id of the destination area (`call.target_area_id`) and the means (`call.mode`, such as `walk`) are read before `orig`, converted to a string or None, and stored on the manager. To read them outside the before and after handlers (on the `execute` side), use `arrivals.move_of(manager)` (None if nothing is stored). `307_` / `314_` / `325_` used to hook the setup on their own to read them. `arrivals.KINDS` stays the original two, and all of them including `AREA_SETUP` are `arrivals.ALL_KINDS`. The default of `arrivals.off(owner)` is `ALL_KINDS` |
| quest end | `QuestEndManager.execute` | The integration API `quest_ends`. The quest data is cleaned up inside `orig`, so the quest that is ending (`call.quest_id` / `call.quest`) is read before `orig` and passed in |
| quest abandonment | `QuestRetireManager.execute` | `on_retire` of the integration API `quest_ends` (along with `off_retire` / `retire_owners`). As with quest end, the quest being abandoned is read before `orig` and passed in (`call.kind` is `"quest_retire"`). It is registered separately from quest end, so a MOD that watches both registers with both `on` and `on_retire`. MODs that, after an abandonment, advance the cancellation of a road, the days for the return trip, or the resolution of a rescue (307 / 325 / 336 / 344 / 350) use it |
| saving | `InstantaleApp.save_game` | The integration API `saving`. There are two forms: one restores the plain values only for the duration of the save (restore before, re-apply after), and one writes a backup copy once the save succeeds (take a lock before, then check `call.error` after, write, and release). The loader's own save gates (`choices` / `modfacility` / `modnpc`) are separate |

| Rule | Reason |
|---|---|
| There is one wrapper per generation. There is one registration per owner (the same owner replaces its registration) | `apply()` runs every time injection is redone |
| `quest_ends` (end and abandonment) and `saving`, plus the wrappers for `quest_generation` (§3.3.30), `text_filters` (§3.3.31), `shopping` (§3.3.34), `items` (§3.3.40), `arrivals.opening` (§3.3.41), `llm.on_request` (§3.3.42), and the list kinds of §3.3.14, are installed by the loader as the outermost layer after all MODs have been applied (`gates.defer_outermost`, `_install_outer_windows`). Calling `on` / `install` while MODs are being applied does not wrap | If the wrapper were installed at the position of the first MOD to register, it would sit inside the direct wrappers of MODs applied later (`125_` / `306_` / probes) and inside the loader gates that MODs install (the `modnpc` save gate on the first injection is installed when `336_` is applied). The processing that restores plain values only for the duration of a save would then run after the `modnpc` copy, and the values hidden in the copy would remain. Installed on the outside, the order is the same on every injection |
| The wrappers for `loads` / `arrivals` (before and after handlers) / `durations.on_days`, and for `battles` (§3.3.33), `stays` (§3.3.35), `talks` (§3.3.36), `hud` (§3.3.37), `status_text` (§3.3.38), and `twin_windows` (§3.3.39), are installed at the position where the first MOD registered is applied (not outermost) | MODs whose form does not fit an integration API still hook the same function themselves, and the overlap with them is kept as it was (`battles` is outside `342_`, `hud` is outside `118_`, `twin_windows` is inside `405_`, `stays` is outside `330_` / `331_`, and `talks` is inside `125_`). The reasons are in each section |
| `before` runs in newest-registration-first order and `after` in oldest-first order (registration follows the order of `apply()`) | This matches the overlap when each MOD hooked on its own. A MOD applied later sits further outside |
| The return value of `before` is passed to the `after` of the same owner as `call.memo` | Many cases pass a value from before to after, such as the previous calendar, the previous location, or the window that was open |
| `after` runs only when `orig` returned. With `always=True` it also runs on an exception (`call.error`) | For forms wrapped in `try/finally` (a flag during loading, a window during a move, a temporary value for a relationship) |
| `enter` / `leave` run immediately before and after `orig`. `enter` runs after all `before` handlers, in oldest-registration-first order. `leave` runs before any `after`, in newest-first order, whether `orig` returned or raised. `call.memo` is the return value of `enter` of the same owner. It is accepted by `arrivals.on`, `battles.on`, `stays.on`, `talks.on`, and `items.on` (the `on` of other integration APIs does not accept it) | For forms that change a game value only while `orig` runs and show the original value to the other MODs' before and after handlers. `after` runs oldest first, so if a MOD applied later restores a value in `after`, it reads the value changed by the `after` of a MOD applied earlier (the processing of `336_` that shows the lawfulness as normal only during a move into the underground office, and `317_`, which reads the lawfulness after arrival) |
| Exceptions in before and after handlers are caught and logged, and do not stop the remaining MODs or `orig` | If each MOD hooks on its own, some MODs use `safe=True` and some do not |
| Before and after handlers change neither arguments nor return values | What may be changed is decided by the integration API for each purpose (days by `claim_days`, prices by `prices`, quest generation by `quest_generation` (§3.3.30), and one line of story text by `text_filters` (§3.3.31)) |
| A registration whose ctx is no longer in use (`ctx.superseded()`) is not called | Registrations of a MOD that was turned OFF, or of a previous generation, have no effect even if they remain in `sys` |

##### Reconcile once after a load (`loads.on_settled`)

Right after a load, the characters (`world.characters`) are sometimes not yet in place.
So 326 / 338 / 911 each had their own way to set a flag after a load and reconcile once, when the choices were rebuilt and the characters were in place.
The loader now holds the flag and the watching.

```python
loads.on_settled(owner, ctx, fn, kinds=(loads.LOAD,), write=write, catch_up=False)   # inside apply()
fn(call)    # call.app / call.kind (the kind that set the flag) / call.label == "settled"
loads.off_settled(owner)
```

| Rule | Reason |
|---|---|
| When `orig` of one of `kinds` (from `LOAD` / `NEW_GAME`) returns, the flag is set. At the next rebuild of the choices, if the characters are in place (`choices.ready` and two or more characters), the flag is cleared and `fn` is called once | This adds `choices.ready` (§3.3.14), which waits while the other party is not yet among the characters when a save was made during a conversation, to the checks of 326 / 338 / 911 |
| It is called before the rebuild. Each registration is left with `choices` as a `refresh` (owner `<owner>:settled`), so the call order follows the rule of `choices` (the one left later runs first) | If `on_settled` is called after `choices.provide`, it comes before the `refresh` of that MOD (the form that reconciled at the head of its own `refresh`). If it is called before, it comes after |
| `fn` runs on the thread that called it. The MOD takes the lock | The rebuild also comes from a worker thread |
| The flag survives re-injection, and a new registration by the same owner takes it over | Even if injection is redone in the middle of a load, the call comes once after everything is in place |
| With `catch_up=True`, the flag is set at registration time if the world is already loaded | Same reason as the catch-up below |
| It is separate from the registration of `on`. The same owner may register with both | |

##### Pick up a load that finished before the wrapper was installed (`loads.on(..., catch_up=True)`)

Right after startup, the redo of injection and a load overlap, and the world is sometimes loaded before the load wrapper is installed (317 / 346 each used to catch up on their own).
When registered with `catch_up=True`, one second after the registration (`loads.CATCH_UP_DELAY`, on the main thread), `after` is called once if the world is loaded (the protagonist exists and the area table is filled) and no load has passed through the wrapper since the registration.
`call.label` at that time is `"inject"`, and `before` is not called.
`after` is required, and `kinds` must include `LOAD` or `NEW_GAME` (otherwise `ValueError`).
Reservations of registrations that were replaced or taken down are discarded.
Without Kivy (a check run outside the game), nothing happens.

##### The static check reports hooking on your own (`GATE_TARGETS` in `check_mods.py`)

It is fine for a probe (the 200s) to hook the same function (the purpose is observation, so it looks directly from the outside).
`tools/check_mods.py` emits a note when a non-probe MOD hooks a target that an integration API hooks (`check_gate_targets`. A problem under `--strict` in CI).
What it catches is the target string (the string passed to `ctx.wrap(...)`, or the target constant), and the note names the integration API to use instead.

| Integration API | Targets listed in the check |
|---|---|
| `loads` (§3.3.21) | `load_game_new` / `start_game` / `World.__init__` / `return_to_title` |
| `durations.on_days` (§3.3.21) | `elapse_days` |
| `arrivals` (§3.3.21) | `MovePhaseManager.move_phase` / `AreaMoveManager.execute` / `AreaMoveManager.__init__` |
| `saving` (§3.3.21) | `InstantaleApp.save_game` |
| `quest_ends.on_retire` (§3.3.21) | `QuestRetireManager.execute` |
| `quest_generation` (§3.3.30) | `random_quest_generator` |
| `battles` (§3.3.33) | `ACTION` (`handle_battle_situation`) |
| `shopping` (§3.3.34) | `LAY` (`set_item_from_world_data`) |
| `stays` (§3.3.35) | `VacationStartManager.__init__` / `VacationRestManager.__init__` / `VacationRestManager.execute` / `VacationEndManager.execute` |
| `talks` (§3.3.36) | `TURN` / `TURN_IN_QUEST` (the two `conversation_continued`) |
| `hud` (§3.3.37) | `BUTTONS` / `SHEET` |
| `status_text` (§3.3.38) | `update_status_texts` |
| `twin_windows` (§3.3.39) | `MOVE` / `CLOSE` / `BACKDROP` |
| `items` (§3.3.40) | the seven except `DETAIL` |
| list kinds of `choices` (§3.3.14) | `DisplayTalkChoice.execute` / `DisplayAdventurerTalkChoice.execute` |

The following targets are also hooked by integration APIs but are not listed in the check.
This is because MODs whose form does not fit the before and after handlers of the integration API (stopping `orig`, calling it again, rewriting its arguments, or having to take effect before other MODs), and merged MODs (`106_` / `316_` / `406_`), hook them on their own.

| Target (integration API) | MOD that hooks it on its own | Why it does not fit |
|---|---|---|
| `QuestEndManager.execute` (`quest_ends`) | `125_` | How the rating is kept. The before and after form is different |
| `InstantaleApp.add_text` (`text_filters`) | `306_` | Post-processing that appends the companion's remark after a line, not a rewrite |
| `BattleStartManager.__init__` / `start_battle` and the three `end_phase` (`battles`) | `106_` / `316_` (both merged) | The merged MODs hook them on their own |
| `BattlePhaseManager.resolve_battle_effect` (`battles.EFFECT`) | `342_` | Rewrites the argument `battle_action` in place before `orig` |
| `ShoppingStartManagerRemake.execute` (`shopping.ENTER`) and `VacationStartManager.execute` (`stays.START`) | `331_` (both) / `330_` (`START`) | Swallows an exception of `orig` in its own building and returns None |
| `ConversationEndManager.execute` / `finish_conversation` (`talks`) | `125_` | Sets a per-thread flag only during the processing (the other party is decided by an inner function) |
| `InstanTaleHUD.update_display_text` (`hud.TEXT`) | `118_` | Returns without calling `orig` while the text is being cut off |
| `InstantaleApp.toggle_twin_inventory_window` (`twin_windows.OPEN`) | `405_` | Holds `orig` and calls it again with the same arguments after the inspection |
| `ItemDetailBox.update_content` (`items.DETAIL`) | `109_` / `410_` | `109_`, which stretches the description box, and `410_`, which adds the effect lines, decide their overlap with the probe (`208_`) through `after` / `before` in `mod.json` |
| `conversation_starter` (`arrivals.opening`) | `902_` (in development) | Rewrites the `messages` of the questioning conversation |
| the send function `send_request` (`llm.on_request`) | `406_` (merged) / `153_` | `153_` calls `orig` again with a different request name and type |

A check that rebuilds a fake ctx and runs `apply()` again does not get the wrapper in the second ctx (there is one per generation).
Call `gates.reset_all()` before `apply()`. In production there is one ctx per boot, so a generation and a ctx mean the same thing.

The form that appends text to the other party's `profile` in the five conversation functions (301 / 311 / 317 / 321 / 326 / 403) was also moved to `notes` of `modnpc` for the same reason (§5.7).
The shared hook makes the copy only once. The order of appending, which follows the overlap from when each MOD hooked on its own (321, 317, 403, 311, 326, 301 from the outside), is declared by the `NOTES_PRIORITY` of each MOD (-6 to -1).
The existing `notes` (336 / 338 / 339 / 911, priority 0) follow after them.

#### 3.3.22 The tendency of a shop's lineup is also shared through an integration API (`shop_lineup`)

The game builds the lineup of every shop with the same prompt, which instructs it to "always make one weapon and one armor" (GAME.md §2.13.1.2).
`340_shop_lineup` decides the tendency for each type of shop (it replaces one sentence of the prompt while the game is trading),
and `312_shop_restock` rebuilds a lineup with its own request (restocking).
`instantale_modloader/shop_lineup.py` passes the sentence of the tendency to the side that makes the items.

```python
shop_lineup.provide(owner, ctx, fn, exclude=fn2)   # the side that decides the tendency. Inside apply(). fn(facility) -> one sentence of tendency / None, fn2(facility) -> item types not to stock / None
text, by = shop_lineup.lineup_of(facility)         # the side that makes items. When building the request. (None, None) if no MOD returns anything
kinds = shop_lineup.excluded_of(facility)          # item types not to stock (a tuple of lowercase item_type). Empty if no MOD returns anything
shop_lineup.add_note(owner, ctx, fn)               # the side that adds a sentence to the tendency. fn(facility) -> the sentence to add (ending with a period) / None
notes = shop_lineup.notes_of(facility)             # the added sentences joined together. The side that makes items appends it once after the tendency or the default sentence
```

| Rule | Reason |
|---|---|
| Registrations are asked from the newest, and the first registration that returns a sentence is used (`by` is its owner) | The tendency is one sentence, and mixing would produce a contradictory prompt. A MOD applied later can override it |
| All added sentences are joined from the oldest registration (a period is added to a sentence that does not end with one). They are not included in the return value of `lineup_of`. The side that makes items reads `notes_of` and appends it once after the tendency or the default sentence. They are not added during bulk generation of a world (the adding side answers from the settings of the loaded world, and what is loaded during bulk generation is not the world being made) | This is the way for a MOD other than the one that decides the tendency to ask "also put this item in this shop" (`350_` has the clinic stock materials to be built into the body). Only one MOD can answer for the tendency, so this is a separate channel |
| If no registration returns a sentence, the making side uses its own default sentence (312 includes weapons and armor, as the game does) | Restocking works without 340 |
| The making side removes excluded kinds from all three: the vocabulary of the prompt, the items that come back, and the rebuild from a template | The LLM sometimes returns them even when the prompt forbids it. If items left in the template are rebuilt, they would return at every restock |
| There is one registration per owner. A registration whose ctx is no longer in use is not asked. If `fn` raises an exception, it is treated as having returned nothing (recorded in `errors`) | Same as `talk_affinity` (§3.3.8) |

It is stored in an attribute of `sys` (`_instantale_shop_lineup`). The tests are `tools\tests\test_shop_lineup.py` and `test_shop_restock.py`.

#### 3.3.23 The client of a quest is also shared through an integration API (`quest_clients`)

Quest data has no client id, and `client_name` is only a name string (GAME.md §2.9).
The client of a quest the game makes is not tied to a real character, and matching on part of the name picks up a different character with the same name (VERIFICATION.md §3.115).
Only the MOD that made the quest knows that the client is a real character (the underground jobs and the escape from the execution ground of `336_crime_overhaul`).
`301_quest_from_conversation` handles conversation with the client (the button to accept a quest, and the insert that tells the client about a finished quest).
`instantale_modloader/quest_clients.py` passes the clients from the side that made them to the side that asks.

```python
quest_clients.declare(owner, ctx, fn)       # the side that places them. Inside apply(). fn(app) -> [{"quest", "npc_id", "npc_name"}]
rows = quest_clients.clients(app)           # the reading side. Returns the rows with the owner added
row = quest_clients.client_of(app, quest_id)   # the row for that quest, or None
quest_clients.decline(owner, ctx, fn)       # the side that gives characters who will not be clients. fn(app, npc_id) -> a reason string / None
why, by = quest_clients.declined(app, npc_id)  # the reading side. (None, None) if nobody declines
```

| Rule | Reason |
|---|---|
| Quest ids and character ids are converted to strings. A row without a quest id, or without a client (either an id or a name), is dropped | So that nothing is missed because of a difference in id type |
| The placing side keeps placing the rows of finished quests as well | The purpose of the reading side is to tell the client about a finished quest. A MOD that deletes the record of an in-progress quest when it finishes keeps the finished ones separately (`kept_past` of `336_`) |
| The status of a quest (unfinished or done) is not held in the row. The reading side reads it from the save | A copy would drift from the game's status |
| The placing function does not wait for the lock on the saved data. It reads the saved data only when it could take the lock without waiting, and leaves a copy | The reading side comes to ask in the middle of building a conversation. Same as `quest_claims` (§3.3.18) |
| There is one registration per owner. A registration whose ctx is no longer in use is not counted. If `fn` raises an exception, it is treated as having placed nothing (recorded in `errors`) | Same as `board` (§3.3.12) and `quest_claims` |

`decline` is the way for the MOD that issued a quest to refuse a character who will later disappear (the suspect in `902_city_case`).
If the conversation partner is declined, `301_` does not show "make a quest from this talk" or "accept the quest".
The registration rules (one per owner, a ctx no longer in use, exceptions) are the same as `declare`.

Whether a quest hides who carried it out is not looked at through this integration API but through the "quests kept off the board" of `board` (a quest that is not on the board is not publicly known).
It is stored in an attribute of `sys` (`_instantale_quest_clients`). The test is `tools\tests\test_quest_clients.py`.

#### 3.3.24 How an image is drawn is also shared through an integration API (the drawing method of `imagegen`)

When `343_stable_diffusion` redraws a portrait, an enemy, or a background, it can choose the drawing method (the game's own txt2img, img2img that uses the current image as a draft, and txt2img→img2img that draws in sequence with two models).
There are two entry points for the choice: `Regenerate Image` (`画像の再生成`) on the game's settings screen (343 itself), and the redraw of the protagonist's portrait (`335_player_portrait_regenerate`).
Both are drawn by 343, so 335 has to know "which drawing methods are available" and pass "the chosen drawing method" to 343.
MODs do not import each other, so the loader's `imagegen` mediates.

```python
imagegen.declare_methods(owner, ctx, fn)    # the side that offers them. Inside apply(). fn(kind) -> a sequence of available drawing methods ("img2img" / "chain")
imagegen.methods("portrait")                # the side that chooses. The first is always "txt2img". Only txt2img if no MOD offers any
with imagegen.drawing_method("img2img"):    # the side that chooses. Call the drawing function inside this (same thread)
    ...
imagegen.method_now()                       # the drawing side. The drawing method chosen on this thread (None if none)
imagegen.METHOD_LABELS                      # the names shown in the choices (chain is "txt2img→img2img")
```

| Rule | Reason |
|---|---|
| If `methods` is only txt2img, the choosing side does not show the entry point for choosing and draws as before | So that a list with nothing to choose is not shown when 343 is not installed or offers nothing |
| The chosen drawing method lasts only inside the thread (the `with` of `drawing_method`) | Drawing happens on the thread of the choosing side (the work thread of 335, or the game's regeneration thread). It must not leak into the generation of other images |
| An unknown drawing method is treated as txt2img | So that an old choosing side does not break even if the offering side adds drawing methods |
| There is one registration per owner. A registration whose ctx is no longer in use is not counted. If `fn` raises an exception, it is treated as having offered nothing (recorded in `errors`) | Same as `board` (§3.3.12) and `quest_clients` (§3.3.23) |

#### 3.3.25 The difficulty range of quests for each town is also shared through an integration API (`quest_bands`)

The game draws the difficulty of a town's quests from a range fixed for each town id (GAME.md §2.9. From id 9 on, the whole range 1 to 76).
`318_area_difficulty_growth` redecides the range for each town (`town_bands.py`, which replaces the place where the game draws the number),
and `133_ui_area_difficulty` reads the range and shows it (the "estimate" band for a town before visiting).
`instantale_modloader/quest_bands.py` passes the range from the side that decided it to the reading side.

```python
quest_bands.provide(owner, ctx, fn)          # the side that decides. Inside apply(). fn(app, area_id) -> (lower, upper) (both ends inclusive) / None
band, by = quest_bands.band_of(app, area_id)   # the reading side. (None, None) if no MOD returns anything
```

| Rule | Reason |
|---|---|
| The range is `(lower, upper)` with both ends inclusive. A reversed pair is reordered, and anything that is not two integers is treated as having returned nothing | The game's `range(lo, hi)` and `randint(lo, hi)` differ in whether the end is included, so the integration API standardizes on one of them |
| If no registration returns a range, the reading side uses its own table (the game's range) | The estimate of 133 works even without 318 (or with the per-town range turned off) |
| Registrations are asked from the newest, and the first registration that returns a range is used (`by` is its owner) | Same as `shop_lineup` (§3.3.22) |
| There is one registration per owner. A registration whose ctx is no longer in use is not asked. If `fn` raises an exception, it is treated as having returned nothing (recorded in `errors`) | Same as above |

It is stored in an attribute of `sys` (`_instantale_quest_bands`). The test is `tools\tests\test_town_quest_bands.py`.

#### 3.3.26 How far an item's value affects the numbers is also shared through an integration API (`value_limits`)

The game caps rewards, talent points, item prices, and weapon and healing numbers at a difficulty and value of 76 (VERIFICATION.md §3.112).
So the MODs that make items (`312_shop_restock` / `340_shop_lineup` / `153_fix_prompt_errors`) cap the value at 76.
Only when a MOD that makes the part above 76 count toward the numbers (`923_beyond_76`) is installed do they raise that cap.
`instantale_modloader/value_limits.py` passes the cap from the side that applies it to the side that caps.

```python
value_limits.provide(owner, ctx, fn)    # the side that applies it. Inside apply(). fn() -> the cap that affects the numbers (an integer)
top = value_limits.value_max()          # the side that caps. The game's cap (QUEST_DIFFICULTY_VALUE_MAX, 76) if nobody offers one
by = value_limits.raised_by()           # the owner raising it above the game's cap / None
```

| Rule | Reason |
|---|---|
| It returns the largest value among the live registrations. It never goes below the game's cap | Even if several MODs raise it, it follows the side that applies it the widest. There is no use for lowering it |
| The capping side asks each time it caps a value (it does not copy it into a constant) | When the setting of 923 (whether to extend items) is changed, the items from then on are consistent |
| The scale of value shown to the LLM ("the maximum is 76") does not follow the integration API | It is the game's own scale. Raising it would inflate the value of items |
| There is one registration per owner. A registration whose ctx is no longer in use is not counted. If `fn` raises an exception, it is treated as having offered nothing (recorded in `errors`) | Same as `quest_bands` (§3.3.25) |

It is stored in an attribute of `sys` (`_instantale_value_limits`). The test is `tools\tests\test_wip_beyond_76.py`.

#### 3.3.27 Ability score modifiers are also shared through an integration API (`abilities`)

MODs that add or subtract ability scores place modifiers, such as equipment modifiers (`411_equipment_bonuses`), meals, temporary buffs, and illnesses and injuries.
The loader adds the modifiers and shows them only while the game is reading ability scores.
It does not write to a character's ability scores.
It lives in `instantale_modloader/abilities.py`.

```python
# Modifiers decided by state (equipment and so on). Asked every time for each scene
abilities.declare(owner, fn, label=name)    # fn(app, holder) -> {"strength": 3, …} | None
#   label: the name shown in the breakdown. A string, or a function label(app, holder) that returns one. If omitted, the owner's name

# Modifiers with an expiry
entry = abilities.add(app, holder, {"strength": 2}, until=abilities.days(3), owner=owner, label="宿の朝食")
#   until: abilities.days(n) (for n days) / abilities.REST (until the next time a room is chosen at an inn)
#          abilities.BATTLE (until the end of the next battle) / None (until remove)
abilities.remove(app, entry)

# The reading side (a MOD that uses ability scores outside the scenes. The checks of 313)
abilities.scores(app, holder)       # the six scores with modifiers added (minimum 1)
abilities.bonus(app, holder)        # only the total of the modifiers
abilities.breakdown(app, holder)    # [{owner, label, amounts, until}]
abilities.raw(holder, name)         # the original value without modifiers (the original value even when called from inside a scene)

# Scenes of conditional modifiers (the MOD that answers a modifier and the screen that shows "is it in effect now" use the same distinction)
abilities.situations(app, holder)   # those of {"always", "quest", "battle", "boss", "low_hp"} that apply
abilities.SITUATIONS                # the sequence of names. quest means in the middle of a quest (dungeons exist only inside quests)
```

The scenes where the game reads ability scores were measured with `244_probe_ability_reads` (VERIFICATION.md §1).

| Scene (the modifier is added and shown only during it) | Value shown | What it affects |
|---|---|---|
| `BattlePhaseManager.calculate_battle_effect` | `attack_power` / `magic_power` with the Strength / Intelligence modifier × m | Base score (protagonist, companions, enemies) |
| `Character.get_npc_defense` | `ability_scores` | Defense |
| `BattlePhaseManager.battle` | `ability_scores` | Turn order (`get_initiative` inside is a nested function and cannot be hooked) |
| `QuestEventManager.execute` | `ability_scores` | Conversion of quest events |
| `document_emotion_scores_new` | The second argument (the protagonist's Charisma) plus the Charisma modifier | Impressions after conversations and quests |

m is the level factor (level + 5) / 5 (GAME.md §2.10.4).

| Rule | Reason |
|---|---|
| Modifiers are not remembered or written. They are added every time they are read inside a scene | A form that writes and restores over-subtracts if the game rebuilds partway, and drifts from other MODs' records depending on the overlap order of wrappers. The same "ask every time" form as the shared hook for prices (§3.3.4) |
| The way they are shown is an accessor (a data descriptor) placed on `ability_scores` / `attack_power` / `magic_power` of `Character`. Outside a scene it gives the original value, and inside it gives a copy with modifiers added. Writes always go to the original value | `ability_scores` and `attack_power` are not in the save (what is in the save is `original_ability_scores`). If the original value is returned outside a scene, modifiers do not mix into other readers (saving, screens, MODs) |
| The Strength and Intelligence modifiers are converted to the attack power and magic power side and shown | The base score reads only `attack_power` / `magic_power`, and `attack_power` is not rebuilt after the load's `Character.__init__` makes it (measured). Adding to the ability scores does not affect firepower |
| The wrappers and accessors for the scenes are applied by the loader once, after the MODs' wrappers (outermost) (`boot()` → `install`) | The modifiers also apply to the attack power and ability scores that `319_` / `333_` read inside their own wrappers. MODs do not hook on their own |
| The impression is added to the argument, only when the value passed in equals the protagonist's original Charisma | The caller reads the ability scores outside a scene and passes them in. When it is called with another value, the protagonist's modifier is not mixed in |
| The minimum is 1. No maximum is set | If the attack power is 0, the game's `geometric_mean` raises an exception (GAME.md §2.10.2). The maximum is decided by the answering MOD (the per-ability maximum of 411) |
| It does not apply to max HP | How `max_hp` / `original_max_hp` / `current_hp` are handled has not been decided (postponed) |
| Modifiers with an expiry are kept in `state/abilities/<world>×<protagonist>.json`. The addressee is the protagonist (`player`) or a character's id | The same lifetime as the save (the playthrough key. §3.11). Enemies have no id, so they answer through `declare` |
| For the expiry, days are compared at each read, `REST` is removed before `VacationStartManager.execute`, and `BATTLE` is removed after the `end_phase` of the three ways a battle can end | `REST` expires when the room is chosen (regardless of activities during the stay. The same for `Stay longer` (`まだ宿泊する`) on a consecutive night). It is removed before, so a modifier placed during the stay remains |
| `declare` is one per owner. The entries of a MOD turned OFF are removed by `boot()` and `unload()` (the cleanup of `durations.forget`). Entries with an expiry are not counted for owners not applied this time (they stay in the file) | Registrations survive across injections (same as §3.3.5). Expiring entries are not deleted so that they continue when the MOD is turned back on |
| The name in the breakdown (`label`) is looked up only when `breakdown` is called. If the function raises an exception, the owner's name is shown | The name changes with the display language and the effect in force. The translation is not looked up at every battle calculation |
| If an answering function raises an exception, its answer is treated as not given. If an answering function reads the ability scores of the same character, it gets the original value during that time | A fault on the other side must not stop a battle. So that the accessor does not loop by going back to the answering function |

On the ability score rows of the status screen (the character panel), the modifier is appended in the form `筋力: 30(+4)` (the text shown in the game, Strength: 30(+4)) (after `toggle_character_sheet_visibility`).
The number stays the original value the game produced, with the total of the modifiers added after it.
It does not overlap when reopened, and disappears when the modifier is gone.
The target is looked up by the name on the character panel (same as `121_`).
`121_` shows the breakdown with `breakdown`, in the description of the ability score box.

> If a data descriptor already existed on the same attribute before the accessor was placed (the watch of `244_`), the accessor uses its inside as the place to store the value.
> The side placed later (when `244_` raises its version) goes into the `inner` of the accessor.

It is stored in attributes of `sys` (`_instantale_abilities` / `_instantale_abilities_hooks`). The test is `tools\tests\test_abilities.py`.

#### 3.3.28 Battle effects are also shared through an integration API (`battle_effects`)

Equipment effects (`411_equipment_bonuses`) and the protagonist's traits (`346_player_trait_effects`) both carry effects that apply to a single blow in battle.
If the code that applies them lived in one of the two MODs, the other would not work unless that MOD was installed (a dependency created only to share code).
So the code that applies them was placed in `instantale_modloader/battle_effects.py`, and a MOD only answers "the effects of this character".

```python
# The side that places them. fn(app, holder) -> {"critical": 15, "reduce": 10, "slayer": {"boss": 30}} | None
battle_effects.declare(owner, fn, on_kill=None, write=write)
# Called when a character is defeated (the kill count of growth, etc.). It may return a sequence of lines to show in the story text
def on_kill(app, actor, defender): return ["（…が手に馴染んできた: 討伐 10）"]

# The reading side (screens, etc.)
battle_effects.effects_for(app, holder)   # a dict with everyone's answers added up
battle_effects.text_of(kind, amount, target, lang)   # `ボス戦 +30%` and `受けるダメージ -10%` (names are in LABELS)
battle_effects.boons(app, holder)         # the set of names of the good effects among the statuses now on the character (anything without a record counts as bad)

# A MOD that writes to `Character.status` itself records good or bad after writing
battle_effects.mark_boon(app, holder, name, good=True)

# The effects of the skill used in the referee's reply, `[(effect, [target names])]`. The protagonist's reply has no skill name, so the converter's `skill` argument fills it in
battle_effects.used_effects(skills, skill, response)
```

The kinds are in `battle_effects.KINDS`. The attacking kinds (critical, absorb, pierce, slayer, poison, flinch, curse, growth, execute, chain) are effects of the character whose turn it is,
and the defending kinds (resolve, thorns, regen, guard, resist, nimble, last stand, reduce, heavy, bind) are effects of the ally who receives an enemy's blow.
`reduce` is a kind that does not attach to items, and is a reduction without a cost (a trait, for example). Presence (`presence`) is a price effect and is not used in battle.
Other kinds that do not attach to items are healing boost (`mend`) and the four cost kinds (`COST_KINDS`: `fragile`, `falter`, `unmend`, `backlash`).
Costs are also answered as a positive percentage (the larger, the worse). How they are added and capped is the same as for benefits.
A list of how each one takes effect is in the description at the top of the module.

| Rule | Reason |
|---|---|
| Answers are added per owner, and probabilities and percentages are capped by `CAPS` (reduction at 90%). How to add within the same owner is decided by the answering side | 411 adds up all weapons, and for armor takes only the largest one per type. If the integration API decided how to add, the settings of 411 would stop working |
| Attacking effects apply only to the turns of allies (the protagonist and companions), and enemies are not asked | Same as at the time of 411. No MOD answers for enemies yet |
| Reduction, heavy, bind, and last stand are multiplied in sequence, not added | If added, different kinds alone could reach 100% |
| Falter is subtracted once at the first blow of a turn, and if it hits, every blow of that turn against enemies becomes 0 | If subtracted per blow, the more enemies in a turn, the fewer misses. The log line is also once per turn |
| The game's healing is corrected by the increase in HP before and after `resolve_battle_effect`. HP that the integration API restored in between (absorb) is subtracted before correcting | The function that receives the healing amount has not been found (the referee's `instant_heal` becomes HP inside the turn). Absorb and regen are corrected when the integration API restores them, so they are not corrected twice |
| Resist is rolled right after `convert_llm_output_to_instruction_dict` and right after `resolve_battle_effect` on an enemy's turn, only for status ailments that are newly there. Good effects (`boons`) are not removed | `319_` writes ability drops in the former, and the game writes the referee's ailments in the latter. The former runs before the turn (`handle_battle_situation`) starts, so removing the ailment there keeps its multiplier off the damage of the same turn. The line is held and shown with the lines of that enemy's turn |
| Whether a status is good or bad is decided by its effect when it is put on, and recorded. Only these are good: one that heals each turn and does no damage in the referee's reply (`effects_per_turn`), and one that the MOD that wrote it called good with `mark_boon` (the boosts and the guard stance of `319_`). After the turns are counted down and at the start of a battle, names no longer on the character are dropped from the record | An entry of `Character.status` has only a name, a description and the turns left, and no effect. Telling them apart by the words of the name and description fails at every wording it does not know |
| Backlash is paid once when `check_battle_end` returns true, and the flag is reset at the first turn of the next battle. A character who escaped and went into custody (`escaped_member_in_battle`) also pays | True is the signal to leave the battle loop (GAME.md §2.10). Even if there is a path where the start of a battle cannot be hooked, a turn coming in means it is the next battle |
| The loader applies a single wrapper after the MODs' wrappers and before the ability score integration API (§3.3.27) (`boot()` → `install`). It hooks even if no MOD answers | It adds to the damage after `319_` has replaced it (the same overlap as when 411 was loaded after `319_`). The ability score modifiers are visible inside it |
| The Dexterity reduction of heavy and the buy price of presence are placed by the answering MOD in the ability score and price integration APIs | They are not battle numbers. Integration APIs are split by purpose (the same idea as `combat` in §3.3.5) |
| If an answering function raises an exception, that owner's answer is treated as not given (logged once) | A fault on the other side must not stop a battle |
| `declare` is one per owner. The entries of a MOD turned OFF are removed by `boot()` and `unload()` (the cleanup of `durations.forget`) | Registrations survive across injections (same as §3.3.5) |

The line log is `out\battle_effects.log` (when critical, absorb, reduction, resolve, and so on took effect).
It is stored in an attribute of `sys` (`_instantale_battle_effects`). The tests are `test_equipment_bonuses.py` (runs the item effects of 411), `test_player_trait_effects.py` (runs the trait effects without 411), and `test_battle_effects.py` (runs the kinds that do not attach to items with a fake owner).

#### 3.3.29 Expression variants of conversation portraits are also shared through an integration API (`expressions`)

The MOD that can draw expression variants is the one that draws images (`343_stable_diffusion`, which uses the game's components inside the exit hook),
and the MODs that choose and show an expression are the conversation MODs (`347_conversation_expressions` and `404_party_talk`).
Moving the drawing into a conversation MOD would create a dependency just to share image components, and putting the showing in `343_` would make the image MOD own the conversation.
So the list of expressions, the place where variants are stored, and the "please draw" declaration were placed in `instantale_modloader/expressions.py`.

```python
# The showing side (inside apply())
expressions.want(owner, ctx)                    # declares that variants should be drawn
# The drawing side (inside apply())
expressions.define(owner, ctx, rows)            # registers a function that returns the list of expressions to use (additional expressions)
# The drawing side
if expressions.wanted():                        # draw only when a MOD that declared is present
    folder = expressions.character_dir(world, name)
    stamp = expressions.stamp(folder)           # the stamp of the original image (generated_image.png). Take it before starting to draw
    plan = expressions.plan(folder, wanted, stamp)  # if the stamp belongs to the current image: the expressions to draw, rename, and delete. None otherwise
    if plan is None:
        expressions.clear(folder)               # redraw everything
    else:
        expressions.tidy(folder, plan)          # finish the renames and deletions, and draw only plan["draw"]
    ... write the variants to expressions.variant_path(folder, "smile") and so on (write the mark MARK_KEY: MARK_VALUE into the png)
    expressions.is_placed(folder, "smile")      # whether it is a picture the player placed. If true, do not draw it and do not put it in seal's names (clear and plan leave it alone)
    expressions.seal(folder, stamp, names=expressions_to_show, complete=whether_all_drawn, tags=tags_per_expression, ids=ids_of_additional_expressions)
# The showing side (when showing)
# when a MOD decides outfits, show takes the expressions and the usual face from the outfit folder (outfits. §3.3.46)
expressions.image(folder, "smile")              # a picture the player placed, or the variant whose stamp matches the current original image. None if none (show the game's portrait)
base = expressions.portrait_path(character)     # the path of the character's portrait (the fullbody of image_src)
expressions.show(widget, folder, "smile", base) # replaces the image of a widget with the variant (base if none). Does not touch the image of another character
expressions.put(widget, path)                   # sets the image of a widget to path. Rereads it if it was rewritten (used by show and outfits.dress)
# The showing side (when having the LLM choose)
expressions.guide()                             # the description of expressions to pass to the LLM (the expressions in the current list and how to choose)
expressions.name_of(answer.get("expression"))   # converts the returned value to an expression name. neutral if it is not in the current list
```

The basic expressions are `expressions.NAMES` (`neutral` / `smile` / `angry` / `sad` / `surprised`). `neutral` is not drawn as a variant, and the game's portrait is shown.
The current list (`names()` / `entries()`) is what the drawing side registered with `define` (for `343_`, the basic expressions that have tags, plus the additional expressions).
When there is no registration, or reading it failed, it is the five basic expressions.
`NAMES` / `VARIANTS` / `GUIDE` are kept as the values of the basic expressions (public interfaces are not removed. §3.9, "Things to be removed in the next API (v2.0.0)").

`expressions.guide(lang)` can choose the language of the description (`lang` is `llm.prompt_language()` or `req.lang`).
If omitted or `"ja"`, it is the same Japanese text as before, and `GUIDE` is also still Japanese.
For a language that exists in `GUIDE_FORMS`, the text is built from it, and if the meaning of a basic expression is still the Japanese one in `MEANINGS`, it is replaced with the wording in `MEANINGS_BY_LANGUAGE`.
For a language that does not exist in `GUIDE_FORMS`, the English text is used (the same fallback as a MOD's translation table. §5.17).
The meaning of an additional expression registered by the drawing side goes in as the registered text.
The English wording is provisional (what language to use for the fragment added to English conversation prompts has not been decided).

| Rule | Reason |
|---|---|
| The variants are stored at `expressions\<expression>.png` in the portrait folder | To match the lifetime of the reuse of portraits looked up by name (characters with the same name share a folder) |
| After drawing, the SHA-1 of the original image is written to `source.json`, and `image` returns a variant only when it matches the current original image | A portrait is also redrawn from the game's regenerate button and from other MODs. On any path, an old variant is not shown |
| When redrawing everything, no stamp is written while drawing is in progress (`clear` removes the previous stamp) | So that only part of a half-written set of variants is not shown |
| The stamp records the expressions that were drawn, and `image` returns only the recorded expressions | Even if the job for the previous portrait writes a variant after the `clear` of a new job, it is not shown |
| If an expression is missing, the stamp records those that were drawn and is made with `complete=False`. The drawing side redraws characters whose `complete` is false | So that one failure to draw does not leave that expression missing until the portrait is redrawn. The ones that were drawn are shown in the meantime |
| For a character whose face cannot be found, a stamp with no variants is written | So that the drawing side does not repeat face detection and the drawing preparation on the same original image. If the portrait is redrawn, the stamp no longer matches and drawing happens again |
| The stamp is written with the loader's `write_json` | The showing side opens `source.json` at every reply, so the replacement is sometimes refused temporarily on Windows. If it gave up after one try, the variants would exist but the stamp would not |
| `image` does not reread the contents of `source.json` while the file's number, size, and modification time stay the same (the SHA-1 of the original image is also kept by size and modification time) | It is called from `show` on the main thread at every reply. The stamp is written next to the file and then swapped in, so a rewrite changes the file's number, and it is not mistaken even if the modification time has a coarse granularity |
| One declaration per owner. The declaration of a ctx no longer in use is not counted | Same as `talk_affinity`. So that drawing does not continue after the showing MOD is removed |
| If the declaration (`wanted`) is false on a background thread, the drawing side waits for the end of the re-injection with `ctx.wait_booted` and then counts again | During a re-injection, the declaration of a showing MOD later in the application order is not counted. A re-injection runs at the start of bulk generation, and if the game has no work to do, the bulk generation finished in the meantime and silently did not draw variants (VERIFICATION.md §3.132) |
| The showing (`show`), the description of expressions (`GUIDE`), and how to correct values (`name_of`) are also placed in the integration API | Conversation (`347_`) and party talk (`404_`) use the same judgment and description. They do not drift apart by fixing only one |
| `show` rereads an image whose modification time differs from the last time it was shown. The part that sets and rereads the image is split out as `put`, and `outfits.dress` uses the same record | A variant is redrawn to the same file name, so Kivy's image cache would keep showing an old variant (the same as what `138_` fixes for portraits). Outfit pictures are also replaced during play |
| The expression field of the response type is received as `str` and checked against the list with `name_of` | If it were constrained by type, a value not in the list would fail the game's validation for the whole reply and no line would appear. Same as "do not use `Literal` in the type of structured output" in §5.3 |
| The drawing side registers the list of expressions, and the integration API calls the registered function every time it is used | Adding expressions is a setting of the drawing side (tags are needed). The showing side only takes the description and the check from the integration API and does not hold a list. A list saved on the tools screen takes effect from the next conversation without restarting the game |
| The name of an additional expression is lowercase letters, digits, and `_`, starting with a lowercase letter (`NAME_PATTERN`) | It serves both as a file name and as the value the LLM returns. `name_of` lowercases it before checking |
| The stamp records the tags per expression and the ids of the additional expressions, and `plan` compares them with the current list | When an expression is added or a tag is changed, it does not redraw all the expressions of characters that were fully drawn. A stamp without tags (from an earlier version) is treated as drawn with the current tags |
| An additional expression whose name alone changed (same id and same tags) is only renamed as a file | So that a rename is not mistaken for "delete and add" and the expressions of everyone are not redrawn |
| For an expression that could not be redrawn after a tag change, the image with the previous tag and the previous tag are kept in the stamp | A failed redraw does not turn that expression back into the usual face. The tag in the stamp differs from the current one, so it is redrawn next time |
| The drawing side writes a mark (the tEXt `MARK_KEY`) into the png of a variant. A png without the mark is a picture the player placed (`is_placed`): `image` returns it without checking it against the original image, and `clear`, `plan` and `tidy` leave it alone. `seal` lists the `names` it is given as they are, so the drawing side does not put the expressions of pictures the player placed into `names` (they are not in what `plan` returns) | So that expressions prepared with an outside image generator or drawn by hand can sit in the same place as the drawing side's pictures. A separate place would make the player manage two. Because the mark lives inside the png, a variant left without `source.json` by a drawing that stopped midway is still known to be the drawing side's |
| The mark carries only the owner; the SHA-1 of the original image stays in `source.json` | Whether the drawing side's variants fit the current portrait is what `source.json` checks. Writing the same thing into the png would let the two disagree |
| A picture the player placed keeps being shown even after the portrait is redrawn | Dropping pictures older than the portrait by modification time turns into "placed but not shown", because copying keeps the modification time |
| Variants from versions before the mark (no mark) belong to the drawing side if their name is listed in `source.json`. From the run where every listed variant has the mark, `marked` is written into `source.json`, and after that only the mark decides | Taking an older version's variants for pictures the player placed would keep showing the previous face after the portrait is redrawn. For a character whose stamp has no `marked`, a listed expression overwritten with the player's own picture is treated as the drawing side's (it is redrawn or deleted when the portrait is redrawn, its tags change, or it is taken off the list) |
| When `clear` or `tidy` cannot delete an unmarked variant of the drawing side, its name goes into `legacy` in `source.json`. `clear` does not delete `source.json` but rewrites it without the stamp of the original image, and `seal` tries the deletion again and carries over what remains. A run with `legacy` does not write `marked` | If another program has the png open and it cannot be deleted, an unmarked variant dropped from `source.json` could no longer be told from a picture the player placed, and the previous face would keep showing after the portrait is redrawn. Names in `legacy` are not shown, and they are drawn again |
| While `source.json` exists but cannot be read, an unmarked picture is not treated as one the player placed | Whether it is an older version's variant cannot be told. It is not shown and the drawing side redraws everything (the behavior before the mark). If a redraw runs in that state, pictures the player placed are deleted too |
| The mark is recognized by the tEXt key alone; the value is not checked. The result is kept while the file's number, size and modification time stay the same | Kinds can be added to the value later. A file swapped for one with the same size and modification time is still told apart |
| Variants from a drawing side that writes no mark are treated as pictures the player placed until they are listed in `source.json` (while drawing, and after a drawing that stopped midway). Once listed, `marked` is not set, so they are told apart by name | For a drawing MOD written before the mark, finished variants are handled as before. To keep half-drawn variants from showing after the portrait is redrawn, write the mark |
| `needs` does not count a character for whom every expression to draw has a picture the player placed. The drawing side writes no stamp for that character either | That there is nothing to draw can be seen from the placed pictures every time. Counting them would go on to the game's preparation on every bulk generation for nothing |
| The drawing side has no ON / OFF of its own (it is decided by the declaration alone) | Without a showing MOD, variants are not used. If a separate switch were placed on the drawing side, there would be combinations where only one is installed and nothing works |

How `343_` draws (when it draws, the lock for the order of drawing, and how it passes through the game's steps) is in the description at the top of `343_stable_diffusion/variants.py`.
It is stored in an attribute of `sys` (`_instantale_expressions`). The tests are `test_expressions.py` (the integration API), `test_sd_variants.py` (the drawing side), `test_conversation_expressions.py` (`347_`), and the section on expressions (`表情`) of `test_party_talk.py` (`404_`).

#### 3.3.30 The instructions and difficulty added to quest generation are also shared through an integration API (`quest_generation`)

A MOD that wants to steer the content of quests adds an instruction to the `area_description` passed to generation (`random_quest_generator`) and replaces `quest_difficulty` (GAME.md §2.9).
Seven MODs (301 / 307 / 318 / 325 / 328 / 336 / 338) hooked this function on their own, and each copied the order of arguments and the validity period of the stamp (300 seconds).
The hook was made the loader's single one (`instantale_modloader/quest_generation.py`), and a MOD places "what to add to the next generation".

```python
quest_generation.install(ctx, write)            # inside apply() (for a MOD that uses offer. Installs the wrapper)
# Place it right before calling the generation, and take it down when the call ends (even on failure)
quest_generation.offer(owner, ctx, brief="…", difficulty=12, rewrite=None, after=fn, tag="road", write=write)
quest_generation.cancel(owner)
# Decide by looking at the arguments of each generation
quest_generation.on(owner, ctx, rewrite, write=write)   # inside apply()
rewrite(request)    # request.get(name) / request.set(name, value)
after(result)       # the return value of orig
```

The order applied in one generation is as follows. The result is the same as the overlap from when each MOD hooked on its own (a MOD applied later is further outside and sees the arguments first).

| Order | What is applied | MOD that uses it |
|---|---|---|
| 1 | `rewrite` of `on` (newest registration first) | `328_` (hides the three fields of a town) |
| 2 | `rewrite` of `offer` (reverse of the order placed) | `318_` (adds the difficulty of the land) |
| 3 | Appends the `brief` of `offer` after `area_description` and replaces `quest_difficulty` with `difficulty` (in the order placed) | `301_` / `307_` / `325_` / `336_` (underground jobs and the escape from the execution ground) / `338_` |
| 4 | `orig` | |
| 5 | `after(result)` of `offer` (in the order placed) | `301_` / `307_` / `325_` (record the title of the quest that was made) |

| Rule | Reason |
|---|---|
| `offer` does not install a wrapper. A MOD that uses it calls `install` inside `apply()` (in production it does not wrap during application, and the loader installs it on the outside after all MODs. §3.3.21) | `offer` is called right before generation, outside `apply()` (the values of ctx exist only during `apply()`). `install` is the fallback for tests and for when the loader's outer installation fails |
| `offer` is one per owner. It is taken down once applied (even if expired). One placed more than `ttl` seconds ago (default 300) is discarded without being applied, and one line is left in the log | So that a stamp left behind without a generation running is not carried over to the next, different generation |
| An explicit difficulty (3) is applied after the addition (2) | The road, the underground jobs, and the escape choose a difficulty and show it. The addition of `318_` must not make them disagree |
| Hiding (1) comes before adding instructions (3) | Even in a round where something was hidden, the instructions for conversations, roads, and underground jobs are added to the `area_description` after hiding and do not disappear |
| A difficulty that is not an int is removed with a WARN, and only the instruction is applied | Raising an exception right before generation would stop the whole operation of the MOD that called it |
| Arguments are passed in the form they were received (positional or keyword), and arguments that did not come are not added | The default of `frames.replace_arg` |
| Exceptions in `rewrite` and `after` are caught and logged, and do not stop the rest or `orig` | One fault must not take quest generation down with it |

It is stored in an attribute of `sys` (`_instantale_quest_generation`). The test is `test_quest_generation.py`.

#### 3.3.31 Rewriting one line of the story text is also shared through an integration API (`text_filters`)

Ten MODs (133 / 134 / 304 / 307 / 314 / 315 / 325 / 332 / 334 / 336) fix or hide wording for the duration of a scene each time the game adds a line to the story text, and all of them hooked `InstantaleApp.add_text` on their own.
Which rewrite sees the line first was decided by the application order, and the way of reading `context` was copied per MOD.
The hook was made the loader's single one (`instantale_modloader/text_filters.py`), and a MOD passes only a function that takes one line and returns one.

```python
text_filters.on(owner, ctx, fn, write=write)    # inside apply()
fn(text, app) -> None                # as is (on to the next MOD)
             -> "fixed text"         # replace it (the next MOD sees this text)
             -> text_filters.DROP    # do not show this line (the remaining MODs and orig are not called)

text_filters.on_shown(owner, ctx, fn, write=write)   # the side that only reads. fn(text, app) is called after the line appears
```

| Rule | Reason |
|---|---|
| The call order is newest registration first | The same as the overlap (the order of who was outside) from when each MOD hooked on its own |
| `app` is the `self` of the hooked function | MODs that reread the state of the window (`314_` / `332_`) and a MOD that checks whether a move is in progress (`325_`) need it |
| `text` may not be a string | It is decided by how the game calls it. `fn` checks it on its side |
| An exception in `fn` is caught and logged, and processing continues as if that MOD had done nothing | One fault must not stop the story text from appearing |
| A MOD that only reads the lines that appeared uses `on_shown`, not `on`. The return value is ignored, and it is not called for a line suppressed with `DROP` | `on` goes from the newest registration, so the later a MOD registers, the more it sees text that has not been rewritten yet or will be hidden afterwards (`931_`) |
| Processing that appends its own line after a line (`306_`) is not covered | It is post-processing, not a rewrite. `306_` hooks on its own |

`336_` keeps its per-feature rewrites (stopping the text of a stolen purchase, and the amount of the reward of an underground job) in its own list, and passes a single function to the integration API.
It is stored in an attribute of `sys` (`_instantale_text_filters`). The test is `test_text_filters.py`.

#### 3.3.32 Events happening in a town are also shared through an integration API (`town_events`)

There is a MOD that holds town events (`338_town_incidents`), and MODs that get involved in events through actions in that town.
The involved side reads without knowing the shape of the event MOD's saved data, and the event MOD takes requests without knowing the other side's name.
It lives in `instantale_modloader/town_events.py`.

```python
# The side that holds events (inside apply())
town_events.declare_current(owner, ctx, fn)   # fn(app, area_id) -> a dict of the event / None
town_events.on_nudge(owner, ctx, fn)          # fn(app, area_id, steps, by) -> a dict of the result / None

# The involved side
event = town_events.current(app, area_id)     # None if nobody answers
result = town_events.nudge(app, area_id, steps, by)   # None if nobody accepts
```

| Key of the event dict | Contents |
|---|---|
| `name` | The display name (text that can be shown on screen) |
| `kind` | The English name of the kind. A convention of the event MOD, and the reading side does not use it to distinguish events |
| `good` | Whether it is a good event (it has no resolution quest) |
| `stage` / `last_stage` | The current stage (from 1) and the last stage |
| `tone` | The tone of the current stage. `good` / `bad` / `calm` |
| `by` | The owner that answered (put in by the integration API) |

The `steps` of `nudge` is the number of stages to move: toward settling if negative, toward worsening if positive.
The result dict is `{"name", "stage", "ended", "by"}`, and `ended` indicates whether the event has settled and ended.

| Rule | Reason |
|---|---|
| The reading side does not branch on `kind`. It decides by `good` and `tone` | Events can be added to the table (`kinds\`). If decided by the name of the kind, it would not work for an added event |
| `current` returns a normalized shape (`stage` is 1 or more, and `tone` is one of the three) | Even if the answer of the event MOD is missing parts, the reading side does not need to hold defaults |
| How to move the stages is decided by the event MOD | The start day, the days of rest, and the cleanup of remaining quests are matters inside the event MOD's saved data |
| The event MOD issues the notice that a stage moved or the event settled. The side that asked does not turn the result into text | If both issued it, the same notice would appear twice. Notices about events are kept in one place |
| If `steps` is 0 or not a number, nobody is asked | So that a request that moves nothing does not trigger a save and a redraw |
| There is one registration per owner. A registration whose ctx is no longer in use is not counted. If `fn` raises an exception, it is treated as having not answered (recorded in `errors`) | Same as `wanted` (§3.3.9) |

When pushed back further from stage 1, `338_` ends the event as settled by the protagonist, and when asked to worsen at the last stage, it only resets the start of the stage to today.
The MOD that reads and moves it is the labor MOD (`349_`), which asks for one stage toward settling when a trouble-solving job is finished, and one stage toward worsening when an underground job is finished.
It is stored in an attribute of `sys` (`_instantale_town_events`). The tests are `test_town_incidents.py` (the answers of `338_` and how stages move) and `test_labor_overhaul.py` (the reading side).

#### 3.3.33 Before and after the milestones of a battle are also shared through an integration API (`battles`)

A dozen or so MODs run code at the setup, start, single turn, and end of a battle, and all of them hooked the same functions on their own (four MODs hooked the three ways of ending in the same order, seven hooked the start, and four hooked a single turn).
If a game update renames the ways of ending, the places to fix are as many as the MODs.
`instantale_modloader/battles.py` makes a single hook, and a MOD passes its before and after handlers (the mechanism is in §3.3.21).
Battle numbers (damage and hit) are handled by `combat` (§3.3.5) and battle effects by `battle_effects` (§3.3.28). This integration API handles only before and after the milestones.

```python
battles.on(owner, ctx, (battles.END,), after=fn)                    # after the three ways of ending (tell them apart by call.kind)
battles.on(owner, ctx, (battles.END_NORMAL,), before=fn, after=fn, always=True)   # BattleEndManager only
battles.on(owner, ctx, (battles.START,), before=fn, after=fn)       # before and after the enemies are in place
battles.on(owner, ctx, (battles.BUILD,), after=fn)                  # after setup (call.enemy_type)
battles.on(owner, ctx, (battles.ACTION,), before=fn, after=fn)      # before and after a single turn
battles.off(owner, kinds=battles.KINDS)
```

| Kind | Hooked function | Attributes added to `call` |
|---|---|---|
| `BUILD` | `BattleStartManager.__init__` | `enemy_type` / `enemy_content` (arguments. Read by name or by position) |
| `START` | `BattleStartManager.start_battle` | |
| `ACTION` | `BattlePhaseManager.handle_battle_situation` | `character_key` / `character_side` / `battle_action` |
| `EFFECT` | `BattlePhaseManager.resolve_battle_effect` | the three above and `effect_to_enemies` |
| `END_NORMAL` | `BattleEndManager.end_phase` | `end_type` (`'won'` / `'escaped'`) |
| `END_FREE` | `BattleEndInFreeAction.end_phase` | `end_type` (the game does not hold it, so normally None) |
| `END_COLOSSEUM` | `BattleEndInColosseum.end_phase` | `end_type` |

`END` is a name that refers to the three ways of ending together (`battles.ENDS`), and registering it puts the same before and after handlers on all three.
The way of ending in a given call is told apart by `call.kind` (`END_NORMAL` / `END_FREE` / `END_COLOSSEUM`).
Every kind carries `call.label` (the name of the hooked function, for logs).

| Rule | Reason |
|---|---|
| `call.app` is the `app` of the manager (`ui.find_app()` if none). Only `BUILD` uses the `app` argument | At the time of `BUILD`, the manager has not been fully built yet. In the `before` of `BUILD`, the arguments are read from `call.enemy_type` / `call.enemy_content` |
| `call.end_type` is read before `orig`, and reread when `orig` returns (even on an exception) | It is the value passed at setup, and it can change inside `orig` |
| When one MOD attaches two things to the same milestone for different features, the owner names are split (for example `"<folder name>:hunter"`) | There is one registration per owner |
| The wrapper is installed at the position where the first MOD registered is applied (not outermost). It does not hook in a generation with no registrations | `342_`, which rewrites the argument `battle_action` of a single turn in place, still hooks on its own and sits outside, and shows the rewritten value to the before handlers. If installed outside, the before handlers would run before the rewrite |
| The loader's own battle wrappers (the strength of `guards`, the effects of `battle_effects`, and the expiry of `abilities`) are separate | Their purposes differ, so each hooks on its own |
| It accepts `enter` / `leave` | For forms that change a value only while `orig` runs (§3.3.21) |

Forms that do not fit the integration API (stopping `orig`, calling it again, or rewriting arguments) are hooked by the MOD on its own.
`342_`, which rewrites `battle_action['vfx']` in the arguments of `EFFECT`, is one such case.
The MODs that use it are 107 / 137 / 147 / 308 / 319 / 322 / 333 / 334 / 336 / 339 / 410.
The test is `test_window_c1.py`.

#### 3.3.34 Before and after the start of trading in a shop are also shared through an integration API (`shopping`)

Nine MODs run code before and after the pressing of `Trade` (`売買する`) (`ShoppingStartManagerRemake.execute`), and all of them hooked the same function on their own.
The processing that lays out items from templates on the shelves (`set_item_from_world_data`) was also hooked by three MODs, and whether the inspection of `405_` sees the additions of `340_` varied with the overlap order of the wrappers.
`instantale_modloader/shopping.py` makes a single hook.

```python
shopping.on(owner, ctx, (shopping.ENTER,), before=fn, after=fn, always=True, write=write)
shopping.on(owner, ctx, (shopping.LAY,), before=fn, after=fn, write=write)
```

| Kind | Hooked function | Attributes added to `call` (all read before `orig`. None if unreadable) |
|---|---|---|
| `ENTER` | `ShoppingStartManagerRemake.execute` | `facility` (the facility the protagonist is in now. `ui.current_facility`) |
| `LAY` | `ShoppingStartManagerRemake.set_item_from_world_data` | `facility`, `owner` (the argument `shop_owner_instance`), and `tier` (the argument `next_tier`) |

`call.obj` is the manager, and `call.app` is the `app` of the manager (`ui.find_app()` if none).
Each kind is a separate registration, and `call.memo` is also separate per kind.
`enter` / `leave` are not accepted.

| Rule | Reason |
|---|---|
| Both run on a worker thread. To show a line on screen, queue it with `screen.schedule` | GAME.md §2.13.1 |
| Things to finish before the trade screen opens (inspection and generating the lineup) go in the `before` of `ENTER` | Inside the `orig` of `ENTER`, the trade screen is queued on the Clock and may open before `execute` returns |
| Do not touch the dict of the owner's belongings in the `after` of `ENTER`. If you must, do it in `before`, `LAY`, or `twin_windows.OPEN` (§3.3.39) | It overlaps with the main thread's pricing while it is iterating over the dict, and crashes |
| The `before` of `ENTER` may wait (for example until a judgment arrives) | `orig` and the later MODs wait meanwhile |
| `LAY` comes from inside the `orig` of `ENTER` (a shop opened for the first time, or after the restocking of `312_`). There are rounds where it does not come | Items added in `before` are seen by all the `after` handlers (inspection, etc.) |
| The loader installs the wrapper as the outermost layer after all MODs are applied | It is placed outside `331_`, which hooks `ENTER` on its own, so that the order is the same on every injection. For a round where `331_` swallowed an exception, the before and after handlers see `call.result` as None without `call.error` |

Forms that do not fit the integration API are hooked by MODs on their own.
They are the `ENTER` of `331_`, which swallows an exception of `orig` and changes the return value (trading in its own building), and `340_` / `405_` / `410_`, which stop or call again the processing that makes a single item (`generate_item_in_shopping`).
For the latter, which rewrite wins is decided by the position before and after `orig` and by the overlap order, and they cannot be split into before and after handlers.
The MODs that use it are 152 / 312 / 336 / 338 / 340 / 341 / 346 / 405 / 411.
The test is `test_window_c2.py`.

#### 3.3.35 Before and after the start, rest, and end of a stay are also shared through an integration API (`stays`)

The MODs that do something before and after a stay all hooked the same `execute` on their own.
`execute` does not receive the number of months or the room (only the text of the button that was pressed), so they also hooked `__init__` and kept them in their own attributes (315 / 327).
`instantale_modloader/stays.py` makes a single hook, and the loader keeps the number of months and the room and passes them to the before and after handlers.

```python
stays.on(owner, ctx, (stays.START,), before=fn, after=fn, always=True, write=write)
stays.on(owner, ctx, (stays.REST,), before=fn)
```

| Kind | Hooked function | `call.months` / `call.quality` |
|---|---|---|
| `START` | `VacationStartManager.execute` (decides the room and starts the stay. The same for `Stay longer` (`まだ宿泊する`) on a consecutive night) | The values of `__init__(app, months, quality)` |
| `REST` | `VacationRestManager.execute` (rest) | Same as above |
| `END` | `VacationEndManager.execute` (ends the stay) | Both are None |

| Attribute | Contents |
|---|---|
| `call.obj` | The manager |
| `call.app` | The `app` of the manager. `ui.find_app()` if none |
| `call.months` | The number of months passed to the game (int). None if unreadable. The room choice always passes 1 (GAME.md §2.17) |
| `call.quality` | The kind of room (a string such as `'kennel'` / `'bunk'` / `'private_room'` / `'luxury_suite'`). None if unreadable |
| `call.choice_text` | The argument of `execute` (the text of the button that was pressed). None if unreadable |

| Rule | Reason |
|---|---|
| Only when there is a registration for `START` or `REST`, the loader keeps the number of months and the room on the manager with a wrapper that only reads `__init__`. For a manager with nothing kept, it reads the `months` / `quality` attributes of the manager | One kept record is used by all MODs. It also covers a manager built before the wrapper was installed |
| The number of months is made an int even if it arrives as a string (`stays.months_of`). A string with a decimal is not read | It can arrive as a string after passing through the button's spec (GAME.md §2.17) |
| The body of `execute` runs on a worker thread, and the before and after handlers are also called on that thread | GAME.md §2.17 |
| The wrapper is installed when the first MOD registered is applied (not outermost) | The `START` of `330_` / `331_`, which swallow an exception of `orig` and return None for a stay in their own building, does not fit the integration API and is hooked on its own, and sits outside this wrapper (the same as the earlier overlap) |
| It accepts `enter` / `leave` | §3.3.21 |

The function that reads the number of months and the room from the manager is `stays.terms_of(manager)` (`(months, room)`).
The MODs that use it are 137 / 315 / 327 / 330 / 331 / 410.
The test is `test_window_c4.py`.

#### 3.3.36 Before and after the milestones of a conversation are also shared through an integration API (`talks`)

Eight MODs insert things after a single turn of conversation, at `Finish Conversation` (`会話を終了する`), and into the finishing process: recording the reply, reserving an extraction, a companion's line, and cleaning up backup copies. All of them hooked the same four functions on their own.
Each also wrote its own "when it ends, `in_conversation` is lowered, so read the partner before `orig`".
`instantale_modloader/talks.py` makes a single hook, and reads the partner before `orig` and passes it in.

```python
talks.on(owner, ctx, (talks.TURN, talks.TURN_IN_QUEST), after=fn)       # after a single turn (also during a quest)
talks.on(owner, ctx, (talks.FINISH,), before=fn, after=fn, always=True) # before and after the finishing process
```

| Kind | Hooked function | When |
|---|---|---|
| `TURN` | `ConversationPhaseManager.conversation_continued` | The processing after one turn is entered (worker thread). The partner's reply appears inside `orig` |
| `TURN_IN_QUEST` | `ConversationInQuestPhase.conversation_continued` | The same place in a conversation during a quest |
| `END` | `ConversationEndManager.execute` | Right after `Finish Conversation` is pressed. It passes through `FINISH` inside `orig` |
| `FINISH` | `ConversationEndManager.finish_conversation` | The finishing process of a conversation (summary and life log. It includes an LLM call of up to 120 seconds. GAME.md §2.5). `in_conversation` is lowered inside `orig` |

| Attribute | Contents |
|---|---|
| `call.obj` | The manager |
| `call.app` | The `app` of the manager. `ui.find_app()` if none |
| `call.partner` | The id of the character being talked to (`app.in_conversation`). Read before `orig`. It is set only when it is a non-empty string, and otherwise None |
| `call.choice_text` | The argument `choice_text` (`TURN` / `TURN_IN_QUEST` / `END`). None for `FINISH` and when unreadable |

| Rule | Reason |
|---|---|
| The wrapper is installed when the first MOD registered is applied (not outermost) | `125_`, which sets a per-thread flag only during the processing, hooks on its own and is applied first, so it sits inside this wrapper (the same as the earlier overlap) |
| It is separate from `on["conversation_start"]` / `["conversation_end"]` of `modnpc` (§5.7) | Those are a single notice per registered partner, and the hooked functions differ (`ConversationStartManager.__init__` / `ConversationEndManager.resolve_conversation`). `resolve_conversation` runs inside the `orig` of `FINISH` |
| The partner that `ConversationEndManager` itself holds (`in_conversation_id` of `__init__`) is not read | The name of the attribute has not been measured |
| It accepts `enter` / `leave` | §3.3.21 |

To read the partner outside the before and after handlers, use `talks.partner_of(app)` (to cover a path where a boolean comes in, only a string is treated as an id).
The MODs that use it are 300 / 301 / 311 / 402 / 403 / 404 / 902 / 910.
The test is `test_window_c4.py`.

#### 3.3.37 What runs after the HUD is repainted is also shared through an integration API (`hud`)

Ten wrappers only ran their own cleanup after the story text (`update_display_text`) or the choices (`update_button_texts`) were repainted, and four wrappers added decoration or matching after the character panel was opened or closed (`toggle_character_sheet_visibility`). All of them were copied in the same form.
`instantale_modloader/hud.py` makes a single hook.
MODs use a variable named `hud` in many places, so it is best to import it under another name, such as `from instantale_modloader import hud as hud_window`.

```python
hud_window.on(owner, ctx, (hud_window.TEXT, hud_window.BUTTONS), after=fn, write=write)   # after the story text and choices are painted
hud_window.on(owner, ctx, (hud_window.SHEET,), after=fn, write=write)                    # after the character panel is opened or closed
hud_window.settle_text(hud, write=write)     # has the height of the story text decided again on the next frame by the game's own calculation
```

| Kind | Hooked function | `call.value` |
|---|---|---|
| `TEXT` | `InstanTaleHUD.update_display_text(self, instance, value)` | The argument `value` (the story text. Read before `orig`) |
| `BUTTONS` | `InstanTaleHUD.update_button_texts(self, instance, value)` | The argument `value` (the sequence of choices) |
| `SHEET` | `InstanTaleHUD.toggle_character_sheet_visibility` | None |

`call.obj` is the HUD, `call.instance` is the argument `instance` (None for `SHEET`), and `call.app` is the running app (`ui.find_app()`).
`enter` / `leave` are not accepted.

| Rule | Reason |
|---|---|
| The wrapper is installed when the first MOD registered is applied (not outermost) | `118_` has its own wrapper that returns without calling `orig` while the text is being cut off, and it also stops the cleanup inside it. If installed outermost, the cleanup that was inside (the line spacing of `112_`) would run for every character even while the text is being cut off |
| If there are no registrations, `orig` is called without reading the arguments or the app | The story text is repainted at every character |

`settle_text(hud, write=None)` is a reservation to "call `update_label_height` once on the next frame", which `112_` / `113_` / `117_` each copied.
Call it after changing the line spacing, the wrap width, or the story text.
The story text grows one character at a time, so calling it on the spot would add work with every character.
If a reservation for the same HUD is not yet running, reservations from any MOD are merged into one (True when reserved, False when merged).
If a reservation has not run after one second (`hud.SETTLE_STALE_SECONDS`), it is queued again.
It does not call `texture_update()` (calling it would rebuild the label at every character. §6.2 and GAME.md §2.3).
Without Kivy (a check run outside the game), it is called on the spot.

Forms that do not fit the integration API are hooked by MODs on their own (the cutoff of `118_`).
The MODs that use it are 112 / 113 / 114 / 116 / 117 / 121 / 122 / 317 / 335 / 346.
The test is `test_window_c6.py`.

#### 3.3.38 Rewriting the ability score panel is also shared through an integration API (`status_text`)

The ability score panel on the left of the screen is one string separated by line breaks, and the game passes it to `InstanTaleHUD.update_status_texts(self, instance, value)` to paint it (GAME.md §2.29).
Three MODs, the currency unit (130), the combined value of equipment (333), and the date line (345), hooked the same function on their own and replaced `value` in turn, and decided the overlap order with `before` / `after` in `mod.json`.
`instantale_modloader/status_text.py` makes a single hook, and a MOD passes only a function that takes a string and returns one.
The order is decided by `order`.

```python
status_text.on(owner, ctx, fn, order=0, after=None, write=write)    # inside apply()
fn(text, app) -> None    # as is (on to the next MOD)
             -> str      # replace it with this string (the next MOD sees this string)
after(call)              # after painting (after orig returned)
status_text.repaint(app)     # repaint with the current status_texts (runs all the rewrites)
status_text.off(owner)
```

| `call` of `after` | Contents |
|---|---|
| `call.obj` | The HUD |
| `call.app` | The running app |
| `call.value` | The original string the game passed |
| `call.text` | The string passed to `orig` after going through all the `fn` |
| `call.status_label` | The label of the panel (`status_label` of the HUD). None if unreadable |
| `call.result` | The return value of `orig` |

| Rule | Reason |
|---|---|
| `fn` runs in ascending `order`. With the same `order`, newest registration first. `after` runs in the reverse order | The order among the same `order` is the same as the order from the outside from when each MOD hooked on its own |
| `fn` is the only place where `value` may be replaced, and it has the same form `fn(text, app)` as `text_filters` in §3.3.31 | Rewrites are applied in turn in one place in the integration API |
| Exceptions in `fn` and `after` are caught and logged, and processing continues as if that MOD had done nothing | One fault must not stop the panel from being painted |
| A `value` that is not a string (a call before it is built, for example) is also passed to `fn` | `fn` checks it on its side |
| If the original string still remains in the label after `orig`, the rewritten string is put directly into the label (only when the label is the same as the original string) | A provision for builds that do not use `value` (130 and 345 each had it on their own) |
| The wrapper is installed when the first MOD registered is applied (the same as `hud`) | |
| When only the answer of a rewrite changes (the equipment was changed or days advanced), call `repaint(app)` | `status_texts` calls `update_status_texts` only when its contents change (GAME.md §2.13) |

`repaint` does nothing if any of the HUD, the string, or the function cannot be read (True if it repainted).
The MODs that use it are 130 / 333 / 345.
The test is `test_window_c6.py`.

#### 3.3.39 Before and after the two-column inventory screen are also shared through an integration API (`twin_windows`)

Besides a shop's trade, the two-column screen is used by the handover (402), the storage (330), and the buying of stolen goods (336), which MODs open with the same function.
A MOD that tidies the belongings before it opens, a MOD that aligns its backup copy when an item moves, and a MOD that cleans up when it closes each hooked the same function on their own.
There are two paths for closing (`close_shopping_window_process` of the button, and `turnoff_window_visibility` when the outside is pressed. GAME.md §2.13.1.3), and three MODs separately copied the procedure for the outside press of checking on the next frame whether the screen had disappeared.
`instantale_modloader/twin_windows.py` makes a single hook.

```python
twin_windows.on(owner, ctx, (twin_windows.OPEN,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.SHOWN,), after=fn, write=write)   # right before the screen is drawn for the first time
twin_windows.on(owner, ctx, (twin_windows.MOVE,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.CLOSE, twin_windows.HIDDEN), after=fn, write=write)   # after closing, by button or by the outside
twin_windows.is_open(app, popup=False)      # whether the two-column screen is visible
```

| Kind | Hooked function | `call.obj` | `call.app` | Attributes added to `call` (all read before `orig`. None if unreadable) |
|---|---|---|---|---|
| `OPEN` | `InstantaleApp.toggle_twin_inventory_window` | app | app | `left` / `right` (the owners of the left and right), `label_text` (the heading on the left), and `situation` (the scene name. A shop is `"shop"`) |
| `SHOWN` | (the `OPEN` wrapper watches for it) | the HUD | app | Same as `OPEN` |
| `MOVE` | `InventoryItem.change_inventory` | the item widget | `ui.find_app()` | `widget` (= `call.obj`), `item` (the item inside the widget), `old_inventory` (`self.inventory` before the move), and `new_inventory` (the argument) |
| `CLOSE` | `InstantaleApp.close_shopping_window_process` | app | app | |
| `BACKDROP` | `InstanTaleHUD.turnoff_window_visibility` | the HUD | `ui.find_app()` | `target` (the second argument. The display dict of the screen to hide) and `twin` (whether `target` is the dict of the two-column screen) |
| `HIDDEN` | (called by the `BACKDROP` wrapper on the next frame) | the HUD | `ui.find_app()` | Same as `BACKDROP` |

`enter` / `leave` are not accepted.

| Rule | Reason |
|---|---|
| The arguments of `OPEN` come either by position or by keyword. They are read with `frames.arg`, and the way they were passed is handed on to `orig` as is | The game's lambda that opens a shop passes them by keyword (VERIFICATION.md §3.76) |
| A MOD that lays its own screen over the two-column screen opens it in the `after` of `SHOWN`. From before the `orig` of `OPEN`, the API watches the display dict (`hud.visible_twin_inventory_data`), and when `TorF` is set, `SHOWN` comes once, right before drawing (`Clock.schedule_once(fn, -1)`) | In the `after` of `OPEN`, the screen is not necessarily visible yet (when 405 holds `orig`, it is seconds away). If a MOD checks from the next frame on, the game's screen is drawn alone first and flickers |
| `SHOWN` does not promise that the items have been laid out. It does not come if the HUD cannot be found or watched | A MOD that must not fail to open also checks `is_open` on its own |
| A MOD that aligns the handover of items compares `call.old_inventory` and `call.new_inventory` in the `after` of `MOVE` | `orig` rewrites `self.inventory` to the destination, so the value before the move can be read only before `orig` |
| `HIDDEN` is the signal that the screen was closed by pressing the outside. On the frame after the `orig` of `BACKDROP` returns, it comes once if the two-column screen (`hud.visible_twin_inventory_data['TorF']`) has disappeared. There is no `orig`, so it is received in `after` | Right after hiding, the display dict has not been rewritten yet. When the outside is pressed, `close_shopping_window_process` is not called, and the HUD's cleanup does not pass through a MOD's wrapper on a HUD built before injection. This is the only path through which the closing can be picked up (GAME.md §2.13.1.3) |
| `HIDDEN` also comes when what was hidden was another screen, as long as the two-column screen is not visible. It does not come if the app cannot be found | Tell them apart with `call.twin` |
| Closing is not merged into one. A MOD that picks up both paths registers with both `CLOSE` and `HIDDEN` | When closed with the button, some MODs clean up before `orig` (330) and some after (107 / 402 / 405), and merging would change the timing |
| The wrapper is installed at the position where the first MOD registered is applied (not outermost) | `405_`, which hooks `OPEN` on its own, comes earlier than the MODs that use the API in the application order, so it stays inside this wrapper, and the timing of the before and after handlers is the same as before. Installed outside, it would be outside the direct wrappers of the probe MODs, and the values the probes see would change |

`is_open(app, popup=True)` also returns True when the game's open marker (`app.is_popup_window_opened`) is set.
The marker is lowered by the HUD's cleanup, so it stays set after the screen disappears and before the cleanup.

Forms that do not fit the integration API are hooked by MODs on their own.
`405_`, which holds the `orig` of `OPEN` and calls `orig` again with the same arguments after the inspection is done, is one such case (it changes the return value and the timing of `orig`).
Functions other than the two-column screen (`InstanTaleHUD.toggle_twin_inventory_visibility` (333) and `InstantaleApp.on_close_window` (336)) are also outside the integration API.
To receive items one at a time before they appear on screen, use `items.on_sight` (§3.3.40), and the part for the two-column screen is carried by `OPEN` of this integration API.
The MODs that use it are 107 / 152 / 312 / 330 / 333 / 336 / 402 / 405 / 930.
The test is `test_window_c8.py`.

#### 3.3.40 The scenes where an item is born or appears on screen are also shared through an integration API (`items`)

Eight MODs each hooked on their own the entrances where the game makes items (the three entrances for generation, `Item.__init__`, the place where crafted items are put, and the master AI's item generation) and the places where items appear on screen (the inventory screen and the description box).
`instantale_modloader/items.py` makes a single hook, and a MOD passes its per-item processing.
The same module also has the components for reading and writing belongings (`to_dict` / `to_records` / `make_loose`, etc.).

```python
items.on_made(ctx, fn, owner=owner, sources=None, write=write)   # one item at a time when an item is born
items.on_sight(ctx, fn, owner=owner, wheres=None, write=write)   # one item at a time before an item appears on screen
items.on(owner, ctx, (items.DETAIL,), before=fn, after=fn)       # before and after the entrance itself (the form of §3.3.21)
fn(call)    # call.item / call.source (on_made), call.where / call.holder (on_sight), call.entry ...
items.off_made(owner) / items.off_sight(owner) / items.off(owner)
```

If `owner` is omitted, `on_made` / `on_sight` use `ctx.mod_name` (readable only inside `apply()`).
`sources` / `wheres` narrow down the origins and screens to receive (None means all. An unknown word raises `ValueError`).

| `call.source` (`on_made`) | When | Item passed |
|---|---|---|
| `generated` / `generated/dict` / `generated/ready_made` | After the `orig` of the three generation entrances | The items built during the entrance, and the items looked up from the return value and the keys of the belongings. When nested, once when the outermost entrance is left. The origin is the innermost entrance at which the item was built |
| `crafted` | Before the `orig` of `InstanTaleHUD.place_crafted_item` | The item in the argument (a provision for versions that do not pass through a generation entrance. If it also passes through an entrance, it comes twice) |
| `named` | After an `Item.__init__` outside the entrances | Items with the same name as the names (the newest 20) that the preceding `master_ai_item_generate` returned |

| `call.where` (`on_sight`) | When | `call.holder` |
|---|---|---|
| `window/left` / `window/right` | Before the two-column screen (`twin_windows.OPEN`) opens. All the items on the left, then the right | The owners of the left and right |
| `window/center` | Before the inventory screen (`toggle_center_inventory_window`) opens | The protagonist |
| `detail` | Before the description box (`ItemDetailBox.update_content`) is drawn | None |

`call.obtainer` of `on_made` is the owner in the arguments of the entrance (None for `crafted`, and the argument of `Item.__init__` for `named`), and `call.entry` is the call of the entrance (`gates.Call`).
A MOD that does not want to receive `generated/dict`, which rebuilds items when reconstructing from a save (410 / 411, which draw lots only for new items), passes only the origins it receives.
Items already in the save do not pass through a generation entrance, so a MOD that fixes them at the time they appear on screen (134 / 409) uses `on_sight`.

`items.on` is used for the before and after of the entrance itself, for cleanup that does not touch items (the size of the description box, and rearranging the crafting screen), for every call of `Item.__init__`, and for the form that changes a value only while `orig` runs (`enter` / `leave`).

| Kind | Hooked function | `call.obj` | `call.app` | Attributes added to `call` (read before `orig`) |
|---|---|---|---|---|
| `FROM_ITEM_DATA` / `FROM_DICT` / `FROM_READY_MADE` | `InstantaleApp.generate_item_from_item_data` / `generate_item_from_dict` / `generate_item_from_ready_made_data` | app | app | `source` and `obtainer`. In `after`, `made` (`[(item, origin)]`. Empty at an inner entrance of a nest) |
| `BUILD` | `Item.__init__` | the item being built | None | `item` (= `call.obj`) and `obtainer`. In `after`, `named` (True if it is a named item) |
| `PLACE_CRAFTED` | `InstanTaleHUD.place_crafted_item` | the HUD | the `app` of the HUD, or the running app | `item` (the item in the argument. The item inside if it is a widget) and `raw_item` |
| `MASTER_ITEM` | `master_ai_item_generate` (a function) | None | None | In `after`, `name` / `item_type` (the name and type of the returned item) |
| `CENTER` | `InstantaleApp.toggle_center_inventory_window` | app | app | `holder` (the protagonist) |
| `DETAIL` | `ItemDetailBox.update_content` | the description box | the running app | `item` (the item inside if it is a widget) and `raw_item` (as in the argument) |

| Rule | Reason |
|---|---|
| For per-item calls, all the items are passed to one registration before moving to the next. `on_made` is in oldest-registration-first order (the order of `after`), and `crafted` and `on_sight` are newest first (the order of `before`) | The same as when each MOD hooked on its own |
| Even if the processing of one item raises an exception, the remaining items, the other registrations, and `orig` are not stopped (logged, with a WARN to `write`) | One fault must not take item generation down with it |
| Before and after handlers change neither arguments nor return values. Fixing the contents of an item is fine | The item is the game's belonging itself |
| The loader installs the wrapper as the outermost layer after all MODs are applied | The shared hook for prices (`prices`. §5.9) hooks the same targets on its own, and the outermost position makes the point at which the MODs that split before and after depending on the application order (410 is inside, 134 / 405 / 409 / 411 are outside) write the same as before |
| It hooks only when some kind has a registration, and then it hooks all eight | `Item.__init__` is passed once per item when a save is loaded. The backup copy of items works as a pair of the entrances and `Item.__init__` |
| The two-column screen is carried by the `twin_windows.OPEN` integration API under the name `<owner>:sight` | The same function is not hooked by two wrappers |

The components for telling items apart are in the same module.

| Component | Contents |
|---|---|
| `items.unwrap(item)` | If a screen widget (an `InventoryItem` in the inventory panel) comes in, returns the item inside (`item_instance`). If it is not a widget, returns it as is |
| `items.RARITIES` | The six rarity levels of an item (`common` / `rare` / `magical` / `epic` / `legendary` / `mythic`, from lowest. GAME.md §2.13.2) |
| `items.ITEM_TYPES` | The vocabulary of pairs of `item_type` → `item_sub_type` to pass to `generate_item_from_item_data` (the same pairs as the game's schema for generating a lineup). A MOD that has an LLM write items has it choose from here (`312_` / `349_`). Passing the `item_detail` of an item makes it fail because the image embedding is not found (VERIFICATION.md §3.76) |
| `items.rarity_rank(value)` | The rank number of a rarity (`common` is 0, `mythic` is 5). `value` is a string or something that has `rarity` (a dict in save form, an `Item`, or a screen widget). 0 for an unknown word or if unreadable. The match is exact, and case and surrounding whitespace are not normalized |
| `items.shown_image(src)` | From the `image_src` of an item, the path of the image to show on screen. A custom screen that does not draw with the game's inventory widget (`InventoryItem`) passes through it to show the same image as the inventory (350 / 351 / 352). If nobody has registered, the answer is None, or the answer raised an exception, the value passed in is returned as is |
| `items.declare_shown_image(owner, fn)` | The side that changes the shown image places `fn(src)` (a path or None). One per owner, and if several are placed, the previous answer is passed to the next in the order placed. 128 places the same conversion as the wrapper of the inventory widget (swapping in the removed image and redrawing). The `image_src` of an item stays in the save as the path of the plain image, so a redraw can only be swapped in by the path passed to the drawing widget. The entries of a MOD that was turned off are removed by the cleanup of `durations.forget` |

Forms that do not fit the integration API are hooked by MODs on their own.
These are the forms that stop or call again the processing that makes a single item (`generate_item_in_shopping`) (340 / 405 / 410), and the layer that measures the description box (the `DETAIL` of 109 / 410. §3.3.21).
The MODs that use it are 124 / 128 / 134 / 152 / 405 / 409 / 410 / 411.
The test is `test_window_c7.py`.

##### Keys of item attributes (`attr_names` / `attr_key` / `attr_get` / `attr_set` / `attr_spelling` / `attr_is`)

The game writes the keys of an item's `attributes` in the language of the world.
In an English world they are `Attack` / `Defense` / `Buy Price` / `Sell Price` / `Heal` / `Fatigue` / `Skill`, and there is no Japanese key.
The spellings are the same as the translations of the source text in the game's translation table (`scripts.languages:tr`. GAME.md §2.29), so they can be looked up with `i18n.game(source text)` (§5.17).
MODs and the loader pass the source text (such as `攻撃力`, Attack), and read and write with the spelling the item has.

```python
items.attr_names("買価")                    # ("買価", "Buy Price", "buy price", "Buy price") (the English screen)
key = items.attr_key(attributes, "買価")      # the spelling the item has. None if none
value = items.attr_get(attributes, "攻撃力", 0)
written = items.attr_set(attributes, "攻撃力", 12)   # the spelling that was written
spelling = items.attr_spelling(attributes, "回復")  # the spelling attr_set writes (does not write to the dict)
items.attr_is("Heal", "回復")                        # whether that key is a spelling of the source key
```

| Function | Arguments | Return value |
|---|---|---|
| `items.attr_names(name)` | A source key | A tuple of spellings `(source text, the game's translation, the spellings of items.ATTR_SPELLINGS...)`. The same spelling is kept once. `(name,)` if it is not a string |
| `items.attr_key(attributes, name)` | The `attributes` dict of an item and a source key | The spelling in the dict. None if none, or if it is not a dict |
| `items.attr_get(attributes, name, default=None)` | Same as above | The value. `default` if there is no key or it is not a dict |
| `items.attr_set(attributes, name, value)` | Same as above, and the value to write | The spelling that was written. None, without writing, if it is not a dict |
| `items.attr_spelling(attributes, name)` | The `attributes` dict of an item and a source key | The spelling `attr_set` uses when it writes (the existing spelling if there is one, otherwise the one chosen by the rule below). Does not write to the dict. None if it is not a dict |
| `items.attr_is(key, name)` | One key of an item's dict and a source key | True if that key is one of the spellings of the source key (the same answer as `attr_key({key: None}, name) is not None`). False for an unhashable value |

| Rule | Reason |
|---|---|
| `attr_key` searches in this order: the source text, then the sequence of `attr_names` (exact match), then a match with case and surrounding whitespace normalized. For a normalized match, it is the first key in the dict's order | If the source text is present, nothing else is looked at, so for an item with Japanese keys the answer is the same as the previous `name in attributes`. A spelling such as `Buy price` that MODs have written is not treated as a separate key |
| `attr_set` writes to the spelling that exists and does not correct the spelling | Correcting the spelling would change how the game and the other MODs that read the same key read it |
| For an item with no such key, `attr_set` follows the way the other known keys in the dict are written: the source text if source text, `i18n.game(name)` if the game's translation, or the first of `ATTR_SPELLINGS` if one of its spellings. If undecided, `i18n.game(name)` | Adding a Japanese key to an English item makes the game not read that key. In a Japanese world, it writes to the source text |
| A MOD that writes after rebuilding the order (134 / 409 / 410) first gets only the spelling with `attr_spelling` | Before, it obtained the spelling by making `attr_set` write to a copy of the dict |
| A key whose translation has the same spelling as the source text is not used as the deciding factor for how to write | In some languages the translation is the same as the source text, as with `回復` in Traditional Chinese |
| The game's translation is looked up in the current language at every call (`i18n.override` has no effect) | Worlds are separated by language, and only a world in the screen language can be opened (GAME.md §2.12.3) |
| `ATTR_SPELLINGS` holds the spellings to accept besides the game's translation (the English spellings, the `recovery` / `fatigue burden` of the bundled English ready-made items, and the `stamina` / `HP change` / `stamina change` / `ailments` that 134 writes) | So that items with English keys are read when the screen language and the item language disagree, and also outside the game (without `scripts.languages`) |

The shared hook for prices (§5.9) and `equipment.loan_value` (the loan of §3.3.6) look for keys with this function.
The values of the public constants (`prices.BUY` / `prices.SELL` / `prices.ITEM_PRICE_KEYS` and `equipment.GAME_KEYS`) stay as the source text, and are passed to this function when read as item keys.
The tests are `test_item_attr_keys.py` and the "item language keys" part of `test_prices.py`.

#### 3.3.41 The first line of a conversation that a MOD starts is also shared through an integration API (`arrivals.opening`)

The MODs that speak to someone on arrival (300 / 339 / 911) set a flag right before a conversation starts, hooked `conversation_starter` on their own, and replaced the last message in `messages` with "the NPC spoke first".
Checking the partner was split three ways, by name, by id, and not at all, and the copies that did not check rewrote the first line of a different partner.
`instantale_modloader/arrivals.py` holds the reservation and the replacement.
The replacement rewrites an argument, so it has a dedicated entry instead of the before and after handlers of §3.3.21.
Who speaks on the same arrival is decided by `offer` / `winner` in §3.3.7.

```python
arrivals.install_opening(ctx, write)          # inside apply()
arrivals.opening(app, owner, npc_id, text_or_fn, ttl=60.0, keep_rest=False,
                 done=None, dropped=None, write=write)   # right before process_choice(ConversationStartManager, ...)
arrivals.cancel_opening(owner)                # the conversation could not be started
```

| Argument | Contents |
|---|---|
| `npc_id` | The id of the conversation partner. It replaces only when it equals the `character_instance.id` of the next `conversation_starter` |
| `text_or_fn` | The text to replace with. If it is a function, `fn(call)` is called at replacement time and the text it returns is used (if None or empty, nothing is replaced). `call.content` is the original text, and `call.lang` is the language of the wrapped `conversation_starter` module (decided the same way as `llm.Request.lang`) |
| `ttl` | The lifetime of the reservation (seconds). An expired reservation is discarded |
| `keep_rest` | If true, only the first line of the original text is replaced and the second and later lines are kept (the form of `300_`). By default the whole text is replaced |
| `done` | After the `orig` of the replaced conversation returns, `done(call)` (`call.result` is the return value, and `call.text` is the replaced text) |
| `dropped` | When a reservation is discarded without being used, `dropped(call)` (`call.reason` is `arrivals.DROP_STALE` / `DROP_PARTNER` / `DROP_REPLACED` / `DROP_MESSAGES`, and `call.partner` is the id of the conversation partner) |
| `write` | Where to write the replacement and the reason for discarding (the MOD's log) |

| Rule | Reason |
|---|---|
| The reservation is all cleared up by the next `conversation_starter` that comes, whether or not it is used | If the reservation of a conversation that did not start stayed, it would later rewrite an ordinary conversation with a different partner or with the same partner |
| The partner is checked by id. A reservation for the wrong partner, for a partner whose id cannot be read, or one that expired is discarded. If there are two reservations for the same partner, the newer one is used | Comparing by name would let a different person with the same name through |
| What is replaced is the `content` of the last message in the copy of `messages`. The conversation history the game holds is not touched | Rewriting the game's list would leave it in the history |
| A reservation by the same owner is replaced. `cancel_opening` does not call `dropped` | The reservation is one per owner |
| The loader installs one wrapper as the outermost layer after all MODs are applied | The prompt entry of `modnpc` and the text other MODs add to the same `messages[-1]` are added after the replacement (regardless of the application order) |
| Reserving when no wrapper is installed emits a WARN (the reservation is still made) | A MOD that reserves should call `install_opening` inside `apply()` |
| The same wrapper is also installed on the per-language prompt module (`scripts.llm.english.llm_manager:conversation_starter` for the English display) (`llm.language_targets`. §5.3). The return value of `install_opening` is `[OPENING_TARGET]` as before, and the targets installed per language are looked up with `arrivals.opening_language_targets()` | In the English display, the English `conversation_starter` is called and the Japanese one is not (GAME.md §2.12.3) |

The last message (user) of the English `conversation_starter` was a single `<Action: Talk>` line, the same shape as the Japanese single line `<行動: 話しかける>` (one request captured in the real game with the English display on 2026-12-07).
`keep_rest` splits the last message by line breaks and replaces only the first line, so it works the same regardless of language.
The language of the replacement text is decided by the MOD that reserves (`call.lang` if the text is passed as a function, `llm.prompt_language()` if reserved as a string).
Now that the English wrapper is installed, a MOD that reserves with a Japanese text puts the Japanese text into an English conversation under the English display.

The MODs that use it are 300 / 339 / 911.
The tests are `test_window_c5.py` and `test_llm_languages.py` (the English `conversation_starter`).

#### 3.3.42 Rewriting requests to the LLM is also shared through an integration API (`llm.on_request`)

`llm.wrap_outgoing` (§5.3) passes only the body string, and does not pass the request's name (`manager_name`) or its return type.
MODs that choose by the request's name and add a sentence to one of the messages, or add a field to the return type, hooked the send function on their own and copied how to read the arguments and how to dispatch by name.
`instantale_modloader/llm.py` hooks the send functions (`llm.MANAGER_SEND_TARGETS`) in one place only, and MODs register with it.

```python
def add_rule(req):                                   # before sending. req is an llm.Request
    return llm.edit_turn(req.message, lambda text: text.rstrip() + "\n\n" + RULE)

llm.on_request(OWNER, ctx, add_rule, managers=("referee_attack",),
               targets=llm.send_targets("llm_manager_battle"), after=fn2, write=write)
llm.off_request(OWNER)
```

| Argument | Contents |
|---|---|
| `fn(req)` | Before sending. If it returns a new sequence of messages (or puts it in `req.message`), that is sent. The return type goes in `req.structure`. If it returns None, nothing changes |
| `managers` | The names of the requests to apply to. None (all), one name, a collection of names, or `fn(manager_name) -> bool` |
| `targets` | The send functions to apply to (chosen with `send_targets(...)`). All if None. The Japanese name is treated as the name of a part, and it also applies to the same part of the per-language modules. If it is a name in `LANGUAGE_SEND_TARGETS`, only that language (§5.3, "per-language prompt modules") |
| `after(req)` | After `orig` returned (it does not come on an exception). `req.result` is the answer. The return value cannot be changed (at most, reading the contents of the answer or fixing it in place) |
| `write` | The MOD's log function. It writes the WARN when `fn` / `after` raises an exception |
| `late` | If True, it is called in the stage after all `fn` of registrations that are not `late` (1.24.0. §5.18, "Order of the rewriting stages") |

| `req` (`llm.Request`) | Contents |
|---|---|
| `manager_name` | The name of the request (the first argument of the send function). None if it is not a string |
| `message` | The messages to send. The next MOD sees the sequence the previous MOD rewrote |
| `structure` | The return type (the third argument of `send_request`). None for a `ns` request, and putting something in it emits a WARN and reverts it |
| `ns` | Whether it is `send_request_with_no_structure` |
| `target` | The hooked send function (one of `MANAGER_SEND_TARGETS` or `LANGUAGE_SEND_TARGETS`) |
| `provider` | The provider name taken from the owner of the send function |
| `result` | The return value of `orig` (read from `after`) |
| `memo` | A dict for passing values between before and after (use the owner's name as the key) |
| `app` | The running app (looked up when read) |
| `lang` | The language code of the body of this send's prompt. Usually the same as `send_lang`. `ja` when `borrowed`. Choose the text to add and the markers to look for by this language |
| `send_lang` | The language code of the sender (decided by the module of `target`. `ja` for the Japanese one, and `en` for `scripts.llm.english`). Decide the output language instruction by this language |
| `borrowed` | True for a request that a Japanese function sent through a language module's sender inside a `lend_senders` block (the body is Japanese. The section below) |
| `part` | The name of the part (the Japanese name of `target`. The name used when choosing with `targets=`) |

| Rule | Reason |
|---|---|
| `fn` is in newest-registration-first order and `after` is oldest first. The `fn` of `late` registrations come after the registrations that are not `late`, newest first | The same as the overlap when MODs hooked the send function on their own (§3.3.21). `late` is where MODs that used to rewrite in `wrap_outgoing` (inside the send function) move to |
| While `orig` is being called, `llm.current_request()` returns that `req` (1.24.0) | Rewrites of `wrap_outgoing` inside the send function can read the current request's language and name (§5.3) |
| The loader installs the wrapper as the outermost layer after all MODs are applied. The send functions are made later and the game rebuilds them, so how to apply is left to `watch_aliases` | After a rebuild, it hooks again in the order of registration, so this wrapper, installed later, stays outside |
| It applies once per request. If the send function is called again from inside the send function on the same thread, it passes through | A send function can pass through nested, under the language wrapper and an alias. The arguments rewritten on the outside are passed as they are to the second pass of a MOD that resends |
| Exceptions in `fn` / `after` are caught and logged, and processing continues as if that MOD had done nothing (the value `fn` put in is also reverted) | One fault must not take down the whole request |
| messages accepts only a list, and the return type accepts only a type (`type`). Other values emit a WARN and are reverted | If they were passed to the game's send function, it would crash in the middle of the request |
| Arguments are replaced to match the way they came (position or keyword) (`frames.replace_arg`) | The caller's way of passing is not assumed |
| There is one registration per owner. A registration whose ctx is no longer in use is not called | Same as §3.3.21 |
| It applies in local mode as well. A MOD that applies only to the cloud checks `llm.is_local_runtime()` inside `fn` | Every MOD that hooked on its own before also rewrote in local mode |
| It also applies to the send functions of the per-language modules. A MOD that adds or looks for Japanese text looks at `req.lang` and prepares text in that language | In the English display, the Japanese send function is not used (GAME.md §2.12.3). The language of the text to add and the text to look for is decided by the MOD |

`llm.send_targets(*modules, ns=None)` returns a tuple of the send functions from `MANAGER_SEND_TARGETS` chosen by part and by whether they have a structure.
`modules` is the tail of the module name of the part (`llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`), and all if omitted.
`ns` is both if None, only `send_request_with_no_structure` if True, and only `send_request` if False.
An unknown part name raises `ValueError`.
A MOD does not have to write the send function strings on its own.

##### Components for rewriting (`llm.edit_turn` / `llm.extend_structure`)

`llm.edit_turn(message, edit, *, role="system", last=False, unless=None)` returns a copy in which the body of one of the messages was rewritten by `edit` (None if nothing was rewritten).

```python
llm.edit_turn(message, rule)                                                     # append to the end of the first system message
llm.edit_turn(message, lambda text: text + NOTE, role="user", last=True, unless=MARK)   # append once to the last user message
```

| Argument | Contents |
|---|---|
| `edit(content)` | Receives the body (str) and returns a new body or None. If None, that message is skipped and the next candidate is tried |
| `role` | The role of the target message. If None, the role is not checked |
| `last` | If true, searches from the back |
| `unless` | If this string is contained in the body of any message, nothing is done (a mark so as not to add twice) |

| Rule | Reason |
|---|---|
| Only the first message for which `edit` returned a new body (the last message if `last`) is replaced | The form "insert right after a certain line, and look at the next message if that line is absent" can be written by having `edit` return None when the line is absent |
| It returns None if any of these holds: `message` is not a list, there is no target message, `edit` returned None for all of them, the returned body is the same as the original, or the `unless` mark is already present | So that the caller can tell that nothing was rewritten |
| If `edit` returns anything other than str and None, `TypeError` | A mistake in the caller's code |
| The game's lists and dicts are not rewritten (the list is shallow-copied, and only the one message to replace is copied as a dict) | The game sometimes reuses the same list, and rewriting it would pile up text with every request |

`llm.extend_structure(structure, fields, *, replace=False, name=None)` returns a child type (`__base__=structure`) with fields added to the return type (None if it cannot be added).

```python
child = llm.extend_structure(structure, {"expression": (str, Field(..., description="..."))})
```

| Argument | Contents |
|---|---|
| `fields` | `{"field name": type}` or `{"field name": (type, default or Field)}`. With only a type, the field is required |
| `replace` | If false (the default), None when a field name already in the original type comes in. If true, it overwrites (whether to carry over the original description and default is decided by the caller through Field) |
| `name` | The name of the child type. If omitted, the same name as the original type (so that the name shown in the schema text does not change) |

| Rule | Reason |
|---|---|
| The child type is a child of the original type | The game can ignore the added fields and read as is. The added fields appear in both the schema text and the grammar |
| For the same type and the same `fields` (compared with `repr`), the previously made child type is returned. The kept entries are the latest 64 pairs (`llm.EXTENDED_LIMIT`) | Some send functions (the battle referee) rebuild the return type with every request, and keeping one per type would pile up. Capping by count reuses constant types and drops rebuilt types from the oldest |
| None if the original type is not a pydantic type, `create_model` cannot be obtained, or creating it failed (the failure is left in the loader's log) | |

The function that removes the added fields from an answer and returns it to the original type is `talk_summary.restore(raw, structure, added)` (how to use `talk_summary` is in §3.3.16).

Forms that do not fit the integration API are hooked by MODs on their own.
They are the forms that call `orig` twice (resending with the original request if the added form fails), the forms that replace the answer itself (`talk_summary` and the theft judgment of `336_`), and the form that resends with a different request name and type (`153_`).
The MODs that use it are 136 / 334 / 336 / 339 / 342 / 347 / 401.
The test is `test_window_c9.py`.

#### 3.3.43 Adding a MOD's items to the box on the character panel is also shared through an integration API (`sheet_text`)

The skill box on the character panel is a box that `121_ui_character_sheet` added, and it does not exist in the character panel of the plain game.
The health status box is the game's own, and `121_` lists the names of the buffs in effect on its second line (`STATUS`).
If another MOD showed lines in that box by importing `121_`, it would create a dependency between MODs (§3.2.3).
`instantale_modloader/sheet_text.py` holds only a registry and hooks nothing.
The MOD that shows items registers, and the MOD that draws the character panel (`121_`) reads the registry every time it paints the panel.

```python
sheet_text.on(owner, ctx, fn, section=sheet_text.SKILLS, order=0, write=write)    # inside apply()
fn(app, character) -> None             # shows nothing
                   -> an entry / [entry, ...]
# entry = {"line": "格闘 ★1(21/60)",
#          "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33", …], "text": "the description text"}}
rows = sheet_text.entries(app, character, sheet_text.SKILLS)    # the drawing side. [{"owner", "line", "detail"}, ...]
sheet_text.off(owner)
```

| Field of an entry | Contents |
|---|---|
| `line` | The one line to add to the box. It goes after the skill names. If empty, the entry is not counted |
| `detail` | One description for when the mouse is placed over it (may be omitted). The same shape as `skill_details` of `121_`, `{"name", "effects", "text"}` |
| `detail["effects"]` | The effect lines. A string is normalized to `{"text": string}`, and a dict is passed with its other keys (`condition` / `tone` / `bullet`). An effect without `text` is dropped |

| Rule | Reason |
|---|---|
| `character` is the character shown on the character panel (not necessarily the protagonist). For a partner it does not want to show, `fn` returns None | The character panel draws the companion's panel in the same box. Which panel to show an entry on is decided by the MOD that shows entries |
| The order is ascending `order`, and with the same `order`, oldest registration first. Re-registration by the same owner replaces it and moves it to the back (`window_put`) | |
| An exception in `fn` is caught and left in `errors`, and that MOD is treated as having shown nothing. The WARN is once per owner (to `write` if there is one) | One fault must not stop the character panel from being painted. The panel is painted every time it is opened, so the same failure is not written every time |
| The `line` of a `STATUS` entry is only the name of the effect | Several entries share one line. The value and the description go in `detail` |
| Ailments are not placed in `STATUS`. `121_` reads them from `Character.status`, separates good from bad with `battle_effects.boons`, and lists them | The game holds them, so no MOD is needed to place them |
| The boxes are `SKILLS` and `STATUS`. An unknown box, an `fn` that is not a function, and an `order` that is not a number are rejected at registration | When a box is added, it is added together with the drawing side |

If the drawing MOD is not installed, the entries appear nowhere (the plain character panel has no skill box).
The MODs that use it are 353 (`SKILLS`) and 134 (`STATUS`), and the one that draws is 121.
The tests are `test_sheet_text.py` (the integration API) and `test_ui_character_sheet.py` (the drawing side).

#### 3.3.44 Passing a shop's circumstances to the trading screen is also shared through an integration API (`shop_info`)

How the shopkeeper responds, the days until the next restock, whether an item can be stolen, and which items this shop will not buy are each known only to one MOD.
The game's trading screen has no place to show them, so a MOD that makes a trading screen gathers them and shows them on one screen.
`instantale_modloader/shop_info.py` holds only a registry and hooks nothing.

```python
shop_info.provide(topic, owner, ctx, fn)     # the informing side. Inside apply()
shop_info.ask(topic, app, *args)             # the reading side. Asks the newest registration first; the first answer that is not None / None
shop_info.ask_all(topic, app, *args)         # the reading side. Asks the oldest registration first; a list joining all answers
shop_info.withdraw(topic, owner)
```

| Topic | Arguments of `fn` | Answer (None to stay out of it) | Informing MOD |
|---|---|---|---|
| `STANCE` | `app` | `{"tone": 1 good for the protagonist / 0 as usual / -1 bad, "label": name on the screen, "line": one sentence of the shopkeeper's reaction}` | 341 |
| `RESTOCK` | `app` | Days until the next restock (0 if past due) | 312 |
| `ACTIONS` | `app, widget` | Things other than buying `[{"key", "label", "confirm": confirmation text, "run": function to call}, ...]` | 336 (steal) |
| `REFUSAL` | `app, item` | A sentence saying why the protagonist's item cannot be sold to this shop | 336 (an item stolen from that shop) |

| Rule | Reason |
|---|---|
| `widget` is the item's widget on the game's trading screen (`InventoryItem`). `run()` is called on the main thread | Stealing moves the widget to keep the game's screen in step |
| If `run()` returns True, the informing side closes the game's trading screen. The reading side closes only its own screen | When a theft is noticed, the scene moves on to the guards. If both closed it, the cleanup would run twice |
| If `run()` returns text, the reading side shows it on its own screen | The game's story text is hidden behind the trading screen, so the result cannot be read until it is closed |
| Text is returned in the language of the screen | The translation table is in the `lang/` of the informing MOD |
| One registration per topic and owner. An exception from `fn` is caught and left in `errors`, and the MOD is taken to have stayed out of it | One MOD's defect does not keep the trading screen from opening |
| An unknown topic or an `fn` that is not a function is rejected at registration | When adding a topic, add it together with the reading side |

If no reading MOD is installed, the information appears nowhere.
The breakdown of an amount is a separate integration API, returned by `prices.breakdown` (§5.9).
The test is `test_shop_info.py`.

#### 3.3.45 Rumors of deeds without proof are also shared through an integration API (`rumors`)

When the evidence of an underworld job of `336_` is covered up, the protagonist is not wanted.
Rumors spread instead: `339_` moves how the town's faction regards the protagonist, and `317_` moves notoriety and reputation.
The spreading side does not know who listens, and the listening side does not branch on who spread it.
`instantale_modloader/rumors.py` holds only a registry and hooks nothing.

```python
rumors.listen(owner, ctx, heard, preview=None)       # the listening side. Inside apply()
heard(app, rumor) -> truthy if it was taken
preview(app, rumor) -> [(heading, value, tone), ...] / None (not taken)

rumors.spread(app, area_id, weight, what, by)        # the spreading side. A list of the owners that took it
rumors.preview(app, area_id, weight, what, by)       # the spreading side. Rows of what will happen / None (nobody takes it)
```

| Key of `rumor` | Contents |
|---|---|
| `area` | The id of the land where the rumor spreads (a string) |
| `weight` | The weight of the deed (an integer of 1 or more). On the same scale as the lawfulness that would have been lost if wanted |
| `what` | The name of the deed (a noun). Passed in the language of the prompts |
| `by` | The owner that spread it (for logs) |

| Rule | Reason |
|---|---|
| How much it counts is decided by the listening side | The scale and the lower limit are matters inside the listening MOD |
| `preview` changes nothing. A MOD that takes the rumor but has no row to show returns an empty list | It is asked many times to fill the screen before a job is taken. The spreading side tells an empty list from None to decide whether to write that rumors spread (`317_` returns an empty list) |
| The rows of `preview` are in the language of the screen. The tone is the same as in `rows` of `board` (§3.3.12) | The spreading side puts them as they are among the terms on the board |
| A rumor whose land is unknown, or whose weight is not an integer of 1 or more, is passed to nobody | With the setting where no lawfulness is lost (`UNDERWORLD_LOSS_PCT` is 0), no rumor spreads either |
| One registration per owner. A registration whose ctx is no longer in use is not counted. If `fn` raises an exception, the MOD is taken as not having received it (recorded in `errors`) | Same as `wanted` (§3.3.9) |

It is stored in an attribute of `sys` (`_instantale_rumors`).
The tests are `test_rumors.py` (the integration API), `test_crime_choices.py` (the spreading side), and `test_town_factions.py` and `test_reputation.py` (the listening side).

#### 3.3.46 Swapping a character's pictures for the outfit of the scene is also shared through an integration API (`outfits`)

`413_` swaps a character's pictures for battle outfit pictures only during quests and battles.
Conversation expressions are shown by `347_` and `404_`, both through `expressions.show` (§3.3.29).
The MOD that decides the outfit and the MODs that show expressions do not know each other, so the answer to "which outfit is this character wearing now" and the rules for where the pictures live sit in `instantale_modloader/outfits.py`.
It hooks nothing.

```python
outfits.offer(owner, ctx, fn)        # the deciding side. Inside apply()
fn(app, character folder) -> outfit name / None (usual clothes)

outfits.current(folder)              # the current outfit name / None
outfits.resolve(path)                # turn the game's path of a character picture into the path to show for the current outfit
outfits.dress(widget)                # swap a widget's picture for the current outfit's (main thread). The swapped or reread path / None
outfits.route(folder, base)          # the folder to look for expressions in and the usual face (used by expressions.show)
outfits.variant(outfit folder, "smile") # the expression picture in the outfit folder / None (usual face, a name not in the list, no file)
outfits.parse(path)                  # (character folder, outfit / None, expression / None, file name). None if not a character picture
outfits.owns(path, folder)           # whether the picture belongs to that character's folder (outfit and expression places included)
outfits.shows(path, folder)          # whether it is that character's outfit portrait or expression (used by expressions.show)
outfits.owners()                     # the owners of the registrations counted now
outfits.withdraw(owner)              # withdraw a registration
outfits.is_valid_name(name)          # whether the name is usable as an outfit name
```

The pictures live in a folder named after the outfit, under the portrait folder (`worlds/<world>/characters/<name>/`).

| File | Role |
|---|---|
| `<outfit>/reduced_color_image.png` | Portrait |
| `<outfit>/face_image.png` | Face (party list) |
| `<outfit>/expressions/<expression>.png` | Expressions. Same layout as the `expressions` place. A file whose name is in the current list is shown if it exists (`variant`) |

| Rule | Reason |
|---|---|
| The player places the pictures. Neither the loader nor a MOD draws them | There is no mechanism for drawing outfit pictures |
| Only files that exist are swapped. Without a face picture the face stays usual; without a portrait, portrait and expressions stay usual | A character with only some pictures prepared does not get empty widgets |
| For an expression the outfit lacks, the outfit's portrait is shown | Mixing in the usual clothes' expression would change the clothes every time the expression changes |
| With no registration at all, no function changes anything. The answer of `expressions.show` is the same as before | The behavior of a setup without an outfit-deciding MOD does not change |
| One registration per owner. Owners are asked in name order and the first outfit answered is used. A superseded ctx, an exception, an unusable name (`NAME_PATTERN`; `expressions` is not allowed) and an outfit without a folder are skipped | Same as `wanted` (§3.3.9). The answer is settled to one per character |
| The character data (`image_src`) is neither read nor written. Only the path of the widget's picture is looked at | Saved data is not changed. There is no need to follow the arguments of each function that puts a picture up |
| A widget is swapped only when the caller decides. There is no periodic processing | The places where pictures appear and the functions that put them up are fixed (GAME.md §2.5). The caller does not hook a function the game calls periodically either (`InstantaleApp.update_party_member`, every 0.1 s) |
| Expressions in an outfit folder are looked up without the mark (§3.3.29) or `source.json`. `show` and `resolve` use the same function (`variant`) | Outfit pictures are what the person who placed them decided. Expressions drawn by the drawing side and moved over with their folder (marked, with `source.json`) are shown too. With two ways of looking up, the conversation expression and the repaint at a switch would show different pictures |
| Only the form `worlds/<world>/characters/<name>` is read as a character folder. Folder and file names are compared case-insensitively | A world or character named `characters` is not misread |
| `show` treats only the outfit portrait and expressions as outfit pictures (`shows`) | A widget showing a picture another MOD placed under the character folder is left alone |
| An exception from a registered function or from `dress` is recorded once per owner, once for `dress` | They are called every time a picture is put up |
| `dress` rereads a picture that already matches if it was rewritten since it was last shown (`expressions.put`). The same goes for a widget showing the usual clothes | When an outfit picture is replaced during play, Kivy's image cache does not keep showing the old one |

The store is an attribute of `sys` (`_instantale_outfits`).
The test is `test_outfits.py`.

### 3.4 Targeting things that have not appeared yet (deferral and reapplication)

The game does not import `llama_cpp_runtime_completion` and `scripts.llm.llm_manager`
until the first LLM request.
Injection finishes before that, so if you write the naive way, none of the prompt-related hooks get installed.
`patch.py` absorbs this:

| Situation | Behavior |
|---|---|
| The module has not been imported | Deferred regardless of `required` (`defer wrap ...` is logged) |
| The module is in the middle of running its import (`__spec__._initializing`) | Deferred regardless of `required` |
| The owner's class does not exist yet in `__main__` | Deferred regardless of `required` (once it is built up, that is, once the real `InstantaleApp` exists, `required` applies) |
| The attribute does not exist (other than the above) | Follows `required` (it is a real mistake, so it is not hidden) |

A MOD that uses the contents of a module itself (a function, class, or constant) inside `apply()` must not check `sys.modules` and bail out on its own.
If it bails out on its own, it is not put on the deferral list, and in a setup where no other MOD has a deferral, it is never applied in that startup.
Use `patch.await_module(name, *needed attributes)` instead. If everything is in place it returns the module, and
if the module has not been imported, or the needed attribute is not there yet in the middle of loading, it adds a deferral just like the table above and returns None. If it is None, the MOD only has to return:

```python
functions = patch.await_module("scripts.functions", "get_npc_employ_price")
if functions is None:
    return          # the loader reapplies when it arrives
```

`100_` / `101_` / `103_` / `108_` / `123_` / `128_` take this form. If a module that has finished loading lacks the attribute, that is a real absence, so it returns the module without adding a deferral.
A class in `__main__` can be waited on with the same function (`patch.await_module("__main__", "FreeInputStart")`. `201_`).
For `__main__`, the period before it is built up (while there is no real `InstantaleApp`) is treated as in the middle of loading.

When a MOD handles "the name does not exist" on its own (for example, it does not hook if it is absent), it first asks `patch.still_loading(name)` whether loading is still in progress.
If it is in progress, a missing name only means it has not arrived yet. `144_` does not hook an image function that does not exist depending on the method, and only when the loaded method lacks the name
(if it tried to hook, it would be listed under "target not found" in the registry, and the GUI would show a warning that suspects a game update).

The second row is needed because "being listed" and "having its contents in place" are different things.
An import registers the module in `sys.modules` first and then runs its body,
so if injection happens in between, the module exists but the function is not there yet.
`__spec__._initializing` is True only while it is running,
so asking it separates "a typo" from "not arrived yet" without guessing.

The third row is needed separately because `__main__` has no `__spec__` (it is the startup script).
`__main__` (about 10,000 lines) is listed from the first line and builds up its classes from there.
If injection happens at the time the interpreter initializes, neither `World` nor `InstantaleApp` exists yet.
This is not a typo but a matter of order, and without deferral
`apply()` as a whole would fail with `AttributeError: module '__main__' has no attribute 'World'`.

> On the `__main__` side, only the owner is checked.
> If the leaf (`generate_character` of `World.generate_character`) does not exist,
> it is either a typo or removed by a game update, so it does not wait and follows `required`.
> The second row (known to be in the middle of running) may include leaves as well.

When there are deferrals, `boot()` starts a watcher thread, checks every 5 seconds, and redoes `boot()` once the target appears
(reapplication takes the same path as a manual re-injection, so wrappers do not overlap. The limit is 8 times / 1 hour).

How to tell whether it has arrived depends on what is being waited for:

| What is being waited for | How to tell |
|---|---|
| A module | Whether it is listed in `sys.modules` (`patch.pending_modules`) |
| The owner in `__main__`, or a module in the middle of its import | Whether `resolve()` now succeeds (`patch.owners_ready`). `__main__` is in `sys.modules` from the start, so looking there tells nothing. A module in the middle of running is not counted until it finishes (for `mod:func`, `resolve()` succeeds even without the leaf, and it would waste the reapplication limit) |

#### Withdrawing a deferral when it is known it will not come

The game imports only one send module of the selected provider (GAME.md §2.12),
so in a cloud run `llama_cpp_runtime_completion` is never imported.
The watcher thread checks `llm.is_cloud_runtime()` every 5 seconds, and when it finds that this is the case,
it moves the local-only deferrals to `skipped`, rewrites `status.json`, and ends.

| Registry kind | Meaning |
|---|---|
| `deferred` | Has not arrived yet. The watcher thread is waiting |
| `on_demand` | Addressed to a module that is imported only for the first time when a screen is opened (see "Things that do not arrive until a screen is opened" below). The watcher thread keeps waiting |
| `skipped` | Stopped waiting. The reason remains in detail (`not used with openai` / `gave up after 3600s`) |

`is_cloud_runtime()` is not the negation of `is_local_runtime()`.
Until the first LLM request both are False,
and deciding at that point would withdraw even the deferrals of a local run. Withdrawal happens only when "it turned out to be cloud".

The withdrawn ones are kept, not deleted (if the registry totals did not add up,
it would be impossible to trace where that MOD's hook went).
The GUI shows only the count in the status field, and since it is not a failure, it does not show it with ⚠.

> Without withdrawing, the GUI in a cloud run would keep showing "staged application in progress (14 not yet imported)",
> and a normal startup would look every time as if it had stopped partway.

#### Things that do not arrive until a screen is opened

Modules that the game imports for the first time when it opens a particular screen are listed in the loader's `ON_DEMAND_MODULES`
(currently `scripts.hud.hud_world_bulk` and `scripts.world_bulk_backend` of world bulk generation, which are loaded when Start / Resume (`開始` / `再開`) is pressed).
Which screen loads which module is knowledge about the game, so it is placed in one place in the loader instead of having each MOD declare it.

- Before the report and `status.json`, `boot()` moves the deferrals addressed here to `on_demand` in the registry (`patch_registry.mark_on_demand`)
- The watcher thread gives up on only the staged application at startup after `DEFERRED_TIMEOUT` (1 hour), and keeps watching the ones addressed here with no time limit. If they arrive, it reapplies
- The GUI counts them neither as "staged application in progress" nor with ⚠, and shows only "N hooks that apply when a screen is opened" in the status field. The re-read after injection (up to 2 minutes) does not wait for them either
- When the reapplication limit (8) is reached, they are moved to `skipped` together with the other deferrals

> Without the `on_demand` split, the two entries of `241_` would remain in `deferred`, and at every injection the GUI would show "staged application in progress (2 not yet imported)" for 2 minutes.
> The watcher thread gives up after 1 hour, so if bulk generation is started more than 1 hour after launch, `241_` is not applied.

**What the MOD side should do**: even if the target has not been imported, `apply()` may be written normally.
However, `apply()` runs at every reapplication,
so write it so that the result does not change however many times it runs (put initialization with side effects in `ctx.on_ready()`. §3.6).

### 3.5 Wrappers do not pile up on re-injection (generation management)

`boot()` rebuilds the loader by re-importing, but the functions inserted into the game remain.
`patch.py` assigns a generation ID to each boot and removes only the wrappers of other generations
(if it removed its own wrappers too, the fix would vanish the moment `200_` wraps `101_` within the same boot).

| Log | Meaning |
|---|---|
| `boot #N gen=xxxxxxxx` | The generation of this injection |
| `replacing a previous patch layer on ...` | The wrapper of the previous injection was removed (normal) |
| (this line does not appear) | A later MOD wrapped within the same boot, which means the earlier wrapper is kept |
| `dropped N layer(s) left by earlier injections: ...` | Removed wrappers of a previous generation that were not reapplied this time (MODs that were turned OFF, hidden, or failed in apply) |
| `N line(s) same as an earlier boot of this injection were not repeated` | The number of routine lines with the same text as an earlier boot (`wrapped` / `replacing` / `rebound` / `setting` / `applied` / the overlap list / INFO lines that MODs write with `ctx.log`) that were not written in a boot reapplied late. Look at the lines of the earlier boot. The current whole is `patches` in `status.json`. ERROR, WARN, UNRESOLVED, and deferrals (`defer`) are written every time |
| `replaced N patch layer(s) left by the earlier boot(s) of this injection` | The number of wrappers of the same injection's earlier boot(s) that a boot reapplied late replaced with its own (as reapplication is defined, so it is not written per target). When a wrapper of a previous injection is removed, `replacing a previous patch layer on ...` is written per target |

Reapplication removes a wrapper only when the current generation applied it to the same target.
So after finishing the application of all MODs, `boot()` restores the targets whose topmost layer still carries the mark of another generation (`patch.drop_stale_layers`).
The exception is the shared save hooks (`modnpc` / `modfacility` / `prices`), which stay even if all the MODs that use them are turned OFF.
Belongings placed in the world remain, so if only the shared hooks were removed, they would be written into the save at the next save.
However, if another MOD of the current generation wraps the same function (`save_game`, for example), `wrap` removes the wrappers of the previous generation all together, and the shared hooks vanish as well.
So the shared hooks that were installed in the previous generation are reinstalled by the loader as wrappers of the current generation before the MODs are applied (`_keep_save_gates`. The line is `raised the save gate(s) of the earlier boot again: ...`).
If they were reinstalled after the application, there would be about one second with no shared hooks, from the MOD that first wraps `save_game` (`129_`) to the MODs that install the shared hooks (`336_` / `330_`).
A boot reapplied late runs outside the main thread, so a save during that time may have the MODs' characters and facilities mixed in.
An `install` that a MOD calls after the reinstallation does nothing because it is the same generation (the shared hook stays one).
The wrapper of a shared hook keeps the log function from when it was installed in a closure, so the loader passes a relay for the log function (`patch.gate_writer`), and the component's `install` registers the MOD's log function each time it is called (`patch.note_gate_writer`). The lines of the shared hooks appear in the MOD's log.
The registries of durations, day wishes, and prices (§3.3.2 to §3.3.4) also `forget` the entries of MODs that did not become `ok` this time, at the same point.
The MOD buttons at the bottom left (§3.3.15) also have the registrations of old generations removed at the same point (`hudicons.settle()`).

`boot()` and `unload()` run one at a time under a lock placed in `sys`.
If you re-inject by hand in the middle of a delayed reapplication, two boots would overwrite each other's generation and registries, and the hooks would double.

`ctx.wrap` / `ctx.patch` pass the generation of the boot that created that ctx to `patch.wrap` / `patch.patch`.
If it differs from the current generation, they do not wrap (the line is `skip wrap ... from a superseded boot`), and the mark of the installed wrapper is also set to the caller's generation.
When the apply() of an old generation wraps late from an import watcher or another thread, the next boot may have switched the generation in the meantime.
If this wrapper were marked with the current generation, neither the `wrap` of the next boot nor `drop_stale_layers` would remove it, so the same MOD's wrapper would remain twice
(the exit of `343_` doubled, and SDXL drew with the LCM settings still applied. VERIFICATION.md §3.65).
A call that does not pass a generation (the loader's reapplication `patch.reapply`) wraps with the current generation.

Modules are also reloaded, and there are three kinds that are removed from `sys.modules` and imported again at every injection:
the loader itself, the entry of a MOD, and the components inside a MOD.

If the third is skipped and only the entry is reloaded, leaving the counterpart of `from . import panel`, the new entry calls the old component.
After fixing a split MOD and re-injecting, a function just added to the component raises `AttributeError`
(this happened with `116_`).
The code on the entry side is new, so reading the log makes it look as if it failed at the line that was supposed to be fixed.

### 3.6 One-time initialization (`ctx.on_ready`)

`apply()` is called many times within one process (on a manual re-injection, and on reapplication. Up to 8 times).
For merely applying patches, generation management collapses the result into one,
but initialization with side effects is repeated that many times (sweeping orphaned tracks / initializing state files / starting threads).

```python
def apply(ctx):
    @ctx.wrap("...")            # patches are applied inside apply()
    def hook(orig, *a, **kw):
        return orig(*a, **kw)

    ctx.on_ready(lambda: sweep_orphan_tracks(ctx))   # the sweep runs only once
```

| Item | Behavior |
|---|---|
| Number of runs | Once per process. It does not increase across re-injections and reapplications. If the next boot comes before it runs, only the one from the new generation runs |
| Thread | Via Kivy's `Clock`, which means the main thread (`boot()` runs on a remote thread) |
| Timing | After the application of all MODs has finished. It can be postponed with `delay=` |
| Exceptions | Caught and sent to the log (raising inside `Clock` would crash the game) |
| Key | By default "MOD name + function name". It can be set explicitly with `key=` |
| Return value | `True` if queued, `False` if it was already run and discarded |
| `force=True` | Ignores the mark and queues it again. For development (do not write it in a distributed MOD) |
| `reset_once("300_")` | Clears the mark from the loader side. Also for development. The side effects are not undone |

The mark is set when it is queued (not when it runs).
This is so that it is not queued twice if the next boot comes before it runs.
However, if it could not be put on the `Clock`, it has never run, so the mark is removed.
The meaning of the mark is "has run, or is certain to run".

When a queued job runs, it checks whether the generation at the time it was queued is still the current one (when re-injected during `delay=`, when a delayed reapplication ran, or when the MOD was removed).
If the generation has changed, it is not run. A function of an old generation is code from before the reload.
For the `on_ready` of the new generation, even if the mark exists, if it is "a reservation of an earlier generation that has not yet run", it is queued again (the line is `was still waiting from an earlier boot; queued again`).
An old reservation that was not queued again (the MOD was turned OFF, or the condition for queuing no longer holds) is removed together with its mark without running (`from an earlier boot skipped`).
If only the mark were looked at, with a fixed key only the function of the old generation would run later, and with a MOD that mixes the generation into the key both the old and the new generation would run.
A reservation that has not run keeps its key and generation in `sys` (for the same reason as the mark).

The "only once" mark is kept in `sys`
(re-injecting reloads the loader's module itself, so with a module variable the mark would vanish with it).
In an environment without `Clock` (offline checks), it is called synchronously on the spot.

#### 3.6.1 Notes on starting a watcher with `on_ready`

A re-injection does not start the watcher of the new version.
The mark stays in the process, so the second one is discarded, and a `Clock` reservation cannot be canceled even by `revert_all()`,
so the watcher of the old version keeps running (this happened with `211_`.
Even after injecting a version with added measurements, not one more log line appeared, and it was easy to misread this as "the game is outputting nothing").

For one-time initialization (sweeping, state files) this is as intended,
but things that should be swapped at every re-injection (watchers, measurements) need a different way of writing.
Pair starting the new version (mixing the generation into the key) with the old version stopping by itself:

```python
def apply(ctx):
    def start_poll():
        def poll(_dt):
            if ctx.superseded():
                return False                # a new injection has come = get off the Clock
            ...
            return True
        Clock.schedule_interval(poll, 1.0)

    ctx.on_ready(start_poll,                # mix the generation into the key (without it, the second and later are not queued)
                 key="213_probe_npc_memory:poll:{}".format(ctx.generation))
```

Your own threads are the same, in the form `while not ctx.superseded():`.
`force=True` can also queue it again, but it only ignores the mark and does not stop the old watcher (it runs twice).

##### Do not build the stop check on the MOD side

`ctx.superseded()` looks at two things:
whether the next boot ran on the same loader (`generation` changed), or
whether the loader itself was reloaded by a re-injection.
In the latter case, nobody updates the `_state` held by the old version any more,
so comparing generations alone would make it look "still active" forever (the only way to tell is by the contents of `sys.modules`).

In the form where a MOD puts its own flag in `__main__` or `sys` (as `206_` and `211_` had),
the second check is missed.
Generation management is a shared component of the loader (§3.2.3), so it is not rebuilt on the MOD side.

> There are two things that look similar but are different.
> `state["generation"]` of `118_` is a mark that "stops the continuation of a running batch display" and has nothing to do with injection.
> The worker of `311_` is correctly kept as a single one across generations (stopping it would lose the extractions in progress).
> Add `ctx.superseded()` only to what is running solely for its own generation.

##### During reapplication, the integration APIs keep calling the registrations of the previous generation

Reapplication (boot #2 and later) reruns the `apply()` of all MODs in order, which takes a few seconds.
During that time, for a MOD whose turn has not yet come, the only registrations are those of the previous generation's ctx.
If they were not called as stale, a load or a rebuild that came in the middle of the reapplication would pass that MOD by.
This is what happens when the world is read a few seconds after Start (`開始する`), and the processing after a load registered in `loads` did not run at all in that round (VERIFICATION.md §3.144).

So `instantale_modloader.alive(ctx)`, with which an integration API checks whether it may call a registration, also returns true for the previous generation's ctx until the application of the MODs finishes.

| Function | When it is true | Where it is used |
|---|---|---|
| `current(ctx)` | The ctx of the current generation (the inverse of `ctx.superseded()`) | Deciding whether to install a hook or a watcher (the registration of the `llm` watcher and the `on_request` hook) |
| `graced(ctx)` | The ctx of the previous generation, during reapplication | Where the order is decided |
| `alive(ctx)` | Either of the above | The check before an integration API calls a registration |

| Rule | Reason |
|---|---|
| When the same owner registers again, it is replaced by the new registration on the spot | One owner is not called twice |
| An owner that did not register again is no longer called at the end of the application of the MODs | The registrations of a MOD that was turned OFF do not remain |
| Only the one previous generation whose application of MODs finished is carried over | So that a generation that stopped partway, and the one before it (which may include the registrations of a MOD that was turned OFF), are not called back |
| When re-injection reloaded the loader itself, nothing is carried over | The generation of the old loader is not in the new loader's record |
| For integration APIs where the order decides the answer, a carried-over registration is placed on the "side whose turn has not yet come" (`window_entries` / `graced_last` / `gates.Gate.entries` / `choices.providers`) | Registering again moves it to the end, so even midway the order stays the application order |
| `ctx.superseded()` is not changed | MODs' watchers and threads get off at the start of the reapplication, as before |

What is called during the carry-over is the function that the previous generation's `apply()` made.
State that a MOD holds only in module variables is not handed to the new generation.
A MOD that keeps the result of a load in memory picks it up again with `loads.on(..., catch_up=True)`, as before.

A function that a MOD hooked directly with `ctx.wrap` is outside this mechanism.
From the time the previous generation's layer is peeled off until that MOD's turn comes, that MOD's hook does not exist.

### 3.7 Which MOD hooked where (the registry)

`patch_registry.py` holds "which MOD applied to which target".
The design deliberately stacks multiple MODs on the same target,
so this is to find unintended overlaps without following the log by eye.

#### 3.7.1 The report at the end of `boot()`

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

(A report produced by injecting right after startup, at the second stage of reapplication. GAME.md §1.7)

The `deferred` section is condensed into one line per module with a count and the MODs (the example above shows only the format).
The per-target lines were already emitted in the same boot at the time of deferral as `defer wrap <target> (<MOD>; <reason>)`.

The one `UNRESOLVED` entry above is not caused by a game update.
`334_` specified a function name that appeared on the stack as an attribute of the class,
and `enemy_turn_separate` was a function inside `battle` (GAME.md §2.10, "Breakdown of one turn").
When there are zero, the whole section is not shown.

| Section | Meaning | What to do |
|---|---|---|
| `overlapping targets` | Two or more MODs touch the same target | Often normal. Compare with the band order in §3.2.2 |
| `deferred` | The module has not been imported. It will be reapplied later (§3.4) | Just wait |
| `UNRESOLVED` | The module exists but the target does not | Suspect a game update first. Retake the names under `out/recon/`. If the recon version has not changed, suspect a wrong specification (a function inside a function, or a typo) |

`UNRESOLVED` also becomes an exception if `required=True`, but it is recorded before raising
(even if that MOD fails with `apply-error`, what was not found remains in the report).
Checking whether the target actually exists is more reliable in this environment than making MODs declare a version number.

#### 3.7.2 Queries from inside the process

```python
instantale_modloader.patches()      # {target: [MOD, ...]}
instantale_modloader.mod_patches()  # {MOD: [target, ...]} (reverse lookup)
instantale_modloader.conflicts()    # only the overlapping targets
instantale_modloader.status()       # all of the above in one call
```

The keys of `status()` are
`["mods"]` (`ok` / `no-entry` / `load-error` / `apply-error` / `no-apply` / `api-too-new` / `api-too-old`) /
`["manifests"]` / `["settings"]` / `["problems"]` /
`["patches"]` (`by_target` / `by_mod` / `conflicts` / `deferred` / `unresolved` / `counts` / `gates`) / `["api"]`.

Only MODs that called `ctx.wrap` themselves appear in `by_target` and `by_mod`.
A MOD that left its before and after handlers with a shared hook of an integration API (§3.3.21) is hidden behind the single entry that installed the hook.
Those appear in `["patches"]["gates"]`, per target and per name of the shared hook (oldest registration first).

```python
status()["patches"]["gates"]
# {"__main__:InstantaleApp.elapse_days": {"durations.days": ["316_...", "317_...", ...]}, ...}
```

The names listed are the owner names exactly as the MOD passed them at registration.
They are either the MOD's folder name, or `<folder name>:<purpose>` when one MOD split its registrations by purpose (such as `336_crime_overhaul:hunter`).
What a loader component registered on its own is listed under a name that is not a folder name (such as `(durations)`).
When counting per MOD, cut at the `:`.

The MODs affected when a game update changes a target are found by consulting both `by_target` and this `gates`.
The `signatures` of `drift` (§5.13) include both.
Only the integration APIs that use `gates.Gate` are listed
(`loads` / `durations.on_days` / `arrivals.on` / `quest_ends` / `saving` / `battles` / `shopping` / `stays` / `talks` / `hud` / `twin_windows` / `items`).
The registrants of integration APIs that have their own registry (`choices` / `prices` / `abilities` / `llm.on_request`, etc.) are not listed.

`format_report()` returns lines for humans to read, and `status()["patches"]` returns the data as it is
(it is not formatted here, so that the receiving side can decide the ordering and wording).

From inside `apply()`, use `ctx.patches()` (what is visible is only the MODs loaded before itself).

#### 3.7.3 `out/status.json` (the only point of contact with the outside of the game)

It is written at the end of `boot()`.
Reading this from outside the game is the only point of contact between the GUI and "the game that actually ran".
That injection succeeded and that MODs got in are separate matters,
and without reading this the GUI could not show "3 of 85 are `apply-error`".

Building a path that queries into the game would add one more injection,
so it is made to be written out from this side (one direction is enough, and it can be read even after the game has exited).
It is overwritten at every delayed reapplication, so the contents are those of the latest boot,
and it is treated separately from the log with no generation management (it is a file that represents "the current state", and history has no meaning).

It is written only once, at the end of boot,
so hooks installed after leaving `apply()` do not appear in this file.
A MOD like `001_crash_recorder` that "watches for the target to appear and calls `ctx.wrap` later"
calls `ctx.refresh_status()` at the moment the hook could be installed, to bring the file up to date.
It is not called inside `apply()` (writing at a stage when other MODs remain would only be overwritten at the end of boot).

### 3.8 Settings that can be changed from the GUI (`ctx.config`)

With the method of "rewriting a constant at the top of the `.py`", the setting is invisible from the GUI,
and updating the MOD erases the setting.

#### 3.8.1 Moving where values live outside the code

The MOD's code does not need to change at all.

```text
mods/300_event/mod.json    "settings" declares what can be changed
mods/300_event/event.py    EVENT_MODE = "conversation"   <- the default. Leave it as it is
settings/mod_settings.json only the chosen values
```

```json
"settings": {
  "EVENT_MODE": {"type": "choice", "values": ["conversation", "narration"],
                 "default": "conversation",
                 "label": {"ja": "イベントの出方", "en": "Event style"},
                 "note":  {"ja": "narration は情景描写に一言足すだけ", "en": "..."}},
  "COOLDOWN_VISITS": {"type": "int",   "default": 2, "min": 0, "max": 20},
  "CHANCE_OVERRIDE": {"type": "float", "default": null, "allow_null": true}
}
```

After loading a MOD and before calling `apply()`, the loader writes the chosen values into the module's globals.
Nested functions created inside `apply()` read the constants as module globals,
so in this order the new values reach code that uses the constants directly.

| Item | Contents |
|---|---|
| Supported types | `bool` / `int` / `float` / `str` / `choice` (plus `min` / `max` / `allow_null`) |
| An empty field in the GUI | "Unspecified" for `int` / `float`. For `str`, it is the value of an empty string (a setting such as "leave empty for the game's own" becomes possible) |
| Where it is kept | `settings/mod_settings.json`. It is not written inside `mods/` (that is the distributed files themselves) |
| What is written | Only values that differ from the default. If you return to the default, the entry is removed |
| Default values | Use the value of the game without MODs (a measured value such as 90 days on foot and 1000G for a carriage). Do not make a sentinel value such as `-1` meaning "as in the game" the default (the GUI shows only the number, so you cannot tell what it is now). The code holds the game's original value as a constant for comparison, and "disabled" is expressed by not touching an item whose setting equals the original value (the form of `314_`). A MOD installed with the defaults does not change the game for that item |
| Unreadable values | Fall back to the default (so that a broken settings file does not take down every MOD). It is left in the log |
| Declared but the code has no constant | Not written, with a warning (the same reason that `@patch` does not create new names) |
| Heading | An optional `"group"` (in the same form as `label`). The settings screen inserts a heading row where the heading changes, and groups consecutive items with the same heading into one section. Under a heading, item names may be shortened. In error messages, `config.full_label` shows it as `heading / name` |
| Display names of choices | An optional `"value_labels"` for `choice` (`{value: display name}`. The display name is in the same form as `label`). The field on the settings screen and "Default:" show the display name, and what is saved remains the value (converted back and forth with `config.choice_text` / `config.choice_value`). Display names for values not among the choices are dropped, and `check_mods.py` reports them. A value without a display name is shown as the value string |

#### 3.8.2 What to declare and what not to declare

Settings that are dicts or tuples are not declared.
Fitting them into one line of the GUI makes a "field for writing JSON by hand", which is harder to understand than editing the code directly.

However, if it is "a setting that affects the player's experience", the choice is to split it into a form that can be declared.
For the occurrence rate by facility, one dict called `CHANCE_BY_TYPE` was split into a `float` per type, such as
`CHANCE_INN` / `CHANCE_GUILD` / ..., and declared
(the facility type is the save's `facility_type` itself, and it is a closed set on the game side, so it does not grow without limit).
The table is rebuilt inside `apply()` (if built at the top level, the table of default values would be frozen).

#### 3.8.3 The default value is written in two places

This is accepted.
What is actually used is the constant in the code, and what the GUI uses for display is the `"default"` in `mod.json`
(the GUI is bound by the rule not to import a MOD's code, so it cannot read the constant).
If they drift apart, it becomes the form that is hardest to notice, "the GUI shows a default of 3 but it actually runs with 5",
so `check_mods.py` compares them with the AST and reports.

### 3.9 The loader API contract (`"api"`)

The `"api"` of `mod.json` is the number of the loader API that the MOD assumes.
`boot()` looks at this before loading the code and excludes MODs it cannot handle (possible because the declaration is in JSON).

| Situation | Behavior |
|---|---|
| Not written | Treated as `1` (`DEFAULT_API`) |
| Newer than the loader | Not loaded. `api-too-new` |
| Older than `MIN_API` | Not loaded. `api-too-old` |
| `ctx.api` | Lets the MOD look at the number (when a backward-compatibility branch is needed) |

It is kept separately from `__version__` (`__version__` is the version of the distribution, and a MOD does not necessarily break when it goes up).
`API` is a number raised only for changes that break compatibility, so it can be used for the check.

| Raise it | Do not raise it |
|---|---|
| Deleting or renaming a member of `ctx` | Adding a member to `ctx` |
| Changing the order or meaning of arguments | Adding an optional keyword argument |
| Changing a default value (`alias_scan` / `required`) | The log format and internal cleanups |
| Changing how the key of `on_ready` is derived | Updating only `__version__` |
| Changing the signature of `ui.Screen` | Adding functions and classes to loader modules such as `ui` / `frames` / `state` (`frames.field`, `state.WorldSettings`, `panels.Toggle`, etc.) |
| | Fixing a mistake in the contents (removed `in_shopping` from `ui.BUSY_FLAGS`, which is not lowered even after leaving a shop and so cannot be relied on. §2.3) |
| | Adding an integration API (a new integration API module, or adding a function, a kind constant, or an optional keyword argument to an existing one) |

#### What this number protects is only what has its usage written in this document

The range that external MOD authors may use (which is the range this contract protects) is the following four.

| Range | Where |
|---|---|
| The `ctx` passed to `apply(ctx)` | §3.1 / §3.6 / §3.8 / §3.11 |
| The keys of `mod.json` | §3.1 / §3.2 / §3.8 / §3.9 / §3.12 |
| The shared components of §5 (`ui` / `frames` / `llm` / `state` / `jobs` / `modnpc` / `modfacility` / `prices` / `sounds` / `imagegen` / `npcs` / `saves`) | §5 |
| Integration APIs whose usage is written (`durations` / `prices` / `combat` / `equipment` / `arrivals` / `loads` / `talk_affinity` / `talk_summary` / `ids` / `npcs` / `saves` / `wanted` / `guards` / `defeat` / `board` / `confinement` / `choices` / `hudicons` / `panels` / `quest_claims` / `quest_clients` / `holdings` / `save_lookup` / `shop_lineup` / `shop_info` / `rumors` / `quest_bands` / `value_limits` / `abilities` / `battle_effects` / `expressions` / `quest_ends` / `saving` / `quest_generation` / `text_filters` / `town_events` / `battles` / `shopping` / `stays` / `talks` / `hud` / `status_text` / `twin_windows` / `items`, and `on_request` / `send_targets` / `edit_turn` / `extend_structure` of `llm`) | §3.2.3 / §3.3 |

Everything else is internal and changes without notice.
This of course includes things whose names start with `_`, such as the `_defer_if_*` of `patch.py` and the `_order()` of `__init__.py`,
and the functions of `recon.py` and `patch_registry.py` are not included either (they are tools for investigation, not something a MOD's operation should rely on).

The range is fixed because a part that is known to be used from outside can no longer be fixed.
If it is not written how far the promise goes,
"I changed it because it was internal" and "it broke although I was using it" can both hold at the same time.

The situation differs from not making MODs declare the game's version.
The game's version cannot be obtained in a reliable form, and whether a dependency exists can be checked at run time (`UNRESOLVED` in the registry).
The loader API is the opposite: the version can be obtained reliably, but
a change in meaning cannot be caught with `hasattr` (a change such as altering the default of `alias_scan`
changes only the behavior without raising an exception).

#### Things to be removed in the next API (v2.0.0)

An API within the range of the promise is not removed right away even if the bundled MODs no longer use it (other people's MODs that call it would fail at load).
A replacement is provided and migration is encouraged, and removal is gathered into the version that raises `API` (v2.0.0).
When v2.0.0 is made, the rows of this table are removed and `MIN_API` is raised.

| To be removed | Replacement | While it remains | Date decided |
|---|---|---|---|
| `ui.refresh_choices_after_load(ctx, write, tries, interval)` | The integration API `choices` (`choices.provide`. §3.3.14) | It works as before. Every call writes a WARN to `modloader.log` (the name of the calling MOD and the migration target). The test is `tools/tests/test_ui_after_load.py` | 2026-10-06 |
| `choices.provide(presses=...)` (dispatches presses by the head of the mark) and the function that carries marks over (`record_marks` / `restore_marks`. Records buttons that carry a mark right before saving and reattaches them after a load) | The declarative API (`offer` / `screens` / `claim` and `on_press` of `choices.Choice`. §3.3.14) | It works as before. Every registration that passes `presses=` writes a WARN to `modloader.log` (the owner and the migration target). `check_mods.py` reports it as a `note` (§2.3) | 2026-10-21 |
| `choices.provide(trim=...)` (narrows the list after the `refresh` of all MODs) | `claim` (makes the screen only your own buttons) | Same as above | 2026-10-21 |
| `ui.Screen.prune_stale(buttons, labels)` (removes own buttons that lost their mark) | `choices.provide(labels=...)` (the integration API removes them at the start of a rebuild) | It works as before | 2026-10-21 |
| `modfacility.maintain_buttons(app)` / `modfacility.press(app, index)` (build and press a building's choices yourself) | The integration API builds them at every rebuild (§5.8) | Calling them rebuilds or presses on the spot | 2026-10-21 |
| `llm.text_limit(local_chars, path)` / `llm.runs_bundled_llm(path)` (cut the text to add only with the bundled llama.cpp) | Pass it without cutting (it fits in the bundled context length of 16384. §5.3, "Limit on text added to a request") | It works as before | 2026-10-31 |
| `--worlds` of `tools\rebalance_saved_bgm.py` (an argument pointing at the skeleton's `worlds` folder) | `--saves` (the target to write changed from the skeleton to the save's `savedata.json`) | It is read as the `saves` folder under the same parent, with a WARN. The test is `tools/tests/test_rebalance_saved_bgm.py` | 2026-11-19 |
| `ui.language()` (rounds every language but en to ja) | `i18n.locale()` for the screen language, and `i18n.context().world` for the language of words written to the save or the world's data (§5.17, "The language context") | Works as before. When called from a MOD's file, one WARN per MOD goes to `modloader.log` (the MOD's name and what to move to). The test is `tools/tests/test_i18n.py` | 2026-12-09 |
| `battle_effects.language()` (the same answer as `ui.language`) | The same | The same | 2026-12-09 |

#### Things to be changed in the next API (v2.0.0)

Changing a default value or behavior changes the behavior of other people's MODs that have not been rewritten.
Anything that is not causing trouble with its current behavior will be changed all together in the version that raises `API` (v2.0.0).

| What changes | Now | In v2.0.0 | Reason, and how it is handled until then | Date decided |
|---|---|---|---|---|
| The default of `safe` in `ctx.wrap` | `False` (an ordinary wrapper if not written. An exception in the hook escapes to the game) | `True` (a safe wrapper if not written. Write `safe=False` where you want an ordinary wrapper) | So that a failing MOD hook does not crash the game (§3.1.5). Making it the default would make failures harder to see, so it goes in together with a change that shows the failures of safe wrappers in the story text in debug mode. Until then, write `safe=True` on each wrapper. There is no trouble with ordinary wrappers right now, so adding it to the bundled MODs is not rushed before v2.0.0 either (as of 2026-11-03, about 150 wrappers do not specify `safe`) | 2026-11-03 |

### 3.10 Removing the patches (`unload`)

```powershell
python tools/injector.py --unload      # in the GUI, "Remove MODs" (`MOD を外す`)
```

It removes the patches without exiting the game (used for isolating the cause when a MOD is suspected).
The records for removal are kept in `sys`,
so removal works no matter how many times the loader has been reloaded between injection and now.

Restoring the attributes alone is not enough.
The duplicated bindings that were rebound when applying (copies from `from x import y`) still point at the wrapper,
and the paths called from there remain (the same range as when applying is rebound in the reverse direction. §4.1).

Before removal, the MODs' NPCs and facilities are removed from the world (`modnpc.purge` / `modfacility.purge`).
If only the shared save hooks vanish and these remain in the world, they are written into the save at the next save (facilities also into the world skeleton).
Removing them and unloading are done in succession on the main thread (Kivy's Clock).
Rewriting the world's dicts from the injection's remote thread may overlap with iteration on the main thread (§6.2).
Every 10 seconds that the main thread has not run it, the state of the main loop is checked.
If Kivy's `EventLoop` is running (`quit` is not set and `status` is `'started'`), the main thread is merely inside some other processing, so it does not do it on the spot and keeps waiting (doing it would rewrite the world at the same time as the main thread). The log shows the function the main thread is in now.
If the main loop has stopped (the game is shutting down), or it has not run after waiting 5 minutes, it aborts without unloading anything and leaves the failure in `bootstrap.log`. Even if the Clock calls it after the abort, it does not run.
The injection tool waits for the remote thread for only 30 seconds, so a longer wait shows "waiting for the unload to finish".
The registries of durations, day wishes, and prices (§3.3.2 to §3.3.4) are also emptied.

It does not return completely to the original state. What does not come back is
side effects that already happened in `on_ready`, values that a MOD wrote into the game's state itself, and
threads and Clock reservations that a MOD started.
To check with a game without MODs, restarting without injecting is the sure way.

### 3.11 Where to write (`out/` and `state/`)

There are three places in the distribution folder where writing is allowed. They are divided by role and are not mixed.

| Place | What goes in | If deleted |
|---|---|---|
| `settings/` | What the user configured (MOD settings, the GUI's memory, debug mode) | Returns to the defaults |
| `out/` | What MODs output (logs, recon artifacts, `status.json`) | Nothing happens |
| `state/` | Persistent data that MODs hold (a journey in progress, the origin of quests, NPC records) | The play is rolled back |

```python
log_path     = ctx.out_path("road_travel.log")     # a record that only needs to be traceable
journey_path = ctx.state_path("road_travel.json")  # data needed to continue
```

The decision is made by "what happens when it is deleted".

If `out/` served as both, the following problems would arise because the natures are opposite.
In a bug report you could not say "delete `out/` and reproduce it",
generation management would protect persistent data only through the caveat "the target is `*.log` only",
and something deleted as if it were a log would be the continuation of play.

The reason for keeping data in `state/` instead of writing it to the save is one of two.
Either it cannot be added without breaking the structure of the save (an NPC has a fixed sequence of 33 items. GAME.md §2.23),
or there is no guarantee that it survives a round trip even if added (whether `Quest` copies its own keys cannot be read).
Both are decisions made in order not to dirty the game's data,
and in exchange the responsibility for the storage place comes to this side (what a MOD adds, the MOD cleans up).

The data of people who played before the places were split is picked up by `ctx.state_path()`
(if it is not on the `state/` side and the same name exists in `out/`, it is moved once. It is not left in both).

> When reading data that another MOD holds, do not create the folder.
> `ctx.state_path()` creates the parent, so build the path with `os.path.join(ctx.state_dir, ...)`
> (so as not to leave an unused empty folder in the `state/` of someone who has the other MOD OFF).

A MOD that writes to `state/` declares its location in `"state"` of `mod.json` (relative to `state/`, separated by `/`).
The "Open state/" (`state/ を開く`) shown when right-clicking a MOD's row on the settings screen opens whichever of the entries written here exist.
The location is decided by a constant in the code and does not match the folder name (`320_guild_adventurer_recruit` uses `adventurer_recruit`), so the GUI does not guess.

```json
"state": ["town_factions_ledger", "town_factions"]
"state": ["musics/battle"]
"state": ["road_travel.json"]
```

Write only what the MOD itself owns. Do not write saved data of others that it only reads (`npc_profiles` of `403_`) or the loader's shared saved data (`modfacility`, `modnpc`, `choices`).
`check_mods.py` counts as problems a declaration that points outside, and any element, split on separators, whose name does not appear as a string in the MOD's source (a typo).

Among saved data held under a key of only the world name (`<world>.json`), what has the same lifetime as the save (what was learned from conversations with that protagonist, and that protagonist's total number of days) is declared as `"save"` in `"state_lifetime"`.
When a new protagonist is started, the loader also evacuates the saved data keyed only by that world's name (§5.4, "Evacuation when a new protagonist is started").
If not written, it is `"world"` (per-world settings. Not evacuated). Files keyed by the playthrough (`<world>×<protagonist>`) are evacuated even without a declaration.

```json
"state": ["npc_profiles"],
"state_lifetime": {"npc_profiles": "save"}
```

The loader does not look inside files keyed only by the world name, so it cannot tell from the name whether one is a setting (the currency unit of `130_`) or a record (the character profile of `311_`). That is why MODs are made to declare it.
`check_mods.py` counts as problems a name that is not in `"state"` and a value other than the fixed values (`save` / `world`).

#### 3.11.1 Write through `ctx.write_json()`, and read through `ctx.read_json()`

Do not write data that must be kept with `open(path, "w")`.
It truncates the file at the moment it is opened, so if the process dies partway through writing, the contents are broken at that moment.
A reader normally falls back to `{}` on broken JSON,
so it is overwritten at the next update without anyone noticing it vanished (for NPC memory, only one person's part would be written and everyone else would be gone).

The same rule applies on the reading side.
If you fall back to `{}` with a plain `open` and a broad `except`,
the distinction between "absent (first time, normal)" and "present but unreadable (a temporary lock, external damage)" disappears.
If the next write is made with the latter still fallen back,
even `write_json()`, which writes without breaking anything, would produce a near-empty master copy.
`ctx.read_json()` falls back to `default` without a record only in the former case, and in the latter it records and then falls back
(so that the loss can be traced afterwards).

It also reads UTF-8 with a BOM (`utf-8-sig`).
Saved data and settings can be fixed by hand, so an editor sometimes saves with a BOM, and if it could not be read the file would be rebuilt from `default` and overwritten (this happened with the saved data of `339_`).
The writing side does not add a BOM.
The same goes for reading the settings `mod_settings.json` and `loader.json`, `modtool.read_json` of the settings screen, and `config.json` and `load_order.json` of the GUI.

Writing is done in the following order.
Each time, write a temporary file with a different name next to it (`name.<mark>.tmp`), then write it out to disk with `flush` + `fsync`, then swap it in with `os.replace`.
If the temporary file's name were fixed, when two writers write to the same path at the same time, one's half-written file would end up as the master.
On Windows, a `PermissionError` while a reader has the master open is handled by retrying the swap a few times briefly.
Skipping the second step could, on a power loss, leave a state where "the swap was done but the contents are empty".

It does not raise exceptions (success or failure is returned as the return value).
It is called inside the game's threads, and involving the game is a bigger problem than failing to write.

| Situation | What to use |
|---|---|
| Data to keep (`state/`) | `ctx.write_json()` / `ctx.write_text()`, and read with `ctx.read_json()` |
| Appending to a log (`out/`) | `ctx.logger()` (§3.11.2). It only adds one line at a time, so it does not go through tmp→replace |
| The result of a GUI operation | Make it an exception (`config._save_settings_json` / `gui.write_order`). The GUI shows it in a dialog. If it only returned False, it would look as if it had been saved when it had not |

#### 3.11.2 Make a MOD's own log with `ctx.logger()`

```python
write = ctx.logger("quest_offer.log")                # [time] body
write = ctx.logger("bgm.log", tag="[BGMFIX]")        # [time] [BGMFIX] body
write = ctx.logger("item_detail.log", stamp=False)   # body only
```

| Argument | |
|---|---|
| `tag` | Inserted between the time and the body (pass it including its separator). Both a square-bracket form and a delimiter form are in use, and both are quoted in GAME.md / VERIFICATION_LOG.md as records from the real game. If the styles were unified, those quotations would stop matching the logs of the next play |
| `stamp` | Whether to add the time (default True) |
| `label` | The name shown in `modloader.log` when writing failed. The default is the MOD's folder name |
| `cap` | Cuts off writes from this function at this number of lines. For records from places called every frame. The count is held only for the period of `span` (by default it returns to 0 at every apply). Do not use it for things you want to keep counting across injections |
| `dedup` | Does not write if the body is the same as the previous one. One line appears only when the result changes. A conversation's LLM runs many times in one turn, so writing the result of injection every time would fill the log with the conversation. `cap` means "cut off at N lines", and this means "do not write until it changes" |
| `unrepeated` | Does not write if the body is the same as any body written before within this `span`. `dedup` compares only with the immediately preceding line. For routine lines such as a summary of settings. The memory is not cut off by count, so do not use it for records where a different body comes every time (for once per key, use `ctx.once`) |
| `cap_notice` | A line written only once in place of the first line beyond `cap` (a notice that "nothing more will be written"). The `tag` and time are added. It uses neither the `cap` quota nor the memory of `unrepeated`. By default nothing is written |
| `span` | The period for which the count of `cap`, the memory of `unrepeated`, and the previous body of `dedup` are held. The default `"apply"` is per function created (rebuilt at every apply). `"injection"` is for the whole injection (see the paragraph below). Other values emit a WARN to `modloader.log` and behave as `"apply"` |
| `span_key` | With `span="injection"`, a key for distinguishing calls when you want to count records of the same MOD and the same `name` separately. The default is None |

The order of the checks is `dedup` → `unrepeated` → `cap`.
Lines that were not written are not counted toward `cap`, so `cap=10, dedup=True` means "10 lines that changed".
What `dedup` and `unrepeated` compare is the body before the time and `tag` are added.

```python
summary = ctx.logger("my_mod.log", span="injection", unrepeated=True)   # a summary of settings. Not reordered by reapplication
note = ctx.logger("my_mod.log", cap=200, span="injection",
                  cap_notice="note: 200 行を超えたので以降は書かない")
```

`span="injection"` is needed because boot runs several times in one injection.
When a deferred target appears later, the loader runs boot again within the same injection to reapply (§3.4).
With the default `"apply"`, the function is rebuilt at every apply, so at every reapplication `cap` returns to full and the summary of settings is written again with the same text.
The memory of `"injection"` is kept in a module variable of the loader, under the key (MOD, `name`, `span_key`).
A boot reapplied late calls `boot()` of the same module, so the memory remains and uses the same memory as the functions made in the earlier boot.
When re-injected by hand, the loader is removed from `sys.modules` and reloaded, so the memory returns to empty and `cap` is counted again.
An injection is normally the boundary where the log generation advances (§1.5), so the summary is written once more at the top of the new log.
When generation advancing is turned off, after `--unload`, or when re-injecting into a game where the watcher was already running, the log continues, so the same line appears again in the same file.
For what you want to remember across injections, hold it in a container the MOD put in `sys` (`state.process_store`. §5.4).

It is used in place of the form in which a MOD counts `LOG_LIMIT` lines and the notice of the count on its own, and the form in which a set placed in `sys` remembers "the settings line written before".
The copies kept the count in `sys`, so not one line appeared in the new log after re-injecting by hand.

A warning shown only once is made with `ctx.warner()`
(the destination is `modloader.log`. What is happening is not an abnormality of the MOD but the game's side having a different shape than expected,
so the shared log is fine):

```python
warn_once = ctx.warner("party expand")
warn_once("no_hud", "HUD が見つからない")   # from the second time with the same key, nothing happens
```

When you want the destination to be the MOD's own log, use `ctx.once()`.
It is for records of "not found" and "could not apply" from places that are reached every frame or every turn:

```python
warn_once = ctx.once(write, prefix="WARN ")                 # write is the return value of ctx.logger
warn_once(("area", area_id), "cannot place the house in {}".format(area_id))   # separate the key and the body
note_once = ctx.once(write, limit=200)
note_once(line)                                             # if the body is omitted, the key itself is the body
warn_once.forget(("area", area_id))                         # when fixed, show it again next time. If no key is passed, all of them
```

| Argument | |
|---|---|
| `write` | The function that writes. It is called with one argument |
| `prefix` | A string attached as is before the body (pass it including the separating space) |
| `limit` | The upper limit on the number of remembered keys. When exceeded, all memory is discarded and remembered again. The default is unlimited |
| `store` | The set that holds the memory. The default is a new set (remembered only while this function is alive). To remember across injections, pass a set that the MOD put in `sys` |

The returned function returns True if it wrote, and False if the key was already remembered.
The key can be passed separately from the body, so even if the body contains a number that changes every time, it appears once per reason.
The key must be a hashable value (a string or a tuple).
The memory is set before writing.
If `write` raises, it is left in `modloader.log` and False is returned, and the memory is kept (so as not to try writing the unwritable line every time).
`fn.seen` is the memory set itself.
Unlike `ctx.logger(dedup=True)`, it does not overflow even if two kinds of lines come alternately.
It is used in place of the note_once / warn_once that MODs wrote with a `set` and `if key in noted`.

It does not raise an exception even if it cannot write. The lock is held inside, so a MOD that writes from another thread does not need to take one itself.

A record for counting later is `ctx.jsonl()`. It appends one JSON object per line to `out/`:

```python
record = ctx.jsonl("event_roll.jsonl")
record({"at": "...", "roll": 12, "target": 15})
```

`logger()` is text to read, and `jsonl()` is a table to count.
The measured results are read back by machines, so no styling (time, tag) is added.
It goes through `default=str`, so even if a value that cannot be made into JSON comes in, the whole line is not lost
(what a probe picks up is the game's raw values, and what will come is not fixed).
Like `*.log`, it is advanced by one generation at every injection (§1.5).

A MOD's log is kept separate from the loader's log (`ctx.log`)
(`modloader.log` is shared by all MODs, so mixing would mean reading everything else to follow one).

> If the log function is copied for each MOD, the format branches (there had been four kinds: with time, with tag, without time, and with lock).
> Anything that gets copied around becomes a shared component of the loader (§3.2.3).

### 3.12 A settings screen bundled with a MOD (`"tool"`)

The settings of §3.8 can declare only "values that fit on one line" (§3.8.2).
For settings such as choosing from a list of songs, or reading other saves to choose an NPC,
it is easier to understand if the MOD has its own screen.
When `"tool"` is declared in `mod.json`, `Settings…` (`設定…`) on the loader's settings screen opens the bundled screen for that MOD
instead of the declared settings dialog.

```json
"tool": {"entry": "tool.py",
         "label": {"ja": "戦闘BGMを選ぶ", "en": "Choose battle BGM"},
         "note":  {"ja": "…", "en": "…"}}
```

| Item | Contents |
|---|---|
| `entry` | A path relative to the MOD folder. Required (if absent, the whole declaration is ignored with a WARN) |
| `label` / `note` | For display. If only one language exists, the other is filled in from it (the same as `name`) |
| How it opens | `gui.py` starts `[sys.executable, <MOD>/tool.py]` as a separate process. `cwd` is the MOD folder |
| What is passed | Environment variables. `IML_ROOT` (the root of the distribution folder) / `IML_STATE_DIR` / `IML_GAME_DIR` (empty if unset) / `IML_MOD_SETTINGS` (the path of `mod_settings.json`) |
| Relation to `"settings"` | Both may be declared. However, `Settings…` opens the tool, so the declared settings are also handled on that screen (every tool writes to the same `mod_settings.json` with `modtool.save_settings`. It does not write to a file that exists but cannot be read. It goes through `config.load_store_for_write` inside, so a broken file is not mistaken for an empty one and the settings of other MODs are not erased) |
| The "Settings" column of the list | A ○/● is shown if `settings` or `tool` exists |

It is a separate process so that the GUI keeps its rule of "not importing MOD code" (the top of `gui.py`).
It is passed by environment variables so as not to bind the format of the tool's arguments.
A tool may be an ordinary tkinter script.

Direct launch (`python runtime/mods/322_battle_bgm/tool.py`) is also made possible.
When there are no environment variables, it builds the locations from its own position and `settings/gui.json`.

#### The infrastructure is in `tools\modtool.py`. A tool only passes `MOD_DIR`

Every tool does the same things first: decide the locations, read the settings, restore the window size,
borrow the color scheme, and write in a way that does not break at save time.
Copying this into six tools caused drift (the table of §3.2.3).

| What is needed | What to call |
|---|---|
| Locations | `modtool.locate(MOD_DIR)` → `(root, state_dir, game_dir)` |
| Names and defaults of settings | `modtool.defaults(MOD_DIR)` / `decls(MOD_DIR)` (`"settings"` in `mod.json` is the single source) |
| Reading and writing settings | `modtool.load_settings(root, MOD_DIR)` / `save_settings(root, MOD_DIR, values)` |
| Remembering the window | `modtool.restore_window(root, MOD_DIR, win)` / `save_window(root, MOD_DIR, win)` |
| Writing that does not break | `modtool.write_json(root, path, data)` |
| Reading | `modtool.read_json(path)` (a missing, broken, or non-dict file gives an empty dict) |
| Check before writing | `modtool.json_unreadable(path)` (true if the file exists but cannot be read as a dict. Do not write if true, so as not to write back on top of the contents that `read_json` returned as empty) |
| Color scheme and fonts | `modtool.setup_theme(win, root)` (the return value is the `gui` module. Others can borrow it too) |
| Saves on disk | `modtool.saves_module(mod_dir=MOD_DIR)` (= `instantale_modloader.saves`) |
| Previewing a song | `modtool.preview_bar(parent, pick)` (a row with ▶ Play (`試聴`) / ■ Stop (`停止`). `pick()` returns `(absolute path, name)`. Playback uses Windows MCI and plays mp3 and wav. Only one song plays at a time, so one per window) |
| The declared-settings screen (window, title, frame of the bottom area) | `modtool.SettingsWindow(MOD_DIR, geometry=, minsize=, subtitle=)`. Put the contents in `win.outer`, and build input fields from the declarations with `win.form(parent, keys)`. Finish with `win.finish(get_values, set_values)` |
| Getting settings in and out, and the bottom area (reset to defaults, save, close, and the unsaved-changes confirmation) | `modtool.SettingsFooter` (made by `win.finish`. Tools that build the window themselves use it directly). Items not placed on the screen are saved with the values in the file. Add your own saved items with `before_save` / `after_save` / `extra_dirty` |
| Input fields built from declarations, and a vertically scrolling frame | `modtool.Form(parent, decls, note_of)` / `scrollable(parent)` |
| A page that reads the backup copies of `state\` | `modtool.RecordsPage(notebook, window, state_dir, dirname, describe)` / `state_files(state_dir, dirname)` |
| Colors of a text field (`tk.Text`) | `modtool.text_style(theme)` (`win.text_style()`) |
| Confirming unsaved changes when closing or switching | `modtool.close_window(win, root, MOD_DIR, dirty, save)` / `confirm_unsaved(win, dirty, save, question)` (`save()` returns true if saving succeeded) |

`modtool` holds no state (`MOD_DIR` is an argument every time).
An offline check loads several `tool.py` files in one process, so if it held state the second would use the first one's location.

The code to write at the top of a tool is as follows:

```python
MOD_DIR = os.path.dirname(os.path.abspath(__file__))
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # stop at the first candidate found (adding both to the front would put the one three levels up before IML_ROOT)
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402
```

The fallback three levels up cannot be omitted.
Both the case where `IML_ROOT` points at a place with no `tools\` (offline checks pass a temporary folder with only `runtime\`) and
direct launch without environment variables go through here.
The reason `_IML_ROOT` is not added to the candidates when empty is that `os.path.join("", "tools")` becomes the relative `"tools"`,
and since `cwd` is the MOD folder, if the MOD itself has a `tools\` it would be read by mistake.

`modtool.py` goes into the distribution through the allowlist of `make_dist.bat`, which lists file names.
When adding a new file to `tools\`, add one word there.
If forgotten, the local checks and CI stay green, and only in the distribution zip does `Settings…` open nothing.

#### After touching the foundation, open the screens with `tools\check_tool_screens.py`

```
python tools/check_tool_screens.py              open and photograph (both python and pythonw)
python tools/check_tool_screens.py --window     round trip of the window memory (maximize, close, reopen)
python tools/check_tool_screens.py --only 322   only the MODs whose name contains 322
```

Touching `modtool.py` or `instantale_modloader.saves` affects all ten screens, but
the checks in `tools\tests\` do not go through this path:

- It starts as a separate process and receives only environment variables. It does not go through `import`
- The loader in the distribution runs under `pythonw`. `sys.stderr` is `None`, so
  if there is a path that writes to it, it exits without any response (no traceback appears anywhere). That is why both are tried
- There is a way of breaking where the window is built but its contents are empty

The targets are the MODs that `discover()` returned as declaring `"tool"` (§1.3).
There is nothing to add when tools increase.
Screenshots go to `out\tool_screens\` (they may be deleted).

What the machine judges goes only as far as "did it appear, did it not crash, do the dimensions not break",
and whether the contents are filled in and not distorted is checked by looking at the screenshots.
It is not placed in `tools\tests\test_*.py` because that is
a namespace that is "no game needed, short, and run entirely by CI", while this needs a display,
takes several minutes, and `--window` writes the real `settings\gui.json` (it is saved and restored).

> `131_sharp_portrait` is under the same contract, and holds the batch re-cutting of the faces of existing NPCs on this screen (its settings are also handled there).

#### 3.12.1 Making settings two-level (all worlds and per world)

For settings that should hold a different value per world, keep the declaration in `mod.json` (§3.8)
and add one more level to the bundled screen (`tool.py`).
The declared values are the all-world settings shared by every world, and the "Per World" (`ワールド個別設定`) tab on the screen is an override for that world only.

| Level | Range of effect | Where it is kept |
|---|---|---|
| All-world settings (`一括設定`, All Worlds) | Every world | `settings\mod_settings.json` (the same as other MODs) |
| Per-world settings (`ワールド個別設定`, Per World) | That world only | `state\<MOD-specific name>\<world name>.json` (`state.WorldStore`. §3.11) |
| What has the same lifetime as the save (buildings, contracts, ledgers) | That protagonist in that world only | `state\<MOD-specific name>\<world name×protagonist name>.json` (`state.playthrough_key`. §5.4) |

- The per-world saved data holds only the items that differ from the all-world settings.
  If everything is the same, the file is deleted.
  When the all-world settings are changed later, items that were not touched are not fixed to old values
- The world is identified by `state.world_key(app)`.
  It is neither the folder name nor the file name of the save (§3.11 and GAME.md §2.7)
- Do not fix the all-world settings outside the module (in `sys` and so on).
  The loader recreates the module at every injection (`module_from_spec` → injecting the settings → `apply`),
  so the declared values exist only in that module's globals
- The layering is done by the MOD at its own exit.
  It checks whether the world changed, and rereads the saved data only when it did
  (`130_` is called from `tr`, so when nothing changed it exits after one dict lookup)
- When layering inside the game, `state.WorldSettings` (§5.4) takes care of rereading, type checking, and applying together

This form is the same in four MODs: `324_place_bgm` (songs), `130_currency_unit` (the currency notation), `314_area_move_custom` (days, fares, wording), and
`332_training_custom` (the price and duration at the training hall).

The screens of `130_`, `314_`, and `332_training_custom` are declaration-driven and have no MOD-specific code
(they read only `name` / `description` / `settings` of `mod.json`),
so the body of the screen is placed in `world_settings_main(MOD_DIR)` of `tools\modtool.py`.
The three `tool.py` files are shims that only call it, and
write nothing other than `__file__`.
The three are the same file, and `tools\tests\test_world_settings_tool.py` checks their identity
with `filecmp`, and `test_modtool.py` checks the contents.

Next time one is needed, do not copy `tool.py`; put in one shim and call `world_settings_main`.

When a view-only tab is needed in addition to the two levels of settings, pass a function that adds a tab to `build_world_settings_window(MOD_DIR, extra_tabs=function)`
(`function(tabs, root_dir)`). The window, saving, and how the world is chosen stay shared, and the MOD writes only its own tab.
`128_item_image_variety` uses it for the image list (`tools\tests\test_item_image_tool.py`).

For an item whose one-line value you want to edit in a table, pass `build_world_settings_window(MOD_DIR, editors={setting name: function})`.
The widget that `function(parent, StringVar)` returns is placed in place of the input field. The value stays the string of the `StringVar`, so the saving and diff of the two levels keep working.
The calendar of `345_date_display` uses it (the days in a year, the number of months, and one row of `MONTHS` is edited in the per-month table).

A shim is not enough when the items take the shape of a table. `331_facility_investment` has 23 items, 6 types × 3 items plus 5 common ones,
and listing them in one column would be unreadable, so it has its own screen with the types as rows and the items as columns (`tool.py`).
It borrows the foundation (locations, declarations, reading and writing, window memory, color scheme, and the `Form` for the input fields of common items) from `modtool`,
and what was copied is only the assembly of the table. It does not show a stage the game itself does not read (there is no per-world tab).
The folder name of the saved data under `state\` is decided by `modtool.state_dirname(MOD_DIR)` (the name without the number),
so the MOD side has nothing to write.

---

## 4. Constraints of the Nuitka environment

### 4.1 What works and what does not

**Works**: `mod.func = new` (even compiled code looks up globals through the module dict) /
`Cls.method = new` (Nuitka's classes are ordinary `type`).

**Does not work, or needs care**:

- Bindings duplicated into other modules by `from x import y`.
  `patch()` / `wrap()` have `alias_scan=True` by default,
  and they scan for globals that point at the same object and rebind them.
  Without this, "`x.y` was fixed but the old one keeps being called" happens
  (Kivy's `wm_pen` / `wm_touch` are real examples, and in both the fix is called from the duplicated binding side)
- A call resolved locally inside a single compiled function is unreachable.
  Replace the calling function itself

The range searched for rebinding is narrowed (the default is the game's own modules plus the top-level package the same as the target).
The distribution contains about 4,200 modules, so scanning all of them
would pile up cost (there are up to 8 reapplications) and
would also rebind unrelated names that merely point at the same object.
The top level of the target is added for patches that aim at something other than the game
(the duplicated bindings of `kivy.input.providers.wm_common` are inside kivy).
When you want to scan everything, specify `alias_scan="all"` explicitly.
The scan copies the names first with `patch.loaded_modules` and fetches only the modules in range (§2.3).

### 4.2 Do not use identity comparison in tests

`alias_scan` rebinds variables that point at an old wrapper,
so it can rebind even the `__main__` globals that the test itself holds
(`__main__` is in `GAME_TOPLEVEL`, and when run directly, `__main__` is the test itself).
`Cls.method is not before` does not hold. What should be checked is the number of links in the chain and the call result.

### 4.3 Do not derive test classes from global names

When run directly, `sys.modules['__main__']` is the test itself,
so `main.InstantaleApp = app_cls` rewrites the test's global name.
If you write `type("InstantaleApp", (InstantaleApp,), {})`, the second and later times derive from the previously derived class
(hooks from the previous test pile up, and the same processing runs many times).
Keep the base classes in a table such as `BASES`.

---

## 5. Shared components

What was confirmed in the real game about "how the game works" is gathered here.
Do not rewrite the same finding in each MOD (one side goes stale, and
eight cases of omitted updates occurred).
What stays in a MOD is only that MOD's design decisions.

### 5.1 `instantale_modloader.ui`

#### 5.1.1 Assembly

A `Screen` is made once inside `apply()` and held in the closure:

```python
from instantale_modloader import ui

MARK = "mod_my_action"        # place it directly in the module (make it a different string from other MODs)

def apply(ctx):
    write  = ctx.logger("my_mod.log")
    screen = ui.Screen(ctx, write, tag="my mod", mark=MARK)
```

| Argument | What to pass |
|---|---|
| `ctx` | Pass it as is (so that exceptions flow to `ctx.log_exc`) |
| `write` | This MOD's own log function (separate from `ctx.log`. §3.11.2) |
| `tag` | The heading of logs and exceptions |
| `mark` | The key of the mark attached to your own buttons. Make it a different string for each MOD |

`mark` appears in two places, so do not confuse them.
`Screen(mark=...)` is the key of the button dict, and `button(mark=...)` is its value:

```python
entry = screen.button("依頼を受ける", mark="offer")
# → {'text': '依頼を受ける', 'spec': PhaseSpec(...), 'mod_my_action': 'offer'}
screen.mark_of(entry)        # 'offer' (None if it is not your own button)
```

If the key is shared with another MOD, the other's `on_button_press` intercepts presses of your buttons.
The list of keys the bundled MODs use is not placed here (it would go stale whenever it grows).
If two MODs use the same name, `tools/check_mods.py` stops it, and
if sharing is intended, it is declared with `"shares"` in `mod.json` (§3.2.3).

A mark key must start with `ui.MARK_PREFIX` (`mod_`).
The cleanup of leftover buttons (`prune_stale`) uses only this prefix as a clue to tell
"buttons that another MOD is showing right there right now",
so if a mark with a different prefix is used, that MOD's buttons are removed by another MOD's cleanup.

#### 5.1.2 Show your own choices and catch presses (the minimal flow)

`app` does not exist yet at the time of `apply()` (look it up with `ui.find_app()`, or use the hook's `self`).

```python
    # 1. Make a button. If cls_name is omitted, a harmless JustSetButtonToNormalPhase is attached
    entry = screen.button("依頼を受ける", mark="offer")

    # 2. Replace and draw. It goes through Clock, so it happens on "the next frame, on the main thread"
    screen.apply_buttons(app, [entry, cancel], "confirm")

    # 3. Intercept presses by mark, not by string
    @ctx.wrap("__main__:InstantaleApp.on_button_press", safe=True)
    def on_button_press(orig, self, *args, **kwargs):
        index  = args[0] if args else None
        action = screen.mark_of(ui.pressed_entry(self, index))
        if action is None:
            return orig(self, *args, **kwargs)   # if it is not your own button, call the original function
        # 4. To start your own phase, use start_phase (do not put it in the PhaseSpec)
        screen.start_phase(self, MyPhase(self), "依頼を受ける")
        return None
```

The judgment is not made by string so as not to catch the game's own buttons that have the same display string.
Processing that touches the UI goes through `screen.schedule` / `apply_buttons`
(through Clock, which settles both the order and the thread at once).
An exception that escapes from processing called by Clock would involve the game,
so wrap your own callbacks with `screen.guarded(fn)`.

#### 5.1.3 Frequently used operations

```python
entry = screen.button("依頼を受ける", mark="offer")    # give it a harmless existing spec
screen.apply_buttons(app, [entry, cancel], "confirm")   # replace and draw on the next frame
screen.start_phase(app, MyPhase(app), "依頼を受ける")   # put it on process_choice
screen.run_phase(app, "依頼を受ける", accept, quest_id, acting=(state, "busy"))   # pass only the processing function
screen.end_conversation(app, end_entry, follow_up, end_text="<行動: …>")
screen.when_idle(app, then, cancel_if=..., proceed_on_timeout=True)
screen.busy_on(app) / screen.busy_off(app, restore=False)   # the waiting display of "..."
screen.paint(app) / screen.paint_party(app) / screen.refresh(app) / screen.say(app, text)
```

| Function | What it does |
|---|---|
| `apply_buttons` | Replaces `app.buttons` through `Clock.schedule_once(..., 0)`, and goes on to `refresh` and `paint` |
| `paint` | Calls both `display_button_load(0)` and `hud.update_button_texts`. As the game does, the latter puts the text in the HUD's `button_texts` (a ListProperty) and lets the watcher paint it (it calls it directly when the value is the same as the current one, or with a HUD it cannot read). If it were only called directly, `button_texts` would stay stale, and when an inventory or crafting screen is closed, the game's repaint would return to the previous text, and `choices_painted` would not match either (VERIFICATION.md §3.134). As the game does, it passes each text through the game's translation table before putting it in (`ui.painted_texts`. 1.24.0). It used to put the raw text, and in English the page buttons were shown as `次` / `戻る` (VERIFICATION.md §3.152). `hud not found` is a sign that the HUD's structure has changed. While waiting (`is_button_enabled` is False), it does not call `display_button_load` (every call adds one of the game's dot animations. GAME.md §2.4) |
| `paint_party` | Redraws the companion panel. Call it last after adding or removing party members |
| `start_phase` | Starts your own phase without putting it on a `PhaseSpec`. If waiting, it first removes the running dot animation (`process_choice` starts one itself, so leaving it would make two. GAME.md §2.4) |
| `run_phase` | Makes a throwaway phase whose `execute(choice_text)` calls `fn(app, *args)`, and passes it to `start_phase` (see the paragraph below). Used in place of the form where a MOD wrote its own phase class that had only `execute` |
| `end_conversation` | Copies the args of the button on screen, replaces only `end_text` and closes, and after closing finishes, runs the continuation |
| `when_idle` | Watches `is_adding_text` / `is_button_enabled` / `is_popup_window_opened`. The player can still press during the `settle` wait after the hands become free, so it looks once more right before running, goes back to watching if it is blocked, and cancels if `cancel_if` returns a reason. Without looking right before, a conversation would start on top of the trade window, closing the window would bring back the choices from before it opened, and pressing `Leave` (`出る`) without the conversation having been closed would make the portrait follow along (`300_`) |
| `busy_on` / `busy_off` | The waiting display while waiting for the LLM (the same form as the game itself. GAME.md §2.4). The game sends the dots. This side lowers the flag, and if the animation is not running, starts it once. If dots are showing in the frame, it writes those dots into the list (the paint right after the game ends the wait also becomes dots). It touches only the flag and the list directly, so it can be called from a worker thread. `busy_off(restore=False)` is for paths that "show another screen right after this". Inside the game's own `execute` (partway through handling a pressed choice), it does not overlap after the game has shown the dots. The game is lowering the flag and sending dots at that moment, so `busy_on` remembers the lowered flag, `busy_off` restores it, and the choices remain unpressable even after the screen appears (§2.5 of the DOC.md of `918_`). In a wrapper that waits before the game shows the dots, it does show them. The entry of the trade `execute` is such a place, and the game's dots come from `shopping_start_method_1` inside, so without showing them the choices would stay visible even while waiting for the LLM at the entry (`341_`. VERIFICATION.md §3.114) |

Operations on `Screen` must be called from the game's thread (Kivy's main thread).
`when_idle` does its first state check, and `end_conversation` does `app.process_choice`, on the calling thread, on the spot
(what goes on the `Clock` is the watching from the second time on, and the execution after that).
To touch the screen from a background thread (§5.5), insert `screen.schedule(fn)`.
Only `apply_buttons` has everything put on `schedule`, so it has no such restriction.

The rules of `run_phase(app, choice_text, fn, *args, label=None, acting=None, busy_off_on_error=False, on_error=None)`:

| Argument / return value | |
|---|---|
| `fn(app, *args)` | Called on another thread of the game (inside `execute`). The return value becomes the return value of `execute`. If `choice_text` is also needed, put it in `args` |
| Exceptions | They are not allowed to escape into the game; they are left in `ctx.log_exc("<tag>: phase '<label>' failed")` and None is returned. If `label` is omitted, it is the name of `fn` |
| `acting=(dict, key)` | Sets `dict[key] = True` only during `fn`, and puts it back to False when finished even if it raised (to prevent repeated presses. The decision to discard the second press is written on the press side) |
| `busy_off_on_error` | If true, when it raised, it clears the waiting display of `busy_on` if it is showing |
| `on_error(app)` | Called when it raised. An exception inside it is also logged and swallowed |
| Return value | The same as `start_phase` (True if it could be passed to `process_choice`) |

When `process_choice` cannot be used, `fn(app, *args)` is called directly on the spot.
This path does not go through `acting` or the failure handling (the same as the `fallback` of a copied own phase).
The class name of the phase that appears in the log is `_RunPhase`.

Reading operations:

```python
ui.spec_cls_name(entry) / ui.spec_args(entry) / ui.pressed_entry(app, index)
ui.conversation_partner(buttons) / ui.find_spec_button(...) / ui.guard_encounter(buttons)
ui.find_app() / ui.find_hud(app) / ui.cls_of(...) / ui.IDLE_SIGNALS / ui.SAFE_CLS
ui.current_area(app) / ui.world_areas(...) / ui.nodes_of(...) / ui.facilities_of(...)
ui.find_guild(area) / ui.find_facility(area, id) / ui.facility_name(app, facility)
ui.facility_type_of(...) / ui.GUILD_FACILITY_TYPE
ui.current_facility(app)      # the facility the protagonist is in now. It resolves even if `player.location` is an id string. None if it cannot be resolved
ui.facility_owner(app, facility=None)   # the owner of a facility (the owner's id string, the character). (None, None) if there is no owner
ui.area_size(app, area_or_id)           # the scale of an area (village / town / city, etc.) in lowercase. None if unreadable
ui.area_name(app, area_or_id, fallback="", limit=40)   # the name of an area. fallback if unreadable (the pair of facility_name)
ui.is_facility_screen(buttons)  # whether it is a facility's choice screen (there is at least one button that leaves the facility, `ui.MOVE_PHASE_CLS`)
ui.choice_key(choices, "売買する")   # the key, in the source text or the game's translation ("Trade" in an English world), present in a facility's choices dict (a sequence of button labels also works). None if there is none
ui.choices_painted(app)   # whether the HUD has finished painting the current choices (`app.to_display_buttons`). True if unreadable. The HUD's text is compared with the raw text or the translated text (`painted_texts`)
ui.painted_texts(texts)   # the list of choice texts as the game paints them in the HUD (each passed through the game's translation table. 1.24.0)
ui.battle_on_screen(app)  # whether the buttons now lined up are battle ones (to tell whether the game returned to the continuation of a battle right after a load. `107_` / `336_`)
ui.put_back_party(app, [(id, entity)]) / ui.return_escaped(app)   # return those not in the list from custody (the protagonist goes to the front). Returns the ids that were returned and the ids that could not be found
ui.player_to_front(app)                                        # move the protagonist to the front of the list. True if moved (when the game returns from custody, they go to the end)
ui.right_panel_left_open(app) / ui.fold_right_panel(app)   # detect a right panel left behind and close it again (called by the integration API `choices`. §3.3.14)
```

If the next scene is started with `process_choice` right after the signal that a scene ended, the game paints the choices of the previous scene late (GAME.md §2.2).
A MOD that starts a scene without a button press waits frame by frame until `choices_painted` becomes True before starting it (the pursuers of `336_` have an upper limit of 60 frames).

`choice_key` is the entry for recognizing shops in an English world.
Facilities in an English world hold the keys of `choices` in the game's translation (the choices of an English blacksmith were `Equipment Upgrade` / `Leave` / `Talk`), so looking for the key `売買する` in the source text would miss.
The search order is the order of `i18n.game_forms(text)` (source text → the game language's translation → translations in other languages of the table. §5.17), and it returns the first key that exists.
Whether the key of an English shop is exactly `Trade` has not been measured (the English of `売買する` in the game's translation table is `Trade`).

When the `end_entry` passed in has no button label, `end_conversation` passes `i18n.game("会話を終了する")` (`Finish Conversation` in English) to `process_choice` (before, it passed the Japanese label as is).

The `facility` of `facility_owner` may be a facility object, a dict, or a facility id (a string or an integer).
If omitted, it is `current_facility`, and an id is looked up from the area the protagonist is in now.
The ways of holding an owner are read in three groups:

| `Facility.owner` | Value returned |
|---|---|
| An id (a string or an integer) | `(the id string after strip, the character looked up by character_of)`. `(id, None)` if the character cannot be found |
| The character itself | `(the value of id / character_id / npc_id, the character)`. `(None, the character)` if the id cannot be read |
| None, an empty string, only whitespace, a boolean, a dict, a list, a tuple, a set | `(None, None)` (no owner) |

Whether it is a shop, and whether the owner is a MOD's character (an id that starts with `mod:`), is left to the caller to decide.
Use it in place of the form in which a MOD read `facility.owner` and passed it to `character_of`.

The `area_or_id` of `area_size` and `area_name` may be an area object, a dict of the save, or an id (a string or an integer).
An integer id of 0 is not mistaken for empty.
A boolean is not regarded as an id.
The runtime `Area.size` cannot be read (GAME.md §2.7), so `area_size` looks it up in the following order:

1. The `size` of the area passed in itself
2. The `areas` of `save_data_dict` and its `world_data`, and of `world_dict` and its `world_data` (if the key does not match as a string, it normalizes the key to a string and looks it up again)
3. The `size` in the runtime table of areas (`world_areas`)

The value is only stripped and lowercased; aliases are not translated and unknown scales are not rejected (the table of scales differs per MOD).
For an id, `area_name` first looks at the runtime table of areas, and if it is absent, looks at the `name` in the save-side table of the same range (when the runtime world does not exist yet partway through a load).
A name of only whitespace is regarded as absent, and the name is cut with `frames.short(name, limit)` (not cut if `limit=None`).
`fallback` is not cut.
Substitute words (this area, this town, etc.) differ per MOD, so the caller passes them.

When a MOD that does not show buttons needs only "the next frame, on the main thread", use `ui.scheduler`
(without Kivy it runs on the spot, so offline checks go through the same path.
An exception of `fn` called from the Clock is caught here and left in the loader's log, the same as `Screen.schedule`. The callback of `ui.window_watcher` is the same):

```python
schedule = ui.scheduler(ctx, "text expand")
schedule(fn) / schedule(fn, delay=0.5)
```

**Where quests are stored** (GAME.md §2.9.1).
`quest_stores` returns two things, the runtime list (`app.world.quests`) and the contents of the save (`app.save_data_dict['quests']`), and `set_quest_value` writes to both.
Write values you want to keep after a reread with this.
Values that only change the play and you do not want to remain in the save are written only to `app.world.quests` (`318_`).
Neither is written to the template `world_dict`:

```python
ui.quest_stores(app) / ui.quest_ids(app) / ui.quest_of(app, id)
ui.story_quest_of(app, id)  # a story quest. They are in a separate table and their ids overlap with the town's quests, so the three above do not include them
ui.quest_value(quest, name, default) / ui.set_quest_value(app, id, name, value, on_error=...)
ui.id_sort_key            # a key that sorts ids as numbers
ui.current_quest_id(app)  # the id of the quest in progress now (`app.current_quest_data`). None if not in a quest
ui.world_overview(app, limit=None)  # the text of the world setting (`world_data.overview`). Not cut by default. Empty if absent
ui.remove_quest(app, id, with_area=True)  # clear a quest that a MOD had made from the world. The sequence of names of the places removed
ui.quest_status(quest)    # the string of a quest's `config['status']`. None if any of the quest, config, or status cannot be read
ui.QUEST_COMPLETED / ui.QUEST_INCOMPLETE   # the two observed values (`completed` / `incomplete`. GAME.md §2.9)
```

`quest_status` reads both instances and dicts (through `quest_value`).
It returns the value as the game wrote it, without normalizing.
If the status is not a string, None.
How to read None is decided by the caller (`318_` treats it as "not cleaned up", and `336_` treats only `== ui.QUEST_INCOMPLETE` as an open quest).
Use it in place of the form in which a MOD read `quest_value(quest, "config")` and compared it with `== "completed"`.

`remove_quest` removes in five places (measured in GAME.md §2.9, "A quest made on the board, and removing it").
The runtime list, `save_data_dict['quests']` (if left, the quest comes back after a reread), the sequence of `Area.quests` of the town (and also the sequence of the raw data if present), and
the dungeon area (`world.areas` and `save_data_dict['areas']`).
When another quest points at the same area, and the raw-data scale of the area it points at is not `dungeon`, the area is kept.
A quest being undertaken is not removed (the caller waits for the return). The template is not touched. Saving is left to the caller's next save.

`world_overview` looks at `save_data_dict` and then `world_dict`.
It does not cut by default because the game's own prompt includes the whole text regardless of length.
If only the MOD side cut it, then with a long world setting the later settings would fail to reach only the MOD's generation.
If a number is passed to `limit`, it cuts at that number of characters and adds `…` at the end.
`405_` uses a different way of reading, which also looks at the record of the world being played and at `app.world`, and does not use this function.

`id_sort_key` is used because the game's ids are strings in numbering order.
If `sorted()` is called without a key, it sorts lexicographically, so `"10" < "9"`,
and taking "the newest id" gets it wrong only in rounds where more than one was added in one generation (this happened with `301_`).

**Money and the state of "do not show a screen now"**:

```python
ui.gold_of(app) / ui.money(value)
ui.set_gold(app, value, on_error=..., refresh=False) / ui.add_gold(app, amount, on_error=..., refresh=False)
ui.refresh_status(app, later=False)   # repaint the info on the left of the screen (money, age, date) with the game's update_ui
ui.BUSY_FLAGS            # in battle, in conversation, etc.
ui.busy_flags(app, flags=None, on_quest=False)   # the names of the flags that are set, in the order of the table. Empty if free
ui.battle_flags(app)      # the names of the battle flags that are set (ui.BATTLE_FLAGS). Empty if, going by the flags, it is not in battle
ui.BATTLE_FLAGS / ui.ON_QUEST
```

`in_shopping` is not in `BUSY_FLAGS` (removed in v1.15.0).
It is not lowered even after leaving a shop, and it is also written into the save (GAME.md §2.6), so if it were included, features would stop appearing after visiting a shop.
Whether the trade window is open is checked with `is_popup_window_opened` of `ui.busy_signals`.
MODs do not copy the table and subtract from it; they use `ui.BUSY_FLAGS`.

Flags are read as the truth value of `getattr(app, flag, False)`, giving the same answer as `modfacility.game_is_busy`.
If `flags` is omitted, it is `BUSY_FLAGS`.
With `on_quest=True`, during a quest (`current_quest_id` is not None), `ui.ON_QUEST` (`"on a quest"`) is appended at the end.
A side that needs only the first one takes it with `(ui.busy_flags(app) or [None])[0]`.
It is different from `busy_signals`, which are marks that the screen's hands are full (`is_adding_text`, etc.).

`BATTLE_FLAGS` are `in_battle` / `in_boss_battle` / `in_colosseum_battle`, in the same order as `modfacility.BATTLE_FLAGS`.
The game has paths where it forgets to lower a battle flag, so `battle_flags` looks only at the flags.
Whether to go as far as checking that an enemy exists (`app.current_enemy_dict`) before deciding it is in battle is up to the caller.
Use it in place of the form in which a MOD copied the table of flags and lined them up with `getattr`.

`gold_of` does not accept `bool` (in Python `True` is an `int`,
so a naive `isinstance` would pass `gold = True` as 1 gold).

`set_gold` and `add_gold` write while keeping the current type.
For a float balance they write a float, and for an int balance they write a rounded int.
If it was written they return the new amount, and if the balance cannot be read or could not be written they return `None`.
`add_gold` does not go through the truncation of `gold_of`; it adds to the original value.
Whether there are cases where `player.gold` becomes a float in the real game has not been measured (there is no record in GAME.md).

Just rewriting the money leaves the money on the left of the screen stale until the game next paints it.
For payments, receipts, and fixing a difference after the game, pass `refresh=True` (the same as calling `refresh_status`).
For differences before the game withdraws on its own afterwards (advance adjustment. The fare of `314_` and the inn charge of `330_` and `331_`), do not attach `refresh`.
An intermediate amount would show for a moment, and the game paints after its own payment.
The default of `refresh` is false, the same as up to v1.22.0 (changing the default would be a breaking change).

`refresh_status` paints on the spot if called from the main thread, and on the next frame from other threads (the game's stage `execute`).
With `later=True`, even from the main thread it is deferred to the next frame (when you want to paint after the game has finished writing its own values. After using an item in `134_`).
Where there is no Kivy (checks outside the game), it paints on the spot, and a failure of `update_ui` is left in the loader's log and not thrown to the caller.
Six (`134_` / `309_` / `316_` / `325_` / `336_` / the labor MOD) had copied the same processing, and some sent it to the main thread and some did not.
Many MODs also did not paint (the rent of `330_`, the construction and sales of `331_`, and the fixing of differences in `332_` / `334_` / `314_` / `129_`),
and the rent withdrawn during advancing days stayed off the display (the real game on 2026-11-21).

If you move money and advance a record in `state/`, make saving part of the same set:

```python
save_soon = ui.saver(ctx, write, "real estate")   # one inside apply()
if ui.add_gold(app, -price, on_error=...) is None:
    return False                                  # if it cannot be withdrawn, do not write to the saved data
bucket["contracts"].append(record); worlds.save(key)
save_soon(app, "sign")                            # a little later, once, the game's own save_game
```

The record becomes a file on the spot, but the money and belongings enter the save only at the next save.
The game overwrites the save at every action (there is no arbitrary save. GAME.md §2.16),
but if the game crashes before the next save, a state remains in which only the record advanced
(the house of `330_`, the building of `331_`, and the road of `325_` remain for free, or an item that was deposited remains in both the record and the belongings).
For records that do not move money (the number of visits of an inn regular, etc.), the form of writing after `save_game` has passed is possible (`327_`. GAME.md §2.16).
The order is that the withdrawal comes first, and the record is written only if it could be withdrawn.
If it was moved inside advancing days (a wrapper of `elapse_days`), call it after waiting for the hands to become free with `Screen.when_idle`
(so as not to write a state partway through a move or a stay into the save. The rent of `330_`).

**Currency notation** (GAME.md §2.29. Handles only the name):

```python
ui.set_currency(long_name, short_name)   # decide the notation. Returns the decided (long form, short form)
ui.currency_names()                      # the current (long form, short form)
ui.rewrite_coins(text)                   # in a text, convert the original notation to the current one
ui.parse_coin(text)                      # read an amount from a label (reads both the original `G` and the current notation)
ui.COIN_LONG / ui.COIN_SHORT             # the original game's way of saying it (`ゴールド` (Gold) / `G`)
```

The MOD that decides the notation is only `130_`, and the others just use it.
If `130_` is not installed, the original notation (`ゴールド` / `G`) remains,
so passing through `rewrite_coins` changes nothing.

| Who uses it | For what |
|---|---|
| `336_` (the fine at the town office) / the MODs in `local/` | Pass wording they built themselves through `rewrite_coins` right before showing it on screen |
| `314_` / `315_` / `332_` | Fill a settings template with `ui.fill_template` (unknown variable names are left, and after filling it passes through `rewrite_coins`). `314_` / `315_` also use `parse_coin` to read amounts from the game's labels |

`set_currency` accepts only notations that do not grow however many times they are passed through
(if the original notation remains inside the new one, as with `ゴールド` → `金ゴールド` (gold Gold),
it grows each time it is passed through).
A specification that does not qualify leaves the original notation, and the return value says so.

`fill_template` fills with `frames.safe_format` (§5.2) and then passes through `rewrite_coins`.
Formats unrelated to currency (dates, personal names, etc.) are filled with `frames.safe_format`.

**Lawfulness** (GAME.md §2.20. Shares only how to read it):

```python
ui.area_history_of(character) / ui.area_record(character, area_id)
ui.lawfulness_of(entry) / ui.lawfulness_by_area(character)
ui.set_lawfulness(entry, value) / ui.LAWFULNESS_KEY
```

`lawfulness_by_area` returns `{area id (str): lawfulness}`, and areas that could not be read are not included.
For the same reason as `gold_of`, it does not accept `bool` (if `True` were read as a lawfulness of 1,
fines and even the strength of enemies would be calculated from it).

From what number a person counts as wanted is each MOD's decision and is not placed here
(the fine at the town office of `336_` uses it for the fine's standard, the pursuers likewise for the pursuers' condition, and `220_` for the summary of the preliminary investigation,
each counting differently from the same reading).
The weight that several MODs compare by the same standard (how far below 0 the lawfulness is) and the threshold of a nationwide warrant are held by the integration API `wanted` (§3.3.9).

It is the caller's rule that `set_lawfulness` is passed only records that could be read (it does not create an item).
What is written back is two features of `336_` (the town office fine returning it to the normal value, and the pursuers returning the part they defeated), and other features of `336_` such as the statute of limitations and acquittal.

**Ability scores**:

```python
ui.ability_score(character, "dexterity")   # the value without modifiers. None if unreadable
ui.ABILITY_KEYS                            # strength / constitution / dexterity / intelligence / wisdom / charisma
```

The runtime way of holding them is not settled to one (`ability_scores` / `original_ability_scores` / `attribute_<name>`), so it tries them in order.
It is the same way of trying as the original-value side of `score_of` in `313_` (`313_` can also choose a converted value reduced by injury, so it keeps its own implementation).

**Own buttons added to the HUD**:

```python
ui.CORNERS / ui.AS_TEXT / ui.upx(value) / ui.window_size()
ui.clamp_into_window(widget)          # always pass through it after placing (if it sticks out, it cannot be pressed)
ui.popup_button(text, template=None)  # the same look as the popup of an item's right click (with a border). For adding to an item for which the game does not show a popup
ui.make_icon_button(text=, size=, square=, font_name=, pos_hint=)
ui.icon_strokes(icon, flipped)        # shared pictures (double chevron, chevron, arrow, frame, dice)
ui.paint_icon(button, strokes, attr=, key=, width=, alpha=, log_exc=)
ui.show_widget(widget, visible)       # when hiding, also make it unpressable and pass touches down (stop them with block_touch=True)
```

**The one line shown in a corner of the title screen** (the loader's version line (§5.14) / `136_`):

```python
ui.on_title_screen(ctx, decorate, key="<MOD folder name>")   # decorate(screen) on both the screen shown now and the screens built later
ui.corner_label(screen, attr, text, corner="右上", order=0, font_size=14, alpha=0.55)
ui.remove_corner_label(screen, attr)   # remove the previously placed line when the setting is changed to not show it
ui.title_screens() / ui.font_from(screen)
```

Injection happens after the window appears, so the title screen at the time of injection is already built (§1.4).
`on_title_screen` does in one go both hooking `StartScreen.__init__` and attaching to the screen that is open with `on_ready` (mixing the generation into the key).
`corner_label` puts the line into a container that stacks the lines of the same corner vertically, and the smaller the `order`, the closer to the edge (the loader's version is 0, and the model of `136_` is 10).
The previous line with the same `attr` is removed before placing, so however many times it is called there is only one.
The font is copied from the title screen (Kivy's default has no Japanese).

**The screen shown now** (the expression variants of `343_`):

```python
ui.screen_name(app=None)          # the current of the game's ScreenManager (app.root). None if it cannot be obtained
ui.on_character_create(app=None)  # whether the character creation screen is shown (current is ui.CHARACTER_CREATE_SCREEN)
```

`Back` (`戻る`) on the character creation screen only returns to the world list (`world_choice`) and does not go through `return_to_title` (GAME.md §2.35).
With a flag that is set in `StoryApp.__init__` and lowered when returning to the title, it would stay set even after leaving the creation screen.
If a flag is placed inside `apply()`, it is lost by a reapplication while the creation screen is open.
Read the name of the screen at the time it is needed.

`paint_icon` redraws only when something changed (it records and compares the position, size, thickness, opacity, and `key`).
The story text grows one character at a time, and the party panel is redrawn every time HP moves, so redrawing each time would pile up waste.

MOD-specific pictures are not added to the loader (the "stretch" of `113_`, and the book and speech bubble of `122_` are used only by those MODs).
They are placed in the MOD's folder, and anything else falls back to `ui.icon_strokes()`.
A picture that two or more MODs use with the same meaning is placed in the loader. The dice icon (regenerating a name) is used by the epithet on the character panel of `121_` and the epithet and nickname on the reputation screen of `317_`.

**When adding one widget of your own to the HUD** (GAME.md §2.3):

```python
host = ui.overlay_host(hud)     # where to place it. Not directly under the HUD
host.add_widget(widget)         # by default inserted at the front = drawn on top
setattr(widget, "_instantale_<mod>_<purpose>", ...)   # match ui.MOD_WIDGET_PREFIX
```

| Function | What it does |
|---|---|
| `overlay_host(hud)` | Returns what to add to. It does not increase the HUD's children (increasing them would change what the side that takes "the first child of the screen" sees, and break moving and equipping items). It searches from the older side of `children`, so it does not pick up a window the game is showing temporarily or other MODs' widgets |
| `added_by_a_mod(widget)` | Whether it has an instance attribute that starts with `_instantale_` |

The name of an attribute attached to your own widget must start with `ui.MOD_WIDGET_PREFIX` (`_instantale_`)
(`overlay_host` uses only this prefix as its clue).
It is separate from the mark of the button dict (`ui.MARK_PREFIX` = `mod_`): that one is for choices, and this is the mark for widgets.

**Walking and identifying the widget tree**:

```python
ui.children_of(widget)                         # a copy of the children (Kivy's order is newest first). Empty if unreadable
ui.walk_widgets(root, max_depth=None, seen=None, oldest_first=False)   # depth-first preorder. A generator
ui.is_label(widget, needs=ui.LABEL_ATTRS) / ui.is_scroller(widget)     # not judged by type (GAME.md §1.3)
ui.rect_of(widget) / ui.numbers(value, count) / ui.close_enough(value, wanted)
ui.same_rect(rect, target, slack, ratio)       # whether the rectangles look the same (`113_` / `116_` use 12.0 and 0.03)
screen.back_button_index(buttons)              # the position of the game's `Cancel` (`やめる`). Buttons carrying a mark are excluded
```

There are two orders of siblings in `walk_widgets`.
The default is the order of `children` (from the newest child), and `115_` / `124_` / `333_` work in this order.
`oldest_first=True` is from the oldest child, and `330_` / `402_` use it to find the heading Inventory (`所持品`).
Both have callers that take "the first one found", and since this is the order confirmed in the real game, they are not unified.
If the same set is passed to `seen`, then even when two trees are walked in succession, the overlapping parts are not yielded twice (`115_` uses this directly under the HUD and the window).

**The dimensions of laid-out text** (measured with a `kivy.core.text.Label` that does not appear on screen):

```python
ui.text_height(label, text, width=None, *, font_size=None, line_height=None)   # the height (a float in px) or None
ui.text_lines(label, text, width=None, *, font_size=None, line_height=None)    # (number of lines, the height of one line) or None
ui.LABEL_STYLE_KEYS   # the names of the style attributes copied from the label
```

The first argument is a label, or a dict that has `LABEL_STYLE_KEYS` and `text_size` as keys.
The style attributes copied are `font_size` (12 if absent), `line_height` (1.0 if absent), `font_name` (excluding the sentinel of `frames.attr`), a 4-element `padding`, `halign`, `valign`, and `strip`.
Whatever fails to be copied makes the measured value drift from the screen, so everything that exists is copied.
`width` is the wrap width; if omitted, it is the width of the label's `text_size`, and if that is absent too, there is no wrapping.
To wrap at the label's width, pass `label.width`.
If `font_size` / `line_height` are passed, they are used in place of the label's values (for the side trying out sizes).
It does not touch a label that is being displayed (if `text_size` is written and `texture_update()` is called, the displayed box is re-baked at every measurement).

`text_height` is the height of the texture after layout.
`text_lines` is the number of lines of the layout with the height limit removed, and the maximum height of each line.
The label itself discards lines that exceed the height of the box, so the number of lines cannot be read from the label on screen (GAME.md §2.29).
`text_lines` reads a private Kivy attribute (`_cached_lines`), so it is None if it cannot be read.
Both return None without raising an exception in environments without Kivy (the settings screen, tests) or when layout fails.
Use them in place of the form in which a MOD copied the style to a `CoreLabel` and measured.

**The party roster** (the procedure that `302_` made and `348_` uses. GAME.md §2.8):

```python
ui.pick_store(app)          # (where from, the list of ids). The container that contains 'player' is regarded as the real one
ui.party_ids(app) / ui.party_member_ids(app)
ui.party_stores(app) / ui.store_ids(store) / ui.drop_from_store(store, id)
ui.element_id(value) / ui.describe_stores(app)
ui.character_of(app, id) / ui.character_name(app, id, fallback="その仲間")
ui.player_name(app, fallback="", limit=None)   # the protagonist's name (app.player.name). fallback if unreadable
```

For a picture redrawn to the same file name, the widget's source is the same, so Kivy keeps showing the old picture.
`ui.reload_image(widget)` discards the cache and rereads (in versions without `reload`, it sets the source again).

When it cannot be found, `character_name` by default returns the id as is (for logs. It does not make it empty).
Replace it with `fallback=` only when mixing it into wording.

`player_name` returns `app.player.name` after strip.
It returns `fallback` when it is not a string, is only whitespace, or reading `name` raised (it does not raise an exception).
If `limit` is passed, it cuts with `frames.short(name, limit)` (`fallback` is not cut).
It does not look at the `name` of `app` itself (Kivy's `App.name` returns the app's name).
Substitute words (player, adventurer, traveler, etc.) go into prompts and so differ per MOD, and the caller passes them.
`talk_summary.player_name(app)` calls this with `fallback="プレイヤー"` (kept as a public name).
Use it in place of the form in which a MOD stripped `getattr(app.player, "name", "")` and checked that it was not empty.

### 5.2 `instantale_modloader.frames`

```python
frames.text_of(obj, name)  # Read expecting a string. None if it is not a string
frames.field(holder, name, default=None)   # Read one field from a dict or an attribute. default if missing or unreadable
frames.set_field(holder, name, value)      # The write counterpart of field. Returns whether it was written (never raises)
frames.is_number(value)    # Is it an int or float, and not a bool
frames.to_number(value, default=None)      # Convert a number, or a string readable as a number, to a number. default if unreadable
frames.short(value, limit) # Truncate for display and logs. None becomes an empty string. With limit=None it only tidies without cutting (v1.21.0)
frames.short(value, limit, collapse=True)  # Collapse newlines, tabs and full-width spaces into a single half-width space, then cut
frames.safe_format(template, **values)     # Fill a format string. Unknown names stay as {name}; a broken format returns the plain string
frames.caller()            # The chain of callers. Not counted by depth (wrap wrappers sit in between)
frames.mod_caller(start, own_file=None, scan_depth=80)    # If the call originates in a MOD, a description of that frame. None if it originates in the game (`214_` / `219_`)
frames.passes_to_orig(frame, inner)                       # Is a MOD frame in the middle of calling the orig it received (that is, a wrapping layer)
frames.owner_of(code)      # Name the class that owns method_1 / execute
frames.attr(obj, name)     # Existence check that does not use hasattr
frames.repr_value(value)   # For a dict, shows the keys and the key types
frames.format_locals(...) / frames.describe_instance(...)
frames.MISSING             # Sentinel that tells "no such attribute" apart from None
frames.arg(args, kwargs, name, index, default=None)        # Read an argument that may arrive by position or by keyword
frames.replace_arg(args, kwargs, name, index, value, insert=False)  # -> (args, kwargs, whether it was written)
```

Use `arg` / `replace_arg` inside `@ctx.wrap`.
The caller is compiled code, so it cannot be assumed whether an argument is passed by position or by keyword.
The keyword is checked first.
`index` is either a position or a sequence of argument names (`("quest_data", "player", ...)`); a name that is not in the sequence is looked up by keyword only.
`replace_arg` does not touch anything by default if neither form reached the argument.
`insert=True` adds it as a keyword (in a version where the original function does not accept that name, this raises `TypeError`).

`MISSING` is a string (`"<missing>"`).
Write the existence check as `is frames.MISSING`.
To compare a value you read against something else, give an explicit default and receive `None` (`frames.attr(w, "source", None)`).
Comparing with `==` against the default as it is makes every object that lacks the attribute match
(in `113_`, a lookup that searched portraits by `source` matched widgets all over the screen,
and a button got stuck to the top edge of the screen).

Because `MISSING` is a string, it also slips through type checks.
`isinstance(value, str)` cannot exclude "no such attribute"
(`118_` received the story text this way and kept matching `"<missing>"` as if it were the story text.
The only symptom was one line in the log; no exception was raised).

If you expect a string, use `frames.text_of()`.
Both sentinels are strings (`"<missing>"` when the attribute is absent,
`"<... while reading>"` when evaluating a property fails),
so receiving the value with `attr()` and excluding it with `isinstance` guards against only one of them.
`text_of()` reads without creating a sentinel, so both "absent" and "unreadable" become `None` uniformly.

The same defect occurred in two more MODs besides `118_`.
`115_` (a decorative widget with no `text` was counted as a "row", and the whole list was rejected)
and `116_` (when the story text label was None, `"<missing>"` was assigned as the font name).

Use `field` where the same field arrives in two forms (an LLM response that is either a pydantic model or a dict, and an `Item` instance versus a save dict).
For a dict it is `get(name, default)`, and if the dict's value is None it returns None as is.
Otherwise it reads through `attr()` and turns the sentinels (`MISSING` and `"<XxxError while reading>"`) back into `default`.
Because it never returns a sentinel as a value, receiving the result with `isinstance(value, str)` does not let one through.
Even if a property raises, no exception comes out and `default` is returned.
Use it in place of the form MODs used to write: `d.get(name) if isinstance(d, dict) else getattr(d, name, None)`.

`set_field` assigns for a dict and writes with `setattr` otherwise, and returns whether it was written.
It returns False when the write raises, such as pydantic's type validation, a frozen model, `__slots__`, or a property without a setter.
The caller is responsible for logging a failed write.

`is_number` is `isinstance(value, (int, float))` with bool excluded.
In Python `True` is an `int`, so a naive `isinstance` lets `True` through as 1 (a boolean ends up as a difficulty or an amount).
A float `nan` / `inf` also passes as a number (checking that it is finite is up to the caller).
A numeric string (`"3"`) is not a number.
`guards.is_number` calls this (kept as a public name).

The results of `to_number`:

| Value | Returned value |
|---|---|
| bool | `default` (`True` is not turned into 1) |
| int / float | As is (the type is not changed either) |
| string | Strip surrounding whitespace and read with `float()`; an integral value becomes int, anything else float (`"3"` and `"3.0"` give 3, `"2.5"` gives 2.5, `"+4"` gives 4). `default` if unreadable |
| anything else (None, a list, `Decimal`, etc.) | `default` |

A number 3 and a string `"3"` give the same answer.
When you always want a float, use `float(to_number(v))` (check first if `default` is None).
`nan` / `inf` are returned as is even when read from a string.
To turn an LLM's answer into an integer within a range, use `llm.whole` (§5.3).

`short(collapse=True)` passes the value through `" ".join(value.split())` instead of `strip` before cutting.
It is meant for fitting an LLM answer or a description onto one line, and replaces the form MODs used to write: `short(" ".join(v.split()), limit)`.
`collapse` is keyword-only (passing it by position would be confused with an argument of the earlier call form).
The "…" added when the text is cut goes after `limit` characters (it does not count toward the length).

`safe_format` fills a format string written in the settings.
A typo is possible, so it does not raise like `str.format`; a name that is not in the format (`{typo}`) is left as is so that it shows up on screen.
If the format is broken it returns `str(template)`.
To fix a currency notation, use `ui.fill_template` (§5.1.3; it uses this internally).
When you want unknown names to become empty, write that separately (the answer differs).
Use it in place of the form MODs used to write: passing `format_map` a dict class that has `__missing__`.

### 5.3 `instantale_modloader.llm`

Used by MODs that want to rewrite the text going out to the LLM.
It holds only the places to hook (that is, how the game is read) and does not hold the content of the rewrite.

```python
from instantale_modloader.llm import wrap_outgoing

def rewrite(texts, site):
    """The sequence of texts going out in this one inference. Return None if you change nothing."""
    return [t.replace("前", "後") for t in texts]

hooks = wrap_outgoing(ctx, rewrite, label="my mod")
hooks.armed()          # The targets whose name exists right now (right after startup, the cloud aliases do not exist yet)
```

There are four kinds of hook target (all `required=False`):

| Route | Target | site |
|---|---|---|
| Local | `LlamaCppClient.chat` | `chat` |
| Local | `LlamaCppClient._apply_chat_template` | `template` |
| Local | `LlamaCppClient._post_with_model_loading_retry` | `payload` |
| Cloud | `send_request` / `_with_no_structure` of `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` (`llm.MANAGER_SEND_TARGETS`, and the same set in the per-language modules, `llm.LANGUAGE_SEND_TARGETS`) | provider name / `+_ns` |

What the loader takes on.
If each MOD wrote this itself, one of these would be missed (`119_` handled only the first one, and the rewrite did not take effect on the cloud):

- The cloud is not named by the provider's module name.
  The loader hooks the send functions that are imported on every route (`send_request*` of the four parts such as `llm_manager`).
  From main_026 each part is a different function, re-wrapped by a per-language wrapper, so each part is hooked separately (GAME.md §2.12, "send functions are separate functions per part").
  If it is still the same function, `watch_aliases` recognizes it as an alias and does not hook it twice.
  The same applies when a MOD hooks `llm_manager:send_request` directly: list the send functions of the parts that send the requests you want to see and pass them to `watch_aliases` (`335_` / `339_`).
  Among the probes, `205_` version 4 hooks `llm_manager:send_request_with_no_structure` in this form (when it overlaps with llama's send function, a per-thread nesting flag makes only the outermost one write)
- Those aliases are created later, during initialization.
  The loader's deferral works per module and does not pick up attributes created later, so it watches and applies them.
  When the watcher thread applies, it does so inside the boot lock, after confirming that this is still the current generation (outside the lock, if the next boot started right after the check, a wrapper of the old generation would be applied with the new generation's mark and hooked twice). The attribution goes to the MOD that registered the watch
- The game replaces the send functions with new ones in `AIManager.set_ai_models` (every time the player enters the "start" screen or the world generation screen) (GAME.md §2.12).
  At the start of boot the loader hooks `set_ai_models` (`llm.install_rebuild_hook`; if it were not hooked before the MODs are applied, then when a MOD hooks again it would miss the gap between the old generation's hook being released and the new hook going in),
  and right after it finishes, it re-hooks the `watch_aliases` registrations in the order they were registered (`rearm_watches`. The registrations are kept in sys, and the current generation's registrations are re-hooked even from a previous generation's hook).
  While it runs a flag (`llm.rebuilding()`) is set, and neither MOD application nor the watchers hook send functions (they are put off until later with `LATER`).
  If an intermediate original function is hooked, swapping the aliases replaces even the provider's function with the wrapper (this occurred in the real game when boot #2, which runs about 6 seconds after launch, overlapped with "start").
  On entry, if the loader's wrapper remains on the provider's function, it is restored to the original function
- The loader's wrapper has a mark that points at itself (`patch.SELF_MARK`).
  When the game wraps the loader's wrapper with `functools.wraps`, the mark is copied, so wrappers are recognized with `patch.is_ours` (in a copy, the mark does not point at itself)
- In local execution it does not touch the `llm_manager` boundary.
  `send_request` internally drops to another thread before calling `chat`, so the flag does not reach there and the rewrite would be applied twice
- At a point passed through in a nested way, the inner one simply calls the original function (the flag is separate for each `wrap_outgoing` call,
  so MODs do not block each other)

There are two things the loader does not handle (both depend on the content of the rewrite, so they are the MOD's responsibility):

- The flag is set per thread, so it does not reach a route where another thread sends after `chat` has returned.
  If being applied twice is a problem, stop it yourself (`111_` uses a hash of its own output, `119_` uses a marker in the text, that is, it is idempotent)
- The order of application is not guaranteed.
  The three local points are ordered through `after`/`before` in `mod.json`,
  but for cloud aliases, whichever one the watcher applies first becomes the inner one (the time each MOD waits for the alias to be created differs).
  Write the rewrites on the assumption that they do not break each other's markers

At the cloud boundary, only the `message` that the caller passed is visible,
and the parts added inside `send_request` (such as Gemini's schema text) are not reached (GAME.md §1.8).

When hooking the SDK client (`SyncAPIClient.post` of `openai._base_client` / `anthropic._base_client`),
a resource (such as `client.messages`) keeps holding the function it obtained when it was created (GAME.md §2.12).
The loader calls `llm.rebind_cloud_resources()` at the end of injection (after releasing the previous generation's wrappers) and after unloading the loader,
and re-binds the `_get` / `_post` / `_patch` / `_put` / `_delete` / `_get_api_list` of live resources to the client's current functions.
When it re-binds, `rebound N cloud SDK call(s) to the current hooks` is logged.
Without this, even after injecting again the previous generation's wrappers keep being used,
so even if you turn the `136_` replacement OFF, requests still go to the previous destination, and a settings change does not take effect until the game is closed.

#### Per-language prompt modules

When the display language is English, the game uses the prompt-building functions and send functions from the parts of the same name in `scripts.llm.english`,
and the send functions of the Japanese parts stay None (GAME.md §2.12.3).
The loader's integration API hooks the per-language send functions in the same way as the Japanese ones.

| Name | Contents |
|---|---|
| `PROMPT_PACKAGES` | Language code to package (`en` to `scripts.llm.english`, `zh-Hant` to `scripts.llm.traditional_chinese`). Add one line here when adding a language. The Japanese one is `BASE_PROMPT_PACKAGE` (`scripts.llm`) and `BASE_PROMPT_LANGUAGE` (`ja`) |
| `LANGUAGE_PARTS` | The parts that have per-language modules (`llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`). `llm_manager_free_facility` is not included |
| `LANGUAGE_SEND_TARGETS` | The send functions of the per-language modules. The same shape as `MANAGER_SEND_TARGETS`, in the same order for each language. `all_send_targets()` is both, with the Japanese ones first |
| `target_language(target)` | The language code of the target (`ja` for the Japanese one). None if it is not a target of a per-language part |
| `language_target(target, lang)` | The name of the target in the module for language `lang`. It does not check whether the function exists |
| `base_target(target)` | The Japanese name of the target (the name the integration API treats as the part's name) |
| `language_targets(target, *, languages=None)` | A tuple of the per-language targets corresponding to a Japanese target (the Japanese one is not included). Only those whose language module is loaded and which have a function of the same name (a function missing from the English version and the Traditional Chinese one that is not loaded are not included). It is empty before the LLM parts are loaded, and is complete after the re-apply that follows the deferral of the Japanese target being resolved (the English parts are loaded together with the Japanese ones; GAME.md §2.12.3) |
| `prompt_language()` | The language of the prompt parts the game is using now (`i18n.context().module`). `ja` / `en` / `zh-Hant`. Under `ru` display it is `en` (the game uses the english parts and adds an output language instruction. GAME.md §2.12.3) |
| `output_language()` | The language the LLM is asked to write in (`i18n.context().output`; the same as the screen language, `ru` under `ru` display). The default language of the output language instruction |
| `prompt_module(part="llm_manager", lang=None)` | The module of the part for that language (the language-aware version of `manager()`). None if not loaded. `manager()` returns the Japanese one as before |
| `Request.lang` / `Request.part` | The language of one send in `on_request`, and the name of the part (§3.3.42) |
| `current_request()` / `request_language()` | The request (`Request`) this thread is sending now, and the language of its prompt. None / `prompt_language()` outside the send function. The entry point for choosing the language of text to add and markers to search for inside a `wrap_outgoing` rewrite (earlier, `prompt_language()` stood in. 1.24.0) |

How per-language targets are handled.

- `on_request` / `wrap_outgoing` / the re-wrapping of `install_rebuild_hook` / the watch for stalled sends (`stalls`) pass all of `all_send_targets()` to `watch_aliases`.
  A send function of an unused language stays None or its module stays absent, so the watcher just waits.
  When it gives up at `ALIAS_WATCH_SECONDS`, for the per-language targets, and for the Japanese targets after the per-language targets have been applied, it leaves only the one line `not used in this display language` and does not log a WARN
- A Japanese name passed to `on_request(targets=send_targets(...))` is treated as the name of a part, and is applied to the same part in the per-language modules too. How it applies and the overlap order under Japanese display do not change (the per-language send functions stay None under Japanese display, so they are not wrapped)
- `wrap_outgoing` counts rewrites of the per-language send functions separately in the `drift` tally, under the key `manager@en`. This is so that a rewrite that looks for Japanese text failing to match an English request is not read as a miss caused by a game update
- `resolve_send` (`ask`) looks up the `llm_manager` send function of the current prompt language first when that language is not Japanese. How it looks up under Japanese display does not change
- The three local (llama.cpp) points (`LlamaCppClient`) go through the same function regardless of language, so they have reached English requests all along

How the loader's other parts are handled.

| Part | Target | Per-language module |
|---|---|---|
| `quest_generation` | `random_quest_generator` | Hooked (it only reads and writes arguments by name. The `brief` text is prepared by the MOD) |
| `guards` | `guard_npc_generator` | Hooked (it only replaces the difficulty number) |
| `items` | `master_ai_item_generate` (`MASTER_ITEM`) | Hooked (it only reads the names and kinds of the answer fields. The `also` of `gates.Gate`) |
| `modnpc` | The conversation functions (`CONVERSATION_SITES`) | Hooked (it reads arguments by name and only passes them to the layer's `prompt` / `notes`. The text to add is prepared by the layer's MOD) |
| `talk_summary` | `conversation_resolver` and `llm_manager:send_request` | Hooked (it looks only at the request's name, type, and whether there is a system message. `player_engaged` reads the Japanese action marker and the game's translation of the open/close notation. §3.3.16) |
| `arrivals.opening` | `conversation_starter` | Hooked (the first line of the last item that `keep_rest` replaces was a one-line cue in English too. §3.3.41) |

The return value of each part's `install` (the names of the wrapped targets) has the same content as before and returns only the Japanese targets.
The targets wrapped per language are retrieved with `items.wrapped_language_targets()` / `guards.wrapped_language_targets()` / `talk_summary.wrapped_language_targets()` /
`modnpc.wrapped_language_targets()` / `arrivals.opening_language_targets()`.
A gate (`gates.Gate`) also wraps, with the same wrapper, the targets returned by the function passed as `also=`; `Gate.targets()` returns all the targets currently wrapped,
and `Gate.wrapped_also()` returns the targets wrapped as the `also` part in the current generation (the return value of `install` stays `[target]`).

The language of the text a MOD on the integration API adds and the text it searches for is decided on the MOD's side (`req.lang` / `prompt_language()`).
The dicts passed to a MOD's function also carry a language decided in the same way (`info["lang"]` for `modnpc`'s `prompt` / `notes`, `talk["lang"]` for `talk_summary`, `call.lang` for `arrivals.opening`).
It is determined by the module of the wrapped function, so even when it differs from the display language (`prompt_language()`), it matches the language of the prompt actually sent.

#### Applying a wrap on a named prompt function to the per-language modules too (`llm.prompt_targets` / `llm.wrap_prompt`)

When a MOD wraps a function of the Japanese module by name, as in `ctx.wrap("scripts.llm.llm_manager:narrator")`, it is not called under English display (under English display `scripts.llm.english.llm_manager:narrator` is used).
The meaning of `ctx.wrap` (it wraps only the one named target) is not changed.
Changing it would make other people's MOD wraps that were not rewritten apply to English prompts too (a change of default; see §3.9).
A wrap that should also reach English display is switched to the following entry points.

```python
from instantale_modloader import llm

# Where you used to write ctx.wrap(TARGET, safe=True)(narrator)
@llm.wrap_prompt(ctx, "scripts.llm.llm_manager:narrator", safe=True)
def narrator(orig, *args, **kwargs):
    ...

# When you list them yourself
for name in llm.prompt_targets("scripts.llm.llm_manager:narrator"):
    ctx.wrap(name, required=False)(narrator)
```

| Name | Contents |
|---|---|
| `prompt_targets(target)` | A tuple of names that expands the named target to the Japanese module and the loaded per-language modules (the Japanese one first). `(target,)` if it is not a target of a per-language part |
| `wrap_prompt(ctx, target, **kw)` | A decorator that applies the same wrap as `ctx.wrap(target, **kw)` to the other names in `prompt_targets(target)` as well, switched to `required=False`. `target` itself is wrapped as passed. The return value is the decorated function itself |

`prompt_targets` includes a per-language name when that language's module is loaded and either of the following holds.

- A function of the same name exists and it is not the Japanese function itself (if it is the same function, wrapping the Japanese one reaches it through the alias swap)
- The module is in the middle of loading (`ctx.wrap` defers it, and wraps it in the re-apply at the end of loading)

A language that is not loaded (Traditional Chinese) is not included (the same as `language_targets`).
The English parts are loaded together with the Japanese ones, so even when the Japanese target was deferred right after launch, they are complete after the re-apply.
When a loaded module has no function of the same name (a function missing from the English version; see the table in GAME.md §2.12.3), it is not included, and one line `llm: <name> is not in the <language> prompts; ...` is written to `modloader.log` only once during an injection.
This is because leaving it to `ctx.wrap(required=False)` would produce a `skip wrap` WARN and an `UNRESOLVED` ledger entry at every injection, which cannot be told apart from a function removed by a game update.

Even under Japanese display, the English module's function is wrapped.
Under Japanese display the English prompt functions are not called, so the behavior does not change (and the number of re-wraps of send functions does not change either).
When a wrap is applied to English too, the Japanese matching and Japanese additions inside the wrap are applied to English prompts as well.
Replace them with the same rewrite that adapts the content of the wrap to English (branch on `req.lang` or `prompt_language()`).
A MOD that watches send functions uses `all_send_targets()` instead of `prompt_targets`, and a MOD that calls a function of the Japanese module directly uses `prompt_module()`.

#### Running a function missing from a language module through the Japanese function (`llm.lend_senders` / `llm.lending`)

The English module lacks some functions that the game calls (GAME.md §2.12.3).
When the same Japanese function runs in their place, that function looks up the send function of the Japanese module, which stays None in English.
`lend_senders` lends the current send function of the language module to the Japanese send function, only for the duration of the block.

```python
from instantale_modloader import llm

with llm.lend_senders("llm_manager", "en"):
    result = llm.manager().colosseum_enemy_generator(*args)
```

| Name | Contents |
|---|---|
| `lend_senders(part="llm_manager", lang=None)` | The block. `part` is a part in `LANGUAGE_PARTS` (an unknown name raises `ValueError`). Omitting `lang` means `prompt_language()`. The `with` value is the Japanese part's module (None if missing) |
| `lending()` | True while any `lend_senders` is lending |
| `lending_here()` | True while this thread is inside a `lend_senders` block |

Rules.

| Rule | Reason |
|---|---|
| While lending, the `watch_aliases` watchers and the `drift` patrol do not wrap send functions (the same `LATER` as during `rebuilding()`) | A watcher sees a value appear under the Japanese name and applies the MOD's wrapper. Applying it double-wrapped the language send function too through alias rebinding, and requests were routed under the Japanese name (VERIFICATION.md §3.151) |
| On exit, it restores the original value whatever came in between. It restores even when an exception is raised | The game in English does not set the Japanese send functions. Leaving the value would confuse the original value on the next lending |
| Lending is serialized by a lock. Nesting on the same thread passes | If two overlap, the one that exits first restores the value the other lent |
| In Japanese, when the part is not loaded, or when there is no language module, it lends nothing | There is nothing to lend. In Japanese, the Japanese send functions are used as they are |

Requests go through the language send function, but the Japanese function builds the body.
The windows (`on_request` and others) receive them with `req.borrowed` true, `req.lang` as `ja`, and `req.send_lang` as the sender's language.
A MOD that chooses the text to add and the markers to look for by `req.lang` looks for Japanese markers and adds Japanese text (English text does not get mixed into the Japanese body).
Because a Japanese prompt is sent through the English send function, the MOD adds the output language instruction (`add_language_rule` in the next section).
`151_` adds it when `req.send_lang` is not Japanese.
`151_` adds it only to requests made on a thread while that thread is calling the added function (it passes a callable to `managers` of `on_request`).
A game function can send its request under a name different from the function's name (`colosseum_battle_summarizer` uses `guard_battle_summarizer`), so names cannot narrow it.

#### Output language instruction (`llm.language_name` and others)

A prompt that a MOD builds itself (one passed to `llm.ask`) is written in Japanese, and one line with the output language instruction is added only when the display is not Japanese.

```python
message = llm.add_language_rule([{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
limit = t.pick({"ja": 120, "en": 300}, _lang=llm.prompt_language())   # The MOD holds a per-language value for the character limit. A language without one uses the English value
mark = llm.for_language({"ja": "【土地情報】", "en": "【Region information】"})   # None for a language without one
```

| Name | Contents |
|---|---|
| `language_name(lang=None, *, source=None)` | The language name to embed in the prompt (`日本語` / `英語` / `繁体字中国語` / `ロシア語`). A language not in the table gets `LANGUAGE_NAME_FALLBACK` (`英語`). If `source` is not Japanese, the name is in English (`LANGUAGE_NAMES_EN`; `English` for a language not in it) |
| `language_rule(lang=None, *, source=None)` | An empty string when the language is the same as the prompt's source language (`source`; Japanese if omitted). Otherwise one line with the language name filled into `LANGUAGE_RULE`. If `source` is not Japanese, the wording is the English `LANGUAGE_RULE_EN` |
| `add_language_rule(message, lang=None, *, source=None)` | A copy with `language_rule` appended, after one newline, to the end of the first system message of messages (or the first user message if there is no system message). It does not modify the game's list and dict (copied in the same way as `edit_turn`). If the instruction is empty, there is nowhere to add it, or it is already there, it returns `message` as is |
| `for_language(table, lang=None, *, fallback=None)` | The value for that language from `{"ja": …, "en": …}`. If `fallback` is omitted it returns None when there is none (it falls back to neither Japanese nor English; this differs from `i18n.translator().pick`). This is so that a Japanese marker does not stand in as a marker for matching an English request. If `fallback` is given a language code, then when that language has no row (the value is None) the row of that language is used |

For `language_name` / `language_rule` / `add_language_rule`, omitting `lang` gives `output_language()` (the screen language); for `for_language` it gives `prompt_language()`.

A MOD that wrote its prompt in English (`"source_lang": "en"` in `mod.json`. §5.17) passes `source="en"`.
Under Japanese display an instruction to write in Japanese is added in English wording, and under English display nothing is added.

```python
message = llm.add_language_rule(message, source=i18n.source_lang(__file__))
```

For a language that is not in a MOD's per-language text (text added to the prompt, character limits, fallback names), fall back to English.
Text keeps the Japanese original in the code, writes other languages in `lang/<language>.json`, and is looked up with `t(original, _lang=language)` (§5.17). Values that are not strings (word lists, numbers) stay as a table in the code and are looked up with `t.pick(table, _lang=language)`.
The loader's own per-language tables (`lang` of `expressions.guide` and `prices.inn_room_name`) are likewise aligned to fall back to English.
The previous version fell back to the Japanese original (`for_language(..., fallback="ja")`). The game's prompt modules are Japanese, English and Traditional Chinese, and ru uses the English parts, so English is closer than Japanese.
For a table where substituting another language's value would cause trouble, such as matching markers, use `for_language` without `fallback`, or search through the `prompts` window (§5.18).

| Rule | Reason |
|---|---|
| `LANGUAGE_RULE` is "Do not translate names and ids that appear in the input; copy them as they are. Write newly written text (including descriptions and dialogue) and newly created names in {language}." (the original is the Japanese sentence) | With the previous wording (all text visible to the player, names included, in the specified language), a prompt that makes the model copy names and ids (the trait names of 346, the ids and names of 403) risked having the names translated. The rule for copying is held in this one line, and the same rule that each MOD had been adding was removed |
Under `ru` display, the instruction with `lang` omitted is in Russian. The game's sender (`localized_request`) adds an instruction in the same direction, so two instructions go in (the language of the answer has not been measured).

The character limit is held by the MOD as a per-language value and looked up with `llm.for_language` (the loader has no multiplier hook).
The wording is provisional and has not been measured.
To change it, edit one place: the constants `LANGUAGE_NAMES` / `LANGUAGE_NAME_FALLBACK` / `LANGUAGE_RULE` in `llm.py` (the English wording is `LANGUAGE_NAMES_EN` / `LANGUAGE_NAME_FALLBACK_EN` / `LANGUAGE_RULE_EN`).
The number of characters actually returned for the instructed character count has not been measured (there is one case where an instruction of 750 characters or fewer in `321_` got 1025 characters in English).

#### Asking the LLM a single question from a MOD (`llm.ask`)

```python
from instantale_modloader import llm

text = llm.ask(ctx, "mod_my_question", [{"role": "user", "content": "..."}],
               timeout=30, label="my mod", write=write)

structure = llm.create_structure(ctx, "MyAnswer", {"attribute": (str, ...)})
data = llm.ask(ctx, "mod_my_question", message, timeout=30, structure=structure)
```

| Rule | Reason |
|---|---|
| Pass `timeout` as a keyword (no default is provided, so it cannot be omitted) | It is a guide for the wait. When it passes, a WARN is logged and the wait continues (it is not cut off. VERIFICATION.md §3.101). So that a request that has stalled can be told apart by the WARN, always decide a guide and pass it. It is not passed to the game's send entry (so that it is not cut off by providers that honor it) |
| Pass `message` as a list | Passing a string as is gives `TypeError` in `send_request_on_id` (GAME.md §2.12) |
| Make `manager_name` a name dedicated to the MOD | They are saved separately under `output_data/`, so the quality can be checked later |
| Do not use `Literal` in the structured output type | An empty `Literal[]` is rejected by pydantic and the whole game crashes (confirmed with `203_probe_create_model`). Make the type `str` and check the selectable values on the receiving side |


`timeout` is a guide for the wait and does not cut off the wait.
The game's send function receives `timeout` but does not cut off the wait
(in main_026, both cloud and local waited for the reply to the end even with `timeout=0.5`; GAME.md §2.12, "Sending and waiting").
`ask` does not cut it off either. It calls the send function on another thread, logs one `still waiting` WARN once `timeout` seconds have passed and keeps waiting, and when the reply comes it logs another WARN, `returned after`.
It does not cut off because local speed differs by several times depending on the GPU, and a MOD's `timeout` is decided from measurements in a limited set of environments.
If it cut off, the MOD's feature would stop working every time in a slow environment (a larger harm than a reply never arriving. VERIFICATION.md §3.101).
A MOD that calls the send function directly takes the same form (`335_`).

`None` is returned on a communication error and the like.
To handle cases differently by cause, pass `errors=[]`, and the exceptions raised by the send are accumulated there
(`403_` gives up structured output only on `TypeError` and does not give up on a timeout).

#### Reading the reply (`llm.parse_json` / `llm.strip_fence` / `llm.truthy`)

```python
data = llm.parse_json(raw)                  # One dict, beyond the fence and preamble
body = llm.strip_fence(raw)                 # Only strips the code fence (for MODs that can also accept plain prose)
changed = llm.truthy(data.get("changed", True))                  # An unrecognized word becomes True
violation = llm.truthy(data.get("content_violation"), unknown=False)  # An unrecognized word becomes False
```

Even if you make a request saying "return only JSON", the model wraps it in a code fence and writes a preamble.
An implementation that strips by listing language names as fixed values breaks the JSON when a language name that is not in the list (```` ```JSON5 ````) is written.

The `unknown` of `truthy` is decided by the meaning of the field, so think about it instead of leaving it to the default.
Falling back to False for `changed` throws away the extracted content,
and falling back to True for `content_violation` erases ordinary lines of dialogue.
The words read as false include `いいえ` ("no") (since v1.15.1, because `338_` has the model answer with `はい` / `いいえ`, "yes" / "no").

The difference from `as_dict` is whether the input is an object or text.
`as_dict` normalizes an object that came back (a pydantic model, a dict, or a JSON string),
and `parse_json` adds "pick one JSON out of the text" after that
(it is used to make a single exit for the structured and unstructured routes.
If validation were written separately for each of the two routes, fixing only one would let things slip through).

#### Reading an integer answer (`llm.whole`)

```python
step = llm.whole(data.get("step"), -2, 2)                  # A step, scale, or increment. Clamped to the range
stance = llm.whole(data.get("stance"), choices=(2, 1, 0))   # One of the fixed values. None if it is none of them
```

`whole(value, low=None, high=None, *, choices=None)` normalizes an integer the model returned.
If it cannot be read, it returns None instead of raising.

- A boolean is None (it is a kind of `int`, but it is not an answer for a step)
- A string has surrounding whitespace and a leading `+` removed (`"+2"` / `" 3 "`)
- It is made a number with `float()` and then an integer with `int()`, and a fraction is truncated toward 0 (`"2.7"` gives 2, `-2.7` gives -2)
- Anything that does not become a number, NaN, and inf give None
- If `low` / `high` are passed, the value is clamped to that range (a side that is None is not clamped)
- If `choices` is passed, a non-integer fraction becomes None instead of being truncated, and if the value after clamping to the range is not in `choices` it becomes None (reading 1.5 as 1 would be a different choice)

It does not round.
Use it in place of the form MODs used to write: wrapping `int(float(...))` in `try` and clamping with `max` / `min`.
To only read a numeric string without changing its type, use `frames.to_number` (§5.2).

#### The LLM the game has selected (`game_choice`)

```python
llm.game_choice()   # {"inference": "cloud_api_key", "provider": "Claude API", "model": "claude-sonnet-5"}. None if unreadable
llm.CLOUD_API_KEY   # The value of inference that means "cloud with an API key"
```

It reads `ai_setting` in `config.json` (read the same way as `imagegen.backend`; §5.11).
`provider` and `model` match the notation on the game's settings screen.
Switching the LLM restarts the game, so reading once at injection time is enough.
Unlike `is_cloud_runtime()`, it can be known without waiting for the first LLM request (`136_` uses it to show things on the title screen).

#### The route that constrains types with a grammar (`is_grammar_runtime`)

```python
llm.is_grammar_runtime()     # Is it the built-in llama.cpp, or an arbitrary OpenAI-compatible server (such as LM Studio)
llm.is_any_server_runtime()  # Is it an arbitrary OpenAI-compatible server
```

On both routes the output is constrained by a grammar built from the return type.
Putting an upper limit on the number of items (`maxItems`) in a type's array makes it impossible to start writing elements beyond the limit.
An array without a limit can have the model keep writing more until it uses up the context length (`139_`. [VERIFICATION.md §3.135](../verification/3.135.md)).
Whether a MOD puts an upper limit on its own type is decided by this, not by `is_local_runtime()` (`339_`).
`is_local_runtime()` covers only the built-in llama.cpp, so it misses compatible servers.

The decision is True if `is_local_runtime()` or `is_any_server_runtime()`, and False if `is_cloud_runtime()`.
If still undecided, it is whether the `inference` of `game_choice()` is something other than `cloud_api_key`, or the `provider` is `任意OpenAI互換サーバー` (an arbitrary OpenAI-compatible server) (`llm.ANY_SERVER_PROVIDER`).
If `config.json` cannot be read it is False (the side that puts no limit).

On the compatible-server route, the game does not write the type's description into the prompt (the built-in route writes it; for the cloud, the API shows the type to the model).
Guidance placed in the type's `description` does not reach the model on this route, so also put it in the prose of the prompt (`342_` / `347_`).

#### The upper limit on text added to a request (`text_limit`)

```python
llm.runs_bundled_llm()   # Is inference running on the llama.cpp bundled with the game
llm.text_limit(600)      # 600 for the bundled llama.cpp, None (do not cut) otherwise
```

A function so that text a MOD adds to a request (such as the world overview) is cut by character count only when the bundled llama.cpp is used (v1.19.0).
The decision is `is_local_runtime()`, then `is_cloud_runtime()`, and if still undecided, whether the `inference` of `game_choice()` is `local`.
If `config.json` cannot be read it falls back to the bundled side (the shorter one).

The bundled MODs have not used it since v1.20.0.
This is because it was measured that the bundled llama-server's context length (`--ctx-size 16384`; GAME.md §2.12.1) can hold even the full world overview added in ([VERIFICATION.md §3.95](../verification/3.95.md)).
It is a public API, so it is kept with unchanged behavior and will be removed in v2.0.0 (§3.9, "Things to be removed in the next API (v2.0.0)").

### 5.4 `instantale_modloader.state`

Used by MODs that keep data separately for each world.
`world_key(app)` and `world_filename(key)` decide which file it is,
and `WorldStore` handles reading and writing it.

```python
from instantale_modloader import state

worlds = state.WorldStore(ctx, "npc_profiles", order=ordered_bucket, write=write)

key, bucket = worlds.of(app)      # (key, saved data) of the world the player is in now
bucket[npc_id] = record           # The returned dict is the saved data itself
worlds.save(key)                  # Write it (`order=` fixes the ordering)
```

| Argument | |
|---|---|
| `dirname` | The folder name directly under `state/`. Use a name dedicated to the MOD |
| `suffix` | The extension (default `".json"`) |
| `own` | Whether it is the MOD's own records. `False` means "only read another MOD's records": it does not create the folder and `save()` is refused |
| `normalize` | Passed once, right after reading. Returns `(backup copy, whether it was fixed)`, and writes back if it was fixed (migration of an old form) |
| `order` | Passed once, just before writing. Fixes the ordering (so that diffs of `state/` are readable) |
| `write` | The MOD's own log function. Emits one line when a write fails |

The lock (`worlds.lock`) is exposed as an `RLock`.
A MOD that wants to wrap "read, modify, write" in a single lock uses it as `data_lock = worlds.lock`.

There are two rules for reading another MOD's records, and `own=False` takes care of both:

- It does not create the folder. It does not leave an empty folder in the `state/` of someone who has turned the other MOD OFF (§3.11)
- It reads with `load(key, fresh=True)`. The other MOD rewrites it in a worker,
  so it re-reads only when the modification time and size have changed

When appending to another MOD's records, do not write the file directly; get the other MOD's `WorldStore` with `state.owner_of(folder name)`
and go through it (`323_` copies memories into the records of `311_` / `403_`).
The other MOD remembers the records it read, and at its next `save` it overwrites with what it remembers,
so anything written only to the file is lost. A MOD's own records (`own=True`) are added to this registry when they are created.
If it is None, the other MOD holds no records in this process, so writing the file directly is fine:

```python
owner = state.owner_of("npc_profiles")
if owner is not None:
    with owner.lock:
        owner.load(key)[npc_id] = record
        owner.save(key)
```

The ordering passed as `order=` can be written with `state.ordered`:

```python
RECORD_KEYS = ("name", "kind", "since", "notes")

def ordered_bucket(bucket):
    return {key: state.ordered(record, RECORD_KEYS) for key, record in bucket.items()}
```

`ordered(record, keys)` returns a new dict that has only the keys present in `record`, in the order of `keys`.
Keys that are missing are not added.
Keys that are not in `keys` are not discarded; they are moved to the end in their original order (so that a field added in a later version is not erased by the ordering of an older version).
The values inside are not copied (they point to the same objects).
If the input is not a dict, it returns `{}`.
Use it in place of the form MODs used to write: a function that re-sorts each saved copy one by one.

To keep counts or saved copies across re-injection, put a container in an attribute of `sys` (§3.5).
Place it uniformly with `state.process_store`:

```python
store = state.process_store("_instantale_my_mod", {"logged": 0, "seen": set(), "lock": threading.Lock()})
```

| Situation | Behavior |
|---|---|
| The attribute is missing or is not a dict | Create it from `defaults` and place it |
| It exists | Fill only the missing keys and the keys whose type changed with the values from `defaults`. Other keys (counts, saved copies, unknown keys) are kept |
| A key whose default is None | Filled only when absent (checking the type would reset it to None every time) |
| `True` in a key whose default is 0 | Kept (`bool` is a child of `int`, so the answer of `isinstance` is left as is) |
| `isinstance` fails but the class's module name and `__qualname__` are the same | Kept (when re-injecting by hand the module is re-read, and an instance placed by the previous generation becomes an instance of a different class) |

The default container values (dict, list, set, bytearray, deque, and weak-reference containers) are placed as a shallow `copy.copy`, so making `defaults` a module constant does not share them.
Locks, `threading.local`, `random.Random` and the like are placed as they are.
If a container placed by a MOD of an earlier version is used without checking its type, a key that changed from a flag to a set raises `TypeError` (this happened in `129_`).
Use it in place of the form MODs used to write: checking `getattr(sys, name, None)` with `isinstance(store, dict)` and then `setdefault`.

#### The playthrough key (world x protagonist)

When the protagonist dies, a new protagonist can be created again in the same world.
The game rebuilds the save from `world_data.json` (the same world, initialized; GAME.md §2.32).
With a key that is only the world name, buildings the previous protagonist built and contracts they made
are carried over to the new protagonist (the real game, `331_`).

```python
key = state.playthrough_key(app)                     # "<world name>×<protagonist name>"
key = state.playthrough_key_of_dict(save_data_dict)  # Use this one inside `World.__init__`
```

| What is kept | Key |
|---|---|
| Per-world settings (BGM, currency unit) | `world_key` (kept across playthroughs) |
| Things with the same lifetime as the save (buildings, keepers, contracts, ledgers, equipment positions, opened roads, rewritten guide text, inn regulars, quest origins, shop restock dates, reputation and epithets, the travel ledger) | `playthrough_key` (`modfacility` / `modnpc` / `301_` / `312_` / `317_` / `321_` / `325_` / `326_` / `327_` / `330_` / `331_` / `333_`) |

A MOD that switches from a key that is only the world name to the playthrough key looks the key up with `WorldStore.playthrough`.
If a file made by a previous version with only the world name remains, all of it is moved as belonging to the protagonist currently playing,
and the original file is deleted (`adopt`; if it were left, it would be handed over again to the next protagonist created in the same world):

```python
key = worlds.playthrough(app)                   # Normally
key = worlds.playthrough(app, save_data_dict)   # Inside `World.__init__`
bucket = worlds.load(key)
```

It moves only when the playthrough file does not exist yet, and it checks once per process for each key.
When the protagonist's name cannot be read and the key stays as the world name, it does not move.

It also does not move when a record of another protagonist's playthrough in that world exists anywhere in `state\` (`state.other_playthroughs`).
A file with only the world name does not reveal its owner from its contents, and if another playthrough exists,
it may have been the continuation of that protagonist's play.
In the real game, a dead protagonist's guide text, opened roads and companion equipment positions were carried over to a protagonist re-created in the same world.
Even if the owner fails to move something, it just starts from empty, which costs less than handing over another protagonist's progress
(the same judgment as `world_filename`).
When it does not move, it leaves one line with the playthrough it found attached.
`333_` tells the protagonist's part apart by name, so it moves only the protagonist's part even under the same condition and leaves the companions' part (`npc:<id>`).
`333_` used to keep multiple owners (the protagonist and companions) in the world-name file, so it has its own way of moving that moves only this protagonist's part.
The `quest_clients.json` of `301_` is one file for all playthroughs, and it moves the keys inside by its own means under the same rule (it also does not move when the file contains the key of another playthrough of the same world).
A side file of the same playthrough (`<key>.cast.json` / `<key>.reroll.json`; the stem is `<key>.cast`) is not counted as another protagonist's playthrough.

- The protagonist's name is, in order, `save_data_dict["player_data"]["name"]` then the runtime `app.player.name`. If neither is readable it is only the world name (the same file as before)
- While a new protagonist is being started (inside `start_game`), the name on the creation screen is used (`state.new_game_player`). The save passed to `World.__init__` during this time does not yet have the protagonist's name, and if re-created without closing the game, `app.player` is still the previous protagonist (GAME.md §2.32). The loader records the name from the return value of `scripts.create_world:CharacterVM.to_dict`. During this time `playthrough_key(app)` does not look at `app` and returns using the world being started and that name. `adopt`, which moves records that have only the world name, moves only the records of the same world as the key's world
- Inside `World.__init__`, the `app` dict and `player` may still point at the previous playthrough.
  Pass the argument `save_data_dict` to `playthrough_key_of_dict`, and carry that key around during the rebuild (the `keyed` of `modfacility` / `modnpc`, and `state["key_override"]` in `330_` / `331_`)
- Building and keeper ids overlap across playthroughs (`<land>-<number>`). The registry is one per process, so layers are registered again on every load (`keepers_registered.clear()` in `331_`). `modfacility.forget` also discards the copy of the record, and a new building uses `spawn(fresh=True)` so as not to use the copy (if it were kept, the new protagonist's inn would be built under the previous protagonist's inn's name. The real game)
- Re-creating with the same name gives the same key (the save has no playthrough id, and both `original_ability_scores` and `age` change while playing). The previous playthrough's records are set aside by the loader when a new protagonist is started (see "Setting aside records when a new protagonist is started" below)
- If a MOD keeps in the process only an entity that goes into the save (the items in the equipment slots of `333_`), hook `World.__init__` and discard it even when loading the same playthrough. If kept, an item obtained after the save is picked up again from the retained entity and duplicated

#### Setting aside records when a new protagonist is started

The game has one save per world, and starting a new protagonist rebuilds the save from the skeleton (GAME.md §2.32).
At this point, every playthrough record of that world has lost its corresponding save.
Re-creating with the same name gives the same playthrough key, so if the records are left as they are, the previous protagonist's records are handed to the new protagonist
(the report in `407_`. Only the "handed over" flag remained, the items were not in the new save, and the equipment slots stayed empty and were not re-created).

So within `start_game` (the loader's integration API `loads.NEW_GAME`; §3.3.21), before the registered earlier processing,
the loader moves that world's records to `state/_retired/<world>/<date and time>/<original relative path>` (`state.retire_world`). It does not delete them.

| What is moved | How it is decided |
|---|---|
| Files with a playthrough key (`<world>×<protagonist>…`, side files too) | In any folder. Regardless of the protagonist's name |
| Files with only the world name (`<world>` plus `.json` / `.jsonl` / `.cast.json` / `.reroll.json`) | Only folders declared `"save"` with `"state_lifetime"` (§3.11), and the loader's own records (`state.LOADER_SAVE_DIRS`) |

- After moving, all caches of this process's records (`WorldStore`, those registered in the `state.owner_of` registry) are discarded. If they were not, a `WorldStore` that remembers the previous playthrough's contents would recreate the file at its next `save`
- `other_playthroughs` also counts a set-aside playthrough as another playthrough. Old records with only the world name that remain after the set-aside are not moved to the new protagonist
- A MOD that keeps records per key inside one file (`quest_clients.json` of `301_`, `road_travel.json` of `307_`), and a MOD that also keeps records in memory outside `WorldStore` (the pursuers of `122_` and `336_`, the loader's haggling pin), discard `call.world`'s part themselves in the `before` of `loads.NEW_GAME`. The part they discarded is written into the same set-aside folder with `state.retire_entries`. `state.key_in_world` tells whether a key belongs to that world
- `323_` marks the reservations placed in that world as `終了` (ended) (it does not place them again; a reservation not yet placed is placed in the new protagonist's world)
- The world name is decided by the argument of `start_game`. If it disagrees with the `world_key` of the world that started, a WARN is left in the loader's log
- The loader installs the common hook for `NEW_GAME` at every injection (the set-aside runs even if no MOD registers)
- Continuing (`load_game_new`) does not go through `start_game`, so nothing is moved (VERIFICATION.md §3.129)

#### Records held by loader modules (`SysWorldStore`)

`modnpc` and `modfacility` keep per-playthrough records in an attribute of `sys`, and hold them across re-injection.
The wiring is the same; only three names differ (the `sys` attribute name, the `state/` folder name, and the attribute name of the key used during a rebuild).

```python
_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)
_stores.bind(ctx, write)     # `install` calls this every time. From the second time on it reconnects the same saved data to the current `ctx`
_stores.store()              # The saved data. None if `bind` has not been called yet
_stores.bucket(app)          # (playthrough key, saved data). (None, None) if the playthrough is unknown
state.jsonable(value)        # Is it a value that may go into the saved data (only things that can be made JSON)
```

The key used during a rebuild is set with `with modfacility.keyed(key):` / `with modnpc.keyed(key):`.
While it is set, `bucket` prefers that key.
On exit it returns to the value from before entering (nesting does not erase the outer key). If the key is empty, nothing is set.
The loader's own rebuilds (`world_init` / `restore_world`) also go through this.
When a MOD hooks `World.__init__` directly and calls `spawn` / `place` after orig,
it surrounds both with the key decided by `playthrough_key_of_dict` from the argument `save_data_dict`
(the key set by the common hook is gone inside orig. For an example see `world_loaded` in `331_`).

#### Overlaying per-world settings in the game (`WorldSettings`)

The difference that the per-world screen of the settings screen (`modtool.world_settings_main`; §3.12.1) wrote to `state\<dirname>\<world>.json` is overlaid on the bulk settings inside the game, only while the current world is the one in question.

```python
def apply(ctx):
    settings = state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

    def enabled(app):
        settings.refresh(app, globals())   # Put the current world's values into the module's constants. Returns whether they changed
        return bool(ENABLED)
```

| Argument | |
|---|---|
| `dirname` | The folder name under `state\` (`modtool.state_dirname(MOD_DIR)` on the settings screen. The MOD's name without the number) |
| `names` | The names of the settings that can be changed per world |
| `base` | A dict holding the bulk settings values (usually `globals()`). The `names` part is copied and held when it is created. Names not in `base` are dropped, and if `write` is given a WARN is written |
| `write` | The MOD's own log function. When a value of the wrong type is discarded, a WARN is written once per combination of world, name, and value. It may be omitted |
| `aliases` | `{old name: new name}`. A value written under the old name is read as the new name's value (the new name takes precedence) |
| `check` | `check(name, value, base) -> bool`. Used in place of the default type check. If true, the value is used as is. If it raises, it is logged and the value is not used |
| `follow_file` | True (the default) looks at the file's modification time and size on every call and re-reads it if changed. False reads only when the world changes |

| Method | Returned value |
|---|---|
| `values(app)` | `{name: value}` of the current world. All items are present (an item with no saved copy gets the bulk setting) |
| `value(app, name, default=None)` | One item of the current world. `default` for a name not in `names`. This is the form for looking up each time |
| `overrides(app)` | Only the items that differ from the bulk settings (for logging) |
| `refresh(app, target=None)` | Reflects the current world's values in `target`, and returns True if they changed since the last reflection. If `target` is a dict it uses `update`, if callable `target(values)`, and if None it only returns whether anything changed |
| `forget()` | Discards the remembered values and the reflection marker. The next `refresh` always reflects again |
| `record(world)` / `world(app)` | That world's saved copy (a copy) / the current world's key (`world_key`) |

The reason `base` is copied when it is created is that `refresh(app, globals())` overwrites the same dict (if read later, the previous world's individual values would be mistaken for the bulk settings).
The loader writes the bulk settings into the module's constants before calling `apply()` (§3.8), so create it inside `apply()`.
Do not create it at module top level.

The default type check (`WorldSettings.accept`):

- An item with no saved copy and an item that is `null` stay at the bulk setting
- If `type(value) is type(bulk setting)`, it is used (a bool is not let through as an int; the same as how the settings screen reads)
- int and float are accepted interchangeably and converted to the bulk setting's type.
  For an int setting, a non-integer float, `nan` and `inf` are not accepted (truncating would run with a number different from the one written)
- Anything else goes back to the bulk setting.
  For an item whose bulk setting is None, no value passes the default check

What `refresh` compares is `(world, set of values)`, and if the world changes it returns True even if the values are the same.
The first time it always returns True (it reflects even when the values are the bulk settings).
If the reflection raises, it is logged and False is returned, and the next call reflects again.
If `app` is None it returns the bulk settings (it does not look for the app with `ui.find_app()`; if needed, the caller passes it).
The container for saved copies is, as when reading another MOD's records (`own=False`), read-only: it does not create a folder in `state\` and is not entered in the `owner_of` ledger.
Use it in place of the form MODs used to write: keeping the world key and the saved copy's signature themselves and rewriting `globals()`.

### 5.5 `instantale_modloader.jobs`

Takes heavy processing such as waiting for the LLM off the game's thread and works through it serially.

```python
from instantale_modloader import jobs

worker = store["worker"] = jobs.rebind(
    store["worker"]
    or jobs.Worker(ctx, compile_area, name="area_chronicle",
                   label="area chronicle", key=job_key,
                   max_pending=MAX_PENDING, on_drop=note_dropped),
    ctx, compile_area, write, on_drop=note_dropped)

if worker.enqueue(job):
    write("Compilation reserved: ...")
```

It takes on five things:

1. **Serialize** (local inference contends for a single model, so running in parallel does not make it faster)
2. **Drop the oldest when it overflows** (so that continuing a conversation while inference does not return does not pile up without limit)
3. **Do not queue a job with the same key twice** (when `key=` is passed. Both while waiting and while being processed)
4. **End the thread by itself when there is no job** (so that a previous generation's thread is not left behind when re-injecting)
5. **Catch exceptions and continue** (if one failure stopped everything after it, nothing would appear to happen from the player's side)

What remains on the MOD's side is only what to log (`on_drop` / `on_done` / the return value of `enqueue`).

With `rebind`, the new `run` takes effect from the next job taken out after the reconnection.
A job that has already started runs to the end with the previous generation's `run` (there is no means to stop a running job).

`on_drop` / `on_done` are also closures inside `apply()`, so what you passed when creating it is passed again when reattaching.
If you do not pass them, the previous generation's remain, and even after re-injection only the post-completion processing keeps running with the old version
(in `408_`, the portrait reload never ran).

Reattach with the function `jobs.rebind(worker, ...)`, not the method `worker.rebind(...)`.
A Worker stays in the process, so when re-injecting into the same game, what arrives was created with the previous version's loader class.
That method does not accept `on_drop` / `on_done`, and passing them raises `TypeError` and brings down the whole `apply()`.
The function puts them directly into the attributes if the method does not accept them.

Place both `Worker` and `WorldStore` outside `apply()`.
`apply()` is called many times in one process (§3.5), so
creating them inside would multiply threads, and the lock would become a separate instance,
which would let the same file be read-modify-written without mutual exclusion.
Place them on the process side (an attribute of `sys`) and reconnect them to the
current generation with `rebind(ctx, ...)` on every `apply()`.

### 5.6 The in-game date (`ui.game_day`)

```python
day = ui.game_day(app)      # None if unreadable
```

There is one date per world (`world.days_elapsed`; GAME.md §2.16),
and what advances it is `InstantaleApp.elapse_days`.
It accepts either `app` or a `World` instance (when hooking `World.__init__`,
`app.world` is not filled in yet).
When the runtime world does not exist yet (in the middle of a load), it takes the value from `world_dict["world_data"]`.

### 5.7 `instantale_modloader.modnpc`

NPCs that only MODs have, and layers onto regular NPCs (prompts and hooks).
The opposite of `npcs.make_npc` (§3.2.3; the real one that remains in the save), and they do not appear in places where the game looks things up by id.

> What is not kept are mechanical references (entries of `npcs`, `party`, button arguments, enemy dicts),
> the ones that would crash by looking up the roster at load time.
> Records of what was played (other residents' `current_log` / `life_log`, the player's memories)
> keep the name and are not erased. They are text the game wrote, and are treated the same as a resident who is gone
> (see "Remaining traces" below). It is not "leave nothing at all in the save".

```python
from instantale_modloader import modnpc

def apply(ctx):
    modnpc.install(ctx, write=write)          # The common hook. One, no matter how many MODs call it

    npc_id = modnpc.register("330_my_mod", key="innkeeper",   # mod:330_my_mod:innkeeper
                             fields={"name": "宿の主", "profile": "..."},   # Initial values when building
                             on={"world": on_world}, notes=add_rumor)
    modnpc.spawn(app, npc_id)                 # Build it and put it in world.characters
    modnpc.place(app, npc_id, area_id, facility_id, owner=True)

    modnpc.register("330_my_mod", npc_id="42", notes=lambda info: "…")   # Add to a regular NPC's prompt

    taken = modnpc.names_in_use(app)          # Before creating a person. Material for deciding the name
```

Make a name unique within the world.
A MOD that creates people looks at `names_in_use(app)` before deciding a name.
What it gathers are the runtime roster, the raw data of the save, those NPCs registered by other MODs who are in the current world (listed in the roster or placed somewhere), and the player's name.
The registry keeps layers across worlds, so counting every layer's name would rename a current character because of overlap with a character of a playthrough read earlier.
When calling from inside `World.__init__`, use `names_in_use(app, world=self, save_data_dict=save_data_dict)`, which makes it read the raw data and the protagonist's name from the save in the argument.
If names overlap, two people share what the game places by name.
Portraits are placed in a folder named after the character (`characters\<name>\`; GAME.md §2.31),
and if it does not exist one is created and then reused, so a character who later appears with the same name gets the face of the character who was there first
(the real game. The contents stay the person's own, and only the face is the same; VERIFICATION.md §3.68).
For characters that already overlap, `330_` / `331_` change the name to a free one when they install them.
MODs do not know each other's rosters (§3.2.3), so the aggregation across them is held by the loader.
So that a rebuild does not avoid your own name, pass your own id to `skip`.

| What | What happens |
|---|---|
| id | A string `mod:<owner>:<key>`. Its namespace is separate from integer serial numbers |
| `fields` | Initial values when building, given by the save's field names (the 33 fields of `npcs.NEW_NPC_TEMPLATE`). If the record has a copy, that takes precedence (treated the same as the game's "values at new creation") |
| Raw data | `spawn` places a copy of the 33 fields (`plain_data`) as the same dict in `save_data_dict['npcs']` / `world_dict['npcs']`. The game's detail generation (`generate_npc_detail`) writes there |
| Initial relationship | `plain_data` writes `default_relationship()` to `relationship`. It is a copy in which the emotion and relationship words of `DEFAULT_RELATIONSHIP` (`警戒心がある` / `初対面`; a public constant whose values stay as the Japanese originals) are put through the game's translation (`i18n.game`), and in an English world it is `Wary` / `Stranger` (the relationships of NPCs in the saves of English worlds were written with these words). Under Japanese display it has the same content as `DEFAULT_RELATIONSHIP` |
| Saving | The common hook copies the entity into the record (`snapshot_all`), removes it from facilities and keepers, replaces the roster and the raw-data dict with `_RosterView` (hidden in iteration, but retrievable by id) (with `"modnpc_lift_roster": false` in `settings/loader.json` it is not replaced. This is for measurement, and the default is to replace), also removes it from other containers where ids appear (choices, free input, the party, enemies in battle; `scrub_saved_refs`), and restores it after saving |
| Loading | The entity is discarded, `on["world"]` arrives at the layer, and it is rebuilt and placed from the record (`restore_world`. Only those whose owner's layer is registered) |
| Records | The loader keeps them in `state\modnpc\<world×protagonist>.json` (the playthrough key; §5.4) (`{id: {snapshot, spawned, place}}` per owner). A MOD's own continuing data (such as the investment ledger) goes in `state.WorldStore` (§5.4) |

The source of truth is the single entity.
The loader does not convert values or restore them.
A MOD's NPC is written directly into the entity, and at every save the loader copies the entity into the record (doing, in a different place,
the saving that the game does for regular NPCs). Writing a field of a regular NPC is a real change, and the game writes it into the save (restoring it is the responsibility of the MOD that wrote it).
It has no mechanism of "change a regular NPC's field only on screen without leaving it in the save". A round trip of swapping at runtime and restoring just before saving
creates synchronization bugs: erasing values the game wrote in between, surviving across worlds, and leaking depending on the timing of the save.
What is needed is about "disguise" and "event images", and both work in the form where the MOD rewrites the real one and restores it.

There is one layer per owner, and a registration with the same `(owner, id)` replaces the previous one.
`apply()` runs at every injection (§3.5), so if this overlapped, layers would pile up by the number of generations.

> The entity is discarded and rebuilt when that id's owner registers the layer again and the entity was built in a previous generation
> (`built_in != patch._generation`; the same rule as `modfacility`).
> Even if another MOD registers again a layer it lays over the same id (a MOD's NPC), the entity stays.
> If it were discarded by anyone's re-registration, every time `229_` laid something over a facility keeper (the keeper of `331_`),
> the reference would drop, `place` could not set `.location`, and the person would vanish from the conversation list.
> When only the reference has dropped and the entity is in the roster, `spawn` / `place` / `snapshot_all` adopt the roster's entity.
>
> The reason for looking at the generation is so that a MOD need not "register a layer only once".
> If it looked at "whether it was registered again", a MOD that registers a layer on every redraw would rebuild the `Character` every time.
> If a MOD avoids that by "registering only when the registry has no layer", the registry lives across injections,
> so the previous version's layer (`notes` / `fields`) stays on (the real game. The investor sentence added to the keeper of `331_`
> did not show up in the prompt even after re-injection).
> A MOD that does not want to flood the log can register just once with a set that starts empty on every `apply()` (`331_`).

> Only the person currently being talked to is excluded from the cleanup (`talking_with`). `in_conversation` is not a boolean but
> the id of the person being talked to, and the game can save and resume in the middle of a conversation (the flow is `current_conversation_history`).
> If the other person's id is removed from the flags and choices, loading cannot resume from the conversation.
> Only leftovers with nobody there are lined up (the real game. "The NPC disappeared").
> On load, `restore_world` restores the roster before the continuation runs, so the id resolves.
> References to a MOD's NPC who is not in conversation are removed.

> Belongings are converted into dicts item by item (`items_of` / `set_items` to `instantale_modloader.items`).
> `Character.inventory` is a container object (`ItemContainer`), and the items inside are also `Item`
> objects, and neither can be converted to JSON, so recording them as they are would lose all the belongings
> (the shopkeeper of `331_` had seven items but the record was empty).
> What is recorded is a dict of the same 12 fields as the save, and what restores it is the game itself (`generate_item_from_dict`).
> `Character.__init__` does not accept `inventory`, so it is put back in after rebuilding.
> This knowledge is placed in `items` in one place only (the storage of `330_` also calls it).

> The return value of an item-creating entry point is not an item (GAME.md §2.13.1.5).
> `generate_item_from_item_data` returns `(Item, key)` and `generate_item_from_dict` returns None, and in both cases the item goes into the belongings.
> A side that hooks an entry point and works on the item it made takes the item out with `items.made_item(entry point name, return value, args, kwargs)`
> (`args` are the positional arguments without `self`. For the dict entry point, it looks up the owner's belongings by the key that was passed in).
> Reading the return value as an item does not work (this occurred in the generation wrappers of the common hooks `prices`, `134_` and `409_`; VERIFICATION.md §3.121).

> The source of truth is the roster's entity.
> The game rebuilds the `Character` after detail generation (just before a conversation) and
> replaces `world.characters[id]` (the real game, `331_`. `config['difficulty_level']` changed and
> it became a different object). If you trust only the record's reference, the person you thought you placed is nowhere.
> `_character_at` looks at the roster first and matches the record, and if it has been replaced, `replace_if_stale`
> puts it back at the record's placement (the common hook calls it right after detail generation).

Arguments of `register`:

| | Where it takes effect |
|---|---|
| `fields` | Initial values when building a MOD's NPC |
| `prompt` | The arguments of `llm_manager:conversation_*`. They are opened and passed by name, so both `messages` and `retrieved_knowledge` can be touched (GAME.md §2.24) |
| `hireable` | Whether the person can become a companion. False by default (see "People who can be hired" below) |
| `notes` | A function that returns text to add to the other person's background (`fn(info) -> str / None`). The common hook makes a copy only once, appends it to the end of `profile`, and replaces the arguments. It does not touch the real one |
| (`info`) | The dict passed to `prompt` and `notes`. `site` / `app` / `npc_id` / `character` / `args` / `owner`, and `lang` (the prompt language. It is the language of the module of the wrapped conversation function, decided the same way as `llm.Request.lang`). Choose the language of the text to add by `info["lang"]` (§5.3) |
| `on` | `world` / `conversation_start` / `conversation_end` / `detail` / `detail_done` / `image` / `save` |
| `place` | The facility roster and keeper, and the entity's `.location` / `current_node` / `current_area` (removing it restores the original) |

> Pass `world` to `place`.
> While `World.__init__` is hooked, `app.world` is still the previous world,
> and if you do not pass it, it places in the previous world's facility (the previous building remains there, so the lookup succeeds and the placement appears to succeed).
> The entity's `.location` becomes an old object, and the conversation list does not show that person
> (the list scans `world.characters` and checks each person's `.location` against the current facility).
> A side that judges whether it was placed by the record (`placed`) should also re-check against the entity after re-reading the world
> (the real game, `331_facility_investment`).

**Handle** (`modnpc.get(app, id)` returns `Npc`). The same shape for a ModNPC and a regular NPC. Both reading and writing pass straight through to the entity.

```python
npc = modnpc.get(app, "mod:330_my_mod:innkeeper")   # None if there is no one
npc.is_dead                                         # config['is_dead'] (read and write)
npc.profile / npc.skills / npc.image_src            # The save's 33 fields are properties of the same name
npc.physical_integrity                              # Attributes the loader does not know also pass straight through to the entity
npc.profile = npc.profile + "\n今日は休み"           # Write to the entity (for a ModNPC the copy gets the same value too)
npc.character / npc.config / npc.data / npc.snapshot()   # The entity / its config / the ModNPC's copy / the current copy
npc.in_world / npc.exists / npc.is_mod
npc.place(area, facility) / npc.despawn() / npc.unregister(owner)
```

The handle has no API that touches the raw data (the side written into the save).
`data` returns only a ModNPC's copy, and is None for a regular NPC.
To touch a regular NPC's raw data, use `npcs.make_npc` or `save_data_dict['npcs']` directly (it alters the save; cleanup is the MOD's responsibility).
HP is the triple `current_hp` / `max_hp` / `original_max_hp` (GAME.md §2.22. Moving just one breaks the game's invariant).
What goes into the copy is only fields that can be converted to JSON, and runtime objects such as `location` are held by the record of `place`.

#### Where to hide is not only the roster (confirmed with a real save)

Ids also appear in the free-input `PhaseSpec` (`function_correspond_to_input` and others), the party (`party` / `original_party`),
and the enemies in battle (`current_enemy_dict`).
`hide` removes ids from these three kinds only while saving (`SAVED_SPEC_ATTRS` / `SAVED_PARTY_ATTRS` / `SAVED_ENEMY_ATTRS`).
If you find a new container that holds ids, add it here.

Choices (`buttons` / `buttons_backup` / `buttons_backup_for_shopping`) are not removed.
`game_variables.buttons_backup` stores
`{"spec": {"cls_name": "ConversationStartManager", "args": ["35"]}}`.
If this is removed, saving while the `Talk` (`会話する`) list is displayed saves a list missing only the MOD NPC's entry,
and on load a screen with only `Cancel` (`やめる`) comes back (the real game. Saved with a keeper's list shown in a shop, then loaded).
The game can resume a save made with a list displayed, so this behavior is not broken (the same judgment as `in_conversation` in the middle of a conversation).
It is pressed after `restore_world` has restored the NPC, so the id can be resolved.

#### The rest of a conversation is not written to the save

The save file does not get the rest of a conversation, or the choices, that point at a MOD's person.
If they were written, reading the save with the whole loader removed would crash (the conversation partner is looked up in `world.characters`; with the loader removed there is no hook, so it cannot be avoided on load).
The values in the running `app` are not touched. Just before the file is written (`scripts.save_codec:write_obfuscated_json_file`), they are taken out of a copy of the dictionary that was passed in (`strip_talk_from`).

| Item in the save's `game_variables` | Value written |
|---|---|
| `in_conversation` is a MOD's person | `False`. `in_action_in_conversation` is also `False`, and `current_conversation_history` is empty |
| `buttons` / `function_dict_correspond_to_input` at that time | The values from before the conversation (`buttons_backup` / `input_backup`; the same ones the game puts back at the end of a conversation) |
| `buttons` / `buttons_backup` / `buttons_backup_for_shopping` | Buttons that point at a MOD's person are removed. If none is left, `Cancel` (`やめる`, `JustSetButtonToNormalPhase`) is put there. Its text is looked up in the game's translation table (`i18n.game`) |
| Any of the three free-input items (`function_dict_correspond_to_input` / `input_backup` / `input_backup_for_shopping`) points at a MOD's person | `FreeInputStart` |
| `pending_employment` points at a MOD's person | `None` |

The original values are kept in `state\modnpc\<playthrough key>.talk`, together with a stamp made from the written items and the elapsed days (`talk_stamp`, `keep_talk`).
On load, after `World.__init__` and after the people are restored, the kept values are put back into the save dictionary if the stamp matches the save (`put_talk_back`).
The game builds the choices and the rest of the conversation from there afterwards, so with the MOD still in, play starts on the same screen as before the save.

`modfacility` also takes the standing position inside a building out of the copy of the save at the same writer (§5.8).
Both rewrite the same items of `game_variables`, so `_savecopy` decides the order of taking out and putting back.
Writing goes conversation → standing position, and loading goes standing position → conversation.
The two gates wrap the same functions separately, and which one ends up outside depends on the order of the MODs that set up the gates.
So the nesting of the wrappers is not relied on: the outer wrapper passes the data through the stages (`_savecopy.stage`) in order, once.

- They are not put back into a save whose stamp does not match (played and saved again without the MOD)
- An item whose partner is not in the world is not put back (only the MOD that owns them was removed). For a list, only the entries of people who are there are put back
- The id of a MOD's facility (such as an argument of `MovePhaseManager`) is not treated as a person. What counts as a person is an id in the registry, and an argument of a conversation `PhaseSpec` (`Conversation…`)

#### People who can be hired (`hireable`)

By default they cannot become companions.
`InstantaleApp.add_party_member` is hooked to refuse, and a record is left (`on["party_refused"]`).
A companion presupposes raw data in `save_data_dict['npcs']`, and there is no need to let a shopkeeper or facility keeper be taken along.
Only for a person registered with `register(..., hireable=True)` do hiring, taking along, and parting go through the game's own processing.
Only the value in the owner's layer is looked at, so another MOD that adds a layer cannot make the person hireable.

People whose number and ids are decided during play, such as recruited adventurers, are handled with these three (`320_`, and the cellmate of `336_`).
People who are never companions (the assassins of `339_`) are handled the same way by passing `hireable=False` to `adopt` and `create` ("Making people who cannot be hired during play" below).

```python
OWNER = "320_guild_adventurer_recruit"          # goes into the record, so do not change it

def apply(ctx):
    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, write=write)       # bring back the people in the record without registering each one

npc_id = modnpc.create(app, OWNER, fields, area_id, facility_id,    # make and place. The id is assigned here
                       config={"level_of_detail": 1, "difficulty_level": 12}, write=write)
```

| Function | Role |
|---|---|
| `adopt(owner, ctx, *, hireable=True, on=None)` | Brings back the people of `owner` in the record on load. When re-injected without reloading, it also brings back those who are missing (`rejoin`). `on` also takes effect right away for people made with `create` |
| `create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True)` | Makes one person and places them in a facility. Same arguments as `npcs.make_npc`, on the side that does not remain in the save. With `enrolled`, also lists them on the land's adventurer roster. None if it could not be made |
| `settle(app, npc_id, area_id, facility_id)` | Moves them to a facility (through the game's `move_npc_to_facility`) |
| `enroll(app, npc_id, area_id)` | Lists them on the land's adventurer roster |
| `is_hireable(npc_id)` / `is_unhireable(npc_id)` | Whether it is a MOD person who can be hired / a MOD person who cannot become a companion |

Differences from other MOD NPCs:

| What | What happens |
|---|---|
| Building | Built by `World.generate_character`. Other MODs' hooks (renaming and so on) run the same as for a real one |
| Whereabouts | The game (hiring, parting, moving) and other MODs (journeys and so on) move them, so `place` is not used; it is read from the entity at each save |
| Saving | Also hidden from the party (`party` / `original_party`), those who left a battle and enemies who surrendered, and the adventurer rosters. The party is swapped for a `_RosterView`, so it can be looked up by id even during the save. Even the conversation partner is removed from the party and the rosters |
| Reading and writing during a save | The save runs on another thread, so the rosters and the party keep changing meanwhile. Only the ids that were removed are put back; people added or removed in between stay as they are. Iterating over `app.party` does not show hireable people, so count companions with `ui.party_member_ids`, and read the whole dict with `ui.whole_store(app.party)`. When saves overlap, the last one to finish puts things back |
| Record | Besides the whereabouts, it holds the position and headcount in the party, whether they fled a battle and are in custody, the rosters they are on, and the items they are wearing (including what the equipment-slot MOD holds) |
| Loading | After `World.__init__` and before the game builds the companions, the id is inserted into the `game_variables['party']` read from the save. If you hired someone else while the MOD was removed and the headcount is filled, it is not inserted, and they stay in the last town they were in. Those in custody in a save made mid-battle go back to custody |
| Cleanup | `unload` also takes them off the party and the rosters. The record is kept, so re-injecting returns them to the party |

**Making people who cannot be hired during play** (`create(hireable=False)` / `adopt(hireable=False)`).

- The initial values (`fields`) are not in the MOD's code, so they are brought back from the copy in the record.
  If you change the person after making them (detail generation, adjusting strength), take the copy again with `snapshot_all`.
  A record without a copy (it crashed while making the person) is not built
- When you are done with them, `unregister(owner, npc_id, app=app)` removes them from the world and the record.
  Leaving out `npc_id` removes every layer of that MOD (including the `notes` stacked on `ANY`)
- Re-injecting does not rebuild them; the entity that is there keeps being used.
  `unload` takes them off the world but keeps the record
- They can be an enemy in a battle (`BattleStartManager(app, 'specific', [id])`).
  Run the detail generation first so that HP and skills are filled in.
  A save made mid-battle holds the enemy's contents under the name (`current_enemy_data`; the id is not in it).
  After reloading, the enemy is a separate entity from the person on the roster, and its `id` is None (VERIFICATION.md §3.98, in Japanese)

> Whereabouts after a load: the game keeps rebuilding people one at a time with `World.generate_character` in frames after `load_game_new` has returned.
> The raw data has no whereabouts, so someone placed only after `World.__init__` stands at the entrance of the first town (real game).
> Right after `generate_character`, the common hook puts a MOD person who cannot be hired back at the place in the record.

A MOD that leaves out all MOD NPCs should not leave out the ones who can be hired.
Tell "may this person be treated the same as the game's people" apart with `is_unhireable`, not `is_mod_npc` (`336_` / `337_` / `339_`).

When the MOD is removed, they are gone even if they were in the party.
A save made in the middle of a conversation, read without the MOD, starts from the screen before the conversation (see "The rest of a conversation is not written to the save" above).
Saves made in the middle of a quest or a battle do not crash either.

A person who may remain in the save (someone who should stay even after the MOD is removed) is created as a real one with `npcs.make_npc`
(cleanup is that MOD's responsibility; GAME.md §2.23).

#### Remaining traces, and interaction with other MODs

- Residents' memories keep the name (confirmed with a real save: `npcs/<id>/current_log` contains
  `…測定用の来訪者に対し…`, "toward a visitor for measurement"). This is text the game wrote and not an id, so it does not break,
  but if the MOD is removed, talk of a person who does not exist remains.
  This is not erased. The summaries of other residents are sentences the LLM wrote with things mixed together, so pulling out only the name would break the sentence,
  and deleting entry by entry would remove real memories. As with a resident who has fallen or one who left on a journey in `326_`,
  the fact that they were there stays in the memory. The policy is "do not leave mechanical references, keep memories".
  If a name duplicates a real one, the traces attach to a different person, so the creating side decides the name
- A MOD that scans the roster also picks up MOD NPCs (the renaming of `120_`, the quests of `301_`, the socializing of `327_`, and so on).
  Those who cannot become companions can be skipped with `modnpc.is_unhireable(id)`, but some MODs do not support that.
  Avoid it by not duplicating a name with a real one (`120_` would target it for renaming)
  and by not using it together with a MOD that passes ids to containers that remain in the game
- `unload` removes the MOD's NPCs before releasing the hooks (§3.10). If only the common hook vanished, they would be written into the save at the next save. Removing them leaves the registry empty, so when re-injecting without re-reading, `spawn` builds from this playthrough's record (it does not go back to the declared initial values)

Passing `modnpc.ANY` (`"*"`) as `npc_id` makes a layer that applies no matter who is being talked to.
`notes` is an API that gathers the procedure "copy the other person, add to `profile`, and replace the arguments" into the common hook,
and six MODs use it: `301_` / `311_` / `317_` / `321_` / `326_` / `403_` (§3.3.21).
If each MOD held this procedure, a copy of a copy would be made from the outer wrapper, and the order of connection would be decided only by the order of application.
The order is `priority` (smaller goes first; for ties, id-specified, then `ANY`, then the order they were stacked), the same text coming from two MODs is merged into one,
and the text is added to the five conversation functions (`NOTES_SITES`. It is not added to summary or hiring prompts. Each layer can change this with `sites=`. `321_` adds only to the first line of dialogue).
The order of the six keeps the overlap from when they hooked on their own, through `NOTES_PRIORITY` (-6 to -1).
A MOD that stacks layers with `notes` calls `modnpc.install(ctx, write=write)` first (so that it works even in a setup where no other MOD installs the common hook).

A hook has the form `fn(info)`, and `info` is `{"site", "app", "npc_id", "character", "args", "owner"}`.
Only two return values have meaning: for `detail`, `True` lets it through to the game, and for `image`, `False` stops the game.
Exceptions in hooks are caught (one MOD's failure does not stop the common hook). The fact that one was caught is left in the log.

> What has passed in the real game is: nothing leaking into saves, a full conversation round (start, first line, end, summary, accumulation of memory),
> and the layer's content reaching the prompt (VERIFICATION.md §3.59).
> They also line up in the `Talk` (`会話する`) list (`place()` sets the runtime `Facility` in `.location`,
> and the list is built by looking there; GAME.md §2.23). To let the player talk to one without placing it,
> the MOD issues `process_choice(ConversationStartManager(app, id), name)`.
> The roster is replaced rather than removed because,
> while the save scans the roster on another thread, the game's own id references dropped (two `KeyError` in the same real game).
> Battle is not handled here at all (joining the party is refused by the common hook, except for people who can be hired).
> The game's residents get their HP, skills and portrait filled in by the detail generation just before a conversation (`generate_npc_detail`),
> so they do not crash even if challenged from a conversation. What crashed in measurement was an NPC made with `make_npc` before detail generation
> (a suspect made by a MOD under development; VERIFICATION_LOG.md §2.40 / §2.42), and there is no record of a game resident crashing.
> A MOD's NPC goes through the same route by default (it is built with `level_of_detail` at 1 and a copy of the raw data is placed.
> The entry point just before a conversation is `generate_npc_detail`, not `ensure_npc_detail_generated`,
> and it writes the LLM's answer to `save_data_dict['npcs'][id]`. Without the copy, the conversation thread dies with `KeyError`.
> The real game: after placing the copy, `skills` / HP / portrait were filled in, `level_of_detail` rose to 2,
> and both conversation and saving passed). What gets filled in afterward can be received with `on["detail_done"]`.
> If a layer returns False in `on["detail"]`, it stops (in that case it crashes when challenged).
> A person who has been through detail generation can also enter battle (the real game. When defeated, `config['is_dead']` is set and
> they drop off the list, the same as a game resident. Whether to keep life and death is decided by the MOD's record, and if not recorded they come back to life on rebuild).

> This section is an exception to the table in §3.2.3 (when two copies appear, move it to a shared module); when it was placed in the loader there was one copy
> (`storage.make_holder` of `330_real_estate`).
> The only place that keeps "do not leave in the save" is the common hook just before saving,
> and if each MOD held that, the places that can leak would increase by the number of copies.
> The keeper of `330_` and the shopkeeper of `331_` both use it here,
> and `make_holder` remains only as a spare to stand on the right side of the storage screen when there is no keeper.

### 5.8 `instantale_modloader.modfacility`

Facilities that only MODs have.
The facility version of `modnpc` (§5.7), with the same idea.
It builds them in a town, the loader keeps the records in `state\modfacility\<world×protagonist>.json` (the playthrough key; §5.4), and it rebuilds them every time the world is re-read.
If the MOD is removed, the town returns to normal (neither the building nor the roads leading to it remain).

```python
from instantale_modloader import modfacility

def apply(ctx):
    modfacility.install(ctx, write=write)       # The common hook. One, no matter how many MODs call it

    fid = modfacility.register("330_my_mod", key="inn1",   # mod:330_my_mod:inn1
                               fields={"name": "灯火亭", "facility_type": "inn",
                                       "tier": "basic"},
                               choices=[{"key": "stay", "label": "滞在する",
                                         "on": start_stay}],
                               on={"world": on_world})
    modfacility.spawn(app, fid, area_id)        # Build it at that land's entrance
```

For NPCs and facilities, the side that hides and the side that takes over are reversed.

| | `modnpc` | `modfacility` |
|---|---|---|
| Containers the save scans | `world.characters` and the raw data of `npcs` | It does not scan. The save writes from `save_data_dict['areas']` and does not look at the runtime `node.facilities` |
| So on save | Replace the roster with `_RosterView` | The entity need not be hidden |
| Whether the game looks at runtime additions | It does (they line up in the conversation list) | It does not look at roads (they do not appear in the movement list). It shows the choices inside if the kind is known (real game with `inn`; nothing appears for `location`) |
| So what the MOD provides | Only the entrance | Roads, and the choices and exits the game does not provide (the game draws the image by name) |

The game rebuilds the movement list from the raw data, so it does not read the `connections` added at runtime
(`330_real_estate` confirmed in the real game; GAME.md §2.7).
This module takes over that part.
What is declared is only the choices inside; exits, roads, cleanup of leftovers,
postponement and redo while the story text is flowing, and redrawing after insertion are on the common hook's side.
The decision of whether it is a screen that may be added to is in one place, `can_add_here`. Choices inside, roads and backgrounds all pass through it before being added.
Writing conditions on each adding side would cause the same omissions to occur on each adding side
(room selection, during a conversation and the list of conversation partners. Roads had no check at all).
A MOD does not judge the screen by its own in-progress flags (staying, lodging).
The game rebuilds the facility's screen inside the processing that ends a scene,
and at that moment the MOD's flag is still set, so nothing is added, and no rebuild comes after it ends
(this happened in the inn of `331_`).
This module adds again at the end of a scene (`PHASE_END_TARGETS`),
and each of the four functions with which the game swaps images (including `BG_OTHER_TARGETS`) erases the "record of what was drawn".
If that building's image is already visible, it does not draw (`shows_building`. The folder name of `location_image` is `<facility name>` or
`<facility name> - room(<tier>)`). A load shows the saved image as it is, so overlaying an arrival image would load two in a row
(this occurred on a load after lodging). The image of the lodging tier's room is part of the building's images, so it is kept even after finishing.

| When it does not add | What it looks at |
|---|---|
| During conversation, battle, or free input | `game_is_busy` (`ui.BUSY_FLAGS`. `in_shopping` is not included). Even during a conversation the game leaves the facility's entrance (`Trade`, `売買する`) among the choices, so it cannot be told apart by the screen's contents |
| The game's lower-level screens | `is_top_screen` (the conversation partner list, room selection, activities). It is not `in_conversation` yet, so it cannot be told apart by the flag |

Only the battle flag is suspected of being a leftover.
The game has a route that forgets to lower the battle flag (the table of `107_`),
and trusting the flag would mean the building's exit never appears and the player cannot leave the building
(this happened in the real game on a run where the player fled an arena match. VERIFICATION.md §3.67).
When only the battle flag is set, there are no enemies (`app.current_enemy_dict` is empty. The signal measured in `107_`),
and it is a screen where choices are lined up, that flag is treated as if it were not there (`battle_leftovers`).
The flag itself is not lowered. Lowering it is the game's job, and this side reads it only so as not to trap the player.

On a run where it did not add, one line is left in the log only while the player is inside a building (`note_blocked`. It does not repeat until the reason changes).
"The exit does not appear" all looks the same from outside, so it is arranged so that which check made it skip can be read later.

It may add on a facility screen (where the game's movement buttons are), a screen with an entrance kind, and a screen with nothing.
`in_shopping` is not in the flags because it stays true even when merely going back and forth outside a shop, and choices would stop appearing inside your own shop.
The only exception is when the player is stranded (`stranded`); there it puts out the exit regardless of the screen.
If it did not, that world could no longer be opened.
For kinds where the game shows the same entry (such as `宿泊する`, the inn's lodging choice), the MOD side tells them apart with `choices` so as not to overlap.

| What | What happens |
|---|---|
| id | A string `mod:<owner>:<key>`. It does not go through `ids.claim`, so `index['facility']` does not advance |
| `fields` | Initial values given as the 8 raw-data fields (`FACILITY_FIELDS`. The same order as `location` in a real save). If a record exists, it wins |
| Saving | The common hook copies the raw data into the record (`snapshot_all`), removes it from containers where ids appear (choices, free input; `scrub_saved_refs`), and if the standing position is in a MOD facility it moves to the entrance, placing the choices and background of that place together (a load rebuilds neither; GAME.md §2.3). It is restored after saving |
| Loading | The entity is discarded, `on["world"]` arrives at the layer, and it is rebuilt from the record (`restore_world`). If the owner MOD has already built it earlier during loading, the record is put back into that entity's `config` (`_bring_back_config`. If not put back, the arena's win-loss record would vanish at the next save; VERIFICATION.md §3.126). After that, the standing position is checked (`repair_player_location`) |
| Choices | Rebuilding and pressing are not hooked. They are entrusted, with the owner `loader:modfacility`, to the declarative entry point of the `choices` integration API (§3.3.14) (since 2026-10-21). Before the rebuild (`declared_refresh`), it syncs the raw-data copy, removes the game's choices to be hidden, and shows the choices, exits and roads inside the building through the integration API's assembly (`declared_offer`) |
| Pressing | It calls the handler the integration API attached to the button and passes it to the layer's handler (`act`). After a press, it lets the integration API rebuild once the hands are free (`repaint_when_idle`) |
| Wording | It is rebuilt every time with the layer's current wording. This is for wording that changes after a press, such as the amount of sales (the real game) |
| Leftovers of a previous version | Buttons of its own that a version remembered by a mark wrote into the save are removed by the integration API with `our_labels` (the building's name and the layer's wording) |
| `maintain_buttons` / `press` | Kept as functions to be called from outside. `maintain_buttons` rebuilds the building's choices into the current list on the spot, and if it added any, has the integration API rebuild and draw once the hands are free (if only inserted, the screen's indices stay old and a pressed index points at a different button). The integration API does the assembly, so a MOD need not call it |

The game sometimes cuts the id it writes into the standing position.
When saved inside `mod:331_…:3-1`, `player_data["location"]` became just `'mod'`
(the real game. The same save's `game_variables` also had an id that was not cut, so only the writer of the standing position cuts it).
If written as it is, the next load cannot look up the building and sends the player to the entrance.
A building with `keep_inside` is remembered during the save (`saved_inside` of `hide`).
Up to v1.24.1, `keep_saved_location` restored the id on the copy's side just before writing out.
Now the building's id is not written to the file (see "The standing position inside a building is not written to the save" below), so the remembered id goes into the kept record.

What is moved to the entrance is a set of three: standing position, choices and background.
The save also writes "the image currently visible" (`game_variables["location_image"]`),
so if only the standing position and choices are replaced with the entrance's, the load starts with the building's image
(the real game, `331_`. It returned to the entrance but still showed the shop's image).
Images are placed by facility name, so only the name is swapped in the same arrangement as the current image
(`picture_beside`). If there is none there is no choice but to empty it, but emptying is the last resort.
A load just shows the written image as it is (GAME.md §2.3),
and whether it redraws when empty has not been measured. If it does not redraw,
the load starts with the previous screen's image (an image different from where the player is standing).
The load's rescue (`repair_player_location`) also places the image with the same swap when it fixes the position to the entrance.

Whether they are consistent is checked last, just before writing out (`keep_saved_background`).
If the folder name of the image to be written differs from the facility name of the standing position, it is replaced with that place's image and written.
Fixing per route would recur in the same form (it happened 9 times),
so exactly one final check is placed to catch what slipped through.
There are three things it does not fix: the image is empty, the standing position cannot be looked up, and that place's image does not exist in the world yet
(it does not draw and does not request generation). An inn room (`<facility name> - room(<tier>)`) is treated as consistent.
It was dry-run on seven saves at hand, and it was confirmed that it does not touch the five correct ones,
and does not touch the two mismatched ones either since they have no image.

The image when saving while inside is made consistent by the final check at write-out (`keep_saved_background`).
The game does not update `location_image` even when entering a MOD facility (GAME.md §2.3),
so if nothing is done, the connected area's image is written, and the save resumed while standing inside starts with another place's image
(a real save at the dojo of `331_`).
The final check runs after `keep_saved_location` has put the standing position back on the copy, so this case is also caught.
If the building's image does not exist in the world yet, it does not touch it (emptying would be worse than the image being written).
It does not touch the visible image (`location_image`).
`location_image` is the screen background itself, and swapping it to the building's image only during the save makes the background switch and return on every save
(three times in one stay in `330_`. The real game, 2026-09-25).
The side that moves to the entrance and saves (`safe_save_location`) still swaps the image during saves.
If the same switching appears, move that to the final check too.

An id left in the standing position makes that world unopenable forever.
When the game loads, for a facility it could not look up, it puts in the string `'facilityが見つからない'` (facility not found) and then reads `.name` (`instantale.py:1493`).
This is what happens if saved inside a building that is not rebuilt.
The default (`LIFT_LOCATION`) always moves to the entrance and saves.
If the rebuild runs before the game's lookup of the standing position, saving inside would be fine,
but that order has not been confirmed in the real game, so it is on the safe side until confirmed.

##### The standing position inside a building is not written to the save

Even for a building that saves with the player standing inside (`keep_inside`), the building's id is not written to the save file.
The loader is injected at every launch, so if play ends inside a building and the game is then launched without the loader, the load crashes for the reason above (VERIFICATION.md §3.163).
The side without the loader has no hooks, so it cannot be avoided at load time.
The values of the running `app` are not touched: just before writing out (`scripts.save_codec:write_obfuscated_json_file`), the copy of the passed dictionary is turned into "standing at the entrance, doing nothing" (`strip_place_from`).

| Item of the save | Value written |
|---|---|
| `player_data["location"]` | The id of that node's entrance |
| `game_variables["buttons"]` | The move choices of the entrance (`move_choices`; paths to MOD buildings are left out). `Cancel` if they cannot be built |
| `function_dict_correspond_to_input` | `FreeInputStart` |
| `in_conversation` / `in_action_in_conversation` / `in_shopping` / `in_battle` / `in_colosseum_battle` / `in_boss_battle` | `False` |
| `current_conversation_history` / `current_enemy_data` | Empty |
| `location_image` | The entrance's picture (if there is one) |

The original values are kept in `state\modfacility\<playthrough key>.place`, together with a stamp made from the written standing position, the written items and the elapsed days (`place_stamp`, `keep_place`).
On load, after the rebuild, the kept values are put back into the save dictionary if the stamp matches the save and the building is in the town (`put_place_back`).
The game builds the standing position and the choices from there afterwards, so with the MOD still in, play starts on the same screen inside the building.

- They are not put back into a save whose stamp does not match (played and saved again without the MOD)
- They are not put back if the building is not in the town (only the MOD that owns it was removed). Play starts at the entrance
- The battle flags and the enemy data are taken out too. If an arena match is fought to the end while standing at the entrance, the game's closing of the match cannot look up the progress of the match from the facility the player stands in and stops; and if only the enemy data is left, the opponent of the match is mixed into the enemy list of the next battle (both in the real game)
- The companions' whereabouts (`current_location` of `npcs`) are not rewritten. On load the game puts the companions back in the facility where the protagonist is (real game)
- The order of taking out and putting back relative to the conversation in progress (§5.7) is fixed (`_savecopy`)

Arguments of `register`:

| | Where it takes effect |
|---|---|
| `fields` | Initial values of the raw data (`name` / `description` / `facility_type` / `tier` / `owner` / `config`) |
| `choices` | Choices inside the building. `[{"key", "label", "on", "replaces"}, ...]`, or `fn(info)` built at that time. If the spec's class name is written in `replaces`, it appears where the choice hidden by `hide` used to be |
| `exit_label` | The exit's wording (`出る` if omitted; `Leave` in the game). A function that returns a string with no arguments can also be passed, and is called each time it is shown to re-fetch it (pass wording to be translated as a function; §5.17) |
| `keep_inside` | Whether it may be saved while standing inside. `True` or `fn(info) -> bool` (moved to the entrance if omitted) |
| `hub` | What it connects to. `"entrance"` (the default) or `"ward"` (one of the wards below the entrance; which one is decided by the building's id) |
| `plain` | If true, only while standing inside, a copy of the raw data is placed in `areas[..].nodes[..].facilities[id]` of `save_data_dict` and `world_dict` (`sync_plain`). This is for the routes where the game looks up raw data by facility id (the arena's `ColosseumMatchStart.method`, trading; GAME.md §2.28) |
| `hide` | The game's choices not to show in that building. A sequence of spec class names or `fn(info)` (`drop_hidden_choices`) |
| `on` | `world` / `save` / `enter` / `leave` / `choices` |

The place to connect to is chosen from among the nodes where the player stands.
One land may have two or more nodes of the same shape
(the real game. Town X had two nodes, each with one set of entrance, ward, town office and inn).
The nodes are not connected to each other,
so choosing the connection from the land's first node would build on the side where the player is not, and no one could enter from anywhere.
`hub_of(area, app)` narrows down by `node_here` (the named node, then the node of the facility where the player is standing)
and searches, and looks at the whole land only when it cannot narrow down.
A ward (`hub="ward"`) is also chosen from within the same node as its entrance.

A building built on a node that cannot be reached is moved to the node where the player is at the next re-application
(the entity is copied, destroyed, and rebuilt at that node's entrance; `misplaced`).
There are two cases where it does not move it: when the player's location cannot be read (it does not destroy because it cannot be read),
and when the player is standing inside that building (so as not to pull the floor out from under them).

`hide` is an argument that hides choices the game shows automatically.
The game builds choices from the facility's kind and owner, so some may be mixed in that do not make sense in that building.
The houses of `330_real_estate` are such a case: when a keeper is placed, the game shows `Talk` (`会話する`),
but that keeper is a person not shown in the conversation list (`place(listed=False)`; §5.7), so nobody is listed.
Only choices whose spec class name matches are removed, and it does not go by the wording (GAME.md §2.2).
It hides before the integration API's rebuild (`declared_refresh`), and the integration API has already removed its own buttons before that, so they are not caught up in it.
Whether to hide is a per-building matter, so the layer holds it, and the check goes through the same single place as other choices (`can_add_here`).
Hidden ones are removed from the game's list (they are choices that do not make sense in that building, so they are not left in the save either).

To show a substitute for a hidden choice in the same place, write `replaces` on that choice.
The player's own inn in `331_facility_investment` is such a case: it hides the game's `宿泊する` (the inn's lodging choice) and
shows `Stay for free` (`無料で泊まる`) in that position (it is harder to press the wrong button if the order does not move).
A choice without `replaces` is added at `at`.

`at` is just before the choices that the game puts at the end (`TAIL_CLASSES` = movement `MovePhaseManager` and conversation `DisplayTalkChoice`).
The game's facilities are built in the order: actions, `Leave` (`出る`), `Talk` (`会話する`) (measured with `232_probe_facility_choices`; GAME.md §2.2),
so a MOD's building gets the same order.
A MOD's building has no game `Leave`, so without this handling the conversation is sandwiched in the middle,
as in `Stay for free` / `Talk` / `Collect takings` / `Leave` (the real game). After the handling it was checked on four kinds: inn, shop, arena and home (VERIFICATION.md §3.63 #7d).
The place is passed with the integration API's placement `choices.at(n)` (just before the n-th of the game's buttons) and is rebuilt on every rebuild, so the previous rebuild's order does not remain.
If the position were remembered by a mark, a button added at the back in an earlier redraw would stay at the back even when the thing to hide appears in the next redraw (the real game. In your own inn right after lodging, the order was `Talk` then `Stay for free`).
It also shows in the same place when the hidden choice was right before the movement button (`slot == at`).

The copy of `plain` makes `config` the same dict as the entity. Whichever the game writes to (the arena writes `current_phase` / `enemy_data`),
it gathers into one, goes into the record at save time, and comes back on rebuild.
The record is made into a form that can be JSON (`_json_copy`. int keys become str, values that cannot be JSON are dropped, and the place and type are written once to `not jsonable, dropped:`).
If the whole item were dropped, then as in the real game's arena, the whole `config` after a match would vanish.
During the save it does not detach the copy; it replaces the `facilities` that holds the copy with `_RosterView` (hidden in iteration, retrievable by id) and restores it afterward (`hide` / `restore`; `veil_plain`).
The save runs on another thread, and the game looks up raw data by facility id during that time, so detaching would cause `KeyError` (the same problem as the `modnpc` roster).
When the world is re-read, it is detached before `forget`.
On top of that, it hooks `scripts.save_codec:write_obfuscated_json_file`, and if a `mod:` facility remains in the dict to be written,
it removes it from the copy of the dict and writes (it does not touch the original dict. If it removed something it leaves a `WARN`. Normally it removes nothing).
If written into `world_data.json` it would ride along even to another character in the same world (this happened in the first version of `318_`; GAME.md §2.9.1),
so only the buildings that need it get a copy (`331_` only for the arena. The entity was enough for the inn).

It stays inside even during a conversation or room selection.
The game can save and resume in the middle of a conversation,
so putting the player back where they were is correct (the real game, `331_`).
The cause of not being able to resume was that `modnpc` was erasing the traces of the conversation partner (§5.7).

`keep_inside` may be made true only when that building is certain to be rebuilt on load.
Making it a function that returns false only while a demolition is planned
also fits a design of "do not demolish while the player is inside, demolish after they have left".

The MOD does not draw backgrounds and does not request generation.
In the movement that enters a building, the game itself calls
`change_background_image_to_current_location`, looks up the image by the facility's name
(`worlds\<world>\backgrounds\<facility name>\image.png`), and generates and saves it if it is missing. It works for runtime facilities too
(images were made for the shop and inn of `331_`). A load shows the saved image as it is, and lodging makes the game swap in the image of the tier's room.
What does not work is the `..._from_location_id` side, which is a game bug that always crashes on `self.app`.
When it comes with a MOD facility's id, it is redirected to the route that looks up by name, and if it crashes the exception is caught and passed through (the image just does not change). These two are all the processing a MOD holds.

> Holding processing on both the drawing side and the requesting side overlaps with the game's own drawing
> (loaded twice, the shop's image remaining at the entrance, nothing shown in the arena,
> nothing shown after lodging, staying on the tier's room, two images on load, and one image we requested overlapping the movement's drawing to make two).

**Handle** (`modfacility.get(app, id)` returns `Fac`). Both reading and writing pass straight through to the entity,
and if it is not built, it reads the layer's `fields` and the record.

```python
place = modfacility.get(app, fid)
place.name = "灯火亭（改装）"        # Copied into the saved data at the next save
place.tier                          # The 8 raw-data fields are properties of the same name
place.config_set("stock_tier", 2)   # Only one key inside config
```

> This is a separate common hook from `modnpc`.
> Frameworks do not promise an order among themselves,
> so if you place a ModNPC in a facility you built, the MOD side should place it in `on["world"]`
> (`modnpc`'s automatic re-placement has no guarantee that the facility has already been built).

> What was learned in the real game was "a town with two nodes" (above. The houses of `330_` could not be entered from anywhere).
> The moving side also passed in the real game (right after load, rebuilt at the recorded place, found to be at an unreachable node and destroyed,
> then rebuilt on the player's side. The house of `330_` and the dojo of `331_` moved by the same four lines and were not duplicated).
> Saving inside a string facility id, then loading, with the choices coming back,
> and no `mod:` facility remaining in the save after saving, also passed in the full procedure of `330_` (VERIFICATION.md §3.62).
> The form that builds with an integer had been passing in the real game in `330_real_estate` up to version 19, so that is the alternative if a problem appears.
> The offline test is `tools\tests\test_modfacility.py` (see its docstring for what it checks).
>
> The ones that use it are `330_real_estate` (version 20 onward) and `331_facility_investment` (version 1 onward).
> `331_` uses it as a pair with `modnpc` (it places a keeper in the facility it built. The MOD side places it).

### 5.9 `instantale_modloader.prices` (item prices)

Only the loader writes prices.
A MOD answers only "how much it should be".

```python
from instantale_modloader import prices

def apply(ctx):
    prices.install(ctx, write)                   # The common hook. One, no matter how many MODs call it

    # The side that places the formula (`129_balance_item_price`). Only one wins
    prices.declare_base(owner, base_for, on_sight=True, write=note)
    #   base_for(item) -> {prices.BUY: amount, prices.SELL: amount, "axis": for the record} or None

    # The side that registers adjustments (`405_regional_economy`). Any number can be registered, in order of registration
    prices.adjust(owner, regional_for, temporary=True, write=write)
    #   regional_for(item, key, price) -> new amount or None (do not touch)
    #   note=fn adds the heading and reason shown in the breakdown of an amount. note(item, key) -> (heading, reason)

    # the side that reads the breakdown of an amount (a MOD that makes a trading screen)
    prices.breakdown(item, prices.BUY)
    #   -> {"base": amount before adjustments, "steps": [{"owner", "label", "detail", "before", "after"}, ...], "price": current amount, "haggled": whether it was haggled}
```

| Rule | Reason |
|---|---|
| Only the common hook hooks (the targets are `prices.item_gate()["targets"]`. 13 in v1.20.0) | The point at which the price is written is mixed, before or after `orig` depending on the location. If MODs hook separately, the other side always loses by half (§3.3.1) |
| Only one formula (`declare_base`) wins, and all adjustments (`adjust`) stack | The price is decided as one, but there are several reasons to stack onto it |
| Adjustments are not remembered and are rebuilt every time | The final amount can always be built from the formula. Since the "amount written last time" is not remembered, double application does not occur |
| `temporary` adjustments come off just before saving | So that a multiplier that works only in that land is not written into the save. Taking it off is also just a rebuild |
| Write only keys that already exist, and only when they changed | Creating a key would produce "an item that has a sell price even though it is not in a shop" and would change the save's shape |
| Look up an item's key with `items.attr_key` ("the key of an item attribute" in §3.3.40), and pass the original `prices.BUY` / `prices.SELL` to formulas, adjustments and the haggle pin | In an English world, an item's keys are `Buy Price` / `Sell Price`. A MOD that writes adjustments keeps the comparison `key == prices.BUY` as it is, and it works on items of any language |
| For an item whose formula could not be built, the game's amount is the axis | Adjustments may also stack onto such items. The axis is recorded when first seen (nobody has written it yet) |
| A broken formula or broken adjustment is skipped and the rest go through | So that another's defect does not stop the whole price processing (the same idea as `safe=True`) |
| When an adjustment's answer changes, `prices.refresh()` | The common hook runs only at the points where the game touched the price. Call it from the side where the town changed or inspection finished |
| An amount haggled in a shop is pinned, and neither the formula nor adjustments are applied | The game writes the haggled amount directly into the item's `買価` / `売価` (`Buy Price` / `Sell Price`) and saves within the same processing. Rebuilding would erase it on the spot (VERIFICATION.md §3.121) |
| An item whose owner changed through trading is rebuilt on the spot | Inside `buy_item` / `sell_item` the game assigns the amount under the new owner's key and does not pass through the price points. If not rebuilt, an item you sold can be bought back on the same screen at the game's amount (VERIFICATION.md §3.121) |
| The breakdown (`breakdown`) holds only the adjustments that moved the amount, in the order applied. An adjustment without `note` uses its owner's name as the heading | It only reads and does not rewrite the item's amount. An amount pinned by haggling does not pass through adjustments, so `steps` is empty |
| Cleanup is `durations.forget(owner)` | Durations, the game's amounts and item prices are removed together |

The common hook holds the haggle pin itself, and a MOD need do nothing.

- Before `ShoppingNegotiateManager.execute`, it records the trading screen's counterpart, the protagonist, and the amounts of the registry's items. It pins the amount the game rewrote inside (one that also differs from the amount the common hook wrote last). To pin before the save inside rebuilds, the check is also done at the head of `_apply_one`
- A pin works only while the item holds that amount. If the amount moves (the key changed through trading, or the game reassigned it), it is released. As in the game without MODs, it works only until the owner changes
- The pinned amount is saved in `haggled` of `state\prices\<world×protagonist>.json` (item id to key, amount, owner, day). It is read before the world is built (the before of `loads.WORLD`) and also applied to items created by a load. When the trading screen is opened, entries for items that counterpart no longer holds are discarded (up to 200 entries)
- The reading function is `prices.haggled(item)` (`{key: amount}` or empty. The keys are the original `prices.BUY` / `prices.SELL`)

> The ones that use it are `129_balance_item_price` (formula) and, for adjustments, `336_` / `338_` / `341_` / `346_` / `349_` / `405_` / `411_` (all with `note`).
> For the background see the quotation in §3.3.1 and VERIFICATION.md §3.19.1.

### 5.10 `instantale_modloader.sounds` (tracks)

```python
from instantale_modloader import sounds

root = sounds.game_root(("Assets", "sounds", "musics", "battle"))   # The game's folder. None if absent
sounds.is_battle_track(src)     # Is it under `/musics/battle/`. Separators and letter case do not matter
sounds.coerce_weight(value)     # Make a weight a number of 0 or more. An unreadable value becomes 0, True becomes 100
sounds.audible(sound)           # Is that Sound playing now (judged by the number of channels)
sounds.EXTENSIONS / sounds.MUSIC_SUBDIR / sounds.BATTLE_DIR_MARK
```

`game_root` looks for the place where `subdir` exists, in the order of the current directory, next to the executable, then `sys.prefix`.
In recon, the current directory was the game's folder.

The MODs that use it are `104_` / `106_` / `322_` / `324_`.
The way to build the track list (`list_tracks`) is not provided.
`322_` takes only directly under the folder, and `324_` recurses and excludes `battle/`, so the specs differ although the name is the same.
The settings screen (`tool.py`) may be unable to import the loader, so it keeps its own `EXTENSIONS`.

### 5.11 `instantale_modloader.imagegen` (the image generation method)

```python
from instantale_modloader import imagegen

@imagegen.wrap_creature(ctx, "generate_character_image", safe=True)   # Wrap the function of the same name in the selected method
def generated(orig, *args, **kwargs): ...

imagegen.backend()                         # sd_backend.name in config.json. None if unreadable
imagegen.quality("portrait")                # The image quality in config.json (portrait / enemy / background). None if unreadable. Read on every call
imagegen.creature_targets("pixel_art_process")   # The list of targets to hook (`module:function`)
imagegen.creature_module()                 # The image_generation_creature that is loaded. None if none
imagegen.FAMILIES / imagegen.CREATURE_FORMAT
imagegen.methods(kind) / imagegen.drawing_method(method) / imagegen.method_now()   # The drawing-method integration API (§3.3.24)

imagegen.background_module()               # The image_generation_background that is loaded. None if none
imagegen.take_turns(ctx)                   # Inside apply(). Makes the game and MODs draw one image at a time
imagegen.draw_background(world_name, area_name, location_name)   # On a background thread. Draws one picture of a place and returns its path. None if it could not be drawn
```

The modules that draw images of people, enemies and monsters live in a separate package for each method, and the game imports only the selected one (GAME.md §2.33).
The package names cannot be built from the method's name (`sdcpp_*` loses the underscore, and `diffusers_openvino` keeps it), so they are held in a table.
A MOD passes only the function name and is not aware of the method.

If the method cannot be read or is an unknown method, it hooks all four (a method that is not installed just waits as pending).
If `required` is not passed, it becomes required only when the method is known (it notifies if that method has no such function).
Switching the method restarts the game, so reading the method once at injection is enough.

`draw_background` calls, at the MOD's own timing, the same steps the game uses to draw a place (GAME.md §2.35, "The image prefix").
The game draws it when the protagonist arrives there, so this is for MODs that want to show it beforehand.
The file goes in the same location as the game's, so the game uses that picture on arrival and the number of images drawn does not increase.

| Rule | Reason |
|---|---|
| Call it on a background thread | It takes about 10 seconds for one request to the generation AI and one drawing (8.6 to 10.0 seconds in the real game, 2026-12-10, on cuda) |
| A MOD that uses it calls `take_turns(ctx)` inside `apply()` | There is one set of drawing parts (the model and the GPU), so they overlap if the game starts its next image while one is being drawn in the background. The one entry point for backgrounds and the four for characters and enemies wait their turn |
| If a picture of the same place is finished while waiting, it returns that result without drawing. One finished before the wait is not reused | Even if a quest is accepted and the place is reached while its picture is being drawn, it is not drawn twice. Regenerating the image draws again even after waiting for a character's image |
| `draw_background` looks for the picture file after taking its turn, and if it exists returns its path without drawing. It looks twice, before and after making the prompt | It does not ask the generative AI for a picture that already exists. The lock protects only the drawing, and making the prompt is outside it. This keeps it from overwriting a picture the game drew on arrival in the meantime. Conversely, if the background drawing finishes while the game is making its prompt, the game draws once more |
| Do not read a file as a picture while it is being drawn | It may be half written. The caller waits for the return value |
| Exceptions from the generation AI and image generation are raised as they are | The MOD decides what to show when a picture could not be drawn |

The MODs that hook character images are `131_` / `138_` / `335_` / `408_`, and the MOD that draws places is `931_`.
The test is `test_imagegen.py`.
The probe `230_` and the settings screen of `343_` also read the image quality item besides the method's name, so they read `config.json` themselves.

### 5.12 `instantale_modloader.stalls` (waiting when a worker thread dies)

There is no API for MODs to call.
The loader installs it itself at the end of boot (after the MODs are applied).

When one of the game's worker threads dies from an exception, the game only writes a record with `__main__.report_crash`, and the screen stays at "…" with no input returned.
It is the same for a `KeyError` inside a single action (`execute`) and for a 400 in the LLM's send thread (GAME.md §2.12, "Sending and waiting").
Here `report_crash` is hooked, the thread's death is shown in the story text panel, and the wait is ended.

| Thread that died (inside the parentheses of its name) | What it does |
|---|---|
| `send_request_on_id` / `send_request_with_no_structure_on_id` | Shows "The LLM request failed (request name): error". Wakes up the waiting `send_request` (below) |
| `execute` / `generate_npc_detail_and_ready` | Shows "Processing stopped partway: exception (MOD passed through)", and if it is waiting, calls the game's `scripts.functions.finish_button_load(app)`. When it died as a continuation of a send failure, "This action was interrupted." and "The choices were restored." |
| `generate_world` / `check_violation_thread` (the world creation screen) | In the text field of the world creation screen (`update_world_generate_check_label_text`), shows "World generation was interrupted (request name): error" or "World generation stopped partway: exception (MOD passed through)" followed by "You can press "Generate" again.", and calls the screen's own `finish_button_load()` |
| Anything else (image generation, etc.) | Only shows "Background processing stopped: …" |

- Every line of text in the story text panel starts with `[MOD Loader]` (`［MOD ローダ］` in Japanese; to tell it apart from the game's text). The same text is not shown repeatedly within 5 seconds
- While the world creation screen is displayed (the screen switcher's `current` is that screen's name), the message, send failures included, goes to that screen's text field. That screen has no story text panel, and `add_text` crashes with `AttributeError` (`to_save_texts`). The text field is overwritten, so when ending the wait, call the screen's `finish_button_load` first and write the text afterward
- What the screen's `finish_button_load` restores is only `Generate`; it does not touch `Back`, the switching of free facilities, or the text field (read on 2026-10-11 in a screen that is not exposed to the surface)
- The MOD passed through is the innermost of the `mods\` / `local\` folders that appear in the traceback
- When the button is alive (`is_button_enabled` is true), it does not call the end of the wait
- The state comes back partly rewritten. Even so, I chose to let the cause be visible and the controls come back (2026-10-08)

How to wake up when a send thread dies:

1. From the variables of `send_request_on_id` in the fallen thread's traceback, look up the function of the send body (`send_request_on_id_main_body`).
   What is in the variable is a `backoff` wrapper, and the original body is in `target` of its closure
2. Write a failure mark (`stalls.FailedResponse`) into the `response_from_llm` cell of the body's closure.
   Only when the cell is empty, when it is not an abandoned request (`abandoned`, or the number is not the current request), and when a wrapped call is waiting
3. The waiting side receives the mark and, on its way back, indexes the mark and gets a `TypeError`.
   A wrapper (applied by this module) on the send function (`send_request*` of the four parts in `llm.MANAGER_SEND_TARGETS`) replaces this exception of the call that received the failure, and the case where the mark itself was returned, with `stalls.LLMRequestFailed` and raises it.
   It does not raise on the main thread (the whole game would crash).
   Which call received the failure is matched by the request's name (the caller's thread cannot be looked up from the send thread).
   If two or more requests with the same name are waiting, it cannot tell which one's send died, so it attaches the failure summary to all that do not yet have the mark.
   An attached summary is read only when that call exits with an exception (it is not read if it exits after receiving an answer).
   If it were attached only to the newest one, then when the dead one is the older one and the newer one with the mark later dies in its send, it would be "no waiting call", and the wait would remain
4. The caller (`execute`) dies there, and the wait ends as in the table above.
   For a MOD's request called from `llm.ask`, `ask` catches the exception and returns None

In addition, it hooks `should_give_up` of the send module, and makes it give up on 4xx (except 408 / 409 / 429) at the third try of the same send thread (`CLIENT_ERROR_TRIES`).
The game uses `max_tries=32`, and resends about 30 times even for a 400.
The send module is not loaded until the first request, so the alias wrapper looks at what was loaded at each request and applies once per generation.
5xx, timeouts and connection errors are resent as before with the game's count.

To turn it OFF, set `settings/loader.json` to `{"stall_guard": false}` (§3.2.5. From the next injection).
Verification is in VERIFICATION.md §3.92, and the test is `tools/tests/test_stalls.py`.

### 5.13 `instantale_modloader.drift` (watching for game updates)

There is no API for MODs to call.
The loader starts it itself at the end of boot (after the MODs are applied).

Among the routes by which a game update makes a MOD stop working without anyone noticing, it picks up those that do not show in the startup registry (the unresolved of §3.7. The target's name cannot be found).
In all of them the name remains.

| Watch | When | What it looks at | When found |
|---|---|---|---|
| Updated | Every startup | Whether there are changes from the previous version that recon wrote (`changes.json`). The exe hash is also included in telling versions apart (GAME.md §1.1) | Only shows it. It shows even with 0 argument changes (an update of only the contents often matches none of the three below). For `REPORT_DAYS` (7 days) |
| Wrapper detached | Every `AUDIT_SECONDS` (5 seconds) | Whether the wrappers applied in this generation (`patch.placements()`) remain in the chain of the target's current value. It also follows `__wrapped__` and closure cells of the game's wrappers (if it remains inside, it is effective) | If it was detached twice in a row with the same value, it reattaches by the recorded application method (`patch.reapply`. Up to `HEAL_LIMIT` times per target). The first time it only records (so as not to hook in the middle of a swap) |
| Argument change or target disappearance | Every startup | Among the function changes from the previous version that recon wrote (`recon_history/current/changes.json`; GAME.md §1.1), those the MODs hooked | Only shows it. For `REPORT_DAYS` (7 days) after recon found a version change. It lists both MODs that hook directly (`mods`) and MODs that entrusted their before/after processing to a common hook of the integration API (`gates`; §3.7.2) |
| Rewrite miss | Counted at every request, compared every `FLUSH_SECONDS` (60 seconds) | The number of times a `llm.wrap_outgoing` rewrite matched, per MOD and request kind (`manager_name` for cloud, `*` for local), per version, into `recon_history/drift/rewrites.json` | Shown if it matched 3 or more times in the previous version, is expected to match 5 or more times at the previous version's rate, and did not match even once in the current version |

- The output goes to the `drift:` lines of `modloader.log` and the `drift` of `status.json` (`update` / `lost` / `signatures` / `rewrites`). Only in debug mode, the GUI shows in the warning area that an update occurred (the previous version and the date found) and the count (this is for the maker to check, and is not shown in ordinary play)
- For the two with a deadline (updated, argument change), each entry of `update` and `signatures` carries a deadline date and time `until` (date and time found + `REPORT_DAYS`; `report_until`).
  The GUI adds it as "shown until …". The loader looks at the deadline only at injection, so lines whose deadline passed without re-injecting are removed by the GUI.
  For a status.json without `until` (written by a loader from before this was added), it is filled in from `update.detected_at` with the same function
- The wrapper records are left by `patch.wrap` / `patch.patch`. The key is (target, MOD, hook module, hook name), and re-applying with the same key replaces it.
  The re-wrapping of `watch_aliases` (§5.3) is also looked at with the same key, so it does not duplicate the watch
- The game-side facts (the version key `recon.build_key`, function changes from the previous version) are held by recon, and this only does the matching against MODs (the table of roles in GAME.md §1.1)
- Rewrite misses appear from the second version after this mechanism was introduced (the previous version's counts are needed). Argument changes appear from the start if the recon history has the previous version's zip
- As the previous version, it does not choose a key that is contained at the head of the current key as `<that key>|`. If an element is added to the version key (the bundled llama-server, then the exe hash), the same version is recorded as a different version.
  Comparing against that produces a miss from a difference in what was played alone (in main_026, the local `*` of 132_ went from 6 out of 518 to 0 out of 459, and it showed in the GUI)
- `unload` (§3.10) stops the watch before releasing the hooks (so as not to reattach a released wrapper)

The two defects of the loader itself found in the first run (2026-10-15, local) are in VERIFICATION.md §3.100.

To turn it OFF, set `settings/loader.json` to `{"drift_watch": false}`, and to turn off only the reattaching, `{"drift_heal": false}` (from the next injection).
The test is `tools/tests/test_drift.py` (the comparison across versions is `tools/tests/test_recon_archive.py`).

### 5.14 `instantale_modloader.title_version` (the one-line version on the title screen)

There is no API for MODs to call.
The loader installs it itself at the end of boot (after the MODs are applied).

It shows one line, `modloader vX.Y.Z`, at the top right of the title screen (the way to check in README §1.4).
The loader that goes in by injection changes nothing about the game's looks, so this one line is the sign that the injection succeeded.
It is placed with `ui.on_title_screen` / `ui.corner_label` (§5.1.3), and sits nearer the edge than `136_`'s model line in the same corner (`order` 0).

- It has no settings and no on/off. If it were turned off, the way to check in the README would not hold
- Up to v1.21.0 it was a MOD called `126_ui_title_version`.
  The old folder, its line in the order file, and its values in `settings/mod_settings.json` are removed by `drop_renamed` on GUI startup, on update extraction, and on watcher startup (`ABSORBED_MODS`).
  The update zip does not delete old folders, so if they were not removed, it would also be picked up as a MOD, and two hooks would place the same line again

The test is `tools/tests/test_title_version.py`.

### 5.15 `instantale_modloader.npcs` (reading characters)

How to create NPCs (`make_npc` and others; GAME.md §2.23), reading and writing affinity (`affinity_value` / `affinity_of` / `set_affinity`; GAME.md §2.25), and how to even out fields the LLM wrote (`clean_*`) are as in the table of §3.2.3.
Functions that read a character's state are placed here.

```python
from instantale_modloader import npcs

npcs.is_dead(character)                     # Is the character dead. False if unreadable
npcs.player_row(holder)                     # The relationship["player"] entry (the dict itself). None if absent
npcs.life_log(app, character)               # The life record dict ({"460日前-416日前": text, …}). {} if unreadable
npcs.life_log_text(app, character, limit=None)   # The same record as text to put in a prompt. Empty string if unreadable
npcs.LIFE_LOG_MODULE                        # Where the game's function that builds the record lives (scripts.llm.context_manager)
npcs.add_life_record(app, character, text, mark="〈労働の記録〉")   # Adds one line to the life record (1.24.0). True if added
```

| Function | Rule |
|---|---|
| `is_dead` | A game character uses `config['is_dead']` (GAME.md §2.22), and a modnpc character (`modnpc.Npc`; §5.7) uses the attribute `is_dead`; it looks at both. For a save's raw-data dict it reads the `config` item. False for None or when unreadable. The sentinel strings of `frames.attr` and function attributes are not treated as a mark. Whether failing to look up a character counts as death is decided by the caller |
| `player_row` | Reads both a runtime Character (attribute `relationship`) and a save's raw-data dict (item `relationship`). What it returns is the entry itself and not a copy, so rewriting it changes the character's entry. It does not create the entry when there is none (creating it would give an entry missing `affinity_text` and others). The earlier name `_player_row` also points to the same function |
| `life_log` | Calls the game's own `get_life_log_text(app, character)`. Despite its name, the return value is a dict (GAME.md §2.25). `{}` if it is not a dict, the function cannot be looked up, or it raises. Exceptions are not recorded (it is called every time in the middle of building prompts) |
| `life_log_text` | Turns the same return value into `str()` (a dict stays in Python's dict notation). An empty string if empty. If it exceeds `limit` characters, it is cut at `limit` characters and "…" is appended (None does not cut) |
| `add_life_record` | Adds one entry to `character.life_log` in the same shape the game writes, `{"day_start", "day_end", "summarized_count": 0, "content": mark + text + newline}`. If `start` / `end` are omitted, today (`ui.game_day`). `text` is written in the world's language (`i18n.context().world`) (the game passes this record to the LLM untranslated). `mark` (the leading mark) is also passed in the world language's form (the game's translation table holds the marks only inside whole-sentence regex rows and cannot look up a mark alone, so it is not translated). If the character has no record, today cannot be read, or the text is empty, it adds nothing and returns False |

Use `is_dead` in place of a copy that looks only at `config` and misses the death of a modnpc character.
Use `player_row` in place of the form that looked up `relationship` by both attribute and item and pulled out `"player"`.
Use `life_log` / `life_log_text` in place of the form that looked up the game's function from `sys.modules` wrapped in `try`.
Use `add_life_record` in place of the form where `349_` / `350_` / `351_` copied the same dict shape and added it to `life_log` directly.

The test is `tools/tests/test_parts_misc.py`.

### 5.16 `instantale_modloader.saves` (saves on disk and the world skeleton)

A way of reading that can be called from both outside the game (`tool.py`, `tools\`) and inside it ("what is needed in both" in §3.2.3).
The location, how to undo the obfuscation, and the list of worlds (`data_dir` / `decode` / `read_save` / `list_worlds` / `world_names`) are as in the table of §3.2.3.

```python
from instantale_modloader import saves

saves.save_path(world)          # Path of saves\<world>\savedata.json
saves.read_save(world)          # Its contents as a dict. None if unreadable
saves.world_data_path(world)    # Path of worlds\<world>\world_data.json (the pair of save_path)
saves.read_world(world)         # The world skeleton (the source of app.world_dict) as a dict. None if unreadable (the pair of read_save)
```

`world` is the folder name under `saves\` / `worlds\`, and is not necessarily the world name (if the world name is rewritten with an external tool, they disagree. The mapping is `world_names()`).
If `base` is omitted, the game's data location (`data_dir()`) is used.
`world_data_path` only builds the path and does not look at the file.
`read_world` returns None without raising when the file cannot be opened, cannot be read either as plain JSON or after undoing XOR, or is not a dict (the same as `read_save`. This avoids the whole list failing to appear because one world cannot be read while the screen is being built).
It reads from disk every time.
A saved copy that avoids re-reading (such as keyed by modification time) is held by the caller.
Use it in place of the form where MODs built the `worlds` path on their own and did `saves.decode`.
The skeleton is read-only (MODs do not write `world_data.json`; §6.4).

The test is `tools/tests/test_parts_misc.py`.

### 5.17 `instantale_modloader.i18n` (translation of MOD text)

The game holds Japanese text as the original and passes it through `scripts.languages:tr` to translate it where it is shown on screen (GAME.md §2.29).
MODs take the same form.
Write the Japanese original in the source, and pass it through the translation function `t` where it is shown.
The translations go in `lang/<language code>.json` in the MOD's folder.

```python
from instantale_modloader import i18n

t = i18n.translator(__file__)        # Once at the top of the module. Written the same way in submodules

t("宿に泊まった。")                                  # The translation in the current language
t("{name}は{days}日働いた。", name=name, days=days)  # Look up the form before filling, then fill
t.pick({"ja": "回復", "en": "recovery"})             # Look up a per-language dict in the same order
t.lang()                                             # The same as i18n.locale()
t.languages()                                        # The languages this MOD has translation tables for (the source language is not included)
i18n.locale()                                        # The game's language code (ja / en / zh-Hant / ru …)

KINDS = {"food": i18n.mark("食べ物")}                # Mark an original placed in a constant with mark,
label = t(KINDS["food"])                             # and pass it through t() where it is used

t("素材", _ctx="札")                                 # Give the same original a different translation by place (a key with context)
TAG = i18n.mark("素材", _ctx="札")                   # Give the mark the same context, and use t(TAG, _ctx="札") where it is used
i18n.game("攻撃力")                                  # Look up in the game's translation table (scripts.languages:tr)
i18n.game_forms("売買する")                          # For matching. The original and all of the game's translations (see "Matching the game's text" below)
i18n.game_patterns(STAY_PATTERN)                     # The game's regular expression, in the original and the current language's form

with i18n.override("en"):                            # For tests and tools. Only during this, locale() is en
    ...
```

`lang/en.json` is a flat dict from the Japanese original to the translation (UTF-8).

```json
{
  "宿に泊まった。": "Stayed at the inn.",
  "{name}は{days}日働いた。": "{name} worked {days} days."
}
```

| Rule | Content |
|---|---|
| Key | The Japanese original itself (for a MOD that sets `"source_lang"`, the original in that language. See "MODs whose source text is not Japanese" below). No ID is assigned. If the original is rewritten, the key changes too, so the translation is attached again (the extraction tool reports old keys) |
| Key with context | The key of `t(original, _ctx="札")` is `original + "\n#" + context` (in JSON `"素材\n#札"`). It is built by `i18n.context_key`. `_ctx` is a reserved keyword and is not used as an embedded value. `mark(original, _ctx=…)` is picked up with the same key |
| Lookup order | The current language, then `en`, then the Japanese original. An empty-string translation is skipped as having no translation. With `ja` the table is not consulted (nor is the context looked at). A call with context goes: the current language with context, then without context, then `en` with context, then without context, then the original |
| Embedding | `t(original, name=value)` looks up the translation and then fills it with `frames.safe_format` (§5.2). Unknown names stay as `{name}`, and a broken format does not raise. If no values are passed it does not touch the format. The original (a dict for `pick`) is a positional-only argument, so `text` and `choices` can be used as names of fill-in slots. The reserved names are `_ctx` and `_lang`, which cannot be used for a slot (the extraction tool counts it as a problem) |
| Naming the language | `t(original, _lang=language_code)` and `t.pick(dict, _lang=…)` look up in that language instead of the current one (the order is that language → `en` → the original). Text added to the game's prompts is looked up in that prompt's language (`p.lang` in §5.18), not the screen language |
| Empty-string values | `t.pick` skips an empty string as a missing value. With `_empty=True` it also accepts an empty string as a value (a joiner table such as `{"ja": "", "en": " "}`. 1.24.0) |
| Non-string values | Returned as is (passing None or a number does not crash) |
| Language | Read on every call (it changes midway on the settings screen). The order of deciding is `override`, then `scripts.languages.language`, then the environment variable `IML_LANG` (`ja` / `en` / `zh-Hant` …; ignored if empty), then `ja`. `IML_LANG` is consulted only when `scripts.languages` does not exist (tools outside the game), and if the language cannot be read inside the game it is `ja`. `ui.language()` is a function that rounds anything other than `en` to `ja`, and its return value is kept as it is (it consults neither `override` nor `IML_LANG`) |
| Loading the table | Only once, the first time each language is looked up. Translation functions in the same MOD's folder use the same table. It works with the original even if the table is missing or unreadable. A fixed table is read from the next injection |
| MOD folder | The folder with `mod.json`, found by walking up from the `__file__` passed. When called from inside the loader's package, it is the loader's `lang/` (`runtime/instantale_modloader/lang/`) |
| `pick` | Looks up a `{"ja": …, "en": …}` dict in the order current language, then `en`, then `ja`. None and empty strings are skipped. Non-string values (such as tuples) are also returned. If values are passed, they are filled into the string that was looked up |
| `mark` | Does nothing and returns its argument. A mark so that the extraction tool picks up originals placed in a module-constant table. The translating is done by `t(constant)` where it is used |
| `game` | `i18n.game(text)` returns the text passed through the game's `scripts.languages:tr`. An entry point to show words the game translates, such as the keys of item attributes, with the same translation as the game's screen. If the module or function is missing, it raises, or the answer is not a string, it returns the original text. Omissions are not recorded and the extraction tool does not pick them up |
| `override` | Only during `with i18n.override("en"):`, `locale()` returns `en` (for tests and tools). It can be nested and reverts on exit. It applies to the whole process. `None` does not change it. The saved table copy is not discarded |

`translator` takes `__file__` and not `ctx` because `ctx.mod_dir` can be used only during `apply()` (§3.1.3), and cannot be looked up from module constants of submodules or from inside hooks.
The loader reads MODs from file paths (`importlib.util.spec_from_file_location`), so `__file__` is set both for the entry module and for submodules read with `from . import`.
The way `tools/tests` loads them is the same.

The loader's own screen text (the houses and facilities screen, the inn room buttons and the one-line refusals, the battle effect lines, notices of stopped processing, and so on) likewise places `t = i18n.translator(__file__)` in each module and looks up `runtime/instantale_modloader/lang/en.json`.
`LABELS` / `TARGET_LABELS` / `ON_HIT` of `battle_effects` (read by MODs in the form `{"ja": …, "en": …}`) are copies built from the original and this table, and their shapes and values are as before.
To look up in the current language, use `battle_effects.label_text(kind)` and `battle_effects.value_text(kind, amount, target=None)` (a language not in the table gets English).
For entry points fixed to the string at the time of registration (the `label` of `hudicons.add`, the `exit_label` of `modfacility.register`), pass the text to be translated as a function (it is looked up again each time it is shown).

Missing translations are written to `out/i18n_missing.log` (the line shape is `[time] body`, the same as `ctx.logger`).

| Line | When |
|---|---|
| `missing <MOD> <language> "<original>"` | That language's table exists but the key is missing or the translation is empty. Once per (MOD, language, original) |
| `no-table <MOD> <language>` | That language's table does not exist. Once per MOD and language. It is not written per key |
| `unreadable-table (<reason>) <MOD> <language>` | The table cannot be read as JSON or is not a dict. Once per MOD and language |

A key that is not in the current language's table and was found in `en` is also written as a `missing` for the current language.
A call with context is not written if it was found with the key without context, and is written with the key with context when neither exists.
What has been recorded is remembered only during an injection (the same boundary as the log's generation rotation; §1.5).
Translation does not stop even if it cannot be written.

#### The language context (`i18n.context()`)

The game's language is not one value.
The screen can be Russian while the prompt parts are English (GAME.md §2.12.3).
The loader returns the language split into four.

```python
lang = i18n.context()
lang.screen    # the screen language (locale()). ja / en / zh-Hant / ru …
lang.module    # the language of the prompt parts the game is using now. ja / en / zh-Hant (ru is en)
lang.output    # the language the LLM is asked to write in. The same as the screen language (ru for ru)
lang.world     # the language of the current world (app.world_dict["language"]). The screen language while there is no world
i18n.prompt_module_language("ru")    # "en"
```

| Where it is used | Language |
|---|---|
| A MOD's text shown on screen | `screen` (the default of `t()`) |
| Text added to the game's prompts, and markers searched for there | That prompt's language (`p.lang` of the window. §5.18). Outside the window, `module` (`llm.prompt_language()`) |
| The instruction for the answer's language | `output` (`llm.output_language()`. The default of `add_language_rule`) |
| Words written to the save | `world` |

| Rule | Reason |
|---|---|
| Screen language → parts language is in one place, `PROMPT_MODULE_LANGUAGES`. A language not in it is `en` | ru has no parts of its own and used the english parts (GAME.md §2.12.3). Other languages have not been measured |
| `world` is the value in the world's dict. Within what was measured (ja, en) it was always the same as the screen language | Worlds are separate per language and cannot be loaded under another display language. The way it is decided is aligned with the world |
| It is read on every call. `override()` affects all four | It changes partway through from the settings screen |

#### MODs whose source text is not Japanese (`"source_lang"`)

A MOD whose text is written in English or another language puts the source language code in `mod.json`.

```json
{"entry": "my_mod.py", "api": 1, "source_lang": "en",
 "name": {"en": "My mod", "ja": "私の MOD"}}
```

```python
t = i18n.translator(__file__)
t("Stayed at the inn.")              # The original under English display. Under Japanese display it looks up lang/ja.json
```

| Rule | Details |
|---|---|
| Source text | Write the source in the `source_lang` language and pass it through `t()` where it is shown. The table keys are the originals in that language |
| Lookup order | When the current language is the source language, no table is looked up. Otherwise the current language → `en` → the original, and when the source is `en` it does not fall back to the `en` table (the current language → the original) |
| Japanese table | `lang/ja.json`. Create it with `python tools/i18n_extract.py --lang ja --init <MOD>` |
| Table of the source language | Not created. If one is placed it is not looked up, and `i18n_extract.py --check` and `check_mods.py` count it as an unused table |
| Not written, or empty | `ja` (the same as existing MODs). A non-string value also works as `ja`, and `check_mods.py` counts it as a problem |
| How to read it | `i18n.source_lang(__file__)` or the translation function's `t.source`. `mod.json` is read only once, the first time it is looked up |
| `pick` | Regardless of the source language, the current language → `en` → `ja` |
| Name and description in `mod.json` | `{"en": …, "ja": …}` as before. Without `ja`, `en` is shown on the Japanese screen too |
| Prompts it builds itself | If written in English, `llm.add_language_rule(message, source="en")` (§5.3 "Output language instruction") |
| Matching the game's prompts | The game has a prompt module per language (§5.3). A MOD that writes only English markers matches only under English display. `llm.for_language({"en": …})` returns None under Japanese display, so it can do nothing in a language that has no marker |

The source text of the loader and the tools (`tools`) stays Japanese.

#### Matching the game's text (`game_forms` / `game_translations` / `game_patterns`)

Text that the game writes to the screen, conversation log and save (button text, the keys of a facility's `choices`, the `<行動: …>` notation, relationship words, sentences of the life record) goes through the game's translation table, so it is written in English in an English world (`売買する` becomes `Trade`, `<行動: 話しかける>` becomes `<Action: Talk>`, `初対面` becomes `Stranger`).
Matching only against the Japanese original fails in an English world, so matching is done against all the forms taken from the game's translation table.
When writing, as before, use `i18n.game(original)`.

```python
i18n.game_translations("<行動: 話しかける>")
# {"ja": "<行動: 話しかける>", "en": "<Action: Talk>", "zh-Hant": "<行動: 交談>", "ru": ...}
i18n.game_forms("売買する")        # ("売買する", "Trade", "Торговать", "買賣")
label in i18n.game_forms("会話を終了する")
ui.choice_key(facility.choices, "売買する")      # The key present in the dict (§5.1.3)

for regex in i18n.game_patterns(r"(\d+)ヵ月泊まることにした。"):
    found = regex.search(line)       # Matches both the Japanese sentence and You decided to stay for 3 months.
for regex in i18n.game_shapes("報酬として{}Gを貰った。"):
    found = regex.search(line)       # Matches You received 150G as a reward. under English display
```

| Name | Content |
|---|---|
| `game_translations(text)` | A dict from language code to the game's text. The original is always included under the key `ja`. If the original exists in the exact-match table (`translate_dict`), all of that row; otherwise, the replacement of the first row of the regular-expression table (`pattern_dict`) that matches the whole original, filled for all languages. For the game's language, if `game(text)` (the answer of `tr`) differs from the original, it overwrites with that (a MOD's rewrite that wraps `tr` is included too). Languages not in the table are not included. An empty dict if not a string |
| `game_forms(text)` | A tuple of the original, then the game's language text, then the texts of the other languages in the table, without duplicates. An empty tuple if not a string |
| `game_patterns(pattern)` | When given the same text as the original `pattern` in the regular-expression table, a tuple of the original's regular expression and a regular expression made from the game's language replacement text. When the original is not in the table, under Japanese display, when that language has no replacement, or when it cannot be built, only the original's one. For an original that is not in the table and cannot be read as a regular expression, `re.error`. A compiled regular expression is also accepted |
| `game_shapes(template, sample="4096", fill=r"\d[\d,]*")` | A tuple of regular expressions made by filling the sample `sample` into the `{}` of the Japanese template `template`, passing it through `game()`, and replacing the sample in the answer with `fill`. Used for text the game assembles and then translates with `tr`, where the regular-expression table's row is not known (the arena's reward text; `233_` and `334_`). The rewriting by MODs that wrap `tr` (such as the currency name) is included. A template without `{}` gives the game-language text itself. Under Japanese display, when it is not translated, when the template has `{}` but the sample does not remain in the answer, or when it is not a string, an empty tuple; the caller matches the original form itself |
| `squash(text)` | The text with all whitespace removed (for matching notations: `<Action: Talk>` and `<Action:Talk>` are seen as the same) |
| `action_text(body, lang=None)` | Builds the action notation `<行動: body>` of the conversation log with the head of language `lang` (`<Action: ` in English). With `lang` omitted, the world's language. The head is taken from the `<行動: 話しかける>` row of the game's translation table, and a language without a head uses the English head. The MOD holds the translation of the body |
| `action_body(text)` | The contents if the text is the action notation of any language, otherwise None (differences in whitespace are ignored) |
| `action_heads()` / `ACTION_HEADS` | Language code → head of the notation. When the table cannot be read, `ACTION_HEADS` (ja, en, zh-Hant and ru copied from the game's table of 2026-12) |

How `game_patterns` builds the translated form.
The literal characters of the replacement text (`You decided to stay for \1 months.`) are matched as they are, and references such as `\1` turn the contents of that group in the original (`\d+`) into a named group `(?P<g1>…)`.
The group names `g1`, `g2` and so on correspond to the original's numbers.
For rows where the translation swaps the order of groups (the damage-taken sentence, the companion-fell sentence and so on; there are five rows in English in the form `\2 … \1`), reading by number would disagree with the original, so read by name (`match.group("g1")`).
For a row that refers to the same group twice, the second reference is `(?P=g1)`, and nested groups in the original are made non-capturing so as not to shift the numbers.

| Rule | Reason |
|---|---|
| The language looked up is the game's language (`scripts.languages.language`). `override()` has no effect (the same as `game`) | What is matched against is text the game wrote |
| `game_translations` does not fill languages not in the table with Japanese or English | If it did, a Japanese form mixed into matching in an English world could not be told apart |
| The regular-expression table uses only rows that match the whole original | The game's `tr` replaces by partial match from the start, so a short row hits part of a long sentence (`<行動: Xを購入した。>` becomes `Purchased <行動: X.>`). The matching entry point does not reproduce that breakage |
| What was looked up from the table is remembered (discarded with `reset()`). The answer of `tr` is not remembered (`game_shapes` passes through `tr` every time and remembers the regular expression per answer text) | The settings of a MOD that wraps `tr` change midway |

The training text that reaches `text_filters` (§3.3.31) was English, after translation (measured in `332_`).
Other text has not been measured (for the purchase line, the text after translation was passed to `tr` once more).
A MOD that places its matching in `text_filters` should accept both forms with `game_forms` / `game_patterns`.

#### Building and aligning the tables (`tools/i18n_extract.py`)

It reads the source with ast and collects the string literal that is the first argument of translation function calls and the argument of `i18n.mark("…")` (also `mark("…")` in plain files; see "How to write" below) (MOD code is not imported).
What it picks up are the names assigned `i18n.translator(...)`, names imported from another module of the same MOD (`from .text import t`), and calls through an imported module (`from . import text` then `text.t("…")`).

```powershell
python tools/i18n_extract.py --init 409_fix_crafted_item_type   # Create lang/en.json for a MOD with no table
python tools/i18n_extract.py                    # For MODs that have a table, add the missing keys with ""
python tools/i18n_extract.py --prune            # Remove keys that disappeared from the source from the table
python tools/i18n_extract.py --check            # Show discrepancies without rewriting. Exit code 1 if any
python tools/i18n_extract.py --lang zh-Hant 409_fix_crafted_item_type   # The table of another language, only that MOD
python tools/i18n_extract.py --lang ja --init my_mod                   # Create a Japanese table for a MOD whose source is English
```

- The order is the order of appearance of originals (by file relative path, then by line within it). Existing translations are kept, and keys not in the source are left at the end and reported until `--prune` is added
- A table is newly created only with `--init`. It is not created for a MOD that has no translation function calls at all
- A table of the source language (`"source_lang"`; `ja` if absent) is not created. If one exists it is counted as an unused table
- Output is UTF-8. Line endings match the existing file. A table that cannot be read, is not flat, or has the same key twice is not rewritten
- For the loader's own text, pass `instantale_modloader` in place of a MOD name
- For text of the tools' screens (.py directly under `tools`), pass `tools`. The table is `tools/lang/en.json`. It does not look under `tests` and `drive`
- Calls and marks with `_ctx="…"` add a key with context. A key without context is added only when there is a call without context. The slots of a key with context are counted on the original's side

Call forms that cannot be looked up in the table are shown with file, line and reason, and counted as problems.

| Problem | Form |
|---|---|
| Text after filling or concatenating | The first argument is an f-string, `"…".format(...)`, `"…" % value`, or a `+` concatenation that includes a string literal. Fix the original and pass values as keywords, or pass each part through `t()` before joining |
| A constant without a mark | The first argument's name (`X`), an attribute through a module of the same MOD (`rules.X`), or a name imported from another module can be resolved to an unmarked Japanese string literal directly under the module. For forms that look up a constant of a dict, tuple or list (`t(NAMES[key])`, `NAMES.get(key)`), if even one Japanese string inside (the value side for a dict) has no mark |
| Slot and keyword mismatch | The set of `{…}` names in the original (a literal, or a marked constant) differs from the set of the call's keywords. Calls that pass `**kw` and calls with no keywords at all (a form that fills separately later) are not checked |
| Filling by position | The original has `{}` or `{0}`. Make it the `{name}` form and pass keywords |
| Context | `_ctx` is not a string literal. The mark's context differs from the `_ctx` where it is used |
| Reserved name | The original's slot is `{_ctx}` (the translation function strips it as the context, so it cannot be filled) |

Names that cannot be resolved to an assignment directly under the module, such as local variables, arguments, comprehension variables, function return values and `self.X`, are not checked.

`tools/check_mods.py` (§2.3) makes the same judgment for MODs that have `lang/*.json` and for the loader.
It is readable as JSON; flat str to str; no keys that are not in the source; no source keys missing; no empty translations; the set of slots (`{name}`) is the same in the original and the translation; and none of the call forms in the table above.
Empty translations also count as problems, so keys added with `i18n_extract.py` stay red until the translation is written.

#### Language of the tool screens (`tools/gui.py`, `tools/modtool.py`)

The tool screens run outside the game, so they receive the language through `IML_LANG`.
It is decided in one place, `modtool.use_game_language(mod_dir="", root="")`, which `gui.py` and `world_settings_main` call at the very start of launch.
The order of deciding is: `IML_LANG`, then `ui_setting.language` in the game's `config.json` (under `saves.data_dir()`), then `ja`.
`config.json` also holds the API key, so nothing other than `ui_setting.language` is read out, and it is written neither to output nor to records.
The decided value goes into `IML_LANG`, so a MOD's settings screen opened from `gui.py` (a separate process) opens in the same language.
For a language with no table, it falls to the `en` table by the lookup order above.

`gui.py` inserts the language chosen from the menu's `言語 / Language` into this order (`gui.decide_language`).
The order is: `IML_LANG`, then `language` in `settings/gui.json`, then the game's display language, then `ja`.
`language` is one of `game` (the default; follow the game), `ja` and `en`, and an unknown value is read as `game`.
When chosen again it writes to `gui.json` and reopens the window in an environment with `IML_LANG` removed (there is no entry point to swap the text of an already built screen afterward).
Choosing again is not accepted in the middle of processing such as injection.
The menu's headings are not translated, and language names are shown in that language's own characters, so that even if the screen turns into a language the user cannot read, they can find the way back.
Tools opened without going through `gui.py` (`world_settings_main` and others) do not look at `gui.json` and appear in the game's display language.

| Entry point | Content |
|---|---|
| `modtool.t(original, **values)` | Looks up the base and `gui.py` text in `tools/lang/<language>.json`. If the loader cannot be looked up, it fills the original and returns it |
| `modtool.text_of(dict, fallback="")` | Looks up `mod.json`'s `{"ja", "en"}` (name, description, tool title) in the order screen language, then `en`, then `ja` |
| `modtool.label_lang()` | The language in which to look up a declaration's display name. `ja` for a Japanese screen, `en` otherwise. Passed as the `lang` of `config.full_label` and others |
| `modtool.default_text(text, default)` | Translates only when the argument's text is the same as the default original. Text a tool passed is shown as passed |
| `config.coerce(..., shown=True)` | Returns the reason text in the screen's language. The default `shown=False` is the original as it is (for logs) |
| `modtool.shown_default(declaration, value, mod_dir)` | If a string setting's value equals the default, looks up the default in the MOD's table in the screen's language. Otherwise the value as it is |
| `modtool.stored_default(declaration, field_text, mod_dir)` | The reverse of `shown_default`. If the field's text equals the translation of the default, returns the default (the original) |

The default of a string setting is shown in the field and in "Default:" with the translation from the MOD's table, and saving is done with the original as it is.
A MOD shows the game-language text if the value is left at the default, so showing a Japanese default on an English screen would disagree with the text that appears in the game.
`gui.SettingsDialog` and `modtool.Form` (when `mod_dir` is passed. `SettingsWindow.form` and `build_world_settings_window` pass it) take this form, and `tool.py` files that build string fields without using `Form` call the above two themselves.
A default with no translation in the table (such as text that goes into a prompt) is shown as the original.

For how to translate in a MOD's `tool.py`, see the docstring of `modtool.py` ("screen language").
On an English screen, fixed widths set to suit Japanese (button character counts, column widths) can be too small, so decide them from the width of the text.

#### How to write

- Text for a setting's default is looked up with `t()` only when the value is the same as the default original. Do not make the setting constant itself `i18n.mark(...)` (it would stop being a literal and drop out of the default check). Put the original in a separate constant with `mark`
- A value that serves as both data and screen (a value written into a save, a saved copy, or an item attribute key) keeps the original as it is with `mark` attached, and is looked up with `t()` only where it is shown on screen. Do not translate the value that is saved
- Text sent to the LLM, text used to match the LLM's answer, personal names, place names, item names and generated text are not passed through `t()`
- Full-width symbols and units on a line that contains words go inside the template (`"代金{fee}Gを支払った。"`). A symbol that only joins parts can be a symbol-only key (`i18n.mark("・")`)
- Characters used only to measure width are not translated
- Plain Python files that do not read the loader (those shared with the settings screen) are not made to read i18n, and the translated text is passed in as an argument
- For the mark of an original placed in a plain Python file, define `def mark(text): return text` directly in that file and write `mark("…")`. The extraction tool and `check_mods` pick up as the same mark as `i18n.mark` a function whose name is `mark` and whose body is only a single line returning its first argument as is (a docstring may be present). Do not keep a duplicate mark of the same text in the body's copy
- When showing words the game translates (such as item attribute keys) on screen, look them up with `i18n.game()` and do not copy them into your own table
- When matching against text the game wrote (button text, `choices` keys, notation, relationship words, sentences of the life record), do not compare with the original; compare against all the forms of `i18n.game_forms()` / `i18n.game_patterns()`

The tests are `tools/tests/test_i18n.py` and `tools/tests/test_i18n_extract.py` (matching the game's text is `tools/tests/test_i18n_game_match.py`, and the tool screens are `tools/tests/test_tools_language.py`).
Examples of conversion are `409_fix_crafted_item_type` (spelling of keys to add), `345_date_display` (text of a setting's default) and `351_blacksmith_overhaul` (screen text, and names that double as item keys).

### 5.18 `instantale_modloader.prompts` (the window that rewrites the game's prompts regardless of language)

The game keeps the functions that build prompts in a separate module for each language, and even the same function is written differently in each language (GAME.md §2.12.3).
Headings are `【クエスト情報】` / `[Quest Information]` and bullets are `- 売買の提案の場合:` / `- For trade offers:`, so a Japanese marker does not hit in an English prompt.
The window takes on this difference in one place in the loader.
A MOD opens a window for each game function (request name) and points at places with Japanese markers.

```python
from instantale_modloader import i18n, prompts

t = i18n.translator(__file__)
conv = prompts.window(OWNER, ctx, "conversation_facilitator", write=write)

@conv.edit
def add_trade_rule(p):                              # once before sending. p is a Prompt
    p.line("- 売買の提案の場合:").after(t("  - 値段を必ず添える。", _lang=p.lang))
    p.section("【クエスト情報】").append(t("- 期限: {days}日", days=days, _lang=p.lang))
    p.rule(t("取引の提案には値段を添える。", _lang=p.lang))   # at the end of the first system
    if p.has("【土地情報】"):
        ...

@conv.answer
def read(req):                                      # after the answer comes back (req.result)
    ...
```

| Name | Contents |
|---|---|
| `window(owner, ctx, managers=None, *, write=None, targets=None, late=False)` | Opens a window. `managers` is one request name, a collection of names, `fn(name) -> bool` or None (all). It also reaches the senders of the per-language modules (it sits on top of `llm.on_request`. §3.3.42). Reopening with the same owner, the same `managers` and the same `late` replaces it. `late=True` is the later stage (the table below. 1.24.0) |
| `Window.edit(func)` | Decorator. Calls `func(p)` before sending. To change the return type, put it in `p.req.structure` |
| `Window.answer(func)` | Decorator. Calls `func(req)` after the answer comes back (`after` of `on_request`) |
| `Prompt.manager` / `.lang` / `.context` / `.req` / `.messages` | The request name, the language of this prompt's body (`llm.Request.lang`. §3.3.42), `i18n.context()`, the original `llm.Request`, and a copy of the current messages |
| `Prompt.site` | The destination name for logs (the provider name, with `_ns` at the end for a send without structure. The same form as the former `site` of `wrap_outgoing`. 1.24.0) |
| `p.line(marker, *, role=None)` | The `Spot` of the line containing the marker. `after(text)` (adds the next line), `before(text)`, `replace(text)` (replaces the whole line), `append(text)` (continues at the end of the line), `text`, `found` |
| `p.section(heading, *, role=None)` | The `Spot` from the line after the heading up to just before the next heading (`【` or `[` + capital at the start of a line). `append` / `after` add after the last line of the section |
| `p.replace(marker, text)` | Replaces the marker's form in the current language with `text`. It does not search the map's partner of a line that merely contains the marker (the whole line). To replace the whole line, use `p.line(…).replace` |
| `p.rule(text, *, role="system", unless=None, sep="\n", strip=True)` | Adds at the end of the first system (or the first user if there is none), separated by `sep` |
| `p.append(text, *, role="user", last=True, unless=None, sep="\n", strip=True)` | Adds at the end of the last user. `strip` is what is trimmed from the end of the text before adding (True trims spaces and newlines, a string trims those characters, False trims nothing) |
| `p.content(i)` / `p.set(i, text)` | The text of the `i`-th message / replaces the whole text (for shapes whose place cannot be pointed to by a marker) |
| `p.sub(regex, replacement, *, role=None, count=0)` | Applies `re.subn` to the text of every message (only that message's with `role`) and returns the number of replacements. It does not look up through the map, so choose the per-language regex with `t.pick(table, _lang=p.lang)` and pass it (1.24.0) |
| `p.each(fn, *, role=None)` | Passes the text of every message through `fn(text)` and replaces it when a string comes back. Returns the number replaced. Where the shape that rewrote texts one by one with `llm.wrap_outgoing` moves to (1.24.0) |
| `p.batch(fn, *, role=None)` | Passes the non-empty message bodies as a list to `fn(list of bodies)`, and if a list of the same length comes back, replaces only the messages that changed. Returns the number replaced. If there is no body, `fn` is not called. A return value that is not a list, or has a different length, replaces nothing. The destination for the form that used to rewrite bodies with `llm.wrap_outgoing` by looking at the whole request (1.24.0) |
| `p.insert(i, role, text)` | Inserts one message before the `i`-th (at the end with `len(p.messages)`. 1.24.0) |
| `p.find(marker)` / `p.has(marker)` | The marker's form in the current language (None if absent). Not counted as a miss |
| `candidates(marker, lang, manager=None, *, exact=False)` | The candidate texts to search for the marker in language `lang` (in the order below). With `exact=True`, the map's partners of lines that merely contain the marker are left out |
| `forms(marker, lang, manager=None, *, exact=False)` | Only the forms from `candidates` to search for in that language's prompt (outside Japanese the Japanese marker is left out, and long forms that contain another form are left out). For MODs that search or count markers outside the window |
| `function_of(request name)` / `MANAGER_FUNCTIONS` | The name of the function that builds the prompt for a request name (`field_event_evaluator` → `quest_referee_event_evaluate_new` and so on. §2.9). The map is keyed by function names, so the window converts with this before looking up |
| `misses()` | The counts of markers that were not found, `{(owner, request, language, marker): count}` |

The order in which a marker is looked up as text in the current language.

| Order | Source | Contents |
|---|---|---|
| 1 | The marker itself | Japanese prompts, and language-neutral markers such as `- vfx:` |
| 2 | The hand-fixed table | `runtime/instantale_modloader/data/prompt_map_fixes.json`. `{language: {request name or "*": {marker: text or [texts]}}}`. Holds the places where the map misses |
| 3 | The prompt map | `runtime/instantale_modloader/data/prompt_map.json`. The partner line of the Japanese line that contains the marker. The function of the request name first, other functions after. A line identical to the marker comes before a line that merely contains it |
| 4 | The game's translation table | `i18n.game_forms(marker)`. Text the game passes through `tr` before putting it in the prompt (such as the rule lines for conversation choices) |

| Rule | Reason |
|---|---|
| If a marker is not found, only that operation does nothing. One `prompts: … not found` line goes to `modloader.log` for each owner, request, language and marker | The request does not fall over when the game's text changes. The misses can be sent to fixing the map |
| Places are decided per line. Inserting in the middle of a line works only in the language where the marker itself is present (`p.replace`) | The map holds pairs of lines. Translation changes the word order inside a line, so a position inside a line is not decided across languages |
| The game's messages list and dicts are not rewritten (copy and replace) | The same as `llm.edit_turn` |
| The same text is not added twice (`rule` / `append`. `unless` can name a different mark) | It does not pile up even if a window hits one request twice |
| Text to add is looked up with `t(original, _lang=p.lang)` | Under ru display the prompt is English. Looking up in the screen language puts Russian text into an English prompt |
| MODs that used to rewrite texts with `llm.wrap_outgoing` move to a `late=True` window (1.24.0) | The `wrap_outgoing` layer is inside the sender and ran after the window's rewrites, starting from the MOD registered last. The `late` stage is called in the same order after all windows that are not `late`, so when several MODs add to the same request the order stays as before |
| Moving to `late` keeps the order as before only when every MOD that stays in `wrap_outgoing` is applied before the MODs that move. In 1.24.0 only `130_` (the currency word), which is applied first, stays, and every other MOD that rewrote in `wrap_outgoing` (including the replacement rules of `111_`) moved to `late` | `wrap_outgoing` runs the MOD applied later first. If a MOD applied later stays in `wrap_outgoing`, the MODs moved to `late` come to run before it. The application order is not the numeric order (`load_order.json`). Rewrites that stay in `wrap_outgoing` read the current request's language with `llm.request_language()` (§5.3) |

Order of the rewriting stages (one send).

| Order | Stage | Order within |
|---|---|---|
| 1 | Windows and `llm.on_request` (not `late`) | Newest registration first |
| 2 | `late=True` windows and `on_request` | Newest registration first |
| 3 | MODs hooking the sender on their own (`ctx.wrap`) | The order of the hooks' overlap |
| 4 | `llm.wrap_outgoing` (the send layer. The three local points and cloud aliases) | Newest registration first |

#### The prompt map (`tools/prompt_map.py`)

```powershell
python tools/prompt_map.py              # build from the exe at game_path in settings\gui.json and write it
python tools/prompt_map.py --exe <exe>  # name the exe
python tools/prompt_map.py --check      # whether the written map was built from the current exe (exit code 1 if not)
```

The tool takes the strings of the Japanese and per-language prompt modules from the exe's Nuitka constants (GAME.md §1) and aligns them per function.
Function names are taken from recon's `out/recon/targets.txt` (rebuild after recon when the game's version goes up).
The text constants that were paired are split into lines, and only pairs of lines containing Japanese are written to the map.
Measured with hand-written English markers, the automatic alignment hits about 80%, and 96% of the map's English lines were present in the bodies of recorded English requests (VERIFICATION.md §3.152).
The Traditional Chinese alignment has not been checked by eye.
Misses go in the hand-fixed table. The tool does not rewrite the hand-fixed table.

---

## 6. Notes (list of rules)

Every one of them was made from a defect that actually occurred.

### 6.1 How MODs and the loader are built

| Rule | Reason |
|---|---|
| Write it so the result does not change however many times it runs | `apply()` runs many times through re-application (§3.4) and re-injection. If the form does not break even when multiple hooks fire, the choice of hook stops being fatal |
| Do not implement the same rule in two places | Discovery and application order are in `discover()`, and settings are in `config.py` (§1.3) |
| Do not write the same finding in two places | Facts confirmed in the real game go in `ui.py` / `frames.py` and GAME.md. MODs hold only design decisions (§5) |
| Write ordering assumptions in `after`/`before`, not in prose | Prose is not obeyed. Moving a row in the GUI can break it (§3.2.4) |
| Declare values the GUI can touch in `"settings"` | If they are only constants in code, the GUI cannot see them and a MOD update erases them (§3.8) |
| Do not use `safe=True` as a substitute for swallowing errors | The exception stays in the log but becomes invisible. When `safe hook failed` appears, fix it (§3.1.5) |
| In a `safe=True` hook, do not call `orig` for probing after the real call | What `_guard` remembers is "the answer of the last call to `orig`". If you probe the game side with synthetic arguments, the record changes to the probe's answer, and raising an exception there makes `safe=True` return to the game a value that is neither the original nor the hook's (this happened when `125_` called `orig` about 460 times in a brute-force sweep of the stages). To probe, call the original function with the wrapper removed using `patch.unwrap()` |
| Do not leave `force=True` in `on_ready` | It is a workaround for development. If shipped, side effects occur at every re-application (§3.6) |
| Do not put processing that checks a calculation with fixed inputs in `apply()`; put it in `tools/tests` | A pure calculation gives the same answer in any environment, so running it at every injection reveals nothing new. Put in a test, it is checked every time in CI. What is left at injection is only what can be learned only from runtime values and settings (such as a conversion table under the current settings) (`313_`) |
| Do not let a broken settings file or order file wipe out all MODs | Fall back to defaults, keep running, and report |
| When a fix could not be made, leave what was visible | Do not create a path that exits without recording anything. The first version of the MOD that copies trade raw data reached the hook in the real game but left not a single line of record, and nothing could be learned beyond "it did not work". In the version with a record added, a misreading (that the hooked function takes no arguments) showed up in one line. Writing only on failure causes no noise in normal operation |
| Use a MOD-dedicated `random.Random` for randomness | Using the global one shifts the game's own random sequence |
| Call processing that exists in the game itself. Do not rebuild it yourself | From the moment you copy it, differences from the game (state, order, number of entry points) become a source of defects. When a MOD drew the facility backgrounds, fixes continued six times, and it stopped after returning to the form where the game looks it up by name and generates it (§5.8). The same goes for values: the `回復` / `疲労負荷` of a recovery item (the keys for the amount recovered and the fatigue load) are made with the game's `get_heal_spec` / `get_heal_physical_integrity_barden` (`409_`). Before adding anything, look for whether the game has that processing, using recon, saves and `output_data`. What may be taken over is only the part measured as not being read by the game |
| A wrapper passes the arguments it received to `orig` as they are | If you receive them by name as `def hook(orig, self, a=None, b=None, *args, **kwargs)` and turn them into positions as `orig(self, a, b, *args, **kwargs)`, how it is called changes when the game calls with keywords. If the names differ from the game's, the value goes in both as positional and keyword and it crashes with `got multiple values` (the trading screen of `333_`; VERIFICATION.md §3.76), and the form received by an inner MOD also differs from the original. If you only want to look at the contents, receive with `*args, **kwargs` and read with `kwargs.get(name, args[i] if len(args) > i else None)` |
| Do not read `ctx` values inside a hook. Move them into local variables inside `apply()` | `ctx.mod_dir` and the like point to "the MOD currently in `apply()`", so inside hooks and `on_ready` they return `None` (§3.1.3). `os.path.join(ctx.mod_dir, ...)` becomes `TypeError`, and even if with `safe=True` every case returns to the original behavior, you cannot notice it is not working until you look at the log (`128_`) |
| Do not leave the verification process or played data in a distributed MOD's folder | The source, DOC.md and `mod.json` are the distributed product itself. If dated measurements, the history of failures and progress notes are written, comments become a work log and facts duplicate the md. What to leave is a summary of design decisions and their grounds; put facts in GAME.md / VERIFICATION.md and refer to them in the form `(GAME.md §2.10)`. Replace the names of worlds played, names of generated people and lands, and the contents of saves (money, day counts, paths like `C:\Users\<name>\`) with placeholders such as `<player name>`. Names of towns in worlds the game originally has are the game's content and may stay |
| Write the source for a premise you build a design on | The convention is to attach `実測` (measured) or `GAME.md §` to measured facts (§5). An assertion without a source cannot be told apart from a hypothesis, and a reader deciding it is a hypothesis is just as dangerous. In `307_`, "movement can run on another thread" had no source written but was correct (`206_` had already measured it). The negating side also says so only after measuring (VERIFICATION.md §3.13) |
| Do not decide behavior by an accumulating number (log limits are separate) | If a monotonically increasing value is a condition of a hook on the hot path, behavior after it is used up all sticks to the same value (`307_` kept passing 0 to `elapse_days` after its day budget was used up, and stopped that world's calendar). Make it an interval (a flag opened and closed with `try`/`finally`) or a clamp on the spot. However, whether an interval is enough depends on what you are hooking. `314_` hooks `AreaMoveManager.execute` itself (which is open for 5.7 seconds on the worker thread), so an interval is enough, but the side that calls `process_choice` returns in 2 ms, so an interval does not reach it (VERIFICATION.md §3.13) |

### 6.2 The game's UI and choices

| Rule | Reason |
|---|---|
| Do not write your own class name in a `PhaseSpec` | It is written into the save, and `getattr` fails when starting without the MOD |
| For a spec you build yourself, confirm even the argument values by measurement | It is executed on the game side when pressed, that is, outside your `try`. One mistake and it crashes |
| Rather than guess the possible values, look for a route that does not need to know them | If you pass it to the game's own entry point, you do not need to know the meaning of the arguments |
| Replace choices on the next frame, plus `hud.update_button_texts` | Drawing in the same flow as the press returns to the old screen (GAME.md §2.3) |
| Close the conversation before changing screens. Write the reason in `end_text` | If not closed, the portrait follows along. `end_text` remains in the summary and the life log |
| Do not interrupt in the middle of cleanup | Look at `is_adding_text` / `is_button_enabled` / `is_popup_window_opened` |
| Show a waiting indicator during long processing | If you do not, it looks as if input is accepted (GAME.md §2.4) |
| Touch the UI and pygame from the Clock (the main thread) | `execute` runs on another thread |
| Do not decide dimensions and coordinates on your own | Neither the grid's real size nor the layout's spec can be read. Use the value the game decided as the minimum and move only what is lacking |
| Do not read the design from absolute coordinates before layout | In a widget just rebuilt, the children are not yet placed. Derive it from the `pos_hint` fractions and the parent's size |
| Do not use environment-dependent characters in strings shown on screen | Characters outside cp932 (`▶` `»`) and NEC/IBM extensions (`①`) do not show, get garbled, or give `UnicodeEncodeError` on `print`. For the check, `charset_verdict()` in `test_battle_damage_display.py` can be used as it is |
| Do not put empty or whitespace-only values in the candidates of `"choice"` | The GUI treats an empty field as "unspecified", so for a setting that is not `allow_null` it is rejected the moment it is chosen, and because the list is read-only it cannot be undone. If you want "none" to be selectable, make a name such as `"なし"` ("none") the value |
| Do not put trailing whitespace in a choice's value | It is invisible in both JSON and the GUI, and you cannot notice it has gone |
| Do not use only the absence of your own mark as the check for removing someone else's button | Cleanup runs whatever the screen is, so buttons another MOD is showing right there also look like "no mark of mine" (`302_` removed Cancel from the confirmation screen of `309_`). The check is `marked_by_a_mod` (there is not a single key beginning with `mod_`) |
| Use for cleaning up leftovers only wording that exists only in that MOD | Generic words such as `やめておく` ("let's not") are also shown by other MODs and by the game itself. The ones whose mark is gone can be told apart only by wording |
| Do not find the widget to draw to by using the displayed string as a clue | The search misses as soon as a MOD that rewrites that string comes in (when `117_` replaced the story text, `112_` lost the label). Once the attribute name is known by measurement, look it up by name (VERIFICATION_LOG.md §2.32) |
| Do not call widget redrawing (`texture_update()`) yourself | When text is assigned, Kivy schedules one rebuild for the next frame. If a MOD also calls it itself there, it is doubled, and the cost goes into the frame time, so it cannot be seen as long as you measure inside the hook (measured: `112_` and `117_` used 3 times x 15 ms per character. VERIFICATION_LOG.md §2.34) |
| Do not choose a container's child by "first" | Kivy's `children` is newest first. If you want what has been there since the screen was built, search from the end. When adding to the HUD, use `ui.overlay_host` (§5.1.3) and do not write it yourself |

### 6.3 Measurement and observation

| Rule | Reason |
|---|---|
| Do not measure processing handed off asynchronously by before and after the call | `process_choice` returns immediately. Monitor the state continuously or measure inside |
| Do not try to read variables from a running frame of the game | A Nuitka frame builds its contents only when it goes into a traceback. Peeking at `frame.f_locals` during execution returns empty (measured: for all three frames at the end of a conversation, "0 locals"; `125_`). Locals can be read in crash records because they come through the traceback. If you need the caller's information, hook a function that receives it as an argument. However, the cells of a function's `__closure__` (`compiled_cell`) can be read and written even while alive (`stalls` writes `response_from_llm` of the send body; VERIFICATION.md §3.92) |
| Do not assume the caller's `f_locals` is a dict | From Python 3.13 on it is a write-back proxy (PEP 667), and rejecting with `isinstance(..., dict)` means not a single function frame can be read. The game is on 3.10 but tests run on the local Python, so it first shows up there. Copy it with `dict(frame.f_locals)` |
| Do not pick up objects from a module-level frame | The `f_locals` there is the module's globals. You would grab an object of the same type that happens to be lying there |
| Do not count the caller by the number of frames | The `@ctx.wrap` wrapper sits in between. Skip by file name, and name the owner class with `frames.owner_of` |
| If you monitor a hooked method with `MethodWatch`, accept that the answer comes late | If you take the raw `__code__`, it belongs to the loader's wrapper, which all of `patch.py`'s patches share, so if even one hooked function is on the stack, it answers "inside" (when `307_` hooked `QuestEndManager.execute`, `303_` / `304_` were caught up in it). It is blocked on the loader's side, but the fallback route scans all classes of `__main__` the first time for each piece of code, so it is heavy (from the second time, `owner_of` returns the remembered answer). If what you hook and what you monitor overlap within yourself, setting a flag in your own wrapper is faster |
| Do not use `hasattr` in measurement | It fires the `__getattr__` tripwire on itself. Use `frames.attr` |
| When hooking a function that receives `app`, check that what was passed is an app | There is a route by which a different object is passed |
| Do not guess attributes by name; print all of `vars()` | Searching by name misses |
| Ask the runtime for state instead of keeping your own record | Sound: `get_num_channels()`; screen: `hud.buttons[i].text`; roster: look at the contents |
| Fix only within what could be observed | `in_battle` was observed going 1 to 0, so lower it; `in_boss_battle` cannot be observed, so only record it |

### 6.4 The game's data and state

| Rule | Reason |
|---|---|
| Do not assume the save's shape equals the runtime shape | Roster, current location and return values can all take a different shape at runtime (GAME.md §2.7) |
| Do not trust flag names | `in_shopping` stays True even when not shopping. If you read it, `check_mods.py` reports an error (§2.3) |
| Be suspicious of places where a name or ID becomes a file path as it is | If a character that cannot be used in a path is included, it fails silently |
| Do not process the same value in multiple places. Correct it at a single entry point | Sanitizing separately in five places makes writing and deleting drift apart and creates a different inconsistency |
| Do not add your own keys to the game's data structures | They are written into the save, and there is no guarantee they remain after reloading |
| Write the fields that go in the save in the same order as the game | The save turns the dict into JSON as it is, so the order written becomes the order of lines. Even if the fields are all present, a different order breaks the display of the save editor, which reads the save from the top. Derive the correct order from real saves (for NPCs, GAME.md §2.23), build a template with all fields first and only overwrite (`dict.update` does not move the position of existing keys. Only missing fields are added at the end). The test compares by position, not by set, and the order it refers to is held on the test's side |
| MODs do not write to `world_data.json` (`app.world_dict`) | It is the world's skeleton, and is the means of returning to the state without MODs. A MOD that moves values on the world side is built with runtime replacement, plus the updated values in `state\`, plus re-application on load (the `World.__init__` wrapper of `318_`). The game looks up `world_dict` at runtime too, in trading and so on, so a feature that makes it look up something that exists only in the save goes through the integration API `save_lookup` (VERIFICATION.md §3.107) |
| Make a person's name unique in the world | Portraits are placed in `worlds\<world name>\characters\<name>\`, and if not present they are created and reused afterward (GAME.md §2.31). If two people have the same name, the one who appears later uses the portrait of the one who was there first (the contents do not get mixed). A MOD that creates people looks at `modnpc.names_in_use(app, skip=[own id])` before deciding a name, and changes a person who already overlaps to a free name when placing them (`330_` / `331_`; §5.7) |

---

## 7. Catalog of implementation examples

When writing a new MOD, it is quickest to read an existing MOD that uses a similar technique.

### 7.1 How to fix (how to apply a patch)

| Technique | MOD to read |
|---|---|
| A fix that only calls the game's own helper | `101_` / `107_` (applies to the route that is skipped what the normal route does) / `108_` |
| Use the value the game decided as the minimum and widen only what is lacking | `109_` (the height and width of the item detail box) |
| Fix one entry point to make the five downstream places agree | `110_` (corrects the name in `Character.__init__`) |
| Fix the raw data before it is assembled (when fixing only the object is undone by saving) | `120_` (fixes `character_value` of `generate_character` before `orig`, and rewrites every dict that has the id as a key) |
| Decide "who may be fixed" by the raw-data roster | `120_` (only those whose id is in `npcs`, so enemies, monsters and the player drop out naturally) |
| Where the quality of the generated result matters, stop generating and choose from a prepared table | `120_` (for names, both sound substitution and the LLM gave hits and misses. Looking them up from a roster makes the quality decided by the input. The result is also written to the raw data, so the name no longer changes) |
| Group the LLM output's variations by a normalized key before judging | `120_` (compares by the "skeleton of the reading" with notation variations, modifiers and surnames removed. Independent of the model) |
| Make it a fix that stops automatically when the game is fixed | `123_` (it fixes "because only the level disagrees with the other values", not "because it is a new start". If the condition is the disagreement itself, it does not run a single line in a version where the game is fixed) |
| Rewrite the game's classification without holding the game's wording | `125_` (brute-forces the order of the stages at the first call after injection and remembers it, and afterward handles by position. It holds no strings at all, so it is unaffected by language settings and version differences) |
| Pick up a counterpart that is not in the arguments by hooking the scene's manager | `125_`. When the function you want to fix does not receive the counterpart, the method of walking back through frames cannot be used in this game (a running frame's `f_locals` is empty; §6.3). Hook the places where the counterpart arrives as an argument (the manager at the entry and exit of that scene), and hold the counterpart per thread only while passing through. Take an id only if it could be looked up in the world's roster (if you use an "id that is not a counterpart", such as a conversation's serial number, as the key, the value changes per scene and looks "capricious"). Hook both entry and exit. With only one, the difference you attached is overwritten by the other's recalculation |
| Before swallowing a failure, record the arguments and types | `100_` (leaves the value and type, gives up, and returns `None`. It does not re-raise) |
| Since it is unknown which hook works, set up all of them. Once the effective one is known, remove the rest | `104_` (BGM) / `105_` (set up on both `chat` and `payload`, and removed payload once it was found in the real game that only chat fires) |

### 7.2 Prompts and the LLM

| Technique | MOD to read |
|---|---|
| Rewrite a function's arguments (without changing the shape of the output) | `103_` / `105_` / `301_` (attaches a conversation to `area_description`) |
| Judge by joining all messages, and rewrite each message | `111_` (for a prompt whose marker is scattered across system and user, nothing else matches) |
| Move processing that was done externally (a proxy) into the process | `102_` / `103_` / `105_` / `111_` (matches even the rule file's format. The body is already decoded, so some rereading is needed) |
| Hold a data file that is edited by hand | `111_` (the local side is placed in `state\`, and the MOD's folder is only read as an old location. For how names are divided, see §3.1.1.1. Only the one pointed at in settings is searched) |
| Re-read hand-written rules at every request | `111_` (looks at modification time and size. While unreadable, it continues with the previous rules, so it does not break when a save is mid-write) |
| Move the result by moving the entry value, without reading the game's formula | `313_` (the probability has `credibility*10+20` as an upper bound and is monotonic, so raising `credibility` before it enters the judgment never lowers the probability) |
| Read back after writing to confirm that the assignment went through | `313_` (if it did not go in, it rounds to an integer and puts it in again, and records the rounding only once. It does not proceed on "it will probably go through") |
| Ask the LLM a single question under your own manager name | `313_` (the records are separated under `output_data/`, so quality can be examined later. §5.3) |
| Put the same processing at multiple points but make it work only once | `111_` (a thread flag lets the inner ones pass through as they are, and it remembers the text it made to stop a second pass via another thread) |
| Stop heavy generation by a hash of the material, and inject only the result in the hook | `317_` (matches the material's hash against the saved value, and generates once on another thread only for the land that changed. Inside the conversation hook it only adds a string, so there is no delay and no accident of not returning) |
| Do not put "a value that moves with time" in the hash | `317_` (if the days of stay go in the hash, it regenerates every day just from being in that land. Only the deeds go in the hash) |
| In two-stage generation, pass the first stage's output to the second | `317_` (each land's reputation text, then one epithet for the world. If the original events were passed too, the same fact would go through the LLM twice, and the prompt would grow by the number of lands) |
| Limit the count by the trigger and the result by the instruction | `317_` (regenerate only on a qualitative change, and put in the prompt "if there is no material to overturn it, return the same name". Gaps in defining the trigger and the model's variation compensate for each other) |
| Separate "could not read" from "read but has no content" | `317_` (for the former, it does not save the hash and asks again at the next match; for the latter, it saves the hash and counts it as consumed. Without separating them, the same question is repeated to a model that gives no answer) |
| Block the place the LLM escapes to from the instruction | `317_` (the rule "do not add what is not in the record" took effect even on epithets and 73% became empty. Write one line of exception in the prompt and also place a check on the code side. VERIFICATION_LOG.md §2.63) |
| Wording used in any world is written with relationships and events only, not things of a stage | `132_` (seeds for backstories. Even phrasing like "grew up tending livestock" or "used to work copying manuscripts" works from the medieval to the modern but sticks out in a space or wasteland world. Do not write creatures, terrain, weather, kinds of buildings, job titles, institutions or technology; use only relationships between people, events, and differences in status. After writing, resend in a space world and a post-apocalyptic world to check. Adventurers, guilds and mercenaries may stay as premises present in every world) |
| Vary the length of the generated result each time | `317_` (if only "within N characters" is instructed, the model gathers in the same length band. Draw the target by random number and instruct "about N characters", and state the upper limit firmly separately) |

### 7.3 UI, choices and conversation

| Technique | MOD to read |
|---|---|
| Add your own choice button and intercept the press | `301_` (`on_button_press` + your own key) |
| Start the game's own phase yourself | `300_` (`ConversationStartManager`) / `301_` (`DisplayQuestChoice`) |
| Copy the game button's `args` without knowing the possible values, to trigger the same processing | `307_` (the `mode` of `AreaMoveManager`) |
| Close a conversation correctly before moving on | `301_` / `348_` (`ui.Screen.end_conversation`; `farewell.py`) |
| Hide the seam of the screen with a waiting indicator | `301_` (`busy_off(restore=False)`) |
| Wait until hands are free and then execute | `300_` / `348_` (`when_idle`) |
| Add one widget of your own to the HUD without using the choice frame | `113_` (the font is copied from the story text's label. Kivy's default has no Japanese) |
| Add to a screen that is already built at the time of injection | `ui.on_title_screen` (used by the loader's version line and `136_`. Just hooking `__init__` shows nothing on the title screen in front of you. It holds two routes, the `on_ready` one that walks from `Window`, and both call the same function. It removes anything with its own mark before adding, so it ends up as one whichever way it comes) |
| Line up next to a widget another MOD placed | `122_` (looks up the other from the HUD's record, copies its size and binds `pos`/`size`. Waiting for a redraw would make it follow one step late) |
| Show reading material without moving the game's screen | `122_` (`ModalView` + `ScrollView`. Properties that differ between versions are applied only to the one that has them) |
| Do not put long text in a single Label | `122_` (Kivy's Label draws the contents into one texture, so beyond the GPU's limit (16384 px in many environments), nothing is drawn and no exception is raised. VERIFICATION.md §3.21) |
| Keep information that flows by and vanishes as an append-only record | `122_` (JSON Lines in `state/`, one line per entry. Even if it crashes midway, only the last line is broken) |
| Change the dimensions the game decided in a way that can be undone | `109_` / `113_` (the design value is stored on the widget itself. If held in a MOD-side variable, on re-injection the changed value would be stored as the design value) |
| Fit an overflowing list without changing positions or the size of the contents | `115_` (increase `cols` of the `GridLayout`. Widgets are not moved, so it does not conflict with cleanup on opening and closing) |
| Choose the targets you may touch by "the capability that makes that fix work" | `115_` (only a container with `cols` and `minimum_height` can become columns. Choosing by capability rather than type name drops unrelated targets naturally) |
| Do not save dimensions before layout runs | `115_` (a check that matches against a back-calculated value is always true. The first version took `(0, 0)` as the design value because of this defect) |

### 7.4 State and cleanup

| Technique | MOD to read |
|---|---|
| Connect MODs through a file (do not import) | `301_` from `311_` / `121_` from `317_` (the reading side adds nothing if there is no file. It works even if the other is turned OFF) |
| The reading side builds the path with `os.path.join(ctx.state_dir, …)` | `121_` (`ctx.state_path()` creates the parent, so an empty folder remains in the `state\` of someone not using the other MOD. §3.11) |
| Pass the signal that something was pressed with a single file | `121_` to `317_` (the UI side places it and the owner removes it at the next match. The existence of the file itself is the signal and its contents are not read, so neither races nor version mismatches occur) |
| Clean up leftovers already written into the save at injection or load time | `107_` (`in_battle`) / `110_` (invalid names) |
| Ask the runtime for the current state and clean up | `106_` (pygame channels) |
| Change only "where the result goes" without stopping the game's processing | `348_` (replaces the answer of `get_party_leave_facility` and the argument of `move_npc_to_facility`) |
| Do not let the game's processing itself happen | `348_` (on a quest dismissal it does not go through `remove_party_member`, and also suppresses the re-placement and the wording, telling them apart by the saved copy) |
| Tell apart data whose location is unknown by its contents | `348_` (`ui.party_stores` / `pick_store`) |
| Intercept a value the game calculated and do the same thing to someone else | `306_` (hooks `gain_exp` and copies the points that went to the player to the companions. It does not read the formula) |
| Keep and save state that spans multiple scenes (across re-injection and restart) | `307_` (the reservation of a trip. It advances the stages and discards it if the premise collapses) |
| Hold "are we inside that processing now" with a flag in your own wrapper | `306_` (`MethodWatch` becomes a heavy fallback route. §6.3) |
| Restore information lost by a rewrite from the records | `311_` (returning the recorded `facts` to the extraction prompt brings back the lost facts and also stops reporting the same fact again every turn) |
| Derive a number the game does not give from the difference before and after a state | `308_` (compares everyone's HP before and after one move. It reads neither the damage formula nor the vocabulary) |
| Place the reporting point of a difference in many places without reporting twice | `308_` (the method of recording the previous value in one place. If "compare, report, advance the record to the current value" is a single operation, reporting points do not overlap however many are added) |
| Move only one upstream number and leave the downstream to the game | `318_` (raising a quest's difficulty makes the enemies, rewards, talents, shop stock and material prices follow through the game's own calculation. Changing stock and crafting separately would fail to keep up with game updates. The same idea as "delete it and let the game make it itself" of `312_`) |
| Do not add differences; save the original value and write "original value + current amount" each time | `318_` (it settles to the same value however many times it runs, and is correct even if the settings change. A form that adds differences accumulates both misses and double application without anyone noticing. The original value is saved, so it can be restored on removal) |
| Values the game rebuilds are made from the original values without looking at the MOD's change | `318_` (even when a land's quests were raised up to +20, new quests were made in the original range. "The game looks at its own range and makes them" was denied in the real game, so it raises again at every generation. VERIFICATION_LOG.md §2.66) |
| A rewritten value showing on screen does not mean it remains in the save | `318_` (`app.world_dict['quests']` is the world's template, and the list being played is `app.world.quests`. Writing to the former is written into the world file and rides along even to another character in the same world. GAME.md §2.9.1). The loader's `ui.quest_stores` also had the template as the second one until v1.15.0, and the values `301_` / `307_` / `325_` / `336_` wrote to quests reached only the running list (the log of the number written was always `1 store(s)`) |

### 7.5 Measurement and investigation

| Technique | MOD to read |
|---|---|
| Identify a route read-only | `205_` / `206_` (place the probe after the fix, that is, on the outside) |
| `__getattr__` tripwire | `201_` |
| Pick up only changes in screen state (watch with `Clock` and write only when it changes) | `234_` (reading from a thread means reading Kivy from outside the main thread. `206_` used a 20 Hz thread until version 2 and removed it in version 3) |
| Make the startup record once per process (do not repeat on re-injection) | Place a flag in `sys`. `200_` / `205_` / `206_` / `207_` / `210_` / `220_` / `222_` |
| Narrow down first with only the records that remain | `215_` (matches the LLM records in `output_data/` against save backups, and eliminates candidates before going to the real game) |
| A probe MOD does not fill the log with its own measurement | `214_` (brute-force calls are excluded from its own record with `state["probing"]`) |

---

## 8. Limitations

- Injection happens after the game starts, so it cannot patch code that runs at import time.
  If it becomes necessary, switch to a method that hooks `Py_InitializeEx` with a `python310.dll` proxy DLL
  (requires MSVC Build Tools and administrator rights, and an Epic repair restores it)
- If injected during inference that holds the GIL for a long time, the stub's completion is delayed
  (it cuts off the wait at 30 seconds and returns "pending", but the stub itself completes afterward.
  The GUI shows it as waiting for completion, not as a failure, and follows the update of `status.json`. The CLI's exit code is 0)
- Your own choice buttons can be written into the save as leftovers.
  They hold a harmless existing class in the spec so nothing breaks, but pressing them without the MOD does nothing
- Paging of choices has been measured up to the `次` (Next) slot (the map's value `'next'`). `ui.pressed_entry` makes a non-integer slot None and lets `orig` be called as it is (GAME.md §2.2). The Back-side slot on the second page and later has not been measured
- A native crash (`%LOCALAPPDATA%\CrashDumps\instantale.exe.*.dmp`) is not a Python exception.
  It is left in neither `crash_log.txt` nor `001_`, and analysis needs cdb/WinDbg

<!-- ja-source: 0=da39a3ee5e 1=18005c37ef 2:0=f9b05ea164 3=eddb10fb1b 4:1=ab128de054 5:1.1=f447acb6cd 6:1.2=b17156990c 7:1.3=5d287fee1e 8=26521d0794 9:1.4=cc32eca2f3 10:1.5=83a9852074 11:2=f22361b010 12:2.1=f5dc391240 13:2.2=23aab3d0ea 14:2.3=1ca46e4704 15:2.4=a34316e28c 16:2.5=795f122d39 17:2.6=68d4614085 18:2.6.1=f5070781e0 19:2.6.2=95d4d52a59 20:2.7=cb2a1a6443 21=22ca6fbb52 22=c6047d887a 23=af1229a4a1 24=ad90f192c5 25=76f550a6d9 26:3=6564a8cc05 27:3.0=4153d59f6b 28=1c70ee22dd 29=3584bb11f2 30=e00b665968 31=33a51a43f3 32=15ab00f733 33=18a80c74d1 34:3.1=daa8343989 35:3.1.1=9c713b5c4e 36:3.1.1.1=8fa06d37b8 37:3.1.2=669dd2fd3b 38:3.1.3=25943c0f59 39:3.1.4=74afc336dc 40:3.1.5=b5b631c336 41:3.1.6=d748581ce5 42:3.2=819aa1e0ea 43:3.2.1=66c9a04aa0 44:3.2.2=6372530c5e 45:3.2.3=0f5c638c52 46=3707604152 47=c31b69043d 48=d471308a7a 49=cdb088a9ff 50:3.2.4=cc5f7bab9f 51:3.2.5=8bc2c2909e 52=e2ef3246fb 53:3.3=86a7d02a0a 54:3.3.1=d5e03812fe 55:3.3.2=1b9df5fa89 56:3.3.3=f62177baec 57:3.3.4=6941085ffb 58:3.3.5=00503ef584 59:3.3.6=7735a30324 60=38eea4c1c9 61=47e6b5f781 62:3.3.7=84cfa22c54 63:3.3.8=f30c482720 64:3.3.9=3059d483d8 65:3.3.10=0563d9e684 66:3.3.11=f812dcd8d9 67:3.3.12=7649f84549 68:3.3.13=c2191b1046 69:3.3.14=3d69e471ce 70=4d20c9da33 71=60779f0a33 72:3.3.15=30e2c2a09b 73:3.3.16=588e022c89 74:3.3.17=7e530e5189 75=59066235f2 76:3.3.18=4d955e1056 77:3.3.19=cf7c48b940 78:3.3.20=b7df25e66b 79:3.3.21=98de2e0b33 80=53190dac13 81=ad1d5a5680 82=367fb2286e 83:3.3.22=6c7c3c1d4a 84:3.3.23=aadd760bb8 85:3.3.24=44829e4742 86:3.3.25=b9e330f701 87:3.3.26=8cf4ddb3e8 88:3.3.27=ce38fcd397 89:3.3.28=fb87834944 90:3.3.29=ac48e7e5b3 91:3.3.30=f99f334ae7 92:3.3.31=7ec9f27cfd 93:3.3.32=b2a5a5c364 94:3.3.33=f3deeb3cfb 95:3.3.34=ff5b7ba614 96:3.3.35=ac06ba9709 97:3.3.36=0781039c22 98:3.3.37=533c42a602 99:3.3.38=9506ae9b70 100:3.3.39=96196a109c 101:3.3.40=207ba14ba1 102=83098b7153 103:3.3.41=9b6ef392a9 104:3.3.42=1fe0520e7f 105=247d3628da 106:3.3.43=787ad137b1 107:3.3.44=be08b2e2be 108:3.3.45=a11df9b73f 109:3.3.46=8ca3c8df5c 110:3.4=44d6717037 111=6cf7026613 112=b2b5ff1273 113:3.5=8ba6176887 114:3.6=8e27900eef 115:3.6.1=2d830e93f8 116=1993dfec7b 117=4f7cfca0fc 118:3.7=2fb1bc4039 119:3.7.1=baa7ee5d0e 120:3.7.2=bac9f90978 121:3.7.3=1f2409ad35 122:3.8=e0202eee34 123:3.8.1=8945dea491 124:3.8.2=c8e6dbf806 125:3.8.3=104f57822c 126:3.9=b7c53c6e28 127=3d949bb900 128=d6bb8897a2 129=9c871cd83a 130:3.10=10d2ba1df1 131:3.11=1c00e83d2d 132:3.11.1=91c53b2228 133:3.11.2=808d7654a5 134:3.12=6f70415833 135=bdbcc5008c 136=b0f1687a9c 137:3.12.1=1a1cea8a50 138:4=746db00dc1 139:4.1=3b2049f296 140:4.2=50ea552c43 141:4.3=c94e49a635 142:5=8e2866db2c 143:5.1=18b6dbd75a 144:5.1.1=8beec608ff 145:5.1.2=25d85622f3 146:5.1.3=32997567b2 147:5.2=4247c1d070 148:5.3=d8bc550f83 149=aee98bb016 150=26c2e9ac39 151=939e7714ad 152=ba5e00746f 153=be1e409923 154=7502a035de 155=515426c941 156=c38b27fbcd 157=17a804fe73 158=fd453ab17b 159:5.4=1f57ee0768 160=5ab3cd923a 161=1f04fef69b 162=ffb16dfd35 163=36c5072f25 164:5.5=68e157fe8a 165:5.6=fba0ec2966 166:5.7=4e130e5913 167=3b1535a272 168=1fa5ecf27d 169=002cc7c504 170=6221dc8f75 171:5.8=b2184fd21b 172=6799d22513 173:5.9=214a343805 174:5.10=ba0ae01f0f 175:5.11=d8b1c13447 176:5.12=7f87ffe8ce 177:5.13=f96a3ca4b2 178:5.14=13a4218f4a 179:5.15=47ced75bd4 180:5.16=03614b8d92 181:5.17=11a628c7b5 182=8fd052ca59 183=f93311a634 184=5dde353c01 185=d0efb4876a 186=ce524b3fd6 187=9276d0fe82 188:5.18=e7a87f80f7 189=b9ab27a2d1 190:6=812a55ad08 191:6.1=ef2ace5cb0 192:6.2=52cd96fe06 193:6.3=e471c910b0 194:6.4=fd32bdf997 195:7=2c0dd3e0ba 196:7.1=87b1177a92 197:7.2=19063c3d86 198:7.3=e6dfa43773 199:7.4=968b988efc 200:7.5=ed02584352 201:8=10b0b6d88e -->
