# `141_ui_free_input_echo`: Keep text sent outside conversations in the story text

The text you send inside a conversation, the game shows in the story text as one line, "protagonist name: text".
The text you send outside conversations (free actions, battles, explanations at a trial and so on) appears nowhere in the story text.
The GM's narration starts abruptly, so when you read back you cannot tell what you did.
This MOD adds the text you sent from the input box outside a conversation to the story text as one line, as it is.
It does not attach a name, so that it does not look like speech.

It adds only when the game accepted the send.
It does not add inside a conversation, in haggling at a shop, or for `Speak` (`発言する`) in battle (the game shows those itself, so there would be two lines).
Only in a conversation with a companion during a quest, the game does not show your own speech, so it is added in the same "protagonist name: text" form as ordinary conversations.
If `122_ui_conversation_log` is installed, the same line is kept in the read-back window.
The contents of the text sent and the way it is handed to the game do not change.

The record is `out\free_input_echo.log` (one line per send with the destination and whether it was shown; up to 300 lines).

## When something goes wrong

| Symptom | What to do |
|---|---|
| The text you sent does not appear in the story text | Look at `out\free_input_echo.log`. `echoed` means it was shown. `send was not dispatched` means the game did not accept the send. If there is no line, the MOD is not applied (look at `modloader.log`) |
| Your speech or the text you sent appears on two lines | Tell us, with the destination name shown on that send's line in `out\free_input_echo.log` |

<!-- ja-source: 0=da39a3ee5e 1=18f0ec08da 2=2d5d79e5a5 -->
