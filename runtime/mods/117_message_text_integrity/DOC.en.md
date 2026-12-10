# `117_message_text_integrity`: Show only the tail of long text so the text does not vanish

The game keeps accumulating the text that has scrolled across the screen without trimming it, until it reaches hundreds of thousands of characters.
If a display label is too long, nothing is drawn at all, and no exception is raised.
This MOD leaves the stored text as it is and narrows only the text put on screen, from the end.
Anything before that is shown abbreviated.
Whether it took effect can be seen from the
`message text integrity installed` line in `out\modloader.log`.

| Setting | Meaning |
|---|---|
| Latest characters kept visible | Default 1000. The upper limit of the latest text put on screen. With the English display it puts on twice as many characters. If you raise it too far, the text may vanish. If it vanishes, lower this first |

<!-- ja-source: 0=da39a3ee5e 1=1f0ed42815 -->
