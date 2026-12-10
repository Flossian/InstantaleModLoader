# `325_road_opening`: Open new roads connecting towns

One entry, `Find a new road` (`新たな道を探す`), is added to the `Travel Elsewhere` (`他の土地へ行く`) list, and pressing it lists the towns not yet connected, with the price and road difficulty.

```text
Sunlit Fort (Enemy Lv 21-30)
Windsong Village (Enemy Lv 4-6)
Find a new road              <- added
Cancel
    ↓
Fog Fortress City (4,000G / Difficulty 14)
Golden Desert (6,000G / Difficulty 22)
Cancel
    ↓
Pay to commission it (4,000G / 14 days)  Pay to commission opening it. The road opens after 14 days (you do not travel)
Open it yourself (Difficulty 14)         Take the quest on the road. Clearing it opens the road and you arrive at that town
Cancel
```

An opened road connects both directions, and from then on it is listed in the game's original `Travel Elsewhere`. You can go on foot or by carriage (the days and fares are as before. The settings of `314_` apply). There is no way to close one (blockade or collapse).
The towns of a world without this MOD form a tree with three straight roads extending from the starting point, and this MOD adds branches of your own choosing to that tree. The LLM never opens roads on its own.

## Price and difficulty are decided by distance

It follows the shortest route over the current connections and adds by the number of towns in between (opened roads are counted too).

| | Formula (default) |
| --- | --- |
| Price | 2,000G + 1,000G x number of towns in between |
| Difficulty | base + 2 x number of towns in between |

The next-but-one town (1 town in between) is 3,000G, and the tip of a branch on the opposite side of the tree (5 towns in between) is 7,000G.
The base is chosen the same way as `307_`: drawn from between the current location's and the target's appropriate levels (default), match the target, or the higher. The appropriate level is the average of that town's quest difficulties (the same as the band of `133_`), and for a town you have not visited there are no quests, so it is decided by the current location alone.
A town cut off from the travel network (a town just added in the editor) has no route, so its "number of towns in between" is the fixed value in the settings (default 5). For that town, `Find a new road` is the only regular entrance.

## Commissioning takes days

You pay on the spot, and "You paid 4,000G to commission a road to Golden Desert. It opens in 14 days." is shown.
The number of days is a setting (default 14. With 0, it opens on the spot after payment). The due date is counted in in-game date, and when days advance through travel or lodging, it opens and the single line "A road connecting the starting town and Golden Desert has been opened." is shown.
Until the due date you cannot pay for the same town twice, nor open it yourself. It stays among the candidates, and choosing it shows "Commission already placed. N days until it opens" and returns you to the destination list.
Conversely, you cannot commission for a town where a quest for the road is posted by opening it yourself (whether before or after you take it) ("a quest is posted. Clearing it opens the road"). If you abandon that quest or take another quest, you can commission. If a commission and a completion overlapped on the same road, the remaining side would open it once more and the payment would be wasted.
The commission remains in `commissions` of `state\road_opening\<world name x protagonist name>.json` and continues even after you close the game.
The game's own save runs right after you pay. The commission and the road become a file immediately, but your money enters the save only at the next save, so if you finish without saving, only the road remains for free.

## Opening it yourself works like `307_`

One quest on the road is made on the spot, and the usual quest-taking screen opens. After you complete it and press `Return` (`帰還する`), the road opens right after you receive the reward, and you move to that town (14 days).
If you abandon it, the road does not open and you stay at the starting point. If your stamina is below one third, it is refused (commissioning is not refused).
At the end of the quest description, "Note: Clearing this quest will open a road connecting "A" and "B" and move you to "B"." is added.
It works without `307_area_move_dungeon`, and installing both causes no interference.

## Nothing is written to the save

An opened road is recorded in `state\road_opening\<world name x protagonist name>.json` and reapplied at every load. Nothing is written to `world_data.json` or the save, so removing the MOD returns the connections to the original, and deleting `state\` also deletes the opened roads.
Since the record is per protagonist, if you recreate the protagonist in the same world, the roads start from the original connections.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).
When a road is opened by commission, one entry, "A new road linking A and B was opened.", is added to that land's deeds. For a completion, the quest clear itself becomes the deed, so none is added.

| Setting | Meaning |
| --- | --- |
| Label of the added button | Default "Find a new road" |
| Base price of a road | Default 2000 (the price of commissioning) |
| Added per town in between | Default 1000 |
| How the base difficulty is picked | Default "drawn from between the current location and the target". "Match the target" and "The higher" can also be chosen |
| Difficulty added per town in between | Default 2 |
| Flat difficulty offset | Default 0 |
| Hops assumed for an isolated town | Default 5 |
| Label of the commission button | Default `Pay to commission it ({price}G / {days} days)` |
| Label of the dungeon button | Default `Open it yourself (Difficulty {difficulty})` |
| Days until a commissioned road opens | Default 14. 7 is one week, 30 is one month. With 0, it opens on the spot after payment |
| Line shown when commissioning | Default `You paid {price}G to commission a road to {target}. It opens in {days} days.`. If empty, nothing is shown |
| Days the arrival takes after clearing | Default 14 (the same as a carriage). With 0, it does not advance |
| Refuse the dungeon below this much stamina | Default 33. With 0, it is not checked |
| Line shown when a road opens | Default "A road now links {a} and {b}." If empty, nothing is shown |
| Achievement written when paying | Default "A new road linking {a} and {b} was opened." If empty, none is written |
| Hide the long-journey line | Default ON. Only during the arrival move after clearing |
| Area sizes treated as towns | Default `village,town,city`. Adventure areas (dungeon) do not appear as candidates. The kind is read from the save's dict (the runtime `Area` does not have it) |
| Label of each candidate | Default `{name} ({price}G / Difficulty {difficulty})`. `{hops}` can also be used |

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| `Find a new road` does not appear | The `list:` lines in `out\road_opening.log`. If `no unlinked town`, all the towns are connected, or the land type could not be read (`WARN size: cannot read the size` just before). If there is no line, the list hook is not working (`applied` in `out\modloader.log`) |
| The price or difficulty of a candidate is not what I expected | The `candidate:` lines in the same log show `hops=` (the number of towns in between) and the appropriate levels of both sides. `isolated` is a town with no route |
| I paid but it does not appear in the list | A commission does not open until the due date (`commissioned: ... due day N`. When you advance days, `days: commission due` -> `opened:`). If `opened:` is there, the connection has been written. The following `WARN list: the game did not list the opened road` shows that the game reads connections from elsewhere and this MOD is adding the button itself |
| The road disappeared after loading | The `load: applied N edge(s)` line. If it is not there, the world name or the protagonist's name has changed (compare with the file names in `state\road_opening\`) |
| I completed it but the road did not open / I did not arrive | Whether there is a `cleared:` line. If not, that quest was not recognized as the road's (also look at `armed:`). If `arrive: falling back to the confirmation screen`, the move could not be built, so choose on foot or carriage yourself |
| I paid twice for the same road | The second press of a rapid double-press is ignored with `ignored ...: the previous press is still running` or `already linked` / `already commissioned`. If it was charged anyway, those two lines should be absent, so please report it with the `pressed` lines |
| The move after clearing took 3 months | There is no `days:` line. If `WARN arrived: elapse_days was never seen` appears, that build's day advance does not pass through `elapse_days` |

<!-- ja-source: 0=da39a3ee5e 1=db4f03bdee 2=bfffc1c949 3=b263a565b5 4=379aec28f1 5=d808263cb5 6=2d2d595158 -->
