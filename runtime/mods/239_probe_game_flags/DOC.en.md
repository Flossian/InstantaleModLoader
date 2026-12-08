# `239_probe_game_flags`

Records the game's seven "in the middle of ..." flags (`in_battle` / `in_boss_battle` / `in_colosseum_battle` / `in_conversation` / `in_free_input` / `in_action_in_conversation` / `in_shopping`). It covers who sets and clears each flag (the caller chain and location every time the value changes), which game functions read it (once per reader, the first time), the values after loading and before saving, and rewrites that bypass the attribute. This is groundwork for checking whether the flags are cleared as their names suggest. Output goes to `out\game_flags.log` / `out\game_flags.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=59aa55e869 -->
