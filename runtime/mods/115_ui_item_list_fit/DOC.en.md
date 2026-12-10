# `115_ui_item_list_fit`: Fit an overflowing item list inside the screen

The item (skill) list opened from the icon at the lower left of the input box
is stacked upward with the input box as its bottom edge.
When you carry many items, it pushes through the top of the screen, and the first few entries end up off screen where they cannot be pressed.
How many entries it takes to overflow depends on the screen resolution, so this MOD fits the list to the window height at that moment.

When the list no longer fits in one column, it wraps into 2 columns, 3 columns and so on.
It changes neither the position, the row size nor the text size, so it looks the same as before and only the height is reduced.
It does not hide a single row.

| Setting | Meaning |
| --- | --- |
| How much of the window height the list may use | Default 0.9. A smaller value wraps to the second column sooner |
| Most columns to use | Default 4. With 1, it adds no columns (that is, this MOD does nothing) |
| Force a number of columns (0 = automatic) | Default 0 = automatic from the item count and the screen height. With 2, it is always 2 columns even if it fits |

When the list fits in one column, nothing is touched.
If the item count overflows even at the maximum number of columns, a note to that effect appears in `out\item_list.log`,
so raise `Most columns to use` (`列数の上限`).
The structure of the list that was found (type, parent, row count, rectangle) is also written to the same log.

<!-- ja-source: 0=da39a3ee5e 1=cb651c132c -->
