# `407_npc_starting_equipment`: Give an NPC who joins the party starting equipment, just once

NPCs in the unmodded game have no equipment (all `equipments` of NPCs in a generated world are empty. `GAME.md` §2.31).
When an NPC joins the party, this MOD makes one weapon and one piece of armor that suit the person and gives them to them.
The items go into the NPC's belongings (`inventory`), and if `333_equipment_slots` is installed, into its equipment slots.

### Equipping

Equipping is the job of the equipment slots MOD (`333_`), and this MOD only calls the loader's integration API `equipment.equip` (`TECH.md` §3.3.6).
333 writes the position into the record by the same processing as when the equipment slots screen is opened, so the equipment does not come off even after loading.
If 333 is not installed, the items are only handed to the belongings and are not equipped.

This MOD does not write `equipments` itself because the game does not save a companion's `equipments` (`GAME.md` §2.13.3).
Even if it wrote them, they would work only for that session and come off on loading.
The unmodded game does not read NPC equipment.
The equipment handed out affects the battle numbers and the text to the referee only when there is a MOD that reads companions' equipment (`333_` and `319_` / `401_`).

## Flow

1. `InstantaleApp.add_party_member` is passed straight to the game. Only NPCs that were able to join are targeted
2. The person's 6 items (name, race, occupation, profile, personality, appearance) are copied, and a request is made to the LLM on a background worker
3. When the reply comes, on the main thread, items are passed one at a time to the game's own `generate_item_from_item_data` and made
4. The items that were made are handed to the integration API `equipment.equip` (333 puts them into the equipment slots), and the game's `save_game` is called
5. After `save_game` has gone through, a record of "which kinds were given to this NPC" is written to `state\`

While waiting for the LLM, the game is not stopped. No waiting display is shown either.

### Items already in the belongings

If the NPC already has an item of a kind not yet given (weapon, armor) in their belongings, it is equipped without making one, and counts as given.
To the LLM, only the kinds they do not have are requested.
For each kind, the first item in the belongings is used.

The game keeps the data of people in a town generated during play as the same object in the data written out to `world_data.json` and in the save. The belongings of a companion hired in the session in which you arrived at that town go into `world_data.json` too (`GAME.md` §2.32; they do not with `152_fix_small_bugs`).
If you remake the protagonist in the same world, the items given in the previous playthrough remain unequipped in that NPC's belongings.
If new ones were made, both old and new items would remain, so the items they have are used.

### Joining is not stopped

The game's caller proceeds, right after `add_party_member` returns, on the assumption that the party has changed, and saves as it is.
If joining were delayed until the equipment is finished, a save in the meantime would not include the new companion.
A state where only the hiring fee is paid and there is no companion would remain if the game crashed before saving.
So joining is passed through as the game does it, and the equipment is given afterward.

### The record is finalized after the save goes through

The record is written inside the wrapper of `save_game`, after the game's save goes through.
If the save fails, it is not written, and is written together at the next save.
On a load and on starting anew (`World.__init__`), records that were not saved and jobs waiting on the LLM are discarded.
This is so as not to create a state where the item is not in the save but only the record remains, and from then on that NPC is never given equipment.

## What is requested from the LLM

| Element | How it is used |
| --- | --- |
| `item_type` | `weapon` / `wearable`. Only the requested kind is accepted |
| `item_name` | The item name in Japanese |
| `description` | The description in Japanese. It appears as it is in the game's description field |
| `item_sub_type` | The subtype. The prompt shows a list to choose from |
| `rarity` | `common` to `mythic`. If out of range, `common` |
| `item_appearance` | One short sentence in English. A clue the game uses to choose the image |

The subtype values are the same set as the game's own lineup generation schema (the same as `312_`).

- Weapon: `small` / `medium` / `long` / `large` / `throwable`
- Armor: `headgear` / `body_armor` / `legwear` / `gauntlets` / `shield` / `accessory` / `clothing`

For weapons, the game adds `_weapon` to the subtype to make the item's kind (`item_detail`).
If you pass `medium_weapon`, it becomes `medium_weapon_weapon`, the image embedding is not found, and generation crashes (`VERIFICATION.md` §3.76).
Even if the LLM returns the spelling `medium_weapon`, it is accepted with `_weapon` removed.
For a subtype not in the list, a weapon becomes `medium` and armor becomes `body_armor`.
When generation crashes with the chosen subtype, it is made again just once with the same default subtype.

The value tier (`value`) is not left to the LLM.
From the NPC's `difficulty_level` and `experience_level`, `max(difficulty, level - 5)` is used, clamped to 1 to 70.
A weapon's attack power is decided from this tier (`GAME.md` §2.13.2).

## Conditions for regarding it as done

- When both a weapon and armor have been given, it counts as done. From then on, even if they leave and rejoin, or have let go of the items given, none are made
- An item that the equipment slots refused (no free part) also counts as given, because it was handed to the belongings
- If only one could be made, only the missing kind is requested again from the LLM, up to 2 times
- If it is still missing, only the kinds that were given are left in the record. When they rejoin, only the missing kind is made
- A kind they already wear at the time of joining is not made. If the equipment slots MOD answers, that is used; if it is absent, `equipments` is looked at
- It is not given to an NPC who left while waiting for the LLM

## Situations that are not targeted

- Joining while the game rebuilds the roster during a save load. Existing companions are not treated as having joined again
- A situation where the world cannot be read yet (in the middle of generating a new world)
- A path that writes directly to the party roster and does not go through `add_party_member`

## state

The folder is `state\npc_starting_equipment\`. There is one file per playthrough (world x protagonist), and its content is only this record.
When you start a new protagonist in the same world, the previous protagonist's record moves to `state\_retired\`.
Even if you remake with the same name, an NPC who became a companion is given starting equipment again (if items from the previous playthrough remain in the belongings, they are equipped. See "Items already in the belongings" above).
`given` is the kinds given, and `generated` is whether both were given.

```json
{
 "npcs": {
  "<npc_id>": {"generated": true, "given": ["weapon", "wearable"]}
 }
}
```

`{"generated": true}` with no `given` is a record from an earlier version, and is read as both having been given.

## Log

In `out\npc_starting_equipment.log`, it leaves one entry each for requested, given, and wrote the record after the save.
`-> equipped` on a given line means it went into the equipment slots, `-> inventory` means the equipment slots MOD is absent, and anything else is the reason the equipment slots refused.
A generation failure appears in `out\modloader.log` as `generate_item_from_item_data failed (<種類> / <細分>)` (`<kind> / <subtype>`).

## Tests

`python tools\tests\test_npc_starting_equipment.py`.
With a fake app, LLM and equipment slots, it runs through joining, saving and finalizing the record, and the scenes of loading, leaving, shortage and already wearing.
The answer of `equip` on the 333 side is in step 5 of `tools\tests\test_equipment_slots.py`.
In the real game, it was checked up to joining, the LLM's reply, the item images, saving of belongings and equipping to the equipment slots (it goes in without opening the equipment slots screen, and remains after a restart).
If you fought after a load without opening the equipment slots screen, that companion's equipment was not counted in the battle numbers (a bug of `333_`. It has not been checked in the real game since the fix. `VERIFICATION.md` §3.77).

<!-- ja-source: 0=da39a3ee5e 1=a898b2bf6d 2=7b41b14693 3=af38729126 4=5bb9325bde 5=9675f1f4b3 6=02f19fd521 7=e40c92e0e6 8=b963bdc574 9=6f622bc515 10=576b944104 11=b41a63e49f 12=19aa6191ce -->
