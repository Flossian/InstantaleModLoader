# `111_llm_prompt_replace`: Rewrite the instructions sent to the LLM with replacement rules

Rewrites the text the game sends to the LLM with replacement rules.
The bundled rules take effect as they are.
They include rules that adjust the NPCs' behavior and the summary instructions,
and rules that fix the game's typos and broken line breaks.

The difference is clear with the former (they rewrite the instructions to the LLM themselves,
so they work regardless of the model used).
The latter is insurance, and the difference is small because smarter models read broken line breaks correctly on their own.
Rules that fix the way JSON is written were also included,
but they are turned off by default (VERIFICATION_LOG.md §2.24).
The shape of the output is already guaranteed by the LLM side, so they have no point.

You can edit the rules from the settings screen.
Select this MOD in the loader's MOD list and press `Settings…` (`設定…`) to open the replacement rules screen.

| Screen | What you can do |
| --- | --- |
| Tabs | Split rules by purpose. Turning a tab OFF stops every rule in it. Add, rename, delete and reorder from the right-click menu on the tab heading (the same items are in the list's `…` menu) |
| List | One rule per row. Click the `Enabled` and `Regex` columns to toggle ON/OFF. Duplicate and move up or down from the right-click menu or the keys (Insert / Delete / Ctrl+D / Ctrl+Up/Down) |
| Selected rule | Edit the text to replace, the replacement and the memo. The probability and the regular expression are here too. A line break in a field becomes the two characters `\n` in the file |
| All | View the rules of all tabs side by side. Filter by tab name, text to replace, replacement or memo, and double-click to jump to that row |
| Replacement test | Opens when you press `▸ Replacement Test` below. It applies the current rules to the text you paste, so you can check them. The decision is the same as when the game sends (it calls the same code) |
| Settings… | The rules file location (table below) and the ON/OFF of logging |

When you save, the rules take effect from the next response (no need to restart the game).

The rules are stored in `state\llm_prompt_replace\llm_replacements.txt`.
The loader reads the first one that exists, in this order:

| Order | Location | Handling |
| --- | --- | --- |
| 1 | The file or folder written in the `Rules file location` setting | If specified, this takes top priority |
| 2 | `state\llm_prompt_replace\llm_replacements.txt` | Your own rules. Saves go here |
| 3 | `runtime\mods\111_llm_prompt_replace\llm_replacements.txt` | The old location. Read only |
| 4 | `runtime\mods\111_llm_prompt_replace\llm_replacements.default.txt` | The bundled default. Read only |

It goes in `state\` because the MOD folder is overwritten at every update.
Rules in the old location are read too, so rules written in a previous version do not stop working the moment you update
(saving from the screen moves them to `state\`. The original file is not deleted, but it is no longer read from then on).

You can also edit by hand.
Create `state\llm_prompt_replace\llm_replacements.txt` and write in it
(copying the bundled `llm_replacements.default.txt` is the quickest way).
The syntax is `text to replace=>replacement=>probability`, one rule per line.
The rules file of `InstantaleLlmProxy` has the same format,
so if you put it in the location above, or point the `Rules file location` setting at that file, it works as is
(tabs, memos and disabling edited in that management GUI are also read and written by this screen).

With the English display, the game sends English instructions, so English rules are read from a separate file.
Its name is the Japanese file's name with `.en` inserted before the extension (`llm_replacements.default.en.txt` for the bundled one, `state\llm_prompt_replace\llm_replacements.en.txt` for your own).
The order of locations is the same as in the table above. If you wrote a file in the `Rules file location` setting, the loader reads that file name with `.en` inserted (`alias.en.txt` for `alias.txt`, or `llm_replacements.en.txt` inside the folder).
Displays in other languages (such as Traditional Chinese) also read the English rules.
The settings screen edits the rules read for the current display.

It works both when the LLM runs locally (llama.cpp) and when you connect to an external service with an API key.
You can confirm it is working by `[REPLACE]` appearing in `out\prompt_bloat.log`.
For the same text, `[REPLACE]` is written only as the first line in one launch (if the log generation is rotated by an injection, it is written once more in the new log).
From the second time on, the loader counts per rule and summarizes it in a `[TALLY]` line as "total in this launch (+ since the previous `[TALLY]`)".
A `[TALLY]` appears when 50 inferences have accumulated in count-only mode, on an inference more than 10 minutes after the first count, and when injecting again or reapplying after a delay.
When the game closes, the remaining counts are written in a `[TALLY]` marked `（閉じるとき）` (on close).
The counts from a crash or a forced stop remain in `out\prompt_replace_tally.json`, and are written at the start of the next launch in a `[TALLY]` marked `前の起動（pid …）で書けずに残った` (left unwritten in the previous launch, pid ...).
`[RULES] 読込` (loaded) is not repeated if the same rules file was merely read again.

> Inject again after switching providers.
> The entry point for sending is created when a provider is selected,
> so for what follows the switch, replacement does not take effect until you inject again.

| Setting | Meaning |
| --- | --- |
| Rules file location | Empty by default (`state\llm_prompt_replace\llm_replacements.txt`). If you write an alias or a folder, it is read first and saves go there too (a relative path starts from `state\llm_prompt_replace\`) |
| Log replacements | Default ON. `[REPLACE]` / `[SKIP]` / `[TALLY]` in `out\prompt_bloat.log` |
| Log rule loading | Default ON. `[RULES]` in `out\prompt_bloat.log` (even if this setting is OFF, a rule with a malformed format is still recorded) |

<!-- ja-source: 0=da39a3ee5e 1=17a4713a64 -->
