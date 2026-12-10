# `133_ui_area_difficulty`: Show the recommended level band on destinations

Adds the recommended level band of each area to the area names in the `Travel Elsewhere` (`他の土地へ行く`) list.

```text
陽光の砦            →  陽光の砦（Lv 21–30）
風鳴りの村          →  風鳴りの村（Lv 4–6）
```

The list without MODs shows only names, and the only way to learn about the next area is to go there and look at the board.
It changes only the display, does not change any numbers in play, and does not show a recommended destination.

The band is the area's quest difficulty from minimum to maximum, plus 1 (enemy level is difficulty + 1).
It reads the same quest list the game uses for shop lineups and enemy strength, so the value shown is the one after growth through `318_area_difficulty_growth`.

An unvisited town has no quests (the contents of a town are made on the first visit. GAME.md §2.9), so it is shown with an estimate mark, as `Est. 48–57`.
The difficulties of the 3 initial quests are drawn from a range decided by the town's slot (which number it is from the starting point), so that range is shown
(`SLOT_RANGES` in `runtime\mods\133_ui_area_difficulty\ui_area_difficulty.py`). After you visit, it changes to the actual value.
A town added later in the editor has no slot and is drawn from the whole range 1 to 76, so until you visit it shows `Unknown`.
For a town whose range was set in the "range per town" of `318_area_difficulty_growth`, the estimate comes from that range instead of the slot (so towns without a slot also get an estimate).

The same band is shown on the confirmation screens for traveling on foot and by carriage.
If the text contains the area's name, it is appended there, and if not, one line such as `(Sunlit Fortress recommended Lv: 21–30)` is added.

It only rewrites the button text, and the string that was pressed is returned to the original name before it is handed to the game. If you remove it, things return to the original.
It is on by default as an exception to the principle "the default is the value of the game without MODs" (the display only adds information. The same judgment as the carriage day count in `314_`).

| Setting | Meaning |
| --- | --- |
| Show the band | Default ON. If OFF, both the list and the confirmation screen stay as they were |
| Added to the difficulty to make a level | Default 1 (enemy level = difficulty + 1). With 0, the difficulty itself is shown |
| Button label | Default `{name}（適正Lv {band}）` (`{name} (Lv {band})` in the English display). `{name}` is the area name and `{band}` is the band |
| Band format | Default `{lv_min}〜{lv_max}`. `{min}` `{max}` (difficulty) and `{count}` (number of quests) can also be used |
| Band format when min equals max | Default `{lv_min}` |
| Band text when the area has no quests | Default `不明` (Unknown). If emptied, that area stays as its name |
| Estimate unvisited towns from their slot | Default ON. If OFF, unvisited towns show `Unknown` |
| Band format for estimates | Default `推定 {lv_min}〜{lv_max}` (`Est. {lv_min}–{lv_max}`) |
| Line added on the confirmation screen | Default `（{name}の適正Lv: {band}）` (`({name} recommended Lv: {band})`). Empty to not show it. `{label}` inserts the same display as the button |

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The band does not appear in the list | The `label:` line in `out\ui_area_difficulty.log`. If there is none, the list's buttons are not in the form `AreaMoveCofirmation` (the `no area for` / `leaving it alone` lines give the reason) |
| Everything is `Unknown` | `no band (0 quest(s))` in the same log. If `WARN get_quest_difficulties failed`, the game's function has changed. If `scanning world.quests instead`, it has fallen back to its own scan |
| The estimated band and the actual value after visiting differ | The range of the slot can change with the game version. Compare the `sample("range(lo, hi)")` line of `out\area_quest_difficulty.log` (`225_`) with `SLOT_RANGES` |
| The board's difficulty and the band do not match | The band is difficulty + 1 (the setting "Added to the difficulty to make a level"). With 0, it is the board's number itself |
| One extra line appears on the confirmation screen | When the game's text had no area name. Empty "Line added on the confirmation screen" |
| Pressing it does not go on to the travel confirmation screen | If a `choice text ... (our label, restored)` line appears, it could be restored to the original name. If not, look for an exception in `out\modloader.log` |

<!-- ja-source: 0=da39a3ee5e 1=c227c7e29d 2=1ac17326c1 -->
