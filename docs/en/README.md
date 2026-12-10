# InstantaleModLoader

日本語: [README.md](../README.md)

A way to apply MODs to Instantale (Epic Games Store version) without changing any game files.
It includes the loader itself and the set of MODs that run on it.

| | |
| --- | --- |
| Game folder | Read only. Game updates and repairs do not affect it, and deleting this folder puts everything back |
| Saves | No MOD-specific fields are added. Only values the game already has are changed (§2.3) |
| Requirements | Instantale (Epic Games Store version) and 64-bit Python. No administrator rights needed |
| How it works | It injects into the running game. You inject again each time you start the game (§2.1) |

This document covers the loader and its window.
The other documents are listed below.
The English versions are kept in `en/` under the same names as the Japanese originals. They follow the originals and are updated at each release, so they can lag behind the Japanese during development.

- [MODLIST.md](MODLIST.md): one-line summary of each bundled MOD
- [MODS.md](MODS.md): each MOD's description, settings, and troubleshooting
- [TECH.md](TECH.md): how the loader works and how to write a MOD
- [GAME.md](GAME.md): the game's own internals (for MOD authors)
- [VERIFICATION.md](../VERIFICATION.md) / [VERIFICATION_LOG.md](../VERIFICATION_LOG.md): what has been tested, and the index of test records (one file per section in [verification/](../verification/)). Japanese only
- [CONTRIBUTING.md](CONTRIBUTING.md): if you want a MOD you made to be bundled

---

## 1. Installation

### 1.1 Requirements

- Instantale (Epic Games Store version)
- 64-bit Python (3.10 or later; tested on 3.13 and 3.14)

Python is searched for in this order: the default location of python.org's 3.13 (`C:\Users\<user name>\AppData\Local\Programs\Python\Python313\`), the `py` launcher, then `PATH`.
If none is found, it says so and stops.
It also stops if it finds a 32-bit Python, because the game is 64-bit and cannot be injected from it.

### 1.2 Where to put it

You can put it anywhere. It does not need to be inside the game folder.

Each GitHub Release has three zip files.
For a first install, download full.

| zip | Contents |
| --- | --- |
| `InstantaleModLoader-<version>-full.zip` | Everything |
| `InstantaleModLoader-<version>-lite.zip` | full without the large assets (the images and dictionary of `128_item_image_variety`). For updating |
| `InstantaleModLoader-<version>-assets-<hash>.zip` | The large assets only |

The update button in the window downloads whichever one is needed (§3.6).
To update by hand, copy the contents of the `InstantaleModLoader-<version>` folder in lite over your install folder.
If the hash in the assets zip name differs from `digest` in your `runtime\assets.json` (or that file is missing), copy assets over in the same way.

### 1.3 First start

1. Double-click `InstantaleModLoader.bat`. The MOD list window opens
2. Press `Inject MODs and Start Game`
3. The first time only, you are asked where `instantale.exe` is. Choose the exe inside the folder where Epic installed the game
4. The game starts, and the MODs are injected once it is ready

The exe location is saved in `settings\gui.json`, so you are not asked again.
To change it, use `Set Game Location…` in the `File` menu.

### 1.4 Checking that it works

After injection, the `Last run` column of the list shows the result for each MOD.
Rows that were not applied turn red, and a warning appears at the bottom.

In the game, a line reading `modloader vX.Y.Z` appears at the top right of the title screen.
If it is not there, nothing was injected.
A book icon also appears at the top right of the story text panel (press it to read back earlier text).

In the log, look at the end of `out\modloader.log`.

```text
boot complete: N/N mod(s) applied
```

If both numbers are the same, everything was applied.
If not, look for red rows in the `Last run` column (§6.2).

If you inject right after the game starts, hooks into parts of the game that are not loaded yet are applied when those parts load (staged application).
While the bottom of the list says "Injection is in progress. It will settle in a few dozen seconds", it is waiting for those parts to load.
It takes a few dozen seconds until everything is applied.

### 1.5 Language

The MOD list window and the MOD settings screens use the game's display language.
Choose Japanese or English in the `言語 / Language` menu to use that language whatever the game is set to (the window reopens when you choose).
In the game, the text added by MODs (buttons, screens, and the instructions sent to the LLM) also follows the game's display language.

| Game's display language | MOD text |
| --- | --- |
| Japanese | Japanese |
| English | English |
| Others | Buttons and screens in English. Instructions sent to the LLM are not in English: they stay in Japanese mixed in, or are not added |

The menu sets only the language of the window and the settings screens. MOD text in the game follows the game's display language.
Text that MODs generated earlier (names, descriptions, and records) stays in the language it was written in.

---

## 2. How it behaves

### 2.1 Inject again every time you start the game

MODs run inside the game process, so they are gone when you close the game.
When you restart the game, inject again.
If you switch the LLM or image generation method in the game's settings, the game restarts on its own.
The MODs are removed then too.

Starting the game with the button in `InstantaleModLoader.bat` injects the MODs.
However, the button injects only once, and does not inject again after the game restarts on its own.
If you often start the game from the Epic launcher, or switch the LLM or similar settings while playing, keep `tools\watch.bat` running.
It watches for the game to start and injects automatically.
It also injects into a game that is already running when it starts watching, but in that case it does not rotate the logs in `out\` (so the logs of a session that is already injected are not split partway).

```powershell
.\tools\watch.bat          # watch for the game to start and inject automatically. Ctrl-C to stop
.\tools\watch.bat --once   # inject once into the game that is already running, then exit
```

### 2.2 Security software may react

The loader injects code into the running game process.
It allocates memory with `VirtualAllocEx` and runs it with `CreateRemoteThread`.
This is the same technique malware uses to get into other programs, so Windows Defender and other security software may warn about it or block it.
It is a false positive, but because the behavior is the same, some products keep flagging it.

| | |
| --- | --- |
| What it does | Injects Python code into the game process and replaces functions inside it |
| What it does not do | Write to the game folder, stay resident, interfere with other programs, or ask for administrator rights |
| Network | When the window opens, it checks GitHub for a newer version (§3.6). In the game, when a MOD calls the LLM, it sends to the LLM set in the game, by the same route the game uses. Nothing else |
| Network it blocks | The game's own sending of crash reports to the game developer's server, so that reports containing MOD stack frames are not sent |
| To judge for yourself | All the source code is readable. The injection steps are in [TECH.md](TECH.md) §1 |

### 2.3 Effects on saves and game files

- The game folder is only read, never written to
- Only values the game already has are written to saves (the party roster, quests, area BGM, and so on).
  No MOD-specific fields are added
- A choice button added by a MOD is replaced, the moment you press it, with a harmless action the game already has.
  Starting the game next time without MODs does not break anything.
  The button may stay in the save, but pressing it does nothing
- Only NPC names are sometimes rewritten.
  When a generated name reads the same as someone already in the world (for example `ビクトル` / `ヴィクトル`, two Japanese spellings of Victor), it is renamed.
  Renames are recorded in `out\npc_name.log`
- Only the tool that fixes the BGM imbalance of existing saves in one go (`tools\rebalance_saved_bgm.py`) rewrites saves.
  It does a dry run by default, and makes a backup automatically when it runs for real

### 2.4 What it cannot do

- MODs are injected after the game starts, so they cannot change anything that runs only once at startup
- If you inject while the LLM is generating, it may take a while to finish.
  If it has not finished after 30 seconds, a "Waiting to Finish" message appears, but it completes if you wait
- `Remove MODs` does not fully undo everything.
  Anything that ran once at startup and any values MODs wrote to your save are not undone.
  To check the game without MODs, restart it without injecting

---

## 3. The MOD list window

### 3.1 The list

MODs are applied from the top down.

| Column | Meaning |
| --- | --- |
| Leftmost check box | On/off. A MOD that is off is not loaded (its folder is not deleted) |
| # | Order of application. Drag a row, or right-click and use `Up / Down`, to reorder |
| Settings | Press `○` to open that MOD's settings. `●` if changed |
| Last run | Whether that MOD was applied in the last injection. Red if not |

Select a row to see its description on the right.
Check `Japanese` (`English` in the Japanese window) to show the Japanese name and description as well.

If the list is long, narrow it with `Search` and `Show` at the top.
`Show` offers `All / Enabled / Disabled / Failed / Has settings`.
`Clear` resets it.

### 3.2 Buttons and menus

| | Where | What it does |
| --- | --- | --- |
| Inject MODs and Start Game | Bottom, `Run` (F9) | Starts the game and injects. If the game is already running, it only injects |
| Remove MODs | Bottom, `Run` | Removes the MODs while you are playing. The game keeps running (§2.4) |
| Save | Bottom, `File` (Ctrl+S) | Writes the order and on/off state to `runtime\mods\load_order.json`. Takes effect from the next injection |
| Add MOD… | `File` (Ctrl+O) | Choose a zip or a folder. It is copied to `runtime\mods\` and added to the end of the list |
| Reload | `File` (F5) | Reloads the list after you changed the folder directly |
| Set Game Location… | `File` | Choose `instantale.exe` again |
| On / Off, Settings… | `MOD`, right-click (Space / Enter) | Switches or opens the settings of the selected row |
| Open MOD Folder | `MOD`, right-click | For editing settings that are not shown in the window |
| Open Records | Right-click | Opens that MOD's saved data in `state/`. Deleting it loses that content (§5). For a MOD with more than one, you choose which to open. Not available for a MOD that has no saved data yet |
| Open Log Folder | `Run` | Opens `out/`. Safe to delete |
| Open MOD Records Folder | `Run` | Opens `state/`. Deleting it loses that content (§5) |
| Debug Mode | `Run` | Shows the MODs meant for developers in the list (§3.4) |
| Start Fresh Logs on Each Injection | `Run` | On by default (§3.5) |
| Update (vX.Y.Z) | Top right | Appears only when a newer version is on GitHub (§3.6) |
| What's New in This Version… | `Help` | Shows the release notes of the current version. Once fetched, they are read from the cache (§3.6) |
| Open GitHub | `Help` | Opens the project page in your browser |
| Match the Game, `日本語`, English | `言語 / Language` | Chooses the language of the window and the settings screens, and reopens the window. `Match the Game` by default (§1.5) |

The window size and position are saved when you close it.

If you close the window, press `Reload`, or use `Add MOD…` without saving changes to the order or on/off state, you are asked whether to save first.
When the list reloads automatically after an injection, unsaved changes are kept too (the status bar says they are not saved).

### 3.3 Changing settings

Press the `Settings` column.
The values you change are saved in `settings\mod_settings.json` and are kept when you replace a MOD with a newer version.
They take effect from the next injection (restart the game and inject again).
Which MOD has which settings is described per MOD in [MODS.md](MODS.md).
The settings screen itself explains each setting in English.

For MODs with many settings, only the list of settings scrolls, and `Save` and `Cancel` stay fixed at the bottom.

Settings that are not shown in the window are collected at the top of the MOD's code.
The `mod.json` in that folder says which file is the entry point.
Values you change in the code are lost when you replace the MOD with a newer version.

### 3.4 Debug mode

Off by default.
While it is off, two kinds of MODs are neither shown in the list nor loaded.

| | |
| --- | --- |
| Measurement MODs (`2xx`) | For investigating the cause of a bug. Not needed just to play. They slow the game down by the amount they measure |
| Fixes the game has taken in | Turned off because a game update included the same fix. Shown in the list as `[merged into the game in main_024]` |

Turn it on when you are asked to collect logs for a bug report, or when you play a game version from before the fix was taken in.
The switch is saved in `settings\loader.json` and takes effect from the next injection.

### 3.5 Log rotation

`out\*.log` and `out\*.jsonl` start fresh on each injection.
The previous content is kept for one generation with `.1` added, as in `modloader.log.1`, and anything older is deleted.
This is on by default, to keep logs from growing to several MB.

To follow logs across several play sessions, uncheck it in the `Run` menu.
When you compare behavior before and after an update, uncheck it before you start.
If the logs are rotated, the logs you wanted to compare against are lost.

To turn it off for one run only, use the command line.

```bat
.\tools\watch.bat --no-log-rotate
```

Files other than logs, such as `out\status.json`, and the contents of `out\test\` and `out\recon\` are not rotated.
Settings such as how many generations to keep are in [TECH.md](TECH.md) §1.5.

### 3.6 Updating (since v1.11.0)

If `Update (vX.Y.Z)` appears at the top right, a newer version is on GitHub.
Press it to download the new version, overwrite this folder, and reopen the window.

It downloads either full or lite (§1.2).
The large assets (the images and dictionary of `128_item_image_variety`) change only in versions that add images.
If the hash of your assets (`runtime\assets.json`) matches the new version's hash, it downloads lite, which leaves out the assets (a few MB).
If they differ, or you have no hash, it downloads full.
It does not check your image and dictionary files, so if you deleted images for categories you do not need, it stays lite (the deleted images do not come back).
To get deleted images back, delete `runtime\assets.json` before updating, and the update will be full.
Which one it downloads, and the size, appear in the confirmation after you press the button.

After the window reopens, the new version's release notes (the same text as the GitHub Release) appear in a separate window.
If you skipped several versions, the versions in between are shown too, newest first.
They also appear the next time you open the window if you overwrote the files from a zip by hand.
If they could not be fetched because you were offline, they are fetched again the next time you open the window.
To read them again later, use `What's New in This Version…` in the `Help` menu.
Fetched text is cached in `out\release_notes.json`, so reading it again needs no network (if you delete the file, it is fetched again the next time).
The release notes appear in the screen language. If the Release has no version in that language, they appear in English, and if there is no English either, in Japanese.
If the cache has no version in the screen language, opening them with `What's New in This Version…` fetches them again (for versions where a language was added later).

Nothing is lost in an update.
`settings\`, `state\`, `local\`, and MODs you added yourself are not in the release files, so they are not overwritten.
Folders of MODs that the new version no longer has are not deleted either (they cannot be told apart from MODs you are making yourself).
`load_order.json` is replaced with the new version's, but MODs you turned off stay off, and MODs you added by hand stay at the end.
Only the order goes back to the new version's order (because `after` declarations can change between versions).

---

## 4. Stopping or removing MODs

| To | Do this |
| --- | --- |
| Stop one MOD | Uncheck it in the list and press `Save`. It goes into `"disabled"` in `load_order.json` and is no longer loaded. To bring it back, check it again |
| Stop one without opening the window | Add `_` to the start of its folder name |
| Remove them while playing | `Remove MODs`. This does not fully undo everything (§2.4) |
| Check the game without MODs | Start it without injecting |
| Remove everything | Delete this folder |

---

## 5. Where files are

| | |
| --- | --- |
| `InstantaleModLoader.bat` | Double-click this |
| `runtime\instantale_modloader\` | The loader itself (injection and patch management) |
| `runtime\mods\` | The MODs. `load_order.json` holds the order and the list of disabled MODs; `_template\` is a template (not loaded) |
| `runtime\assets.json` | The hash of the large assets you have. The update button uses it to decide between lite and full. If you delete it, the next update is full |
| `local\` | Where MODs that are not distributed go (may be absent). How to use it is in [TECH.md](TECH.md) §2.6.2 |
| `settings\` | Settings: `mod_settings.json` (MOD settings), `gui.json` (game location, window, screen language, and the version whose release notes were last shown), `loader.json` (debug mode and logs) |
| `out\` | Logs: the various logs, `status.json` (result of the last injection), and `release_notes.json` (cached release notes). Safe to delete |
| `state\` | MODs' saved data (journeys in progress, where quests came from, NPC profiles, earlier story text). Deleting it loses that content |
| `tools\` | Scripts for the window, injection, and watching, plus developer tools |
| `docs\` | This document and the documents listed at the top |

Writing goes to three separate places to tell apart what is safe to delete (`out\`) from what is not (`settings\` and `state\`).
All of them are kept when you replace MODs with newer versions.

---

## 6. When something goes wrong

### 6.1 MODs have no effect

First check whether `modloader vX.Y.Z` appears at the top right of the title screen.

| What you see | Cause and what to do |
| --- | --- |
| No `modloader` line on the title screen | Nothing was injected. Press `Inject MODs and Start Game`. The game can stay running (injecting again does not apply things twice) |
| MODs stopped working partway through play | You switched the LLM or image generation method and the game restarted on its own (§2.1). Inject again |
| Only some MODs have no effect | Look for red rows in the `Last run` column (§6.2) |

### 6.2 Messages at startup or injection

| Message | Meaning and what to do |
| --- | --- |
| `No 64-bit Python found.` (console) | Python was not found. Install the 64-bit version from python.org, or edit the `PYEXE=` line in `InstantaleModLoader.bat` |
| "64-bit Python Required" | A 32-bit Python was used. Install the 64-bit version |
| Nothing opens | A Python without tkinter is being used. `tools\watch.bat` runs in a console and looks for Python the same way, so it shows which Python was used |
| "More than one instantale.exe is running." | It does not choose one automatically, to avoid picking the wrong one. Leave only one game running |
| "Could not find the game process" | It looked for 60 seconds and did not find it. This happens when starting through Epic is slow. Press the button again after the game has started |
| "Waiting to Finish" | Not a failure. The game is busy, and injection completes as soon as it is done (§2.4) |
| "Injection failed" | The cause is in `out\bootstrap.log` |
| "Injection is in progress" | Not a failure. Wait a few dozen seconds (§1.4) |
| "N places did not take effect in the last injection" | A game update may have removed functions that MODs hook. Which MOD and which function are in the `UNRESOLVED` section of `out\modloader.log` |

The `Last run` column shows the result of applying each MOD.
Anything other than `Applied` makes the row red, and only that MOD is not applied (the other MODs work).

| `Last run` column | Meaning |
| --- | --- |
| Load failed / Apply failed | The MOD's code raised an exception. The traceback is in `out\modloader.log` |
| Old loader | The MOD needs a newer loader. Update the loader as in §3.6 |
| Old MOD | An old MOD the current loader no longer supports. Wait for the MOD to be updated |
| No entry / No apply() | The entry file named in `mod.json` is missing, or that file has no `apply()`. Reinstall the MOD |

### 6.3 The game crashes

| Situation | File to look at |
| --- | --- |
| It crashes while playing | `out\live_crashes.log` (`001_crash_recorder` keeps the full text) |
| It crashes soon after starting, and nothing is added to `out\live_crashes.log` | It crashed before `001_crash_recorder` started. Look at `crash_log.txt` in the game folder and `%USERPROFILE%\.kivy\logs\` |

To find out whether a MOD is the cause, start the game without injecting.
If it crashes the same way, the problem is in the game.
If not, narrow it down by turning off half the MODs at a time (§4).

Symptoms for each MOD are in the troubleshooting part of each MOD in [MODS.md](MODS.md).
If security software blocks it, see §2.2.

### 6.4 Things that are not bugs

| | |
| --- | --- |
| Pressing "Take a quest (ends the talk)" ends the conversation | It ends the conversation to talk about the quest. The button says so |
| Party members do not leave after you clear a quest | The effect of `348_party_departure` (the party stays after quests). How to change it back is in that MOD's entry in [MODS.md](MODS.md) |
| Added buttons do nothing when you start without MODs | Buttons left in the save. Pressing them does no harm |
| Pressing a choice does nothing | While the story text panel shows "…", the game is still working. Wait until it finishes |
| Colosseum matches do not start in English | The game itself calls a component that its English version does not include, and stops. `151_fix_language_gaps` supplies that component, so check that it is not disabled |

### 6.5 Reporting a problem

Send the contents of `out\` (`modloader.log`, `bootstrap.log`, `status.json`, and `live_crashes.log` if it crashed).
If it crashed soon after starting, add `crash_log.txt` from the game folder.
Also say whether the same thing happens when you start without injecting.
Send it to the same place as in [CONTRIBUTING.md](CONTRIBUTING.md) (a GitHub Issue, or a DM on the official Discord or similar).
If you are asked to collect logs, turn on debug mode (§3.4) and reproduce the problem.

<!-- ja-source: 0=da39a3ee5e 1=5e8a3b109b 2:1=23f7d0c23e 3:1.1=b29539a64b 4:1.2=fee0add2b4 5:1.3=26934093ca 6:1.4=c7a3e99017 7:1.5=aa5871022b 8:2=e65520cadf 9:2.1=74f37ceb59 10:2.2=ce2c5e3311 11:2.3=c458bb7be4 12:2.4=d84ec6545c 13:3=4e3178e7d6 14:3.1=a4f0724bb0 15:3.2=01a470402c 16:3.3=6e0cb8ce50 17:3.4=c6150940fb 18:3.5=421ce8d2a6 19:3.6=e95bee5590 20:4=3042b39da0 21:5=dce7898bbc 22:6=f226896911 23:6.1=f943770f81 24:6.2=91d9718f65 25:6.3=1999d8e8b9 26:6.4=477e4ad81d 27:6.5=697bd1c3a4 -->
