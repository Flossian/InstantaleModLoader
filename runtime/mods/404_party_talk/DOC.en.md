# `404_party_talk`: Talk with the whole party

In the unmodded game, conversation is always one-on-one, and even if you have companions, you can talk to only one at a time.
If you install `403_`, the conversation partner comes to recognize the companions,
but the companions just stand silently and never cut in on what you say.

This MOD adds one "Talk with the party" (`パーティーメンバーと話す`) to the list of partners that appears after you press "Talk" (`会話する`) (before "Cancel" (`やめる`)).
When no NPC is present and "Talk" itself does not exist, it adds its own "Talk" here,
and pressing it opens a list with only "Talk with the party" and "Cancel".
When you press it, one of your companions is chosen (at random), and you enter an ordinary conversation with that person.
The difference is only during that conversation: each time you say something, all the companions react from their own standpoints.

```text
"Right? I think your shooting is amazing too, you know, but me, I..."
Alice Smith: Oh, how nice of you to say. (smiles happily and leans her shoulder in closer)
Hana Miyabi: ...An inefficient exchange of praise. There is no correlation between shooting accuracy and physical destructive power.
```

- The choice appears only when there are 2 or more companions. With 1, it is no different from an ordinary conversation, so it is not shown
- One of your statements is one round, and in one round each companion reacts at most once.
  Some companions may not react, and instead of a line they may give only an action description such as (polishing a gun)
- The first one chosen (the anchor) is the game's own conversation partner, so they react first in every round.
  The other companions are displayed after them in order
- The portraits of all participants line up side by side at equal intervals (by default within 0.32 to 0.68 of the screen width. With 2 people, 0.32 and 0.68; with 3 people, 0.32, 0.5 and 0.68. In roster order).
  The two ends can be moved in the settings. The defaults are values that do not overlap the column of choices on the left (up to 0.2) or the companion panel on the right (from 0.78)
  The game's own partner frame stays as the anchor and only its position is shifted, and frames of the same shape are added for the other companions.
  When the conversation ends, the frames disappear and the partner frame's position returns.
  If you turn the setting "Line up the companions' portraits" OFF, the portrait switches to the person who spoke, and returns to the anchor afterward
- If `347_conversation_expressions` is installed, the expressions on the companions' portraits also change to match their lines.
  A companion who spoke gets the expression of that line, and a companion who did not speak in that round returns to the neutral face.
  A companion with no expression portraits stays on the game's own portrait
- For a companion's character, it uses the game's own settings and their feelings toward the protagonist (affinity), plus only reads the records of `311_` (the person's current portrait, view of the player) and
  `403_` (relationships among companions), and puts them in. It writes to neither
- The conversation is the game's own, so it ends the same way as the game's. "Finish Conversation" (`会話を終了する`)
  is displayed as "Finish Party Talk" (`話し合いを終了する`) only while this MOD is active
- During this conversation, the choices of other MODs, such as "Part ways here" (`ここで別れる`) (`348_`) and `<Transfer Items>` (`＜アイテムの受け渡し＞`) (`402_`), do not appear.
  Both are choices for a conversation with one partner, and in a scene where you are talking with everyone, the partner is not fixed
- In this conversation, whatever you ask for in free text, the game's state does not change
  (no travel, trade, battle or item operations happen. The companions only respond with attitude)

The LLM call that has all the companions react replaces the conversation's LLM call,
and the game's one-on-one call does not run (one LLM call per statement).
The record is `out\party_talk.log`. In `output_data\` it remains under the name `mod_party_talk`.

| Setting | Meaning |
|---|---|
| The choice that starts the conversation (`会話開始の選択肢`) | Default "Talk with the party" |
| The choice that ends the conversation (`会話終了の選択肢`) | Default "Finish Party Talk" |
| Maximum participating NPCs (`参加NPC上限`) | Default 6. Counted from the top of the roster |
| Recent conversation rounds passed to the LLM (`LLMへ渡す直近の会話数`) | Default 12 rounds (counted by the number of your statements. It does not shrink however many lines the companions have) |
| Line up the companions' portraits (`仲間の立ち絵を並べる`) | Default ON. When OFF, the method of switching to the person who spoke |
| Left end / right end position of the portraits (`立ち絵の左端の位置 / 右端の位置`) | Default 0.32 / 0.68 (a ratio to the screen width. The centers of the companions at the two ends). If the people overlap the UI, move inward; if the spacing becomes too tight, move outward |

## Limitations

- The companions' lines are not included in the game's conversation summary. The companions' lines are not piled into the game's history, and are recorded on this MOD's side.
  If they were piled in, the extraction of `311_` would read them as statements by the conversation partner (the anchor)
  (the game's `conversation_history_to_text` draws assistant under the partner's name).
  Therefore what remains in the summary and life log when the conversation ends, and in the memory of `311_`, is only the anchor's lines.
  The relationship updates of `403_` read the same history, so exchanges among the companions are not reflected in relationships
- What `317_reputation` and the like insert into the conversation's LLM is not included in this conversation
  (the replaced call does not pass through them). If you want it included, add it to this MOD's prompt
- The choice appears only in the list of partners after you press "Talk". It does not appear in the root menu, the inn's room selection, during a stay,
  during battle or in the quest list. The guild's "Talk to adventurers" (`冒険者達と話す`) list has the same shape but is not shown (the same way of telling as the recruit button of `320_`)
- On a root menu with no NPC (a screen that has an exit but no "Talk"), its own "Talk" is added at the end.
  It is not added on a screen where the game's own "Talk" exists. It is also not added during a conversation, during battle or while a popup is open
  (it does not look at `in_shopping`, which remains even after leaving a shop)
- Even when the game's "Talk" list has no partners (only "Cancel". The guild and so on), "Talk with the party" appears
- Names the LLM returns are checked against the participants' names, and people who do not exist and second reactions are removed (they remain in the log as `dropped=`)
- Companions with no portrait are not lined up (this does not happen in the unmodded game. It is a case of a save broken by hand, and this MOD does not take care of it)
- If you open the character sheet while they are lined up, the player's own portrait on the right overlaps the companions' frame (the sheet's window sits on top, so the real harm is slight)

## Troubleshooting

| Symptom | What to do |
|---|---|
| The choice does not appear | There are fewer than 2 companions, or you have not opened the "Talk" partner list. If `out\party_talk.log` has no `added ... to the talk list`, it was not regarded as the list (it did not pass through `DisplayTalkChoice.execute`, or the spec of another screen is mixed in) |
| "Talk" does not appear though no NPC is present | `party_talk.log` has no `added own '会話する'` (added its own "Talk"). If `own '会話する' withheld: ...` appears, that flag (battle, conversation, popup) is set. If there is nothing, it is a screen with no exit (`MovePhaseManager`) |
| Pressing it does not start a conversation | Look at what follows `pressed` in `party_talk.log`. If it is `ERROR ConversationStartManager not found`, the injection was before `__main__` |
| No companion reacts | Look at `round N anchor=... extras=[] dropped=[...]`. If `nonparty:` entries line up, the LLM is returning other names |
| A companion's portrait is black | The portrait switch is done via Clock. If it appears, check whether `modloader.log` has a `party talk:` line |
| The portraits do not line up | `party_talk.log` has no `portrait added`. If it is `WARN character_image not found`, the HUD's partner frame could not be looked up |
| The companions' frames remain after the conversation ends | `portraits removed` did not appear. Look at `party talk: cannot remove` in `modloader.log`. They disappear if you return to the title |
| "Part ways here" or `<Transfer Items>` appears during a party talk | In version 11, the party-talk screen was changed to have only this MOD's choices (the `claim` of the loader's `choices` integration API). If it appears, look at the `choices:` lines in `modloader.log` |
| `structured -> None; fallback no-structure` | A model that cannot use structured output. If it can be read with `no-structure`, it works. If not, `WARN fallback unreadable` |

## Origin

A prototype by MoririnJP (`404_party_talk` v6) was provided,
and after fixing the portrait switching and the handling of conversation history, the method of lining up portraits and the way of showing the choices were added.
The record of confirmation in the real game is in VERIFICATION_LOG.md §2.78, and the remaining items to confirm are in VERIFICATION.md §3.41.

<!-- ja-source: 0=da39a3ee5e 1=bcbec51712 2=27164f1a7d 3=4bdc440e4d 4=3206b59169 -->
