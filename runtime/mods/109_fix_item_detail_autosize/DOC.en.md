# `109_fix_item_detail_autosize`: Fix item descriptions being cut off

Fixes the description box having a fixed size, which made long descriptions and long names unreadable.
The frame grows only when the text does not fit (items of ordinary length look the same).

| Setting | Meaning |
|---|---|
| Widest the detail box may grow (x original) | The largest multiple of the original width (default 3.0) |

## When something goes wrong

| Symptom | What to do |
|---|---|
| An item description is cut off partway | Inject again. The frame then grows. A description too long to fit even so is capped at the height of the screen |

<!-- ja-source: 0=da39a3ee5e 1=a0699f095e 2=3cb0660871 -->
