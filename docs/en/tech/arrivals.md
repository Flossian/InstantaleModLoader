# Arriving at a facility

For MODs that start a conversation in which an NPC speaks to the protagonist right after arrival at a facility.
The MOD that starts the conversation is decided with `offer` / `winner` (§3.3.7), and the first line of that conversation is replaced with `opening` (§3.3.41).

## 3.3.7 Selecting the MOD that starts a conversation (`arrivals.offer`)

So that two MODs do not start a conversation on the same arrival, each MOD makes an offer with a priority, and only the one with the highest priority starts.

```python
from instantale_modloader import arrivals

arrivals.install(ctx, write)                    # inside apply()
arrivals.offer(app, owner, priority)            # right after the move, when the MOD decides to start a conversation
if arrivals.winner(app) not in (None, owner):   # once the game accepts input, right before starting the conversation
    return                                      # another MOD was selected, so do not start
arrivals.withdraw(app, owner)                   # only when called off before the conversation starts
```

- The offer with the highest priority is selected. If equal, the MOD that offered first. A MOD that gives precedence to the offers of other MODs uses priority 0
- A MOD that calls `offer` must also call `install`. Otherwise the arrival number does not advance and the offer remains until the next arrival
- Do not call `withdraw` after the conversation has started. A MOD that checks `winner` later would start a second conversation
- If you call off the start (the protagonist left the facility, the game never became ready to accept input, and so on), call `withdraw`. Otherwise the MODs that were not selected do not start a conversation on that arrival either
- A MOD that only adds one line to the story text of a move does not offer. Adding the line is not called off by the result of `winner`, so an offer would only stop the conversations of other MODs

An arrival is identified by the move number.
If it were identified by facility and time, the previous offer would remain when the protagonist re-enters the same facility.
Only when no MOD calls `install` is it identified by facility and time (`WINDOW_SECONDS`).

### Processing before and after arrival

Register with `arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)` ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)).
The hook that counts the arrival number is installed with it, so there is no need to call `install`.

| Kind | Target processing |
|---|---|
| `FACILITY` | Arriving at a facility (`MovePhaseManager.move_phase`) |
| `AREA` | Moving from town to town (`AreaMoveManager.execute`) |
| `AREA_SETUP` | Preparing a move from town to town (`AreaMoveManager.__init__`). The destination can also be obtained with `move_of` |

### Speaking first (`approach`)

A MOD in which an NPC with something to say speaks to the protagonist at a facility, starting an ordinary conversation of the game, uses `approach.Approach` (the townspeople's requests of `338_`).
It calls `offer` / `winner` / `withdraw` above and `opening` for the first line (§3.3.41) in the required order.

```python
from instantale_modloader import approach

talker = approach.Approach(ctx, screen, OWNER, priority=5, tag="plea", write=write)   # inside apply()
talker.begin(app, npc_id, line, still=still, done=done)
```

| Argument | Content |
|---|---|
| `line(call)` | A function that returns the instruction for the first line. The same as `text_or_fn` of `opening` |
| `still()` | Called right before the conversation starts. If there is nothing left to say, return the reason as a string |
| `done(call)` | Called after the first line has been returned. Record that the NPC has spoken only here |

- It waits until the game accepts input. If another save is opened, a battle or another conversation starts, a window opens, or there is an offer with a higher priority in the meantime, it withdraws the offer without starting
- When the conversation could not be started, `done` is not called. The MOD tries again on the next arrival
- `talker.starting` is `True` while waiting to start. One `Approach` starts one conversation at a time
- `approach.blocked(app)` returns the reason why an NPC cannot speak first (in battle, on a quest, confined, not on the facility screen, and so on), or None
- `approach.is_at(character, facility)` returns whether the character is at that facility

The tests are `test_arrivals.py` and `test_town_pleas.py`.

## 3.3.41 The first line of a conversation a MOD starts (`arrivals.opening`)

When a MOD starts a conversation, the last item of the prompt's `messages` (the text that indicates that the protagonist spoke to the NPC) is replaced with text such as "the NPC spoke first".
Do not hook `conversation_starter` directly from a MOD.

```python
arrivals.install_opening(ctx, write)          # inside apply()
arrivals.opening(app, owner, npc_id, text_or_fn, ttl=60.0, keep_rest=False,
                 done=None, dropped=None, write=write)   # right before process_choice(ConversationStartManager, ...)
arrivals.cancel_opening(owner)                # when the conversation could not be started. dropped is not called
```

| Argument | Contents |
|---|---|
| `npc_id` | The id of the conversation partner. The text is replaced only when this equals the `character_instance.id` of the next `conversation_starter` |
| `text_or_fn` | The replacement text, or `fn(call)` that returns it. `call.content` is the original text, and `call.lang` is the prompt's language. If None or empty, nothing is replaced |
| `ttl` | How long the reservation is valid (seconds) |
| `keep_rest` | If `True`, only the first line is replaced and the second and later lines are kept. By default everything is replaced |
| `done(call)` | Called after `orig` returns in a conversation to which the replacement was applied. `call.result` is the return value, and `call.text` is the replaced text |
| `dropped(call)` | Called when the reservation is discarded without being used. `call.reason` is the reason, and `call.partner` is the id of the conversation partner |
| `write` | The log function to which the replacement and the reason for discarding are written |

| `call.reason` | Reason |
|---|---|
| `arrivals.DROP_STALE` | Expired |
| `arrivals.DROP_PARTNER` | A different partner, or the partner's id cannot be obtained |
| `arrivals.DROP_REPLACED` | There was a newer reservation for the same partner |
| `arrivals.DROP_MESSAGES` | The last message of the prompt cannot be obtained |

- There is one reservation per registrant (`owner`). The next call of `conversation_starter` deletes all reservations, whether used or not
- The MOD matches the language of the replacement text to the prompt's language. Determine the language with `call.lang` for a function, and with `llm.prompt_language()` for a string. If only Japanese text is passed, Japanese is mixed into the prompt of a conversation in the English display
- If no MOD has called `install_opening`, a WARN is logged when reserving and the replacement is not applied

The line that indicates that the protagonist spoke to the NPC is `<行動: 話しかける>` in the Japanese display and `<Action: Talk>` in the English display.

| Design | Reason |
|---|---|
| All reservations are deleted at the next call of `conversation_starter` | If the reservation of a conversation that did not start remained, it would replace the text of a later ordinary conversation |
| The partner is matched by id | Matching by name would also match a different character with the same name |
| The replacement is made in a copy of `messages` | Rewriting the game's list directly would leave the change in the conversation history |
| One wrapper is installed outermost, after all MODs are applied | So as not to erase text that other MODs add to the same message |
| The wrapper is also installed on `conversation_starter` of the per-language modules (`llm.language_targets`. [§5.3](llm.md#53-the-shared-llm-module-llm)). `arrivals.opening_language_targets()` returns those targets. The return value of `install_opening` is only `[OPENING_TARGET]` | In the English display the English function is called (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)) |

The tests are `test_window_c5.py` and `test_llm_languages.py`.

<!-- ja-source: 0=da39a3ee5e 1=782ecd1f54 2:3.3.7=bba1e17ef1 3=fdf754f658 4=06472c8774 5:3.3.41=5d5b68780e -->
