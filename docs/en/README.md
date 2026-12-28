# InstantaleModLoader

日本語: [README.md](../README.md)

A loader that applies MODs to Instantale (Epic Games Store version) without changing any game files, and the set of MODs that run on it.

- Nothing is written to the game folder. Delete this folder to return to the original state
- MODs are injected again each time you start the game (one button, or automatically)
- You need Instantale (Epic Games Store version) and 64-bit Python 3.10 or later. No administrator rights are needed

| What you want to know | Document |
| --- | --- |
| List and descriptions of the bundled MODs | [MODLIST.md](MODLIST.md) (one line each), [MODS.md](MODS.md) (descriptions, settings, troubleshooting) |
| How to make a MOD | [TECH.md](TECH.md) (using the loader), [GAME.md](GAME.md) (inside the game) |
| Requesting that your MOD be bundled | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Scope and results of verification | [VERIFICATION.md](../VERIFICATION.md) (Japanese only) |

---

## 1. Installation

1. Install 64-bit Python (tested on 3.13 and 3.14)
2. Download `InstantaleModLoader-<版>-full.zip` (`<版>` is the version) from the GitHub Release and extract it anywhere you like.
   It does not have to be inside the game folder
3. Double-click `InstantaleModLoader.bat` and press `Inject MODs and Start Game`
4. The first time only, you are asked where `instantale.exe` is. Choose the exe inside the folder where Epic installed the game

If `modloader vX.Y.Z` appears at the top right of the title screen, the injection succeeded.
When you use a local LLM, the model name is shown below it.
It takes a few dozen seconds until all of them are applied.
The result for each MOD appears in the `Last run` column of the list (rows that were not applied are red).

The other two zip files on the Release page are for updating. You do not need them for a first install (§2.4).

---

## 2. Usage

### 2.1 Injection at every start

MODs run inside the game process, so they stop working when you close the game.
When you switch the LLM or image generation method in the game's settings, the game restarts on its own and the MODs are removed.

The start button injects once, when you press it.
If you start the game from the Epic launcher, or switch methods while playing, keep `tools\watch.bat` open and the MODs are injected automatically at every start.

### 2.2 Choosing and configuring MODs

| Purpose | Operation |
| --- | --- |
| Turn a MOD off or on | Change its check box in the list and press `Save` |
| Change its settings | Press `○` in the `Settings` column (`●` means changed) |
| Change the order of application | Drag the row, or right-click and use `Up / Down` |
| Add a MOD | `File` → `Add MOD…`. A zip or a folder both work |
| Search for a MOD | `Search` and `Show` at the top (enabled only, failed last time, has settings, and so on) |

All of these take effect from the next injection.
Settings are saved in `settings\` and are kept when you replace a MOD with a newer version.

MODs and settings that use the LLM more show a line marked `⚠` in the description area of the list and on the settings screen.
The number of requests and tokens are rough estimates for Claude, and vary with the model and the world.

### 2.3 Language

The list, the settings screens and the text MODs add in the game follow the game's display language.
There are translations for Japanese and English. Other languages get English.
For the list and the settings screens only, you can choose in the `言語 / Language` menu.
Text MODs wrote earlier (names, descriptions, records) stays in the language it was written in.

### 2.4 Updating

When `Update (vX.Y.Z)` appears at the top right of the list, press it.
It downloads and overwrites the files, reopens the window and shows what changed.
Your settings, disabled MODs, MODs you added and records are kept.
Only the order of application goes back to that of the new version.

It downloads lite (about 10 MB) if the large files such as images have not changed, and full (about 60 MB) if they have.

<details><summary>Updating manually and restoring deleted images</summary>

- Copy the contents of the folder in lite over your install folder.
  If the hash in the name of `assets-<ハッシュ>.zip` (`<ハッシュ>` is the hash) on the Release page differs from `digest` in your `runtime\assets.json`, or you do not have that file, copy assets over in the same way
- After a manual update, your settings and records are kept, but every disabled MOD is enabled again.
  Note which ones are disabled beforehand, and disable them again after updating
- Even if you deleted images of `128_item_image_variety`, the update stays lite and the images do not come back.
  To restore them, delete `runtime\assets.json` before updating

</details>

### 2.5 Stopping and removing

| Purpose | Operation |
| --- | --- |
| Play without MODs | Start the game from Epic as usual (with `watch.bat` closed) |
| Remove them while playing | `Run` → `Remove MODs`. What ran once at startup, and values written to your save, are not undone |
| Remove everything | Delete this folder |

---

## 3. Notes before installation

**Saves**.
MODs write only the kinds of values the game already has (party members, quests, BGM and so on), and add no fields of their own.
You can keep playing the same save without MODs.
A button added by a MOD may stay in the save, but pressing it does no harm.
When an NPC's name reads the same as someone already in the world, the newer one gets another name.

**Security software**.
The loader injects code into the running game process (`VirtualAllocEx` and `CreateRemoteThread`).
Malware uses the same technique, so Windows Defender and other products may warn about it or block it.
It does not write to the game folder, stay resident, or touch other programs.
All of the source code is readable (the injection steps are in TECH.md [§1](TECH.md#1-structure)).

**Network**.
When you open the list, it checks GitHub for a newer version.
In the game, when a MOD has text written, it sends to the LLM set in the game.
It makes no other connections.
The game's own sending of crash records to its developer's server is stopped, so that records mixed with MODs are not sent.

---

## 4. Troubleshooting

### 4.1 By symptom

| Symptom | Cause and what to do |
| --- | --- |
| No `modloader` line on the title screen | Nothing was injected. Leave the game running and press `Inject MODs and Start Game` |
| MODs stopped working partway | The game restarted on its own (§2.1). Press the button again |
| Only some MODs have no effect | Look at the red rows in the `Last run` column (§4.2) |
| The game crashes while playing | Do the same thing without MODs. If it still crashes, the problem is in the game. If not, turn off half the MODs at a time to narrow it down |
| Nothing opens | A Python without tkinter is being used. Open `tools\watch.bat` to see which Python was used |
| Pressing a choice does nothing | While the story text panel shows "…", the game is working. Wait until it finishes |
| Pressing "Take a quest" ends the conversation | Not a bug. The conversation ends so that you can talk about the quest |
| Party members do not leave after a quest | Not a bug. It is the effect of `348_party_departure`, and a setting changes it back |
| Colosseum matches do not start in English | A bug in the game. `151_fix_language_gaps` fixes it, so check that it is not disabled |

Symptoms for each MOD are in the troubleshooting part of its entry in [MODS.md](MODS.md).

### 4.2 List of messages

| Message | Meaning and what to do |
| --- | --- |
| `No 64-bit Python found.` / "64-bit Python Required" | Install the 64-bit version of Python. If you already have it, write its location in the `PYEXE=` line of `InstantaleModLoader.bat` |
| "More than one instantale.exe is running." | Leave only one game running |
| "Could not find the game process" | Starting took longer than 60 seconds. Press the button again once the game has started |
| "Waiting to Finish" / "Injection is in progress" | Not a failure. The game is busy, so wait |
| "Injection failed" | The cause is in `out\bootstrap.log` |
| "N places did not take effect in the last injection" | A game update may have removed functions that MODs use. Which ones is in `UNRESOLVED` in `out\modloader.log` |

A MOD whose `Last run` column shows anything other than `Applied` is the only one not working.

| `Last run` column | Meaning and what to do |
| --- | --- |
| Load failed / Apply failed | An error occurred in the MOD. Details are in `out\modloader.log` |
| Old loader | Update the loader |
| Old MOD | Wait for the MOD to be updated |
| No entry / No apply() | Files of the MOD are missing. Add it again |

### 4.3 Reporting a problem

Reports are accepted as a GitHub Issue, or by DM on the official Discord or similar.
Attach the following.

- The contents of `out\` (`modloader.log`, `bootstrap.log`, `status.json`, and `live_crashes.log` if it crashed)
- If it crashed soon after starting, `crash_log.txt` in the game folder and `%USERPROFILE%\.kivy\logs\`
- Whether the same thing happens without MODs

If you are asked to collect logs, turn on `Run` → `Debug Mode` and reproduce the problem.

---

## 5. The list window and the folders

### 5.1 Menus

| Item | Where | What it does |
| --- | --- | --- |
| Inject MODs and Start Game | `Run` (F9) | Starts the game if it is not running, then injects |
| Remove MODs | `Run` | §2.5 |
| Open Log Folder / Open MOD Records Folder | `Run` | Opens `out\` / `state\` |
| Debug Mode | `Run` | Also lists and loads the measurement MODs (`2xx`) and the MODs whose fix the game has taken in. Off by default |
| Start Fresh Logs on Each Injection | `Run` | Keeps only one previous generation of logs. On by default. Turn it off when you want logs across several play sessions |
| Shorten Garbage Collection (GC) Pauses | `Run` | The game stops while Python's GC (which reclaims memory no longer in use) runs. This excludes what remains in memory after a save is loaded from later GCs, so each stop is shorter. On by default. Takes effect from the next injection |
| Save | `File` (Ctrl+S) | Writes the order and the on/off state |
| Add MOD… | `File` (Ctrl+O) | Copies it to `runtime\mods\` and adds it to the end of the list |
| Reload | `File` (F5) | Use it after touching the folder directly |
| Set Game Location… | `File` | Choose `instantale.exe` again |
| Open MOD Folder / Open Records | Right-click | Opens the folder or the saved data of that MOD |
| What's New in This Version… | `Help` | Read the release notes again |

### 5.2 Folders

| Folder | Contents | If you delete it |
| --- | --- | --- |
| `runtime\mods\` | The MODs and their order | |
| `settings\` | Settings | Settings go back to the defaults |
| `state\` | Saved data of MODs (journeys in progress, NPC profiles, earlier story text and so on) | That content is lost |
| `out\` | Logs | No effect |
| `local\` | Your own MODs that are not distributed (TECH.md [§2.6.2](tech/workflow.md#262-mods-not-planned-for-distribution-local)) | |

`tools\rebalance_saved_bgm.py`, which fixes the BGM imbalance of existing saves, is the only tool that rewrites save files directly.
By default it only shows the result without writing, and it makes a backup when it does write.

<!-- ja-source: 0=da39a3ee5e 1=2608037bcd 2:1=24ef166802 3:2=2d86c785a9 4:2.1=03faed9446 5:2.2=f193f7f13e 6:2.3=0fd9b0c92f 7:2.4=c035fbe467 8:2.5=82c306e0cb 9:3=51802ed089 10:4=792aff4b56 11:4.1=4b32f737fa 12:4.2=377fa52344 13:4.3=e6823a1964 14:5=e53e326b73 15:5.1=04450ab18d 16:5.2=6a4ccb8d3e -->
