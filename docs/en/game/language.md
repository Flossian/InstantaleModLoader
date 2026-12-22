# 2.29 Text and language

## Key points

- Text on the screen goes through `scripts.languages:tr` and is converted to text in the current language. Only the ability panel at the top of the screen does not go through `tr`
- Part of the prompts also goes through `tr`. Rewriting the return value changes both the screen and the prompts
- What is passed to `tr` is a finished sentence with the numeric values already embedded
- Some English translations are missing, and some text is displayed in Japanese (§2.29.1)
- The size of text on the screen is determined by the window size at launch

## `tr` and the translation tables

```text
scripts.languages:tr(text)          a Japanese sentence → the sentence in the current language
scripts.languages:translate_dict    exact-match table ({Japanese: {'ja':…, 'en':…, 'zh-Hant':…, 'ru':…}}). 602 rows
scripts.languages:pattern_dict      regular-expression table ([(compiled, {'ja':…, 'en':…, …})]). 126 rows
scripts.languages:language          the current language (`'ja'` / `'en'` and so on)
```

- Numeric values are embedded before the text is passed to `tr`. A `pattern_dict` row has the form `(\d+)ゴールドを稼いだ。` → `\1ゴールドを稼いだ。` (earned that much gold)
- The tables are mostly short on-screen sentences. Only 7 prompt texts exceed 100 characters
- Most prompts in English display are in separate modules written in English ([§2.12.3](llm.md#2123-prompt-modules-are-separate-per-language)). A MOD that matches Japanese prompt text also needs patterns for English
- `tr` is imported into 25 modules by `from scripts.languages import tr`, and each module holds a reference to the function. `alias_scan` of `ctx.wrap` (on by default) replaces these references with the wrapper too (TECH.md [§4.1](../tech/architecture.md#41-calls-that-hooks-apply-to-and-calls-they-do-not))

## Currency notation

| Form | Examples |
| --- | --- |
| Long form | `1000ゴールドを支払った。快適な旅だ...` (paid 1000 gold) / `(数)ゴールドの報酬を受け取った。` (received a reward) |
| Short form | `馬車(1000G)` (carriage) / `個室(100G)` (private room) / `市民権(10,000G)` (citizenship) / `雇う((数)G)` (hire) / `<行動>(数)Gを手に入れた。` (got money) |
| Text in English display | `You paid 1000 gold.` |
| The ability panel at the top of the screen | `Gold:` |

- A MOD that replaces the currency name has to replace three spellings: `ゴールド` in Japanese text, ` gold` in English, and `Gold` in the ability panel (for an example implementation, see `130_`)
- Prompts contain both the long and the short form. Some have digit grouping and some do not (`市民権を10000G`)
- Prices of freely generated facilities are passed to `tr` as a template, before the numeric values are embedded (`傷薬を煎じてもらう({price.salve}G)`. [§2.21](facility.md))
- An item's `買価` / `売価` (buy price / sell price) is a number only, with no unit ([§2.13.2](items.md#2132-item-pricing))

The amount of money is in `player.gold` and is not affected by the notation (TECH.md [§5.1](../tech/ui.md#51-shared-module-for-screens-and-conversations-ui)).

## The ability panel at the top of the screen

```text
scripts.hud.new_hud:InstanTaleHUD.status_texts            <StringProperty>
scripts.hud.new_hud:InstanTaleHUD.update_status_texts(self, instance, value)

Atk:<n>(+<n>)\nDef:<n>(+<n>)\nExp:<n>/<n>\nGold:<n>\nAge:<n>\nSta:…\nLocation:…
```

- The headings are English constants and are not in the translation tables. `Gold:` is displayed in every language
- To rewrite it, replace the argument `value` in a hook on `update_status_texts`. The game draws `value` and does not reread `self.status_texts` (VERIFICATION_LOG.md [§2.64](../../verification/2.64.md))
- A game update could change this behavior, so also keep a fallback that rewrites the label after it is drawn
- The Japanese `所持金` (money) is a heading on the character creation screen (the attribute is `gol`). That one goes through `tr`

### Layout of `status_label`

Values for a 1920×1080 window.

| Item | Value |
| --- | --- |
| Label area | pos (49.9, 61.1), size 361×299.4. `text_size` is the same |
| Alignment | `halign='left'`, `valign='top'` |
| Font | `font_name='MisakiGothic'`, `font_size=20`, `line_height=1.2` |
| Top of the icon | y=87.8. At line spacing 1.2, the bottom of the 8th line is exactly at this position |

| `line_height` | 1.2 | 1.1 | 1.0 | 0.9 | 0.8 |
| --- | --- | --- | --- | --- | --- |
| Height of one line (px) | 34 | 31 | 29 | 26 | 23 |

- A long Location wraps at the width of the label. Changing the line spacing does not change where it wraps
- Lines beyond the height of the label are not drawn and are not included in `_cached_lines` either
- To count lines, create a separate `CoreLabel` whose `text_size` height is None, and call `render(real=False)`

## Window size

The size at launch is determined by `ui_setting.window_size` in `%LOCALAPPDATA%\Darmabeko\Instantale\config.json`.
The default in the bundled `config.json` is 1152×864 (4:3).

The actual window can be larger than the setting.
These are values measured on a 2560×1440 screen.
How the multiplier is determined is unconfirmed (`scripts.functions:apply_window_size`).

| Setting | Actual | Multiplier |
| --- | --- | --- |
| 400×300 | 800×600 | 2 |
| 1024×768 | 1536×1152 | 1.5 |
| 1152×864 | 1728×1296 | 1.5 |
| 1280×720 | 1920×1080 | 1.5 |
| 1600×900 | 2400×1350 | 1.5 |
| 1600×1200 / 1920×1080 / 2560×1440 | Same | 1 |

The UI is built for the window size at launch.
Resizing the window afterwards does not change the size of text and icons.
To check the display at a given size, restart the game at that size.

| Window height | 600 | 720 | 864 | 1080 | 1200 | 1440 |
| --- | --- | --- | --- | --- | --- | --- |
| Font size of `status_label` | 11 | 13 | 16 | 20 | 22 | 27 |

The width of `status_label` is 0.188 times the window width at both 16:9 and 4:3.
At 4:3 the label is narrow relative to the font size, and lines wrap more often.

## 2.29.1 Missing English translations

Every row of the tables has translations in 4 languages (`ja` / `en` / `zh-Hant` / `ru`).
Even so, some text is displayed in Japanese in English display.

| Cause | Details |
| --- | --- |
| The table has no row | The colosseum reception, the gambling screens, inn room names, record headings and so on. Russian supplements them with `EXTRA_TRANSLATIONS` (77 rows) and `EXTRA_PATTERNS` (32 rows) in `scripts.russian_text`, but English has no such supplement |
| An earlier row matches first | `tr` searches `pattern_dict` from the top and uses only the first row that matches part of the text |
| Broken by a partial replacement | Only the matching part is replaced (the same as `re.sub`), so part of unrelated text changes |

Text for which an earlier row matches first, and text broken by a partial replacement:

| Text | Row that matches first | Result in English display |
| --- | --- | --- |
| `14日前-7日前` | `(.+)日前` | `14日前-7 days ago` |
| `行動: プレイヤーは雇用費を支払い、〈名前〉はパーティに加入した。` | `行動: (.+)はパーティに加入した。` | `Action: プレイヤーは雇用費を支払い、〈名前〉 joined the party.` |
| `〈名前〉はいまや仲間と呼べる。` | A row with the same regular expression, whose English ends with `。` | `… can now truly be called a companion。` |
| `<行動: 〈品〉を購入した。>` | `(.+)を購入した。` | `Purchased <行動: 〈品〉.>` |
| `プレイヤーは〈場所〉から〈場所〉に移動した。` | `(.+)は(.+)から(.+)に移動した。` | `プレイヤー moved from … to ….` |
| `必ず日本語で、以下のjsonスキーマに準拠した構造で出力すること` (a prompt) | `(.+)日` | `必ず days本語で、以下のjsonスキーマに準拠した構造で出力すること` |

`151_` fixes these (VERIFICATION.md [§3.151](../../verification/3.151.md)).

<!-- ja-source: 0=da39a3ee5e 1:2.29=45c0712f89 2=4e451d2a5f 3=c97e40032b 4=eb208a8e3b 5=4db4f3b7c5 6=18f0fce1f5 7=eb8ce1cba3 8:2.29.1=66e6ea9e43 -->
