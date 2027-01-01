# `122_ui_conversation_log`: Read back text that has already scrolled by

One book icon is added.
Pressing it opens a window with the text that has scrolled across the screen so far (scene descriptions, LLM responses and system messages) in chronological order,
and you can scroll up to read it again.
Pressing it again closes it.
It does not touch the game's text, conversation history or saves (it only reads and records).

The game itself keeps the text that has scrolled by nowhere,
so once the next text arrives, there is no way to check the previous one.
The conversation history is also discarded at the moment that conversation is closed.

The icon appears just to the left of `113_ui_text_expand` if it is installed,
and if not, in the same place as 113 (inside the story text frame, at the top right).
It moves together with 113's button, and its height is matched to that one.
It is hidden while the character sheet is open.

The log is kept per world in `state\conversation_log\<world name>.jsonl`.
If you start a new protagonist in the same world, the previous protagonist's log moves to `state\_retired\`, and the new protagonist starts empty.
It remains after you close the game until the next time you play, and it is not deleted when you clean up `out\`.
When you no longer need to read it back, you can delete the whole folder (nothing is left on the game's side).

| Setting | Meaning |
| --- | --- |
| Where to put the button | Left of 113 (default) / Frame top-right / Top right / Top left / Bottom right / Bottom left |
| Button icon | Book (default) / Book (closed) / List / Speech bubble / Text. Drawn with white lines on no background |
| Icon stroke width and opacity | Default 2.0px / 0.85. Raise them when the icon blends into the background and is hard to see |
| Button height | In px (default 32). When it sits next to 113 it matches that button's height, so this is not used |
| Gap from 113's button | In px (default 6) |
| How many messages to keep | Default 500. Beyond that, the oldest are deleted first |
| Show timestamps | Default ON. Each text gets a `── MM-DD hh:mm ──` heading. If OFF, texts are separated by one blank line |
| Draw a white border around the window | Default ON. Draws one white line along the edge of the window. Use it when the boundary with the background is hard to see |
| Window font size (x the narration's) | A multiple of the story text (default 1.0 = the same size as the game's text). Lower it only when you want more to be readable at once |
| Button text | Used only when you choose Text as the icon (default `記録` (Log)) |

You cannot play with the window open (until you close it, operation moves to the window).
If new text arrives while it is open, the window follows to the bottom only when you were reading at the very bottom.
A position where you are reading partway is not moved.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| The icon does not appear | The `conversation log: keeping the last ...` line in `out\modloader.log`. If it is not there, the MOD is not installed |
| The window stays empty | The `loaded N entr(y/ies)` line in `out\conversation_log.log`. Either no text has scrolled by yet, or the world name has changed |
| The button does not come next to 113 | The `button placed by the ...` line in the same log. If it is not `beside 113`, 113's button was not found |
| Old text does not appear | The amount shown in the window has an upper limit (200,000 characters). The overflow is the older part, and it remains in `state\conversation_log\<world name>.jsonl` |

<!-- ja-source: 0=da39a3ee5e 1=d9c887e5c6 2=3a1694f2ff -->
