# `336_crime_overhaul`: Crime overhaul

In the game without MODs, the only reward for crime is the money and goods the LLM produces on the spot in a free action, and both the amount and whether it is given at all are left to the LLM.
This MOD increases the take from crime, makes the weight of a bounty affect daily life, and adds options before and after you are caught.
Each feature can be turned OFF individually in the settings.

| Feature | What happens |
|---|---|
| Theft earnings | Adjusts the amount from theft in a free action, using the reward of a quest in that land as a guide |
| Shops cower and lower prices | In shops in a land where you are wanted, buy prices go down and sell prices go up. Shopkeepers who are close to you do not cower |
| Statute of limitations | The lawfulness of lands you are away from returns to normal over time |
| Pay off your bounty at the office | At the office of a land where you are wanted, paying a fine clears the bounty in that land |
| Bounty hunters | While you are wanted, bounty hunters come after you across lands. Defeating them gets you an advance on the bounty. Guild adventurers and former companions may come too |
| No guards or hunters in the underworld office | Even while wanted, guards do not spot you when you enter an underworld office. Bounty hunters do not come inside either |
| Steal in shops | You can steal a shop's goods on the trade screen. Stolen goods cannot be sold at the shop you stole them from, and sell for half at other shops |
| Fence | At an underworld office, you can sell stolen goods for 70% of the regular price |
| Underworld jobs | Take underworld jobs paying 5 to 10 times as much from the `Underground Request Board` (`裏の依頼掲示板`) at an underworld office |
| Outlaws for hire | At an underworld office, hire runaways, syndicate members, and professionals. On the underworld jobs they specialize in, you are wanted less |
| Bribing guards | When a guard spots you, you can press money into their hand and get let go |
| Companion reactions | When you commit a crime, companions who were there tell you what they think later. If you cannot come to terms, they may leave. Can be turned off in the settings |
| When you are caught | Before the trial, you are separated from your companions, and the party disbands. Can be turned off in the settings |
| Trial overhaul | A plea message, a lawyer, a plea deal, a bribe, mitigating circumstances, and acquittal depending on your plea |
| Jailbreak | While serving a sentence, build up preparations and break out of the cell by fighting the guards |
| Cellmate | At the start of a sentence, a prisoner enters your cell. If you become close, they help in the jailbreak and can be hired after release |
| Escape from the execution ground | When sentenced to death, take on an escape dungeon with the help of someone close to you |

"The weight of a bounty" is how far below 0 the lawfulness is (a lawfulness of -20 is a weight of 20).
Many of the amounts are based on "the reward of one quest in that land" (4,234G in a land of difficulty 30).
All the numbers below are default values.

## Theft earnings

```text
[Free action] Pry open a shop's safe and take the money inside
... (the game's narration)
Your theft earnings came to 2,117 gold in total.
```

In the summary at the end of the action, the LLM judges the scale of the money stolen from 0 to 4 (the LLM is not called separately).

| Scale | Example | Guide (relative to the reward of one quest) |
|---|---|---|
| 0 | No money taken (assault, goods only, failure, proceeds from selling goods) | None |
| 1 Small change | Picked a purse | 5% |
| 2 A fair sum | A shop's register, one person's money on hand | 20% |
| 3 A large sum | A shop's safe, a wealthy mansion | 50% |
| 4 A fortune | A bank or a lord's treasury | 100% |

If the amount the LLM gave is under 50% of the guide, it is topped up to that (if it gave nothing at all, the guide as is), and if it exceeds 200%, it is cut down to that.
Thefts that went unnoticed are also counted. Theft of goods is not covered.
Proceeds from selling goods are not covered either, and the amount is not adjusted even if you sell stolen or looted goods.

## Shops cower and lower prices

In shops in a land where you are wanted, buy prices go down and sell prices go up by the weight of the bounty × 0.5% (up to 30%).
One line appears when you enter a shop. The prices change only while you are in that land, and are not written to the save.

```text
The shopkeeper noticed the face on the wanted poster and, frightened, revised the prices. (Buy price -10%, sell price +10%)
```

If the shopkeeper's affinity is 20 (`Doesn't dislike` (`嫌いではない`)) or higher, they do not cower and the prices are as usual.

```text
〈店主の名前〉 noticed the face on the wanted poster but dealt at the usual prices.
```

If `341_shopkeeper_attitude` is installed, how the shopkeeper responds (cowering, unfazed, or taking advantage) is decided by that MOD from the shopkeeper's personality and their relationship with the protagonist.
The rate (weight of the bounty × 0.5%, up to 30%) is used as set in this MOD's settings.

## Statute of limitations

While you are away from a land where you were wanted, the lawfulness of that land recovers by 10 every 3 months (up to the normal 10).
The days of area travel also count as days away, and a remainder under 3 months is carried over. New crimes are added to the value after recovery.

It stops during a nationwide bounty.
If the total of the bounty weights of all lands is at or above the "total bounty weight at which hunters come" (default 40) of "Bounty hunters", it stops at the point where the total reaches that value, and bounty hunters keep coming (beyond that, it is the fine at the office).
If you have shaken off the hunters or the setting makes hunters not come, it does not stop.

| Lawfulness | Over time |
|---|---|
| -30 in one land only | -20 → -10 → 0 → 10 |
| -170 in one land only | -160 → ... → stops at -40 |
| -30 where you are, -30 in a land you left | The land you left stops at -10 (total 40) |

## Pay off your bounty at the office

If you are wanted in that land (the lawfulness is below 0), `Pay off your bounty by paying the fine` (`罰金を納めて手配を解く`) appears among the office's choices.
When you press it, it shows the amount and asks for confirmation, and if you pay, the lawfulness of that land returns to normal (10).

```text
[Office]  Browse jobs / Issue citizenship / Pay off your bounty (10,000G) / Leave / Talk
                                              ↓
                        Pay 10,000 gold / Never mind
                                              ↓
                        Money -10,000 / The bounty in this land has been cancelled
```

- Only the bounty of the land you are in is handled. The bounty of another land is paid at that land's office
- The fine is 1000 gold per point of lawfulness below 0 (3,000 gold at a lawfulness of -3)
- If you do not have enough money, nothing happens (money and lawfulness do not move)
- When you enter the office while wanted, one line about it appears
- If you quit before the game saves after paying, both the fine and the cancellation of the bounty are undone together

The record goes to `out\office_pardon.log`.

## Bounty hunters

If you keep traveling while wanted, bounty hunters after the reward block your way.

```text
[You arrived at Sunlit Fort]
Hunters after the bounty on your head block your way.
                ↓
Battle (3 enemies. Strength is decided by the weight of the bounty)
                ↓  If you win
From the fallen hunters' purses, you took 2,700 gold, the advance on your bounty.
```

What appears is the battle with guards that the game itself sends against those who are wanted.
This feature decides only "when they come", "how strong they are", "what they are called", and the advance when you win, and
the battle, the loot, and the summary after the battle are as in the game.

There are two conditions for them to come, and they come if either is met.

| Condition | Default |
| --- | --- |
| Lawfulness of the land you are in | -20 or below |
| Total of the lawfulness values of all lands | -40 or below |

- Because of the total, they follow you even if you flee to a land where you are not wanted. A land where you are not wanted (normal 10) does not count toward the total
- At every scene where the condition is met (by default, when you arrive in a land and when days advance), a 30% draw is made, and once they come, they do not come again for 10 days in the game
- Strength is decided by the total weight of the bounty. While the bounty is light, it is the same as the game's own guards (level 21), and at a total of -55 it reaches the cap of level 76. The number of enemies is decided by the game (3)
- If you win, you get 30% of the reward of one quest at the hunters' difficulty as an advance. Times you fled or lost, and the game's own guards, are not covered
- Defeating hunters does not lower the lawfulness. In the game without MODs, fighting guards lowers the lawfulness of that land by 10, so the part for the land where the hunters appeared is restored. You can turn this off in the settings, but after a battle with one of the "Adventurers as bounty hunters" below it is always restored
- They do not interrupt during a battle, a conversation, or a scene made of several stages such as a stay or training, and come after the scene ends. If they cannot appear even after the screen changes 20 times, that attempt is given up
- They do not come while you are serving a sentence. After release, they come after a 10-day gap
- A time when the game's own guards appeared also counts as one encounter, so guards and hunters never come in a row

The days until the next hunters are counted by how much the calendar actually advanced.
The counted days remain in `state\bounty_hunter\<世界名>.json`.
If you start a new protagonist in the same world, the previous protagonist's part moves to `state\_retired\`.

| Symptom | Where to look |
| --- | --- |
| Hunters do not come | The record `out\bounty_hunter_send.log`. If the condition is met, one line remains for each time the draw missed and each time the gap was being kept. If there is not even one line, the condition is not met (the lawfulness can be seen per land in the character sheet of `121_ui_character_sheet`) |
| They come even after clearing the bounty | The bounty of another land remains in the total. Clear each land at its office, or raise the total's threshold |
| The bounty got heavier after defeating them | Check whether the record has `手配度を戻した` (lawfulness restored). If `書き戻せなかった` (could not write back) appears, your build holds the lawfulness differently |
| The name is still `衛兵` | `（N体を賞金稼ぎに改名）` (N renamed to bounty hunters) in the record. A guard that the game itself sent stays `衛兵` (Guard), which is correct |

### Adventurers as bounty hunters

When bounty hunters come, there is a 50% chance that an adventurer living in the world comes alone in place of the usual hunters.

```text
〈Name〉, a former companion, steps into your path. They say they came for the bounty on your head.
                ↓ A conversation with 〈Name〉
Accept the challenge / Talk them out of it / Pay more than the bounty (9,436G)
```

- Those chosen are adventurers within 10 levels of the protagonist, and former companions (of any level).
  If no one fits, the usual hunters come. Companions with you now, your family, and outlaws are not chosen
- They appear with the same strength as the protagonist (or their own, if they were already stronger)
- `Talk them out of it` and `Pay more than the bounty` appear only for a former companion.
  The chance of talking them out of it depends on that person's affinity and how you parted (5 to 80%), and you can try it only once
- Someone who left with a grievance is not moved by money
- They do not die when you win. They are not seen for 90 days, and then return to their former life. You get the advance on the bounty as with the usual hunters
- If you lose, it is game over. However, each former companion leaves once without finishing you off
- Whether your companions fight beside you, leave, or take the other side follows "Companion reactions"

## No guards or hunters in the underworld office

In the game without MODs, every time you enter a facility in a land where you are wanted, a guard may spot you, and the underworld office is no exception.
With this feature, you are not spotted by guards when entering an underworld office.

- Only during the movement into an underworld office, the lawfulness of that land is treated as normal. After entering, the lawfulness is as it was (the fine and the hunters' condition do not change)
- Even if the game saves midway through the movement, the original lawfulness is written to the save
- Hunters do not come inside an underworld office. Even if hunters are decided while you are inside, they come as you leave the office (if you do not leave before the screen changes 20 times, that attempt is given up)
- Beyond the office (the town streets and so on), you can still be spotted by guards and hunters as before

The record goes to `out\crime_overhaul.log` (the `sanctuary:` lines) and `out\bounty_hunter_send.log` (`出るまで待つ` (wait until you leave)).

## Steal in shops

When you right-click a shop's item on the trade screen, `Buy` (`購入`) and `Steal` (`盗む`) appear (they do not appear for the goods of a shop built by a MOD).

```text
Steal → Steal (item)  Success 39%  Detection 48%  [Yes] [No]
          ↓
Dexterity check ── success → the item enters your inventory
    └ failure → Wisdom check ── success → you back off (nothing happens)
                      └ failure → "Thief!" the trade window closes and a battle with guards starts
```

- The chance of lifting it is 30% at Dex 15, plus 3% per point (up to 90%).
  It drops (10% each time) the more you continue at the same shop on the same day, and for items that are larger, more expensive, or of higher rarity (down to 5%). What you accumulated by continuing returns as the date advances
- The chance of being noticed is found by the same formula from Wisdom. The confirmation screen shows the chance of lifting it and the chance of being caught
- The guard battle is the game's own, and fighting it lowers the lawfulness of that land by 10 (the game's rule)
- Stolen equipment disappears from the shelf. Healing potions and tools are recreated by the game the next time you open the shop
- Stolen items cannot be sold at the shop you stole them from. When you press `Sell` (`売る`), the protagonist notices and calls it off, and the item stays in your inventory
  (the line shown is "...No, (item) is something I stole from this shop. If I sell it here, they'll know I stole it.").
  At other shops, the buying price for stolen goods is half the regular amount
- A stolen item put in storage or handed to a companion is still stolen when it comes back to you

## Fence

`Sell stolen goods` (`盗品を売る`) appears at an underworld office (only when you have stolen goods).
When you press it, the trade screen opens (the heading on the left is `Fence` (`買取`)), and stolen goods are bought at 70% of the regular price. The way to sell is dragging, the same as at a shop.
As at a shop, you can haggle in the input box (you can sell at the amount the keeper agreed to).

- The regular amount is the amount when selling the item as a non-stolen item at a shop in that land
- With a syndicate member among your outlaws, the fence pays 85%
- Items that are not stolen are pushed back, and you cannot buy back what was bought
- It does not appear during the lockout caused by selling out an underworld office in a plea deal

## Underworld jobs

When you press `Underground Request Board` at an underworld office, a list in the same form as the guild's board appears.
The quests are in the same dungeons as the game's normal quests, and the acceptance screen is as in the game.

```text
[Underground Request Board]  〈job title〉 ... / Look for a job / Cancel
                ↓  Accept a job and finish it
You received a 20,000 gold reward. (8 times the base reward of 2,500)
The authorities of 〈town〉 have begun hunting whoever did the robbery. (Lawfulness -20 → -40)
```

| Type | What you do | Unlocked after (jobs finished) | Reward | Lawfulness | Cover-up cost |
|---|---|---|---|---|---|
| Smuggling | Bring in contraband | From the start | 5x | -10 | 10% |
| Grave robbing | Plunder forbidden tombs and ruins | From the start | 5x | -10 | 10% |
| Sabotage | Burn or blow up warehouses, forts, and sluice gates | 2 | 7x | -20 | 20% |
| Jailbreak assistance | Take a prisoner out of a prison | 2 | 7x | -20 | 20% |
| Robbery | Break into mansions, caravans, and safes | 4 | 8x | -20 | 20% |
| Assassination | Eliminate a target | 6 | 10x | -30 | 30% |

- The type is chosen from among those you can take. The reward is the game's reward at the time of return multiplied by the multiplier, and finishing the job lowers the lawfulness of the quest's town
- Jobs finished in every town are counted together. When new types open, word comes from the office's keeper
- If you turn on `Cover up the evidence` before taking a job, part of the reward goes to it and finishing the job does not lower your lawfulness. It is paid when you finish, and a job you give up on costs nothing. The next job starts with your last choice
- Even with the cover-up, there is a 50% chance that rumors spread through the town (when either of the two MODs below is installed). If you finish the job with an outlaw in your party, the chance is halved to 25%. The screen before you accept shows the current chance. Unlike being wanted, a fine or the passing of time does not clear them
  - In a world where `339_town_factions` is enabled, how that town's faction regards you falls by half of the lawfulness you avoided losing (5 for smuggling and grave robbing, 10 for sabotage, jailbreak assistance, and robbery, 15 for assassination).
  - In `317_reputation`, you gain the same amount of notoriety, and the rumor becomes material for your reputation in that town
- You switch the cover-up by pressing `Cover-up: no` below the accept button
- With outlaws in your party, the lawfulness you lose and the reward change (see the next section). The acceptance screen shows the values with your current companions counted in
- `Look for a job` appears only when you have fewer than 2 unfinished underworld jobs (the same rule as the guild board)
- An underworld job is withdrawn and disappears from the list after the length of one stay at an inn plus a third of it (7 to 30 days): 120 days when a stay is 3 months, 14 days when it is 1 week. The number of days is set when you look for the job. If you are in the middle of taking it, it waits until you return, and if you come back without finishing it, it is withdrawn the next time days advance or you open the office list
- It does not appear on the guild board
- If `301_quest_from_conversation` is installed, an underworld job you finished reaches the conversation with the office's keeper. The townspeople do not learn who did it, and it reaches them as a rumor that something like that happened (the same for the escape from the execution ground, and the person who guided you knows)
- The `Underground Request Board` is a slot the official game has not implemented. If the official game implements it, this MOD does not touch the slot, and underworld jobs no longer appear

## Outlaws for hire

From `Outlaws for hire` (`裏稼業の冒険者`) at an underworld office, you can hire adventurers who specialize in criminal work.
They are not registered at the guild, and they never turn a job down because it is a crime.

```text
[Outlaws for hire]  〈name〉 Lv24            〈name〉 Lv27            Ask for an introduction / Cancel
                    Specialty: Jailbreak    Specialty: Smuggling
        ↓ Press one and a conversation starts
Runaway (specialty: Jailbreak): On their specialty, half the lawfulness loss / Costs half the usual price to hire / ...
        ↓
Hire them by the same procedure as the guild's adventurers
```

There are three backgrounds, each with different effects.

| Background | Who they are | Benefit | Cost |
|---|---|---|---|
| Runaway | Someone on the run for what their own greed or anger made them do, who can no longer take honest work | Costs half the usual price to hire. Half the lawfulness loss on underworld jobs of their specialty | While they are with you, bounty hunters are 1.5 times as likely to come |
| Syndicate | One of an underworld organization that runs on turf and saving face | The fence pays 85% instead of 70%. Half the lawfulness loss on underworld jobs of their specialty | 10% of the reward of underworld jobs goes to the syndicate |
| Professional | Someone who chose crime as a trade and lives by skill alone | You are not wanted for underworld jobs of their specialty | Costs twice the usual price to hire |

- The specialty is one of the six types of underworld jobs
- The effects work only while they are with you. Having several people of the same background does not add up
- With an outlaw of any background in your party, a job with the evidence covered up is less likely to become a rumor (half the chance, whatever their specialty)
- Up to three people per office. While there is room, `Ask for an introduction` (`口利きを頼む`) brings in one more (a person created on the spot. The LLM writes the name, the background, and the personality). Most come from other towns and villages or are drifters with no fixed home, and at most one person per office is a local. Names follow those of the people living where they were born. The three people at an office never share a former trade, temperament, habit, code, or look. Those you have hired also count toward the three
- If you do not like someone, `Dismiss` (`帰ってもらう`) in the conversation frees the seat. You never meet them again, and anything you gave them is gone too
- Someone you part with after hiring is back among the people at their office the next time you visit it, and you can hire them again
- They do not appear during the lockout caused by selling out an underworld office in a plea deal

If you choose `Detailed window` for `How outlaws are shown` in the settings, a screen that lines up faces, manners, backgrounds, codes, estimated hire prices, and effects in three columns opens instead of the list of choices.
The people, the effects, and the way of hiring are the same either way.
Portraits of people you have not talked to yet are made one at a time while the screen is open.

Outlaws are not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone, along with the items you gave them, even if they are in your party. Put it back and they return.

## Bribing guards

When a guard spots you in a land where you are wanted, `Bribe them` (`金を握らせる`) appears below `Surrender quietly` (`大人しく捕まる`) and `Resist!` (`抵抗する！`).
In the game without MODs too, you can write a bribe in the input box, but the judgment is left to the LLM and the chance is not shown. This one is a Charm check, and the chance is shown on screen.

```text
Bribe them (24,216G, 28% chance)
  Accepted → "...I saw nothing today" → you return to where you were
  Pushed back → "Trying to buy an officer? You've got nerve. Come with me"
                   Surrender quietly → trial (because of the bribery, the sentence is 5 years longer. The bribe to the judge does not appear)
                   Resist!           → the game's own guard battle
```

- The amount is the reward of one quest, and you pay whether it is accepted or pushed back. If you cannot pay, it does not appear
- The chance of being let go is 50% at Charm 15, plus 3% per point, and down 0.5% for each weight of the bounty in that land (5 to 95%)
- Even if you are let go, the bounty remains
- Even if you reload after being pushed back, the bribe no longer appears

## Crime record

All that the game without MODs keeps is the lawfulness of each land, and misdeeds that did not get you wanted are kept nowhere.
This MOD records each crime the protagonist commits.
The record itself is not shown on the screen.

- It records crimes committed in a free action, theft in shops, finished underworld jobs, jailbreaks, and escapes from the execution ground
- A crime has a grade (petty, theft, sabotage, robbery, killing) and a degree to which it is known

| How far it is known | When | Who knows |
|---|---|---|
| Found out | You became wanted, were seen, or were confronted | Anyone |
| Rumor | An underworld job that became a rumor despite the cover-up, a crime you are suspected of | Anyone |
| Secret | No one noticed, or an underworld job that did not become a rumor | Only the companions who were there |

- The person you talk to is told only of the crimes that person knows about
- When you pay a fine, serve your term, or are acquitted, the crimes known in that land count as atoned for. Those who remember an atoned crime still remember it
- When a companion who knows a secret leaves with a grievance, that crime becomes a rumor
- Of the crimes from before this feature was added, only those of the lands where you are wanted now and those behind the notoriety of `317_reputation` are carried over

The record stays in `state\crimes\<世界名>×<主人公>.json`.

## Companion reactions

When you commit a crime, companions who were there tell you what they think later.

```text
[You arrived at a facility]
〈Companion〉: Could you spare me a moment? ...It's about the innkeeper, a month ago.
                ↓ When the conversation ends
〈Companion〉 seems to have accepted it. / 〈Companion〉 still doesn't seem to accept it.
```

- Once 30 days have passed since the crime, there is a 50% chance they speak to you as you enter or leave a facility. If the draw misses, it is drawn again 30 days later
- Each companion speaks once per grade of crime (theft, sabotage, robbery, killing). A companion who accepted a heavy crime does not bring up lighter ones. They do not speak to you about petty crimes
- Whether they accept it or still resent it is decided from what was said and the companion's personality
- For crimes heavier than theft, a companion may leave on their own if you talk it over and still cannot come to terms
- Outlaws only give their impressions of the job and hold no grievance
- A companion who belongs to a faction of `339_town_factions` confides that they are torn between the two when that faction is sending assassins after the protagonist

When a rival or a former companion blocks your way, each of the companions with you also decides where they stand.

| Companion | What they may do |
|---|---|
| Has accepted it, or has not talked about it yet | Fight beside you |
| Still resents it (theft, sabotage), or learned of the crime for the first time there | Fight beside you, leave |
| Still resents it (robbery, killing) | Fight beside you, leave, take the other side (one companion at most) |

Companions do not leave in battles with the usual bounty hunters or guards, or in quest battles.

You can hire someone who left with a grievance again.
However, that person decides whether to agree by their own personality and feelings.
After a refusal, the answer stays the same until something changes, such as atoning for the crime, a rise in affinity, or the passing of days.

"How companions react to your crimes" in the settings decides how far this goes.

| Setting | They speak to you | They leave | They side with whoever blocks your way |
|---|---|---|---|
| Off | No | No | No |
| May leave | Yes | Yes | No |
| May turn on you (default) | Yes | Yes | Yes |

## When you are caught

When you are caught, you are separated from your companions before the trial, and the party disbands (in the game without MODs, companions follow you to the trial and to prison).

```text
You were separated from 〈companion's name〉, and the party disbanded.
```

- Companions return to the place where they were hired. They do not return even if you are acquitted or leave prison, so go and hire them again
- With "Part from your companions when arrested" OFF in the settings, the party does not disband
- Only your cellmate fights with you in the jailbreak, and only the person who guided you accompanies you in the escape from the execution ground
- While you are in prison, the contract of a rented house (`330_real_estate`) is terminated

## Trial overhaul

On the screen after the prosecution's demand for a sentence, the words you write in the input box and send become your plea to the judge (this is how the game without MODs works, but it is not shown on screen).
When you enter the trial screen, this is shown in the story text panel.
The judge and the prosecution are also given the weight of the bounty, your activity in that land, and your life record (mitigating circumstances).

On the trial screen, three options are lined up. Pressing one does not advance to the verdict and returns to the same screen.

| Option | Cost | Effect |
|---|---|---|
| Hire a lawyer | The reward of one quest | No death sentence, and the sentence is at most 70% of the demand |
| Plea deal (sell out the underworld office) | None | No death sentence, and the sentence is at most half the demand. For 1 year after you leave prison (from that day if acquitted), no underworld office gives you work. It appears only when you have finished an underworld job |
| Slip the judge a bribe | Twice the reward of one quest | A Charm check. If accepted, no death sentence, and the sentence is at most 30% of the demand. If pushed back, the sentence is 5 years longer |

When they are stacked, they multiply (for a lawyer and a plea deal, 0.7 × 0.5 of the demand). If the demand is the death penalty, it is counted on a basis of 20 years, and if the judge's sentence is lighter than that, the judge's sentence stays.
When the sentence is revised, one line appears after the verdict.

If a plea you wrote in the input box overturns the crime itself (concrete proof of a false accusation, self-defense, or backing for unavoidable circumstances), and the judge is convinced, you are acquitted.
One `Acquitted` (`無罪放免`) appears on the verdict screen, and when you press it you are freed on the spot, and since the same crime is never questioned again, the lawfulness of that land returns to normal (10).

- The path to acquittal opens only when you wrote a plea of 10 or more characters in the input box. The buttons `It's a false accusation.` (`濡れ衣だ`) and `All right.` (`わかりました`) alone do not open it
- It is not an acquittal when the demand is the death penalty, or when the bribe was pushed back
- Remorse, sympathy, apologies, and denials without grounds do not lead to acquittal. A lawyer, a plea deal, and a bribe only lighten the sentence and do not help toward acquittal
- Even if you are acquitted after offering a plea deal, the fact that you sold out the office does not disappear. For 1 year from the day of release, you are shut out of underworld offices

```text
The verdict is not guilty. The defendant was released.
This crime in (land) will never be questioned again. (Lawfulness -30 → 10)
```

## Jailbreak

During each year's screen while serving a sentence, `Attempt a jailbreak` (`脱獄を試みる`) appears.

```text
[Serving a sentence]  Serve sentence / Attempt a jailbreak (Prep 0/5)
              ↓
          Dig at the wall (Dex 95%, risk 10%) / Win over a guard (12,108G) / Scout a way out (Wis 41%, risk 10%)
          Break out (Prep 0/5) / Cancel
```

- Preparation costs that year of the sentence (one year passes, and the term is also reduced by one year). You can build up to 5
- Digging at the wall and scouting a way out are Dexterity and Wisdom checks. If you are exposed, the preparation is ruined and the term is extended by 2 years (exposure is 10% plus 5% per preparation)
- Winning over a guard is a preparation bought with half the reward of one quest, and it always bears fruit and never gets exposed
- When you carry it out, you fight the guards (the game's own guards). The opponents are 15% weaker for each preparation.
  If you win or get away, you get out of the prison, and the lawfulness of that land drops by 20. If you fall, it is game over
- In the breakout battle, you fight with a makeshift weapon (a sharpened piece of iron) and armor (prison clothes) in place of your confiscated equipment.
  Their strength is 30% of your current equipment. Types that are bare-handed or armorless are not given.
  When the battle ends, you return to your original equipment (the makeshift items do not enter your inventory)
- When you have served your term, or when you receive a new sentence, preparations are not carried over

## Cellmate

When a sentence begins, there is a 50% chance a new prisoner enters the same cell (a person created on the spot. The LLM writes the name, the crime, and the personality).
There are 16 ways they treat a cellmate: some share what they have, some are indifferent, some are show-offs, some are suspicious, and so on.
Names follow those of the people already in that land.
`Talk to 〈name〉` appears on each year's screen, and you can talk through the game's conversation (the year does not advance).

- Each year spent in the same cell raises affinity by 10
- At affinity 40 or higher, they join you in the breakout and fight together, and remain a companion after leaving prison. If they fall in battle, they leave as a companion's death
- When the protagonist leaves prison, the prisoner also leaves prison and joins the adventurers at that town's guild (you can hire them by the game's procedure)
- Even after hiring, they remember and talk about having been in the same cell. If affinity reaches 60, they can also be the guide for the escape from the execution ground
- One at a time. They do not appear when you are caught in a town with no guild

The cellmate is not written to the save or to the world's data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
Remove the MOD and they are gone, along with the items you gave them, even if they are in your party. Put it back and they return.
If you save in the middle of a conversation with them and remove the MOD, you continue from the screen before the conversation.
Cellmates you met up to version 9 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

## Escape from the execution ground

When sentenced to death, if there is a person with affinity 60 or higher (a companion or an acquaintance), `Gamble on 〈name〉's help` appears below `No way!` (`嫌だ！`).
When you press it, an escape dungeon set in that town's prison and execution ground starts without going through the acceptance screen.

- Only the person who guided you accompanies you (they join the party when you press it)
- The difficulty is "the higher of the land's difficulty and the average level of the protagonist and the guide, plus 10" (capped at 76). A strength that does not assume you will clear it
- If you clear it, you escape outside, and the lawfulness of the land where you were caught drops by 30 (there is no reward). If you withdraw, you are executed, and if the party is wiped out, it is game over
- It does not appear when the death sentence was reduced to a prison term by a trial option

## Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
The 17 features above are listed on the left, and the items of the selected feature (ON/OFF, amounts, chances, and so on) appear on the right with their defaults and descriptions. They apply in every world.

Clearing a bounty at the office and the bounty hunters used to be separate MODs (`309_office_pardon` and `316_bounty_hunter`).
When you update to this version, the values chosen in those two are carried over to the same items of this MOD, and the one you had turned off also starts turned off in this MOD.
The "lawfulness counted as wanted" setting of `309_office_pardon` was removed. For the fine too, as for the hunters and the statute of limitations, a lawfulness below 0 counts as wanted (a value you had changed is not carried over).

The log from when this MOD runs goes to `out\crime_overhaul.log` (`out\` is created in the distribution folder when you start the game).

<!-- ja-source: 0=da39a3ee5e 1=85f47d7686 2=9ccb0b2a39 3=3d498557d9 4=544d29218b 5=c49d60d60d 6=296691aadd 7=94757ea1fe 8=c8548acdfc 9=99b55c6cc8 10=08b114f547 11=e9e58e0c8c 12=501cae70e3 13=0e5d52b7c9 14=f8291f8b3a 15=fd64717fed 16=30095ff168 17=c42ba9fc10 18=1cc62f1901 19=578246899e 20=ffa6c4e028 21=f5d9305f90 -->
