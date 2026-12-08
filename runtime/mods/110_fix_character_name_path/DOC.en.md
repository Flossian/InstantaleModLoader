# `110_fix_character_name_path`: Fix NPC images not being made because of the name

When a name contained characters that cannot be used in file names, such as `"`,
portraits and other images were silently never made, with no error.
This MOD fixes that by replacing those characters in the name with full-width ones (the display looks almost the same).
It also fixes NPCs that are already in the world.
The names it rewrote are recorded in `out\character_name.log`.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The game now fixes names itself.
> This MOD rewrites the name itself and leaves it in the save, so if you keep it installed,
> it would also change names that do not need fixing.

## When something goes wrong

| Symptom | What to do |
|---|---|
| Only a particular NPC has no portrait or image | Inject again. If the name was the cause, it is fixed, and the image is generated the next time one is made (in a conversation or a battle) |

<!-- ja-source: 0=da39a3ee5e 1=d2c753d3fe 2=484a10d5ad -->
