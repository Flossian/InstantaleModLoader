# `318_area_difficulty_growth`: Set a quest difficulty range per town and raise it with each clear

| Feature | What changes |
| --- | --- |
| Town ranges | The difficulty of newly made quests is drawn from the range you set per town on the settings screen |
| The land grows | If you keep clearing quests in the same land, that land's quests slowly get tougher. The shops' lineups rise along with them |

Both move only one number, the quest difficulty.
Enemy strength, rewards, and shop lineups are decided by the game itself from that number, so they follow later (see "Why stock and crafting rise together" below).
The number drawn from the range becomes the original difficulty, and growth is stacked on top of it.

## Town ranges

The game without this MOD draws the difficulty of a town's quests from a range fixed by the town's number.
Towns numbered 0 to 8 are fixed from the starting town onward as 1 to 5, 3 to 10, ..., 67 to 76, with no relation to how the world's roads connect.
Towns after the 9th (towns added by bulk world generation or the editor) have no range and are drawn from the whole range of 1 to 76.
So a level-70 quest can appear in a village next to the start, and a difficulty-3 quest in the farthest city.

When you choose a world in the `Town ranges` tab of the settings screen, that world's towns are listed.

| Column | Contents |
| --- | --- |
| Connected towns | Towns connected by road |
| Game range | The range the game without this MOD uses. After the 9th it is "1 to 76 (whole range)" |
| Current quests | The minimum to maximum difficulty and the count of the quests that exist now. For towns you have not visited, "None yet" |
| Min / Max | The range to set. Make it wide enough to include 3 or more numbers (if too narrow, it is widened and saved) |
| Pin | Towns not to be moved by the buttons below |
| Enemy Lv | The range plus 1 (enemy level is difficulty + 1) |

| Button | What it does |
| --- | --- |
| Smooth | Sets the starting town (number 0) to the range of "Starting town" (default 1 to 5) and the town reached through the most roads from the start to the range of "Farthest town" (default 67 to 76), and moves the other towns to a range of "Width" (default 9) around the average height of the towns they connect to by road. Pinned towns are not moved and are used as anchors. Towns that cannot be reached by road are not moved |
| Reset to game ranges | Returns unpinned towns to their original ranges |
| Fit current quests | Sets towns that have quests to the minimum to maximum of the quests that exist now |

Pressing a button alone does not save.
When you press "Save" below, it takes effect from the next quests made (it works even while the game is running).

The range applies to the 3 initial quests when you first visit a town, and to the 1 quest made when you press `Find quests` (`クエストを探す`) on the board.
Existing quests do not change.
Towns without a range stay as they were.
The upper limit of the range is "Difficulty ceiling" in the `Settings` tab.

The ranges you set go into `state\town_quest_difficulty\<world name>.json`.
They are per-world settings, so they also apply when you recreate a character in the same world.
If you delete it, that world returns to the original ranges.

## The land grows

In the game without this MOD, a land's difficulty stays as decided when the world was made.
The quests of the first town stay at 3, 4, and 5 however many dozens of times you pass through,
and the goods on the shelves and what can be forged at the blacksmith stop there too.
If you want to get stronger, your only choice is to move to another land.

Each time you clear one quest, this MOD draws a random number from 3 to 10 and stacks it on that land's difficulty (up to the ceiling).

```text
First town (quests 3 / 4 / 5)
  Cleared once (+7)    -> 10 / 11 / 12
  Second time  (+4)    -> 14 / 15 / 16
  Third time   (+9)    -> 23 / 24 / 25
```

The size of the rise differs each time, so even with the same number of clears, how it grows varies by world.
The size can be changed in the settings, and setting the minimum and maximum to the same value makes it fixed.

## Why stock and crafting rise together

A land's prices and lineup are decided from that land's quest difficulty.
Comparing 3 real saves of worlds and 23 shops,
the `value` of goods on shelves takes no number other than that land's quest difficulty
(completed quests are also in the population. `GAME.md` §2.13.1).

So this MOD touches neither stock nor crafting.
If you raise the quest difficulty, what the game itself decides from it follows.

| What follows | When it starts |
| --- | --- |
| Enemy strength (level is roughly difficulty + 1) | From the next quest you take |
| Rewards, talent, training, and day-labor earnings | From the next quest you take |
| Shop lineup | After the lineup is swapped (`312_shop_restock` swaps it. Without it, it stays as at the first time) |
| Crafted results | After the materials rise (the result's price = the total price of the materials x a multiplier) |

All four have been confirmed in the real game.
In a shop in land 0, weapons and armor with a value of 33, which the original data cannot produce, appeared.
A craft made from materials with value 2 + 8 turned into a dagger with value 27 and attack 116
(`GAME.md` §2.13.1.2 / §2.14.2).

## Settings

Change them in the `Settings` tab of the settings screen.
The description and default of each item appear on the screen.
To stop the growth and use only the town ranges, set "Most a single land can grow" to 0.
To not use the ranges, turn off "Use the ranges set per town" (the ranges you set remain).

A clear is attached to the land the quest came from.
Even if you finish a quest taken on the road in another town, the land that grows is the one it came from.
Only regular quests are counted; story quests are not counted when cleared.

The counted clears and the original difficulties go into `state\area_difficulty\<world name>x<protagonist>.json`.
A playthrough where the protagonist died and was recreated in the same world grows from empty.
A `<world name>.json` up to version 3 is moved, the next time that world is loaded, to the protagonist currently playing (it is not moved if the same world has another protagonist's record).

```json
{"0": {"cleared": 7, "bonus": 43, "day": 4270,
       "base": {"1": 3, "2": 4, "3": 5, "27": 4}}}
```

`bonus` is the amount of rise stacked on that land.
Because it is random, it cannot be recomputed from the number of clears, so the value itself is kept.
`base` is the original difficulty (the value when this MOD first touched that quest).
New quests are born with the original difficulty, so it is fine to record the value from when it was first touched
(the game picks from the band at the time the world was made, without looking at the current difficulty).
So this MOD raises it again on the spot each time it has a quest made.
If it did not, only the one just made would be offered at its original difficulty.

## It does not remain in the save (by design)

What it rewrites is only one place, the list of quests during play.
This does not remain in the save, so when you load, the difficulty returns to the original.
The part that returned is rewritten for the whole world right after the save is loaded,
so from the player's side it looks continuous.

When it is rewritten:

| When | Where |
| --- | --- |
| Right after loading a save | All lands in the world |
| When a quest is searched for and newly made | That quest (new quests are born with the original difficulty) |
| Right before taking a quest | That land |
| When the board is opened | That land |
| When a quest is cleared | That land |

The reason for fixing the whole world at load is the readers that do not pass through the board.
The shop lineup directly reads "that land's quest difficulty".
If only the town whose board you opened were fixed,
the shops of towns you have not been to yet would make goods at the original level.

Because it does not remain in the save, there are these advantages.

- If you remove the MOD, the save stays as it was. You need not do anything to remove it
  (`Put the difficulties back` (`上げた分を元に戻す`) is for when you want to restore the game that is running now)
- A miscalculation by the MOD cannot corrupt the save. If something goes wrong,
  delete `state\area_difficulty\<world name>x<protagonist>.json` and that playthrough returns to the original

In exchange, what holds the continuation is `state\` (the number of clears and the original difficulties).
If you delete it, that playthrough's growth returns to the original.

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| It does not rise | `out\area_difficulty.log`. A line in the form `clear: 土地 0 は 4 回目（3〜10 から +7 を引いて、いま +27）` (land 0, 4th time, drew +7 from 3 to 10, now +27) appears every time. If it does not appear, the clear is not being counted |
| Only a freshly made quest is low | The `search:` lines in the same log. If `プロンプトへ渡す難易度 3 -> 23` (difficulty passed to the prompt 3 -> 23) and `依頼 N 難易度 3 -> 23` (quest N difficulty 3 -> 23) appear as a pair, it is working (new quests are born with the original difficulty, so this MOD raises it again at each generation) |
| I cleared a quest but it was not counted | `終わった依頼の土地が読めなかった` (could not read the land of the finished quest) in the same log. This is the case where the quest has no `neighboring_settlement_id`, and that time is not counted |
| Only one land stopped rising | `上限に届いた` (reached the ceiling) in the same log, or `いま +60` (now +60) in the `clear:` lines not moving. It has reached "Most a single land can grow" or "Difficulty ceiling" |
| The shop lineup does not rise | The lineup stays as at the first time until it is swapped. Install `312_shop_restock` (if installed, wait for `restocked:` in `out\shop_restock.log`) |
| The difficulty rises but the challenge does not change | Enemies change from the next quest you take. A quest you have already taken stays as it was at the time of acceptance |
| It does not follow the town ranges | `out\town_quest_difficulty.log`. Lines in the form `初訪問: 土地 9 range(1, 77) -> 8〜12 を引いた [10, 8, 12]` (first visit: land 9, range(1, 77), drew from 8 to 12: [10, 8, 12]) or `探す: 土地 9 randint(1, 76) -> 8〜12 を引いた 11` (search: land 9, randint(1, 76), drew from 8 to 12: 11) appear every time. If `範囲を決めていない` (no range set) appears, that town's range in that world is not saved |
| No world appears on the settings screen | Worlds without the world skeleton (`worlds\<world name>\world_data.json`) do not appear |

<!-- ja-source: 0=da39a3ee5e 1=06ecbbce03 2=8bc024e7bf 3=064b1f0a65 4=db8c8f8198 5=e9e67be3d2 6=442c3ca43f 7=7a0f4f17d9 -->
