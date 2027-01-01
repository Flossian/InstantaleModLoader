# `113_ui_text_expand`: Expand the text area with a button

One small button is added in a corner of the screen.
Pressing it expands the frame of the story text (scene descriptions and LLM responses) so you can read it all at once,
and pressing it again restores the original size.
Only the frame is expanded; the text, the conversation history and saves are not touched.
You can keep playing while it is expanded (choices work as before).
While the character sheet is open, the button is hidden and the frame goes back to its original size. Both return when you close the sheet.

| Setting | Meaning |
| --- | --- |
| Width when expanded | How many times the original frame (default 1.0 = the width is not touched). Raising it widens the frame to the right |
| Height when expanded | How many times the original frame (default 4.0 = the maximum). The bottom edge stays put and the frame grows upward, so the input box and status display do not shift. It is capped at what fits on screen (98% of the window) |
| Where to put the button | Above the frame (just above the story text frame, flush right; default) / Above the character (above the portrait and HP panel at the bottom right of the screen) / Frame top-right (inside the story text frame) / Top right / Top left / Bottom right / Bottom left. Above the frame and Frame top-right rise together with the frame as it grows |
| Button size | In px (default 32). The icon is square; with text, the width is twice this |
| Button icon | Double chevron (default) / Chevron / Arrow / Resize / Frame / Text. Drawn with white lines on no background, and the up and down directions swap when pressed |
| Icon stroke width and opacity | Default 2.0px / 0.85. Raise them when the icon blends into the background and is hard to see |
| Button text | Used only when you choose Text as the icon (before expanding: `拡張` (Expand); after expanding: `戻す` (Restore)) |
| Start expanded | Default OFF |

Whatever multiplier you set, the frame does not extend beyond the window.
The original frame size and the size it was actually expanded to are shown in `out\text_expand.log`.
If the button is hidden behind other elements and cannot be pressed, change the placement or reduce the height.

Even if you resize the window, the button position and the expansion of the frame follow
(even while expanded, it collapses once and expands again with the new size).

Together with the story text frame,
its border and background expand too (things stacked at the same place are handled together).
If only the text expands and the border stays at its original size,
look at the `frame neighbours:` line in `out\text_expand.log`
to see what is placed around the frame.

<!-- ja-source: 0=da39a3ee5e 1=fb74fb9d37 -->
