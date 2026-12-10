# `316_bounty_hunter`: Bounty hunters come when you are wanted

> Disabled because `336_crime_overhaul` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Bounty hunters" function of 336 sends the same hunters (the DOC.md of 336). The setting values are carried over to the `HUNTER_*` / `BOUNTY_*` settings of 336.

If you keep traveling while wanted, bounty hunters after the reward block your way.

```text
[You arrived at Sunlit Fort]
Drawn by the bounty on your head, bounty hunters blocked your way.
                ↓
Battle (3 enemies. The strength is decided by the weight of the bounty)
```

What appears is the guard battle that the game itself sends against wanted people.
What this MOD decides is only "when they come", "how strong they are", "what they are called", and the advance payment on a win,
and the battle, the loot, and the post-battle summary are as in the game. It adds nothing to the save.

## There are two conditions to come (either one is enough)

| Condition | Default |
| --- | --- |
| Lawfulness in the land you are in | -20 or below |
| Sum of the lawfulness values of all lands | -40 or below |

Because of the sum condition, they follow you even if you flee to a land where you are not wanted.
The default thresholds come from the fact that killing one NPC moves the lawfulness by 10,
so one is not enough, and two or more make you an outlaw.
A land where you are not wanted (normal 10) does not count toward the sum.

The sum threshold is placed in the loader's integration API as the "nationwide wanted threshold" (`TECH.md` §3.3.9).
Other MODs that move the lawfulness can look at this threshold and act so as not to lift the nationwide wanted status.
When the chance is set to 0, or all the occasions for coming are turned OFF, the threshold is not placed.
The end of a hunter battle is also notified to the same integration API, with the result and the hunters' strength attached (other MODs can add something to hunter battles).

## Strength is decided by the weight of the bounty

```text
enemy level = 21 + total wanted weight      cap 76
```

While the bounty is light, it is the same as the game's own guards (level 21, HP around 230).
Stacked up to the cap, it becomes level 76 with HP around 800.
The weight is counted by how far below 0 the lawfulness is, so a total lawfulness of -55 reaches the cap.
The number of enemies is decided by the game (3; not configurable).

## Defeating them gives an advance payment

When you beat the hunters, you get an advance payment of "the reward of one quest at the hunters' difficulty x 30%".
The heavier the bounty, the stronger the hunters and the larger the advance.
Times you fled or lost, and the game's own guards, are not counted.

```text
You took 2,700 Gold, the advance on the bounty, from the pocket of the defeated hunter.
```

## Timing of appearance

The hunters are decided in the middle of travel or lodging, so they actually appear once the screen has settled.
They do not interrupt during battles, conversations, free input, or in the middle of a scene made of several stages such as lodging,
and are carried over until that scene ends (hunters decided in the middle of lodging come after the lodging ends).
If they cannot appear even after the screen changes 20 times while the scene continues, that occasion is given up.

They do not come while you are serving a sentence.
Hunters that had been decided when the sentence began are called off, and no hunters are decided until you leave the cell (release or prison break).
After release, the interval between hunters (default 10 days) is counted anew before they come.

Defeating hunters does not lower your lawfulness (default).
In the game without this MOD, fighting guards lowers that land's lawfulness by 10,
so left as is, hunters would bring more hunters. The same goes when the fight ends by fleeing.

It does not overlap with the game's own guard event.
An occasion where the game sent guards is also counted as one encounter,
so hunters never come right after (can be turned OFF in the settings).
Battles during quests and colosseum matches are not guards, so they are not counted.

The days until the next hunters are counted by the amount the calendar actually advanced.
The counted days remain in `state\bounty_hunter\<world name>.json`. If you start a new protagonist in the same world, the previous protagonist's data moves to `state\_retired\` and the new protagonist starts from zero.
If other MODs (`307_` / `314_` / `315_` and so on) change the days of travel or lodging, the days after the change are used.

| Setting | Meaning |
| --- | --- |
| Wanted weight in the current land that starts the hunt | Default 20 (= lawfulness -20 or below = the equivalent of 2 NPC killings) |
| Total wanted weight across all lands that starts the hunt | Default 40 |
| Chance per opportunity (%) | Default 30. Rolled at each occasion that meets the conditions. 100 always comes (for checking that it works), 0 never comes |
| Days to wait before the next hunt | Default 10 (in-game days). With 0, it rolls every time |
| Lowest difficulty of the hunters | Default 20 (= level 21, the same as the game's own guards) |
| Difficulty added per point of wanted weight | Default 1.0 |
| Highest difficulty of the hunters | Default 75 (= level 76) |
| Come when you arrive in a land | Default ON |
| Come when you arrive at a facility | Default OFF. The roll runs each time you walk around town, so if you turn it on, lower the chance |
| Come when days pass | Default ON. After training, resting, and travel. They come even if you stay put |
| Come during a free action | Default OFF |
| What the hunters are called | Default "Bounty Hunter". In battle, serial numbers are attached (Bounty Hunter 1 / Bounty Hunter 2 ...). Empty means the game's own (Guard) |
| Killing the hunters does not make you more wanted | Default ON. When OFF, each kill makes the bounty heavier (as in the game) |
| Hunters carry a purse | Default ON |
| Purse (%) | Default 30. The ratio to the reward of one quest at the hunters' difficulty |
| Give way to the game's own guards | Default ON. When OFF, it can occur right after the game's guard event |
| The line shown when the hunters arrive | Default "Drawn by the bounty on your head, bounty hunters blocked your way." Empty means nothing is shown and the battle begins |

## Troubleshooting

The record is `out\bounty_hunter_send.log`. One line is left each for times they came and times they did not, with the reason.

| Symptom | Where to look |
| --- | --- |
| The hunters do not come | If the conditions are met, occasions lost in the roll and occasions during cooldown are left in the record. If there is not a single line, the conditions are not met (the lawfulness can be seen per land in the character sheet of `121_ui_character_sheet`) |
| The hunters keep coming | Increase "Days to wait before the next hunt". The days are counted only by the amount the calendar moved, so they do not advance in scenes where the calendar does not move (during a quest) |
| They come even after I cleared the bounty | Another land's bounty remains in the sum. Clear it at each land's office (`309_office_pardon`), or raise the sum threshold |
| It was decided but they did not appear | `画面が20回変わっても出せなかった` (could not appear even after the screen changed 20 times) in the record. If decided while a scene continues, it is given up (it rolls again at the next opportunity) |
| The bounty got heavier after I defeated them | Check whether `手配度を戻した` (lawfulness restored) appears in the record. If `書き戻せなかった` (could not write back) appears, your build holds the lawfulness differently |
| The name stays `衛兵` (Guard) | `（N体を賞金稼ぎに改名）` (N enemies renamed to Bounty Hunter) in the record. Guards the game itself sent correctly stay `衛兵` |
| The strength does not change, the scene is rolled back, or the screens overlap | In every case a line with the reason is left in the record (`難易度 20 -> N` (difficulty 20 -> N) / `場面の最中(…) なので出さない` (not shown because a scene is in progress) / `選択肢を塗り直した` (the choices were repainted)). If a line is missing, please install `220_probe_bounty_hunter` in debug mode, record it, and report with the log attached |

<!-- ja-source: 0=da39a3ee5e 1=068e9f4d27 2=a8bc7cb49a 3=2970c55910 4=871c2e76c4 5=8c858d5728 6=7c71e7977e -->
