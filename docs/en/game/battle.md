# 2.10 Battle

## Key points

- The referee (the LLM call that judges a battle) returns the result of an action as enumerated values and text (§2.10.1), and the game converts it into numbers (§2.10.2)
- Damage is "base score − defense". The base score is the damage value before defense is subtracted. It comes from ability scores, level, weapon and the intensity the referee chose (§2.10.4)
- The referee's modifications (`modifications`), ability score changes, and buff or debuff skills are not reflected in the battle numbers
- The referee chooses the target of an attack. Occasionally the narration describes an attack on an enemy but the target is an ally
- Three managers handle the end of a battle, and depending on the path the in-battle flags are not cleared

How to start a battle is in [§2.20](crime.md). Battle music and the colosseum are in [§2.11](bgm.md).

## How a battle ends

| Manager | Battles it is used for | Flags after `end_phase` |
| --- | --- | --- |
| `BattleEndManager(app, end_type)` | Normal battles, and a retreat from the colosseum | `in_battle` is cleared. `in_colosseum_battle` is not cleared |
| `BattleEndInFreeAction` | A battle started from free input or conversation | `in_battle` is not cleared (fixed by the game in main_024) |
| `BattleEndInColosseum` | A win in the colosseum | Both are cleared |

Two values of `end_type` have been observed, `'won'` and `'escaped'`.
In both cases `BattlePhaseManager.check_battle_end` creates the `BattleEndManager`.

### Effects of leftover flags

| Leftover flag | What happens |
| --- | --- |
| `in_battle` | It is written to the save, and the battle music plays on the next load. Events of MODs that check this flag to avoid triggering during battle also stop triggering |
| `in_colosseum_battle` | At the end of the next battle the game chooses `BattleEndInColosseum`, and the worker thread terminates with `KeyError: 'current_phase'`. The screen stays on the waiting display |

During play, a flag that is `True` while `app.current_enemy_dict` is empty is a leftover flag.
Right after a load this test does not work (see "Saving in the middle of a battle" below).
`107_` clears both flags.

### When you flee and when you fall

| Stage | When you flee | When you fall |
|---|---|---|
| The protagonist is removed from `app.party` | Inside `resolve_battle_effect`. Moved to `app.escaped_member_in_battle` | Inside `check_character_death`. Not kept anywhere |
| `check_battle_end` | Empties `app.current_enemy_dict`, creates `BattleEndManager(app, 'escaped')` and returns `True` | Creates `GameOverManager` |
| Afterwards | `battle` runs the ending and returns the protagonist to `app.party` | Game over |

- `app.party` is a dictionary whose keys are `'player'` and the companions' ids. `app.escaped_member_in_battle` has the same form, and its values are `Character`
- In the save's `game_variables`, both `party` and `escaped_member_in_battle` are arrays
- A returned protagonist goes to the end of `app.party`, and the companion panel follows that order. Reloading the save moves them back to the front (`ui.player_to_front`)
- After fleeing, the buttons of the protagonist's turn stay on the screen

A fallen companion is only removed from `app.party` and is not moved to `app.escaped_member_in_battle`.
A companion in `app.party` has no current location (`location`), so after the battle they belong to no facility in the world and are not offered as a conversation partner.
No death flag is set, and they stay in the save with negative HP.

### When a battle ends as a win even though you pressed Escape

| Case | Result |
| --- | --- |
| Companions finish off the enemies in the same round | It ends with `'won'` |
| The referee attaches damage to the escape action and all enemies are defeated | `check_battle_end` checks for annihilation of the enemies before escape. The handling of a win does not return the protagonist from `app.escaped_member_in_battle`, so the save is written with the protagonist missing from `app.party` |

For the latter, `107_` puts the protagonist back at the end of the battle and right after a load.
`147_` adds fleeing together with companions (VERIFICATION.md [§3.110](../../verification/3.110.md)).

### When a MOD ends a loss as an escape

Before a MOD starts the ending itself, outside the judgment of `check_battle_end`, put things in the same state as the game's own escape (the loader's `defeat._prepare_escape` is an example implementation, used by `334_`).

1. Empty `app.current_enemy_dict`
2. Put the protagonist removed from `app.party` into `app.escaped_member_in_battle`. Leave the return to `app.party` to the game
3. Return `True` from `check_battle_end`

| Condition not met | What happens |
| --- | --- |
| You returned `None` | The battle loop does not end, and the next action of an enemy missing from `app.current_enemy_dict` raises `KeyError` (`resolve_opponents`) |
| Enemies remained in `app.current_enemy_dict` | The update after the battle panel folds raises `ZeroDivisionError` (`update_enemy_display`) and the game process crashes |
| The protagonist was not returned | The right panel becomes empty, and the HUD shows defense 0 and negative experience |

Opening the bag in the middle of a battle also folds the battle panel, and the game crashes with the same `ZeroDivisionError`.
`152_` fixes that one (VERIFICATION.md [§3.123](../../verification/3.123.md)).

### Saving in the middle of a battle

You can save in the middle of a battle.
The save's `game_variables` then holds `in_battle` (a string such as `"normal"`), `in_colosseum_battle`, `current_enemy_data` and `buttons`.

After a load, the buttons shown are either the battle buttons or the facility and movement buttons.
In both cases the enemies are restored to `current_enemy_dict`, so the presence of enemies does not distinguish them.
Check the classes of the buttons shown.
The classes of the battle buttons are `BattlePhaseManager` / `SkillChoicePhaseManager` / `UtteranceChoiceInBattleManager` / `CancelBattleActionManager`.

| Buttons after the load | If you clear the flag | If you keep the flag |
|---|---|---|
| Battle buttons | The battle panel stays folded with only the buttons left, and the game crashes with `ZeroDivisionError` after an attack | The battle continues |
| Facility and movement buttons | The state is normal (empty `current_enemy_dict` too) | The old enemies are added to the next battle |

## Processing flow of one action

```text
BattlePhaseManager
  battle(command, choice_text)
    handle_battle_situation(character_key, character_side, battle_action)   one action. Allies and enemies both go through it
      calculate_battle_effect / resolve_battle_effect / process_battle_text
    reduce_status_turns_and_log / check_character_death / check_team_annihilation
    check_battle_end / enemy_delete_animation / convert_llm_output_to_instruction_dict
```

- `character_side` is a Japanese string, `'味方陣営'` (the allied side) or `'敵側'` (the enemy side)
- An enemy's `character_key` is a numbered string, like `'<敵名>1'` (the enemy's name plus a number). `Character.name` is not numbered
- Some skills hit several enemies in one action
- A defeated enemy is removed from `current_enemy_dict` while the action is processed. To compare enemies before and after an action, keep references to the enemies before it
- The arguments of `resolve_battle_effect` are `(self, character_key, character_side, battle_action, effect_to_enemies, *args)`
- `enemy_turn_separate`, which processes the enemy's turn, cannot be hooked with `ctx.wrap` (it becomes `UNRESOLVED`)
- The execution order `calculate` → `resolve` → `process` is unconfirmed

If all you need is the change in HP, compare HP before and after the action instead of hooking the calculation functions.
Their arguments are only numbers, and the target character cannot be identified from them.

| Target | Object that holds the HP |
| --- | --- |
| Enemy | `app.current_enemy_dict` (key → enemy) |
| Player | `app.player` |
| Companion | Look up `world.characters` by an id in `app.party` ([§2.8](party.md)) |

The HP and stamina attributes of `Character` are `current_hp` / `max_hp` / `physical_integrity` / `max_physical_integrity`.

## 2.10.1 The referee's vocabulary

The referee functions are in `scripts.llm.llm_manager_battle`.
Their input and output are saved to `output_data/<world>/<PC>/<function name>/N.json` ([§1.4](recon.md#14-basic-values-of-the-environment)).

```text
referee_player_attack_new_new(combat_log, actor, party, current_enemy_dict)   normal attack
referee_player_skill_new_new(..., skill, ...)                                 skill
referee_player_any_input_new_new(..., command, ...)                           free input
referee_player_any_input_new_new_with_skill(..., command, skill, ...)         free input plus skill
referee_enemy_new / referee_npc / referee_npc_rewrite                         actions of enemies and companions
```

The fields of the return value are `narration` / `skill_effects` / `additional_effects` / `vfx` (§2.10.5).
There is no field for the reason behind a judgment.

| Type | Contents |
| --- | --- |
| `SkillEffect` | `effect_id` / `targets` (a Literal of names) / `modifications` |
| `PowerModification` | `power_increase` or `power_decrease` × `small` / `medium` / `large` |
| `InstantDamage` / `InstantHeal` | `target` / `power` (`weak` / `normal` / `strong` / `very_strong` / `extreme`) |
| `TextStatusEffect` | A named status condition. `duration` 3 to 5, `intensity` 1 to 5, `effects_per_turn` (damage / heal every turn) |
| `RemoveTextStatusEffect` | Removal of a status condition given by name |
| `AttributeEffect` | `enhancement` / `reduction` × 6 ability scores (str/dex/con/wis/int/cha) × 5 levels of `power` |

The system prompt specifies the referee's role as "a role that manages TRPG battle damage calculation from a neutral standpoint".
The user prompt carries the player (HP, profile, traits, weapon, armor), the party, the enemies and the battle log.
Free-input text is passed as the argument `command` and does not remain in the records (`output_data`).

### How the target is chosen

An attack hits the characters whose names are written in `skill_effects[].targets`.
The candidate targets also include the names of characters on the acting side.
Enemy candidates are the keys of `current_enemy_dict` (numbered), while `名前` (name) in the prompt's enemy section is not numbered.

The referee sometimes returns a target that does not match the direction of the action (VERIFICATION.md [§3.127](../../verification/3.127.md)).

| Action | Records | Records with a wrong target |
| --- | --- | --- |
| Protagonist's normal attack | 1250 | 12 (the target was a companion or the protagonist) |
| Companion's normal attack | 184 | 8 |
| Enemy's normal attack | 937 | 29 (the target was on the enemy side) |
| Protagonist's skill | 106 | 1 |
| Companion's skill | 498 | 2 |

Each effect of a skill has its correct kind of target (`target_type`).
The values are `single_enemy` / `all_enemies` / `self` / `all_allies`.
`319_` corrects the wrong targets of actions on the allied side.

## 2.10.2 From vocabulary to numbers

```text
convert_llm_output_to_instruction_dict     converts the referee's return value into a flat dictionary
calculate_battle_effect(battle_action)     calculates the base score. Changes neither HP nor status conditions
resolve_battle_effect                      subtracts defense from the base score and applies the result to HP
  resolve_allies                           an ally is hit:  get_instant_damage(base score, armor's defense)
  resolve_opponents                        an enemy is hit: get_instant_damage(base score, get_npc_defense())
```

The converted `battle_action` has these eight keys.
`actor` / `narration` / `vfx` / `instant_damage` / `instant_heal` / `text_status` / `escape_from_battle` / `other_action`.

One `instant_damage` entry is `{target, category(physical|magical), power, multiplier}`.
`multiplier` is the referee's `modifications` converted into a multiplier; values such as 0.67 / 1 / 1.5 have been observed.

### Defense (`get_instant_damage(attack, defense)`)

| | defense ≤ attack/2 | Higher defense |
| --- | --- | --- |
| Damage | attack − defense | Falls to 1 along a gentle curve. About 0.29 × attack at attack = defense |

The defense used is the armor's `防御力` (Defense) for the player and `get_npc_defense()` for enemies (§2.10.4).
Values at each measured point are in VERIFICATION_LOG.md [§2.68](../../verification/2.68.md).

Because it is a subtraction, when base score, defense and HP are not of similar magnitude, a hit either defeats the target outright or does almost no damage.

| Example at level 60, weapon 500, armor 500 | Base score | Defense | Damage |
| --- | --- | --- | --- |
| Protagonist → enemy (HP 428 to 788) | 816 to 1105 | about 100 | 701 to 1002 (one hit) |
| Enemy's `weak` → protagonist | 163 | 500 | 1 |
| Boss's `extreme` → protagonist | 850 to 1027 | 500 | 389 to 527 |

### What is not reflected in the numbers

| Item | What actually happens |
| --- | --- |
| `modifications` (`multiplier`) | Multiplied neither into the base score nor in later calculations |
| `AttributeEffect` | Discarded in the conversion |
| A skill's buffs and debuffs (`type` is `buff` / `debuff`) | The converted dictionary has no field for them. `ability_scores` does not change |
| `text_status` | Only adds `{status_name, description, duration}` to `Character.status`. `intensity` and `effects_per_turn` are lost in the conversion |
| A defensive stance in free input | The narration describes defending, but the effect fields are empty (1 observation) |
| Two `instant_damage` entries on the same target | Overwritten by the base score of the later one |

`319_` applies these to the numbers.

## 2.10.3 What the referee actually produced

The distribution over 2,869 referee records in `output_data` (the tally procedure is in VERIFICATION_LOG.md [§2.85](../../verification/2.85.md)).
The records come from several worlds and protagonists, so this is not a comparison under equal conditions.

### Intensity (`power` of `instant_damage`, 878 entries)

| Kind of action | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| Overall | 12.2% | 37.8% | 30.2% | 16.5% | 3.3% |
| Normal attack | 6.9% | 60.6% | 21.2% | 9.4% | 1.9% |
| Free input | 3.6% | 22.4% | 47.7% | 21.5% | 4.8% |
| Skill | 28.6% | 54.3% | 2.9% | 14.3% | 0% |
| Enemies and companions | 39.7% | 12.3% | 19.9% | 24.0% | 4.1% |

- Free input gets a higher intensity than a normal attack (`strong` or above is 74% versus 32%)
- `instant_damage` entries per action: none in 2006 actions, one in 848 actions, two in 15 actions
- The referee picks the intensity to match the described result (what happened to the target), not the described determination of the attacker (VERIFICATION.md [§3.171](../../verification/3.171.md))

### Modifications (`PowerModification`, 690 entries)

They are attached to 23.7% of all actions.
Average intensity counts `weak` as 0 and `extreme` as 4.

| Modification | Count | Average intensity of actions with it |
| --- | --- | --- |
| `power_increase` large | 82 | 2.38 |
| `power_increase` medium | 356 | 1.45 |
| `power_increase` small | 143 | 1.00 |
| `power_decrease` medium | 41 | 0.60 |
| `power_decrease` small | 41 | 0.31 |
| No modification | | 1.75 |

The referee attaches an increase to a lower intensity to express a value between two intensity levels.
Intensity and modification are not independent, and only the large `power_increase` has a higher average intensity than no modification.
Modifications that are not in the schema (`hit_location_specification`, `duration_change`) are also returned.

### Additional effects

| Kind | Count | Contents |
| --- | --- | --- |
| `TextStatusEffect` | 205 | Poison, restraint, terror, broken stance, pinning and so on. `intensity` is 1 in 130 entries, and `duration` is almost always 3 |
| `AttributeEffect` | 40 | Dex reduction is the most common with 15. Str changes come next |
| `InstantHeal` | 14 | |
| `escape_from_battle` | 0 | No record of the referee returning it |

## 2.10.4 Formulas for battle values

Enemies, companions and the player use the same formulas for HP, attack and defense.

```text
m = (level + 5) ÷ 5                      level coefficient (5.2 at Lv21, 10.4 at Lv47, 13 at Lv60)

max_hp            = Con × 4 × m
attack_power      = Str × m
magic_power       = Int × m
get_npc_defense() = average of the 6 ability scores × m     = get_attribute_average() × m
```

- Ability scores do not rise with level ([§2.17](growth.md#217-experience-level-and-training)). Level affects only the level coefficient m
- `attack_power` keeps the value built from the original ability scores (`original_ability_scores`) and does not change when an injury lowers `ability_scores`. `get_npc_defense()` is calculated from the current `ability_scores` on every call
- `Character.defense` was 0 for everyone observed. It is not used in the defense calculation

### Base score (`calculate_battle_effect`)

```text
NPC (enemy, companion) physical   2 × attack_power × k
NPC (enemy, companion) magical    2 × magic_power × k
Player physical                   2 × √(attack_power × weapon attack) × k   (get_base_damage_value)
Player magical                    2 × √(magic_power × weapon attack) × k
```

| Intensity (`power`) | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| Coefficient k | 1.0 | 1.2 | 1.5 | about 1.95 | about 2.45 |

- The base score includes a random factor of about ±5% (how it was measured is in VERIFICATION.md [§3.171](../../verification/3.171.md))
- The base score of an NPC does not use the weapon. An official answer also says this is by design
- `get_base_damage_value` uses `statistics.geometric_mean`. If either argument is 0, it raises `StatisticsError`
- The return value of `calculate_battle_effect` is a sequence of 8 elements, and damage goes into the first as `{target's name: base score}`. The other elements are unconfirmed

### Enemy ability scores

A base point per enemy tier is distributed over the 6 ability scores according to the archetype (`archetype`).

```text
get_enemy_attributes_base_point(tier, difficulty)  -> base point
get_character_attributes(base point, archetype)    -> 6 ability scores
```

| Tier | Base point (difficulty 20) | Base point (difficulty 46) | Observed archetypes |
| --- | --- | --- | --- |
| `normal` (minion) | 11.37 | 12.34 | `balanced` |
| `miniboss` (mid-boss) | 13.37 | 14.50 | `tank` / `striker` |
| `boss` (boss) | 16.52 | 17.92 | `striker` / `juggernaut` |

- An enemy's level is difficulty + 1
- The base point barely grows with difficulty. Enemies at a high difficulty are stronger mainly because the level coefficient is larger
- `tank` has outstanding Con, and `juggernaut` has high Str and Con. At the same level, differences in tier and archetype change HP by up to about 1.9 times and the base score by up to about 2.3 times
- When an NPC is generated, `get_npc_attributes(value)` returns the base point

### Skill use counts

`Character.skills` is `{name: {..., "current_uses": remaining, "max_uses": limit}}`.
Escape (`逃げる`) is `-1 / -1` and has no limit.

| Who | Behavior after it is used up | Recovery |
| --- | --- | --- |
| Player | Unconfirmed | Restored between the end of a quest and a rest at an inn (the exact point is unconfirmed) |
| Companions and enemies | Use is not blocked, and the remaining count goes negative. The skill list passed to the referee still contains the skill, like `uses_left: -23`, and it keeps being chosen | A companion's remaining count is restored neither at the end of a quest nor by a rest at an inn |

The remaining count of the normal attack (`16 / 16`) does not go down for NPCs.
`137_` removes used-up skills from the list passed to the referee and restores companions' counts with a rest.

## 2.10.5 Attack effects and sound effects

`resolve_battle_effect` reads `battle_action["vfx"]` to choose the attack effect.

| vfx | Image folder (under `Assets/effects/`) |
|---|---|
| slash | `battle_dark_/slash1` |
| blow | `blow` |
| fire / fire_aoe | `battle_dark_/fire2` / `battle_dark_/fire_aoe3` |
| ice / ice_aoe | `battle_dark_/mix_ice_earth1` / `battle_dark_/ice_aoe1` |
| thunder / thunder_aoe | `Thunder_480p` / `Thunder_aoe` |
| earth | `battle_dark_/earth3` |
| water | `485.png_(64x64)` |

`vfx` in the referee's return type is a `Literal` of the 8 values other than `blow` and `water`.
Those two only have playback code and are never played in the game without MODs.
The referee chose slash in 87% of the records.

### Images

| Range | Path |
| --- | --- |
| One target | `InstantaleApp.effect(src, width=192, height=192, pos_hint={enemy position})` → `InstanTaleHUD.start_effect` |
| All targets | `InstantaleApp.window_effect` → `InstanTaleHUD.start_window_effect`. Once per action. Screen transition effects use the same function |

- The frame images in the folder are shown in file name order, about 0.07 seconds each. Enlargement is nearest-neighbor (`NearestNeighborImage`)
- A folder given by absolute path can be played too
- No image appears for an action with no damage or an action where an enemy attacks an ally
- An all-target image leaves its last frame on the screen after playback. If a MOD uses its own images, put a transparent frame at the end

### Sound effects

Play one with `SoundManager.play_sound(app, name)`.
Names include `クリック` (click), `ダメージ1` to `ダメージ3` (damage), `斬撃` (slash), `打撃` (blow) and `接敵（通常）` (encounter, normal).
Fire, thunder and ice have two each by size, like `炎（小）` (fire, small) and `炎（大）` (fire, large).
There are also one for boss encounters and one for the start of trade.
Both the image display and the sound playback are scheduled on the Kivy `Clock` and run about 0.4 seconds after the action ([§2.11](bgm.md)).

### Adding `vfx` options

The free-input referee (`referee_player_any_input_new_new`) validates the LLM's response again with a `FormattedStructure` defined inside the function, separate from the return type used for sending.
If you extend only the return type passed to the sending function, the added value raises `ValidationError` in `FormattedStructure`, and the thread that processes the turn terminates.
`FormattedStructure` is a local class inside the function, so replacing a module attribute does not replace it.
`342_` is an example implementation (VERIFICATION.md [§3.111](../../verification/3.111.md)).

<!-- ja-source: 0=da39a3ee5e 1:2.10=563e41a493 2=525db20321 3=ae2b1d01c9 4=d8c29dd12d 5=4bff6355dc 6=2cf82a712f 7=3ab7f585c2 8=8d25888ac7 9=f8ba0ba130 10:2.10.1=8de8c69c86 11=ca577f41fe 12:2.10.2=5acb446b73 13=4481fb8c3d 14=3760e376cc 15:2.10.3=73ae35f9de 16=bd4d5a9b37 17=d7263c49f7 18=ee628afe98 19:2.10.4=ef4ae2d242 20=d13806f917 21=dc21926656 22=ac1a711c2c 23:2.10.5=87e25e2f21 24=b8241bca83 25=d3b398b18e 26=e19dde2315 -->
