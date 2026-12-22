# 2.18 Area travel

The days, the fare and a companion's refusal are all decided inside `AreaMoveManager.execute`.

## Flow

```python
process_choice(DisplayAreaMoveChoice, '他の土地へ行く')
process_choice(AreaMoveCofirmation,   '<エリア名>')
process_choice(AreaMoveManager,       '馬車(1000G)' / '徒歩(3ヵ月)')
```

| Class | `__init__` | Role |
| --- | --- | --- |
| `DisplayAreaMoveChoice` | `(app)` | Shows the list of destinations |
| `AreaMoveCofirmation` | `(app, target_area_id)` | Shows the confirmation screen for the means of travel. The spelling is `Cofirmation` |
| `AreaMoveManager` | `(app, target_area_id, mode)` | Runs the travel. It has `method_1` / `show_loading_text` |
| `AreaMoveRestriction` | `(app, target_area_id)` | Shows the screen for when travel is not possible |

| Means | `mode` | Days | Fare |
| --- | --- | --- | --- |
| On foot | `'on_foot'` | `elapse_days(90)` | None |
| Carriage | `'coach'` | `elapse_days(14)` | 1000G |

- To run area travel from a MOD, do not hard-code the value of `mode`; copy the `args` of the button on the confirmation screen (`[target_area_id, mode]`) (example: `307_`)
- The carriage button is shown even when the money held does not cover the fare. Pressing it only shows `金が足りない...` (Not enough money...), and neither days nor money change. `AreaMoveRestriction` is not used

## Text on the screen and in the records

| Shown in | Text |
| --- | --- |
| Screen when on foot | `徒歩で目指す。長旅だ...` (You set out on foot. It's going to be a long journey...) → `.` `..` `...` → `辿り着いた。` (You arrived.) |
| Screen when by carriage | `1000ゴールドを支払った。快適な旅だ...` (You paid 1000 gold. A comfortable journey...) → dots → `辿り着いた。` |
| `life_log` of the protagonist and companions | `<旅の記録>[…]は徒歩で、3ヵ月の時間をかけて「A」から「B」へと移動した。` (moved from A to B on foot, taking 3 months). For the carriage, `は馬車を利用し、14日間の時間をかけて` (used a carriage, taking 14 days) |

The text on the screen is shown with `add_text(context)`, and `AreaMoveManager.show_loading_text` shows the dots.

The amount and the days in the text are constants embedded in it.
The text does not change even if a MOD changes the fare or the days passed to `elapse_days`.
The loader's `durations` rewrites the days in the `life_log` text to the actual number (VERIFICATION.md [§3.126](../../verification/3.126.md)).
`day_start` / `day_end` in `life_log` hold the actual values.

## Refusal by a companion

When a hired NPC is accompanying the protagonist, they refuse the travel before the fare is paid and `elapse_days` is called.

- The check reads only the companion's `relationship["player"]["relationship"]` list. It reads neither affinity nor `state` (VERIFICATION.md [§3.56](../../verification/3.56.md))
- A hired NPC has `['同行中']` (traveling together). A companion whose list includes `家族` (family) does not refuse (`329_` uses this check)
- The LLM generates the refusal line through `llm_manager:area_move_rejector(character_life_log, player, character_instance, worldview)`
- After a refusal, one `<会話: …>` (conversation) sentence that records the refusal is added to the `current_log` of both the NPC and the protagonist

Choosing `家族になろう` (Let's be family) in conversation (`conversation_become_family_response`) adds `家族` to `relationship.player.relationship`.
From then on `パーティに入れる` (Join Party; `FamilyPartyJoinManager`, no price) is shown in place of `雇いたい` (I'd like to hire you.).

When saving, the game copies the `Character` values into `save_data_dict["npcs"]` and then writes them to the file.
A save also runs partway through the refusal processing, so a MOD that replaces a value only during the check restores the original value before the save.

## Days do not pass during a quest

`elapse_days` is not called during a quest (0 of 2,029 records. VERIFICATION_LOG.md [§2.50](../../verification/2.50.md)).

The only way for the LLM to advance days is an operation written in `process` of a free action ([§2.26](conversation.md#226-rolls-outside-quests-the-master-ais-roll_the_dice)).
One operation almost always advanced 0 or 1 day, and 7 at most.
If the date advances during a quest, it is only because a free action ran in between.

<!-- ja-source: 0=da39a3ee5e 1:2.18=71aa552dcd 2=2d09c23cea 3=cf2edc7fc4 4=89e2233c96 5=1e1d35a428 -->
