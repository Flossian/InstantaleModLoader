# 5.18 Rewriting the game's prompts (`prompts`)

An integration API that specifies the position to rewrite in a prompt the game built with a Japanese anchor (a string searched for to locate the position; the `marker` argument of the functions).
The game keeps the functions that build prompts in a separate module per language, and even headings differ, as in `【クエスト情報】` / `[Quest Information]` (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)).
This integration API converts a Japanese anchor into text in the prompt's language before searching.

## Usage

```python
from instantale_modloader import i18n, prompts

t = i18n.translator(__file__)
conv = prompts.window(OWNER, ctx, "conversation_facilitator", write=write)

@conv.edit
def add_trade_rule(p):                              # called once before sending. p is a Prompt
    p.line("- 売買の提案の場合:").after(t("  - 値段を必ず添える。", _lang=p.lang))
    p.section("【クエスト情報】").append(t("- 期限: {days}日", days=days, _lang=p.lang))
    p.rule(t("取引の提案には値段を添える。", _lang=p.lang))   # added at the end of the first system message
    if p.has("【土地情報】"):
        ...

@conv.answer
def read(req):                                      # called after the response is returned (req.result)
    ...
```

### `prompts.window(owner, ctx, managers=None, *, write=None, targets=None, late=False)`

It is implemented with `llm.on_request` ([§3.3.42](llm.md#3342-rewriting-requests-llmon_request)) and also applies to the send functions of the per-language modules.

| Argument | Contents |
|---|---|
| `managers` | The requests covered. One request name, a collection of names, `fn(name) -> bool`, or None (all) |
| `targets` | To limit the send functions covered, pass the return value of `llm.send_targets(...)` |
| `late` | If `True`, called after the other rewrites ("Order of rewrites" below) |

Calling it again with the same `owner`, `managers` and `late` replaces the earlier registration.
Register the processing with the two decorators of the return value (`Window`).

| Decorator | When it is called |
|---|---|
| `Window.edit(func)` | Calls `func(p)` before sending. To change the return type, assign it to `p.req.structure` |
| `Window.answer(func)` | Calls `func(req)` after the response is returned (`after` of `on_request`) |

### Attributes of `p` (`Prompt`)

| Attribute | Contents |
|---|---|
| `manager` | The request's name |
| `lang` | The language of this prompt's body (`llm.Request.lang`) |
| `context` | The return value of `i18n.context()` |
| `req` | The original `llm.Request` |
| `messages` | A copy of the current messages |
| `site` | The name of the destination recorded in logs. The provider's name, with `_ns` at the end for a send that specifies no return type |

### Specifying a position with an anchor

| Function | What it does |
|---|---|
| `p.line(marker, *, role=None)` | Returns a `Spot` for the line containing the anchor |
| `p.section(heading, *, role=None)` | Returns a `Spot` for the part from the line after the heading to just before the next heading (a line starting with `【`, or with `[` and a capital letter) |
| `p.replace(marker, text)` | Replaces only the part that matched the anchor. To replace the whole line, use `p.line(…).replace` |
| `p.find(marker)` / `p.has(marker)` | Returns the anchor's string in that language as found in the body (None if absent) / returns whether it is found. If it is not found, it is not added to the counts of `misses()` |

The operations of `Spot` are as follows.
If the anchor is not found, none of them do anything.

| Operation | For a line | For a section |
|---|---|---|
| `after(text)` | Adds it on the next line | Adds it after the last line of the section |
| `before(text)` | Adds it on the previous line | Adds it before the section's contents |
| `replace(text)` | Replaces the whole line | Replaces the section's contents |
| `append(text)` | Concatenates it to the end of the line | Same as `after` |
| `text` / `found` | The current text / whether it was found | Same |

### Adding at the end of a message

| Function | Where it adds |
|---|---|
| `p.rule(text, *, role="system", unless=None, sep="\n", strip=True)` | The end of the first system message, or of the first user message if there is no system message |
| `p.append(text, *, role="user", last=True, unless=None, sep="\n", strip=True)` | The end of the last user message |

- If the same text is contained in any message, it is not added. If a string is passed as `unless`, the presence of that string is checked instead
- `strip` specifies the characters to remove from the end of the body before adding. `True` removes spaces and newlines, a string removes the characters in it, and `False` removes nothing

### Rewrites that an anchor cannot specify

| Function | What it does |
|---|---|
| `p.content(i)` / `p.set(i, text)` | Returns the body of the `i`-th message (counted from 0) / replaces the whole body |
| `p.insert(i, role, text)` | Inserts a message before the `i`-th. Passing `len(p.messages)` adds it at the end |
| `p.sub(regex, replacement, *, role=None, count=0)` | Applies `re.subn` to every body and returns the number of replacements. It does not convert anchors, so choose the regex with `t.pick(table, _lang=p.lang)` |
| `p.each(fn, *, role=None)` | Calls `fn(body)` for each body, and replaces the body if the return value is a string. Returns the number replaced |
| `p.batch(fn, *, role=None)` | Passes the list of non-empty bodies to `fn(list)`, and if a list of the same length is returned, replaces only the bodies whose value changed. Returns the number replaced |

If `role` is passed, only messages with that role are covered.

### Converting anchors without registering

| Function | What it does |
|---|---|
| `forms(marker, lang, manager=None, *, exact=False)` | Returns the list of strings to search for in that language's prompt. For MODs that search for or count anchors themselves |
| `candidates(marker, lang, manager=None, *, exact=False)` | Returns the candidates before `forms` narrows them (including the Japanese anchor itself). `exact=True` excludes translations of lines that merely contain the anchor and are not identical to it |
| `function_of(request name)` | Returns the name of the function that builds the prompt. Those that differ from the request name, such as `field_event_evaluator` → `quest_referee_event_evaluate_new`, are defined in `MANAGER_FUNCTIONS` |
| `misses()` | Returns the counts of anchors that were not found, `{(owner, request, language, anchor): count}` |

## Constraints

- Translate text to add with `t(original, _lang=p.lang)`. Prompts under `ru` display are English, so translating into the display language mixes in Russian
- Choose anchors per line. Translation changes the word order inside a line, so rewriting in the middle of a line works only in a language that has a string corresponding to the anchor itself (`p.replace`)
- If an anchor is not found, only that operation does nothing. `prompts: … could not find … that edit was skipped` is recorded in `modloader.log` once per combination of owner, request, language and anchor
- The game's lists and dicts are not rewritten (a copy is changed, and the messages to send are replaced with that copy)

## Order in which an anchor is converted

| Order | Source | Contents |
|---|---|---|
| 1 | The anchor itself | Matches Japanese prompts, and anchors that do not depend on language, such as `- vfx:` |
| 2 | The manually corrected table | `runtime/instantale_modloader/data/prompt_map_fixes.json`. `{language: {request name or "*": {anchor: text or [texts]}}}` |
| 3 | The prompt map | `runtime/instantale_modloader/data/prompt_map.json`. Lines identical to the anchor come first, then lines that merely contain it. Within each, lines of the same function take priority |
| 4 | The game's translation table | `i18n.game_forms(anchor)`. Text the game translates with `tr` before putting it in the prompt (such as the rules for conversation choices) |

## Order of rewrites

The following are applied to one send in this order.

| Order | Stage | Order within the stage |
|---|---|---|
| 1 | `prompts.window` and `llm.on_request` (not `late`) | Newest registration first |
| 2 | `prompts.window` and `on_request` with `late=True` | Newest registration first |
| 3 | Direct hooks of the send function by MODs (`ctx.wrap`) | From the outer wrapper to the inner |
| 4 | `llm.wrap_outgoing` | Newest registration first |

- A MOD that rewrites the text after all other MODs have finished adding to it (such as replacing words) uses `late=True`
- Only the MOD applied first (`130_`) should keep using `wrap_outgoing`. If a MOD applied later uses it, its order relative to `late` MODs is reversed. The application order is set in `load_order.json` and is not the numeric order

## The prompt map (`tools/prompt_map.py`)

The prompt map is a table of corresponding lines between the Japanese and per-language prompts, generated from the game's exe.
When the game's version goes up, regenerate it after recon.

```powershell
python tools/prompt_map.py              # generate from the exe at game_path in settings\gui.json and save it
python tools/prompt_map.py --exe <exe>  # specify the exe
python tools/prompt_map.py --check      # check whether the saved map was generated from the current exe (exit code 1 if not)
```

- It aligns the strings contained in the exe (GAME.md [§1](../GAME.md#1-investigation-and-versions)) per function and saves only the pairs of lines that contain Japanese. Function names are taken from `out/recon/targets.txt`
- The automatic alignment is correct about 80% of the time (VERIFICATION.md [§3.152](../../verification/3.152.md)). For incorrect lines, write the correct correspondence in the manually corrected table. The tool does not rewrite that table
- Whether the Traditional Chinese alignment is correct is not confirmed

<!-- ja-source: 0=da39a3ee5e 1:5.18=213b519206 2=5600dba5fa 3=294b4de160 4=3e883a0054 5=cd58f68d3b 6=b6e5a45287 7=a40774efa9 8=4645ef8d01 9=5d4351b18b 10=50c804615b 11=300367442a 12=61e8bef65b -->
