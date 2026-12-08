# `102_fix_prompt_dedup`: Fold duplicates in the text sent to the LLM

Merges identical duplicated blocks in the text the game sends to the LLM into one, which curbs prompt bloat.
Together with `103` and `105`, it cuts about 73%.
Slow or broken responses in long play sessions improve.

> Disabled because the game merged this in main_023.
> It is loaded only in debug mode (README, "Debug mode").
> The game no longer sends the same message repeatedly, so this MOD is no longer needed.

<!-- ja-source: 0=da39a3ee5e 1=770330c41a -->
