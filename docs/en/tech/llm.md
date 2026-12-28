# LLM

To add instructions and response fields to the request that summarizes a conversation, use [§3.3.16](talk.md#3316-adding-judgments-to-the-conversation-summary-request-talk_summary). To find a specific place in the game's prompts and rewrite it, use [§5.18](prompts.md).

| What you want to do | What to use | Section |
|---|---|---|
| Select requests by name and add text or return-type fields | `llm.on_request` | §3.3.42 |
| Rewrite all outgoing text, regardless of the request name | `llm.wrap_outgoing` | §5.3 |
| Hook a function that builds a prompt | `llm.wrap_prompt` | §5.3 |
| Call the LLM from a MOD | `llm.ask` | §5.3 |
| Get JSON, booleans and integers from a response | `llm.parse_json` / `llm.truthy` / `llm.whole` | §5.3 |
| Rewrite or suppress one line the game adds to the story text | `text_filters.on` | §3.3.31 |

## 3.3.42 Rewriting requests (`llm.on_request`)

Select requests by name (`manager_name`) and rewrite their messages and return type.
The loader hooks the send functions in one place, so a MOD registers a handler instead of hooking them itself.

```python
def add_rule(req):                                   # called before sending. req is an llm.Request
    return llm.edit_turn(req.message, lambda text: text.rstrip() + "\n\n" + RULE)

llm.on_request(OWNER, ctx, add_rule, managers=("referee_attack",),
               targets=llm.send_targets("llm_manager_battle"), after=fn2, write=write)
llm.off_request(OWNER)
```

### Arguments of `on_request`

Pass at least one of `fn` and `after`.

| Argument | Contents |
|---|---|
| `fn(req)` | Called before sending. If it returns a new list of messages or assigns one to `req.message`, that list is sent. Assign to `req.structure` to change the return type. Returning None without assigning anything changes nothing |
| `managers` | The request names to apply to. None (all), one name, a collection of names, or `fn(manager_name) -> bool` |
| `targets` | The send functions to apply to. Select them with `send_targets(...)`. None means all. The name of a Japanese send function also applies to the same function in the per-language modules. A name in `LANGUAGE_SEND_TARGETS` applies to that language only |
| `after(req)` | Called after the response is received (not on an exception). `req.result` is the response. It can read the response object or modify its contents, but cannot replace the return value with another object |
| `write` | The MOD's log function. Exceptions raised in `fn` / `after` are logged as a WARN |
| `late` | If `True`, `fn` is called after all the `fn` of registrations that are not `late` ([§5.18](prompts.md)) |
| `first` | If `True`, `after` is called before the `after` of other registrations. Use it to replace a value in the response so that later MODs append to the new value (1.25.0) |

### `req` (`llm.Request`)

| Attribute | Contents |
|---|---|
| `manager_name` | The request name. None if it is not a string |
| `message` | The messages to send, with the rewrites of the MODs called earlier applied |
| `structure` | The return type. None for a `ns` request, where assigning it emits a WARN and discards that `fn`'s changes |
| `ns` | `True` if sent with `send_request_with_no_structure` |
| `target` | The name of the hooked send function |
| `part` | The name of the Japanese send function (`target` converted to its name in the Japanese module) |
| `provider` | The provider's name |
| `result` | The response (read it in `after`) |
| `memo` | A dict for passing values from `fn` to `after`. Use the owner's name as the key |
| `app` | The running app |
| `lang` | The language code of the prompt's body. Use it to select the language of the text to add and the anchors to search for |
| `send_lang` | The language code of the send function. Use it to decide whether to add the output language instruction. The same as `lang` except when `borrowed` |
| `borrowed` | `True` if a Japanese function sent it through a per-language send function lent with `lend_senders`. `lang` is then `ja` |

### Choosing send functions (`llm.send_targets`)

`llm.send_targets(*modules, ns=None)` returns a tuple of the names of the send functions that match the conditions.
A MOD can specify them without writing the name strings itself.

| Argument | Contents |
|---|---|
| `modules` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`. All if omitted. An undefined name raises `ValueError` |
| `ns` | None means both, `True` only `send_request_with_no_structure`, `False` only `send_request` |

### Rewriting one of the messages (`llm.edit_turn`)

`llm.edit_turn(message, edit, *, role="system", last=False, unless=None)` returns a copy of the messages with the body of one message rewritten.
It returns None if nothing was rewritten.

```python
llm.edit_turn(message, rule)                                                     # append to the end of the first system message
llm.edit_turn(message, lambda text: text + NOTE, role="user", last=True, unless=MARK)   # append once to the last user message
```

| Argument | Contents |
|---|---|
| `edit(content)` | Receives the body and returns a new body or None. If it returns None, that message is left unchanged and `edit` is called for the next one. Any other type raises `TypeError` |
| `role` | The role of the target. None does not filter by role |
| `last` | If `True`, searches from the end |
| `unless` | If any message contains this string, nothing is rewritten and None is returned. Used to avoid adding the same text twice |

- Only the first message for which `edit` returned a new body is rewritten
- The lists and dicts held by the game are not modified. The game sometimes reuses the same list, so modifying it directly would add the text again with every send

### Adding fields to the return type (`llm.extend_structure`)

`llm.extend_structure(structure, fields, *, replace=False, name=None, missing=None)` returns a subclass with the fields added.
It returns None if they cannot be added (a failure to create the type is recorded in the loader's log).

```python
child = llm.extend_structure(structure, {"expression": (str, Field(..., description="..."))})
```

| Argument | Contents |
|---|---|
| `fields` | `{"field name": type}` (a required field) or `{"field name": (type, default or Field)}` |
| `replace` | If `False` (default), returns None when the original type already has a field of that name. If `True`, overwrites it. Specify the original description and default in `Field` to keep them |
| `name` | The name of the subclass. The same as the original type if omitted |
| `missing` | `{"field name": value}`. The value assigned when the response lacks the field or has null for it (1.25.0). Without it, one missing added field makes the whole response fail validation. The schema sent does not change, and the field stays required |

- It is a subclass of the original type, so the game ignores the added fields and can handle it like the original type
- Added fields are reflected in both the schema text and the grammar
- The same combination of type and `fields` returns the type already created. The latest 64 are cached (`llm.EXTENDED_LIMIT`)
- `talk_summary.restore(raw, structure, added)` removes the added fields from a response and converts it back to the original type ([§3.3.16](talk.md#3316-adding-judgments-to-the-conversation-summary-request-talk_summary))

### Constraints

- A MOD that adds or searches for Japanese text prepares text in the language given by `req.lang`. Under English display, English prompts are sent with the English send functions (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language))
- messages must be a list and the return type must be a type (`type`). Any other value emits a WARN and discards that `fn`'s changes
- It applies in local execution too. To apply only to the cloud, check `llm.is_local_runtime()` inside `fn`
- One registration per owner. Registering again with the same owner replaces it
- The following cannot be implemented with `on_request`, so hook the send function yourself: resending the original request after a failure, replacing the response object, and resending under a different name or type (see `153_` for an example)

### Design reasons

| Implementation | Reason |
|---|---|
| `fn` is called newest registration first, `after` oldest first. `late` `fn` are called last, newest registration first. `first` `after` are called first | The same order as when MODs stack their own hooks ([§3.3.21](loads.md#3321-adding-processing-before-and-after-the-games-events-loads--durationson_days--arrivalson--quest_ends--saving)) |
| Installed as the outermost wrapper after all MODs are applied | When the game recreates the send functions, hooks are re-applied in registration order, so it stays outermost |
| Applied only once per request | Send functions can be called in a nested way, through the language wrapper and aliases |
| Exceptions in `fn` / `after` are logged and processing continues, and the changes made by the `fn` that raised are discarded | An exception in one MOD must not make the whole request fail |
| While sending, `llm.current_request()` returns the `req` | `wrap_outgoing` rewrites that run inside can read the request name and language |

The test is `test_window_c9.py`.

## 5.3 The shared LLM module (`llm`)

### Rewriting all outgoing text (`wrap_outgoing`)

One function rewrites the text being sent, regardless of the route.
It receives only the text, so if you need the request name or return type, use `on_request` (§3.3.42).

```python
from instantale_modloader.llm import wrap_outgoing

def rewrite(texts, site):
    """texts is the list of bodies sent in one inference. Return None to change nothing."""
    return [t.replace("前", "後") for t in texts]

hooks = wrap_outgoing(ctx, rewrite, label="my mod")
hooks.armed()          # The names of the targets that exist now (right after startup the aliases of the cloud send functions do not exist yet)
```

`rewrite` returns a list of the same length as `texts`.
If the length differs, a WARN is logged and the return value is ignored. If it raises, the original text is sent as is.
Limit the routes with `local` / `cloud` (both default to `True`). `on_arm(target)` is called when a target created later is hooked.

| Route | Hooked target | `site` |
|---|---|---|
| Local | `LlamaCppClient.chat` | `chat` |
| Local | `LlamaCppClient._apply_chat_template` | `template` |
| Local | `LlamaCppClient._post_with_model_loading_retry` | `payload` |
| Cloud | `send_request` / `send_request_with_no_structure` of the four LLM modules (`llm.MANAGER_SEND_TARGETS` and `llm.LANGUAGE_SEND_TARGETS`) | The provider's name. `send_request_with_no_structure` has `_ns` at the end |

Constraints:

- Make the rewrite idempotent, so that applying it twice does not change the result. On a route where another thread sends after `chat` has returned, it can be applied twice. Leave a string in the text that shows it was applied, or record your own output, and do not rewrite the second time
- The order relative to other MODs' rewrites is not guaranteed. On the cloud, the one hooked first is the inner one. Do not break the strings other MODs search for
- Use `llm.request_language()` to select the language of the text to add and the strings to search for
- On the cloud, only the `message` the caller passed is received. Text added inside the send function (such as Gemini's schema text) cannot be rewritten (GAME.md [§1.8](../game/versions.md#18-hooks-that-are-not-applied-with-a-cloud-llm))

### Getting the request being sent and its language

| Function | Return value |
|---|---|
| `current_request()` | The request (`Request`) this thread is sending. None outside a send function |
| `request_language()` | The language of the prompt being sent. The same as `prompt_language()` outside a send function |
| `prompt_language()` | The language of the prompt modules the game is using. `ja` / `en` / `zh-Hant`. `en` under `ru` display |
| `output_language()` | The language the LLM is made to write in. The same as the display language (`ru` under `ru` display) |

### Per-language prompt modules

Under English display, the game uses the prompt-building functions and send functions of the modules of the same name in `scripts.llm.english`.
The send functions of the Japanese modules then stay None (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)).
`on_request` and `wrap_outgoing` apply to the send functions of both, so a MOD does not need to specify targets per language.

| Name | Contents |
|---|---|
| `PROMPT_PACKAGES` | A dict from language code to package (`en` to `scripts.llm.english`, `zh-Hant` to `scripts.llm.traditional_chinese`) |
| `BASE_PROMPT_PACKAGE` / `BASE_PROMPT_LANGUAGE` | The Japanese package (`scripts.llm`) and language code (`ja`) |
| `LANGUAGE_PARTS` | The names of the four modules that exist per language. `llm_manager_free_facility` is not included |
| `MANAGER_SEND_TARGETS` / `LANGUAGE_SEND_TARGETS` | The list of Japanese send functions, and the list of per-language ones |
| `all_send_targets()` | The two above concatenated, Japanese first |
| `prompt_module(part="llm_manager", lang=None)` | The module `part` for language `lang`. None if not loaded. An undefined module name raises `ValueError` |
| `manager()` | The Japanese `llm_manager` module |
| `target_language(target)` | The target's language code. None if the target is not in a module that exists per language |
| `language_target(target, lang)` | The target's name in the module for language `lang`. Does not check that the function exists |
| `base_target(target)` | The target's name in the Japanese module |
| `language_targets(target, *, languages=None)` | A tuple of the per-language targets that correspond to a Japanese target. Includes only those whose module is loaded and has the function. Empty before the LLM modules are loaded |

### Hooking functions that build prompts (`prompt_targets` / `wrap_prompt`)

`ctx.wrap("scripts.llm.llm_manager:narrator")` hooks only the Japanese function, so the hook is not called under English display.
To apply it under English display too, use `wrap_prompt`.

```python
from instantale_modloader import llm

# Write this instead of ctx.wrap(TARGET, safe=True)(narrator)
@llm.wrap_prompt(ctx, "scripts.llm.llm_manager:narrator", safe=True)
def narrator(orig, *args, **kwargs):
    ...

# To hook the targets individually
for name in llm.prompt_targets("scripts.llm.llm_manager:narrator"):
    ctx.wrap(name, required=False)(narrator)
```

| Name | Contents |
|---|---|
| `wrap_prompt(ctx, target, **kw)` | A decorator that hooks `target` with `ctx.wrap(target, **kw)` and also hooks the same function in the per-language modules with `required=False` |
| `prompt_targets(target)` | A tuple of the Japanese target and the targets in the loaded per-language modules. Japanese first. `(target,)` if the target is not in a module that exists per language |

- The hook then applies to English prompts too. For a hook that matches or adds Japanese text, branch the processing on `prompt_language()` before replacing it with `wrap_prompt`
- Functions missing from the English modules (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)) are not included. One line `llm: <name> is not in the <language> prompts; ...` is written to `modloader.log`
- To monitor send functions use `all_send_targets()`, and to call a prompt function directly use `prompt_module()`

### Running a Japanese function under English display (`lend_senders`)

Some functions that the game calls are not defined in the English modules (GAME.md [§2.12.3](../game/llm.md#2123-prompt-modules-are-separate-per-language)).
When the Japanese function of the same name is used instead, this sets (lends) the per-language send functions on the Japanese module for the duration of the `with` block.

```python
from instantale_modloader import llm

with llm.lend_senders("llm_manager", "en"):
    result = llm.manager().colosseum_enemy_generator(*args)
```

| Name | Contents |
|---|---|
| `lend_senders(part="llm_manager", lang=None)` | A context manager. `lang` defaults to `prompt_language()`. The value received by `as` is the Japanese module (None if missing). An undefined module name raises `ValueError` |
| `lending()` | `True` while any thread is lending |
| `lending_here()` | `True` if this thread is inside a `lend_senders` block |

- Requests are passed with `req.borrowed` set to `True` and `req.lang` set to `ja`. The MOD adds the output language instruction (see `151_` for an example)
- A game function can send its request under a name that differs from the function name (`colosseum_battle_summarizer` uses `guard_battle_summarizer`). Identify requests by the calling thread, not by the request name
- Under Japanese display, or when the module or the per-language send functions are missing, nothing is lent

### Output language instruction

Write a prompt that the MOD builds itself in Japanese, and add one line with the output language instruction only when the display is not Japanese.

```python
message = llm.add_language_rule([{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
limit = t.pick({"ja": 120, "en": 300}, _lang=llm.prompt_language())   # The MOD holds a character limit per language. A language without one uses the English value
mark = llm.for_language({"ja": "【土地情報】", "en": "【Region information】"})   # None for a language without one
```

| Name | Contents |
|---|---|
| `add_language_rule(message, lang=None, *, source=None)` | A copy with the instruction added at the end of the first system message (or the first user message if there is none). Returns `message` as is when there is nothing to add or it is already there |
| `language_rule(lang=None, *, source=None)` | The one-line instruction. An empty string if the language is the same as the prompt's source language |
| `language_name(lang=None, *, source=None)` | The language name to embed in the prompt (`日本語` / `英語` / `繁体字中国語` / `ロシア語`). A language not in the table gets `英語` (English) |
| `for_language(table, lang=None, *, fallback=None)` | Gets the value for language `lang` from `table`. None if missing. If a language code is passed as `fallback`, returns that language's value instead |

When `lang` is omitted, `for_language` uses `prompt_language()` and the other three use `output_language()`.
`source` is the language the prompt is written in, Japanese if omitted.
A MOD written in English (`"source_lang": "en"` in `mod.json`. [§5.17](i18n.md)) passes it as follows.
Under Japanese display, an English instruction asking for output in Japanese is added, and under English display nothing is added.

```python
message = llm.add_language_rule(message, source=i18n.source_lang(__file__))
```

The instruction says to copy names and ids that appear in the input without translating them, and to write new text (including descriptions and dialogue) and new names in `{language}`.
You do not need to repeat the same rule in the MOD's prompt.
To change the wording, edit these constants in `llm.py`.

| Source language | Language names | Language not in the table | Wording of the instruction |
|---|---|---|---|
| Japanese | `LANGUAGE_NAMES` | `LANGUAGE_NAME_FALLBACK` | `LANGUAGE_RULE` |
| Other than Japanese | `LANGUAGE_NAMES_EN` | `LANGUAGE_NAME_FALLBACK_EN` | `LANGUAGE_RULE_EN` |

Defining and getting per-language values:

| Value | How to get it | Language without a value |
|---|---|---|
| Text to add to a prompt | Write the Japanese original in the code and the others in `lang/<language>.json`, then `t(original, _lang=language)` ([§5.17](i18n.md)) | English |
| Character limits, word lists | Define a dict in the code and use `t.pick(table, _lang=language)` | English |
| Anchors to match | `for_language(table)`. `prompts` ([§5.18](prompts.md)) also works | None. Another language's anchor is not used as a substitute |

Not confirmed: how many characters an English response actually has for a specified limit, and the language of the response under `ru` display (the prompt contains both the game's instruction and the MOD's).

### Calling the LLM from a MOD (`ask`)

```python
from instantale_modloader import llm

text = llm.ask(ctx, "mod_my_question", [{"role": "user", "content": "..."}],
               timeout=30, label="my mod", write=write)

structure = llm.create_structure(ctx, "MyAnswer", {"attribute": (str, ...)})
data = llm.ask(ctx, "mod_my_question", message, timeout=30, structure=structure)
```

It blocks the calling thread until the response is returned, so call it from a background thread ([§5.5](jobs.md#55-a-background-worker-instantale_modloaderjobs)).
It returns a dict if `structure` is passed, and a string otherwise.
It returns None if no response can be obtained, for example because of a communication error.

| Argument | Details and constraints |
|---|---|
| `manager_name` | Use a name dedicated to the MOD. Response records are saved under `output_data/`, separated by name |
| `message` | Pass a list. A plain string raises `TypeError` during the send processing (GAME.md [§2.12](../game/llm.md)) |
| `timeout` | Required. A guide for the waiting time; processing is not aborted when it elapses. A `still waiting` WARN is logged when it elapses, and a `returned after` WARN when the response is returned after that |
| `structure` | A type created with `create_structure(ctx, name, fields)`. `create_structure` returns None if it cannot create the type |
| `max_tokens` | Passed to the send function only when specified |
| `errors` | Pass a list, and exceptions raised while sending are appended to it. Use it to branch on the cause of a None result |
| `write` | The MOD's log function. Writes one line with the elapsed time (seconds) and the result |

- Do not use `Literal` in the type. A `Literal[]` with no choices raises `AssertionError` when the type is created, and the game crashes if it is not caught. Receive `str`, and check on the receiving side whether it is a valid choice
- Receive yes/no fields as `bool`. If they are received as `str`, a local model may keep writing text until it is cut off by `max_tokens` (VERIFICATION.md [§3.178](../../verification/3.178.md))
- It does not abort because local generation speed differs several times depending on the GPU. Aborting would keep the MOD's feature from ever working in a slow environment (VERIFICATION.md [§3.101](../../verification/3.101.md))
- A MOD that calls the send function directly must not abort either

### Getting values from the response

```python
data = llm.parse_json(raw)                  # Gets one dict, ignoring the code fence and preamble
body = llm.strip_fence(raw)                 # Only strips the code fence (for MODs that also accept text that is not JSON)
changed = llm.truthy(data.get("changed", True))                  # A word that cannot be judged becomes True
violation = llm.truthy(data.get("content_violation"), unknown=False)  # A word that cannot be judged becomes False
step = llm.whole(data.get("step"), -2, 2)                  # A step, scale or increment. Clamped to the range
stance = llm.whole(data.get("stance"), choices=(2, 1, 0))   # One of the specified values. None otherwise
```

Even when told to return only JSON, a model sometimes adds a code fence and a preamble.

| Function | What it does |
|---|---|
| `as_dict(raw)` | Converts a response object (a pydantic model, a dict or a JSON string) to a dict. None if it cannot be converted |
| `parse_json(raw)` | `as_dict`, plus extracting one JSON dict contained in text. Works for both the route with a return type and the route without. None if it cannot be extracted |
| `strip_fence(raw)` | Strips the code fence and the language name |
| `truthy(value, *, unknown=True)` | Converts to a boolean. `いいえ` (no) and `なし` (none) are also `False`. A word that cannot be judged as either becomes the value of `unknown` |
| `whole(value, low=None, high=None, *, choices=None)` | Converts to an integer. None if it cannot be converted |

Set `unknown` of `truthy` to the value that does less harm when the word cannot be judged.
If `changed` is judged `False`, the extracted content is discarded, and if `content_violation` is judged `True`, harmless dialogue is not shown.

Specification of `whole`:

- `"+2"` and `" 3 "` are converted. Booleans, NaN and inf are None
- Fractions are truncated toward 0 (`"2.7"` is 2, `-2.7` is -2). It does not round
- With `choices`, a number with a fraction is None. A value that is not in `choices` after clamping is also None
- To only convert a numeric string to a number without truncating it to an integer, use `frames.to_number` ([§5.2](frames.md))

### Determining which LLM is in use

```python
llm.game_choice()   # {"inference": "cloud_api_key", "provider": "Claude API", "model": "claude-sonnet-5"}. None if it cannot be read
llm.CLOUD_API_KEY   # The value of inference that means "cloud with an API key"
llm.local_model_name()   # The model name of the built-in llama.cpp or a compatible server. None for the cloud, or if it cannot be read
```

`game_choice` and `local_model_name` read `config.json`, so they work even before the first request.
`provider` and `model` are the same as shown on the game's settings screen.
Switching the LLM restarts the game, so reading it once at injection is enough.

| Function | Returns `True` when |
|---|---|
| `is_local_runtime()` | The built-in llama.cpp is in use |
| `is_cloud_runtime()` | A send module other than the built-in llama.cpp's is loaded. This includes any OpenAI-compatible server |
| `is_any_server_runtime()` | An OpenAI-compatible server of the player's choice (such as LM Studio) is in use |
| `is_grammar_runtime()` | A route that constrains output with a grammar made from the return type is in use. The built-in llama.cpp or a compatible server |

All but `is_grammar_runtime` return `False` until the first request.
Until the send module in use is determined, `is_grammar_runtime` decides from `game_choice()` (the `provider` of a compatible server is `llm.ANY_SERVER_PROVIDER`).
It returns `False` if `config.json` cannot be read.

Notes on routes constrained by a grammar:

- Put a limit on the number of items (`maxItems`) in the type's arrays. Without one, the model can keep generating items until it uses up the context length (VERIFICATION.md [§3.135](../../verification/3.135.md))
- Decide whether to add the limit with `is_grammar_runtime()`. Deciding with `is_local_runtime()` leaves out compatible servers
- On the compatible-server route, the game does not include the schema text in the prompt. Write the instructions in the type's `description` in the body of the prompt too

Deprecated functions (to be removed in v2.0.0. [§3.9](api-contract.md)):

| Function | Contents |
|---|---|
| `runs_bundled_llm()` | Whether inference runs on the bundled llama.cpp. `True` if `config.json` cannot be read |
| `text_limit(600)` | 600 on the bundled llama.cpp, None otherwise. Meant for truncating added text by character count, but even the full world overview fits in the context length (VERIFICATION.md [§3.95](../../verification/3.95.md)) |

### Design reasons

For developers of MODs that hook the send functions directly, and for developers changing this module of the loader.

The send functions are created after startup, and the game recreates them later (GAME.md [§2.12](../game/llm.md)).
To hook them directly, pass the list of target send functions to `llm.watch_aliases(ctx, targets, install, *, label="llm", on_arm=None)`.
`install(target)` is called when a target is created, and again when it is recreated.

| Implementation | Reason |
|---|---|
| For the cloud, hook `send_request*` of the four LLM modules, not the provider's module | They are always called, whichever provider is used. They are separate functions per module, so all are hooked. If they refer to the same function, `watch_aliases` avoids duplicates |
| `watch_aliases` watches the attributes | The loader's deferral works per module and does not detect attributes added after the module is loaded |
| The watcher thread acquires the lock of `boot()` and checks that this is still the current generation before hooking | Without the lock, a wrapper of an old generation would be applied in duplicate when it overlaps with the next `boot()` |
| `set_ai_models` is hooked before the MODs are applied (`install_rebuild_hook`) | Every time `開始する` (Start) is pressed, the send functions are replaced with new ones. Right after that, they are hooked again in registration order (`rearm_watches`) |
| While the functions are being recreated (`rebuilding()`) and while lending (`lending()`), it returns `LATER` and does not hook | Hooking a function in the middle of recreation duplicates the wrapper through alias replacement (VERIFICATION.md [§3.151](../../verification/3.151.md)) |
| `patch.is_ours` decides whether something is the loader's wrapper | When the game copies attributes with `functools.wraps`, `patch.SELF_MARK` is copied too. The copied value does not refer to the function it was copied to |
| In local execution, `wrap_outgoing` does not rewrite in the send functions of the `llm_manager` side | `send_request` calls `chat` from another thread, so the flag that shows it was applied is not inherited and the rewrite would be applied twice |
| When watching ends at `ALIAS_WATCH_SECONDS`, targets of an unused language are not a WARN | Their send functions staying None is the normal state. Only the one line `not used in this display language` is logged |
| The number of matches of `wrap_outgoing` rewrites is counted per language in the form `manager@en` | So that a rewrite that searches for Japanese and does not match an English prompt is not misjudged as having stopped matching because of a game update |
| `ask` gets the send function of the current prompt language first (`resolve_send`) | The Japanese one is None under English display |
| `rebind_cloud_resources()` is called at the end of injection and after unloading | SDK resources (such as `client.messages`) keep the `SyncAPIClient.post` they had when created. Without updating the reference, the previous generation's wrapper stays in use (GAME.md [§2.12](../game/llm.md)) |
| `lend_senders` lends to only one thread at a time under a lock and always restores the original value on leaving the block | If lendings overlapped or a value were left behind, the next lending would record the wrong original value |

Other shared modules of the loader also hook the per-language functions.
The return value of `install` holds only the Japanese targets, so get the per-language ones with the following functions.

| Module | Target | Hooked per-language targets |
|---|---|---|
| `quest_generation` | `random_quest_generator` | None |
| `guards` | `guard_npc_generator` | `guards.wrapped_language_targets()` |
| `items` | `master_ai_item_generate` (`MASTER_ITEM`) | `items.wrapped_language_targets()` |
| `modnpc` | The conversation functions (`CONVERSATION_SITES`) | `modnpc.wrapped_language_targets()` |
| `talk_summary` | `conversation_resolver` and `llm_manager:send_request` | `talk_summary.wrapped_language_targets()` |
| `arrivals.opening` | `conversation_starter` | `arrivals.opening_language_targets()` |
| `gates.Gate` | The targets returned by the `also=` function | `Gate.wrapped_also()`. For all of them, `Gate.targets()` |

A MOD's function receives the language of the prompt being sent (`info["lang"]` for `modnpc`, `talk["lang"]` for `talk_summary`, `call.lang` for `arrivals.opening`).

## 3.3.31 Rewriting one line of the story text (`text_filters`)

Each time the game adds a line to the story text (`InstantaleApp.add_text`), rewrite the text or suppress it.
Do not hook `add_text` yourself. Register a function that receives one line of text and returns the result.

```python
text_filters.on(owner, ctx, fn, write=write)    # call inside apply()
fn(text, app) -> None                # unchanged (passed to the next MOD's fn)
             -> "rewritten text"     # replaced (the next MOD's fn receives this text)
             -> text_filters.DROP    # do not show this line (the remaining MODs' fn and orig are not called)

text_filters.on_shown(owner, ctx, fn, write=write)   # read-only registration. fn(text, app) is called after the line is shown in the story text
```

`text_filters.off(owner)` removes both registrations.

- `text` may not be a string. Check its type in `fn`
- The `fn` of `on` are called newest registration first. They also receive text that MODs called later will rewrite or suppress
- To only read lines that were shown, use `on_shown`. It receives the text after all rewrites, and is not called for a line suppressed with `DROP`. The return value is ignored
- An exception in `fn` is logged, and processing continues as if that MOD had changed nothing
- Adding your own line after a line is out of scope. Hook `add_text` yourself (see `306_` for an example)

The test is `test_text_filters.py`.

<!-- ja-source: 0=da39a3ee5e 1=8b9e9e4c3f 2:3.3.42=d8a90ada4c 3=e0f96b70b4 4=7e1cd6bb14 5=3e660f5238 6=770dbdc6a4 7=02fa27dcff 8=a3be1fe65d 9=3c4b47e3da 10:5.3=50900a59e2 11=5fa14d7d82 12=7f3c1d6f3d 13=854cffef74 14=305bd3daa9 15=3fa42e893e 16=1560a9ed46 17=6c721545fb 18=65e09ff9bc 19=94f5949e0b 20=59948d753b 21:3.3.31=b8d8eeadea -->
