# `226_probe_item_consume`

Records what affects whom and by how much when a healing item is used. Targets are the item that was pressed and the actual value of `usable`, HP, stamina, cap, `status`, the item count and the text added before and after use, and the correspondence table of the pure functions that compute the healing amount. Material for `134_balance_item_effects` to decide whether to call the game's own function or write everything (the result is in GAME.md §2.13.2). The output is `out\item_consume.log` / `out\item_consume.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=f2f678ef58 -->
