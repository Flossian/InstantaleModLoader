# `235_probe_sound_effects`

Records sound effects. It hooks the exits that play sound (`SoundManager.play_sound` / `play_sound_from_src`) and, each time one plays, leaves the sound's name, whether it played inside an equipment entry point or a single battle move, and the calling MOD and the game-side caller. Used to confirm that `333_equipment_slots` was playing the equipment sound repeatedly, and settled (GAME.md §2.11, "Sound effects"). The output is `out\sound_effects.log` / `out\sound_effects.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=ec4d060694 -->
