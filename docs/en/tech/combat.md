# Combat numbers and effects

MODs that handle combat numbers do not import each other. They pass values through the loader's integration APIs.
The MOD that provides a value registers a function, and the MOD that uses the value, or the loader, calls it.
Pass the MOD's folder name as the registering MOD (`owner`).
When a MOD is disabled, the loader removes the registrations under this name (`durations.forget`).

## 3.3.5 Equipment values and enemy multipliers (`combat`)

This API passes numbers only.
The equipment slots and the equipped items are handled by `equipment` ([§3.3.6](equipment.md)).

```python
from instantale_modloader import combat

# The side that provides equipment values. Returns None if there is no equipment
combat.declare(combat.ATTACK, lambda app, holder: ..., owner=owner, write=write)
combat.declare(combat.DEFENSE, lambda app, holder: ..., owner=owner, write=write)
# The side that uses the values. If None, the game's value is not changed
weapon = combat.attack(app, attacker)
armor = combat.defense(app, defender)

# The side that applies a multiplier (%) to enemy HP and damage. Register, then call it per enemy. The last argument is the default when no registration returns a multiplier
combat.declare(combat.ENEMY_SCALER, lambda app, holder: True, owner="319_battle_tactics")
percent = combat.enemy_percent(combat.ENEMY_HP, app, enemy, ENEMY_HP)
percent = combat.enemy_percent(combat.ENEMY_DAMAGE, app, attacker, ENEMY_DAMAGE)
# The side that provides the multiplier of a specific enemy. Returns None for enemies it does not handle
combat.declare_enemy(combat.ENEMY_HP, lambda app, enemy: ..., owner="339_town_factions")
combat.enemy_scaler()                      # the name of the MOD applying the multiplier / ""
```

- The equipment function returns only the equipment value (the total, if several pieces are summed). The side that uses the value implements its conversion to the damage of one hit
- If the registered function raises an exception, or returns a number of 0 or less or a non-numeric value, the result is `None`. While an item is lent ([§3.3.6](equipment.md)), the value of the lent item is returned
- For `declare` of the same kind, the later registration takes effect. Any number of MODs may register with `declare_enemy`; the functions are called in registration order and the first positive number is used
- If `enemy_scaler()` is `""`, the MOD that provides the enemy multiplier increases the enemy's HP itself
- The registered functions are called from inside the combat calculation. Do not rebuild the equipment slots inside them
- After a load, also return a value for characters whose equipment screen has not been opened yet. The game does not save companions' `equipments` (VERIFICATION.md [§3.77](../../verification/3.77.md))

| Design | Reason |
|---|---|
| A companion's equipment value is multiplied by a rate and added to the original value | If a weak weapon lowered the value below the original, equipping it would be a disadvantage. If the larger value were used, the companion's original value would always win (VERIFICATION.md [§3.70](../../verification/3.70.md)) |
| The protagonist's equipment is not handled by this API | The game passes the equipment value to `get_base_damage_value` / `get_instant_damage` |

The test is `test_combat.py`.

## 3.3.26 The cap on value and difficulty (`value_limits`)

When calculating rewards, talent points, item prices, and weapon and healing numbers, the game caps difficulty and value at 76 (VERIFICATION.md [§3.112](../../verification/3.112.md)).
A MOD that includes the part above 76 in the calculation registers a cap, and MODs that generate items limit the value to that cap.

```python
value_limits.provide(owner, ctx, fn)    # the side that raises the cap. Called inside apply(). fn() -> the cap (an integer)
top = value_limits.value_max()          # the side that limits the value. The game's cap (QUEST_DIFFICULTY_VALUE_MAX, 76) if there is no registration
by = value_limits.raised_by()           # the registering MOD that raised it above the game's cap / None
```

- The largest of the registered caps is used. It never goes below the game's cap
- The side that limits the value calls `value_max()` each time it does so. If the result is copied into a constant, a settings change on the side that raises the cap is not reflected
- The scale of value shown to the LLM ("the maximum is 76") is not changed. Raising it would increase the value of generated items across the board
- There is one registration per registering MOD (`owner`). A registration whose `ctx` is no longer valid (the MOD's generation has ended) is not included. An exception from `fn` is recorded in `errors` and treated as no registration

The test is `test_value_limits.py`.

## 3.3.27 Ability score modifiers (`abilities`)

A MOD that adds to or subtracts from ability scores, through equipment, meals, illness and so on, registers the modifier with this API.
The loader returns values with the modifiers added only while specific functions in which the game reads ability scores are running, and does not write to the character's ability scores.

```python
# Modifiers determined by state (equipment and so on). Called every time ability scores are needed
abilities.declare(owner, fn, label="Name")    # fn(app, holder) -> {"strength": 3, …} | None
# Modifiers with an expiry
entry = abilities.add(app, holder, {"strength": 2}, until=abilities.days(3), owner=owner, label="Inn breakfast")
abilities.remove(app, entry)
```

| Function | Behavior |
|---|---|
| `declare(owner, fn, write=None, label=None)` | Registers a function that returns modifiers. One per registering MOD (`owner`). `label` is the name shown in the breakdown (a string or `label(app, holder)`). If omitted, the name of the registering MOD |
| `add(app, holder, amounts, until=None, owner="", label="")` | Adds a modifier and returns its id. Returns `None` if it cannot be added |
| `scores(app, holder)` / `bonus(app, holder)` | The six ability scores with modifiers added (minimum 1) / only the total of the modifiers. Called by MODs that use ability scores outside the functions where modifiers are applied |
| `score(app, holder, "dexterity")` | One ability score with modifiers added. If the modifiers cannot be calculated, the value of `ui.ability_score` (without modifiers), and `None` if that is not available either. Called by MODs that use a single ability score in their own checks |
| `breakdown(app, holder)` | The breakdown `[{owner, label, amounts, until}]` |
| `raw(holder, name)` | The original value without modifiers. Returns the same value even when called from inside a function where modifiers are applied |
| `situations(app, holder)` | Those of `SITUATIONS` (`always` / `quest` / `battle` / `boss` / `low_hp`) that currently apply. Used to evaluate conditional modifiers and to display them. `quest` means a quest is in progress |

`until` is one of `abilities.days(n)` (for n days), `abilities.REST` (until the next time a room is chosen at an inn), `abilities.BATTLE` (until the end of the next battle), and `None` (until `remove` is called).

### Functions where modifiers are applied

| Function | Value the modifier is added to | Calculation affected |
|---|---|---|
| `BattlePhaseManager.calculate_battle_effect` | Strength × m to `attack_power`, Intelligence × m to `magic_power` | Base score (protagonist, companions, enemies) |
| `Character.get_npc_defense` | `ability_scores` | Defense |
| `BattlePhaseManager.battle` | `ability_scores` | Turn order |
| `QuestEventManager.execute` | `ability_scores` | Conversion of quest events |
| `document_emotion_scores_new` | The second argument (the protagonist's Charisma) | Impressions after conversations and quests |

m is the level factor (level + 5) / 5 (GAME.md [§2.10.4](../game/battle.md#2104-formulas-for-battle-values)).
It does not apply to max HP.
On the status screen, the loader appends the total of the modifiers to the ability scores in the form `筋力: 30(+4)` (Strength: 30(+4)).

- Do not hook the functions in the table from a MOD to add modifiers. The values read inside a MOD's wrapper on those functions already include the modifiers
- If a modifier needs a maximum, the MOD that returns it applies the limit
- Enemies have no id, so `add` cannot be used for them. Return the modifier from the function registered with `declare`
- Modifiers with an expiry from a disabled MOD are only left out of the total, and stay in the file

| Design | Reason |
|---|---|
| Modifiers are added at every read, instead of being written and later restored | If the game recalculates the ability scores in between, too much is subtracted when restoring |
| Accessors (data descriptors) are set on the three attributes of `Character`. Reads outside the functions in the table above, and all writes, handle the original value | Modifiers do not mix into the values read by saving, screens, or other MODs |
| Strength and Intelligence modifiers are converted to attack power and magic power before being added | The base score reads only `attack_power` / `magic_power`, and `attack_power` is not recalculated after a load |
| The loader applies a single wrapper on the outermost side (`boot()` → `install`) | The modifiers are also added to the values read inside the MODs' wrappers |
| The Charisma modifier is added only when the value passed in equals the protagonist's original Charisma | It is not added when the function is called with another value |
| The minimum is 1 | With an attack power of 0 the game's `geometric_mean` raises an exception (GAME.md [§2.10.2](../game/battle.md#2102-from-vocabulary-to-numbers)) |
| Modifiers with an expiry are saved in `state/abilities/<world>×<protagonist>.json` | To give them the same lifetime as the save ([§3.11](files.md)) |
| `REST` modifiers are removed before `VacationStartManager.execute` | To keep modifiers added inside the processing of the stay |
| An exception in a registered function is treated as no modifier, and ability scores read inside that function are the original values | Battle does not stop. Infinite recursion with the accessor is prevented |
| A data descriptor that was already set is called inside the accessor. One set later is stored in `inner` instead of replacing the accessor | The monitoring MOD (`244_`) sets a descriptor on the same attribute |

The test is `test_abilities.py`.

## 3.3.28 Battle effects (`battle_effects`)

A MOD with effects that influence combat calculations, such as equipment effects or the protagonist's traits, registers only a function that returns the effects of each character.
The code that applies the effects exists once, in the loader.

```python
def effects(app, holder):                  # None if there is no effect
    return {"critical": 15, "reduce": 10, "slayer": {"boss": 30}}

def on_kill(app, actor, defender):         # called when an enemy is defeated. May return a list of lines to show in the story text
    return ["(... is settling into your hand: 10 kills)"]

battle_effects.declare(owner, effects, on_kill=on_kill, write=write)    # one per registering MOD. on_kill can be omitted
```

| Function | Behavior |
|---|---|
| `effects_for(app, holder)` | Returns a dict with the return values of all registrations added up |
| `text_of(kind, amount, target, lang)` | Returns the value as text. `ボス戦 +30%` (boss fights), `受けるダメージ -10%` (damage taken). The effect names are in `LABELS` |
| `boons(app, holder)` | The set of names of the good effects among the statuses currently on the character. Anything without a record is treated as a bad effect |
| `mark_boon(app, holder, name, good=True)` | Records whether an effect is good or bad. A MOD that writes directly to `Character.status` calls it after writing |
| `used_effects(skills, skill, response)` | The effects of the skill used in the response of the referee (the LLM call that judges battles), `[(effect, [target names])]`. The response for the protagonist's action has no skill name, so pass the `skill` argument of the conversion function |

Values are a positive %.
Only slayer is `{target: %}`.

| Group | Kinds (`KINDS`) |
|---|---|
| Attacking | Critical `critical`, absorb `lifesteal`, pierce `pierce`, slayer `slayer`, poison `venom`, flinch `daunt`, curse `curse`, growth `growth`, execute `execute`, chain `teamwork` |
| Receiving | Resolve `endure`, thorns `thorns`, regen `regen`, guard `guardian`, resist `resist`, nimble `evade`, last stand `desperate`, heavy `heavy`, bind `binding` |
| Benefits that do not attach to items | Reduction without a cost `reduce`, healing boost `mend` |
| Costs (`COST_KINDS`) | Fragile `fragile`, falter `falter`, healing block `unmend`, backlash `backlash`. The larger the value, the greater the disadvantage |
| Price effect | Presence `presence`. Not used in battle |

How each effect is applied is described at the top of `battle_effects.py`.

- The loader adds the return values of different registering MODs and caps them with `CAPS` (reduction at 90%). How to add within the same MOD is decided by the providing side
- Attacking effects apply only to allies' actions, and the registered functions are not called for enemies
- The Dexterity reduction of heavy and the buy price change of presence are registered by the MOD that provides the effect with the ability score (§3.3.27) and price ([§3.3.4](prices.md#334-inn-prices-inn_room-of-prices)) integration APIs
- If a registered function raises an exception, it is treated as having no effect

| Design | Reason |
|---|---|
| Reduction, heavy, bind, and last stand are multiplied in sequence, not added | If added, merely combining different kinds of effects would reach 100% |
| Falter is rolled only once, at the first hit calculation of an action, and if it succeeds, all damage of that action becomes 0 | If rolled per hit calculation, the more enemies an action targets, the lower the chance that the whole action fails |
| The game's healing is corrected by the difference in HP before and after `resolve_battle_effect`. HP restored by absorb is excluded from the difference | No function that receives the healing amount as an argument has been found |
| Resist is rolled right after `convert_llm_output_to_instruction_dict` and `resolve_battle_effect` on an enemy's action, only for newly added status ailments. Those included in `boons` are not removed | `319_` writes ability drops in the former, and the game writes the referee's ailments in the latter |
| Whether an effect is good or bad is recorded when it is applied. Good ones are those with healing and no damage in `effects_per_turn`, and those recorded as good with `mark_boon` | `Character.status` has only a name, a description and the turns left, and the wording is not enough to determine it |
| Backlash is applied only once, when `check_battle_end` returns a truthy value. It also applies to a character who escaped and was put into `escaped_member_in_battle` | That return value is the condition that ends the battle loop (GAME.md [§2.10](../game/battle.md)) |
| The wrapper goes outside the MODs and inside the ability score integration API (`boot()` → `install`) | It adds to the damage after `319_` has replaced it |

Lines for effects that were applied are written to `out\battle_effects.log`.
The tests are `test_battle_effects.py`, `test_equipment_bonuses.py`, and `test_player_trait_effects.py`.

<!-- ja-source: 0=da39a3ee5e 1=8bf23d29cf 2:3.3.5=6a8b46aa77 3:3.3.26=c8ea8ce572 4:3.3.27=0021cfc922 5=c8b88e86a5 6:3.3.28=407b5c878c -->
