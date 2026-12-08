# `222_probe_battle_mechanics`

Records how the numbers in battle are made. Where the referee LLM's vocabulary (power, buffs, debuffs, status conditions. GAME.md §2.10.1) becomes numbers, it leaves, one line per move, `battle_action`, the damage and defense calculation of that move (with the caller) and the diff of everyone's attributes. The grid that records the attack-versus-defense curve has been completed, so it does not run by default (`GRID_REPEATS`). Groundwork for a MOD that rebuilds battles

<!-- ja-source: 0=da39a3ee5e 1=847974976d -->
