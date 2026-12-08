# `236_probe_enemy_stats`

Records where the strength of enemies and allies comes from. This is groundwork for rebuilding `319_battle_tactics` around HP, attack, and defense. It keeps how enemy ability scores are generated (`kind: gen`), the values of everyone at the start of a battle (`kind: start`), and the judgment and raw score of each action (`kind: act`). When the setting "trial raw-score rolls" (default OFF) is ON, it calls only the game's raw-score function at the start of a battle and records the raw score against each opponent (`kind: dry`; the random state is restored before and after, and it stops if HP or a status ailment changes). Outcome: GAME.md §2.10.4. Output goes to `out\enemy_stats.log` / `out\enemy_stats.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=87882e72cd -->
