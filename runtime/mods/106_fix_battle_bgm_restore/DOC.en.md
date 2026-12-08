# `106_fix_battle_bgm_restore`: Fix the music not returning after battle

Fixes the battle BGM continuing to play after you enter a battle from a conversation.
It also stops tracks that are still playing on top of each other when it is injected.

| Setting | Meaning |
|---|---|
| Delay before restoring the music (sec) | Default 2.5 |

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The music now returns after a battle, so this MOD is no longer needed.

## When something goes wrong

| Symptom | What to do |
|---|---|
| Sounds overlap, the battle BGM keeps playing after a battle, or the music does not stop even after returning to the title | Inject again. The accumulated tracks are fixed along with it. If the MOD is not installed, the only option is to restart the game |

<!-- ja-source: 0=da39a3ee5e 1=69e4b3ecc4 2=0322afe1db -->
