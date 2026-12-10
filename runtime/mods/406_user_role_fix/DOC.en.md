# `406_user_role_fix`: Prevent requests with no user role from going unanswered or being refused with Gemini and Claude on cloud APIs

> Disabled because `136_cloud_model_override` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 136 adds the same user role to the same 4 requests (see the DOC.md of 136).

The unmodded game has 4 requests that are built and sent with only a system role.
When you use Gemini on a cloud API, these 4 get no reply and fail in the background.
When you use Claude, the API moves the system role to a separate field, so the conversation (messages) that is sent becomes empty, and it is rejected with `400 messages: at least one message is required`.
In a shop, the lineup is not made and the trade screen stays closed and stalls.
This MOD adds a minimal single user role to those 4.
It does not touch the text of the system role.
GPT models can respond with only a system role, so nothing is added, and nothing is added for local (llama.cpp) either.
You may remove it once it is fixed officially.

| Request (manager) | Text of the user role added |
| --- | --- |
| `shop_item_generator_ordinary` | `＜売買する＞` (Trade) |
| `epilogue_pre_evaluator` | `＜エピローグを評価する＞` (Evaluate the epilogue) |
| `epilogue_generator` | `＜エピローグを生成する＞` (Generate the epilogue) |
| `free_facility_summary` | `＜行動記録を要約する＞` (Summarize the action record) |

## How it works

- With the loader's shared module `llm.watch_aliases`, it watches and hooks `llm_manager:send_request`, which is created later
- It works only when the Gemini or Claude sending module is loaded. It does nothing otherwise, and does nothing for local execution
- Only when the target request has no user role at all, it adds one right after the first system role. If there is already a user role, it does not touch it
- When it adds one, `406_user_role_fix: inserted user role for <manager>` remains in `out\modloader.log`

## Troubleshooting

| Symptom | What to do |
|---|---|
| With Gemini or Claude, the shop lineup, epilogue and free facility summary do not come back | Check whether `inserted user role` appears in `out\modloader.log`. If it does not, the sending module's name contains neither `gemini` nor `claude` |
| A request other than the 4 above does not come back with Gemini or Claude | It is a request that is not in the target table. In the game's `output_data` records, only these 4 lacked a user role (85 kinds were checked) |
| You reinstalled over a previous version | In version 3 the folder was renamed. When the GUI is opened (also when it is reopened after an update) and when the watcher starts, the old folder `406_gemini_user_role_fix` is deleted, and if it was disabled under the old name, the new name is disabled too. If you extracted the zip by hand and injected without going through the GUI, delete the old folder if it remains. Even if it remains, it does not add to a request that already has a user role, so it does not add twice |

<!-- ja-source: 0=da39a3ee5e 1=42d6fe0ce4 2=5b0a54edeb 3=d08fe2c444 -->
