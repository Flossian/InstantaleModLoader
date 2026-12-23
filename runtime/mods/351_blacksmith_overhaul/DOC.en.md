# `351_blacksmith_overhaul`: Blacksmith overhaul

"Upgrade Gear" (`装備の強化を`) in a conversation with the blacksmith's owner opens the "Forge" (`鍛冶場`) screen instead of the unmodded upgrade screen.
The same screen opens when you ask for an upgrade in the conversation and the owner agrees.

| Panel | Content |
| --- | --- |
| Left | A grid of your inventory. When you press an item, its name, count and description appear below. An item with a "Material" tag at its upper left is a material. Items that can be placed neither on the anvil nor in the material tray are shown dark |
| Center | The anvil on which you place the item, the material tray on its left, and the upgrade level on its right. Below, the 3 ways to forge and the range of the result |
| Right | The blacksmith owner (skill, specialty, the highest level they can forge, next discount), the expected result, and the items forged at this shop |

When you carry a weapon or armor from your inventory to the anvil, it is placed there (the item on the anvil has a gold frame).
When you carry a material to the tray, it goes in (a material that has been put in has a light blue frame, both on the inventory side and in the tray).
When you carry an item on the anvil or in the tray out of it, it comes off.
While you are carrying something, the frames of the places where it can be placed glow.

The expected result shows the numbers of the way to forge that the mouse is over (when none is hovered, Normal is shown).
Numbers that go up are green, and numbers that go down are red.

When you press "Upgrade" (`強化する`), the strike strip appears.
The mark on the strip moves, so press anywhere on the screen (the "Strike" (`打つ`) button on the left also works) to stop it 3 times.
At the position where you stop it, the mark pauses for a moment, then starts moving again.
The closer to the center you stop it, the nearer to the top of the range the result lands.
If you choose "Let the smith strike" (`お任せで打つ`), the rest fall in the middle of the range.
When you press "Let the smith strike" at the right of the strip of ways to forge, Normal is finished by the smith, without showing the strip.
As long as you have not struck even once, you can go back to the forge with "Choose again" (`鍛え方を選び直す`) (the price is paid when you finish striking).
When you finish striking, the result and the smith's word appear.
With "Take it" (`受け取る`), you return to the conversation.

## Ways to forge

| Way | Price | Range |
| --- | --- | --- |
| Careful (`丁寧に打つ`) | 1.5 times the base price | Only the top half of the range. Never weaker |
| Normal (`ふつうに打つ`) | The base price | The whole range. Never weaker |
| Bold (`攻めて打つ`) | The base price | Widens the range both up and down. It may end up lower than now (it does not go below 0) |

For an item whose present value is at the top of the range and would not rise even with Bold, Bold does not lower it either.
In this case "No room to grow" (`伸びしろが無い`) appears, and only Normal can be pressed (the number does not change, and only the level and the value rise).
For an item whose range with Careful comes out the same as Normal, Careful also cannot be pressed.

The base price uses the same formula as the unmodded upgrade (decided from the item's value).
The range of the result uses the same formula as the unmodded upgrade, and rises 4% for each upgrade level.

## The smith

- Skill (★1 to 5) is decided by the smith's Lv. Up to ★3 can forge up to level 5, ★4 up to level 6, and ★5 up to level 7
- There is one kind of item the smith specializes in, and for items of that kind the top of the range goes up 5%. The specialty is decided the first time you meet
- At affinity 30, 60 and 100, the price drops 5%, 10% and 15%. Each time you forge, affinity rises by 2 (up to 100)

## Materials

When you put a material in the tray, the bottom of the result range moves up (at most 30% of the range. The closer the material's value is to the item's value, the more it moves).
A material is used up when you forge.
From level 6, a material is required.

## Settings

| Item | Default |
| --- | --- |
| Show the strikes (stop the moving mark) (`打ち込み（動く印を止める）を出す`) | On |
| Bonus per forged level (%) (`強化段階ごとの割増（%）`) | 4 |
| Top of the range for the smith's speciality (%) (`主の得意な品の、幅の上端の割増（%）`) | 5 |
| Price of careful forging (% of the normal price) (`丁寧に打つ値段（素の値段に対する %）`) | 150 |
| How far bold forging widens the range (%) (`攻めて打つときに幅を上下へ広げる割合（%）`) | 25 |
| Most the material lifts the bottom (% of the range) (`素材で下限を押し上げる割合の上限（幅に対する %）`) | 30 |
| Level from which a material is required (`素材が要る段`) | 6 |
| Affinity gained with the smith per forging (`鍛えるたびに上がる主の好感度`) | 2 |
| Let the LLM choose the smith's speciality (`主の得意を LLM に選ばせる`) | On |
| Let the LLM write the smith's line (`仕上がりの主の一言を LLM に書かせる`) | On |

## Known quirks

- The +n mark on an item's picture appears only inside the Forge screen. It does not appear on the game's own screens such as the inventory screen
- An item put in the equipment slots (`333_equipment_slots`) does not appear in the inventory grid, so take it off when you want to forge it
- When the window is wider than 16:9 and the screen does not fit, scroll the middle panel and the description on the left with the mouse wheel or the scroll bar. Dragging the contents does not scroll them (it moves items on the bench or the material tray)

<!-- ja-source: 0=da39a3ee5e 1=37c2b0b90f 2=b6fd7d782a 3=2c3938b527 4=13b96254c3 5=518f70f209 6=003e302f4a -->
