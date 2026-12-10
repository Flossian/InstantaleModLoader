# `124_ui_craft_window_fit`: Fix overlapping frames on the crafting screen

On the crafting screen, `Inventory` (`所持品`) and `Crafting` (`クラフト`) are lined up from the left, with the grid for the result to their right,
and an arrow and the `Craft` (`作成`) button are placed between them.
The button has a border, so when its position overlaps the grid, two borders appear to cross.
The arrow is buried behind the result grid and cannot be read.
The button width and the gap in the grid are determined by the window size at that moment,
so it happens or does not happen depending on the resolution.

This MOD moves the button and the arrow only by the amount they overlap.
It does not move a single grid.
In order:

1. Slide it to the free space closest to where the game placed it (if the original position is free, nothing is done)
2. If it does not fit in that space, narrow the button down to the width of the gap
3. If it still does not fit after narrowing, move it below the grid (or above it if it does not fit)

It prefers narrowing nearby to jumping to a wide free space far away.
This is because the button and the arrow only mean something when they sit between `Crafting` and the result.
The arrow is placed after the button position is decided, avoiding the button's position too.

| Setting | Meaning |
| --- | --- |
| Gap to keep between frames (px) | Default 6. With 0, the borders touch |
| How narrow the button may be made (share of its original width) | Default 0.6. With 1.0, the width does not change and it is moved below the grid instead |
| Move the arrow as well | Default ON. If OFF, the arrow is not moved and is counted only as something for the button to avoid |

If nothing overlaps, nothing is done.
The measured rectangles and what was done are shown in `out\craft_window.log`.
The words that appear in the log are `clear` = not overlapping, `slid` = slid,
`narrowed` = narrowed and `moved` = moved above or below.

<!-- ja-source: 0=da39a3ee5e 1=3f4b86ced6 -->
