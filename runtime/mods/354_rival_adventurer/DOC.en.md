# `354_rival_adventurer`: Rival adventurer

In the game without MODs, guild adventurers do nothing until you hire them.
With this MOD, once you have cleared a few quests, one adventurer appears as your rival and tries to clear quests on the board before you do.
At first the rival looks down on you, but their attitude softens as you beat them to quests or grow closer.
From time to time they propose a contest with a stake: "the first to clear 3 quests wins".
You can also choose rivals yourself, up to three. If you do nothing, there is only one.
When your crimes become known and pile up, the rival comes to stop you of their own will.

```text
[Clear a quest]
In a corner of the guild, the adventurer <name> is sizing up <you>. ... (arrival narration)
[Open the board]
The adventurer <name> seems to have set eyes on "<quest>" on the board.
  <quest> (<name> is after it, 25 days left)
                ↓ days pass (staying at an inn, traveling between towns)
[Open the board]
The notice for "<quest>" has been taken off the board. It seems <name> took care of it.
```

## Rules

- Only one rival appears automatically per world and protagonist.
  The one closest to your Lv is chosen from the guild adventurers.
  If the town you are in has adventurers within 10 Lv of you, the choice is made from that town
- A rival appears when you clear a quest.
  Once you have cleared 2 quests (completed board quests), every further clear makes a draw at 50%.
  If it misses, the next clear draws again.
  If your rivals die or vanish from the world and none is left, the same draw picks someone else from the next clear on.
  Wins and losses, attitude, the record of the race and topics are emptied then, but quests the rival cleared do not return to the board (in the world they are already done).
  Rumors about those quests also stay, under the name of the one who cleared them
- An arrival narration is shown once when the rival appears.
  The LLM writes it only once (in the background, so the end of the quest does not wait), and it is shown when it is written and the screen is free.
  During a battle, a conversation or a quest, it is shown the next time you open the board.
  If the LLM is unavailable, does not answer, or runs away into an extremely long answer, a template narration is used
- The narration is based on the rival's background, personality, way of speaking and Lv, the world overview, and your reputation.
  For your reputation it uses the epithet from `317_reputation` if there is one, otherwise the achievements recorded in each place
- Along with the narration the LLM writes one sentence with the reason for the rivalry, which is given to the rival in conversations (so the rival knows of you even at the first meeting)
- The rival goes after one quest at a time (the same however many rivals you have; a rival in that town goes first).
  It is chosen from the quests of the town when you open the board and when days pass (if there is nothing to go after in that town when days pass, from the town where the rival is registered)
- The rival only goes after quests with a difficulty up to the rival's Lv + 10 (setting).
  Story quests, finished quests, the quest you are on, and quests `301_quest_from_conversation` made from a conversation are never taken (a quest you asked someone for is not snatched away).
  Road quests that move you when cleared (`307_area_move_dungeon`, `325_road_opening`) are not taken either
- Among the quests within reach, those with a difficulty close to your Lv are chosen first (within 5 of the closest one, so that you compete over quests you want)
- A quest the rival is after shows the name and the days left on the board
- If an urgent quest (one that gets worse when left alone, such as the trouble quests of `338_town_incidents`) is on a board, the rival goes for it first, wherever it is (only within reach; can be turned OFF in the settings).
  The list of incidents then says that the adventurer has started to deal with it, and that the adventurer resolved it
- If you clear the quest before the deadline (20 to 40 days later), you win
- When the deadline comes, the rival attempts it.
  The success rate depends on the gap between Lv and difficulty (60% when equal, 3% per Lv, kept within 10 to 95%)
  - Success: the quest disappears from the board and the rival gains 1 Lv
  - Failure: the quest stays and the rival rests for 30 days (going after nothing). If you turn this OFF in the settings, the rival always succeeds.
    If the rival goes after the same quest again after resting and clears it, the record of the failure is erased (the board does not report the failure, and the chance to clean up after them is gone)
- After a result, the rival goes after nothing for 10 days
- Days only pass by staying at an inn, traveling between towns and free actions.
  They do not pass during a quest, so nothing is taken while you are clearing the quest at hand.
  What matters is whether you clear it before you stay at an inn, or before you leave town
- While the rival is in your party, you do not compete with that person (the quest they were after is dropped)
- People you talk to in that town gossip for 90 days about a quest the rival cleared (added to the conversation context; not shown on screen)

## Choosing a rival

On the "Choose a rival" screen you pick guild adventurers to add as rivals, or drop them.
There are two ways to open it.

- When you have no rival: "Rival Adventurers" in the list at the bottom left of the screen
- When you have a rival: open "Rival Adventurers" in the list at the bottom left, then "Choose a rival" at the bottom right

```text
[Choose a rival]
Closest level / By town / This town only
<faces, names, Lv and towns of adventurers> ...      <portrait, personality, way of speaking and chance to clear a quest of the chosen one>
                                    → Add as a rival / Add one for me
```

- Up to three.
  "Add one for me" uses the same criteria as the automatic arrival (closeness in Lv and the town you are in)
- To replace a rival, add the new one and drop the old one
- When you add someone, a scene where the named person accepts is shown in the story text.
  When you meet them at a guild afterwards, they speak to you about it
- Dropping someone keeps their attitude, record, reason for the rivalry and number of showdowns.
  Adding them again continues from there.
  Dropped people are not chosen by "Add one for me" or by the draw
- If you drop everyone, someone else may appear by the draw from the next quest you clear
- You cannot choose companions, the dead, or people away on a journey or resting
- When you cannot drop a rival:
  - The opponent of a contest cannot be dropped until the contest ends (others can still be added and dropped)
  - While your crimes are heavy enough for the rival to come and stop you, during that showdown, and while you have promised to atone, no one can be dropped

With two or more rivals, things work as follows.

| Situation | What happens |
|---|---|
| Screen | Everyone's face is lined up at the top left of the contest screen; press one to switch to that person |
| Attitude, record, number of showdowns | Separate for each person |
| Going after a quest with a deadline | One quest in total. A rival in that town goes first; if there is none, someone else does |
| Contest | One at a time in total. For 30 days (setting) after a result or after you decline, no one proposes another |
| The rival who comes to stop you | One at a time. Someone who already had a showdown with you comes first |

## Contest with the Rival

```text
[Enter the guild]
<name> speaks to you → "Talk about the contest"
[Contest screen]
Stakes: if you win, <name>'s "<item>" / if you lose, <amount>   → Accept the contest
                ↓ clear quests, let days pass
You moved ahead in the contest with <name> (1 to 0).
<name> cleared "<quest>" (1 to 1).
                ↓
You won the contest with <name> (3 to 1). As promised, <name> handed you "<item>".
```

- The first to clear 3 quests (setting) wins.
  Any board quest counts as one, whatever the town and however easy.
  Story quests, and quests that never appear on the board (such as the back-room jobs of `336_crime_overhaul`), do not count
- The rival proposes it when you enter the guild of the town the rival is in.
  "Talk about the contest" appears in the conversation, and pressing it opens the contest screen.
  The screen also opens from "Rival Adventurers" in the list at the bottom left
- With the setting 'Show "Challenge a rival" at the guild' ON, it also opens from the guild choices (OFF by default).
  Pressing it lists the rivals' names, and the screen of the one you choose opens.
  The list has the rivals in that town and the opponent of a contest in progress
- You accept or decline on the screen.
  Declining costs nothing
- The rival makes one attempt each time you clear a quest and each time you stay at an inn.
  Days that pass in other ways, such as traveling between towns, give one attempt per 7 days.
  The days taken to return from a quest (`344_quest_return_days`) do not count, whether you finished it or gave it up
- The quest is chosen from the boards of the town you are in and the town where the contest was proposed.
  If nothing is left there, the rival takes work that is not on the board (escorts, watches and so on).
  The quest being attempted shows "<name> is on it" on the board
- The chance to clear is worked out with the same formula as the success rate at the deadline and kept within 40 to 75% (setting).
  It is shown on the screen
- If you clear the quest the rival is on first, that attempt of the rival is wasted
- If you keep clearing quests without letting days pass, you always get there first
- If you win, you receive the belonging the rival staked, and their attitude softens by one step
- If you lose, you pay the stake, and people in that town gossip for 90 days that you lost.
  The amount is 50% (setting) of the reward for a quest with a difficulty equal to your Lv.
  If you do not have enough, you pay what you have
- Dropping out partway is the same as losing
- The LLM writes the staked item and the challenge to fit the rival's background.
  If it is unavailable, the same amount of gold is staked instead of an item.
  If you received an item in an earlier contest, a different kind of item is chosen
- After a result or after you decline, no new contest is proposed for 30 days (setting)
- During a contest, the rival does not go after quests with a deadline.
  Outside contests they do so as usual
- If you make the rival a companion during a contest, the contest is called off (no win or loss)
- You cannot start a contest with a rival who is resting (after failing a quest or losing a showdown).
  A contest already proposed is withdrawn too, and proposed again after the rest

## The rival's attitude

There are four stages, starting from "Scornful". It only goes up, never down.

| Stage | Text given to the rival in conversations (default) |
|---|---|
| 0 Scornful | Looks down on you as beneath them, and every other word is sarcasm or provocation |
| 1 Wary | Still competes in words, but has begun to acknowledge your skill, and the sarcasm has lost some of its sting |
| 2 Respectful | Regards you as an equal rival and competes with respect |
| 3 Admiring | Is thoroughly impressed by your ability, wants your approval more than to compete, and praises you at every turn |

There are four ways to move up.

- Getting there first: when you clear a quest the rival was after.
  One stage per win (setting).
  A line such as "the attitude has lost a little of its edge" is shown on the spot
- Contest: one stage when you win a contest with the rival
- Cleaning up: when you clear a quest the rival failed.
  Once per failure, one stage (can be turned OFF in the settings).
  A line saying that you cleared the quest in the rival's place and the line for the stage are shown on the spot
- Affinity: when the rival's affinity (the game's own value) rises.
  One stage per 30 (setting; 30 is the game's "interested" level and 60 its "feels like a companion" level).
  It is checked when you talk to the rival; it affects the conversation right away, and the line telling you is shown the next time you open the board

In the game, affinity hardly rises through conversation; it mainly rises when you clear quests together.
If you clear quests with the rival in your party, their attitude softens along with the affinity.

## The rival speaks to you at the guild

When you enter the guild of the town where the rival is registered (or, if they are traveling with `326_npc_travel`, the place they are visiting), the rival speaks to you first if there is a topic.
It is the game's own conversation (started the same way as `300_event_facility_arrival`), and only the prompt for the opening line is changed to say that the rival spoke first and why.

| Topic | When it is added | Reason for speaking (default) |
|---|---|---|
| First meeting | The rival appeared | Appears as a competitor for the first time and comes to introduce themselves |
| Named by you | You added them for the first time with "Choose a rival" | Heard that you named them as a rival and comes to say they accept |
| Beat you to it | The rival cleared a quest | Comes to show off having cleared <quest> first |
| Beaten to it | You cleared the quest the rival was after | Was beaten to <quest> and speaks to you about it |
| Cleaned up after | You cleared a quest the rival failed | Had <quest>, which they failed, cleared by you and speaks to you about it |
| Proposing a contest | Enough days have passed since the last contest | Comes to propose a contest: the first to clear <number> quests wins |
| Lost or won a contest | A contest ended (gone when the next contest starts) | Speaks to you about the result |

- Each topic is used only once.
  First meeting and named by you come before the others, and the rest go from the newest.
  Apart from those two, up to 3 are kept per person (only the newer one of the same kind)
- When there is a topic, the chance that the rival speaks is 30% (can be changed in the settings; at 0 the rival never speaks first).
  A topic that was not used stays, and is rolled again the next time you enter the guild
- The rival does not speak until the arrival narration is written (otherwise the narration would come after the conversation, in the wrong order; the template is used if the LLM does not answer, so this never waits forever).
  If it is written but not yet shown, it is shown before the rival speaks
- A topic is used up once the conversation has started.
  If it could not start, it is used on the next arrival
- The tone of the conversation follows the text given to the rival (stage of attitude, reason for the rivalry, recent race for quests)
- The rival does not speak while they are in your party, during a battle, a conversation or a quest, or when you are not on the first screen of the facility (for example when a guard spotted you on arrival)
- If `300_event_facility_arrival` also tries to start a conversation on the same arrival, 300 gives way.
  Only one conversation starts

## The rival who comes to stop you

When your crimes become known and pile up, the rival blocks your way as you arrive at a facility (when `336_crime_overhaul` is installed).

```text
<name>, having heard of your bad name, steps into your path.
                ↓ conversation with <name>
Accept the challenge / Promise to atone for your crimes / Give yourself up
```

- Crimes count if they are known (discovered or rumored) and not yet atoned for.
  The weights are petty 1, theft 3, sabotage 5, robbery 8 and killing 12, and the rival comes when the total reaches 15 (setting).
  Crimes nobody knows of never bring the rival.
  After a visit, only crimes committed later are counted.
  Even if the rival dies or is dropped and someone else takes over, crimes already dealt with are not counted
- Being hostile to a faction does not bring the rival
- The rival does not come during a contest, while in your party, or while resting
- The choices lead to the following

| Choice | What happens |
|---|---|
| Accept the challenge | A battle. If you win, the rival is not seen for 30 days (setting) (in the second showdown the rival dies) |
| Promise to atone for your crimes | The rival withdraws. If you commit no new crime for 30 days and clear your wanted status, your known crimes count as atoned for. If you break the promise, next time you can only fight |
| Give yourself up | You are handed over to the guards and put on trial |

- If you lose the first showdown, you are handed over to the guards and put on trial
- The second showdown is to the death however the first one went, and the only choice is "Accept the challenge (lose and you die)".
  If you lose, the rival finishes you off and the game is over.
  If you win, the rival dies.
  After that, the draw when you clear quests makes another adventurer your next rival
- Attacking the rival by free text during the conversation leads to the same showdown as choosing "Accept the challenge"
- Only showdowns with a result are counted; the ones you fled are not.
  They are counted for each rival separately, and the count continues if you drop someone and add them again
- Whether your companions fight with you, leave, or side with the rival follows "companion reactions" of `336_crime_overhaul`

The rival grows stronger as days pass.

- Their level and ability scores close in on yours, and the gap is gone in 120 days.
  Strengths and weaknesses stay the same.
  A rival stronger than you does not change
- When they grow, "Adventurers are saying that <name> has grown stronger. (Lv27 -> Lv33)" is shown (at most once in 30 days)
- In a showdown the remaining gap is closed too, and the rival comes with the same strength as you
- This stops while the rival is in your party

## What the rival knows

When you talk to the rival, the following is added to the conversation context (not shown on screen).

- The reason for the rivalry (written on arrival)
- The text for the current stage of attitude
- Wins and losses (who cleared a quest first how many times)
- The last 3 results of the race (you finished the quest first, the protagonist beat you to it, you failed at it, or the protagonist finished it after you failed)
- The quest they are after and the days left.
  While resting after a failure, that instead
- The rules of the contest, both counts, the stakes, the quest being attempted, and the number of contests won and lost so far

Nothing is added in other situations (conversation summaries, judging actions during a conversation, hiring negotiations, battles).
The rivalry can still end up in a conversation summary as something the rival said (the added text itself does not).

## What stays in the game

- The rival's Lv and ability scores stay in the save (both the character in play and the source data are raised).
  They do not go down when you remove the MOD
- Items you received and gold you paid in contests stay as they are
- Nothing is written to quests.
  Quests the rival cleared are only hidden by the records in `state\rival_adventurer\`, so they return to the board when you remove the MOD
- If you load a save older than the records (when you replaced the save file with an earlier one, or when the game crashed after the records were written and before the next save), the cleared quests, the quest the rival is after, failures, the record of the race and topics later than the date of the save are forgotten, along with the "next day to go after a quest" they decided.
  The number of wins and losses and the stage of attitude are not reverted.
  The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there
- If you save with the board open, the text added to a quest name stays as the text of the buttons on that screen.
  It disappears when you open the board again, because the game rebuilds it

## Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `317_reputation` | Quests the rival cleared are not marked as completed, so they do not count toward your reputation. If you have an epithet, it is used in the arrival narration |
| `318_area_difficulty_growth` | The land does not grow when the rival clears a quest (only when you do) |
| `301_quest_from_conversation` | Quests made from a conversation are not taken |
| `336_crime_overhaul` | Writes the record of crimes. Without it, the rival never comes to stop you. Underworld jobs and the quest to escape from the execution ground are not taken |
| `338_town_incidents` | Trouble quests are taken first as urgent ones (see the rules above). When the rival clears one, that incident ends there |
| `326_npc_travel` | The rivalry goes on while the rival is traveling. The raised Lv shows in its list |
| `311_npc_profile_memory` / `317_reputation` / `321_area_chronicle` / `403_npc_social_memory` | They all add text to the conversation context, and work together |
| `337_conversation_affinity` | Affinity moves in conversations, so the "affinity" way to soften the attitude also works by talking. Talking to the rival only raises it up to the "Affinity ceiling from talk" (default 30, one stage of attitude). Talking alone gets you as far as "Wary" |

## Settings

Change them on the MOD's own screen, opened with "Settings..." in the GUI.
There are eight tabs: Arrival, Rivalry, Contest, Showdown, Attitude, Approach and Texts hold the settings, and Status shows the record of the rival.
Texts have multi-line fields, with the variables you can use and a sample filled in with made-up names.
On the Status tab you choose a record (one per world and protagonist) and see the rival, attitude, reason for the rivalry, arrival narration, wins and losses, the quest they are after, rest, the recent race, and hidden quests.
"Delete Records" starts over from the draw (use it after closing the game; if you delete them while it is running, what the MOD remembers is written back at the next save).
"Pick another rival" is for when you do not like the current rival (also after closing the game).
It drops the current rival, puts them among the people the draw never chooses again, and the next time you load that world another adventurer is chosen right away without a draw (the arrival narration is written again).
Wins and losses, attitude and the record of the race go back to the start, and quests the rival cleared stay cleared.
It cannot be used with two or more rivals (add or drop them in the game under "Choose a rival").

| Setting | Default | Meaning |
| --- | --- | --- |
| Quests before a rival can appear | 2 | The draw starts once you have cleared this many quests |
| Chance a rival appears (%) | 50 | Drawn each time you clear a quest |
| Let the LLM write the entrance | ON | If OFF, the template narration and reason are used |
| The rival can fail | ON | If OFF, the rival always clears the quest at the deadline |
| Base success chance (%) | 60 | Success rate when Lv and difficulty are equal |
| Success chance per level (%) | 3 | |
| Days until the rival tries (min / max) | 20, 40 | |
| Days before the next mark | 10 | |
| Days the rival rests after failing | 30 | |
| How far above its level the rival aims | 10 | Up to a difficulty of the rival's Lv plus this |
| Go for urgent quests first | ON | If a quest that gets worse when left alone, such as a town incident, is posted, the rival goes for it first wherever it is. If OFF, only quests in the town you are in and the rival's home town are chosen from |
| Levels gained per cleared quest / Rival level cap | 1 / 99 | At 0 the level does not rise |
| The rival proposes contests | ON | If OFF, there are no contests (a contest already running goes on to the end) |
| Show "Challenge a rival" at the guild | OFF | Even if OFF, the contest screen opens from "Rival Adventurers" in the list at the bottom left |
| Quests needed to win a contest | 3 | 2 to 5. Applies from the next contest proposed |
| Days until the next contest | 30 | Days left between contests after a result or after you decline |
| Lowest / highest success rate during a contest (%) | 40, 75 | |
| Gold at stake (%) | 50 | Share of the reward for a quest with a difficulty equal to your Lv. At 0 you pay nothing when you lose |
| Let the LLM write the stake and the remarks | ON | If OFF, no item is staked and both sides stake gold. The remarks come from templates |
| The rival comes to stop your crimes | ON | If OFF, the rival never comes to stop you |
| Weight of crimes that brings the rival | 15 | Total of known crimes not yet atoned for (petty 1, theft 3, sabotage 5, robbery 8, killing 12) |
| Days a beaten rival is away | 30 | When you win the first showdown. During this time the rival is not seen and goes after no quests |
| The rival keeps up with you | ON | Even if OFF, the rival matches your strength in a showdown |
| Rival HP / Rival damage / Extra rival HP per companion in a showdown (%) | 125, 20, 75 | The damage is only used when `319_battle_tactics` is installed, in place of the value of 319 |
| Wins per softer stance | 1 | One stage per this many quests you clear first. At 0, wins do not move it |
| Cleaning up softens the rival | ON | One stage when you clear a quest the rival failed (once per failure) |
| Affinity per softer stance | 30 | One stage each time affinity passes this step. At 0, affinity is ignored |
| Affinity ceiling from talk | 30 | With a MOD that moves affinity in conversations, talking to the rival alone does not raise it above this. It does not affect decreases |
| Days the locals gossip | 90 | At 0 there is no gossip |
| Chance the rival speaks first at the guild (%) | 30 | When there is a topic. At 0 the rival never speaks first |
| Topics (first meeting, named by you, the rival took a quest, you beat the rival, you cleaned up after the rival) | | Goes into the prompt for the opening line. `{player}` and `{title}` are filled in |
| Templates (narration, reason, suffix, announcements, attitude texts, texts added to conversations) | | `{name}` `{player}` `{title}` `{days}` `{known}` and others are filled in |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| No rival appears | The `draw:` lines in `out\rival_adventurer.log`. `waiting for` means you have not cleared enough quests, `missed` means the draw missed (it draws again at the next clear), and `no adventurer` means the list of adventurers is empty |
| The arrival narration does not show | The `intro:` and `mod_rival_adventurer_intro` lines in the same log. If the narration is written, it shows the next time you open the board |
| The rival goes after nothing | The `aim` lines in the same log. Either no quest is within reach (all are harder than Lv plus the range), or the rival is resting or waiting |
| The board has neither quests nor the button to search for quests | Check whether a `board: active quests` line is there. If it is not, this is a bug; please report it with the log |
| No contest is proposed | "The rival's next move" on the contest screen shows the town where the rival waits, or how many days are left. If they do not speak to you at that town's guild, see the `contest:` lines in the same log (if `ready` is there, the contest is prepared) |
| The staked item does not suit the rival, or you received gold instead of an item | The `mod_rival_adventurer_contest` line in the same log. If the answer cannot be read as an item, gold is staked |
| You want a taken quest back | Disable the MOD. Deleting the records (`state\rival_adventurer\`) starts everything over, including wins and losses |
| You do not like the rival | Add someone else under "Choose a rival" and drop the previous one |
| You cannot drop a rival | The opponent of a contest cannot be dropped until it ends. While your crimes bring the rival to stop you, no one can be dropped (you can after you atone or finish the showdown) |
| An adventurer who should be in the list does not show under "Choose a rival" | Companions, the dead, and people away on a journey or resting are not shown |
| No one appears after picking another rival | If all adventurers have been dropped, the log says `no adventurer is left to choose` and you stay without a rival. Name one under "Choose a rival" to bring them back |

<!-- ja-source: 0=da39a3ee5e 1=2e978d1793 2=e1e4c8cca2 3=ecba1fe690 4=8a1079b678 5=1b9ec74f79 6=b5ab435a4b 7=24c4b6d7c4 8=04dfcd552b 9=d7eee79950 10=585efe5b31 11=b1178fdc68 12=4498ee444a -->
