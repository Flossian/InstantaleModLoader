# `107_fix_battle_flag_stuck`: Clear the "in progress" flags left after battles and trades

Sometimes the "in battle" flag is not cleared even after a battle ends, and the leftover flag affects the next scene. This MOD clears leftover flags at the end of a battle and right after a load. For a save made in the middle of a battle, it leaves the flags alone only when you return to the battle screen after the load (when you land on a location screen, it also cleans up the enemies left behind with the flag).

The most serious symptom occurs when you retreat from the colosseum. After a retreat, the "fighting in the colosseum" flag remains, and at the end of the next battle the game sees that flag and picks the colosseum cleanup. You are not standing in the colosseum, so the process stops halfway and the screen stays on the waiting display (`...`).

The game itself fixed the `in_battle` flag (the "in battle" flag) in main_024, so this MOD normally does nothing for it. The game has not fixed the colosseum flag, so this MOD clears it.

When the referee also defeats the enemies on a flee action, the game ends the match as a win rather than an escape.
Those who fled (the protagonist too) are removed from the list by the flee action and left in storage, and the win ending does not put them back, so the protagonist disappears from the screen.
At the end of a battle and right after a load, this MOD puts those left in storage back in the list.

Opening the trade screen sets the "trading" flag, and the game clears it neither when you close the screen nor when you leave the shop.
The flag is also kept in the save, so in a world where you have traded even once, it stays set forever.
The game itself does not use this flag, but a MOD that varies its choices by looking at the flag stops showing its choices forever after you have visited a shop.
This MOD clears the flag when the screen is closed and right after a load.

## When something goes wrong

| Symptom | What to do |
| --- | --- |
| After retreating from the colosseum, the next battle does not end (stays at `...`) | Inject again. It is fixed from the next battle. For a scene that has already stopped, reload the save |
| Loading starts with the battle BGM | Inject again. It is fixed at the moment of loading |
| NPCs stopped talking to you after you fought once | Same as above (same cause) |
| You fled but it counted as a win, and the protagonist disappeared from the screen | Inject again and reload the save. The protagonist returns to the list at the moment of loading |
| After visiting a shop, another MOD's choices stopped appearing | Inject again. The flag is cleared at the moment of injection |

<!-- ja-source: 0=da39a3ee5e 1=8ec736d054 2=d66431cc7f -->
