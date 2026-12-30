# The development workflow

The steps for writing your first MOD are in [§3.0](../TECH.md#30-making-your-first-mod), and how to write a MOD's document is in [§2.7](mod-docs.md).

## 2.1 Steps

```powershell
# 1. Static checks
python -m compileall -q runtime tools
# Detects unused imports and variables, and undefined names. Keep it at 0. tools/drive is excluded because it is exec'd inside the game process
python -m pyflakes runtime tools | Where-Object { $_ -notmatch '^tools[\\/]drive[\\/]' }
python tools/check_mods.py                  # Decorators against arguments, declarations against what is installed (§2.3)
python tools/build_mods.py --check          # Whether MODS.md matches DOC.md (§2.7)
python tools/list_mods.py --check           # Whether MODLIST.md matches mod.json
python tools/build_docs.py --check          # The tables of contents and links of TECH and GAME, and the targets of § references
python tools/build_verification.py --check  # The index of the verification records, and the targets of § references

# 2. Offline tests (no game needed). Run them all. While you are making a fix, the one file for the MOD you changed is enough
Get-ChildItem tools/tests/test_*.py | Sort-Object Name | ForEach-Object {
  python $_.FullName > $null 2>&1
  if ($LASTEXITCODE -ne 0) { Write-Host "  FAIL  $($_.BaseName)" }
  else                     { Write-Host "  ok    $($_.BaseName)" }
}

# 3. Whether the whole loader loads (most hooks are deferred because their targets do not exist, but import and apply() failures are detected)
python -c "import sys; sys.path.insert(0,'runtime'); import instantale_modloader as l; print(l.boot('out/test/bootcheck'))"

# 4. Inject (with the game running)
python tools/injector.py
python tools/injector.py --dry-run   # Address resolution only. Writes nothing
python tools/injector.py --unload    # Removes the applied patches (§3.10)

# 5. Check the result (a successful injection does not mean that each MOD was applied)
type out\status.json
```

If a check of generated files (`--check`) fails, run the tool without `--check` to regenerate them.

## 2.2 The edit loop

Edit the MOD and run `python tools/injector.py`.
The game does not need to be restarted.
Every injection imports the loader again and `boot()` reloads the MODs, so your edits take effect, and wrappers are not duplicated ([§3.5](lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management)).
What was injected is lost when the game process ends, so inject again every time you start the game.

One-time initialization registered with `on_ready` ([§3.6](lifecycle.md#36-one-time-initialization-ctxon_ready)) does not run again when you re-inject.
Only while you are fixing that initialization code, use one of the following.
Do not write them in a MOD you distribute.

- `ctx.on_ready(fn, force=True)`
- `reset_once("300_")` (clears the "already run" records whose key starts with that prefix)

To operate the screens of a running game, wait, prepare a play state, and back up and restore, use the tools in `tools/drive/` (how to use them is in `tools/drive/README.md`).

## 2.3 The static check (`tools/check_mods.py`)

Always run it before injecting, and make sure there is no `MISMATCH`.
`compileall` checks only syntax, but the cause of a game crash is more often code whose syntax is correct.

| Output | Meaning |
|---|---|
| `MISMATCH` | A problem that must be fixed. Exit code 1 |
| `note` | A missing optional item, or a notice that asks you to migrate. Exit code 0 |

With `--strict`, `note` also counts as a failure.
Keep the bundled MODs free of problems even with `--strict`.

What is reported as `MISMATCH`:

| What is checked | Details |
|---|---|
| Decorators and arguments | The first argument of a function with `@ctx.wrap` is `orig`; if the target is a method, the second is `self` |
| Syntax that Python 3.10 does not support | §2.4 |
| `mod.json` | The file of `"entry"` does not exist, an `"api"` outside the supported range, defaults in `"settings"` that differ from the constants in the code |
| Application order | Mismatches between the order file and the installed MODs, and cycles in `"after"` / `"before"` |
| Duplicate names | Button marks, attributes, or `state/` folder names are duplicated between MODs ([§3.2.3](shared-code.md)) |
| Code that reads an unreliable game flag (`UNTRUSTED_FLAGS`) | Only `in_shopping` for now. It stays `True` after the protagonist leaves the shop, so a feature that tests it stops working after a shop visit. A line that only sets the flag to `False` and restores it is excluded from the check with `# untrusted-flag-ok` |
| Code that iterates over `sys.modules` directly | It raises `RuntimeError` when another thread runs an import during the iteration (VERIFICATION.md [§3.160](../../verification/3.160.md)). Use `patch.loaded_modules(match)`. It returns a list of `(name, module)` for the modules for which `match(name)` is truthy |
| Translation tables (`lang/*.json`) against the source | Missing keys, unneeded keys, empty translations, differing placeholders ([§5.17](i18n.md)). MODs without a table are not checked |
| Authors of contributed MODs | Not listed in `NOTICE` ([§3.2.2](load-order.md#322-number-ranges-of-the-bundled-mods)) |

What is reported as `note`:

| What is checked | Use instead |
|---|---|
| Code in a MOD that directly hooks the rebuilding of choices or button presses, or that gets those original functions with `unwrap`. Code that uses the old arguments `presses` / `trim` of `choices.provide` | `choices` ([§3.3.14](choices.md)) |
| Code in a MOD that directly hooks a function that the loader hooks in one place (`GATE_TARGETS`) | The integration API for that event (listed in [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)) |

Probe MODs (`"debug": true`) exist to observe the game's state, so they are excluded from the flag and hook checks.

## 2.4 Constraints of the environment

| Constraint | Reason |
|---|---|
| Write `runtime/` so that it runs on Python 3.10 | The game embeds Python 3.10. `check_mods.py` checks the syntax, and vermin on CI checks standard library functions and attributes |
| Write `.bat` files in ASCII only | They are interpreted with the console's code page, so a file that contains Japanese does not run correctly in some environments |
| Do not write the number when a tool refers to a MOD | Look it up by the name without the number, as in `find_mod("_balance_area_bgm")`, and get the path of the entry file from `"entry"` in `mod.json`. The reference still works after renumbering |

## 2.5 CI (`.github/workflows/ci.yml`)

On a push to `main` and on pull requests, it runs the same checks as §2.1.
The project is Windows-only because injection uses the Win32 API, so it runs on a Windows runner.

| Job | Python | What it checks |
|---|---|---|
| `game-python` | 3.10 | Whether `runtime/` compiles on an actual Python 3.10. Whether it avoids the standard library of 3.11 or later (checked with vermin) |
| `checks` | 3.13 | `compileall`, `pyflakes`, `check_mods.py --strict`, comparison of generated files (`--check` of `build_mods.py` / `list_mods.py` / `build_docs.py` / `build_verification.py`), and all of `tools/tests/test_*.py` |
| `packaging` | 3.13 | Whether `make_dist.bat` succeeds. The contents of the three zips (`LICENSE` and `NOTICE` are included, and files for a development machine only are not). Whether, in the unpacked full zip, every shipped tool can be imported and `check_mods.py --strict` succeeds |

- A single failure fails the whole CI run. There is no list of known failures to exclude
- Only MODs under development (9xx) and `test_wip_*.py` are excluded from the checks (§2.6). Once renumbered to a regular number, they return to the checks automatically
- One `pyflakes` warning is a failure. `# noqa` has no effect, so define a re-exported name with an assignment of the form `name = module.name`
- The steps in §2.1 do not use `--strict`, because on a development machine the notice that `load_order.local.json` is in use appears in `note`
- Only the tools listed in `make_dist.bat` are shipped. If a shipped tool imports a new module, add that module to the list too

`make_dist.bat` checks whether the English versions reflect the changes to the originals, together with `build_docs.py --check`, and aborts if there is a problem ([§2.7](mod-docs.md)).
The `packaging` job also runs `make_dist.bat`, so CI fails too when an English version is behind.

## 2.6 MODs under development (the 900 range)

A MOD that will be distributed but cannot be yet (unfinished, not verified in the actual game, or with an undecided specification) gets a number from `900` to `999`.
When you decide to distribute it, change it to a regular number according to the number ranges ([§3.2.2](load-order.md#322-number-ranges-of-the-bundled-mods)).
A MOD never planned for distribution goes in `local/` (§2.6.2).

| Place | Included? |
|---|---|
| git | ○ |
| `load_order.local.json` | ○ If listed here, it is loaded on the development machine. Debug mode must also be ON ([§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode)) |
| `load_order.json`, the distribution, CI, `docs/` | × |

- A MOD whose name is not in the order file is left out of the application order without a warning (decided by `instantale_modloader.is_wip(folder name)`)
- Write the reason for not distributing it at the top of that MOD's `DOC.md`
- Write how to play in the same `DOC.md`. Once it is added to `load_order.json` and `BANDS` under a regular number, its contents are included in `MODS.md` as they are ([§2.7](mod-docs.md))
- Verification records that cannot go into `docs/` are also written in `DOC.md`, and moved to `docs/` when you distribute it. Write the destinations in a table at the top

The decision uses the number rather than a flag in `mod.json` so that a flag left out or left in by mistake never puts the MOD in the distribution.

### 2.6.1 MODs whose development has ended (`discontinued/`)

A MOD whose development has ended is not deleted; move it, together with its tests, to `discontinued/<original folder name>/`.
Do not change the number.
This is because `DOC.md`, past logs, and the git history refer to each other by that name.

It is outside `runtime/`, so the loader, the distribution, and CI do not include it.
It stays under git.
Syntax errors are not detected either, so it is not guaranteed to work until it is moved back to `runtime/mods`.

At the top of `DOC.md`, write these four points.

1. Why it ended
2. How far it worked
3. The remaining problems
4. What to do first if development resumes

### 2.6.2 MODs not planned for distribution (`local/`)

Put them in `local/<folder name>/` directly under the distribution folder.
Do not change the number (for the same reason as §2.6.1).

| Component | Does it include `local/`? |
|---|---|
| `discover()` | ○ Only when the folder exists |
| The distribution, CI, `check_mods.py` | × |
| git | × (`/local/` in `.gitignore`) |

- The only condition for loading is that the name is in `load_order.local.json`. Even with a 9xx number, debug mode is not required
- If a MOD with the same name exists in `runtime/mods`, the one in `runtime/mods` is loaded
- The GUI list shows it as "Local" (`ローカル`), and ON/OFF, settings, and a bundled settings screen all work
- It is not under git, so to keep a record, copy it to `discontinued/` before moving it

<!-- ja-source: 0=da39a3ee5e 1=be757a11d5 2:2.1=f6f816a153 3:2.2=1eec70bb46 4:2.3=180c8fc67d 5:2.4=f667a32ebb 6:2.5=9da6cd898c 7:2.6=b231284ef8 8:2.6.1=308cbc5d03 9:2.6.2=5f56a86933 -->
