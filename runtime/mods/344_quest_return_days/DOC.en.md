# `344_quest_return_days`: Days pass when you return from a quest

In the unmodded game, the date does not advance during a quest, so a conversation from before you left still counts as the same day, and an NPC may say "about that earlier matter" when you come back.

With this MOD installed and its setting turned on, the date advances when you return from a quest that you cleared or abandoned.
A conversation from before you left becomes an event of the previous day.

It is OFF by default. It works only when you turn on the setting "Advance the calendar after a quest" (`依頼から帰還すると日付を進める`).

- The calendar advances by the number of days of one inn stay, stopping at the limit. The default limit is 30 days
- A stay at an inn in the unmodded game is 3 months or more, so unless you shortened the stay length with `315_vacation_custom`, it advances 30 days every time
- After the return text, `帰還までに30日経過した。` (30 days passed before you returned.) appears
- Merely fleeing from a quest battle does not advance the calendar, because the quest is still going on
- Clearing a quest that is in progress on a road from `307_area_move_dungeon` or `325_road_opening` adds nothing, because the days until arrival advance separately. Abandoning it does advance the calendar

Because the date advances, everything that runs on days also runs at every quest.

- Rent, facility sales, town incidents, bounty hunters, NPC travel and so on progress faster than before
- Your companions' HP is fully restored (the game's own behavior when days pass)
- The protagonist's HP does not recover. You still need to rest at an inn as before

| Setting | Meaning |
| --- | --- |
| Advance the calendar after a quest (`依頼から帰還すると日付を進める`) | OFF by default. When ON, the behavior above applies. When OFF, nothing happens |
| Most days to advance (`進める日数の上限`) | Default 30 (1 to 30). When the number of days of an inn stay is longer than this, the calendar stops at this number of days |

## Troubleshooting

| Symptom | Where to look |
|---|---|
| The date does not advance | Is the setting ON? If `out\modloader.log` shows `quest return days: off`, it is OFF. If it is ON, look at the `cleared` / `abandoned` lines in `out\quest_return_days.log` |
| The number of days advanced is not what you expected | Lines of the form `day 12 -> 42 (30 day(s), the limit is 30)` in `out\quest_return_days.log`. Check the inn stay length setting and the limit |

<!-- ja-source: 0=da39a3ee5e 1=e7abe77ba7 2=904ae3c7e9 -->
