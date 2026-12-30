# 2.20 Lawfulness

## Key points

- `lawfulness` is a number kept per area. The normal value is 10, and the smaller it is, the more heavily you are wanted
- You may rewrite the value directly. There is no function that reads or writes it
- When you arrive at a facility in an area where you are wanted, the game decides at random whether guards appear
- If the guards catch you, there is a trial, and the verdict is imprisonment or the death penalty. There is no acquittal
- Fighting guards, fleeing the colosseum and fighting a specific character each lower that area's lawfulness by 10

## Data

Lawfulness is stored in `area_history` of `Character`, with the area id (a string) as the key.
The format is the same for the player and NPCs.

```python
player_data["area_history"] = {
    "0": {"residency": {"total_days": 909, "last_stay_end": 104},
          "achievements": ["…"], "lawfulness": 10},   # ← one for each area id
}
```

| Item | Contents |
| --- | --- |
| `lawfulness` | Below 0 you are treated as a criminal. The lowest value observed is `-170`, and no lower limit has been found. The upper limit is unconfirmed |
| `residency` | `total_days` is the total days stayed, and `last_stay_end` is the days passed since your last stay (0 for the area you are in). Areas never visited have a record too, with `total_days` 0 and `last_stay_end` equal to the days elapsed in the world |
| `achievements` | An array of sentences about achievements in that area. The LLM adds 1 or 2 sentences per quest clear, including changes in the area |

Three of the five conversation functions take the arguments `area_residency` / `area_achievements`, but the values are always None ([§2.24](conversation.md#224-giving-an-npc-in-a-conversation-knowledge)).
The real achievements are included in `【プレイヤーキャラの情報】` (player character information) of the system prompt, in the form `この土地での活躍: ['<功績の文>']` (achievements in this land).

The relationship to the citizenship classes (`DisplayCitizenshipChoice` / `GetCitizenshipManager` and others) is unconfirmed.

### Changes in lawfulness

| Event | Change |
| --- | --- |
| Fighting guards (win or flee) | -10. The same in an area where you are not wanted |
| Fighting a specific character (win or flee) | -10 |
| Colosseum | +5 for a win, -10 for fleeing |
| A misdeed in a free action | Lowered according to `lawfulness_loss`, returned by the summary at the end of the action. The returned value and the drop do not match (in one case 5 was returned and it fell by 20; in another 3 was returned and it did not fall) |
| Being released | Only that area returns to 10 |

For a battle, lawfulness drops after the ending (`BattleEndManager.execute` / `end_phase`) is done.
By the time `refresh_choice_buttons` shows the choices of the next screen, it has already dropped.

## The guard lottery

Inside `MovePhaseManager.move_phase`, which moves you to a facility, the game reads the lawfulness of the destination area and decides at random whether guards appear.
When guards appear, `大人しく捕まる` (Surrender quietly) and `抵抗する！` (Resist!) are shown in place of the facility's choices.

- The facility type is not used as a condition. Guards appear at the underworld office too
- The exe's constants include `0.333333`, so the chance when you are wanted is estimated at about 1 in 3. The lawfulness threshold for being wanted is unconfirmed
- The request for the scene description (`narrator`) does not include the lawfulness
- The destination is decided by the arguments of `MovePhaseManager(app, connected_node_id, facility_move_to_id, area_id)`

You can avoid the lottery by setting lawfulness to the normal value only while the move is processed.
An example implementation is the underworld office handling of `336_`, which uses `enter` / `leave` of the `arrivals` integration API (TECH.md [§3.3.21](../tech/loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)).

## Arrest, trial and prison

```text
Guards stop you  「大人しく捕まる」→ TrialStartManager(app, charge, incident)
                 「抵抗する！」    → BattleStartManager (battle with guards)
TrialStartManager     the LLM generates the prosecution's request → buttons 「わかりました」「濡れ衣だ」
TrialPhaseManager     the LLM generates the judge's verdict
   imprisonment → every button leads to ImprisonmentStartManager(app, years, charge, incident)
   death penalty → 「嫌だ！」→ ExecutionPhaseManager → GameOverManager
ImprisonmentStartManager   →「服役する」
ImprisonmentPhaseManager(app, remaining years, charge, incident, sentence)   one press of the button passes 1 year. With 0 years remaining, 「出る」
ImprisonmentEndManager(app, sentence)
```

### Trial

| Item | Contents |
| --- | --- |
| Sentencing request | Passed as the first element of `TrialPhaseManager`'s args, in the form `{'prosecutor_statement': '<line>', 'sentencing_request': {'type': 'imprisonment', 'years': 15}}` |
| Plea | The text of the pressed button is passed to the judge's prompt. Text sent by free input is passed in the same way, but the screen does not say so |
| Return type of the verdict | `sentence_generator` returns `Verdict {statement, sentence}`. `sentence` is `{type: "imprisonment", years: integer}` or `{type: "death"}` |
| Criteria for the verdict | The judge's prompt instructs "300 years of imprisonment" or death if the plea is a joke, and leniency if it shows remorse. The protagonist's background is also considered |
| Acquittal | Not in the return type. If 0 years is returned, the game proceeds to a 0-year sentence. `336_` treats 0 years as an acquittal only in a trial where the plea met its conditions for acquittal |
| Death penalty | You are executed even if you send a plea on the `嫌だ！` (No way!) screen. `savedata.json` is deleted |

In the requests to the prosecution and the judge (`get_sentence_sought` / `get_sentence`), what follows `人生ログの全体象: ` (the overall life log) is not text but `<scripts.characters.Character object at 0x…>`.
This is a game bug that converts the object itself to a string, and the life log is not passed to the LLM.
`336_` replaces this part with the text returned by `context_manager.get_life_log_text`.

### Prison

| Item | Contents |
| --- | --- |
| Passage of a year | One press of `服役する` (Serve sentence) runs `elapse_days(365)` once, adds +1 to the age and runs `save_game` once |
| Location, money, items, equipment | They do not change. The "former belongings" at release appear only in the text |
| Lifespan | Death in prison is handled by `DieFromOldAgePrison`. The prompt's text says 60 (65 when not in prison). The actual threshold is unconfirmed |
| Release | You move to the entrance of the area where you served. The lawfulness of other areas does not change |
| Background | Not updated even when you leave the cell. Calling `change_background_image_to_current_location` updates it |
| Conversation | Pass `ConversationStartManager(app, character id)` to `process_choice` to start one. When it ends, you return to the prison screen |
| With companions | Unconfirmed |

## Battle with guards (`enemy_type='guard'`)

```text
BattleStartManager(app, enemy_type='guard', enemy_content=None)
  .execute -> .start_battle -> sb_1 -> create_guard_enemies
      guard_npc_generator(area, world, 20)              -> 1 EnemyData
      generate_enemy_instance_from_quest_dict(
          {'type': 'normal', 'data': ...},
          base_image, pixelated_image, pos_prompt, neg_prompt, 20)   × 3 units
        get_enemy_exp_lvl('normal', 20)                 -> 21
        get_enemy_attributes_base_point('normal', 20)   -> 11.37
  -> app.current_enemy_dict = {'衛兵1': …, '衛兵2': …, '衛兵3': …}
  -> BattleEndManager.end_phase -> guard_battle_summarizer(area, world, player, combat_log)
```

A single number, the difficulty, decides the enemies' strength.
The level is difficulty + 1, and the number of enemies is 3 regardless of the difficulty.

| Difficulty | Level | Base point of ability scores | Number of enemies | HP |
| --- | --- | --- | --- | --- |
| 20 | 21 | 11.37 | 3 | 228 to 248 |
| 75 | 76 | 12.62 | 3 | 776 to 908 |

The difficulty the game passes was 20 in every observation.
It depends on neither the player's level nor the lawfulness.
How it is decided is unconfirmed (VERIFICATION_LOG.md [§2.51](../../verification/2.51.md)).

`generate_enemy_instance_from_quest_dict` returns `None`, and the generated enemies are added to `app.current_enemy_dict`.

The `EnemyData` that `guard_npc_generator` returns:

| Item | Value |
| --- | --- |
| `description` | A description (a few hundred characters in Japanese) |
| `look` | `category` (`monster` / `human_female` / `human_male`) and `image_generation_prompt` (an array of English words) |
| `race` | A string with no restriction on its value (`Human` and so on) |
| `size` | `tiny` / `small` / `medium` / `large` / `huge` |
| `archetype` | Fixed to `balanced` |

There is no name item; the manager sets the name `衛兵` (guard).

### Starting it from a MOD

| Goal | Method |
| --- | --- |
| Start the battle | Create `BattleStartManager(app, 'guard', None)` and call `execute` |
| Change the strength | Replace both the 3rd argument of `guard_npc_generator` and the last argument of `generate_enemy_instance_from_quest_dict` |
| Change the names | Right after `start_battle` returns, rewrite the keys of `current_enemy_dict` and `Character.name`. Do not assign a new dictionary to `current_enemy_dict`; replace only the contents of the same dictionary object |

An example implementation is the bounty hunters of `336_` (VERIFICATION_LOG.md [§2.52](../../verification/2.52.md)).

## Battle with a specific character (`enemy_type='specific'`)

```text
BattleStartManager(app, 'specific', [<character id>])
```

- The enemy is the character object in `world.characters` itself. After the battle, its HP stays below 0
- When you reload a save made mid-battle, the enemy is a different `Character` built from `current_enemy_data`, and its `id` is None
- For an opponent whose HP reaches 0, the game's `BattlePhaseManager.check_character_death` writes `config['is_dead'] = True` ([§2.22](npc.md#222-an-npc-leaves-through-configis_dead)). To keep them alive, the MOD sets it back to `False` before `BattleEndManager.execute` (`execute` calls `save_game` inside)

The manager that ends the battle depends on how the battle started.

| How it started | Manager that ends it | Lawfulness |
| --- | --- | --- |
| A MOD starts it after closing the conversation | `BattleEndManager` (`won` / `escaped`) | -10 whether you win or flee |
| It starts from a line in conversation (inside `FreeInputStart`) | `BattleEndInFreeAction`. No value indicates win or loss | Depends on `lawfulness_loss`, returned by the summary at the end of the action |

In the first case `guard_battle_summarizer` generates the summary of the battle.
The situation in its system prompt is fixed to "they were spotted by guards and a battle began", so it is written as a battle with guards whoever the opponent is (VERIFICATION.md [§3.98](../../verification/3.98.md)).

## Facility choices

The game builds buttons in the order of `Facility.choices` and adds `会話する` (Talk) at the end.

| Facility | Order on the screen |
| --- | --- |
| Shop | `売買する` (Trade) / `出る` (Leave) / `会話する` |
| Blacksmith | `装備の強化` (Equipment Upgrade) / `出る` / `会話する` |
| Town office (`administrative_office`) | `労働の募集をみる` (Browse jobs) / `市民権の発行` (Citizenship) / `出る` / `会話する` |
| Underworld office | `裏の依頼掲示板` (Underground Request Board) / `闇労働の募集をみる` (View Illegal Jobs) / `情報屋` (the informant) / `出る` / `会話する` |
| Inn | `出る` / `宿泊する(Nヵ月)` (Stay for N months) / `会話する` |

- The position of `出る` differs by facility. Do not assume a particular order or string when deciding where to insert or look for a button
- An inn's `choices` holds only `出る`, and `宿泊する` (`DisplayVacationChoice(app, period_months)`) is added afterwards. `135_` reorders them
- A load restores the saved button order as it is ([§2.3](ui.md#23-steps-for-changing-choices))
- Choices are rebuilt when a conversation ends. Add a MOD's buttons with the `choices` integration API (TECH.md [§3.3.14](../tech/choices.md))
- At the underworld office the choices do not fit in the four on the left, so the right column opens
- The underground request board and the informant are choices that the developer lists as unimplemented (`NotImplementedManager`). Illegal jobs are `DisplayIllegalLaborChoice`

The game without MODs has no choice that clears a wanted status.

## Work at the town office

```text
労働の募集をみる                    DisplayLongTermLaborChoice     get_labor_reward(app.highest_cleared_quest_difficulty)
  16ヵ月(n) / 32ヵ月(n) / やめる    LaborChoiceManager(app, 4, 4 or 8, wage per round)
する / やめとく                     LaborStartManager(app, 4, rounds, wage per round)
働く / やめる                       LaborPhaseManager(app, 4, remaining rounds, wage per round, start day, earnings so far)
                                    LaborCancelManager(app, start day)
```

The second argument, 4, is the number of months per `働く`, and it changes with age (the table below).

| Item | Contents |
| --- | --- |
| Wage per round | `get_labor_reward` calculates it from the highest difficulty of a cleared quest (514 at difficulty 89) |
| Processing of one `働く` (Work) | Runs `elapse_days(120)` (at 4 months), adds one wage to the money and runs `save_game` once. The LLM is not called |
| Amount shown in the choice | 16 months is wage × 4 × 1.125, 32 months is wage × 8 × 1.25 |
| Amount actually paid | Only wage × rounds. The premium shown in the choice is not paid |
| Quitting partway | No penalty, and the wages so far remain |
| Life log | Whether you complete or quit, one entry starting with `〈労働の記録〉` (labor record) is added to `life_log` |
| Days stayed | `area_history[エリアの id]["residency"]["total_days"]` (`エリアの id` is the area id) grows by the days that passed |

Partway through the 32-month contract, the button text changes to `働く...` (Work...) and `やめる！` (Quit!).

### Differences by age

| Age | Months per `働く` at the town office | Months per term at the underworld office |
| --- | --- | --- |
| up to 29 | 3 months | 3 months |
| 30 to 34 | 4 months | 4 months |
| 35 to 39 | 5 months | 5 months |
| 40 to 44 | 6 months | 6 months |
| 45 to 49 | 7 months | 7 months |
| 50 to 54 | 8 months | refused |
| from 55 | refused | refused |

- The number of rounds (4 or 8 at the town office, 3 terms at the underworld office) and the wage per round do not change with age
- Only age decides a refusal; stamina and injuries are not used as conditions. The refusal screen shows `乞食をする` (Beg on the street; `BeggingStartManager`)
- Calling `elapse_days` alone does not run the processing for death from old age (`DieFromOldAgeManager` and others). The processing that continues from `乞食をする` has `DieFromOldAgeBegging`

<!-- ja-source: 0=da39a3ee5e 1:2.20=7a60f44816 2=82eb2e96cb 3=5de31ed0eb 4=3f50e174ee 5=f121fd6e10 6=75c7456cc6 7=4eeb29017a 8=454ae91e0d 9=bde0db152e 10=751d0a7691 11=3caa1973e1 12=768e851684 13=62f5e82384 14=0dd3b81b51 -->
