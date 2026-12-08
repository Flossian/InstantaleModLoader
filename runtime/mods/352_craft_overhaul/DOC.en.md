# `352_craft_overhaul`: Crafting at a workbench: see the ideas and the expected result before you craft

The crafting icon opens the "Workbench" (`作業台`) screen instead of the game's crafting screen.

| Panel | Content |
| --- | --- |
| Left | A grid of your inventory, the details of the item you pressed, and the material level |
| Center | The placement areas (base, materials, tool), what you want to make, and the expected result |
| Right | The rows of ideas and the details of the chosen idea. After crafting, the crafted item and skill |

At the right of the heading are shown the protagonist's DEX, INT and the ★ of skill.
The arrows between the columns turn gold when you can move on to the next column.

## How to place items

You drag an item from your inventory to a placement area and drop it.
While you drag, a gold frame appears on the areas where that item can be placed.
When you drag a placed item out of the area, it goes back.
An item you are wearing cannot be placed.

| Area | What goes in | When you craft |
| --- | --- | --- |
| Base | One item of any kind | It is used up. The idea inherits its name and type |
| Materials | Items of any kind, up to 4. As long as they fit in the area (4x4 cells) | They are used up |
| Tool | One tool | It is not used up. It raises the lower end of the expected result |

An item has the same size as in the inventory, and is placed on the cells where you release it.
You can drag a placed item to change its position within the same area.
In the materials area, you cannot place an item where it overlaps one already there.
If you place another item where the base already has one, they swap, and the earlier item returns to your inventory.

You can also combine materials with each other without placing a base.
If the placed items are only materials, the Steady idea becomes a new material.

## Item details and the material level

When you hover over an item, the same details box as on the game's inventory screen appears to the right of the item.
When you press an item, its name, type, value and description remain in "Item details" (`品の詳細`) at the lower left.

The "Material level" (`素材のレベル`) is a number derived from the values of the placed base and materials, and it is the starting point for the item that will be made.
The item with the highest value counts as it is, and the other items add only 5% of their value.
For each item, the dark bar is the item's value and the green bar is the part that counts.
When you press an item that is not placed yet, the amount it would add when placed is shown in a gold row.

## Ideas

When you press "Get ideas" (`案を出す`), ideas come out of the placed items and what you want to make (one LLM request).
If the average of DEX and INT is 12 or more, there are 3, and if it is lower, 2.

| Direction of the idea | Item | Rarity | Strength |
| --- | --- | --- | --- |
| Steady (`堅実`) | The same type as the base | Same as the base | A narrow range. It does not go below the material level |
| Standard (`標準`) | The same type as the base | The highest of the placed items | A range wider than Steady. It does not go below the material level |
| Bold (`大胆`) | The type may change | One above the highest of the placed items | Wide both up and down. It may go below the material level |

An idea's row shows the direction, the affinity mark, the type, the square in the rarity color, the name and the expected strength.
For an idea whose type differs from the placed items, the type is shown in gold.
When you press a row, below it appear the picture of the item, the bar of expected value, how it is made, what remains, and the description.
For weapons and armor, the expected attack and defense are also shown below the bar.
With "Craft this" (`これを作る`), the chosen idea is crafted.
The picture is the same as the one attached to the item that is made.

When you press "Get ideas" again with the same items and the same text, the same ideas as before come out.

## How strength is decided

The value of the crafted item grows from the material level toward the "Ceiling" (`到達点`).
In the bar of expected value, the white line is the material level and the gold line is the ceiling.
The part of the bar below the material level turns red.

- The ceiling is decided by the protagonist's skill. It is higher the higher the average of DEX and INT, the higher the level, and the more ★ of skill. The upper limit is 76
- How far it grows is decided by the affinity between the idea and the materials. The affinity is attached to each placed item per idea as ◎, ○ or △
  - ◎ is the item whose character is brought out best by that idea. △ is the item whose character is brought out least
  - An idea in which ◎ is attached to the item with the highest value grows well
  - The affinity of the chosen idea is also shown at the upper right of the items in the areas
  - The affinity is decided by the combination of placed items. It does not change even if you change the text of what you want to make and get ideas again
- If only one item is placed, the affinity is ○
- Before ideas come out, the bar of expected value is the range from the worst affinity to the best
- If the material level is at or above the ceiling, it does not grow (only Bold swings by 2 up and down)
- What other items add to the material level stops at the ceiling. Even if you add an item to one whose value is higher than the ceiling, the value does not rise

The more a tool's value suits the material level, the more it raises the lower end of the range (the upper limit is 30% of the range).

## Skill

The more you craft, the further your skill progresses and ★ increases (up to 5).
One ★ raises the ceiling by the same amount as the average of DEX and INT being 2 higher.
Even a protagonist with low DEX or INT can raise the ceiling by continuing to craft.

| ★ | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| Counted times | 3 | 8 | 15 | 25 | 40 |

A time when an item of higher value than the material level was made counts as 1 time.
Other times count as 1 time per 3 times.
After crafting, the right panel shows the bar of progress toward the next ★, and the ★ of skill and the number of times remaining.
On a time when ★ went up, the bar fills in gold, and the numbers of the ceiling before and after are shown.

After crafting, the center panel keeps the bar of the chosen idea's expected result, and a white line, a triangle and a number are overlaid for the value that came out.
When you place the next item, it is replaced by the bar of expected result.

## Settings

| Item | Default | Content |
| --- | --- | --- |
| Open the workbench from the crafting icon (`クラフトのアイコンで作業台を開く`) | On | When turned off, the game's crafting screen opens |
| Most a tool lifts the bottom of the range (% of the range) (`道具が見込みの下限を押し上げる割合の上限（幅に対する %）`) | 30 | % of the range |
| Rarity steps a bold idea gains (`大胆の案で上がるレア度の段`) | 1 | Counted from the highest rarity of the placed items |
| Average of dexterity and intelligence below which only two ideas come (`案が2つになる器用と知力の平均`) | 12 | When the average is lower than this number, no Bold idea comes out |

## Known quirks

- While the game's crafting screen is open, or while another screen is open, the icon works as the game's own
- The crafted item is made at the game's generation entry point, so with a MOD that attaches skills to weapons, the chance used is that of other acquisition, not the crafting chance
- Skill is remembered for each pair of world and protagonist
- In a window that is narrow horizontally, the cells of the placement areas become smaller than the cells of the inventory

<!-- ja-source: 0=da39a3ee5e 1=e595ff2469 2=2db9e908e2 3=fa17f9e0c9 4=f74160bac9 5=e304cc35ba 6=94739a03f1 7=faa4d7f8e7 8=181f7a0da3 -->
