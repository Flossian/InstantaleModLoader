# `118_batch_message_render`: Choose how text appears (gradual / all at once) and the color of read text

Lets you choose how text appears, and turns text you have finished reading gray.
It does not change the conversation history or the text in saves.

| Setting | Meaning |
| --- | --- |
| How messages appear | `click` (default) / `always` |
| What counts as older text | `seconds` (default) / `sessions` |
| Seconds to keep recent messages white | Default 10.0. When the criterion is `seconds` |
| Messages to keep white | Default 1. When the criterion is `sessions` |

`click` (default) uses the game's original character-by-character typing,
and if you click anywhere on the screen while it is typing, the rest appears at once and the typing ends.
The click is not intercepted, so you may go on and press a choice.
If short notice lines (up to 60 characters) are waiting behind it, the same single click shows them one after another and stops before a long message.
Turning the mouse wheel does not cut it short (because you are only reading back through the text).

`always` stops redrawing per character and reflects the text in the texture all at once.
After scrolling to the start of the new part, it removes the cover one line at a time down to the end.
You do not lose track of where the new text is, and the last line is never seen first.
Only when the range of the new text cannot be identified does it fall back to a short fade.

The game rebuilds the texture of the whole text label every time it adds one character,
and this rebuilding accounts for most of the typing time.
Choose `always` only if you want to cut that down.

Text you have finished reading is turned 50% gray.
There are two ways to choose where "finished reading" starts.
`seconds` is the time elapsed since it was added, and `sessions` is how many times text has been added since (one message = one session. With 1, only the latest message is white,
and with 3 the latest three stay white).
In either case the color changes only at the moment text is added, and the color does not move while you are reading.

<!-- ja-source: 0=da39a3ee5e 1=a3bfe28209 -->
