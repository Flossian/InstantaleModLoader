# How it works and how it is laid out

If you only write MODs, §4.1 and §8 are enough.

## 1.1 Why injection

The game is a Nuitka standalone build, and all pure Python modules are compiled to native code inside `instantale.exe`.
There are no `.pyc` files, so neither decompiling nor replacing files is possible.

CPython itself, however, is dynamically linked as `python310.dll`, and it exports the C-API.
So the loader injects code into the running interpreter and has it executed.

```c
PyGILState_STATE s = PyGILState_Ensure();
PyRun_SimpleString(bootstrap);
PyGILState_Release(s);
```

A small x64 stub that does this is written into memory allocated in the game with `VirtualAllocEx`, and run with `CreateRemoteThread`.
It needs no C compiler and no administrator rights, and it writes nothing to the game folder.
The injected code calls `instantale_modloader.boot()`, and `boot()` applies the MODs in the order of `load_order.json`.

The injected code leaves no names in the game's `__main__`.
`PyRun_SimpleString` runs in the namespace of the game's `__main__`, so a module-level `import` or assignment overwrites the game's names.
A single `import datetime` stops the game's own crash report from working (VERIFICATION.md [§3.33](../../verification/3.33.md)).
So all of the code goes into one function, and that function is removed with `del` at the end.
`test_injector_bootstrap.py` checks this structure.

## 1.2 File layout

```text
InstantaleModLoader.bat   Opens the GUI (the only launch file of the distribution)
make_dist.bat             Builds the three distribution zips (full / lite / assets) into dist\<version>\
LICENSE, NOTICE           The license, and the rights notices for contributed MODs. Included in every zip
runtime/instantale_modloader/   The loader itself. Runs inside the game process
runtime/mods/             The MODs. One per folder
    <folder>/mod.json       Metadata and the declaration of the entry file (§3.1.6)
    <folder>/DOC.md         The description for players (§2.7). The English version is DOC.en.md
    <folder>/lang/          Translation tables for that MOD's strings (§5.17). May be absent
    _template/              The template for a new MOD. Starts with `_`, so it is not loaded
    load_order.json         Application order ("order") and the disabled list ("disabled") (§3.2.1)
    load_order.local.json   An order for a development machine only. Used instead of load_order.json if present (§1.3). Outside git
tools/                    The GUI, injection, checks, and document builders. Run outside the game process
docs/                     The documents
discontinued/             MODs whose development has ended (§2.6.1). Excluded from the loader, the distribution, and CI
assets/                   Source files of the images. Kept in the repository only
.github/workflows/ci.yml  CI (§2.5)
```

The following folders are created at run time, and are included in neither git nor the distribution.

| Folder | Contents |
|---|---|
| `settings/` | The settings you chose. `mod_settings.json` (per MOD) / `gui.json` (the GUI) / `loader.json` (the whole loader. [§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode)) |
| `out/` | Logs, recon output, `status.json`. Safe to delete ([§3.11](files.md)) |
| `state/` | Persistent data of the MODs. Deleting it loses the MODs' progress ([§3.11](files.md)) |
| `recon_history/` | Recon output saved per game version (GAME.md [§1.1](../game/recon.md#11-the-recon-lists-outrecon)) |
| `local/` | MODs not planned for distribution ([§2.6.2](workflow.md#262-mods-not-planned-for-distribution-local)) |
| `dist/` | The output of `make_dist.bat` |

### Documents (`docs/`)

| Location | Contents |
|---|---|
| `TECH.md` / `GAME.md` | The overview and the table of contents |
| `tech/*.md` / `game/*.md` | The body of TECH and GAME. Refer to a section in the form `TECH.md §3.9`, without the name of the file that contains it |
| `README.md` / `CONTRIBUTING.md` | How to use the loader, for players / the guide for people who send a MOD |
| `MODS.md` / `MODLIST.md` | Descriptions and a quick list of the bundled MODs. Generated ([§2.7](mod-docs.md)) |
| `VERIFICATION.md` / `VERIFICATION_LOG.md` | The overview and index of the verification records. The body is one file per section in `verification/` |
| `en/` | The English versions, with the same names and the same folders (`en/tech/`, `en/game/`). The verification records are Japanese only |

### Tools (`tools/`)

Only the files marked ○ under "Shipped" are included in the distribution.

| File | Role | Shipped |
|---|---|---|
| `gui.py` | MOD list, application order, ON/OFF, settings, updates, launching the game and injecting | ○ |
| `gui_theme.py` / `gui_update.py` | Colors and fonts of `gui.py` / checking for updates, release notes, extracting the zip | ○ |
| `injector.py` | Injection (`--unload` removes it. [§3.10](lifecycle.md#310-reverting-patches-unload)) | ○ |
| `watcher.py` / `watch.bat` | Watches for the game to start and injects automatically. No GUI (§1.4) | ○ |
| `logrotate.py` | Log rotation (§1.5) | ○ |
| `check_mods.py` | The static check of MODs ([§2.3](workflow.md#23-the-static-check-toolscheck_modspy)) | ○ |
| `i18n_extract.py` | Synchronizes the translation tables with the source text, and checks them ([§5.17](i18n.md)) | ○ |
| `mods_meta.py` | Parses `author` in `mod.json`. Used by the other tools | ○ |
| `modtool.py` | The shared module for settings screens bundled with MODs ([§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool)) | ○ |
| `llm_ctx_probe.py` / `llm_ctx_probe.bat` | Measures the context length of a local LLM and gives the best value (for `127_`) | ○ |
| `lang/en.json` | The English table for the GUI and the settings screens ([§5.17](i18n.md)) | ○ |
| `build_docs.py` | Generates the tables of contents of `TECH.md` and `GAME.md`, and the § links ([§2.7](mod-docs.md)) | |
| `build_verification.py` | Generates the index and links of the verification records ([§2.7](mod-docs.md)) | |
| `build_mods.py` / `list_mods.py` | Generate `MODS.md` / `MODLIST.md` ([§2.7](mod-docs.md)) | |
| `check_docs_en.py` | Checks whether the English versions reflect the changes to the Japanese originals ([§2.7](mod-docs.md)) | |
| `release_body.py` | Joins the languages of the release notes ([§2.7](mod-docs.md)) | |
| `prompt_map.py` | Builds the prompt map from the game's exe ([§5.18](prompts.md)). When the game's version goes up, run it after recon | |
| `check_tool_screens.py` | Actually opens the bundled settings screens and takes screenshots of them ([§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool)) | |
| `*_probe.py` (other than `llm_ctx_probe.py`) | Measure bias in LLM output or in the choice of images, without the game | |
| `draw_hud_icons.py` / `make_labor_icons.py` | Generate the icon images | |
| `rebalance_saved_bgm.py` | Fixes the BGM bias in existing saves (for `104_`) | |
| `drive/` | Operates the running game from outside ([§2.2](workflow.md#22-the-edit-loop)) | |
| `tests/modkit.py` | Functions the tests share, and a class used in place of `ctx` | |
| `tests/test_*.py` | Tests that run without the game ([§2.1](workflow.md#21-steps)) | |

### The loader itself (`runtime/instantale_modloader/`)

The foundation:

| File | Role | Section |
|---|---|---|
| `__init__.py` | `boot()` / `discover()` / `unload()`, `ctx`, `status.json`, re-applying deferred targets | §1.3 / [§3.1.3](mod-basics.md#313-the-ctx-api) / [§3.4](lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication) / [§3.7](lifecycle.md#37-which-mod-hooked-where-the-registry) |
| `patch.py` | `@patch` / `@wrap`, alias rebinding, generation management | [§3.1.4](mod-basics.md#314-arguments-of-ctxpatch--ctxwrap) / [§3.5](lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management) / §4.1 |
| `patch_registry.py` | The registry that records which MOD hooked which target | [§3.7](lifecycle.md#37-which-mod-hooked-where-the-registry) |
| `config.py` | MOD settings, and the settings of the whole loader | [§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) / [§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode) |
| `migrations.py` | Migration after an update. Moves the folders of renamed MODs, the order file, and the settings to the format of the current version | [§3.1.1](mod-basics.md#311-folder-and-entry-point) |
| `gates.py` | The shared module that hooks a game function in one place and calls the before/after processing registered by MODs in order | [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving) |
| `recon.py` | Examines the structure of the game's functions and data, and writes it to files | GAME.md [§1.1](../game/recon.md#11-the-recon-lists-outrecon) |
| `drift.py` | Detects that MODs stopped working because of a game update | [§5.13](game-data.md#513-watching-for-game-updates-instantale_modloaderdrift) |
| `stalls.py` | Ends the game's waiting state when a worker thread exits with an exception | [§5.12](jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls) |
| `gctuning.py` | Shortens the pauses caused by Python's full GC | [§5.19](jobs.md#519-shortening-the-pauses-caused-by-the-full-gc-instantale_modloadergctuning) |
| `title_version.py` | Shows the version and the model name of a local LLM on the title screen | [§5.14](game-data.md#514-the-version-on-the-title-screen-instantale_modloadertitle_version) |
| `_discovery.py` / `_lifecycle.py` | Parts of `__init__.py`. Finding MODs, their application order, and reading `mod.json` / starting, reapplying, and removing | |
| `_ui_screen.py` / `_ui_title.py` / `_ui_party.py` | Parts of `ui.py`. `Screen` / the title screen / the party lists. MODs use them through `ui` | |
| `_llm_send.py` / `_modnpc_talk.py` | A part of `llm.py` (replacing the sending functions) / a part of `modnpc.py` (saving during a conversation). MODs use them through `llm` and `modnpc` | |
| `stall_answers.py` / `stall_charamake.py` | Parts of `stalls.py`. Substitute responses for failed requests / recovering the character creation screen | [§5.12](jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls) |
| `_kinds.py` / `_layered.py` / `_savecopy.py` / `_rewind.py` | Internal. MODs do not use them | |

Modules that MODs call ([§5](../TECH.md#5-shared-parts)):

| File | Role | Section |
|---|---|---|
| `ui.py` | Reading and writing screens, choices, conversations, quests, gold, and facilities | [§5.1](ui.md#51-shared-module-for-screens-and-conversations-ui) |
| `frames.py` | Summarizing values, identifying the caller, reading and writing fields and arguments | [§5.2](frames.md) |
| `llm.py` | Rewriting LLM requests, and sending questions to the LLM | [§5.3](llm.md#53-the-shared-llm-module-llm) / [§3.3.42](llm.md#3342-rewriting-requests-llmon_request) |
| `state.py` | Identifying worlds, and per-world saved data | [§5.4](state.md) |
| `jobs.py` | Runs slow processing one job at a time in the background | [§5.5](jobs.md#55-a-background-worker-instantale_modloaderjobs) |
| `modnpc.py` / `modfacility.py` | NPCs / facilities owned by MODs | [§5.7](modnpc.md) / [§5.8](modfacility.md) |
| `npcs.py` | Creating NPCs, getting a character's state | [§5.15](game-data.md#515-getting-character-information-instantale_modloadernpcs), GAME.md [§2.23](../game/npc.md#223-creating-an-npc) |
| `items.py` | Reading and writing inventory, the events of an item being generated or shown, rarity tiers | [§5.7](modnpc.md) / [§3.3.40](items.md) |
| `ids.py` | Getting ids through the game's numbering counters | [§3.2.3](shared-code.md) |
| `saves.py` | Reading the save and `world_data.json` on disk | [§5.16](game-data.md#516-saves-and-world_datajson-instantale_modloadersaves) |
| `sounds.py` | Where tracks are stored, and identifying battle tracks | [§5.10](game-data.md#510-bgm-instantale_modloadersounds) |
| `imagegen.py` | Absorbs the differences between image-generation methods and hooks the functions that generate images | [§5.11](images.md#511-image-generation-imagegen) / [§3.3.24](images.md#3324-choosing-the-image-generation-method-imagegenmethods) |
| `i18n.py` | Translating a MOD's strings | [§5.17](i18n.md) |
| `prompts.py` | Rewriting the game's prompts independently of the language | [§5.18](prompts.md) |
| `panels.py` | Draws a MOD's window with the same structure as the game's screens | [§3.3.17](panels.md#3317-window-components-panels) |

The rest are integration APIs through which MODs share the same event or the same number; the list is in [§3.2.3](shared-code.md).

There are three subfolders.
`lang/` holds the translation tables for the loader's own strings, `data/` holds the prompt map (`prompt_map.json`, and the hand-fixed `prompt_map_fixes.json`. [§5.18](prompts.md)), and `assets/` holds the icons the loader shows on screen.

## 1.3 `discover()` decides discovery and application order

The loader, the GUI, and the static check all call the same function.
Do not implement the same rules anywhere else.
This function only reads files, and does not import any MOD code.

```python
found = instantale_modloader.discover()      # same result inside and outside the game process
```

| Key | Contents |
|---|---|
| `order` | Enabled MODs, in application order (`after` / `before` already resolved) |
| `listed` | The order for the list. Disabled MODs also stay at their declared positions |
| `installed` | Every installed MOD (in folder-name order), including disabled and hidden MODs |
| `disabled` | `"disabled"` in the order file. It determines the state of the GUI checkboxes |
| `manifests` | `{folder name: contents of mod.json}`, including disabled MODs |
| `debug` | MODs with `"debug": true`. Not included in `order` while debug mode is OFF ([§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode)) |
| `debug_mode` | Whether debug mode is ON |
| `superseded` | `{folder name: the game version or MOD that incorporated it}`. Left out of `order` under the same condition as `debug` ([§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode)) |
| `wip` | MODs under development (9xx) ([§2.6](workflow.md#26-mods-under-development-the-900-range)) |
| `local` | MODs read from `local/` ([§2.6.2](workflow.md#262-mods-not-planned-for-distribution-local)) |
| `dirs` | `{folder name: path of the parent folder}`. `runtime/mods` or `local/` |
| `mods_dir` | The path of `runtime/mods` |
| `problems` | A list of messages describing mismatches between the declarations and what is installed |
| `notes` | A list of notices that need no action (such as using an order file for a development machine only) |

`problems` and `notes` are separate because, if warnings were shown the whole time an unpublished MOD is used on a development machine, actual mismatches would be overlooked.
`check_mods.py --strict` counts `notes` as problems too.

### An application order for a development machine only (`load_order.local.json`)

Create it to use a MOD you have not published yet on your development machine.
If it exists, only this file is read instead of `load_order.json` (the contents of the two are not merged).
`instantale_modloader.order_path(mods_dir)` returns the path of the order file in use.

Do not write a MOD under development into `load_order.json`.
It would be distributed as is, and become an entry with no actual MOD in the installed copy.

| Place | How it keeps the MOD out of the distribution |
|---|---|
| `.gitignore` | Excludes `load_order.local.json` from git |
| `tools/gui.py` | Writes back to the file `order_path()` returns |
| `make_dist.bat` | Removes MOD folders not listed in `load_order.json` from the distribution |

## 1.4 Injection timing

When `tools/watcher.py` detects a new process, it waits for these conditions in order and then injects.

1. It calls `Py_IsInitialized` in a remote thread to confirm that the interpreter is initialized
2. It waits for a visible window to appear. This indicates that Kivy has started and `__main__` has finished executing

If it injected any earlier, the targets to hook would not exist yet.

Right after the window appears, the game is still loading DLLs, and `CreateToolhelp32Snapshot` can fail with `ERROR_BAD_LENGTH`.
In Python this raises `PermissionError: [WinError 24]`, but it is not a permission problem, and a retry after a short wait succeeds.
`injector._snapshot()` tries up to 20 times at 0.1-second intervals, only for this error (`test_injector_snapshot.py`).

## 1.5 Log rotation

Just before injection, `tools/logrotate.py` renames the `*.log` and `*.jsonl` files directly under `out/` to `name.log.1` / `name.jsonl.1`.
The number of generations kept is `KEEP_GENERATIONS` (default 1).

- `out/test/`, `out/recon/`, `status.json`, and `state/` are not affected
- To count across several injections, turn rotation OFF (`log_rotate` in `settings/loader.json`. The GUI can switch it)
- For a game that was already running when it started watching, `watcher.py` only injects and does not rename the logs, so that the record of a play already injected is not split. With `--once`, it renames them

The renaming is not done in `boot()` because `boot()` is also called when deferred targets are re-applied ([§3.4](lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)), which would split the record of one play.

## 4.1 Calls that hooks apply to, and calls they do not

| Form | Does the hook apply? |
|---|---|
| `mod.func = new` | Yes. Even compiled code looks up globals in the module's dictionary |
| `Cls.method = new` | Yes. Nuitka's classes are ordinary `type` |
| A name copied into another module by `from x import y` | Not by itself. `patch()` / `wrap()` look for globals that refer to the same object as the original function and rebind them to the new function (`alias_scan=True` is the default) |
| A call resolved locally inside one compiled function | No. Replace the whole calling function |

The search for names to rebind covers only the game's own modules and the top-level package of the target.
The game contains about 4,200 modules; scanning all of them takes time, and unrelated names that merely refer to the same object would be rebound too.
To scan every module, pass `alias_scan="all"`.

Code that scans modules uses `patch.loaded_modules()` ([§2.3](workflow.md#23-the-static-check-toolscheck_modspy)).

## 4.2 Do not use identity comparison in tests

Even if you save `before = Cls.method` in a global variable before hooking, `Cls.method is not before` does not hold after hooking.
Alias rebinding also reaches the globals of the test's `__main__` (when the test is run directly, `__main__` is the test itself, and it is in `GAME_TOPLEVEL`).
Check the number of wrapper layers and the result of the call instead.

## 4.3 Do not derive test classes from global names

When run directly, `sys.modules['__main__']` is the test itself, so `main.InstantaleApp = app_cls` rewrites the test's global variable.
If you write `type("InstantaleApp", (InstantaleApp,), {})`, from the second time on it derives from the previous derived class, and hooks from earlier tests pile up.
Keep the base classes in a dictionary such as `BASES`.

## 8. Limitations

| What it cannot do | Notes |
|---|---|
| Hook code that runs at import time | Injection happens after the game starts. It would take a `python310.dll` proxy DLL that hooks `Py_InitializeEx` (needs MSVC and administrator rights, and an Epic Games file repair undoes it) |
| Inject immediately while inference holds the GIL for a long time | It stops waiting after 30 seconds and returns "pending", but the stub runs to completion once it acquires the GIL. The GUI waits for `status.json` to be updated, and the CLI's exit code is 0 |
| Record native crashes | They are not Python exceptions, so they appear in neither `crash_log.txt` nor the logs of `001_`. Analyze `%LOCALAPPDATA%\CrashDumps\instantale.exe.*.dmp` with cdb or WinDbg |
| Identify the "back" slot on the second and later pages of choices | Unconfirmed. The "next" slot (its value is `'next'`) is confirmed, and `ui.pressed_entry` returns `None` for a slot whose value is not an integer (GAME.md [§2.2](../game/ui.md#22-choice-buttons)) |

A button added without `choices` ([§3.3.14](choices.md)) can remain in the save.
If the button's `spec` specifies an existing game class, no error occurs, but pressing it without the MOD does nothing.

<!-- ja-source: 0=da39a3ee5e 1=bae533e66d 2:1.1=de073f7905 3:1.2=e69c1ae4f6 4=69ae157e85 5=4ccd048936 6=29e58244f6 7:1.3=4921b26c40 8=763429c2c6 9:1.4=8b7e569932 10:1.5=4208eace2d 11:4.1=ef2c3b559f 12:4.2=9bd3a49816 13:4.3=bd5a76566a 14:8=77ba1f630e -->
