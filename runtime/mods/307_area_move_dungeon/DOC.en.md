# `307_area_move_dungeon`: Add a third way to travel, "Take the dangerous road"

When you move to another land, `Take the dangerous road` (`危険な道を行く`) appears alongside on foot and carriage.
If you choose it, a quest set on the road connecting the two lands is created on the spot,
and the usual quest-taking screen opens.
If you complete it, you arrive at the destination; if you abandon it, you stay at the starting point (the travel itself fails).

The road's difficulty is drawn from between the origin and the destination.
Going from a safe village to a dangerous land gives something in the middle,
and going to a similar neighboring town gives an easy road.

The final area move takes 14 days (the same as a carriage).
The quest on the road does not advance days by itself.
You avoid waiting 3 months on foot and do not need the carriage's 1000G, but in exchange you have to fight on the road.

After you complete it and press `Return` (`帰還する`),
you move to the destination right after receiving the reward (you do not need to walk through the original town again).
Generating the quest on the road can take a few minutes.

You cannot go if your stamina is below one third.
"You don't have the stamina for this road right now." is shown,
and no dungeon is made (rest at an inn).

At the end of the quest description, the following line is added after the text written by the LLM.
Even if you look at a road left on the board later, you can tell it is a travel quest.

```text
Note: Clearing this quest will move you to "Golden Desert".
```

When the link to the travel is cut (you took another quest, traveled normally, chose a road again, or abandoned it),
this sentence also disappears and it goes back to being an ordinary quest.
The text written by the LLM remains.

| Setting | Meaning |
| --- | --- |
| How the road's difficulty is picked | Default "drawn from between the origin and the destination". "Match the destination" and "The higher of the two" can also be chosen |
| Difficulty offset | Default 0. Add to it to make the road heavier than a normal quest |
| Days the road takes | Default 14 (the same as a carriage). This becomes the number of days the area move takes (not a cap). The quest on the road does not advance days. With 0, no days pass |
| How the last leg is travelled | Default "On foot" (no money needed; the days are those of the setting above). With "Carriage", it costs 1000G |
| Refuse below this much stamina | Default 33 (= one third). Below this, "You don't have the stamina for this road right now." is shown and you cannot take the road. With 0, stamina is not checked |
| Note the destination in the summary | Default ON. Adds "Note: Clearing this quest will move you to ..." at the end of the quest description |
| Hide the long-journey line | Default ON. Stops "You set out on foot. It's going to be a long journey..." from appearing for the move after completing the road (normal on-foot and carriage moves are unchanged) |
| Show the road's difficulty | Default ON. Shows "Danger: 6 / Days: 14" |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| I completed it but did not arrive at the destination | You move right after pressing `Return` and the reward appears. If you do not move, check whether `out\road_travel.log` has a `cleared:` line (if not, it was not recognized as that road's quest) |
| I reinstalled the MOD right after choosing a road | The road continues across a reinstall (the record is in `state\road_travel.json`). If you have been progressing the quest on the road, it is picked up again the next time the screen changes (`armed: the game is running quest ...`) |
| The quest of a road I stopped taking remains on the board | It is registered in the world at the time it is generated, so it remains. The destination is written in the quest description, so if you take it later, completing it moves you. However, if you leave that place (take another quest, travel normally, or choose a road again), the link to the travel is cut, the sentence in the description also disappears, and it becomes an ordinary quest |
| I restarted the game and can no longer arrive | The record of the road is kept in `state\road_travel.json`, so if you have not deleted it, you can arrive from where you left off |
| I started with a new protagonist and the road disappeared | The previous protagonist's road is not carried over. When you start a new protagonist, that world's road record moves to `state\_retired\` |
| The days advance beyond the limit | Check whether `days:` lines appear in `out\road_travel.log`. If not a single line appears, the day advance of the game you are using does not pass through `elapse_days` (`WARN arrived: elapse_days was never seen` appears). In that case, setting "How the last leg is travelled" to Carriage makes you arrive in 14 days |

<!-- ja-source: 0=da39a3ee5e 1=a0bc7c3f2a 2=6d60e87a90 -->
