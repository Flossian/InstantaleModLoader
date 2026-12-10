# `130_currency_unit`: Change the currency name and the way money is displayed

The currency of the game without MODs is `Gold` (`ゴールド`).
It appears on screen in two forms: a long form (`1000ゴールドを支払った。`) and
a short form (`馬車(1000G)` / `簡易寝台(10G)` / `貴族権(1,000,000G)`).
This MOD replaces these two with any notation you like.
Whatever text you enter, such as yen, silver, dollars or credits, is used as it is.

The in-game LLM also speaks with the same notation.
The currency is also written in the instructions the game sends to the LLM
(hiring fees, treatment fees, inn fees and the price of citizenship).
Those pass through the same single point as the screen (`scripts.languages:tr`),
so the replaced notation reaches the LLM as it is.
NPCs state prices in that name, and your input is read as a world with that name too.

The life log, conversation memory and world setting accumulated before you changed the notation
still contain `ゴールド` (Gold).
These are corrected just before being sent (the `Rewrite what is sent to the LLM` setting (`LLM へ送る文章も直す`); default ON),
so even if you start from an old save, the currency the LLM sees is unified into one.

The wording that other bundled MODs produce changes together with it
(`309_` fines, `314_` carriage fares, `315_` inn fees).

## The `Gold:` at the top of the screen can be changed too

The status row at the top of the screen (`Atk` `Def` `Exp` `Gold:` `Age:` ...) is not in the translation table,
so even when you play in Japanese it appears in English as `Gold:1000`.
The `Gold` here is also the currency name, so if you change the name, it changes together.
If you set it to silver, it becomes `シルバー:1000`. No setting is needed.

If you want to decide the look itself, write a format in the `Top-of-screen amount` setting:

| What you write | On screen |
| --- | --- |
| `Gold:{amount}` | Default. Matches the name, e.g. `シルバー:1000` |
| `所持金:{money}{short}` | `所持金:1,000Slv` |
| `{money} {long}` | `1,000 シルバー` |
| `${money}` | `$1,000` |

There are four variables you can use.
`{amount}` is the number exactly as the game wrote it, and `{money}` is that with a separator every three digits.
`{long}` and `{short}` are the currency notations set above.
You can also use it to keep the name as it was and change only the display.

The amounts themselves do not change, and neither prices nor your money move.
The short form in a sentence can be placed only after the number (a notation such as `$1000` can be used
only in the top-of-screen row).
The other headings at the top of the screen (`Atk` / `Def` / `Exp` / `Age` / `Sta` / `Location`) and
`所持金` (`Money`) on the character creation screen are not touched.

Whether it worked can be seen from examples of replacements appearing in `out\currency_unit.log`
(20 by default).
If both the name and the format are left at the defaults, it does nothing.

> A trace remains in the save.
> Action log lines such as `1000Gを手に入れた。` are written after the notation is replaced,
> so what accumulates after the change is kept in the new notation.
> It mixes with older lines, but nothing grows because of it, and if you remove the MOD, later lines return to the original notation
> (lines already written stay as they are).

## There are two kinds of settings

The per-world settings incorporate a proposal by MoririnJP (PR #11).
Both are changed from the bundled screen (`tool.py`) that opens from `Settings…` (`設定…`) in the settings column.

| Kind | Scope | Location |
| --- | --- | --- |
| All Worlds settings | All worlds | `settings\mod_settings.json` (same as other MODs) |
| Per World settings | That world only | `state\currency_unit\<world name>.json` |

The per-world settings hold only the items that differ from the All Worlds settings.
If everything is the same, no file remains, and that world follows the All Worlds settings.
During play it identifies the world (`state.world_key`, the name in the save's `world_data`) and layers that world's settings on top,
and when you leave the world it returns to the All Worlds settings.
When you change the All Worlds settings, inject again. The per-world settings are reread the next time the world is seen.
They are not written to the save.

| Setting | Meaning |
|---|---|
| Long form | Default `ゴールド` (Gold). The form used in sentences |
| Short form | Default `G`. The form placed right after a number (the `G` in `馬車(1000G)`) |
| Top-of-screen amount | Default `Gold:{amount}`. The heading changes automatically to match the name. The variables you can use are `{amount}` `{money}` `{long}` `{short}` |
| Rewrite what is sent to the LLM | Default ON. Also corrects `ゴールド` left in old saves just before sending |

## When reading from other MODs

The notation is held by the shared module (`ui.currency_names` / `ui.rewrite_coins` / `ui.parse_coin`).
The side that builds sentences writes them in the original wording (`G` / `ゴールド`) and passes them through `ui.rewrite_coins`,
and the side that reads an amount from the screen uses `ui.parse_coin`.
That alone supports both the replaced notation and differences between worlds (`314_` carriage fares and `315_` inn fees do this).
There is no need to read `state\currency_unit\` directly.

To read from outside the game (another tool), use `UNIT_LONG` / `UNIT_SHORT` in `state\currency_unit\<world name>.json`.
They are present only when they differ from the All Worlds settings. If missing, use `130_currency_unit` in `settings\mod_settings.json`, and if that is missing too, the game's default (`ゴールド` / `G`).

<!-- ja-source: 0=da39a3ee5e 1=d23f8624d3 2=2041639519 3=6e370d28cc 4=f91115da4e -->
