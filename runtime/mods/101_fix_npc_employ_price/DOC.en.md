# `101_fix_npc_employ_price`: Fix the crash when hiring an NPC

Prevents `KeyError: 80`, which occurs when you try to hire certain NPCs,
by routing the value through the game's own "clamp a value into a set range" function.

> Disabled because the game merged this in main_024.
> It is loaded only in debug mode (README, "Debug mode").
> The game now rounds the value itself, so this MOD is no longer needed.

<!-- ja-source: 0=da39a3ee5e 1=8032ed9361 -->
