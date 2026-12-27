# 3.1 The minimal structure of a MOD

A MOD is one folder that contains `mod.json` and a Python file that defines `apply(ctx)`.
The steps for making your first MOD are in [§3.0](../TECH.md#30-making-your-first-mod).

## 3.1.1 Folder and entry point

```text
runtime/mods/
    load_order.json
    area_move_dungeon/
        mod.json                Metadata and the declaration of the entry point. The loader reads this first
        area_move_dungeon.py    The entry point. Defines apply(ctx)
        journey.py              A split-out module (from . import journey)
        data/quest_table.json   Bundled data (read from ctx.mod_dir)
```

```json
{"entry": "timings.py", "api": 1,
 "name":        {"en": "Timings KeyError fix", "ja": "timings 欠落の修正"},
 "description": {"en": "Swallows the KeyError ...", "ja": "..."},
 "version": "1", "author": "R01/Flossian"}
```

- The loader loads only folders that contain `mod.json` as MODs. Folders whose name starts with `_` or `.` are not loaded
- Only the folders directly under `runtime/mods/` are searched, not deeper levels. Even a small MOD is a folder
- The folder name and the entry file name are not restricted. Specify the entry file with `"entry"`

### Where files go

Keep all files a MOD uses inside that MOD's folder.
Keep the structure such that copying one folder makes the MOD work, and deleting the folder leaves none of the MOD's files behind.

| File | Location |
|---|---|
| Bundled data (read only) | The MOD's folder. Read it from `ctx.mod_dir` |
| Logs | `out/` (`ctx.out_path` / `ctx.logger`. [§3.11](files.md)) |
| Persistent data needed for later play sessions | `state/` (`ctx.state_path`. [§3.11](files.md)) |
| Settings changed from the GUI | `settings/mod_settings.json`. The loader reads and writes it ([§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig)) |

### Files the player edits by hand

Give the default file in the distribution and the local file the player edits different names.
An update overwrites the files included in the distribution, so with the same name the edited contents would be lost.

| File | Example name |
|---|---|
| The default file included in the distribution. Overwritten by updates | `npc.default.json` |
| The local file. If it exists, it is read instead of the default file | `npc.json` (the name with `.default` removed) |
| A per-language default file, and the corresponding local file | `npc.default.en.json` / `npc.en.json` |

The local file may also be placed in `state\<that MOD>\` (`111_`).

When you add a default file or change its contents, also fix the following.

- Add the hash of the contents in the next version you distribute to `SHIPPED_DEFAULTS` in `tools/gui_update.py`. The GUI update compares against these hashes, and if the default file itself was edited, renames it to the local name before overwriting, so that it is kept. If you forget, `test_update.py` fails
- Add the local name to `/XF` in `make_dist.bat` and to `.gitignore`. If you forget, `test_llm_prompt_replace.py` fails

### When renaming the folder of a distributed MOD

Add it to the loader's `RENAMED_MODS` (old name -> new name. `migrations.py`).
An update does not delete the old folder, so without this entry both the old and the new MOD are loaded.
`drop_renamed(mods_dir)` deletes the old folder and moves the ON/OFF in the order file to the new name.
This function is called when the GUI starts, when the GUI updates, and when the watcher starts.

## 3.1.1.1 Splitting a MOD that has grown

You may split the entry file into several modules once it passes a few hundred lines.
The entry point is loaded as a package, so `from . import world` works.
Decide the boundaries by what each module depends on (see `307_` for an example).

| File | Knowledge it holds | What it does not depend on |
|---|---|---|
| The entry point | This MOD's policy, settings, wording, and hook installation | |
| `journey.py` | How this MOD's own state is managed (stages, saving) | The game itself |
| `world.py` | Where each piece of data is in the game | This MOD's policy |

- Define the setting constants in the entry point. The loader writes values only into the entry module ([§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig))
- The split-out modules do not read settings directly; they take the values they need and the log function as arguments. Do not pass `ctx`
- When a test loads a MOD, register it in `sys.modules` as the loader does. Otherwise `from . import …` fails

## 3.1.2 The entry file

```python
# -*- coding: utf-8 -*-
"""What this MOD does, and the reason for its design."""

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

`apply()` is called many times in one process ([§3.4](lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)).
Write it so that the result is the same however many times it runs, and register processing that must run only once with `ctx.on_ready` ([§3.6](lifecycle.md#36-one-time-initialization-ctxon_ready)).

## 3.1.3 The `ctx` API

Specify the target of a hook (`target`) in the form `module:qualname`.
Examples are `llm_manager:quest_referee_event_resolve` and `llama_cpp_runtime_completion:LlamaCppClient.chat`.

Hooks:

| Member | Behavior |
|---|---|
| `@ctx.wrap(target)` | A decorator that replaces the target with a wrapper. The wrapper receives the original function as its first argument `orig` |
| `@ctx.patch(target)` | A decorator that replaces the target completely. The original can be called through `__original__` of the replacement function |
| `ctx.resolve(target)` | Returns `(owner, name, value)` (the defining object, the attribute name, and the current value). For investigation |
| `ctx.patches()` | Returns `{target: list of MODs that hooked it}`. It contains only the MODs applied before yours ([§3.7](lifecycle.md#37-which-mod-hooked-where-the-registry)) |

Logs and files ([§3.11](files.md)):

| Member | Behavior |
|---|---|
| `ctx.log(…)` / `ctx.log_exc(…)` | Write to `out/modloader.log`. The latter also writes the traceback of the exception being handled |
| `ctx.logger(name)` | Returns a log function dedicated to that MOD. `cap` and its other arguments are in [§3.11.2](files.md#3112-logs) |
| `ctx.jsonl(name)` | Returns a function that appends one record as one line of JSON ([§3.11.2](files.md#3112-logs)) |
| `ctx.warner(tag)` | Returns a function that writes a warning with the same key to `modloader.log` only once ([§3.11.2](files.md#3112-logs)) |
| `ctx.once(write, prefix="", limit=None, *, store=None)` | Returns a function `fn(key, text=None) -> bool` that writes a line with the same key to `write` only once ([§3.11.2](files.md#3112-logs)) |
| `ctx.out_path(name)` / `ctx.state_path(name)` | Return the absolute path of `out/<name>` / `state/<name>`. Create the parent folder if it does not exist |
| `ctx.read_json(path, default)` | Reads JSON. Returns `default` if the file does not exist. If the file exists but cannot be read, logs that and then returns `default` |
| `ctx.write_json(path, data)` | Writes JSON in a way that does not corrupt the existing file even if the process terminates abnormally during the write. Returns success or failure as a boolean |
| `ctx.write_text(path, text)` | Writes a string the same way as `write_json`. For files such as one record per line |

Places and environment:

| Member | Contents |
|---|---|
| `ctx.mod_dir` / `ctx.mod_name` | The path of the folder of the MOD being applied, and its folder name (in the form `307_area_move_dungeon`). Pass `mod_name` as the `owner` of a registration with an integration API |
| `ctx.out_dir` / `ctx.state_dir` | The paths of `out/` and `state/` |
| `ctx.game_dir` / `ctx.runtime_dir` | The path of the folder that contains the game's exe / the path of `runtime/` |
| `ctx.config` / `ctx.setting(name)` | A dict of the setting values applied to this MOD / one of them ([§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig)) |
| `ctx.api` / `ctx.version` | The loader's API number and version ([§3.9](api-contract.md)) |
| `ctx.describe()` | Returns a string summarizing the environment (Python, exe, module count, write destinations) |

`mod_dir`, `mod_name`, and `config` are valid only while `apply()` is running.
Outside `apply()`, `mod_dir` and `mod_name` return `None`, and `config` returns `{}`.
Assign values you use in a hook to local variables inside `apply()`.

Execution timing and threads:

| Member | Behavior |
|---|---|
| `ctx.on_ready(fn)` | Runs `fn` once per process, on the main thread ([§3.6](lifecycle.md#36-one-time-initialization-ctxon_ready)) |
| `ctx.superseded()` | Returns `True` if another `boot()` or a re-injection came after the `boot()` that created this `ctx`. End your own threads and repeating `Clock` callbacks when it becomes `True` ([§3.6.1](lifecycle.md#361-writing-watchers-and-threads)) |
| `ctx.generation` | The generation ID of the `boot()` that created this `ctx`. Include it in the key of `on_ready` ([§3.6.1](lifecycle.md#361-writing-watchers-and-threads)) |
| `ctx.run_on_main_thread(fn, timeout=5.0)` | Called from your own thread, runs `fn()` on the main thread and waits until it finishes. Returns `(whether it ran, return value of fn)` |
| `ctx.wait_booted(timeout=60)` | If a re-application is running, waits until it finishes. Returns `True` if none is running or it finished during the wait, `False` on timeout |
| `ctx.refresh_status()` | Rewrites `out/status.json`. Call it when you installed a hook after `apply()` returned ([§3.7.3](lifecycle.md#373-outstatusjson)) |

- Use `run_on_main_thread` to call functions the game calls on the main thread, such as those that build widgets. If the main loop is stopped, or `fn` has not started after 30 times `timeout`, it returns `(False, None)` without running `fn`
- Call `wait_booted` from a background thread of the game before enumerating other MODs' registrations. During a re-application, the registrations of MODs later in the application order temporarily do not exist. Called on the main thread, it returns without waiting, with `False` if a re-application is running

## 3.1.4 Arguments of `@ctx.patch` / `@ctx.wrap`

| Argument | Effect |
|---|---|
| `required=False` | When the target does not exist, writes a warning to the log and skips the hook instead of raising (the default is to raise). With `patch`, if the defining module or class exists and only the attribute is missing, it creates an attribute with that name |
| `safe=True` | Does not propagate an exception raised in the hook to the game, and falls back to the behavior of the original function (§3.1.5) |
| `alias_scan="all"` | Extends the rebinding of aliases (bindings copied by `from x import y`) to all modules ([§4.1](architecture.md#41-calls-that-hooks-apply-to-and-calls-they-do-not)) |
| `create=True` (`@ctx.patch` only) | Creates a function with the target name only when the name does not exist. Does nothing if the game defines it |

Use `create=True` to supply a function that some game versions or languages do not define (`151_`. GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)).

- The log shows `created <target>` when it was created, and `patch <target> not created: the game has it` when the game defines it
- It does no alias rebinding
- If the defining module has not been imported, or its import is still running, the patch is deferred regardless of `required` and applied once the target appears. If the module exists but the defining class does not, `required` applies

## 3.1.5 The fallback of `safe=True`

The fallback behavior depends on how far the original function ran.

| Situation | Result |
|---|---|
| The hook raised an exception before calling `orig` | Calls the original function and returns its return value |
| The hook raised an exception after `orig` returned a value | Returns the return value of `orig` |
| `orig` itself raised an exception | Propagates that exception unchanged. Even if the hook converted it into another exception, the exception from `orig` is raised |

The original is not called again in the last two cases because side effects such as adding text or saving would happen twice (VERIFICATION.md [§3.46](../../verification/3.46.md)).

- `safe=True` handles only exceptions raised in the hook. It does not handle the game's own exceptions
- What the loader keeps is the result of the last `orig` call. Do not call `orig` with other arguments after the real call ([§6.1](../TECH.md#61-how-mods-and-the-loader-are-built))
- Write a replacement that calls the original function with `wrap`, not `patch`. `patch(safe=True)` cannot detect whether `__original__` was called, and always calls the original function when the replacement raises an exception, so the original function can run twice

Lines in the log:

| Line | Meaning |
|---|---|
| `safe hook failed` | The hook raised an exception. It is logged as `ERROR`; fix the hook |
| `safe hook on <target>: the original raised …; passing it through` | It propagated an exception raised by the function one layer inside. A `WARN`, one line per exception |

The function one layer inside is not necessarily one of the game's own.
If the file name in the line belongs to a MOD, it is that MOD's bug.

## 3.1.6 Metadata (`mod.json`)

Only `entry` is required.

| Item | Contents | Section |
|---|---|---|
| `entry` | The name of the entry file | §3.1.1 |
| `api` | The loader API number the MOD assumes | [§3.9](api-contract.md) |
| `name` / `description` / `version` / `author` | For display. The first name in `author` shows where the MOD came from | [§3.2.2](load-order.md#322-number-ranges-of-the-bundled-mods) |
| `cost` | How much more the LLM is used just by enabling the MOD (number of requests and a rough token count). Shown in the warning color in the description area of the MOD list. What a setting adds goes in `cost` of that setting's declaration | [§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) |
| `kind` | The kind. `core` / `fix` / `probe` / `feature` | [§3.2.2](load-order.md#322-number-ranges-of-the-bundled-mods) |
| `after` / `before` / `conflicts` | Constraints on the application order, and MODs that cannot be used together | [§3.2.4](load-order.md#324-declaring-assumptions-about-the-order) |
| `debug` / `superseded` | Declares that the MOD is included in the distribution but normally not loaded | [§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode) |
| `settings` | Declares settings that can be changed from the GUI | [§3.8](settings.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) |
| `tool` | A settings screen bundled with the MOD | [§3.12](settings.md#312-a-settings-screen-bundled-with-a-mod-tool) |
| `state` / `state_lifetime` | The folders it uses inside `state/`, and the lifetimes of their data | [§3.11](files.md) |
| `shares` | Declares names shared with other MODs. Only `check_mods.py` reads it | [§3.2.3](shared-code.md) |
| `source_lang` | The language of the MOD's source text (such as `"en"`). Treated as Japanese if omitted | [§5.17](i18n.md) |

- Write `name` and `description` as `{"en": …, "ja": …}` or as a single string. If only one language is given, the same string is used for the other
- Keep `name` short, since it appears in the list (as a guide, 12 full-width or 30 half-width characters). Write what the MOD does in `description`, and how to play in `DOC.md` ([§2.7](mod-docs.md))
- Logs show the folder name, not `name`

Metadata is written in JSON rather than in Python variables so that the GUI can build the list without running any MOD code.
Disabled MODs and MODs that fail to load are also listed with their names.

<!-- ja-source: 0=da39a3ee5e 1:3.1=d45d5e4d7f 2:3.1.1=45813e3030 3=41350fea4e 4=6805ab4741 5=0a11ee35fd 6:3.1.1.1=2c6dc4afbb 7:3.1.2=f70d712b10 8:3.1.3=2747855897 9:3.1.4=2f800e430b 10:3.1.5=3050daa5a9 11:3.1.6=aee7a1517f -->
