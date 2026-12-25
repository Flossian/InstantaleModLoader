# Characters at rest, ties with companions, and showdowns

Integration APIs for MODs that bring characters living in the world as enemies, and for MODs that handle how companions feel.

| Purpose | Integration API | Section |
|---|---|---|
| Keep a character from appearing for a set number of days | `absences` | §3.3.48 |
| Record and read how companions took the protagonist's crimes, and whether they parted | `bonds` | §3.3.49 |
| Run everything from a character stopping the protagonist to the end of the battle | `showdown` | §3.3.50 |

For each API, call `install(ctx, write)` inside `apply()` before using it.
Records are saved in `state/`, per pair of world and protagonist.

When an earlier save data is loaded, records dated after that save data are treated as never having happened (the same goes for `crimes`).
This covers rests, partings, how a companion took a crime, the record of leaving without finishing the protagonist off, and a showdown in progress.
The record files are rewritten the next time the game saves successfully, so loading the original save data again without saving brings the records back.
Going back within the same day is not distinguished.

## 3.3.48 Keeping a character away for a set number of days (`absences`)

A defeated character is not killed but rests, and returns to their former life when the days have passed.

```python
absences.rest(app, npc_id, days, why="injury", by=OWNER)   # the day they return / None (companions in the party do not rest)
absences.is_away(app, npc_id)                              # a MOD that picks characters does not pick them if this is true
absences.days_left(app, npc_id) / absences.away_ids(app) / absences.end(app, npc_id)
```

- This API removes them from the list of people to talk to and from the guild's list of adventurers. A MOD that draws a character at random checks `is_away` itself
- They return without any processing when the day comes. Specifying a shorter rest during a rest does not shorten it
- Their HP is restored to the maximum when they start to rest
- They are not hidden with `config['is_dead']`, because the MOD that manages the character would treat them as dead and pick another character
- They are not removed from `Area.adventurer_npcs` either. The game shares dictionaries between the world and the save, so the world of the next protagonist could change too

## 3.3.49 How companions feel, and partings (`bonds`)

```python
bonds.unspoken(app, npc_id, min_days)              # crimes not talked about yet {"stage", "rows"} / None
bonds.set_view(app, npc_id, stage, view, words)    # view is bonds.ACCEPT (accepted) / bonds.RESENT (resents it)
bonds.resented(app, npc_id)                        # the heaviest stage still resented / None
bonds.exempt(owner, ctx, fn)                       # if fn(app, npc_id) is true, they neither resent nor leave
bonds.declare_topic(owner, ctx, fn)                # topics other than crimes that a companion confides
bonds.leave(app, npc_id, why, words, attacked=False)   # records a parting. Returns the rows that became rumors
bonds.part_company(app, npc_id)                    # removes them from the party and places them in a facility
bonds.parting(app, npc_id)                         # the record of the parting / None
bonds.former(app)                                  # ids of characters who accompanied before and do not now
bonds.spare(app, npc_id) / bonds.spared(app, npc_id)   # the record of leaving without finishing the protagonist off (once each)
```

- The stages are those of `crimes` ([§3.3.47](crime.md#3347-the-record-of-the-protagonists-crimes-crimes)). `PETTY` is not covered
- If a heavy stage was accepted, lighter stages are treated as accepted too. Crimes not talked about yet do not count as resented
- `leave` turns crimes that only that character knows about into rumors and sends them to `rumors`
- `leave` does not remove them from the party. When they say in a conversation that they are leaving, the game removes them first while processing the reply, so check the return value of `part_company`

### The reply when hiring them again

Hiring a character who parted is not forbidden.
The record of the parting is added to the conversation's prompt, and the LLM decides whether they agree.

- It covers the reply to `雇いたい` and the family's `パーティに入れる`
- After a refusal, if nothing has changed, the same reply is shown without sending a request
- What counts as a change is a new crime, atonement, each step of 10 in affinity, and the passing of 90 days
- When they accompany again, the record of the parting is deleted, and crimes and other topics they resented are treated as accepted

The test is `test_crimes_bonds.py`.

## 3.3.50 Running a showdown (`showdown`)

It runs "stopping the protagonist → choices → ending the conversation → battle → outcome".
A MOD defines only who comes, why, and how it ends, in a subclass of `Story`.

```python
showdown.provide(owner, ctx, story)                              # registers an instance of Story
showdown.launch(app, owner, npc_id, data, appear="", priority=20, cancel_if=None)   # stops the protagonist when idle. True if it was queued
showdown.engaged(app)                                            # whether a showdown is in progress or queued
showdown.active(app)                                             # the showdown in progress / None
showdown.run(app, label, fn, then=None)                          # runs fn, which waits for the LLM, with the waiting display
showdown.later(app, label, fn, then=None)                        # calls run once idle
showdown.candidates(app, gap=10)                                 # adventurers who could be hired [{"id", "former", "level"}]. The protagonist's family is not included
showdown.block(owner, ctx, fn)                                   # removes the ids fn(app) returns from the candidates
showdown.declare_mode(owner, ctx, fn)                            # how far companions may react "off" / "leave" / "turn"
showdown.close(app, then=None, end_text=None, moves_on=False)    # closes the conversation without a fight, then calls then(app)
showdown.strength_of(app, npc_id)                                # the current strength {"level", "scores"} / None
showdown.match_strength(app, npc_id, share=1.0, start=None)      # brings the strength closer to the protagonist's. (level before, level after) / None
```

| Method of `Story` | Contents |
|---|---|
| `opening` / `note` / `situation` / `reason` | Text for the prompts of the first line, the conversation, the companions' reactions, and the battle summary |
| `started` | The conversation began. Record the day they appeared and the like here |
| `options` | The choices `[(label, fn(app, row))]`. The choice to fight is `showdown.fight` |
| `scale` | Multipliers of the opponent's HP and blow (%) |
| `won` / `escaped` | The protagonist won / fled. `escaped` is also called when, after defeating the opponent, the protagonist lost to a companion who took the other side and survived |
| `lost` | The protagonist lost to the opponent. `None` is a game over, `{"text", "then"}` means they survive |
| `slays` | If true, the opponent dies when the protagonist wins (they do not rest). A companion who took the other side is not affected |
| `spares` | Whether the protagonist survives a loss. Used to keep the narration during the battle from writing that they died |

For a character who comes as a hired hand, use `showdown.Challenger`.
It includes the choices to talk a former companion out of it and to pay more than their fee, and leaving once per person without finishing the protagonist off.

### Rules of the flow

- Before the fight, the opponent's level and ability scores are raised to the protagonist's (`match_strength`. They are never lowered). The ratios between ability scores do not change
- To raise the strength little by little, save `strength_of` at the start, pass it as `start`, and make `share` the proportion since the start. If it is calculated from the current values each time, the growth of the ability scores is lost to rounding
- The battle is `BattleStartManager(app, "specific", [id, …])`. The game treats it as a battle with guards and lowers the lawfulness, so it is set back to the value before the fight
- A defeated opponent is not killed but rests for `rest_days` days through `absences`. Only in a showdown where `Story.slays` is true do they die
- When the protagonist loses to a companion who took the other side after the opponent was defeated, `lost` is not called. If `spares` is true, the protagonist survives and `escaped` is called; if false, it is a game over. The opponent rests, the same as when the protagonist wins
- If the player attacks the opponent through free input during the conversation, the battle is removed from the answer of the game's judgment, and once the conversation has closed the battle starts through the same processing as `showdown.fight`. For what happens when the battle is left to the game, see GAME.md [§2.26](../game/conversation.md#226-rolls-outside-quests-the-master-ais-roll_the_dice)
- If the opponent joined the party during the conversation, they are removed from the party before the fight. The opponent's joining in the same answer as the attack is removed too. Other characters' joining is kept
- An attack on another character who happens to be there is left alone
- Do anything that cannot be undone, such as a payment or recording a promise, in the `then` of `close`. If the conversation could not be closed, the player returns to the choices
- Even if `launch` returns True, it may be canceled while queued (the protagonist left on a quest, `cancel_if` returned a reason, another save data was loaded, and so on)
- Check `engaged` before choosing an opponent, and skip that occasion if it is true. A False from `launch` also covers a character it cannot start with
- To move on to the next scene, such as a trial, after the processing, pass what starts it as `then`. If it is started inside `fn`, the previous choices become clickable again
- The showdown in progress is saved in `state/showdowns/<世界>×<主人公>.json`. If the game is closed during the conversation or the battle, it continues from there
- It is saved only until the battle ends. If the game is closed during what the `then` of `lost` does after a loss (a line or a trial), the rest is not carried out, because resuming could repeat something that had already started, such as a trial

### Companions' reactions

Before the choices are shown, one request decides what everyone in the party does.

| Companion | Actions they can choose |
|---|---|
| Has accepted it, has not talked about it yet, or is covered by `bonds.exempt` | Fight beside the protagonist |
| Resents a crime up to `SABOTAGE`, or learned of the crime for the first time there | Fight beside the protagonist, leave |
| Resents a crime of `ROBBERY` or above | Fight beside the protagonist, leave, take the other side (one at most) |

- If there is no answer or it cannot be read, they fight beside the protagonist
- Leaving and taking the other side happen after the conversation ends
- If it ends without a fight, a companion who had decided to take the other side is also recorded as having left
- `Story.allowed` can add actions, as for a faction's assassin

The test is `test_showdown.py`.

<!-- ja-source: 0=da39a3ee5e 1=69b9bacf6f 2:3.3.48=512ab41a82 3:3.3.49=3339029057 4=58fbca4b8a 5:3.3.50=8b18e7d094 6=0d3279863e 7=ac02ff3a2f -->
