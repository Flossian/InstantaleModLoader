# `402_party_inventory_transfer`: Transfer items with your companions

The unmodded game has no way to hand items to the companions traveling with you.
Weapons and potions you pick up stay with the player, and the only way to hand them over is free input.
An item handed over through free input is not guaranteed to come back.

With this MOD installed, only in a conversation with a current party member
a `<Transfer Items>` (`＜アイテムの受け渡し＞`) choice is added (right before "Finish Conversation" (`会話を終了する`)).
When you press it, a two-pane screen like the shop's trade screen opens. The left is you and the right is that companion,
and if you drag an item it moves in either direction, and is saved.

If `415_party_status_outfits` and `333_equipment_slots` are installed, "Inventory" on the companion status screen opens the same screen without starting a conversation.

If `333_equipment_slots` is installed, you can right-click a weapon or armor piece on the right (the companion's side)
and put it into that companion's equipment slots (next section).
If it is not installed, it is only a transfer, and no equip button appears.

## The "Equip" button appears only when the equipment slots MOD is present

If `333_equipment_slots` is installed, when you right-click a weapon or armor piece on the companion's side of the transfer screen, one "Equip" (`装備`)
(or "Unequip" (`外す`) if it is equipped) appears at the position you pressed. It looks the same as the game's popup buttons (75×37, white text on a 70% black ground,
with bright edges at the top and right). If you touch outside, it disappears.
When you press it, the item is moved into that companion's equipment slots through the loader's integration API (`equipment.toggle`) (for "Unequip", it goes back to the inventory).
The contents of the equipment slots are carried in the saved data of `333_equipment_slots` and persist across loads,
and are read by `401_battle_character_context` (which passes the battle referee a text saying "what this companion has equipped")
and, when `319_battle_tactics` is installed, by the battle numbers (added on top of the companion's blow and defense. `TECH.md` §3.3.5).

If `333_equipment_slots` is not installed, this button does not appear.
In the unmodded game, equipping NPCs does not exist (there is an official answer that NPCs do not refer to weapons.
See the DOC of `319_battle_tactics`), and the game does not save a companion's `equipments`.
Even if `equipments` of a companion were written where the equipment slots MOD is absent, it would vanish at the next load, so it is a transfer only.

A companion's `equipments` is written by the equipment slots MOD.
Even when dragging in a transfer, for items of an owner that the integration API (`equipment.equipped`) returns, it neither releases the game's equip state nor deletes the reference
(one `left to the equipment slots` line remains in the log).
When the equipment slots MOD cannot answer on the spot (the integration API returns None), it writes nothing and leaves one `npc equipment not changed` line in the log.

The game does not show a popup for items on the companion's side
(it only creates an `ItemPopupMenu` and does not put it on the screen. The same handling as shop items),
so the MOD shows one button of its own at the position you right-clicked.
When it does not appear, one `npc equipment button skipped` line remains in `out\party_inventory_transfer.log`
(`no equipment slots mod declares equipment.toggle` when the equipment slots MOD is absent).

## How it works

- The choice in a conversation appears only when the conversation partner is a current party member.
  It does not appear for other people, or former companions after parting ways
- The transfer screen borrows the game's own trade UI under the scene name `party_transfer`.
  The heading "Inventory" (`所持品`) on the right side is redrawn with the companion's name
- When you move things by dragging, the item entities, item ids and the owner's record are synchronized,
  and after a short wait, they are saved with the game's own `save_game`. When you move things in succession,
  only the last one runs a save
- If you hand over an item that is equipped, the equipment is taken off automatically.
  The way of taking it off calls the game's own unequip processing (`Item.unequip`),
  so the display of the equipment slots is cleaned up together (if only the equipment record were fixed,
  the "Equipped" display would remain, and trying to take it off from there would crash the whole game)
- As a safeguard, an "Unequip" operation that disagrees with the equipment record is not passed to the game,
  and is logged in one line and ignored. The game always crashes in that situation
- "Equip / Unequip" appears only when the equipment slots MOD is installed, and moves the item into that companion's equipment slots (previous section)
- Even if you return to the title and load again, the choice is restored if you are in a conversation
- When you close the screen, you return to the choices from before it was opened (the conversation choices if you opened it from a conversation).
  When the game closes the trade screen, it restores the choices that were set aside before the trade started,
  so right before opening the screen, the current conversation's choices are put into that set-aside.
  If they were not, the choices of a shop you opened earlier (such as "Upgrade Gear" at the blacksmith) would come back,
  and only the in-conversation flag would remain. If you then leave the facility with "Leave" (`出る`), the flag does not go down until you next finish a conversation,
  and MODs that look at the flag (such as the Town Office's "Build a facility (invest)" (`施設の建設（出資）`) of `331_facility_investment`) stop working

## When you remove it

Even if you remove the MOD, the items already transferred stay in the other party's inventory (this is the proper form of the save, so it is harmless).
The handling of items put into the equipment slots follows "When you remove it" in the DOC of `333_equipment_slots`.

## Troubleshooting

| Symptom | What to look at |
| --- | --- |
| The choice does not appear | Check that the conversation partner is a current party member. If it does not appear even for a companion, check whether `out\party_inventory_transfer.log` has an `offering` line |
| After closing the screen, you returned to a screen that is not a conversation | The `closed the window:` line in `out\party_inventory_transfer.log` keeps the choices after closing. If there is no `ConversationEndManager`, the return failed. Do not leave it as it is; talk to someone and end with "Finish Conversation", and the in-conversation flag goes down |
| You feel you moved something but it was not saved | If `transfer synced` and `save_game complete` appear side by side in `out\party_inventory_transfer.log`, the save is running. `WARN save skipped` means the moved item was lost track of |
| You handed it over while it was equipped and the equipment remained | In v18 it comes off together with the game's unequip processing. If it did not come off, report with `out\party_inventory_transfer.log` attached |
| `stale unequip ignored` appeared | A record that an unequip operation sent from an old "Equipped" display was ignored. Passing it through would crash the game. If it is frequent, it is material for a report |
| The "Equip" button is not visible | It does not appear unless `333_equipment_slots` is installed. If it is installed and you still do not see it, it remains unconfirmed whether, when you right-click at the upper right or the top edge of the screen, it can come out outside the frame of the game's popup. If it appears when you change the position, that report is material |
| You want to record how equipment actually behaves | In debug mode, enable `223_probe_party_equipment`, and the popup and the contents of the equipment slots are recorded in `out\party_equipment_probe.log` |

<!-- ja-source: 0=da39a3ee5e 1=5eb56ac108 2=4f0b4809b6 3=753d70fd34 4=2b514822ba 5=fb1c961fc5 -->
