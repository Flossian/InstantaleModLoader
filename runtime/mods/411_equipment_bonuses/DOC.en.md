# `411_equipment_bonuses`: High-quality gear grants ability bonuses and weapon and armor effects

When an epic, legendary or mythic weapon or armor is made,
an ability score bonus such as "STR +3" (`筋力 +3`) is attached at random.
Weapons and armor may also get an effect such as "Critical: 15%" (`会心: 15%`).
It is attached to items from shop lineups, crafting, and events and quests alike.
The bonuses and effects appear in the item's description field, and also remain in the save.

- It is not attached to common, rare or magical items
- It is not attached to items you already had before installing this MOD. Each item is drawn only once
- The ability scores are the 6: STR, DEX, CON, INT, WIS and CHA. The same ability score does not overlap on one item
- For effects, there are the 10 kinds below each for weapons and armor. The same kind does not overlap on one item

Default amounts:

| Rarity | Number of ability bonuses | Per bonus | Number of weapon or armor effects |
| --- | --- | --- | --- |
| epic | 1 | +1 to 2 | 0 to 1 |
| legendary | 1 to 2 | +2 to 3 | 1 |
| mythic | 2 to 3 | +3 to 4 | 1 to 2 |

## Where ability bonuses apply

The bonuses of the items worn by the protagonist and companions act where the game reads ability scores.
They do not rewrite the ability scores themselves, so the numbers do not drift even if you disable the MOD or load an old save.

| Situation | Bonus that applies |
| --- | --- |
| Attack damage | STR (physical), INT (magic). As the game computes attack power, bonus x level factor is added to attack power |
| Defense | All 6 (the game's defense comes from the average of the 6 ability scores) |
| Turn order in battle | DEX |
| Quest incidents | All 6 |
| Impression after a conversation or a quest | CHA (protagonist only) |
| The `313_event_ability_check` rolls | All 6 (when 313 is installed) |

- After the ability score on the status screen, the bonus appears in the form `STR: 30(+4)` (`筋力: 30(+4)`)
- It does not affect max HP (a CON bonus affects defense and quest incidents)
- It does not affect enemies
- Companions' equipment is read from the equipment slots of `333_equipment_slots`. The unmodded game takes off companions' equipment at load, so use it together with 333

## Weapon effects

The effects of the weapon being worn act on the blows that wearer lands on enemies.
Not only the protagonist but also the effects of weapons worn by companions act in that companion's hand (the setting "Applies to: Companions").
They do not act on enemies' weapons.

| Effect | Description field | Content | Strength (epic / legendary / mythic) |
| --- | --- | --- | --- |
| Slayer (`特効`) | `Slayer: boss fights +30%` (`特効: ボス戦 +30%`) | Damage against a specific opponent goes up. The opponent is one of: a boss fight, a stronger foe (one with a higher level than you), a wounded foe (HP at or below half) or an unhurt foe (full HP) | +20% / +30% / +40% |
| Critical (`会心`) | `Critical: 15%` (`会心: 15%`) | With this chance, the weight of a blow the AI referee judged goes up one tier (Normal → Strong and so on. A finishing-level blow does not go higher) | 10% / 15% / 20% |
| Lifesteal (`吸収`) | `Lifesteal: 10%` (`吸収: 10%`) | Your HP returns by this share of the damage dealt to the enemy in that hand. The part exceeding the enemy's remaining HP is not counted | 6% / 10% / 15% |
| Pierce (`貫通`) | `Pierce: 35%` (`貫通: 35%`) | Ignores this share of the enemy's defense | 20% / 35% / 50% |
| Venom (`毒`) | `Venom: 30% on hit` (`毒: 命中時 30%`) | A struck enemy is afflicted with `毒刃` (venom blade) with this chance, and loses 4% of max HP each turn for 3 turns. It does not kill (it stops at 1 HP) | 20% / 30% / 40% |
| Daunt (`怯み`) | `Daunt: 30% on hit` (`怯み: 命中時 30%`) | A struck enemy is daunted with this chance, and for 2 turns that enemy's blows weaken by 30% | 20% / 30% / 40% |
| Cursed (`呪い`) | `Cursed: +50%, lose 3% HP on hit` (`呪い: +50%・当てると体力 -3%`) | Damage dealt goes up. In exchange, the hand that hits an enemy loses 3% of max HP. The curse does not kill (it stops at 1 HP) | +30% / +40% / +50% |
| Growth (`成長`) | `Growth: +4% / 10 kills (34 defeated)` (`成長: +4% / 10体（討伐 34）`) | The number of enemies defeated is kept in the description field, and damage dealt goes up for every 10 kills (up to +100%). At milestones, a line `(Iron Sword grows stronger: 10 kills)` (`（鉄の剣が手に馴染んできた: 討伐 10）`) appears | +3% / +4% / +5% per 10 kills |
| Execute (`処刑`) | `Execute: at 15% HP or less` (`処刑: 残り体力 15% 以下`) | If the enemy's HP after the hit is at or below this share, it is defeated on the spot | 10% / 15% / 20% |
| Teamwork (`連携`) | `Teamwork: after an ally +30%` (`連携: 味方の後 +30%`) | Damage goes up against an enemy that another ally just hit. It does not go up on a continuation of your own hand | +20% / +30% / +40% |

- When Critical, Slayer, Teamwork or Execute happens, after that hand a line such as `(The protagonist lands a critical hit)` (`（主人公の会心の一撃）`) or `(Slayer: unhurt foes)` (`（特効: 無傷）`) appears. The Critical line appears only when the opponent's HP went down on that hand (it does not appear on a hand that did no damage, such as fleeing)
- The increases of Slayer, Cursed, Growth and Teamwork are added together and then multiplied once
- If `308_battle_damage_display` is installed, the healing of Lifesteal and the HP cost of Cursed appear in the battle text in the form `The protagonist healed 34 with Lifesteal` (`主人公 は 吸収 で 34 回復した`). If it is not installed, no line appears, and only the HP number changes
- Venom blade and Daunt go into the same list as the game's status ailments. If 308 is installed, being afflicted and wearing off also appear in the battle text
- In the unmodded game, the enemy's defense is only about a tenth of the raw score, so Pierce is not very noticeable. It starts to matter with the divisional defense of `319_battle_tactics` or against hard enemies
- Battles in the unmodded game tend to end in one blow, so Lifesteal, Venom, Daunt and Execute work better together with `319_battle_tactics`, which makes battles longer
- In the unmodded game, a weapon's attack power is not included in a companion's damage (an official specification). Even so, a weapon's effects act in a companion's hand

## Armor effects

The effects of the armor being worn act on the blows that wearer takes from enemies.
Not only the protagonist but also the effects of armor worn by companions act (the setting "Applies to: Companions").

| Effect | Description field | Content | Strength (epic / legendary / mythic) |
| --- | --- | --- | --- |
| Endure (`不屈`) | `Endure: 75% once per battle` (`不屈: 75% 戦闘に1回`) | When you take a fatal blow, with this chance you survive with 1 HP. It can save you once per battle | 50% / 75% / 100% |
| Thorns (`棘`) | `Thorns: 30% of damage taken` (`棘: 受けたダメージの 30%`) | Returns this share of the damage taken to that enemy. Thorns do not defeat the enemy (it stops at 1 HP) | 20% / 30% / 40% |
| Regen (`再生`) | `Regen: 3% of max HP per turn` (`再生: 毎ターン 最大体力の 3%`) | Each turn, this share of max HP is restored. Someone who has fallen does not recover | 2% / 3% / 4% |
| Heavy (`重装`) | `Heavy: damage taken -25%, DEX -4` (`重装: 受けるダメージ -25%・器用 -4`) | Damage taken goes down. In exchange, DEX goes down by 4 and turns become slower (it also affects defense and quest incidents) | -20% / -25% / -30% |
| Guardian (`守護`) | `Guardian: shields allies 25%` (`守護: 仲間をかばう 25%`) | With this chance, takes in place of another ally a blow aimed at them. If taking it would defeat you, you do not take it. The Heavy and Thorns of the one who shielded apply | 15% / 25% / 35% |
| Resist (`耐性`) | `Resist: blocks status ailments 50%` (`耐性: 状態異常を防ぐ 50%`) | Blocks a status ailment inflicted by an enemy (ability drops included) with this chance. It does not block allies' support | 30% / 50% / 70% |
| Nimble (`軽業`) | `Nimble: dodges a blow 15%` (`軽業: 一撃をかわす 15%`) | Negates an enemy's blow with this chance | 10% / 15% / 20% |
| Last Stand (`火事場`) | `Last Stand: damage taken -30% (HP 30% or less)` (`火事場: 受けるダメージ -30%（体力 30% 以下）`) | While HP is at or below 30% of max, damage taken goes down | -20% / -30% / -40% |
| Binding (`呪縛`) | `Binding: damage taken -40%, damage dealt -20%` (`呪縛: 受けるダメージ -40%・与えるダメージ -20%`) | Damage taken goes down greatly. In exchange, damage dealt goes down by 20% | -30% / -40% / -50% |
| Presence (`威光`) | `Presence: shop buy price -7%` (`威光: 店の買値 -7%`) | Only while the protagonist wears it, the shop's buy price goes down. The sell price does not change | -5% / -7% / -10% |

- When Endure, Guardian, Resist or Nimble happens, after that hand a line such as `(The protagonist endures the blow)` (`（主人公は不屈で踏みとどまった）`) or `(A companion shielded the protagonist)` (`（仲間が主人公をかばった）`) appears
- If 308 is installed, the HP from Thorns, Regen and Guardian appears in the battle text in the form `6 damage to the enemy from Thorns` (`敵 に 棘 で 6 のダメージ`)
- Heavy, Last Stand and Binding are applied in order without adding. With -30% and -50%, it is -65%
- The referee's text does not know the effects, so even when you took no wound because of Nimble or Guardian, the text may say you were hit

## Multiple pieces of equipment

When you have equipment in multiple parts with `333_equipment_slots`, how bonuses and effects are combined is decided by this MOD's settings.
It is unrelated to 333's setting "Add up the items in the equipment slots".
Only armor effects do not depend on this setting; even if you wear the same kind on multiple parts, they do not stack. Only the largest one acts.

| Setting | Meaning |
| --- | --- |
| How bonuses stack (`補正のまとめ方`) | Default is "Add up all slots". With "Best item per ability or effect", even if you wear items with STR +2 and +4, it is +4, and even if you hold weapons with Critical 10% and 15%, it is 15% |
| Cap per ability (`能力値ごとの上限`) | Default 15. The ability bonus after combining does not exceed this. 0 means no cap. The chance and share of weapon effects stop at 100% |
| Count the free slots (`自由枠の品も数える`) | Default OFF. Whether to count items put in 333's two free slots |

When 333 is not installed, it combines the bonuses and effects of the game's one weapon and one armor.

## Other settings

| Setting | Meaning |
| --- | --- |
| Ability bonuses for epic / legendary / mythic | The minimum and maximum of the number of bonuses, and the minimum and maximum of the amount per bonus |
| Number of weapon effects and armor effects | The minimum and maximum number of effects for each rarity. At 0 none are attached |
| Weapon effects to attach, armor effects to attach | An ON/OFF per kind. An effect turned OFF is not attached to items made from now on |
| Applies to: Companions | Default ON. When OFF, it acts only on the protagonist |

Even if you change the settings, bonuses and effects already attached do not change. Only items made from now on change.
Even if you turn "Weapon effects to attach" and "Armor effects to attach" OFF, effects that are already attached keep working.

## When you remove it

Even if you remove the MOD, lines such as "STR +3" and "Critical: 15%" in an item's description field remain. They become mere display and affect nothing.

## Troubleshooting

| Symptom | What to do |
|---|---|
| No bonuses or effects are attached | Check whether `out\equipment_bonuses.log` has a line starting with `generated:`, `craft:` or `text:`. Check whether the item's rarity is epic or above. An epic item may also get no effect (default 0 to 1) |
| (+n) does not appear on the status screen | Are you wearing an item with a bonus? Did you put it in a free slot of 333? |
| A worn item's bonus is not counted | Did you put it in a free slot of 333? To count it, turn "Count the free slots" ON |
| A weapon's effect does not appear | Do the `hit:` lines in `out\battle_effects.log` show that person's name and the enemy's name? If not, you are not wearing a weapon (333's free slots are not counted either), or the blow did not hit an enemy |
| An armor's effect does not appear | Are you wearing armor (333's free slots are not counted)? Do lines `endure:`, `thorns:`, `regen:`, `cut:`, `guardian:`, `resist:` and `evade:` appear in `out\battle_effects.log`? It does not act on a blow that was evaded (`319_`) |
| Nothing appears in the log | Check whether `out\modloader.log` has an `equipment bonuses: installed` line. If not, the MOD is not loaded |

<!-- ja-source: 0=da39a3ee5e 1=7ff440fcc8 2=590af2ce17 3=dcfbb963d4 4=da886eb6aa 5=312fd2a9ab 6=f24a991548 7=508dee2bda 8=e330dd1940 -->
