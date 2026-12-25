# `334_colosseum_custom`: Set the arena opponents' strength and the prize money

In the game without MODs, the arena's opponents grow stronger without limit the more you win.
The opponent's rank is decided by the difficulty of quests in that land. The first match is half the difficulty, and it grows by 2/9 for every match you win
(in a town of difficulty 60, 30 → 43 → 57 → 70 → 83 → 97 ... There is no cap. GAME.md §2.11).
Rank 70 corresponds to the "legendary hero or demon lord" in the game's own description, so by the sixth match you go beyond it.
If you lose, it is game over, and even if you win, the prize money grows more slowly the higher the rank
(173G at rank 30, 359G at rank 58, 454G at rank 97).

This MOD lets you decide that growth and the payout in the settings.
There is also a setting so that the protagonist and companions do not die and are not wanted when they lose, and a setting so that no one dies in the match descriptions.
The defaults for strength, prize money, losing, and descriptions are the values of the game without MODs, and nothing changes if you do not touch them.
Only two settings are ON by default: the one where the receptionist announces the opponent's rank, and the one that prevents the same fighter from appearing again.

| Setting | Default | What changes |
|---|---|---|
| Strength of the first opponent (multiplier) | 1.0 | The rank of the first match. At 0.5 you start with an opponent at half |
| Speed of growth per match (multiplier) | 1.0 | The growth when you win. 0.5 is slower, and 0 keeps the first match's rank |
| Cap on the opponent's rank | 0 (no cap) | Stops there. 70 is the game's "legendary hero or demon lord" |
| What to match the first opponent to | Difficulty of the land | If you choose "Player level", you start with an opponent that matches your own strength (without the MOD, even a level 1 character faces rank 30) |
| First-match rank when matching the level | 1.0 | Takes effect only when you changed the setting above. How many times the level to use as the rank |
| Prize money multiplier | 1.0 | Multiplies the original amount |
| Addition per player level (multiplier) | 0.0 | Increases it according to your own level. At 0.02, about double at level 50 |
| Addition per opponent rank (multiplier) | 0.0 | Make stronger opponents worth the fight |
| Announce the opponent's rank before signing up | ON | The receptionist says something like "your next opponent is a battle-hardened veteran". If it is too heavy for your skill, a remark is added |
| Do not end in game over when you fall (companions do not die either) | OFF | Without the MOD, falling is game over, and a fallen companion disappears. If ON, you hold on at 1 HP, admit defeat, and the match is called off on the spot (the same ending the game goes through when you withdraw. `current_phase` does not advance and no prize money is paid). A companion who falls during a match is also brought back at 1 HP whether you win or lose. You are also not made wanted for losing (see "When you lose" below) |
| Do not become wanted for fleeing the arena | OFF | Without the MOD, if you flee on your own, the lawfulness of that land drops by 10, the same as when you fought the guards. If ON, it is restored to what it was before you signed up (see "When you lose" below) |
| Prevent the same fighter from appearing every time | ON | Adds the names of fighters who have already appeared to the prompt (the same method `331_facility_investment` uses at its own arena) |
| Describe matches so that no one dies | OFF | Without the MOD, descriptions are written with the same prompt wording as quest battles, so an opponent who runs out of HP may die or be brutally killed. If ON, a fallen person faints, surrenders, or otherwise withdraws (see "Match descriptions" below) |

If the opponent's name is the same as the protagonist's or a companion's, the protagonist's attack also hits themselves.
So regardless of the settings, one line of names is passed to the prompt that creates the opponent, and if they still overlap, the fighter is renamed to "a fighter using the name of (name)" (`〈名前〉の名を騙る闘士`).

## How the opponent's rank is decided

The rank when announced is estimated with the original formula from the average difficulty of the quests in that land (rounded).
The opponent's rank is rebuilt from the original formula using the value the game decided, and passed on
(the land's difficulty is recovered from the difficulty and the match count that came in, and the settings are applied before returning it).
So if the settings stay at the defaults, it does not move even one rank.

The game uses the rank in three separate places (the prompt, the value written into the facility, and the enemy's numbers. GAME.md §2.11).
Changing only the prompt does not make the opponent weaker, so this MOD aligns all three places.
`get_enemy_exp_lvl` / `get_enemy_attributes_base_point`, which make the enemy's numbers, are shared functions that quest enemies also pass through, so
it touches them only while a match is being prepared (from `Sign up` (`申し込む`) until the battle starts).

## Prize money

The prize money is applied by a multiplier to the amount the game produced.
For a match where the settings made the opponent stronger than without MODs, the amount is first brought up to what that rank is worth
(when matched to your level in a weak area, beating a rank 77 opponent paid only the amount for a rank 1 match).
The amount is not lowered for a match where the opponent was made weaker.
The on-screen sentence (`報酬として<額>Gを貰った。` (You received <amount>G as a reward.)) is rewritten to the same amount, and
the difference in money is added only when the sentence could be rewritten (so that the display and your money do not disagree).

Even if the cap lowers the opponent's rank, the original amount the game produces stays at the amount for the rank before lowering
(the game calculates the amount separately, not from the rank written into the facility. GAME.md §2.11).
The rank that `Addition per opponent rank` counts is the rank after lowering.

Withdrawing on your own is possible in the game without MODs too (even if you flee, `current_phase` does not advance, so
an opponent of the same rank is created again).
The next battle freezing after a withdrawal is a bug in the game itself, and `107_fix_battle_flag_stuck` fixes it.

## When you lose

In the game without MODs, fleeing from the arena goes through the same ending as fighting the guards, and lowers the lawfulness of that land (in the real game, 5 escapes took it from 45 to −5, and falling below 0 made you wanted. GAME.md §2.20).
`Do not end in game over when you fall` calls off a loss as a flight, so left as it is, being wanted would get heavier with every loss.
It records the lawfulness of that land at the time you signed up, and if it dropped in a match that ended in flight, it restores it.
For a match called off by losing, only `Do not end in game over when you fall` applies, and for a match where you pressed `Escape` (`逃げる`) yourself, it is restored when `Do not become wanted for fleeing the arena` is ON.
It restores only the side that dropped, and watches for up to 10 signals that the screen has settled after the match ended (crimes committed after that are not restored).
In a match you won, the lawfulness is not touched (winning gives +5).

## Match descriptions

The match text is written in two places, and both make a request to the LLM.
The description of each move is by the battle referee (GAME.md §2.10.1), and the wrap-up after winning is the match summary (GAME.md §2.11).
The referee's prompt does not state whether it is the arena, so without the MOD it is written in the same tone as quest battles.

When `Describe matches so that no one dies` is ON, one sentence is added to the end of the prompts in these two places:
"This is a match held in front of an audience, not a fight to the death. A person who falls faints, surrenders, or otherwise withdraws.
Do not depict death, slaughter, fatal wounds, or corpses".
To the referee, it also attaches "This is an instruction about wording only, and the damage judgment is as usual. The game decides the outcome by HP, so
do not defeat someone who still has HP or stop the match within the description".
Without this, the referee writes "the referee stopped the match" in the description and applies no damage,
and later moves carry over that sentence, so the match does not end with the enemy's HP still left.
Only the text changes, and the results, HP, and prize money are not touched.
It is not added to quest or guard battles (for the referee, only while `in_colosseum_battle` is set,
and for the summary, only while the arena summary is being requested).
Since it is a prompt to the LLM, there can be times it is not followed.

## Troubleshooting

| Symptom | What to do |
|---|---|
| You lowered the cap but the opponent is still strong | Check whether both `prompt rank:` and `saved rank:` appear in `out\colosseum_custom.log`. If only one is there, the enemy is created after the match preparation period has ended |
| The prize money sentence and the increase in money do not match | Look at the `reward:` line in the same log. If a `WARN` appears, it was a time the sentence could not be rewritten, and in that case the money was not touched either |
| It ended in game over even though you fell | It takes effect only in arena matches (quest battles stay as they were). If `out\modloader.log` has `WARN defeat:`, the ending could not be triggered |
| The match does not end (whatever you do, the referee writes "it has already been decided") | The referee is carrying over the "stopped the match" sentence left in the battle log. The referee may not accept even a flight, so reload the save from before the match. If it happens in a version after that sentence was fixed, look at `out\colosseum_custom.log` and `referee_*` in `output_data` |
| You turned it ON but the opponent dies in the description | If `out\colosseum_custom.log` has a `nonlethal: referee_…` line, the sentence arrived and the LLM did not follow it. If there is no such line, the hook is not applied to the sending function (look at the `colosseum custom` monitoring line in the loader's log at startup) |

<!-- ja-source: 0=da39a3ee5e 1=e908dbda95 2=2bda0f19d4 3=c0fa6e37ab 4=01b8b20d7d 5=1759a26a00 6=66ca619218 -->
