# `319_battle_tactics`: Turn battle into a multi-turn contest

In the game without this MOD, the higher the level, the more battle becomes "whoever hits first ends it with one blow".
The reason is that damage is a subtraction, "attack - defense" (`GAME.md` §2.10.2).
If attack exceeds defense by a little, it overshoots HP in one blow, and if it falls short by a little, only 1 point gets through.

With this MOD installed, attack and defense stay the game's own values, but the way they take effect becomes a division.
If defense equals attack, half gets through; if attack is 3 times defense, one quarter gets through.
The all-or-nothing choice between ending in one blow and taking no damage disappears, and "stronger opponents hurt more, tougher opponents let less through" shows up naturally.
On top of that, enemy HP is extended so that ordinary enemies take around 3 hits, and bosses last as long as their HP suggests.

## Damage calculation

Both attack (the raw score) and defense use the values the game calculated (`GAME.md` §2.10.4).

| Whose attack | Raw score |
| --- | --- |
| Protagonist | 2 x sqrt(attack power x weapon attack power) x judgment coefficient |
| Enemy / party member | 2 x attack power x judgment coefficient |

Attack power is strength (intelligence for magic) x a level coefficient, so an enemy with high strength hits harder.
Defense is, for an enemy, the average of the six ability scores x a level coefficient, and for the protagonist, the defense of the armor.

The damage of one hit is as follows:

    raw score x raw score / (raw score + defense) x referee modifier

The game without this MOD does not include the referee's modifier (such as "the situation is favorable, x1.5") in the numbers.
In this MOD, the modifier also affects damage.

## The weight of a blow is judged by the AI referee

In this game's battles, an AI referee watches every attack and
judges "how heavy this blow is" in five levels.
The judgment affects the raw score through the game's own coefficient:

| Referee's judgment | Raw score coefficient | Effective value with defense factored in (weak = 1) |
| --- | --- | --- |
| weak | 1.0 | 1 |
| normal | 1.2 | 1.3 |
| strong | 1.5 | 1.7 |
| very strong | about 1.95 | 2.3 to 2.5 |
| extreme | about 2.45 | 2.9 to 3.4 |

With divisive defense, a heavier blow pierces defense more, so the effective difference is wider than the coefficient.
The description of how you fight (hitting a weak point, following up after breaking their stance) moves the referee's judgment, and the judgment moves the damage.
The game's raw score has a fluctuation of about 5%, so the number differs slightly each time.

## Enemy HP, equipment, and training

Enemy HP becomes 2.5 times at the start of a battle (the "Enemy health" setting).
An enemy's blow is held down to 12% (the "Enemy blow strength" setting).
Extending HP also increases the number of times enemies act, so each blow is made smaller by that amount to match the wear and tear of one quest.

A guideline for a protagonist who fights with normal attacks, with ability scores built by putting just a few talent points at creation (strength 16, endurance 15) (the estimate in VERIFICATION.md §3.77):

| Level | Protagonist's blow / ordinary enemy's HP | Ordinary enemy's blow / protagonist's HP | Solo (level-appropriate gear) | Solo (gear one step stronger) | With 1 party member |
| --- | --- | --- | --- | --- | --- |
| 5 | 69 / 215 | 3 / 120 | falls | 4/10 of HP | 3/10 |
| 20 | 191 / 567 | 8 / 300 | falls | 7/10 | 3/10 |
| 45 | 404 / 1227 | 16 / 600 | falls | 9/10 | 3/10 |
| 65 | 552 / 1822 | 25 / 840 | falls | falls | 3/10 |

(One quest is 5 battles. The share of HP lost when not using healing or the guarding stance)

- Solo, you lose the war of attrition with level-appropriate gear. With gear one step stronger (+10 in quest difficulty), you get through
- The strength of gear plateaus around difficulty 76 (`GAME.md` §2.13.2). Beyond that, solo is carried by training.
  With +5 on all ability scores, you get through at any level with level-appropriate gear
- With one party member along, you lose about 3/10 of your HP in one quest at any level

The feel varies greatly with the ability scores assigned at character creation (HP is proportional to endurance).
With 1 party member and level-appropriate gear, the HP lost in one quest is a bit over 4/10 for the default build with no talent points assigned (11 across the board), a bit over 3/10 for the build in the table above,
just under 2/10 for a build with many points stacked (around 22), and a bit over 1/10 for a build that concentrates endurance and strength up to 30.
The more talent points you stack, the easier fighting becomes.

If it feels too easy, raise "Enemy blow strength". If you want longer battles, raise "Enemy health".

## Level difference is a "difference in class"

An opponent of higher level is tough just from the game's own numbers (attack, defense, HP) growing with level.
However, that gap is larger early on and smaller late (1.7 times between levels 10 and 20, 1.15 times between 60 and 70).
To keep a higher-class opponent a higher-class opponent in the late game too, when the levels are far apart, a multiplier is applied to the damage dealt by the upper side:

| Level difference | Treatment | Effect (default) |
| --- | --- | --- |
| Up to 10 | Fair | No multiplier |
| 15 | Fearsome foe | Damage dealt by the upper side x1.5 |
| 20 or more | A different class | Upper side x2 |

In between, it takes effect gradually (it does not change suddenly with a 1-level difference). The damage of the lower side is not reduced.
With 1 party member and level-appropriate gear, from Lv45 onward you lose more than 9/10 of your HP against someone 15 levels above, and fall against someone 20 above.
Up to Lv30, you already fall at 15 above (because the gap in the game's numbers is large).
Both the thresholds and the multipliers can be changed in the settings.

## Dodging attacks (evasion and reading)

In the game without this MOD, attacks always hit, and the protagonist's agility and judgment (wisdom) do not affect the battle numbers.
In this MOD, when taking an enemy's attack:

- **Evasion**: the higher your agility is than the attacking enemy's, the more likely you dodge the attack (0 damage)
- **Reading**: the higher your judgment, the more you avoid the vital spot and take half the wound

| What decides it | Effect (default) |
| --- | --- |
| The difference in agility (judgment for reading) | 2.5% per point. This part caps at 50% |
| Level difference | An attack from a lower-level enemy is 3% easier to avoid per level, and an attack from a higher-level one is harder by the same amount |
| Total | Up to 90% (however large the difference, 1 in 10 still hits) |

Enemies' agility and judgment are around 11 to 14, so with agility 30 you dodge a bit over 4/10 of the attacks of an ordinary enemy of the same level.
Against attacks from an ordinary enemy 10 levels below, you dodge 1 in 3 even if you have not invested in agility.
A build with agility and judgment at 30 is about as easy to fight with as a build with endurance at 30 (take it with HP, or dodge it).

Whether you dodge is decided before the AI referee writes the description, and the referee is told "this person dodges".
The description and the numbers do not disagree. When you dodge, "(<name> dodged the attack)" appears after the narration.
When everyone on your side dodged on that action, the screen shake on being hit is also stopped (reading and getting hit do shake).

By default only your side dodges. If you turn the "Enemies dodge too" setting ON, enemies dodge by the same formula.

## Party members you travel with become fighting strength

A party member's blow is also based on the game's own raw score (from their own attack power) and takes effect by the same formula as enemies.
The game without this MOD does not read party members' weapons (there is an official answer that NPCs do not refer to weapons).
If the equipment slots MOD (`333_equipment_slots`) is installed, party members' weapons and armor count too.
For weapons, half of the same way of combining as the protagonist (ability times weapon, square root) (the "Ally gear rate" setting, default 50%) is added to the raw score,
and for armor, half of the defense is added to their own defense. Both are additions, so weak equipment never makes them weaker.
You can check with `weapon=能力x武器` (ability x weapon) and `armor=` in the `hit:` lines.

## Poison and ability drops take effect

The referee often narrates status ailments such as "your legs are caught in the mud and your strength drops",
but in the game without this MOD that is only text and the numbers do not move.
With this MOD installed:

- Damage over time such as poison eats away at HP every turn (but it alone does not kill.
  The finishing blow is delivered by someone's attack). If `308_battle_damage_display` is installed,
  "<name> gained <status ailment> (small damage every turn)" appears the moment it is applied,
  and every round "<name> took 29 damage from <status ailment>" appears, even showing what the damage was from.
  The referee's explanatory text ("mud creeps up from their feet") does not tell you the effect when read,
  so the status ailment's description is replaced with a short sentence such as "small damage every turn"
- Raising and lowering abilities affect damage dealt and damage taken (+-10 to 40%).
  If `308_battle_damage_display` is installed, the moment it is applied,
  "Goblin Scout gained Weakened Strength (reduces damage dealt)" appears
- Buff and debuff skills ("raise your own agility", "lower the enemy's wisdom", and so on) work the same way.
  The duration is the number of turns written on the skill. In the game without this MOD, this too was only text, and although 4/10 of the party's and enemies' actions are such skills, the numbers did not move.
  What stops stacking the same buff is `137_fix_npc_skill_uses`
  This applies to the protagonist's skills too (version 26)
- Poison and healing over time put on by a skill also move HP every turn (version 26).
  Enemies' poison skills do the same, so you lose more HP than in the previous version

If you remove the MOD, it returns to the original "text only". Nothing extra remains in the save.

## You can "Guard"

- The battle skill button becomes `Skill / Guard` (`スキル・防御`), and `Guard` (`防御`)
  is listed in the list that opens (in the order of skill 1, (skill 2), Guard, Cancel).
  Pressing it uses one action to brace yourself, and until you next act, the damage you take
  is halved. Use it in a scene where a boss seems to be charging a big attack.
  The reason no button is added directly to the battle screen is that a fifth button would overflow to the right
  and overlap the display on the right side
- Even without using the button, typing a defensive sentence such as "raise my shield and take it" into free input
  gives the same stance. The referee picks up the description
- The Guard button's turn deals damage to no one.
  The referee may describe an enemy's attack and put its damage as the guarding side's action (hurting yourself, or cutting an enemy just by guarding), so damage on that action is not applied.
  An action typed into free input such as "cut at them while raising the shield" still deals damage as before
- Pressing the Guard button repeatedly ignores the second press (until the next skill list appears)

## Attacks and skills do not cut down party members

The target of a normal attack or skill is chosen not by the player but by the AI referee.
The referee sometimes cuts an enemy in the narration but makes only the target a party member or yourself.
An area attack may hit party members, and a buff on yourself may be applied to an enemy.
In the game without this MOD, damage goes to party members.
For the protagonist's and party members' normal attacks and skills, this MOD redirects the target to the correct side for each effect:

- If an effect aimed at enemies is hitting allies, it is aimed at enemies. For a single target, the enemy whose name appears in the narration (the first enemy if there is none); for an area effect, all enemies
- If an effect aimed at yourself or allies (a buff or healing) is applied to an enemy, the enemy is removed. If no one remains, the user themself for a self-effect, or all allies for an area effect

Damage to allies that the referee narrates as a counterattack or weapon recoil is kept because it matches the description.
However, it is held down to the same rate as an enemy's blow (the setting "Enemy blow strength").
The part that comes back to the user stops at 1 HP, so no one falls to their own recoil.
Actions typed into free input are not redirected, since they may be written aimed at allies.
If you cut a party member down through free input, it lands at full strength.

## Settings

| Item | Default | Meaning |
| --- | --- | --- |
| Enemy health | 250% | Multiplied onto enemies' max HP at the start of a battle. 100 is as in the game |
| Enemy blow strength | 12% | Multiplied onto enemies' blows, and onto the part of your side's blows that lands on your own side. The higher it is, the tougher it gets |
| Guarding reduces damage by | 50% | The amount subtracted from damage taken from after you "Guard" until you next act |
| Level gap counted as fair | 10 | No level-difference multiplier up to here |
| Level gap of a fearsome foe | 15 | At this difference the whole "fearsome foe multiplier" applies |
| Level gap of a different class | 20 | At or beyond this difference, a region where there is no contest |
| Fearsome-foe multiplier | 150% | Applied to the damage dealt by the higher-level side. The lower side is not reduced |
| Different-class multiplier | 200% | The multiplier at a "different class" difference |
| Ally gear rate | 50% | When the equipment slots MOD is installed, party members' weapons and armor are added to blow and defense at this rate. 0 is as in the game without this MOD |
| Make poisons and stat drops real | ON | When OFF, it returns to text only, as in the game without this MOD |
| Add Guard to the skill list | ON | The skill button becomes `Skill / Guard`. Even when OFF, defense by free input works |
| Keep basic attacks below skills | ON | Instructs the AI that judges the protagonist's normal attack to express a blow's weight by the modifier and not pile on additional big damage. When OFF, the prompt is as in the game without this MOD |
| Allies dodge attacks | ON | Evasion by agility, reading by judgment (half the wound) |
| Enemies dodge too | OFF | Enemies dodge by the same formula |
| Dodge chance per stat point (%) | 2.5% | The rate for each point that agility (judgment for reading) is higher than the attacking side's |
| Cap from stats (%) | 50% | The cap on the stat-difference part. The level-difference addition against lower-level enemies is added on top (the total is at most 90%) |
| Dodge chance per level (%) | 3% | The rate at which attacks from lower-level enemies become easier to avoid |
| Stronger foes are harder to dodge | ON | Against higher-level enemies, it becomes harder to avoid at the same rate |

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| Damage is as large as the original | `out\battle_tactics.log`. A `hit:` line (raw score, defense, level, final value) appears for each hit that took effect. If `unmatched` appears instead, this MOD cannot read the shape of that battle = report with the log attached |
| Enemy HP has not been extended | The `enemy hp:` lines in the same log. One line per enemy appears at each battle start. If it does not appear, that enemy's HP deviated from the game's formula (endurance x 4 x level coefficient) (another MOD changed it first, for example), so it was not touched |
| "Guard" does not appear in the skill list | The `guard into the skill list at N:` line in the same log. A list of the buttons that line up appears, so if the screen is not as expected, report with that line attached |
| Pressing Guard does not bring the enemy's turn | The `battle input spec:` line in the same log. If something other than `BattlePhaseManager` appears, that screen is not supported, and only the stance is applied and no action is consumed (`guard button (no turn)`) |
| Status ailments are still only text | If there is no `restored ...` in the same log, it was an occasion where the referee did not attach contents to that status ailment (nothing that does not exist is made). Also check that "Make poisons and stat drops real" is not OFF |
| Normal attacks are as big as skills every time | Often seen with local models. If `basic attack: asked the referee` appears in the same log, the prompt has arrived (piling on anyway is the model's habit). If it does not appear, check that "Keep basic attacks below skills" is not OFF |
| The description shows a dodge but I took damage (or the reverse) | In the same log, `evasion rolled for …` shows each person's rate for that action, `evasion: told the referee` shows what was told to the referee, and `EVADED` / `grazed` appears at the end of the `hit:` line. If it was told but the referee described a hit, that was a time the model did not follow the instruction |
| A party member was cut by an attack or skill | The `target fixed:` lines in the same log show the effects that were redirected. If it does not appear, that damage was not the main body of the attack but an additional effect the referee added (a counterattack, for example), or an action from free input |
| The screen shook even though I dodged | The `shake:` lines in the same log. If `passed (no recent ally hit)` or `passed (in the action, no ally hit yet)`, the timing at which the game shook was outside the range the identification covers (within one action, or 1.5 seconds after it closed) |
| I want to see the damage numbers on screen | If you install `308_battle_damage_display` together, the changes line up for each action |

<!-- ja-source: 0=da39a3ee5e 1=4e574ceaa5 2=0347546ce8 3=10cb58cdaf 4=cec543260a 5=584838177f 6=a6cb8e190d 7=2103a3f16f 8=b67f790cf4 9=2be1af84ed 10=0414336e41 11=6213ef459e 12=1f2232e6ec -->
