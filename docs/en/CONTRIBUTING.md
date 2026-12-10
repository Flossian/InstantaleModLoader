# CONTRIBUTING: Contributing a MOD

Read this if you want a MOD you made to be bundled.
How to write a MOD is in [TECH.md](TECH.md); this document covers the license, what to prepare before sending, and the steps of taking it in.

Besides having it bundled, you can also distribute a MOD yourself.

| | Bundled | Distributed yourself |
|---|---|---|
| Who distributes it | This project | You |
| Maintenance | We take it on (see below) | You |
| Number | We renumber it | You decide |
| How it is installed | It goes into the next release | The recipient installs it with `MOD を追加…` (Add MOD…) in the GUI |

This document covers the bundled case.
If you distribute it yourself, the only thing we ask is "[Avoid name collisions](#avoid-name-collisions)".

---

## License

Contributions are accepted under MIT.
It is the same license this project is distributed under, with no separate agreement.

- The copyright stays with you, and no transfer is asked for.
  Your name appears in `"author"` of `mod.json` and in [NOTICE](../../NOTICE)
- Once bundled, it is distributed under MIT.
  Everyone, including you, can redistribute, modify, and use it commercially under the terms of MIT
- Maintenance after it is taken in (following updates of the game, resolving conflicts with other MODs, following changes to the loader API) is done by us.
  You have no obligation to continue

If you want to distribute it under another license, it cannot be bundled, but you can distribute it yourself.
MIT allows such a MOD to use the loader's features (`instantale_modloader.*`).

If it contains someone else's code, say so when you send it.
Anything whose origin cannot be confirmed is held back from bundling, because it cannot be taken back once distributed.

---

## What to prepare before sending

One MOD is one folder.
The minimum contents are two files: `mod.json` (metadata) and the entry `.py`.

```text
my_mod/
    mod.json
    my_mod.py       # has apply(ctx)
    DOC.md          # description from the player's side. We write it if there is none
```

A template is in `runtime/mods/_template/`, which you can copy.

| What to prepare | Where to look |
|---|---|
| `entry` / `api` / `kind` / `name` / `description` / `author` in `mod.json` | [TECH.md §3.1](TECH.md#31-the-minimal-form) |
| The entry point is `def apply(ctx):` | [TECH.md §3.1](TECH.md#31-the-minimal-form) |
| Written in Python 3.10 syntax | The game embeds CPython 3.10. Syntax from 3.11 and later becomes an error at the moment of injection |
| Writes only to `out\` (logs) and `state\` (persistent data) | [TECH.md §3.11](TECH.md#311-where-to-write-out-and-state) |
| If it has settings, the `"settings"` declaration and the default values of the constants in the code match | [TECH.md §3.8](TECH.md#38-settings-that-can-be-changed-from-the-gui-ctxconfig) |
| `python tools/check_mods.py` passes | [TECH.md §2.3](TECH.md#23-always-pass-the-static-check-toolscheck_modspy) |
| The title is one sentence of "what happens when you install it". DOC.md holds only what the player needs | "Title and body" in [TECH.md §2.7](TECH.md#27-mod-documents-docmd) |
| No history of testing or data from your play (world names, names of generated characters, save contents, paths on your own PC) is left in the source, DOC.md, or `mod.json` | [TECH.md §6.1](TECH.md#61-how-mods-and-the-loader-are-built) |

You do not need to give it a number.
We assign one when taking it in (see below).
The folder name can be anything that tells what it is.

`apply()` is called many times in one process, which easily causes bugs.
Read [TECH.md §3.4 to §3.6](TECH.md#34-targeting-things-that-have-not-appeared-yet-deferral-and-reapplication) before sending.

What we most often fix when taking a MOD in are the following four.
The reasons are in [TECH.md §6](TECH.md#6-notes-list-of-rules).

- It rebuilds processing that the game itself has (computing values, drawing, generation)
- The wrapper converts the arguments it received into positional arguments before passing them to `orig`
- It reads `ctx` values such as `ctx.mod_dir` inside a hook
- It does not use shared components added after it was written ([TECH.md §5](TECH.md#5-shared-components)) or the loader's windows between MODs. This cannot be seen if your loader is old, so please tell us which version you based it on when you send it

### Avoid name collisions

When MODs share a name, one of them stops working without any exception.
Make the following four strings different for each MOD.

| What | Rule |
|---|---|
| The mark of your own buttons (the mark key) | Start it with `mod_` (`ui.MARK_PREFIX`). If it overlaps one used by a bundled MOD, `tools/check_mods.py` reports an error ([TECH.md §5.1.1](TECH.md#511-assembly)) |
| Data kept in the process (attributes of `sys`) | Put `instantale` and your MOD's name in the name (bundled MODs mostly use the form `_instantale_<your name>_store`). Not checked |
| The folder name in `state\` | Use your MOD's name. Do not create a folder when reading another MOD's data ([TECH.md §3.11](TECH.md#311-where-to-write-out-and-state)) |
| The log name and the LLM `manager_name` | Use your MOD's name |

Reading another MOD's data and looking at marks it placed are the proper ways to cooperate in this loader (MODs do not import each other).
Declaring a name you share on purpose in `mod.json` tells it apart from a collision:

```json
"shares": ["npc_profiles"]
```

If two MODs use the same name without the declaration, `tools/check_mods.py` reports an error.
The rule is in [TECH.md §3.2.3](TECH.md#323-mods-do-not-import-each-other-the-loaders-shared-modules-are-shared).

---

## How to send

We accept it through a GitHub Issue or Pull Request.

- <https://github.com/Flossian/InstantaleModLoader/issues>

A DM on the official Discord or similar is also fine.

A zip of the folder is also fine.
Something that shows it working (logs, screenshots) makes checking faster.

It helps if you also write the following.

- What the MOD does. One or two lines is enough
- Which version of the game you ran it on, and which version of the loader you based it on
- Whether you tested it with a local LLM or the cloud (say so if both)
- What remains unconfirmed

A MOD that does not work, or a prototype partway done, is also fine (`404_party_talk` was received as a prototype and made official).

---

## What we do when taking it in

We do the following to the MOD you send.

1. Assign a number.
   It goes into the `4xx` number range, which stands for contributions (a contributed probe MOD goes into `2xx`, matching its kind).
   The meaning of the number ranges is in [TECH.md §3.2.2](TECH.md#322-number-ranges-of-the-bundled-mods)
2. Fit it to the bundled environment.
   The order of application relative to other MODs (`after` / `before` in `mod.json`), adjusting overlapping features, and rewriting it to use the loader's shared components ([TECH.md §5](TECH.md#5-shared-components)).
   Add its name to `runtime\mods\load_order.json` (without it, it does not appear in `docs/MODLIST.md`, and `tools/build_mods.py --check` reports an error)
3. Write one offline test.
   `tools/tests/test_*.py`. It runs without the game, and CI runs all of them
4. Prepare `DOC.md`.
   We write it if there is none. `docs/MODS.md` is a collection of each MOD's `DOC.md`.
   We also prepare the English versions (`DOC.en.md`, and `lang/en.json`, the translation table for the screens and the text sent to the LLM)
5. Credit the author.
   Your name goes in `"author"` of `mod.json`, and you are listed as a copyright holder in [NOTICE](../../NOTICE).
   It also appears in "MODs received from other authors" in `docs/MODLIST.md`.
   `tools/check_mods.py` only checks that the contributor's name is in NOTICE, and does not look at the line for each MOD (from the same person's second MOD on, CI passes even if it is left out)

A feature proposal (PR) to an existing MOD is the same: your name is added to the end of `"author"` (the first entry is the original author, so it does not move).
In this case it appears in "MODs with accepted proposals" in `docs/MODLIST.md` (`130_currency_unit` / `314_area_move_custom` are examples).

What was changed in step 2 is recorded in that MOD's section of `docs/VERIFICATION.md` (DOC.md and `docs/MODS.md` hold only what the player needs, so it does not go there).
The section for `409_fix_crafted_item_type` (VERIFICATION.md §3.104) is an example.

---

## To learn more

| What you want to know | Where to go |
|---|---|
| Making your first MOD (from getting the target name to injection) | [TECH.md §3.0](TECH.md#30-making-your-first-mod) |
| Which part of the loader API is guaranteed to stay compatible | [TECH.md §3.9](TECH.md#39-the-loader-api-contract-api) |
| The game's own structure (function names, save format, LLM routes) | [GAME.md](GAME.md) |
| Finding implementation examples in existing MODs | [TECH.md §7](TECH.md#7-catalog-of-implementation-examples) |
| The list of notes | [TECH.md §6](TECH.md#6-notes-list-of-rules) |
| What the bundled MODs do | [MODS.md](MODS.md) / [MODLIST.md](MODLIST.md) |

<!-- ja-source: 0=da39a3ee5e 1=548cb0a188 2=73c7708575 3=17f95f0688 4=f978bfd28c 5=a3b8305ec7 6=16fb7a4be0 7=35895e418c -->
