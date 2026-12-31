# `136_cloud_model_override`: Override the cloud model

Play with OpenAI / Claude / Gemini models that are not in the game's list (GPT-6.3 Astra, GPT-6.1 Terra, Claude Opus 5.6, Claude Sonnet 5.6, Gemini Helium and others).
Claude Sonnet 5.5, Opus 5.5 and Fable 5.1, GPT-6.1 Sol, GPT-6 Astra and the GPT-5.6 series, and Gemini 3.5 Flash and 3.1 Pro are already in the game's list, so choose them on the game's settings screen (this MOD's list does not include them).
The game keeps letting you choose a model from its own list, and this MOD swaps the model name right before sending.
Arguments that the target model rejects are also fixed before sending.
You can also choose how prompt cache markers are placed here.
Even without a swap, it fixes several game bugs that occur with Gemini and Claude (see the "How it works" section).

## What to choose in the game

The swap happens only within the same provider.
You cannot change an OpenAI model to Claude, or a Claude model to Gemini.
The game sends through a separate client for each provider (`openai.OpenAI` / `anthropic.Anthropic` / `google.genai.Client`), and the API keys are separate too (`GAME.md` "Only one provider is imported").
First choose the provider you want to use on the game's settings screen and enter its API key.

| Model you want | Game's settings screen | This MOD's settings |
| --- | --- | --- |
| OpenAI (GPT-6.3 Astra, GPT-6.1 Terra and others) | Provider is OpenAI, and the key is an OpenAI API key. Any model in the OpenAI list will do (`gpt-5.5` is recommended; it builds the fast path with effort `none`) | "Model actually sent" under "OpenAI API". The default is `off`, so always choose one. For a model not in the list, write its model ID in "Model not in the list" |
| Claude (Claude Opus 5.6 / Sonnet 5.6 / Fable 5.2 / Haiku 5.5 and others) | Provider is Claude, and the key is an Anthropic API key. Any model in the Claude list will do (the game's default without this MOD is `claude-sonnet-5`) | "Model actually sent" under "Claude API". The default is `off`, so always choose one |
| Gemini (Gemini Helium / Gemini 4 Carbon / Hydrogen and others) | Provider is Gemini, and the key is a Gemini API key. Any model in the Gemini list will do (anything other than Gemma is recommended) | "Model actually sent" under "Gemini API". The default is `off`, so always choose one |

If the game is set to OpenAI and you set only the Claude section, nothing happens.
This is because no Claude request is ever sent.
Leave the sections for providers you do not use at their defaults.
If that SDK is not loaded, its hook is not applied either.

## Settings

The settings screen is divided by the headings "OpenAI API", "Claude API", "Gemini API" and "Common".

### OpenAI API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Reasoning effort | `keep` | Takes effect only when swapping. `keep` leaves the game's value as is (`none` if you chose gpt-5.5 or similar). When swapping to Astra and GPT-6.1 Sol, it is sent as `low` or higher |
| Prompt caching | Cache the shared part | As the game sends / Off. Only affects GPT-5.6 and later. See the "Prompt caching" section |

### Claude API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Reasoning effort | `low` | `output_config.effort`. Takes effect only when swapping. When swapping to a model that cannot turn thinking off (such as Opus 5.6 and Sonnet 5.6), responses are slow unless you set it to low |
| Prompt caching | 5 minutes | Caches the part that matches the previous request for that long. 1 hour / Off. See the "Prompt caching" section |

### Gemini API

| Setting | Default | Meaning |
| --- | --- | --- |
| Model actually sent | `off` | Choose from the list (only models that are not in the game's list). `off` means no swap |
| Model not in the list | empty | A model ID written here takes priority over the list |
| Thinking level | `keep` | `thinking_level`. Takes effect only when swapping. `keep` leaves the game's value as is (if you chose Gemini 3.5 Flash or similar in the game, that means no thinking, shown on the title screen as `budget 0`). A level the target does not accept is sent as the nearest level (Gemini 4 Carbon / Hydrogen and Gemini 3.8 Flash do not accept `minimal`, so `low` is sent, and only Gemini Helium and Gemini 4 Hydrogen accept `xhigh`) |

### Common

| Setting | Default | Meaning |
| --- | --- | --- |
| How many swaps to log | 3 | In `out\modloader.log`. For checking that the swap works. It also logs the input, cache write and cache read counts of responses the same number of times (for Claude, only when the cache is used) |
| Show the model in use on the title screen | On | Shows one line at the top right of the title screen, such as "LLM: Claude Haiku 5.5 / effort: medium", with the model actually being sent and its effort (the thinking level for Gemini). When the effort setting is `keep`, it shows the game's value moved to one the target accepts (none for OpenAI's gpt-5.5 and similar, low for Claude's Sonnet 5.5, Opus 5.5, Fable 5.1 and Fable 5, and low when swapping Gemini to Gemini 4 Carbon). For Claude models to which the game attaches no effort (such as Sonnet 5), it shows the API default as "high (default)". It is not attached for models that are sent no effort (such as Claude Haiku 4.5). It appears only when the game uses the cloud with an API key and this MOD is swapping that provider (it does not appear when the target is `off`; the model name of a local LLM is shown by the loader regardless of this setting). It is placed below the loader's version line |
| Show it without a swap too | Off | Takes effect only when the setting above is on. If the game uses OpenAI / Claude / Gemini with an API key, it shows the model chosen in the game (the model ID) and the effort the game sends in the same format, even without a swap. The effort setting takes effect only when swapping, so this shows the game's value |

The contents of the list (the screen shows names; the log and the "Model not in the list" field use model IDs):

| Provider | Name | Model ID |
| --- | --- | --- |
| OpenAI | GPT-6.3 Astra | `gpt-6.3-astra` |
| OpenAI | GPT-6.1 Terra | `gpt-6.1-terra` |
| Claude | Claude Fable 5.2 | `claude-fable-5-2` |
| Claude | Claude Opus 5.6 | `claude-opus-5-6` |
| Claude | Claude Sonnet 5.6 | `claude-sonnet-5-6` |
| Claude | Claude Haiku 5.5 | `claude-haiku-5-5` |
| Claude | Claude Opus 5 | `claude-opus-5` |
| Gemini | Gemini Helium | `gemini-helium` |
| Gemini | Gemini 4 Carbon | `gemini-4-carbon` |
| Gemini | Gemini 4 Hydrogen | `gemini-4-hydrogen` |
| Gemini | Gemini 3.8 Flash | `gemini-3.8-flash` |
| Gemini | Gemini 3.6 Flash | `gemini-3.6-flash` |
| Gemini | Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` |

The list holds only models that are not in the game's list.
The game's list (main_026) has these Claude models: Sonnet 5.5, Opus 5.5, Fable 5.1, Fable 5, Sonnet 5, Opus 4.8, Opus 4.7, Sonnet 4.6 and Haiku 4.5. For OpenAI it has GPT-6.1 Sol, GPT-6 Sol, GPT-6 Luna, GPT-6 Astra, GPT-5.6 Sol / Terra / Luna, GPT-5.5, the GPT-5.4 series and the GPT-4.1 series. For Gemini it has Gemini 3.1 Pro Preview, Gemini 3.5 Flash, Gemini 3 Flash Preview, Gemini 3.1 Flash-Lite and Gemma 4 31B / 26B A4B.
Up to version 5, these were also in this list. When you upgrade to version 6, settings that had chosen them return to `off` (no swap), so choose that model on the game's settings screen.

OpenAI-compatible servers (any compatible server / Alibaba) also go through the `openai` SDK,
so the swap is applied only when the destination is `api.openai.com`.
Likewise for Gemini, the swap is applied only when the destination is `generativelanguage.googleapis.com`.

## How it works

The game's cloud support has the selectable model names embedded as code constants
(the same table is in `scripts.hud.hud_option:OptionLLMScreen.get_cloud_llm_list` and
`hud_auto_configuration`).
A name that is not in the list cannot be chosen on the settings screen.

Adding to the list is not enough.
This is because `scripts.llm.request_llm_inference_openai:send_request` branches the API path by model name.

```
gpt-5 / -mini / -nano                             responses.parse, effort="minimal"
gpt-6.1-sol / gpt-6-astra                         responses.parse, effort="low"
gpt-6-sol / 6-luna / 5.6 series / 5.5 / 5.4 series / 5.2 / 5.1   responses.parse, effort="none"
otherwise                                         beta.chat.completions, max_tokens=
```

So the game is left holding a name that is in its list, and the name is swapped right before sending.
The hook goes where every request in each SDK passes last.

```
openai._base_client:SyncAPIClient.post                     OpenAI
anthropic._base_client:SyncAPIClient.post                  Claude
google.genai._api_client:BaseApiClient.request_streamed    Gemini (streaming)
google.genai._api_client:BaseApiClient.request             Gemini (non-streaming)
```

The Gemini SDK puts the model name in the URL path (`models/<model>:streamGenerateContent`), so the model name in the path is rewritten.

### Fixing what a name change alone does not cover

The request the game builds is for "the model chosen in the game",
so arguments that the target rejects with a 400 are fixed before sending.

| Target | What is fixed |
| --- | --- |
| OpenAI (other than plain GPT-5) | `effort="minimal"` → `"none"` |
| OpenAI Astra / GPT-6.1 Sol | `effort="none"` → `"low"` (`none` is not accepted) |
| OpenAI GPT-5 and later | Remove `temperature` / `top_p` / `top_logprobs`. In chat.completions, `max_tokens` → `max_completion_tokens` |
| Claude Opus 4.7 and later / Sonnet 5 and later / Haiku 5.5 / Fable | Remove `temperature` / `top_p` / `top_k`. `thinking` `enabled` (budget_tokens) → `adaptive` |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Fable 5 / Fable 5.1 / Fable 5.2 | In addition to the above, remove `thinking: disabled` (thinking cannot be turned off) |
| Claude Sonnet 5.5 | In addition to the "Opus 4.7 and later" row, `thinking: disabled` → `between_tools` (also a setting that turns thinking off) |
| Claude Opus 5 / Sonnet 5.5 / Haiku 5.5 | When the effort is `xhigh` / `max`, a setting that turns thinking off is not accepted, so remove `thinking: disabled` |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Sonnet 5.5 / Fable 5.1 / Fable 5.2 | `tool_choice` `any` / `tool` → `auto` |
| Anything other than Sonnet 5.5 (when the game has Sonnet 5.5 chosen) | The `thinking: between_tools` the game sends → `disabled` (removed for models that cannot turn thinking off; Haiku 5.5 and others reject `between_tools`) |
| Claude Haiku 4.5 | Remove `output_config.effort` (not accepted) |
| Gemini 3.5 Flash-Lite / 3.8 Flash / 4 Carbon (when the game has 3.5 Flash or similar chosen) | Remove the `thinking_budget: 0` (no thinking) that the game sends, and send at the shallowest level (3.5 Flash-Lite rejects a limit of 0; it has not been confirmed whether 3.8 Flash and Carbon accept it, so it is removed). Gemini Helium, Gemini 4 Hydrogen and 3.6 Flash accept a limit of 0, so it is sent as is and they answer without thinking |
| Gemini 4 Carbon / Hydrogen / Gemini 3.8 Flash (when the game has Gemma chosen) | The `thinking_level: minimal` the game sends → `low` (`minimal` is not accepted) |
| Gemini 3.8 Flash and others (when a thinking level is specified) | A level the target does not accept goes to the nearest level (`xhigh` → `high`, for example). The limit the game sends is removed and the level is sent instead |

For a name that is not in the list (the "Model not in the list" field), the strictest side's fixes are applied.
This field is for trying new models, and that approach is less likely to cause a 400.

### Fixing quests not being created with Claude

When you play the game without the MOD on Claude, quest generation (for example, searching for quests on the board) is refused by the API, and Retry Request (`リクエストを再実行`) stays on screen with no progress.
The quest type is too large, and Claude cannot build the grammar that constrains the output shape (`400 The compiled grammar is too large`).
This also happens with the game's default `claude-sonnet-5`.

For only a refused request, this MOD replaces part of the type (how an enemy skill's effect is chosen) with a "field that holds JSON as a string" and resends,
then restores the returned string to the original shape before handing it to the game.
It remembers the replaced type, and the next prompt of the same kind is sent already replaced.
This one fix works even when the swap target is `off`.
The log shows a line `grammar too large; sent with 1 choice(s) as string`.

### Fixing world generation being resent over and over with Claude

When you play the game without the MOD on Claude, validation errors continue at the town stage of world generation, and a single world may be resent several to a dozen times.
This is because, in the game's types, the constraint on "only these values" fields (a section's `ward`, a place's `location` and so on) is dropped on the way out.
Claude can write another value such as `facility` for the kind of place, and the game cannot accept it.

This MOD restores that constraint before sending.
Numeric ranges (the number of turns an effect lasts is 3 to 5, for example) are dropped in the same way,
so if a returned number is outside the range, it is moved to the edge of the range before it is handed to the game.
It works even when the swap target is `off`.
The log shows lines `const->enum` and `clamped to the type's range`.

### Reducing failures from Claude replies being cut off

With models that cannot turn thinking off (Opus 5.6, Sonnet 5.6 and others), a long reply such as town generation can be cut off midway.
The game does not resend a reply cut off at the length limit (`max_tokens`), so during world generation the whole generation fails.
Thinking, and output that is rewritten inside the API and never returned, also count toward the limit, so this happens even when the reply is shorter than the limit.

This MOD does two things.

- When sending to a model that cannot turn thinking off, it raises the limit from 16384 to 32768
- If the reply is still cut off, it sends the same request once more with a limit of 32768 (this one applies to every Claude model)

Both apply only to requests that ask for an answer in JSON form.
They work even when the swap target is `off`.
Raising the limit alone does not cost more.
When a request is sent again, the cut-off reply is also billed (the in-game cost display does not include it).
The log shows lines `max_tokens 16384->32768` and `reply cut at max_tokens`.

### Fixing missing replies for shop stock and the epilogue with Gemini and Claude

The game without the MOD has four requests that are built and sent with only a system role.
With the cloud API on Gemini, these four get no reply and fail behind the scenes.
With Claude, the API moves the system role to a separate field, so the conversation sent (messages) becomes empty and is rejected with `400 messages: at least one message is required`.
In a shop, the stock is not created, and the trade screen stays closed.

This MOD adds one minimal user role to those four requests.
It adds one only when there is no user role at all, and it places it right after the first system role.
It does not touch the body of the system role.
GPT models can reply with only a system role, so nothing is added for them, and nothing is added for local (llama.cpp) either.
It works even when the swap target is `off`.
Since this is a bug fix that does not change how the game plays, there is no setting to turn it off.
The log shows a line `cloud model override: inserted user role for <request>`.

| Request (manager) | User body added |
| --- | --- |
| `shop_item_generator_ordinary` | `＜売買する＞` (Trade) |
| `epilogue_pre_evaluator` | `＜エピローグを評価する＞` (Evaluate the epilogue) |
| `epilogue_generator` | `＜エピローグを生成する＞` (Generate the epilogue) |
| `free_facility_summary` | `＜行動記録を要約する＞` (Summarize the action log) |

The reply to "Let's be family" (`家族になろう`) in a conversation (`conversation_become_family_response`) is sent in the game without the MOD with the last message still being the NPC's previous line (assistant).
Gemini rejects a request that ends with an NPC line with `400 Requests ending with a model turn are not supported`, and Claude also rejects it with `400 This model does not support assistant message prefill`, so the reply stops without appearing.
For the reply to "I'd like to hire you." (`雇いたい`), the button's text is attached at the end as a user message, so this MOD likewise adds one user `家族になろう` (`Let's be family.` when the display language is English) at the end.
If the last message is already a user message, it adds nothing.
This one is added not only for Gemini and Claude but also for GPT models and local (an NPC line left at the end can lead to the reply being written as a continuation of the previous line rather than a reply).
There is no setting to turn this off either.
The log shows a line `cloud model override: appended user turn for conversation_become_family_response`.

This fix was originally `406_user_role_fix` (a MOD finished jointly from a contribution by MoririnJP).
406 is disabled as merged, and is loaded only in debug mode.
Even if both run, neither adds to a request that already has a user role, so nothing is added twice.

## Prompt caching

This mechanism caches the part that is the same as the previous prompt, so that the next prompt reads that part of the input at a lower price.
The game builds each prompt by appending the current situation at the end, so only the leading part is the same as the previous prompt.
This MOD places a marker up to where the prompt matches the previous prompt from the start.
The first time, there is nothing to compare with, so no marker is placed; the cache is written from the second time and read from the third time.

### OpenAI API

This affects only GPT-5.6 and later (including the GPT-6 series). The default is "Cache the shared part".
GPT-5.5 and earlier have no surcharge for writes and cache automatically when the beginning is the same, so none of the choices does anything.

| Setting | Behavior |
| --- | --- |
| As the game sends | OpenAI automatically places the marker at the end of the prompt. The end changes every time, so there are no hits, and almost all of the input is paid for at 1.25x every time |
| Off | No marker is placed. There is no cache and no surcharge, and the input cost is about 20% lower than As the game sends |
| Cache the shared part | The same part is written at 1.25x and read from the next time at 0.1x (0.05x for GPT-6.3 Astra, GPT-6.1 Sol and GPT-6.1 Terra). The cache stays for 30 minutes after its last use |

### Claude API

The game sends no cache specification to Claude, so "Off" is the same as the game without the MOD. The default is "5 minutes".
It works even when "Model actually sent" is `off`.

| Setting | Writes | Hits |
| --- | --- | --- |
| 5 minutes | 1.25x the input | 0.1x the input (0.05x for Opus 5.6 / 5.5 and Sonnet 5.6 / 5.5, 0.025x for Fable 5.1 and Fable 5.2) |
| 1 hour | 2x the input | Same as above |

### Gemini API

There is no setting.
For Gemini Helium and Gemini 4, Google only caches the same part automatically (implicit caching) and does not accept a specification to attach markers, so this MOD does nothing.

The retention time is extended on every hit.
"1 hour" pays off only when the gaps of 5 to 60 minutes between identical prompts are more than 2 out of every 3 writes.
In normal play, the gaps between prompts are almost always under 5 minutes, so "5 minutes" is cheaper (see "Rough effect" below).

### Rough effect

Input cost is compared with no cache set to 100.

| Setting | Input cost | How it was measured |
| --- | --- | --- |
| OpenAI "As the game sends" (GPT-6 Luna) | about 125 | 5 conversation turns in the real game. 0 hits in 19 requests |
| OpenAI "Off" | 100 | No cache and no surcharge |
| OpenAI "Cache the shared part" (GPT-6 Luna) | about 82 | 5 conversation turns in the real game. 30 requests |
| Claude "5 minutes" (Sonnet 5.5) | about 84 | 5 conversation turns in the real game. 28 requests |
| Claude "5 minutes" | about 88 | Estimated from 5,055 prompt records covering 18 days |
| Claude "1 hour" | about 95 | Same as above |

- In the real game, 5 turns show a large share of writes. The longer you play, the more reads there are and the lower the cost goes
- The estimate sorted the prompt records the game left in time order, placed markers the same way this MOD does, and counted. Within the records, the gaps until the same cache was next used were under 5 minutes 1,019 times, 5 to 60 minutes 157 times, and over 60 minutes 81 times
- For some kinds of prompt, the cache ends up never being read, and the cost is slightly higher than with no cache. Together they give the numbers above

### When it does not work

- No marker is placed on a prompt whose shared part is shorter than each model's minimum length (1,024 tokens for OpenAI, 512 to 4,096 tokens for Claude)
- To check whether it works, look at the `usage:` lines in `out\modloader.log`. If `cache read` is above 0 from the second time on, it is hitting. If there are only writes and reads stay at 0, return to "Off"

The game's in-game cost display includes the discount for hits but does not include the surcharge for writes.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The model is not swapped | Whether the log has lines `cloud model override: [...]`. If not, the game's provider and the side you set in this MOD do not match (see "What to choose in the game"), or the game is running on a local LLM |
| The API says it does not know the model name | The spelling in the "Model not in the list" field. Also check whether the API key's side can use that model |
| Retry Request stays on screen with Claude and quests are not created | Whether the log has a line `grammar too large; sent with`. If `grammar still too large` appears, the grammar was still too large even after the replacement. Report it with the prompt kind (such as `random_quest_generator` in the log) |
| World generation with Claude fails with `Claude JSON generation stopped: max_tokens` | Whether the log has a line `reply cut at max_tokens again`. If it does, the second reply was cut off too. Generate again, lower the effort, or use a model that can turn thinking off, such as Haiku 5.5 |
| With Gemini and Claude, shop stock, the epilogue or the free facility summary does not come back | Whether the log has a line `inserted user role`. If not, the sending module's name contains neither `gemini` nor `claude`. Requests other than the four above are out of scope (in the game's `output_data` records, those four were the only ones without a user role; 85 kinds were checked) |
| No reply to "Let's be family", and a 400 with `Requests ending with a model turn` or `assistant message prefill` appears | Whether the log has a line `appended user turn`. If not, this MOD is disabled |
| You used `406_user_role_fix` in an earlier version | It was merged into this MOD. 406 is disabled as merged. If you had turned this MOD off and used only 406, enable this MOD |
| You had turned off the setting "Fix requests that get no reply with Gemini and Claude" in an earlier version | That setting was removed, and the fix always works. In environments where 406 had been turned off, this setting was carried over as off. The leftover value is removed when you open the loader's settings screen |
| A 400 rejects an argument | What `fixed:` in the log lists. The game may have started sending a new argument. Report it with the argument name from the error message |
| Responses are slow | Lower the effort (`none` for OpenAI, `low` for Claude, `low` or `minimal` for Gemini). Astra and GPT-6.1 Sol cannot be set to `none`, so if you need speed, choose GPT-6 Luna / GPT-6 Sol on the game's settings screen or swap to GPT-6.1 Terra. Gemini 4 Carbon / Hydrogen cannot be set to `minimal`, so if you need speed, swap to Gemini 3.6 Flash / 3.5 Flash-Lite |
| It stopped swapping after upgrading to version 6 | You had chosen a model that was removed from the list (one that entered the game's list). Choose that model on the game's settings screen. The `settings:` line in the log shows the value that can no longer be used |
| You had chosen Gemini 4 Argon, but it is now Gemini 4 Carbon | Google ended Argon on 2026-12-15, so it was removed from the list. A setting that had Argon chosen switches to Carbon, the successor Google names. To use another model, choose again under "Model actually sent" |
| With Gemini, `429 You exceeded your current quota` appears and Retry Request comes up | The Gemini API key's quota is used up. The free tier has a daily limit on requests per model (20 for Gemini 4 Hydrogen), and Gemini 4 Carbon cannot be used on the free tier. The error message appears on the `stall guard` line in the log. Wait until the next day, swap to a different model, or use a key on a paid tier |
| The in-game cost display is wrong | This is by design. The price is calculated with the unit price of the model the game chose (it is display only and does not affect actual billing) |

<!-- ja-source: 0=da39a3ee5e 1=24c4385de3 2=68ae94f6ae 3=e0050b8d5e 4=6bfa8d532d 5=a510348983 6=b79ea4a2ad 7=912f3103da 8=31d5a4e3b5 9=c9cbacc84f 10=2c9a61f0f4 11=6f5d7b9bcd 12=544bcdf2b7 13=ce261814b2 14=c91358fd81 15=91e534d2d9 16=cfb1537beb 17=3bb9d6396f 18=032cf428aa 19=5960a3738f 20=86968f2e5a -->
