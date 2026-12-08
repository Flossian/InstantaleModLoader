# `409_fix_crafted_item_type`: Make food, drink and medicine that lack "Consume" on right-click usable

In the unmodded game, if you right-click food, drink, medicine or a potion, "Consume" (`消費`) may not appear, and you may be unable to use it.
This is because the generation AI for crafting and shop lineups sometimes gives food, drink and medicine the type "Consumable" (`消耗品`) (`consumable`), and "Consume" appears only for items of "healing item" (`回復アイテム`) (`healing_item`).
Most items of the same kind are healing items, and those can be used.

This MOD turns items whose type is consumable and whose subtype is food, drink, medicine, potion, herb or mushroom into healing items.
A scroll is not a healing item, so it stays a consumable.

- Items made from now on are fixed at the time they are made
- Items remaining in a save are fixed at the time they appear on the inventory screen or in the description field. Once an item is fixed, it stays a healing item from the next save on

A consumable has neither a heal amount (`回復`, Heal) nor a stamina cost (`疲労負荷`, Fatigue) written, so for an item that has neither, the same values as other healing items are attached through the game's calculation.
Because it is decided only by the subtype, items unrelated to healing, such as a smoke bomb or face powder, may also become healing items.
If `134_balance_item_effects` is also installed, it remakes the effects (food and drink restore stamina, medicine heals by a share of max HP, and so on).

| Setting | Meaning |
| --- | --- |
| Also fix items from old saves when opened (`古いセーブの品も開いたときに直す`) | Default ON. When OFF, only items made from now on are fixed |

## Troubleshooting

- Whether it was fixed: a `consumable -> healing_item` line appears in `out\crafted_item_type.log`
- "Consume" still does not appear on a crafted item: reopen the inventory screen (it is fixed when it appears on screen).
  An item that still does not get it has a subtype other than the 6 above (there should be no line in the log)
- It does not work when you use it: this MOD only makes "Consume" appear. For the effect, see `out\item_effects.log` of `134_balance_item_effects` (`consumed` / `refused`)

<!-- ja-source: 0=da39a3ee5e 1=d692048422 2=056c4bf264 -->
