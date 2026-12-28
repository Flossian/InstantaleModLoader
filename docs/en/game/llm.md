# 2.12 LLM path and prompts

## Key points

- The functions that generate prompts and the functions that send them are in separate modules per display language. In English display, the Japanese functions are not called (§2.12.3)
- The sending functions are separate per module (`llm_manager` and so on), and are re-created every time Start is pressed
- Only the one provider module in use is imported
- A MOD that reads or rewrites requests uses the loader's `llm.on_request` (TECH.md [§5.3](../tech/llm.md#53-the-shared-llm-module-llm)). The loader handles the differences between languages and modules, and the re-creation of the sending functions

## Path

```text
llama_cpp_runtime_completion:LlamaCppClient.chat                             upstream
llama_cpp_runtime_completion:LlamaCppClient._apply_chat_template             messages
llama_cpp_runtime_completion:LlamaCppClient._post_with_model_loading_retry   payload
scripts.llm.request_llm_inference_llama_cpp_completion:send_request*         local
scripts.llm.request_llm_inference_gemini_test_streaming:send_request*        Gemini
scripts.llm.request_llm_inference_openai:send_request*                       OpenAI
scripts.llm.request_llm_inference_claude:send_request*                       Claude
scripts.llm.request_llm_inference_any_server:send_request*                   any OpenAI-compatible server
scripts.llm.llm_manager:*                                                    functions that generate prompts
```

Local (llama.cpp) requests go through `LlamaCppClient` whichever module sends them.
Requests to the cloud and to compatible servers do not.

## The sending functions are separate per module

| Request | Module that sends it (`scripts.llm.…`) |
| --- | --- |
| Conversation, narration, quest progress, trade, epilogue and so on | `llm_manager` |
| Battle referee (the LLM call that judges battles) | `llm_manager_battle` |
| World generation (`create_world_overview` / `create_story` / `create_settlement_detail` / `settlement_quest_generator`) | `llm_manager_world_generate` |
| Character creation (`create_character` / `create_look`) | `llm_manager_character_create` |

`send_request` is defined in each module (all but `llm_manager_character_create` also have `send_request_with_no_structure`).
The actual object is the provider's function wrapped by `scripts.llm.output_language.localized_request` (a wrapper that adds the output-language instruction).
Following `__wrapped__` leads every one of them to the same provider function.
Wrapping only `llm_manager:send_request` does not apply to requests for battles, world generation or character creation (VERIFICATION.md [§3.100](../../verification/3.100.md)).

### Re-creation of the sending functions

`AIManager.set_ai_models` replaces the 7 sending functions with new wrappers.
It runs on the main thread every time `開始する` (Start) is pressed on the title screen or the world generation screen is entered.

- Wrappers applied earlier are lost. The loader wraps again right after `set_ai_models`
- Do not wrap while `set_ai_models` is running. Even the provider's original function is replaced by the wrapper, which stays inside through later re-creations
- The output-language wrapper copies `__dict__` through `functools.wraps`. If a loader wrapper is inside it, the loader's management attributes (`__instantale_patch__` and so on) are also copied, and the game's function is mistaken for a loader wrapper
- When running locally, the sending functions are still the provider's original functions when the title screen is displayed. They become per-module wrappers after Start is pressed
- The local `send_request_with_no_structure` stays the same function in `llm_manager`, `llm_manager_battle` and the provider's attribute even after Start is pressed

Right after launch, `send_request` is not defined yet even if `llm_manager` has been imported.
The loader watches this attribute and wraps it once it is defined.

## Only one provider is imported

Only the `request_llm_inference_*` of the provider in use is registered in `sys.modules`.
The loader's `llm.is_cloud_runtime()` determines the runtime from this, and for cloud it cancels the deferred hooks that target `LlamaCppClient` (TECH.md [§3.4](../tech/lifecycle.md#34-waiting-for-targets-that-do-not-exist-yet-deferral-and-reapplication)).
The provider name can be obtained from the `__module__` of the wrapped original function.

| | Gemini | OpenAI / Claude |
| --- | --- | --- |
| Sending function | `send_request(manager_name, message, structure, model=None, max_tokens=30000, timeout=None)` | Same |
| Client | `Client` of `google.genai` | `openai.OpenAI` / `anthropic.Anthropic` |
| Default model | `gemini-3.5-flash` | `gpt-5.4-nano` / `claude-sonnet-5` |
| Receiving the response | Streaming (`_stream_and_collect`). Repairs only the parts that do not match the schema, up to 3 times | Uses the API's structured output. Only Claude resends a response that fails validation, 3 sends at most ("Sending and waiting") |
| Schema description | Also added to the prompt (`SCHEMA_IN_PROMPT = True`) | Not added |

- At startup, `set_ai_models` chooses the model from `ai_setting.llm_inference` in `config.json`. Every value other than `cloud_api_key` and `cloud_subscription` is treated as the built-in llama.cpp, which uses the model in `local_model_setting.local_llm.name`. Providers with an API key, compatible servers included, use the model in `cloud_model_setting.cloud_llm`
- Any OpenAI-compatible server: requests go to the `base_url` and `models` of `cloud_model_setting.any_server` in `config.json`, through `beta.chat.completions.parse` of `openai.OpenAI`. The default destination is `http://localhost:1234/v1`. The schema is passed as `response_format` and is not included in the prompt
- With both the built-in llama.cpp and compatible servers, for an array without an upper limit on the number of items in the schema, the LLM may keep outputting elements (`139_`. VERIFICATION.md [§3.135](../../verification/3.135.md))
- With Claude, quest generation (`random_quest_generator`) fails. The API returns 400 because the grammar built from the schema is too large, and after repeated resends the game stays stopped in the waiting state. `136_` makes the schema smaller before sending (VERIFICATION.md [§3.88](../../verification/3.88.md))
- Resources of the openai / anthropic SDKs (such as `client.messages`) hold the client's `post` from when they were created. Wrapping the class's `post` later does not apply to them. The loader makes them get `post` again at the end of injection (TECH.md [§5.3](../tech/llm.md#53-the-shared-llm-module-llm))

## When you hook it yourself

- When running locally, rewriting the text in both `send_request` and `chat` applies it twice. `send_request` calls `LlamaCppClient` on another thread, so control that processes once per thread does not prevent double application
- The streaming path does not go through `_post_with_model_loading_retry`. It is the only function where both `prompt` and `json_schema` are available, but actual requests go through `chat`
- One inference is recorded from several hooks. Count by timestamps with duplicates removed, not by the number of log lines
- The `output_data/` record is saved inside `send_request*` (`save_output_log`). What you rewrite in `chat` is not reflected there
- If you pass your own name as `manager_name`, a record is saved in `output_data/<world>/<PC>/<manager_name>/N.json`

## Format of the text

- `message` is a list, `[{"role": "user", "content": ...}]`. Passing a plain string raises `TypeError`, but on another thread, so the caller can only tell that the call does not return
- `send_request_with_no_structure` returns `str`
- The text is an already decoded string. Line breaks and Japanese are contained as literal characters
- `quest_event_log` is a string. Split it by its separator (`〈プレイヤーの入力〉`, the player's input)
- `messages` can contain consecutive messages with the same content. They can be removed by comparing the `(role, content)` of adjacent elements
- When running locally, the same schema as `json_schema` is also in the text as a Python dict repr. The grammar enforces the structure, so the text only needs field names, options and the names of referenced types
- That repr cannot be cut out with `ast.literal_eval` (the position of its end is unknown). A recursive descent parser is required

```
old:  {'$defs': {'Location': {'properties': {'name': {'title': 'Name', 'type': ...
new:  Location: name, kind:∈{shop,inn}
      Area: name, locations:Location[], atomosphere:∈{tense,normal}, note?
```

## Sending and waiting

`send_request*` sends on another thread and waits for the response on the calling thread.
The implementation is the same for every provider (VERIFICATION.md [§3.92](../../verification/3.92.md)).

| Inner function | Behavior |
|---|---|
| `send_request_on_id` | The function run on the sending thread (thread name `Thread-N (send_request_on_id)`) |
| `send_request_on_id_main_body` | Calls the SDK and assigns the response to `response_from_llm`. Wrapped by `backoff.on_exception(expo, Exception, max_tries=32, giveup=should_give_up, base=1, factor=1.1)` |
| `count_request_wait` | Shows the `リクエストを再実行` (Retry Request) button if `finished_event` is not set within the time limit |
| `show_llm_regenerate_button` / `raise_regenerate_flag` | Shows the button / sets the resend flag to `True` when it is pressed |

- The only condition that ends the wait is `response_from_llm`. Assigning a value to it ends the wait at once. `finished_event` is for the button's timer, and setting it does not end the wait
- After the wait ends, `send_request*` accesses the elements of the response by index and returns them. Assigning an object that cannot be indexed raises `TypeError`
- If the sending thread terminates with an exception, the wait continues until the retry button is pressed. The button resends the same content, so an error that a resend does not resolve leaves it waiting again
- `should_give_up` returns `False` even for 4xx, and the request is resent up to 32 times. For 4xx, the loader's `stalls` cuts off the resending at the 3rd attempt and aborts the action (TECH.md [§5.12](../tech/jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls))
- Passing `timeout` does not cut off the wait. Even after the time limit, it waits until the response is complete (VERIFICATION.md [§3.101](../../verification/3.101.md))

Structured output from Claude is sent by `scripts.llm.claude_structured:request_structured`. `max_tokens` is 16384 (VERIFICATION.md [§3.178](../../verification/3.178.md)).

| Response | Behavior |
|---|---|
| `stop_reason` is `refusal` / `max_tokens` | Raises `StructuredOutputError` without resending. During world generation, the whole generation fails. For `max_tokens`, `136_` raises the limit and resends once (VERIFICATION.md [§3.71](../../verification/3.71.md)) |
| The JSON does not pass validation against the return type (including a response cut off with `schema_enforcement_failed`) | Resends with the validation errors added to the prompt. It sends 3 times at most, and raises `StructuredOutputError` if none passes |

## Requests involved in one quest

| Request | Role | Text that assumes a hunt |
| --- | --- | --- |
| `random_quest_generator` / `settlement_quest_generator` | Generates the quest | Yes |
| `quest_starter` / `_with_party` | Opening narration and first choices | No |
| `quest_referee_with_free_action` / `quest_referee` | Progress of each turn | Yes |
| `field_event_evaluator` | Sorts the input into "certain" or "probability check" ([§2.9](quest.md)) | No |
| `quest_referee_event_resolve` / `_event_rewrite` | Outcome and effects of an event | No |
| `quest_summarizer` and others | Summary after returning | No |

## Mismatches between prompt text and return type

In places, the game's prompts require values or fields that are not in the return type.
The English prompts have many of the same errors.
`153_` fixes them (VERIFICATION.md [§3.155](../../verification/3.155.md)).

| Request | Prompt text | Return type / actual behavior |
| --- | --- | --- |
| `quest_referee_event_resolve` | Use `'miss'` / `'escaped'` for the effect | Only damage / heal / get_item / text_status_effect / start_battle / no_effect |
| `quest_referee_with_free_action` | Prefer `move_and_battle` / `move_and_event` | Not in `turn_resolution`. Movement is `move_to` |
| Those that generate items (the 2 quest generators, `shop_item_generator_ordinary`, `master_ai_item_generate`) | Some parts of liquid creatures are `liquid_material` | Not in the material `sub_type` |
| Those that write a difficulty or value | N/70, the maximum is 70 | The game's cap (`QUEST_DIFFICULTY_VALUE_MAX`) is 76, and late-game towns go up to 76 ([§2.9](quest.md)) |
| `settlement_quest_generator` | Assumed stage: early game | Fixed text, the same for every town. It contradicts the difficulty and current stage in the same request |
| Those that generate enemies (the 2 quest generators, `colosseum_enemy_generator`) | `trait` may be absent | Required |
| Those that generate skills (`npc_detail_generater` / `master_ai_npc_generater` / `skill_train_manager` / `skill_learn_manager`) | Rate `usefulness` from 1 to 30 | No such field. The game calculates usefulness (`get_item_skill_usefulness`) |
| `create_skill` | `name`, `element`, `description`, and buffs/debuffs as effects | The fields are `effects`, `skill_type`, `max_uses` and `usefulness`. The effects are instant_damage / instant_heal / text_status |
| `epilogue_pre_evaluator` | `weight` | `weights`. The values of `difficulty` are not stated in the prompt either |
| `epilogue_generator` | (Does not state the happiness values) | fulfilled / content / ordinary / unfulfilled / miserable |
| `free_facility_generate` | Instructs both "item appearance in English" and "all visible text in Japanese" | The appearance also comes back in Japanese. The DSL has no step for receiving an item |
| `item_craft_generator` | `'byproduct'`, consider the current place | `byproducts`. The place is not passed. The required `performance` and `description` are not explained |
| `conversation_facilitator_after_retrieval` | When True, all the rest is none | `type` is required. `new_offer` is not explained |
| `guard_npc_generator` | `personality`, `look_description`, and `category` as age and gender | Neither field exists. `category` is monster / human_female / human_male. `race` and `size` are not explained |
| `life_detail_setter` | `npcs` may be empty | `npc` (one person, required) |
| `get_sentence_sought` | Specific "break" content | A typo for "sentence sought". The field for the number is `sentencing_request` |
| The beginning of the local prompt | Always output in Japanese | Contradicts the fields specified as English, but the English fields come back in English |

Raising the difficulty above 76 makes only the enemies stronger.
Rewards, talent points, and item prices and strength are capped at the values for 76 (VERIFICATION.md [§3.112](../../verification/3.112.md)).

## 2.12.1 `--ctx-size` in the settings field is not reflected in the launch arguments

"Server parameters" on the settings screen is saved in `ai_setting.server_parameters.<backend name>` in `config.json` and is added to the arguments of `llama-server`.
Only `--ctx-size` is removed, and the value determined by the game is used.

```text
value in the field      --n-gpu-layers 999 --parallel 2 --ctx-size 32768 --cache-reuse 256
actual launch arguments ... --ctx-size 16384 ... --n-gpu-layers 999 --parallel 2 --cache-reuse 256
```

- Only `server_parameters` of the selected backend (for example `llama-cpp-completion-cuda`) takes effect. `self_server` is for any compatible server, and `environment_setting` is environment variables
- The file the game reads and writes is `%LOCALAPPDATA%\Darmabeko\Instantale\config.json`. The `config.json` in the install folder is the template of initial values
- `additional_params` of `LlamaCppSidecar.start`, which launches the server, is a list

## 2.12.2 `--parallel` changes how the KV cache is allocated

If it is not specified, 4 slots share one KV cache.
If it is specified, the KV cache is split per slot and the context length of one slot becomes `n_ctx ÷ parallel`.

| Launch arguments | `kv_unified` | `n_ctx` | `n_ctx_seq` (context length of one request) |
| --- | --- | --- | --- |
| `--ctx-size 16384` (the game's default) | true | 16384 | 16384 |
| `--ctx-size 16384 --parallel 1` | false | 16384 | 16384 |
| `--ctx-size 65536 --parallel 4` | false | 65536 | 16384 |
| `--ctx-size 32768` (no `--parallel`) | true | 32768 | 32768 |

To go back to sharing, remove the `--parallel` argument.
For the effect on the amount of memory reserved, see VERIFICATION_LOG.md [§2.48](../../verification/2.48.md).

## 2.12.3 Prompt modules are separate per language

| Language | Package | Modules |
| --- | --- | --- |
| Japanese | `scripts.llm` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create` / `llm_manager_free_facility` |
| English | `scripts.llm.english` | The 4 other than `llm_manager_free_facility` |
| Traditional Chinese | `scripts.llm.traditional_chinese` | The same 4 as English. The prompt contents are unconfirmed |
| Russian | None | Uses the English modules. `localized_request` adds an instruction to write in Russian (`RUSSIAN_OUTPUT_RULE`) |

- In modules of a language not in use, `send_request*` stays None even if the module has been imported. The language in use cannot be determined from whether the module has been imported
- If only the Japanese functions are wrapped, the wrapper is never called in English display. The loader wraps both `llm.MANAGER_SEND_TARGETS` (Japanese) and `llm.LANGUAGE_SEND_TARGETS` (per language)
- The English prompts are not translations of the Japanese ones but separately written text. The processing of a MOD that searches for and replaces Japanese text finds no match
- Functions with the same name take the same arguments as the Japanese ones (only some functions were checked)
- No value indicates which language a prompt is in. It is determined by the module that the calling module bound at import
- The language code is `scripts.languages.language` (`ja` / `en` / `zh-Hant` / `ru`. [§2.29](language.md)). Worlds are separate per language, and the world list shows only worlds that match the display language

### Functions missing in English

| Module | Number of Japanese functions | Number of English functions | Functions missing in English |
| --- | --- | --- | --- |
| `llm_manager` | 85 | 79 | `beginners_hall_facilitator` / `colosseum_battle_summarizer` / `colosseum_enemy_generator` / `quest_referee` / `quest_referee敵対モデルの出力あり` / `russian_roulette_dealer` |
| `llm_manager_battle` | 9 | 6 | `referee_enemy_new` / `referee_member_new_new` / `referee_player_any_input_new` |
| `llm_manager_world_generate` | 9 | 9 | |
| `llm_manager_character_create` | 5 | 5 | |

The game's code refers to these 3 in English display too.

| Function | Operation or point at which it is called | Behavior in English display |
| --- | --- | --- |
| `colosseum_enemy_generator` | The colosseum's `試合に出る` (Enter a match) → `申し込む` (Apply) | Processing is interrupted by `AttributeError`, and the match does not start |
| `colosseum_battle_summarizer` | After winning a colosseum match | Processing is likewise interrupted by `AttributeError` |
| `russian_roulette_dealer` | Russian roulette in the gambling hall (`gambling_hall`) | Not called, because the choice is unimplemented |

`colosseum_battle_summarizer` sends its request under the name `guard_battle_summarizer` (`req.manager_name` in `on_request`).

### Unconfirmed

- Whether the functions missing in English other than the 3 above are called in English display
- Whether the Traditional Chinese modules have the 3 functions above

<!-- ja-source: 0=da39a3ee5e 1:2.12=d7e5317ce6 2=86b5f7a299 3=25370eded3 4=1fe881bfd7 5=cd43f2a547 6=f7cf33b245 7=98919406b7 8=25effc780e 9=b7ddcbe136 10=ce80ceb0b3 11=85eefb04c2 12:2.12.1=3c8c3b35da 13:2.12.2=0f53a3c4d5 14:2.12.3=c345109c84 15=6d5a8b6f8c 16=ce4798675e -->
