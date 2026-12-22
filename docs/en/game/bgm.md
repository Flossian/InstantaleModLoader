# 2.11 BGM and sound effects

## Key points

- `app.music` is the only reference to the song that is playing. If this reference is lost, that song can no longer be stopped
- A sound effect is not played while the calling function runs. It is played a little later on the main thread
- An area's song is decided when the area is generated, and is stored in the save data
- The battle song is fixed to one track. Identify the kind of battle from the flags at the time the song is played
- A colosseum opponent's strength is decided by the difficulty of that area's quests and the number of wins

## Playing and stopping songs

Methods of `SoundManager`:

| Function | Behavior |
| --- | --- |
| `play_music_from_src(app, src)` | Replaces `app.music` with the new song and plays it. Absolute paths work too |
| `stop_music(app)` | Stops the song in `app.music` |
| `apply_music_volume(app)` | Does not replace `app.music`. Added in main_023 |
| `play_sound(app, name)` / `play_sound_from_src(app, path)` / `stop_sound` | Play and stop sound effects (see "Sound effects" below) |

- There are 8 channels. When songs that cannot be stopped fill them, sound effects are no longer played either
- In the call that restores the original song after `BattleEndInFreeAction`, the argument `app` may be an object other than `app`. In a hook, check whether the value you received is the app
- If you assign a song that can no longer be stopped back to `app.music`, the game's `stop_music` can stop it again, without interrupting playback

Get the sounds that are playing from pygame instead of recording them yourself.
`Sound.get_num_channels()` and `pygame.mixer.Channel(i)` tell you.
A song is created as `Sound(path)` each time it is played.
Exclude `SoundManager.sounds` (15 kinds loaded at startup) and the sounds of `play_sound*`, and the sounds that remain with looped playback are songs.

## Sound effects

| Function | Value to pass |
| --- | --- |
| `play_sound(app, name)` | A key of `SoundManager.sounds`. In battle, `斬撃` (slash), `ダメージ1` (damage 1) and so on ([§2.10.5](battle.md#2105-attack-effects-and-sound-effects)) |
| `play_sound_from_src(app, path)` | A sound file for a screen operation |

Main files under `Assets/sounds/sounds/ui/`:

| Operation that plays it | File |
| --- | --- |
| Equip and unequip | `常時/装備する.wav` and `常時/装備を外す.wav`. Once per call of `ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item` |
| Opening the inventory screen | `常時/アイコン_鞄.wav` |
| Going indoors from outdoors | `拠点/移動(屋外-屋内).wav` |
| Starting a battle with minions | `クエスト/戦闘開始(雑魚).wav` |

Both functions are called on the main thread, from callbacks registered with `Clock`.
An action in battle is processed on a worker thread, so its sound effect is played a few hundred milliseconds later.
A wrapper that mutes sound only while a certain function runs therefore cannot stop it.
To keep a sound effect from being played, do not call the process that causes it.

## Area BGM

The song's path is decided when the area is generated and written into the save data.

```python
areas["7"]["bgm"] = "Assets/sounds/musics/town/solemn/Ambient 7 Loop.mp3"
```

Under `musics/` there are two levels: `town|village|city|dungeons|battle`, then the mood (`calm`, `eerie`, `majestic` and so on).

Constraints for a MOD that reselects songs:

- Decide the folder from `area["size"]`. If you decide it from the saved path, an area set to a song in the wrong folder is never corrected
- The area's value is `dungeon` (singular) and the folder is `dungeons` (plural)
- Treat an area set to a song directly under `musics/` as intentional, and do not change it
- Which process decides `bgm` has not been identified. Make the implementation give the same result however many times it runs, and hook every candidate (VERIFICATION.md [§3.4](../../verification/3.4.md))
- Generate random numbers from a `random.Random` instance dedicated to the MOD. Using the global one changes the game's random sequence

The game plays an area's song right after a load, on entering from the title screen, on moving between areas, at the end of a battle, and at the start and end of a quest.
It does not replay it on entering or leaving a facility (VERIFICATION.md [§3.171](../../verification/3.171.md)).

## Battle BGM

The battle song is fixed to `Assets/sounds/musics/battle/1. Echoes of Valhalla.mp3`.
The game passes this path to `play_music_from_src` in a `Clock` callback.

| Kind of battle | Flags when the song is played | `enemy_type` of `BattleStartManager(app, enemy_type, ...)` |
|---|---|---|
| Normal (an encounter during a quest) | `in_battle=1` | `'in_quest'` |
| Boss (`QuestEncounterFinalBoss`) | `in_battle=1 in_boss_battle=1` | `'in_quest'` (same as normal) |
| Colosseum (`ColosseumMatchStart`) | `in_battle=1 in_colosseum_battle=1` | `'colosseum'` |
| Guards | `in_battle=1` | `'guard'` ([§2.20](crime.md)) |

`106_` identifies a song whose path contains `/musics/battle/` as a battle song.
A song placed outside the game's folder is also identified as one if it is in a folder of this name.

## Colosseum

The opponent is generated by `scripts.llm.llm_manager:colosseum_enemy_generator(location, area, world, npc_difficulty_level)`.
The facility's `config` accumulates `current_phase` and `enemy_data` (the opponents' raw data).
The keys of `enemy_data` are strings (`"0"`, `"2"`) when loaded from the save and integers (`0`, `2`) when added by matches after the load, so both types are mixed until the next load.

The prompt contains only four things: the world setting, the area's name and overview, the facility's name and overview, and the strength rank.
Previous opponents are not included.

| Symptom | Cause | Fix |
| --- | --- | --- |
| The same character keeps being generated at the same facility | Previous opponents are not in the prompt | Add the names of previous opponents to the overview (for an example implementation, see `331_`) |
| The opponent gets the protagonist's name | The area's overview contains the protagonist's name | `334_` |
| The protagonist's attack also hits the protagonist | The opponent has the same name as the protagonist, and attack targets are looked up by name | Same as above (VERIFICATION.md [§3.126](../../verification/3.126.md)) |

### The opponent's rank

```text
rank(n) = round(D * (9 + 4n) / 18)     D = difficulty of that area's quests, n = current_phase / 2
```

- `D` is the rounded mean of the list returned by `get_quest_difficulties(area, world)` (the same source as the shop lineup. [§2.13.1.1](shops.md#21311-the-lineups-tier-is-determined-by-the-difficulty-of-the-areas-quests))
- The rank of the first match is half of `D`, and each match adds 2/9 of `D`. There is no upper limit
- It does not depend on the player's level
- The prompt describes rank 1 as a minion and 70 as "a hero or demon king whose name goes down in history"

| `D` | Rank (from the first match) |
| --- | --- |
| 32 | 16 / 23 / 30 / 37 |
| 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| 69 | 34 / 50 |

The game uses the decided rank separately in three places.
To change the strength, set all three to the same value.
Changing only the value in the prompt does not make the opponent weaker.

| Use | Target |
|---|---|
| Included in the prompt | The 4th argument of `colosseum_enemy_generator` |
| Written into the facility's data | `config.enemy_data.<phase>.data.rank` |
| Calculating the opponent's stats | The 2nd argument of `scripts.functions:get_enemy_exp_lvl` / `get_enemy_attributes_base_point` ([§2.20](crime.md)) |

The enemy's level is rank + 1.
HP varies even at the same rank (440 and 640 at rank 44).

### How a match ends

| Ending | Processing called | `current_phase` |
| --- | --- | --- |
| Win | `BattleEndInColosseum.execute` → `end_phase` → `colosseum_battle_summarizer` | +2 |
| Escape | `BattleEndManager.end_phase` | Unchanged. The next time you apply, an opponent of the same rank is generated again |
| Loss | `check_character_death` → `GameOverManager` | Game over |

- The summary of a win is recorded in `output_data` under the name `guard_battle_summarizer`
- Lawfulness (`lawfulness`) goes up by 5 on a win and down by 10 on an escape ([§2.20](crime.md))

### Reward

There is a reward only for a win, and it is added to the player's money inside `end_phase`.
There is no entry fee, and no random numbers are used for the amount.

| `D` | Rank → amount (from the first match) |
|---|---|
| 32 | 16 → 133 / 23 → 154 / 30 → 177 / 37 → 244 |
| 60, 61 | 30 → 173 / 43 → 282, 44 → 288 / 58 → 359 / 71 → 426 / 85 → 452 / 97 → 454 |
| 69 | 34 → 211 / 50 → 317 / 65 → 393 / 80 → 450 / 96 → 452 / 111 → 454 |

- The formula for the amount is unconfirmed. The increase becomes small above rank 70
- Even at the same rank 30, the amount differs with `D` (173 and 177)
- Even if you lower the `data.rank` written into the facility, the amount is based on the rank before lowering. To change the amount, multiply it by a factor (for an example implementation, see `334_`)

<!-- ja-source: 0=da39a3ee5e 1:2.11=9d66847ae2 2=7329226a4d 3=e7258c7422 4=2d7bb0bb50 5=a905b3aac2 6=e785b9d6e9 7=7d8d1492ed 8=df4b65ca26 9=d33ddf2862 10=e4b463cd8a -->
