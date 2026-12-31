# Conversation

## 3.3.36 Adding processing before and after conversation events (`talks`)

```python
from instantale_modloader import talks

talks.on(owner, ctx, (talks.TURN, talks.TURN_IN_QUEST), after=fn)       # after one player input is processed (also in conversations during a quest)
talks.on(owner, ctx, (talks.FINISH,), before=fn, after=fn, always=True) # before and after the end processing of the conversation
```

Register inside `apply()`.
The arguments `enter` / `leave` can also be used. The registration rules and the common attributes of `call` are in [§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving).

| Kind | Hooked function | When it is called |
|---|---|---|
| `TURN` | `ConversationPhaseManager.conversation_continued` | After the player has made one input (worker thread). The partner's reply is shown inside `orig` |
| `TURN_IN_QUEST` | `ConversationInQuestPhase.conversation_continued` | At the same time as `TURN`, in a conversation during a quest |
| `END` | `ConversationEndManager.execute` | Right after `会話を終了する` (Finish Conversation) is pressed. The function of `FINISH` is called inside `orig` |
| `FINISH` | `ConversationEndManager.finish_conversation` | The end processing of the conversation. It includes the LLM summary and takes up to 120 seconds (GAME.md [§2.5](../game/conversation.md#25-conversation)) |

| Attribute | Contents |
|---|---|
| `call.partner` | The id of the conversation partner. None if it cannot be obtained |
| `call.choice_text` | The `choice_text` argument of the game's function. None for `FINISH` and when it cannot be obtained |
| `call.app` / `call.obj` | The app / the manager |

- Get the conversation partner from `call.partner`. `app.in_conversation` is cleared inside the `orig` of `FINISH`, so `call.partner` holds the value the loader obtained before `orig`
- Outside the before and after handlers, get it with `talks.partner_of(app)`
- `on["conversation_start"]` / `["conversation_end"]` of `modnpc` ([§5.7](modnpc.md)) are separate callbacks called once per registered NPC, and are unrelated to `talks`

The loader's wrapper is added when the first MOD to register is applied.

### Conversations in which the partner has not noticed the player yet

A conversation in which the player only watches from a distance also starts and ends as an ordinary conversation in the game's processing.
A MOD that counts having talked to the partner, such as "the first conversation after returning from a quest", excludes such conversations with `talks.unnoticed(app)`.

```python
talks.declare_unnoticed(owner, ctx, fn)   # the side that creates the conversation (inside apply()). fn(app) -> bool
talks.unnoticed(app)                      # the side that counts. True means the partner has not noticed the player yet
```

- It can also be used in the `before` of `FINISH`. The conversation history has been cleared by the time of `after`, so get it in `before`
- It returns False when nothing is registered. If `fn` raises an exception, it is treated as False

The test is `test_window_c4.py`.

## 3.3.16 Adding judgments to the conversation summary request (`talk_summary`)

When a conversation ends, the game has the LLM summarize its full text (GAME.md [§2.25](../game/conversation.md#225-conversation-memory-current_log--relationship--life_log)).
That request already contains the partner's character profile, their feelings toward the player, and the full text of the conversation.
A MOD that judges something from the contents of a conversation can add fields to this request instead of calling the LLM separately.
A separate call would extend the wait until the conversation ends by that much.

```python
talk_summary.install(ctx, write)                          # call inside apply(). There is one hook even if several MODs call it
talk_summary.ride(owner, ctx, begin, settle, fields)
#   begin(talk) -> the instruction text / None (add no fields to the summary of this conversation)
#   settle(talk, answer)   called after the summary response is returned. answer is a dict of only that MOD's fields / None (the response could not be obtained)
#   fields      {"field name": type} (int / str)
```

`talk` is one dict per summary, and the same dict is passed to all MODs that added fields.

| Key of `talk` | Contents |
|---|---|
| `app` / `character` / `messages` | The app, the partner's character, and the full text of the conversation |
| `npc_id` / `name` / `player` | The partner's id, the partner's name, and the protagonist's name |
| `lang` | The language of the prompt (`ja` / `en`). Used to choose the language of the instruction text |
| `status` / `detail` | The result and a supplement |

| `status` | Meaning |
|---|---|
| `"answered"` | The response was obtained |
| `"not_sent"` | The summary request was not sent |
| `"no_structure"` / `"no_system"` / `"cannot_extend"` | Fields could not be added to the request |
| `"retried"` | The request with the added fields failed, and the original request was resent |
| `"unreadable"` | The response could not be read |

- Field names must not overlap between MODs. If they overlap with those of a MOD registered earlier, the fields of the MOD registered later are not added to that summary (recorded in `errors`)
- If `begin` raises an exception, that MOD's fields are left out of that one summary. An exception in `settle` is only logged. In both cases the registration remains
- Affinity written in `settle` is reflected in the feelings text generated at the end of that conversation. The game generates the feelings text after `settle`

`talk_summary.player_engaged(messages)` returns whether the player said anything, or took any action other than starting and ending the conversation.
The lines for starting and ending a conversation are identified by the Japanese notation (`TRIVIAL_ACTIONS`) and by the game's translation of `TRIVIAL_LINES` (in English, `<Action: Talk>` / `<Action: End Conversation>` / `<Action: End Trade>`. [§5.17](i18n.md)).
`action_of(text)` returns the "…" part of `<行動: …>` (Action). It supports only the Japanese notation, and returns None for `<Action: Talk>`.

| Implementation | Reason |
|---|---|
| The instruction texts are added to the end of the first system message, in order of registration | Some chat templates can place system only at the beginning |
| On failure, the original request is resent once | So that the summary is not lost. The resend is once regardless of the number of MODs |
| The response is returned to the game with the added fields removed | So that the results of judgments are not included in the summary record, conversation memory, or the save |

The tests are `test_talk_summary.py` and `test_i18n_game_match.py`.

## 3.3.8 The cap on affinity raised by conversation (`talk_affinity`)

A MOD that uses affinity as the progress of a relationship can lower, for a specific NPC, the cap up to which conversation can raise affinity.
This keeps affinity from reaching the maximum through conversation alone, which would prevent the events the MOD prepared from occurring.

```python
talk_affinity.limit(owner, ctx, fn)          # called inside apply() by the MOD that limits the NPC's affinity. fn(app, npc_id) -> cap / None
value, by = talk_affinity.ceiling(app, npc_id, your_own_cap)   # called by the MOD that raises affinity, right before raising it

talk_affinity.include(owner, ctx, fn)        # side that adds its MOD NPCs. fn(app, npc_id) -> true if conversation may change their affinity
talk_affinity.included(app, npc_id)          # side that changes affinity. Whether the MOD NPC was added
```

- `ceiling` returns the lowest of your own cap and the registered caps. `by` is the owner that specified that value, or None if your own cap is the lowest
- It can only lower the cap. It can neither raise the cap nor stop affinity from going down
- The MOD that changes affinity (`337_`) does not cover MOD NPCs that cannot become companions. For NPCs the player keeps talking to, such as the residents of `935_`, the MOD that owns them adds them with `include`
- There is one registration per owner. If `fn` raises an exception, it is treated as not specifying a cap

The test is `test_talk_affinity.py`.

<!-- ja-source: 0=da39a3ee5e 1=eed558bfee 2:3.3.36=6cb78dd2e5 3=9db4cc79fd 4:3.3.16=6638e10aec 5:3.3.8=47ffd059c3 -->
