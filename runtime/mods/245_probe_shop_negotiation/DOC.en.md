# `245_probe_shop_negotiation`

Records where the agreed price is written on an item and how long it stays when the player haggles on the shop trade screen. It keeps the text sent to `shopping_negotiator` and the returned `player_attempt`, plus the `買価` (Buy Price) / `売価` (Sell Price) of the shop and held items and the money that changed around `ShoppingNegotiateManager`. A haggled item is followed by id afterwards. If the price changes after the list is redrawn, the item detail is shown, a trade happens, the game is reattached, a save is made, or the screen is closed, it is written together with the MODs that currently set prices through the loader. This is groundwork for isolating the report that haggling has no effect once a price MOD is installed. Output goes to `out\shop_negotiation.log` / `out\shop_negotiation.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=0fec9b1474 -->
