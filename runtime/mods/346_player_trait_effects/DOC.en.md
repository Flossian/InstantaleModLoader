# `346_player_trait_effects`: Make the player's traits work on ability scores, battle and shop prices

This MOD makes the protagonist's traits affect ability score bonuses, battle effects and shop prices.

In the unmodded game, a trait consists only of a name, a description text and a strength number (severity).
Severity is used to count talent points when you create a character, and is not used anywhere after that.
The description text is passed to the AI for conversations, battles and quests, but the AI rarely acts on it, and it has no effect on any numbers.

This MOD sends one request to the AI per trait and replaces the text with the fixed effects below.
The replaced effects act on the game's numbers.

## Kinds of effects

| Effect | Content | How the character sheet writes it |
| --- | --- | --- |
| Ability score bonus | -3 to +3 to one of the 6 ability scores. Some always apply, and some apply only under the conditions below | `WIS+2` (`判断+2`), `On quests: STR+2` (`依頼中筋力+2`) |
| Battle effect | Advantages such as critical, damage reduction, endure and resistance, and drawbacks such as fragility and openings (see "Battle effects" below). They apply only during battle | `Critical 10%` (`会心 10%`), `Fragile 受けるダメージ +10%` (damage taken +10%) |
| Shop price | -20 to +20% on the price you pay a shop or the price a shop pays you | `Buy-5%` (`買値-5%`), `Sell+5%` (`売値+5%`) |

The conditions under which an ability score bonus applies:

| Condition | Applies when |
| --- | --- |
| Always | At all times |
| On quests | During a quest (on the road, in a dungeon, in battle, in an incident). Dungeons exist only inside quests, so being in a dungeon counts as this |
| In battle | During a battle |
| In boss fights | During a battle against a boss |
| Below half HP | When HP is at or below half of the maximum |

An ability score bonus acts where the game reads the ability scores.
It does not rewrite the ability scores themselves, so the numbers do not drift even if you disable the MOD.

| Situation | Ability scores it affects |
| --- | --- |
| Attack power | STR (physical), INT (magic) |
| Damage taken | All 6 (the game's defense comes from the average of the 6 ability scores) |
| Turn order in battle | DEX |
| Quest incidents (traps, exploration, negotiation and so on) | All 6 |
| Impression after a conversation or a quest | CHA |
| The `313_event_ability_check` rolls | All 6 (when 313 is installed) |

- On the status screen, after the ability score, it appears together with the bonuses from equipment and so on in the form `WIS: 14(+2)` (`判断: 14(+2)`). A conditional bonus counts toward the number only while its condition holds
- It does not affect max HP
- It affects only the protagonist. It does not affect companions' traits

## Battle effects

These are effects that act on each blow in battle.
They work through the same mechanism as the weapon and armor effects of `411_equipment_bonuses` (the loader's battle effects integration API), so they work even if you have not installed 411.
Effects of the same kind as 411's item effects add together.

| Effect | Content | Range |
| --- | --- | --- |
| Critical (`会心`) | Chance that your attack lands one tier stronger | 1 to 15% |
| Lifesteal (`吸収`) | Share of the damage dealt that returns to your HP | 1 to 10% |
| Pierce (`貫通`) | Share of the enemy's defense that is ignored | 1 to 35% |
| Slayer (`特効`) | Extra damage against any of: a boss, a stronger enemy, a wounded enemy (at or below half HP) or an unhurt enemy | 1 to 30% |
| Venom (`毒`) | Chance to poison the enemy on a hit (3 turns, 4% of max HP each turn) | 1 to 30% |
| Daunt (`怯み`) | Chance to daunt the enemy on a hit (2 turns, the enemy's blows weaken by 30%) | 1 to 30% |
| Endure (`不屈`) | Chance to survive a fatal blow with 1 HP (once per battle) | 1 to 75% |
| Thorns (`棘`) | Share of the damage taken that is returned to the attacker | 1 to 30% |
| Regen (`再生`) | Share of max HP restored every turn | 1 to 3% |
| Guardian (`守護`) | Chance to take a blow aimed at a companion in their place | 1 to 25% |
| Resist (`耐性`) | Chance to block a status ailment that an enemy inflicts in battle | 1 to 50% |
| Nimble (`軽業`) | Chance to dodge an enemy's blow | 1 to 15% |
| Last Stand (`火事場`) | Share by which damage taken is reduced while HP is at or below 30% | 1 to 30% |
| Ward (`軽減`) | Share by which damage taken is reduced | 1 to 15% |
| Quick Mend (`回復促進`) | Share by which healing received in battle (healing spells, lifesteal, regen) is increased | 1 to 30% |

Drawback effects (traits only):

| Effect | Content | Range |
| --- | --- | --- |
| Fragile (`脆さ`) | Share by which damage taken increases. Added after reductions such as Ward are applied | 1 to 15% |
| Falter (`隙`) | Chance that your attack misses on your own turn. On a turn that misses, every blow of that turn against the enemy becomes 0 | 1 to 15% |
| Slow Mend (`回復阻害`) | Share by which healing received in battle (healing spells, lifesteal, regen) is reduced | 1 to 45% |
| Backlash (`反動`) | Share of max HP lost when the battle ends (it stops at 1 HP; it is also paid when you flee) | 1 to 15% |

- The upper limit of the range is the strength of the effect of a legendary item in 411 for advantages, and a weight of -3 (the same as the -3 of ability score bonuses) for drawbacks
- A drawback is added only when the description names battle situations that put the character at a disadvantage
- Resistance to environments outside battle (miasma, cold, poison swamps and so on) is not made Resist, but something like CON on quests
- Quick Mend and Slow Mend affect only healing within a battle. They do not affect resting at an inn or healing items used outside battle
- On the character sheet, effects outside battle are shown in gray (a Slayer effect against bosses is gray outside boss fights)
- When an effect triggers, a line such as `({name} endures the blow)` (`（…は不屈で踏みとどまった）`), `(…'s attack missed)` (`（…の攻撃は空を切った）`), `(healing on … was hindered and reduced by 20)` (`（…への回復が阻害され、20 減った）`) or `({name} loses 30 HP to backlash)` (`（…は反動で体力を 30 失った）`) appears in the story text panel

## Qualities that do not become numbers

Qualities in the text that cannot become effects (such as "church people are wary of you" or "weak to heat") are recorded as one short sentence.
This sentence and the list of effects are attached after the trait's text each time the protagonist's traits are passed to the AI (the setting "Tell the LLM the effects").
This makes it harder for the referee and conversation AIs to write descriptions that contradict the numbers, and easier for them to factor the qualities of the text into their judgments.

## Character creation screen

The character creation screen also replaces traits, so you can see the effects before starting the story.
If you do not like them, you can remake the whole trait with "Generate" (`生成`) in the trait window, or request only the effects again with "Regenerate" (`効果を再生成`).

| Place | What appears |
| --- | --- |
| Under the trait box | The effects on one line (`On quests: CON+2, Resist 状態異常を防ぐ 20%` (blocks status ailments 20%)). While waiting for the reply, "Checking the effects…" (`効果を確かめています…`) |
| The trait window (opens when you press the box) | The effects, one per line, in the lower part of the description field. "Regenerate" in the row of buttons |

- Every time a trait is made (random creation, "Generate" in the window, loading a preset), one request is sent to the AI
- "Regenerate" sends a request with the previous effects attached, asking for a different replacement. When the width of the trait text is narrow, only the amounts may change
- If the reply could not be read, "Could not read the effects" (`効果を確かめられなかった`) appears. You can request again with "Regenerate"
- When you start the story, the effects decided on the creation screen are carried over (they are not requested again)
- There is only one trait on the creation screen (a limit of the game)
- If you turn the setting "Show effects on character creation" OFF, no request is sent on the creation screen. The request is sent at the load after the story starts

## When it replaces

After a world is loaded and after the character sheet is opened or closed, if there is a trait that has not been replaced yet, a request is sent to the AI.
Traits replaced on the character creation screen are carried over.
You can keep playing while waiting for the reply (a few seconds to a few dozen seconds).
Until it is replaced, there is no effect.

Replacement happens only once per trait.
If any of a trait's name, description or severity changes (for example, edited in the save editor), it is requested again at the next load.
When the MOD's version goes up and the way amounts are decided changes, it is also requested again at the next load (until then the previous effects keep working).
The record of a trait that has disappeared from the protagonist's traits is deleted at that point.

When the AI's reply could not be read, nothing is recorded, and it is requested again at the next load.

## Character sheet

If you have `121_ui_character_sheet` installed, the effects of each trait are listed in the text that appears when you hover over the "Traits:" box (`特性:`) on the character sheet.

    Miner's Instinct
    - WIS+2
    - On quests: WIS+1
    Can sense the signs of traps and cave-ins underground.

A conditional effect is shown in gray if its condition does not hold right now (for example, `On quests: WIS+1` (`依頼中判断+1`) while you are in town).
The effects shown in color are the ones acting on the numbers right now.
A trait with no effects (one with only qualities that do not become numbers) shows only its name and description.

## How severity is handled

Severity is the number for a trait's strength: positive is the weight of an advantage (it costs talent points when you create), and negative is the weight of a drawback (talent points are returned).
The weight is counted per effect, and the target for the total weight is half of severity.
The amounts are matched to the ability score bonuses of equipment (per item: epic +1 to 2, legendary +2 to 3, mythic +3 to 4),
so severity 3 is roughly +1 to 2 always, and severity 6 is +3.

| Effect | Weight |
| --- | --- |
| Ability score bonus that always applies | The amount (2 for +2, -2 for -2) |
| Conditional bonus | The amount times 0.8 for on quests and in battle, 0.6 for below half HP, 0.4 for boss fights |
| Battle effect | The percentage divided by the number below. Critical, Nimble and Ward 5; Lifesteal 3; Pierce, Slayer, Venom, Daunt, Thorns, Guardian, Last Stand and Quick Mend 10; Resist 15; Endure 25; Regen 1. Slayer is further multiplied by 0.4 for boss fights and 0.6 for other opponents |
| Battle drawback | The percentage divided by the number below, counted as negative. Fragile, Falter and Backlash 5; Slow Mend 15 |
| Shop price | The percentage in the direction that benefits you divided by 5 (1 for Buy -5%) |

On quests and in battle are not discounted much, because nearly all the situations where ability scores act (battles and quest incidents) are inside quests and battles.

| Setting | Meaning |
| --- | --- |
| Pass as a guide (`目安として渡す`) (default) | Passes severity and how weight is counted to the AI, and requests that the total weight come close to half of severity. The effects that come back are used unchanged |
| Pass and fit the effects to it (`渡して、効果の重さを寄せる`) | In addition to the above, if the weight is far from the target, shrinks or stretches the amounts by the same ratio. It does not fit them when the direction is opposite (for example, a negative severity on a text with only advantages) |
| Do not pass (text only) (`渡さない（文だけで決める）`) | Does not pass severity. Decides the effects from the description text alone |

In every mode, the severity and weight of each trait appear in `out\trait_effects.log`.
Changing the setting does not change traits that are already replaced (to request again, see "To replace again" below).

## Settings

| Setting | Meaning |
| --- | --- |
| Apply ability bonuses (`能力値の補正を効かせる`) | Default ON. Even when OFF, it still replaces traits and keeps showing them on the character sheet |
| Apply battle effects (`戦闘の効果を効かせる`) | Default ON. Even when OFF, it keeps showing them on the character sheet |
| Change shop prices (`店の値段を変える`) | Default ON |
| Tell the LLM the effects (`LLM に効果の一覧を添える`) | Default ON |
| Show effects on character creation (`キャラ作成画面に効果を出す`) | Default ON. Calls the AI once every time a trait is made |
| How severity is used (`severity の扱い`) | The table above. Default is "Pass as a guide" |
| Bonus cap per ability (`能力値ごとの補正の上限`) | Default 10. The cap after the traits' bonuses are added (counted separately from equipment and other bonuses). 0 means no cap |
| Price change cap (%) (`値段の割合の上限（％）`) | Default 30. 0 means no cap |

## Where records are kept

The replaced effects are recorded in `state\trait_effects\<世界>×<主人公>.json` (`<world>×<protagonist>`).
Nothing is written to the save.
Changes to shop prices are not written to the save either (they are removed just before saving).

To replace again, stop the game and delete this file.
At the next load, all the traits are requested again.

## When you remove it

When you remove the MOD, ability score bonuses, battle effects and shop price changes stop working on the spot.
The effects also stop appearing in the character sheet text.
`state\trait_effects\` remains (if you put the MOD back, the effects work again).

## Troubleshooting

| Symptom | What to do |
|---|---|
| No effects appear in the character sheet text | Check whether `out\trait_effects.log` has a `変換:` (conversion) line. If there is only `変換を予約:` (conversion reserved) and no `変換:`, it is waiting for the AI's reply, or the reply could not be read (the `読めなかったので控えない` (not recorded because it could not be read) line) |
| The effects do not match the text | Request again with "To replace again" above. The requests to the AI and the replies remain in `output_data\<世界>\<主人公>\mod_trait_effects\` (`<world>\<protagonist>`) |
| A conditional bonus is not working | The `能力値: 条件` (ability scores: condition) line in the same log shows the conditions that were in effect at that time |
| A battle effect is not working | Check whether `out\trait_effects.log` has a `戦闘の効果:` (battle effects) line. When one triggers, lines such as `cut:`, `endure:`, `critical:`, `falter:`, `heal:` and `backlash:` appear in `out\battle_effects.log` |
| No effects appear on the character creation screen | Check whether `out\trait_effects.log` has a `作成画面: … を頼んだ` (creation screen: requested ...) line. If not, check whether the setting "Show effects on character creation" is ON and whether the trait box is not empty |
| Shop prices do not change | Check whether `Buy` and `Sell` effects appear in the character sheet text (`買値`, `売値`). They are rebuilt when you re-enter the shop |
| Nothing appears in the log | Check whether `out\modloader.log` has a `trait effects: installed` line |

<!-- ja-source: 0=da39a3ee5e 1=042da915f0 2=acab9f3ae6 3=fce5d8c733 4=453e51fdb4 5=39b4af7114 6=6203f96f0a 7=5ea684e91d 8=df0c34a194 9=67e231b1a1 10=a7af628f40 11=09d3b821e6 12=5125fe0116 -->
