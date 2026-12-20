# `322_battle_bgm`: Choose and play battle BGM from tracks you place

In the game without this MOD, the battle BGM is fixed to the single track `Assets\sounds\musics\battle\1. Echoes of Valhalla.mp3`.
To change it, you have no choice but to overwrite it with a file of the same name.

With this MOD installed, one track is chosen and played for each battle from the tracks in the following two places.

| Place | What to put there |
|---|---|
| `<game>\Assets\sounds\musics\battle\` | Where the game's original tracks are. You may add to it |
| `<loader>\state\musics\battle\` | Where you place tracks you want to add. You need not touch the game's folder |

`.mp3` / `.ogg` / `.wav` are supported. If the same name is in both, the `state\` one plays.

Merely placing a track does not make it play. Only tracks you put into "Use" on the settings screen become candidates,
and in a kind of battle where none are put in, the game's original track plays.

The tracks in use can differ per world.
Pick a world under "Editing" on the settings screen and put tracks into "Use", and that world chooses from those tracks.
This is decided per kind of battle: a kind of battle with no tracks in use on the world's side plays the "All worlds" tracks.

| The world's side | The all-worlds side | What plays |
|---|---|---|
| Has tracks in use | (not looked at) | The world's tracks |
| No tracks in use | Has tracks in use | The all-worlds tracks |
| No tracks in use | No tracks in use | The game's original track |

Worlds with the same name share the same settings.

## The settings screen

In the loader's settings screen, select this MOD and press `Settings…` (or the "Settings" column of the list), and
this MOD's own screen opens in place of the usual settings dialog (`TECH.md` §3.12).
You may also open it directly with `python runtime\mods\322_battle_bgm\tool.py`.

- Under "Editing", choose "All worlds" or one of the worlds that have a save.
  Switching keeps what you are editing, and `Save` writes it all together
- There are three tabs (Normal battles / Boss battles / Arena battles). Every tab has two columns, left and right: the left is all the tracks placed, and the right is the tracks used in that kind of battle.
  Double-clicking on the left (or `Use >>`) moves it to the right, and double-clicking on the right (or `<< Drop`) removes it
- The weight of a track selected on the right is changed in the field below. The Chance column shows the share against the total weight on the spot
- A track selected in a list can be played with "▶ Preview" (Space in a list also plays and stops it). It stops with "■ Stop" or when the window is closed. Only one track plays at a time. The track that plays is the one last selected in a list of the open tab
- The field above a list can narrow down by column (the track name by partial match, the location by selection, the weight by lower bound). Narrowing changes only the display, and
  "Use all / Drop all" applies only to the tracks being displayed
- `Save` writes to `state\musics\battle\playlist.json`, `state\musics\battle\worlds\<world name>.json` of the worlds you changed, and `settings\mod_settings.json`.
  Even if you save while the game is running, it takes effect from the next battle
- The size and position of the window are remembered (`tool_window` in `settings\gui.json`)

| Kind | When |
|---|---|
| Normal battles | Encounters during quests, fights started in conversation, guards |
| Boss battles | The final boss battle of a quest |
| Arena battles | Arena matches |

| Setting | Meaning |
| --- | --- |
| Weight given when a track is put in use | Default 100. The initial value when a track is moved to the right (use) on the settings screen |
| Do not pick the same track twice in a row | Default on. Works only when there are two or more candidates |

## The meaning of weights and `playlist.json`

Weights are ratios, and the share against the total of the same kind becomes the probability. If you make the total 100, the numbers you wrote are directly percentages.
`0` means it does not play in that kind.

You may also write `state\musics\battle\playlist.json` directly without using the screen.

```json
{
  "tracks": {
    "1. Echoes of Valhalla.mp3": {"normal": 70, "boss": 0,   "colosseum": 50},
    "Decisive Battle.mp3":        {"normal": 0,  "boss": 100, "colosseum": 0},
    "Applause.mp3":               {"normal": 30, "boss": 0,   "colosseum": 50}
  }
}
```

- A track that is found is added at the next battle (or the next injection) as a row with weight `0`. The numbers you wrote are not erased
- A row that is in the file but whose track is missing is not deleted (the numbers remain even if you take a track out temporarily)
- Per-world settings go in `state\musics\battle\worlds\<world name>.json` in the same form.
  There you only need the rows of the tracks in use, and found tracks are never added to it

## Troubleshooting

The log is the `[BGMPICK]` lines in `out\battle_bgm.log`. One line per battle,
listing the chosen track, the kind, the deciding factor, and the flags at that time.
At the end of the line, `scope=` tells whether the track was chosen from the world's settings (`world`) or the all-worlds settings (`global`), and `world=` is the world name at that time.

| Symptom | What to do |
|---|---|
| The track does not change | Check whether `[BGMPICK]` lines appear. If they do not, check whether `322_battle_bgm` is in `applied` in `out\modloader.log` |
| `no candidate:` appears | There is no track put in "Use" for that kind, or a track name in `playlist.json` differs from the file name. `pool=0` is the sign |
| `FAILED` appears | The file exists but could not be played. The exception is in the ERROR just before in `out\modloader.log`. The format is not supported |
| `boss by flag in_boss_battle` in a normal battle | `in_boss_battle` has not been cleared. If `pending=` on the line is `None`, it is a flag that was left uncleared (VERIFICATION.md §3.42) |
| A track chosen for a world does not play | If `scope=` on the line is `global`, that kind of battle has no tracks in use on the world's side. Also check that `world=` is the name you picked under "Editing" |
| `playlist.json にある曲が見つからない` (a track in playlist.json cannot be found) | You deleted the track or renamed it. Delete the row or fix the name |
| I added a track but it does not appear in the list | The extension is not supported, or it is in a subfolder. Only directly under the folder is looked at. On the screen, use `Reload` (`読み直す`) |
| Pressing `Settings…` does not open the screen | Look not at `out\modloader.log` but at the status line below the settings screen. Either `tool.py` is missing, `tools\modtool.py` is missing (the loader is old), or Python does not have tkinter |

<!-- ja-source: 0=da39a3ee5e 1=d7072cc762 2=0888db8bb1 3=c62b25db8f 4=1954177d72 -->
