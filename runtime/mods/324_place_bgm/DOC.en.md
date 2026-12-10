# `324_place_bgm`: Choose and play facility and land BGM from tracks you place

In the game without this MOD, BGM is saved one track per land (`areas[id]["bgm"]` in the save), and the same track continues in inns and guilds alike.
This MOD chooses and plays one track by weight from the tracks you placed: the track of that facility's type when you enter a facility, and the track of that land's type when you are on the streets.
It does not touch battle music (that is the job of `322_battle_bgm`).

| Place | What to put there |
|---|---|
| `<game>\Assets\sounds\musics\` | The original tracks (two levels deep, as in `town\calm\…`, including single tracks directly under it). `battle\` is battle music, so it is not looked at |
| `<loader>\state\musics\place\` | Tracks you want to add. You may create folders under it |

`.mp3` / `.ogg` / `.wav` are supported.
Tracks are told apart by the relative path from `musics\` (`town\calm\Track.mp3`), and if the same relative path is in both, the `state\` one plays.
Merely placing a track does not make it play; only tracks you put into "Use" on the settings screen are candidates.
In a type of facility where none are put in, the land's track continues, and in a type of land where none are put in, the original track plays.

## Which track plays

Going upward through the levels from where you are now, the track is chosen by the weights of the first level that has even one candidate. Levels are not mixed.

| Level | What decides it | Where to write it |
|---|---|---|
| 1 | That facility (land id and facility id) | `facilities` in `state\musics\place\worlds\<world>.json` (`Per World` on the screen) |
| 2 | The facility type (inn, guild, general store ...) | `inn` / `guild` / `general_store` ... in `playlist.json` |
| 3 | That land (land id) | `areas` in the same `worlds\<world>.json` (same as above) |
| 4 | The land type (town, village, city, dungeon) | `area:town` / `area:village` / `area:city` / `area:dungeon` in `playlist.json` |
| 5 | Nowhere | The original track (the track saved in the land) |

The facility level always comes before the land level (even if you set a town's track individually, in that town's inn the inn's track plays).
Passages (entrance, exit, districts, dungeon places) have no facility level. A diagram is in `priority.html` in the MOD's folder.

The track changes only when the place changes, and it continues when you walk from street to street.
A land's track is remembered as first chosen and is the same next time, while a facility's is chosen again each time you enter (both can be changed in the settings).
A dungeon entered on a quest is a one-time land, so it is not remembered.

## The settings screen

Press `Settings…` for this MOD in the loader's settings screen (`TECH.md` §3.12), or open it with `python runtime\mods\324_place_bgm\tool.py`.

- The left has two tabs. `All Worlds` is by kind of place (13 facility kinds, 4 land kinds), and `Per World` is a tree of save worlds -> lands -> facilities. When you select one, the right becomes that place's track selection, and the number of tracks appears in the `Tracks` column
- `Per World` is a specification looked at before All Worlds (only that town, only that inn). When you open a world, it reads the save (`savedata.json`) and lists lands and facilities (passages are not shown. The dungeons of quests are grouped under `Dungeons (N)`. Facilities of towns you have not visited do not exist. `GAME.md` §2.31).
  The track the game remembered for a land appears in the heading on the right, and you choose again with `Forget remembered track` (`覚えた曲を消す`). The save is only read, and what is written is `state\musics\place\worlds\<world>.json`
- The right has two columns. The left is all the tracks placed (track name, folder, location), and the right is the tracks used in that place (plus weight and chance). Put in and take out by double-clicking (or `Use >>` / `<< Drop`). The weight is changed in the field below
- A track selected in a list can be played with "▶ Preview" (Space in a list also plays and stops it). It stops with "■ Stop" or when the window is closed. Only one track plays at a time
- The field above a list can narrow down by column (the track name by partial match, folder and location by selection, weight by lower bound). "Use all / Drop all" applies only to the tracks being displayed ("use all of the town's calm tracks" is to narrow the folder to `town/calm` and then "Use all")
- `Save` writes to `state\musics\place\playlist.json`, `settings\mod_settings.json`, and the opened world's `worlds\<world>.json`. Even while the game is running, it takes effect from the next move. The world file is also written by the game (the remembered tracks), so just before saving it is reread and only the specified parts are replaced
- The save location is `%LOCALAPPDATA%\Darmabeko\Instantale\saves\`. If elsewhere, use the environment variable `IML_INSTANTALE_DATA` (the same as `323_`)
- The size and position of the window are remembered (`tool_window` in `settings\gui.json`)

| Kind | Key | When |
|---|---|---|
| Inn / Guild / General Store / Specialty Shop / Blacksmith / Clinic / Town Office / Underworld Office / Arena / Slave Market / Training Facility / Landmark / Freely generated facility | `facility_type` itself | While you are inside that facility |
| Town / Village / City / Dungeon | `area:town` / `area:village` / `area:city` / `area:dungeon` | When you are in a passage, or when the facility level has no candidate |

| Setting | Meaning |
| --- | --- |
| Weight given when a track is put in use | Default 100. The initial value when a track is moved to the right (use) on the settings screen |
| Do not pick the same track twice in a row | Default ON. Works only when there are two or more candidates in the same kind of place. It does not apply to remembered places |
| Remember the track chosen for each area | Default ON. When OFF, it is chosen again every time you enter a land |
| Remember the track chosen for each facility | Default OFF. When ON, the same track always plays in that inn or that shop |

## The meaning of weights and `playlist.json`

Weights are ratios. The share against the total of the same kind is the probability, and if you make the total 100, the numbers are directly percentages. If `0` or absent, it does not play.
You may also write `state\musics\place\playlist.json` directly without using the screen.

```json
{
  "playlists": {
    "inn":       {"Inn.mp3": 100, "town/calm/Medieval Vol. 2 4 (Loop).mp3": 50},
    "guild":     {"guild/Tavern.ogg": 100},
    "area:town": {"town/calm/The Streets of Baerlon.mp3": 100, "town/lively/Thought and Memory_44.1kHz_16Bit_4-4_T92_Loop.wav": 100}
  }
}
```

- The key is the relative path from `musics\`, separated by slashes. For `state\musics\place\Inn.mp3` it is `Inn.mp3`, and for `state\musics\place\guild\Tavern.ogg` it is `guild/Tavern.ogg`
- A row whose track is missing is not deleted (the numbers remain even if you take it out temporarily)
- If the file does not exist at startup, it is created with all kinds empty

## Remembered tracks and `worlds\<world>.json`

The track remembered per land goes into `state\musics\place\worlds\<world name>.json`.

```json
{
  "areas": {
    "7": {"name": "Sunlit Fort", "chosen": {"level": "area:town", "track": "town/calm/The Streets of Baerlon.mp3"}}
  },
  "facilities": {}
}
```

To choose again, use `Forget remembered track` on the screen (or delete that land's `chosen`). It also chooses again when you remove that track from `playlist.json`.
The `playlist` in the same file is the content of `Per World`. The facility key is `land id/facility id` (a facility id is unique only within a land. `GAME.md` §2.7). If you change the world name, this file is no longer read (the same constraint as `311_`).

## Relationship with `104_balance_area_bgm`

`104_` rewrites the `bgm` of new lands in the save to correct the bias. This MOD chooses at the moment of playing and does not write to the save, so they do not conflict (the track that `104_` corrected the bias of plays as the "original track" in places with no specification).
To get the same "unbiased land tracks" with this MOD alone, on the settings screen in "Town", narrow the folder in turn to `town/calm` ... and "Use all" (the same for Village, City, and Dungeon), and leave "Remember the track chosen for each area" ON.
The remaining differences are that the tracks of already-known lands also change once, and that it is a weighted draw rather than least-played-first (the condition for ending `104_` in the future is in VERIFICATION.md §3.48).

## Troubleshooting

The log is the `[PLACEBGM]` lines in `out\place_bgm.log`. One line each time a track is decided, listing the track played, the level, how it was decided (`picked` / `remembered` / `kept`), the land and facility, and the trigger (`by game` / `by move_phase` / `by poll`).

| Symptom | What to do |
|---|---|
| The track does not change | Check whether `[PLACEBGM]` lines appear. If not, check whether this MOD is in `applied` in `out\modloader.log` |
| `no candidate` appears | There is no track put in "Use" at that place's level. Compare the `area`/`fac` kind on the line with the kind you put it in on the screen |
| `FAILED` appears | The file exists but could not be played. The exception is in the ERROR just before in `out\modloader.log`. The format is not supported |
| The track does not change when I enter a facility | Check whether the line appears with `by move_phase`. If it does and shows `fac ?`, the facility could not be looked up at runtime. If there is no line, `move_phase` could not be hooked |
| The track restarts from the beginning each time I walk the streets | The level and place on the line change every time. If `area ?`, the land id could not be looked up at runtime |
| A different track plays each time I enter a land | "Remember the track chosen for each area" is OFF, or it could not write to `worlds\<world>.json` (`控えを書けなかった` (could not write the saved copy) in `modloader.log`) |
| `playlist.json の … にある曲が見つからない` (a track in ... of playlist.json cannot be found) | You deleted the track or renamed it. Delete the row or fix the name |
| I added a track but it does not appear in the list | The extension is not supported, or it is placed under `battle\`. On the screen, use `Reload` |
| No worlds are listed under Per World | The save location has not been found. The line at the bottom of the screen shows where it looked. If elsewhere, point to it with the environment variable `IML_INSTANTALE_DATA` |
| I set it in Per World but it has no effect | Check whether the level on the line is `world:facility:…` / `world:area:…`. If not, the world name differs (compare the file name in `worlds\` with the world name in the log), or that place's specification has no candidates |
| Pressing `Settings…` does not open the screen | The status line below the settings screen. Either `tool.py` is missing, `tools\modtool.py` is missing (the loader is old), or Python does not have tkinter |

<!-- ja-source: 0=da39a3ee5e 1=8e8f07e122 2=6fa00134bb 3=5c0b350dfc 4=91113409f1 5=9e2c442cba 6=0419929a98 7=dd51774be1 -->
