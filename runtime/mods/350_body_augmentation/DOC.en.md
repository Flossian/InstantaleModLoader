# `350_body_augmentation`: Body augmentation: build materials into your body

At a medical facility, you build items from your inventory that are suited to the body into your body.
The augmentations you build in affect your ability scores and battle, and you can check them at any time from the MOD button at the lower left of the screen.
Only the protagonist is a target.

## Flow

1. Collect materials and parts usable on the body from shops, loot and crafting
2. When you press "Body Augmentation" (`人体改造`) at a medical facility, the screen opens and the doctor appraises your inventory (one LLM request per 10 items. There is no fee)
3. Only the items that suit the body are lined up under "Candidates" (`持ち物の候補`) in the lower row (items you are wearing are not listed)
4. When you choose an item, it shows the part it goes into, the name of the augmentation, the ability scores that rise, the costs, the fee, the days in hospital and the chance of failure
5. When you press "Undergo procedure" (`施術を受ける`), you pay the fee, the calendar advances by the days in hospital, and the item goes into your body

What suits the body is items that can be used as a part of the body, such as parts of living creatures, materials that become tissue, stones and crystals that can be implanted, and liquids that go into the body, along with parts made to be attached to the body.
Items finished for another use, such as accessories, tools, weapons, books and food, do not suit it.
For the materials of such items, make them into parts such as prosthetic arms by crafting, and then bring them in.
Below the candidates field, the number of items being appraised and the number that are unsuitable are shown.

An item with the same name and description gets the same result from then on, without appraisal.
When you open the screen only to look, no appraisal is requested.

## Parts and slots

The parts are the same 6 as for injuries (head, arms, legs, mind, body, organs), and each part holds one.
To put something in a part that is full, remove what is there first.

## Amount of effects

The ability scores that rise are two, a main and a sub, and the amounts are decided by the item's rarity and the method of the procedure (main / sub).

| Procedure | common | rare | magical | epic | legendary | mythic |
|---|---|---|---|---|---|---|
| Legal | +1 / none | +1 / +1 | +2 / +1 | +2 / +2 | +3 / +2 | +3 / +3 |
| Overlimit (`限界施術`) | +2 / +1 | +2 / +2 | +3 / +2 | +3 / +3 | +4 / +3 | +4 / +4 |
| Restricted item (`禁制のアイテム`) | +2 / +2 | +3 / +2 | +3 / +3 | +4 / +3 | +4 / +4 | +4 / +4 |

- The doctor chooses the ability scores that rise from among the 6 ability scores, based on how the item is made. Even for the same part, the ability scores that rise differ by item
- A material that has not been worked on (Raw) has its amount lowered by one tier in a legal procedure, and it fails more easily

## Costs

There are two kinds of costs.
A legal augmentation carries one or the other, and an illegal augmentation (overlimit or restricted item) carries both.
Which one a legal augmentation carries is decided by the appraisal, and it is shown on the screen before the procedure.

The ability score cost lowers one ability score.
The doctor chooses the ability score that is lowered, based on how the item is made, and it is never the same as the one that rises.
The amount is decided randomly at the procedure, and the appraisal shows it as a range.

| Procedure | common to magical | epic and above |
|---|---|---|
| Legal | 0 to −1 | −1 to −2 |
| Illegal | −1 to −3 | −2 to −4 |

For the battle cost, the doctor chooses the one of the following 4 that suits the item.

| Cost | Content | Legal | Illegal, common to magical | Illegal, epic and above |
|---|---|---|---|---|
| Fragile (`脆さ`) | Damage taken increases | 5% | 10% | 15% |
| Falter (`隙`) | Your attack may miss | 2% | 3% | 5% |
| Slow Mend (`回復阻害`) | Healing received decreases | 15% | 30% | 45% |
| Backlash (`反動`) | You lose a share of max HP after battle | 5% | 10% | 15% |

The costs of multiple augmentations add together (Falter stops at 20%, Backlash at 50% and Fragile at 100%).
With Falter, when the hand misses, that hand's whole attack whiffs.

A special effect that opposes the cost is not attached to the same augmentation.
Fragile opposes Ward, Last Stand and Sync, and Slow Mend opposes Regen and Lifesteal, and when it would be such a pair, the cost is changed to Backlash.
Ward and Fragile that come from different parts cancel each other out, and only the difference remains on the larger side.

## Special effects

An item of epic or above carries one special effect (the rarity that carries one can be changed in the settings).
The doctor chooses from the candidates for each part the one that suits the item.

| Part | Candidates |
|---|---|
| Head | Critical, Resist, Painblock, Sync |
| Arms | Pierce, Lifesteal, Venom, Sync |
| Legs | Nimble, Last Stand, Sync |
| Body | Ward, Thorns, Self-repair, Sync |
| Organs | Regen, Endure, Self-repair, Sync |
| Mind | Resist, Painblock, Sync |

- Critical (`会心`): a hit may land one tier stronger
- Lifesteal (`吸収`): heals a share of the damage dealt
- Pierce (`貫通`): reduces the enemy's defense
- Venom (`毒`): may poison the enemy you hit (cuts 4% of max HP each turn)
- Nimble (`軽業`): may dodge an enemy's blow
- Resist (`耐性`): may block status ailments
- Ward (`軽減`): damage taken is reduced
- Last Stand (`火事場`): while HP is at or below 30%, damage taken is reduced
- Thorns (`棘`): returns a share of the damage taken to the attacker
- Regen (`再生`): heals a share of max HP every turn
- Endure (`不屈`): may survive a fatal blow with 1 HP (once per battle)
- Painblock (`痛覚遮断`): restores 50 to 100% of the ability scores lowered by injuries (the injuries themselves remain).
  Because you do not feel pain, for each cycle the injury of a part that is Injured (injury 10 or more) increases by 1 (Wounds reopen)
- Sync (`同調`): for each part that has an augmentation, damage taken is reduced by 1 to 3%. When all 6 parts are filled, all ability scores get +1
- Self-repair (`自己修復`): for each cycle, the injuries of all parts recover by 1 to 2 (it does not work on injuries that treatment cannot heal)

## Cycles

Erosion, Wounds reopen and Self-repair move injuries in cycles of 10 days.
The cycle is counted for each augmentation, from the day it was built in.
When you finish a quest, 5 cycles advance on the spot, whether you succeeded or failed (because the date does not advance during a quest).
Per quest, Erosion is +5 to +10, Wounds reopen is +5, and Self-repair is −5 to −10.
A quest whose end moves you to another land advances by the days of the travel, so the 5 cycles are not added.
Within the same cycle, they act in the order Erosion, Wounds reopen, Self-repair.

## A lost part

A part with injury of 100 or more cannot be healed by treatment.
When a procedure at a medical facility is applied to that part, the injury returns to 0.
Even if you remove the augmentation later, the part stays healed.

## Fee, hospital stay and failure

- The fee is 200 x the rarity multiplier (1, 2, 3, 5, 8, 12) + the item's value x 20
- The hospital stay is 7 days for common up to 45 days for mythic
- The chance of failure is 3% for a surgical part, 8% for a processed item and 15% for a raw item, plus 0 to 6% by rarity.
  It falls 0.5% for each point the average of CON and WIS is above 11, and rises if it is lower (it does not fall below 1%)
- On failure, that part takes injury +30, and you lose the item.
  Ability scores drop according to the injured part (arms: STR and DEX, legs: CON and DEX, body: STR and CON, head: INT and CHA, organs: CON, mind: INT and WIS).
  The injury can be healed at a medical facility, but once the total reaches 100 or more it cannot be healed by treatment

## Removal

On the screen at a medical facility or the underworld office, choose the augmentation on a part's card and press "Remove" (`取り外す`).
The fee and days are half of the procedure.
The removed item returns to your inventory (you can also set it not to return in the settings).
When returning the item, you cannot remove it if there is no room in your inventory.

## Illegal augmentations

Whether something is illegal is decided by the item and the method of the procedure.
It is not decided by the place.

- Restricted item: an item that is dangerous in itself, such as military weapons and combat parts, products of forbidden arts, curses, parasites and strong poisons.
  Whether it is restricted is decided by the appraisal, and the candidate's card shows "Restricted" (`禁制`). It cannot be handled at a medical facility
- Overlimit procedure: builds in a regular item with the safety limit removed

You can undergo them on the same screen from "Illegal Augmentation" (`違法の改造`) at the underworld office.
At the underworld office, when you choose a regular item, two buttons, "Standard" (`通常施術`) and "Overlimit" (`限界施術`), are lined up, and you undergo whichever you press.
A standard procedure is a legal augmentation even when undergone at the underworld office, and the amounts, fee, days and chance of failure are the same as at a medical facility.
A restricted item does not let you choose the method.

An illegal augmentation brings the following.

- The amounts are higher (the table above). They do not go down even for a raw item
- One special effect is attached, regardless of rarity
- Arms and legs get "Rampage" (`暴走`). It gives Critical 25 to 50%, and every time you defeat an enemy, that part's injury increases by 1
- Other parts get "Erosion" (`侵食`). The ability score that rises increases by a further 1 to 2, and for each cycle that part's injury increases by 1 to 2
- The injury that increases through Rampage, Erosion and Wounds reopen stops at 99 (it can be healed by treatment). Even if you remove it, the accumulated injury remains
- Both the ability score cost and the battle cost are attached, and they are heavier than legal ones (the table above)
- The hospital stay is 2 to 6 days, and the fee is 1.5 times the legal one
- The chance of failure is 30% (it falls with CON and WIS, but not below 10%). On failure that part takes injury +60, and you lose the item
- You can stack a second one on a part that already has an augmentation. The chance of failure goes up by 15%, and on failure the earlier augmentation also breaks

If you receive treatment, a procedure or a removal at a medical facility while you have an illegal augmentation, the doctor notices and reports it.
It is the same when you remove a legal augmentation while another part has an illegal one.
Each time, your lawfulness in that land drops by 15 (it is 10 normally, and below 0 you are wanted).
If you remove it at the underworld office, it is not discovered.
It is also not discovered when you were refused treatment because you lacked the money.

## Screen

Open it from "Body Augmentation" in the list of MOD buttons at the lower left of the screen.
Outside a facility it is view only, and you can install and remove only at a medical facility and the underworld office.

- The figure in the center distinguishes by color the parts with an augmentation, the parts with an illegal augmentation and the parts with an injury. When you choose a candidate, the part it goes into is outlined in white
- The item images (candidates, built-in augmentations and the details field) are outlined in the rarity color, the same as in the game's inventory. A restricted item has a red frame over that (the chosen candidate has a light blue frame)
- The name of an installed illegal augmentation (overlimit or restricted) is shown in red
- Inside the procedure button are the success rate, the fee and days in hospital, and the injury on failure (the Remove button shows the fee and days). Money and location are shown next to the screen's title
- The cards on the left and right are the augmentations for each part. When you choose one, details appear below. A card's effects are limited to two lines, and the rest becomes "…". In a narrow window such as 4:3, a card shows only the name. When you hover over it, the explanation of the augmentation, all the effects and costs, and the name and description of the original item appear in a window
- Next to a part name on a card is shown when the injury moves and by how much (for Erosion, Wounds reopen and Self-repair, the days until the next cycle and the amount for one quest; for Rampage, per enemy defeated). A part with an injury shows Injured on the right
- When you hover over a candidate, the name, description, effects and costs of the augmentation, and the name and description of the original item, appear in a window, in the same order as the details field below
- The lower right is the total effects of all the augmentations (Rampage, Erosion and Wounds reopen are shown on the cards, so they do not appear here)

## Look

There are 3 looks: mechanical, magical and neutral.
When you first open the screen in that world, the LLM chooses from the world's overview, and also decides the screen's title and the word for illegal (once per world).
The chosen look and words can be decided again with "Look" (`見た目の種類`), the screen's title and the word for illegal in the settings, and can be changed for each world with the bundled "Per World" settings.

## The medical facility's shelves

If a shop lineup MOD (`340_shop_lineup` or `312_shop_restock`) is installed, when the medical facility's lineup is made, a request is made to also put out a few materials and parts for building into the body.
If neither is installed, the shelves do not change.
The request is not made for shelves made by the world's bulk generation (because the look of that world has not been decided yet).

## Conversation with a facility owner

The owners of the medical facility and the underworld office know that they take on procedures and removals at their own facility.
The owner of the medical facility does not handle illegal augmentations and thinks they would report them if they found one (they do not report when the drop in lawfulness is set to 0).
The owner of the underworld office takes on illegal augmentations too, and thinks they would not report to the officials.
If you ask for a procedure, they do not perform it in the conversation, and instead direct you to apply from the buttons at the owner's facility.
You are recognized as the owner only at that owner's facility in the land where you currently are.

## Settings

You can change the fee, days, chance of failure, drop in lawfulness, whether removed items are returned, and whether to have the medical facility's shelves stocked.
The per-world settings are in `state\body_augmentation\<世界>.json` (`<world>`) (only the items that differ from the all-worlds settings).

## Saved data

- Installed augmentations: `state\body_augmentation_play\<世界>×<主人公>.json` (`<world>×<protagonist>`)
- Appraisals and the world setting judgment: `state\body_augmentation_world\<世界>.json` (`<world>`)

The augmentations themselves are not written to the save.
Each time of a procedure, failure or removal, one line `〈施術の記録〉` (a procedure record) is left in the life record.
To erase all the augmentations, delete that playthrough's file.

<!-- ja-source: 0=da39a3ee5e 1=ffcf173dc9 2=3791d1643e 3=a935bece33 4=8fd1e8710e 5=1529cfade7 6=633f1e9966 7=b35c29104b 8=1de2606dfd 9=0cb5d184a8 10=6c07da3c11 11=5ea562d70e 12=b721f63af0 13=2989abc64a 14=d8573061f4 15=623faa2ffb 16=0dded85c79 17=c77d461936 -->
