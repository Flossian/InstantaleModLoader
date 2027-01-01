# `116_ui_party_expand`: Show the 4th and later party members

Even if you hire three companions and form a party of four, the party panel on the right of the screen shows only three.
This is because the game creates only three slots in the panel.
The fourth is not missing from the roster; conversations and battles proceed with the fourth included.

Only when a fourth member exists, one small button appears just above the party panel.
Pressing it stretches the panel upward and the missing slots appear; pressing it again returns to the original three slots.
The size of one member does not change (only the panel grows).
If you press an added slot, you enter a conversation with that companion.
While the character sheet is open, the button is hidden and the panel goes back to the original three slots. Both return when you close the sheet.

When expanded, the companions line up from the top row of the panel: first, second and so on.
Each row has the same size and spacing as the original slots, without shifting by even one dot.
The added slots get the same border as the game's.
When you hire, part ways with or swap a companion, the number and contents of the slots follow on the spot.

There is a limit on the number of rows to stretch.
You can choose whether the limit is set by head count or by a proportion of the window height.
With the proportion, enlarging the window adds rows and shrinking it removes them.

When there are more companions than the limit, `◀ ▶` appear to the left of the toggle button, and you turn pages to show the rest.
One page holds as many members as the row limit, and the whole panel (including the original three slots) is swapped.
The same companion never appears on two pages.
If the last page is not full, the band shrinks to that number of members (but not below the original three rows).
On every page, companions line up from the top row.
When expanded, the original three also move toward the top of the panel, and when collapsed they return to their original positions.
On an end page, the button for the direction you cannot go becomes faint and cannot be pressed.
Collapsing returns to the first page.

When expanded, what was originally there goes under the panel.

- The game's choice buttons are not touched.
  Instead, the newly covered area is blocked with a black plate.
  The text underneath does not show through,
  and pressing there stops at the plate (pressing the panel's slot enters a conversation as before).
  Restoring only removes the plate, so the game's state is not rewritten
- Buttons added by other MODs (by default, the toggle button of `113_ui_text_expand` appears exactly at this position)
  become invisible and unpressable only while the panel is expanded.
  They return when it is restored

| Setting | Meaning |
| --- | --- |
| How many rows to show when expanded | By member count (default) / By window height |
| Most rows to show when expanded | Used with "By member count". Default 8. If fewer rows fit on the screen, that caps it |
| How far up the panel may grow (share of the window) | Used with "By window height". Default 0.6 (the top of the band does not go above the point 60% up from the bottom of the window). It never becomes narrower than the original three rows |
| Hide buttons the panel covers | Default ON. If OFF, the hidden buttons remain pressable |
| How portraits fit the added slots | Fit in slot (default; fits within the slot keeping the aspect ratio) / Fill slot (fills the slot ignoring the aspect ratio; the original three slots fill by cropping the image, so use this to get closer to them) |
| Where to put the button | Above the panel (default, right-aligned) / Panel top-right (inside the panel) / Top right / Top left / Bottom right / Bottom left |
| Button icon | Double chevron (default) / Chevron / Arrow / Person / Frame / Text. Drawn with white lines on no background, and the up and down directions swap when pressed |
| Icon stroke width and opacity | Default 2.0px / 0.85 |
| Button size | In px (default 32) |
| Button text | Used only when you choose Text as the icon (before expanding: `仲間` (Companion); after expanding: `戻す` (Restore)) |
| Always show the button | Default OFF (not shown when there are up to three members) |
| Start expanded | Default OFF |

It does not touch the roster, saves or battles.
The added slots are made by duplicating the slots that exist now at run time.
Turning pages does not swap the contents of the slots; it swaps where the slots are placed (slots that do not fit on the current page are placed outside the window).
The game still does the drawing and decides whom you talk to when you press.
The structure of the panel that was found, and whom each duplicated slot was filled with, are shown in `out\party_expand.log`.
If the fourth slot appears but stays empty, look at the `cell fields:` line in that log
to see what is placed where in the slot.

<!-- ja-source: 0=da39a3ee5e 1=6a10781a11 -->
