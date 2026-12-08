# `112_ui_text_spacing`: Tighten text spacing that is too wide

Tightens the line spacing of LLM responses and system messages and reduces the blank lines between paragraphs.
It changes only what appears on screen, so the conversation history and the contents of saves stay as they were.

| Setting | Meaning |
| --- | --- |
| Line spacing | A multiple of the game's original value (default 0.8). `1.0` leaves it as the game has it; leave it empty to not touch the line spacing |
| Blank lines kept between paragraphs | Default 0 (no blank lines). `1` leaves it as the game has it; leave it empty to not touch the line breaks of the text |

The original line spacing value is shown in `out\text_spacing.log` (the game's value is `1.8`.
At the default 0.8x it becomes `1.44`).
If it feels too tight or too loose, adjust it within 0.7 to 0.9.

<!-- ja-source: 0=da39a3ee5e 1=c93ef64836 -->
