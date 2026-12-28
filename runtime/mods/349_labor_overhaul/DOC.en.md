# `349_labor_overhaul`: Jobs, incidents and tenure for labor

This MOD adds job types, incidents between shifts and per-employer tenure to the labor at the Town Office and the illegal labor at the underworld office.

In the unmodded game, labor offers just two choices at the Town Office, a short contract and a long contract, and a single condition at the underworld office. Pressing "Work" a fixed number of times pays a fixed amount.
Ability scores, the state of the town and where you worked do not matter.
As quest difficulty rises, wages fall further behind quest rewards, and late in the game even a long contract does not reach 20% of one quest.

With this MOD installed, what follows "Browse jobs" (`労働の募集をみる`) and "View Illegal Jobs" (`闇労働の募集をみる`) changes as described below.

## Labor at the Town Office

When you press "Browse jobs", a window shows the list of jobs in that town.
Each job is a card, and on it are lined up the employer's face and name, the pay for one term, affinity, the ability scores involved and the pay multiplier, the tenure rank and the days until promotion, and the contract buttons.
The header shows your labor record in this town, the days until the listings refresh, and the length of one term.

| Job | Content |
| --- | --- |
| `<Facility name>`'s `<role>` (`〈施設名〉の〈役名〉`) | A job at a facility with an owner in that town. Three are listed, and the lineup rotates every month. Pay changes with ability scores and tenure |
| Last job (`前回の仕事`) | The facility job you last finished in that town is also listed in months when it was not among the 3 chosen. It is not listed after you quit partway or after a job that was not at a facility |
| Day laborer (`日雇いの人足`) | Always listed. Pay stays at the base (it does not change with ability scores or tenure), and no incidents happen |
| Emergency work (`臨時の募集・〈出来事の名前〉の対応`) | Appears only while the town is in trouble (see the "Town incidents" section) |

Within the same month, the lineup does not change even if you reopen the list.

For each kind of facility, two ability scores that affect pay are fixed.

| Facility | Ability scores involved |
| --- | --- |
| Blacksmith | STR, CON |
| Inn | CHA, CON |
| General store | CHA, WIS |
| Specialty shop | INT, DEX |
| Medical facility | WIS, DEX |
| Guild | INT, CHA |
| Town Office | INT, WIS |
| Training hall | STR, DEX |
| Colosseum | CON, STR |

The role is one of two that are decided by your tenure rank with that employer (see the "Tenure" section), and it rotates every month.
When your tenure goes up, roles of the higher rank start to appear.
Even if your rank goes up in the middle of a contract, that contract's role name does not change.

| Facility | Apprentice | Journeyman | Veteran | Master |
| --- | --- | --- | --- | --- |
| Blacksmith | Errand hand, Fire tender | Striker, Finisher | Order clerk, Head artisan | Manager, Heir candidate |
| Inn | Kitchen hand, Room attendant | Server, Front desk clerk | Head of rooms, Cook | Deputy manager, Regulars' attendant |
| General store | Stocker, Delivery hand | Shopkeeper, Storekeeper | Buyer, Bookkeeper | Manager, Trade agent |
| Specialty shop | Caretaker, Unpacker | Salesclerk, Repairer | Appraisal assistant, Key accounts clerk | Connoisseur, Agent |
| Medical facility | Handyman, Receptionist | Nurse, House call attendant | Compounding assistant, Treatment hand | Stand-in healer, Head assistant |
| Guild | Board keeper, Runner | Receptionist, Record keeper | Assessor, Mediator | Head receptionist, Agent |
| Town Office | Messenger, Scribe | Counter clerk, Registry clerk | Surveyor, Examiner | Aide, Counter supervisor |
| Training hall | Equipment keeper, Groundskeeper | Sparring partner, Newcomer mentor | Instructor, Bout referee | Assistant master, Head student |
| Colosseum | Arena groundskeeper, Setup crew | Watchman, Waiting room attendant | Match coordinator, Head of security | Event planner, Agent |

When the setting "Seniority with each employer" (`雇い主ごとの勤続`) is turned off, one of the 8 roles appears.

Pressing a contract button on the card (short contract or long contract; the amount is the total up to completion, including the completion bonus) starts the contract, and each time you press "Work", the calendar advances and pay comes in.
In the unmodded game, the choice shows the amount including the bonus, but what you actually receive is the amount without the bonus.
With this MOD, if you serve to the end, a bonus is added (short contract 12.5%, long contract 25%) and the employer's affinity goes up (short contract +3, long contract +6).
If you choose "Quit early" (`途中でやめる`), no bonus is added, your tenure with that employer decreases by 240 days, and you cannot take that employer's work for 180 days.
During that time, that employer appears at the end of the list as a gray card, showing the days until they will hire you again.
You cannot hold a Town Office contract and an underworld office contract in the same town at the same time.
While one contract remains, you cannot take on work of the other kind.

## Pay

The pay for one term is the base pay multiplied by the following three.

| Multiplier | Rate |
| --- | --- |
| Ability scores | 1x when the average of the two that apply is 11, 2x at 30 (a straight line in between). Below 11 it drops, with a floor of 0.8x |
| Tenure | The table in the "Tenure" section |
| Town incidents | The "Town incidents" section |

With ability scores of 11, no tenure and no incidents in town, you get the base amount.
If you change the length of one term in the settings, pay is proportional to the length (30 days is one third of 90 days).

The base pay (for one 90-day term) is the higher of the unmodded game's pay and 20% of the reward of one quest of the same difficulty.
The unmodded game's pay does not grow with difficulty as much as quest rewards, so from difficulty 13 and above, 20% of the quest reward is the base.

| Difficulty | Unmodded pay | Reward of one quest | Base pay |
| --- | --- | --- | --- |
| 10 | 100 | 326 | 100 |
| 30 | 178 | 4,234 | 847 |
| 50 | 320 | 10,639 | 2,128 |
| 76 | 449 | 24,216 | 4,843 |

A long contract (8 terms, 25% bonus) with ability scores of 11 and no tenure comes to about 2 quests of the same difficulty.
The percentage can be changed in the settings, and at 0 it stays at the unmodded pay.

## Record in each town

As in the unmodded game, the base pay is decided by the highest difficulty of the quests the protagonist has cleared.
A protagonist who does no quests stays at difficulty 0, and one term of work brings it only to 6.

With this MOD, each time you finish a contract, your labor record in that town builds up and is added to the difficulty used for the base pay.

| Contract finished | Record gained |
| --- | --- |
| Short contract or emergency work | +2 |
| Long contract | +5 |

The record in one town rises up to +60.
You do not need to work consecutively, and even if you travel in between or work for a different employer, it is decided by the number of times you finished in that town.
Contracts you quit partway and illegal labor are not counted (the town record does apply to illegal labor pay).
Facility jobs, day laborer work and emergency work all decide their pay from the base difficulty, so all three go up.

| Record in that town | Protagonist who does no quests (difficulty 0) | Protagonist at difficulty 30 |
| --- | --- | --- |
| 0 | 6 | 847 |
| +10 | 100 | 1,447 |
| +30 | 847 | 2,963 |
| +60 | 2,963 | 4,843 (capped at difficulty 76) |

This is the pay for one term with ability scores of 11 and no tenure.
When you open the list, it shows "Your work record in this town is +30 (6 contracts completed)" (`この街での労働の実績は +30（務め終えた契約 6 回）`).

Tenure with each employer is a separate number, and it multiplies on top of the pay raised by the town record.

## Age

As in the unmodded game, one term gets longer as you get older, and when you are old you can no longer work.

| Age | Length of one term | Town Office | Underworld office |
| --- | --- | --- | --- |
| Up to 29 | The length in the settings (default 3 months) | Can work | Can work |
| 30 to 34 | 4/3x | Can work | Can work |
| 35 to 49 | Increases by 1/3 every 5 years | Can work | Can work |
| 50 to 54 | 8/3x | Can work | Turned away |
| From 55 | | Turned away | Turned away |

The pay for one term does not change with age, so the older you are, the longer it takes to earn the same pay.
At an age where you are turned away, the MOD's list does not appear, and as in the unmodded game, "You don't think you could work in your current condition..." appears and you can go on to "Beg on the street".
Even if you reach an age where you are turned away while working, you can work that contract to the end.

## Incidents between shifts

When you press "Work", an incident sometimes happens (by default 30% per term, regardless of the length of one term).
They include urgent errands, quarrels with someone at the same post, money that does not add up, talks about pay, and invitations to skim off goods you were entrusted with. There are 12 that can happen in any job, and 4 for each kind of facility.
They do not happen to day laborers.

An incident presents two or three choices.
A choice decided by an ability score shows the ability score used and the chance of success (for example, "Accept (CON 60%)" (`引き受ける(耐久 60%)`)).
The chance rises 3% for each point that ability score is above 11 (5% to 95%).

What moves with the result is these three: that term's pay, the days of tenure, and the employer's affinity.
If you accept an invitation to skim and fail, you are dismissed on the spot and your lawfulness in that land drops by 3.

One of the 4 incidents for each kind of facility is an incident where, if it goes well, you receive an item from the employer (for a blacksmith, checking the condition of a finished piece; for an inn, judging the stock purchase; and so on).
A new item is made and handed over (the items on the shop's shelves do not decrease).

| Facility | How it is made |
| --- | --- |
| Facilities with a lineup (general store, specialty shop, medical facility, blacksmith that has a lineup) | One item is chosen and made from that shop's lineup, with a shop buy price up to 2 times the pay for one term (the cheapest item if there is none). The AI is not used |
| Facilities without a lineup (inn, guild, Town Office, training hall, colosseum and so on) | The AI thinks of one item related to the facility and the employer's occupation, and it is made (the LLM is called once). The item's value is the difficulty of the quests in that land, the same yardstick as the shop's items |

The item's image and effects are attached by the same mechanism as the game's items.
When the item could not be made (for example, there was no reply from the AI), you receive instead a token of thanks worth 20% of the pay for one term.

## Tenure

Days worked build up for each employer.

| Rank | Days worked | Pay | That shop's buy price |
| --- | --- | --- | --- |
| Apprentice | 0 | 1x | Unchanged |
| Journeyman | 480 | 1.25x | 5% off |
| Veteran | 1,440 | 1.5x | 10% off |
| Master | 2,880 | 2x | 15% off |

When the employer at a facility is replaced by a different person, tenure at that facility returns to 0.
Day laborer work and emergency work have no tenure.

## Town incidents

If you have the town incidents MOD (`338_town_incidents`) installed, that town's incidents affect labor.

| State of the town | Effect on labor |
| --- | --- |
| A good incident (festival, bumper harvest and so on) | Pay goes up as the stage advances (1.1x, 1.2x, 1.3x). A stage where the economy has collapsed is 0.7x |
| A trouble | "Emergency work (`<incident name>`)" appears in the Town Office list |

Emergency work pays 1.5x, and the ability scores involved are CON and WIS.
If the setting for the length of one term is 30 days or less, that length is used, and if it is longer than 30 days, the contract is 30 days x 3 terms.
If you serve to the end, that incident moves one stage toward settling.
If you finish at the first stage, that incident settles.

## Illegal labor at the underworld office

When you press "View Illegal Jobs", a window shows the list of underground jobs.
On the left of each card is a picture showing the job, and at its lower right is the chance of a danger for each term at your current ability scores (danger level 2 is orange, 3 is red).
There are 4 pictures for each kind of job, and one is chosen each time you open the list.
The picture of the job you took is shown in the header of the strip throughout the contract.
The header shows the name and tenure of the employer at the office and the length of one term.
The card shows the pay for one term and the total for all the terms (no bonus is added).

| Job | Danger level | Pay | Danger likely to happen | Ability scores that reduce the danger |
| --- | --- | --- | --- | --- |
| Courier (`荷運び`) | 1 | 2x | Crackdown | DEX, CON |
| Lookout (`見張り`) | 1 | 2x | Retaliation | WIS, CON |
| Debt collection (`取り立て`) | 2 | 3x | Retaliation | STR, CHA |
| Inside informant (`内通`) | 2 | 3x | Betrayal | INT, CHA |
| Break-in guide (`侵入の手引き`) | 3 | 4x | Crackdown | DEX, WIS |

Pay is a multiple of the Town Office pay for the same term length.
Pay does not change with ability scores.
As in the unmodded game, once you take a job you cannot quit partway.

On each term, a danger may occur.
The chance, per 90-day term, is 10% at danger level 1, 18% at 2 and 28% at 3 (when the ability score is 11).
The higher the average of that job's two ability scores, the lower it gets, and at 30 it is 40% of that.
Below 11 it goes up (up to 1.3x).
The list shows the chance at your current ability scores.

When a danger occurs, choices to avoid it appear.
The base chance of success of the roll, with an ability score of 11, is 60% at danger level 1, 50% at 2 and 40% at 3, and it rises 3% for each ability score point.

| Danger | Choice | When it goes well |
| --- | --- | --- |
| Crackdown | Escape out the back (DEX) | You get the pay and tenure rises a little |
| | Blend into the crowd (WIS; base +10%) | Pay is halved |
| | Bribe them (pay one term's pay from your money, rolled with CHA; appears only when you can pay) | You get the pay. Even if they do not let you off, the amount you paid is not returned |
| Retaliation | Fight them off (STR) | You get the pay and tenure rises a little |
| | Settle with this term's earnings (no roll) | You do not get that term's pay, but nothing more is taken |
| | Go into hiding (DEX; base +5%) | You get the pay |
| Betrayal | Get ahead of them (WIS) | You are not sold out, and tenure rises |
| | Confront them (CHA; base -5%) | You are not sold out, and tenure rises |
| | Get out now (no roll) | You keep your earnings so far, and your lawfulness does not drop, but the job ends there |

If you could not avoid it, you take the following loss.

| Danger | What happens |
| --- | --- |
| Crackdown | You do not get that term's pay. Your lawfulness in that land drops by 2 for each danger level |
| Retaliation | You do not get that term's pay. In addition, 2 terms' worth of pay is taken from you |
| Betrayal | You lose what you earned so far in this contract, your lawfulness in that land drops by 1, and the job is cut off |

On a term where no danger occurred, an illegal labor incident happens with the same chance as at the Town Office (30% per term).
There are 8: an invitation to skim from what you were entrusted with, an urgent extra job, cleaning up after a partner's blunder, hush money, a stranger's request, a threat from another source, someone selling information on the officials' movements, and the employer's offer of a bonus. The results affect pay, tenure, the employer's affinity and lawfulness.

Each office also has its own tenure.
With each rank up, the chance of danger falls by 10% each (0.7x at Master), and Break-in guide appears in the list from "Journeyman" (`一人前`).

While the town is in trouble, pay for underground jobs is 1.3x.
If you serve an underground job to the end during that time, that trouble moves one stage toward getting worse.

## The contract strip

During a contract, a strip appears over the background.
The strip fits between the rows of choice buttons on the left and right, and does not overlap the buttons.

```text
[Face] Delivery hand at Silver Gray Tools  Long contract 6 terms, 40 days each                       Earned 1,029G
     Employer: Shopkeeper Mira  Tenure: Apprentice (350 days to promotion)   3 left  2,572G at full term (incl. bonus)
┌Term 1 343G┐┌Term 2 343G┐┌Term 3 343G┐┌Term 4 343G┐┌Term 5 343G┐┌Term 6 343G┐
│           ││ Incident  ││           ││ Next term ││           ││ Full +514G│
└───────────┘└───────────┘└───────────┘└───────────┘└───────────┘└───────────┘
```

- A finished term shows the amount received on that term and a mark for the result (the amount increased or decreased by an incident, "Got an item" (`品をもらった`), and for illegal labor "Safe" (`無事`), "Crackdown avoided", "Retaliation settled" (`仕返し 収めた`), "Withdrew" (`手を引いた`), "Crackdown", "Retaliation" and "Betrayal")
- The next term has a green frame, and a red frame for illegal labor, and shows that term's chance of danger and the danger likely to happen
- For a Town Office contract, the last term shows the amount of the completion bonus
- For a contract with so many terms that they do not fit in the strip, the terms become thin cells with the term number overlaid above the amount, and if they still do not fit, only the terms before and after the current one and the last term are shown (how many appear depends on the window width and the number of digits in the amounts)

## When you finish

When you serve a contract to the end, the employer's portrait appears in the same form as in a conversation and says a word to you.
The AI writes that word from the employer's personality and what happened while you worked (the LLM is called once).
For a contract in which your tenure rank went up, the strip shows "Tenure up" (`勤続が上がった`) with the pay multiplier and discount of the new rank.
When you press "You did it!" (`やった`), the portrait steps back and you return to the choices at the Town Office (or underworld office).

- Day laborer work and emergency work have no employer, so this scene is not shown
- For an employer whose portrait has not been drawn yet (for example, someone you have never talked to), only the word is shown

## Settings

You change the settings on the "Numbers and estimates" screen (`数の設定と試算`).
On the left, you enter the numbers as tables (short and long contracts, the 4 tenure ranks, danger levels 1 to 3).
On the right, estimates for those settings appear.
When you move the sliders for the highest quest difficulty, the record in this town, the average ability score and tenure, the pay for one term at the Town Office and its breakdown, the earnings of a contract, the comparison between unmodded labor and one quest, and the pay and chance of danger for each danger level of illegal labor change.
When you change a number on the left, the estimates on the right change on the spot, even before you save.
When you click into a field, the explanation and default of that item appear below.
With the "Period templates" (`期間のひな形`) buttons, you can fill in either the same terms as the unmodded game (3 months x 4 terms / 8 terms), or 1-month steps (1 month x 3 terms / 6 terms).
The amounts in the estimates are guides taken from a table in which the game's pay and rewards were measured at difficulties 0 to 76.

The main settings are as follows.

| Setting | Default | Meaning |
| --- | --- | --- |
| Days per work term at the office (`役場の「働く」1回の長さ（日）`) | 90 | The length up to age 29. The unmodded game is 90 (3 months). Pay is proportional to the length |
| Terms in the short contract / Terms in the long contract (`短い契約の回数 / 長い契約の回数`) | 4 / 8 | The unmodded game is 12 months and 24 months up to age 29 |
| Days per term of illegal labor / Terms of illegal labor (`闇労働の1回の長さ（日） / 回数`) | 90 / 3 | The unmodded game is 3 months x 3 terms |
| Pay as a share of a quest reward (%) (`依頼の報酬に対する賃金の割合（%）`) | 20 | Makes the base pay for 90 days this share of the reward of one quest of the same difficulty. It does not fall below the unmodded pay. At 0 it stays at the unmodded pay |
| Incident chance (%) (`出来事が起きる確率（%）`) | 30 | Per term. It does not depend on the length of one term. For illegal labor, only on terms where no danger occurred. At 0 none happen |
| Top pay rate from ability scores (%) (`能力値による賃金の上限（%）`) | 200 | The pay when the average of the ability scores that apply is 30. At 100, ability scores have no effect |
| Age rule (`年齢の決まり`) | ON | From age 30, a term gets longer every 5 years, and you are turned away from age 55 at the Town Office and 50 at the underworld office. The ages at the boundaries can also be changed |
| Labour record in each town (`街ごとの労働の実績`) | ON | Each time you finish a contract, the base pay in that town goes up. The amounts of increase (short contract 2, long contract 5) and the cap (60) can also be changed |
| Seniority with each employer (`雇い主ごとの勤続`) | ON | When OFF, tenure is not counted, and neither pay nor danger changes with tenure |
| Discount at the shop you worked for (`働いた店での値引き`) | ON | A discount on the buy price according to the tenure rank |
| Link with town events (`街の出来事との連動`) | ON | Works only when the town incidents MOD is installed |
| Illegal labor pay at danger 1 / danger 3 (%) (`闇労働の賃金・危険度1 / 危険度3（%）`) | 200 / 400 | Danger level 2 is in between |
| How often illegal labour goes wrong (%) (`闇労働の危険の起きやすさ（%）`) | 100 | Multiplies the chance of a danger. At 0 none happen |
| Base chance to avoid a risk (%) (`危険を避ける判定の基準（%）`) | 60 / 50 / 40 | Danger level 1 / 2 / 3, with an ability score of 11 |
| Show the job list in a window (`募集をウィンドウで出す`) | ON | When OFF, you choose the job and the contract length with choice buttons |
| Show contract progress as a strip (`契約の進みを帯で出す`) | ON | The strip during a contract |
| The employer appears when you finish (`務め終えたとき雇い主が出てくる`) | ON | The scene with the portrait and a word |
| The AI writes the employer's word (`雇い主の一言を AI が書く`) | ON | When OFF, it is a fixed word and the LLM is not called |

If you want to play with 1 term as 1 month, set the length to 30 and the number of terms to 3 and 6, and the contracts become 3 months and 6 months.

Every period and number that appears in this document can be changed in the settings.

| Group | Numbers you can change (default) |
| --- | --- |
| List | Number of facility jobs listed (3), interval at which the lineup rotates (30 days) |
| Completion | Bonus (short contract 12.5%, long contract 25%), affinity gained (3, 6) |
| Quit early | Tenure lost (240 days), days it stays off the list (180 days) |
| Tenure | Days to reach each rank (480, 1,440, 2,880), pay (125%, 150%, 200%), discount (5%, 10%, 15%) |
| Ability scores and rolls | Floor of pay when ability scores are low (80%), success chance gained per ability score point in a roll (3%) |
| Good incidents | Pay gained per stage (10%), cap (130%), pay at a collapsed stage (70%) |
| Emergency work | Pay (150%), length of one term (30 days), number of terms (3), number of stages moved toward settling when you finish (1) |
| Illegal labor | Chance for each danger level (10%, 18%, 28%), pay while the town is in trouble (130%), number of stages moved toward getting worse when you finish (1) |
| Results of danger | Lawfulness lost in a crackdown (2 per danger level), lawfulness lost in a betrayal (1) and tenure lost (90 days), amount taken in retaliation (2 terms' pay) |
| Items and money | Cap on the buy price of an item made from the lineup (2 times one term's pay), token of thanks instead of an item (20%), amount slipped to the guard (100% of one term's pay) |

## What remains in the game

- A contract in progress and tenure with each employer are recorded in `state\labor_overhaul\`, for each pair of world and protagonist
- Each time a contract ends, one line "Labor record" (`労働の記録`) is added to the protagonist's life record (the same form as unmodded labor)
- The record of a contract in progress also keeps the amount and result of each term (used for the strip and the employer's word; it is erased when the contract ends)
- If you remove the MOD, "Browse jobs" and "View Illegal Jobs" go back to the unmodded labor. The money you earned, the lawfulness that dropped and the affinity that rose remain
- If you remove the MOD in the middle of a contract, that contract is treated as if it never existed (the pay up to that point has been paid)

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| No facility jobs appear in the list and only day laborer work appears | There is no facility with an owner in that town, or only employers you quit on remain (they return after 180 days) |
| Pressing "Browse jobs" shows the unmodded screen | See whether lines are increasing in `out\labor_overhaul.log`. If they are not, the MOD is not loaded |
| The work screen closed and you returned to the Town Office choices | Press "Back to work" (`仕事に戻る`) in the Town Office (underworld office) choices to continue working from where you were |
| Emergency work does not appear | It appears only while the town incidents MOD is installed and a trouble is happening in that town. It does not appear for good incidents |
| The face field on a card says "Not met" (`未対面`) | That employer's portrait has not been drawn yet. It is drawn once you talk to them |
| The employer's word is always the same | There was no reply from the AI, or the setting "The AI writes the employer's word" is OFF. The reply remains in the `mod_labor_finish_line` line of `out\labor_overhaul.log` |

<!-- ja-source: 0=da39a3ee5e 1=8452cafcce 2=cb512a6b31 3=2ccd0b225b 4=657b754497 5=ef59c3138b 6=70c64347ca 7=350b07aedb 8=25d81adce5 9=c46704a90a 10=7579e2f812 11=8e04e62cc5 12=3253d21987 13=bcb73f243f 14=2035ed23ac -->
