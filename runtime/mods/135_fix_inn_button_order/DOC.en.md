# `135_fix_inn_button_order`: Put the inn's choices in the same order as other facilities

Only at inns does the game put `Leave` (`出る`) first (`Leave / Stay (N months) / Talk`).
At shops, dojos and the town office, the facility's own action comes first (`Trade / Leave / Talk`),
so this MOD moves the inn's `Stay` (`宿泊する`) in front of `Leave` to match other facilities.
The order is the same even with no MOD installed, so the cause is on the game's side (GAME.md §2.2).
The cause was measured with `232_probe_facility_choices`. A facility's `choices` is a dict in insertion order,
and an inn has only `Leave` in it. The game builds the buttons in that order, then adds the inn's `Stay` after them, and finally adds `Talk`.
A shop's `Trade` is in `choices` ahead of `Leave`, so it comes out first. Only at an inn is the action outside `choices`.

It only reorders `app.buttons` just before drawing, and does not change the contents of the choices.
If `Stay` is already in front of `Leave`, it does nothing.
It tells them apart not by wording but by the spec's class name (`DisplayVacationChoice` and `MovePhaseManager`).
The record is `out\inn_button_order.log` (only when it moved something; it does not write the same order twice).

At your own inn from `331_facility_investment`, the game's `Stay` is hidden and
`Stay for free` (`無料で泊まる`) is shown in its place (the loader's `modfacility`).
That moves first, so `Stay for free` also comes out first.

When `340_shop_lineup` adds `Trade` to an inn, the game builds `Trade / Leave / Stay / Talk`.
This MOD moves `Stay` in front of `Leave`, giving `Trade / Stay / Leave / Talk`.

## When something goes wrong

| Symptom | What to do |
|---|---|
| The order does not change | Look for a `reordered:` line in `out\inn_button_order.log`. If there is none, it is a screen where the `Leave` spec is not `MovePhaseManager` (such as an order baked in right after loading). Leave once and enter again |
| The order changed at something other than an inn | Only inns should show `DisplayVacationChoice`. Check the spec of the facility that changed with `reordered:` in `out\inn_button_order.log` |

<!-- ja-source: 0=da39a3ee5e 1=6e71614499 2=0db3838464 -->
