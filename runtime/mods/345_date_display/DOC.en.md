# `345_date_display`: Show the date under your location

Under `Location` in the panel at the lower left of the screen, this MOD shows the date, for example `Date:1年7月17日`.
The unmodded game counts the days but does not show them on the screen.

- When the days advance through an inn stay or travel between towns, it is rewritten immediately
- It only displays the date and does not change how days advance. NPCs do not know the date, and ages do not move with this calendar either
- If `Location` is long and wraps, the date still appears below it. When it does not fit in the panel, the line spacing is tightened, and if it still does not fit, the text is made smaller
- With `415_party_status_outfits`, the dates in a companion's past are also shown in this calendar. They use the display format without a heading such as `Date:`

## Settings

You decide them on the "Settings…" screen.
"All Worlds" (`一括設定`) applies to every world, and "Per World" (`ワールド個別設定`) applies only to that world.

| Setting | Meaning |
| --- | --- |
| Starting year (`ゲーム開始の年`) | Default 1. Day 0 is the first day of the first month of this year |
| Days per year (`1年の日数`) | Default 365. Changing it spreads the days evenly across the months again |
| Months (`月数`) | Default 12. Changing it spreads the days evenly across the months again. The days per year do not change |
| Month names (`月の名前`) | Default is empty. When empty, months show by number, as in `3月` (Month 3). `,` and `:` cannot be used |
| Days in each month (`月の日数`) | Default is 31,28,31,30,31,30,31,31,30,31,30,31. Editing it makes the days per year the total of these |
| Display format (`表示の形`) | Default `Date:{year}年{month}{day}日`. The names you can use are in the table below. Leave it empty to show no date |

| Name | Content |
| --- | --- |
| `{year}` | The year |
| `{month}` | The month name. If there is none, `3月` (Month 3) |
| `{month_number}` | The month number |
| `{day}` | The day |
| `{day_of_year}` | Which day of the year it is |
| `{elapsed}` | Days since the start |

"All Worlds" takes effect from the next injection, and "Per World" takes effect the next time you open that world.

## Troubleshooting

| Symptom | Where to look |
|---|---|
| The date does not appear | The `WARN no Location line` line in `out\date_display.log`. If it is there, the shape of the panel changed in a game update. It also does not appear when the display format is empty |
| The month settings have no effect | The `WARN the months` line in the same log. A calendar that cannot be read is replaced with the default calendar |
| The text in the panel became small | The `fit:` lines in the same log. This is the behavior for a long Location, and it returns when you move to a place with a shorter name |

<!-- ja-source: 0=da39a3ee5e 1=a06e62d004 2=fb2af9ebbe 3=c952afecdb -->
