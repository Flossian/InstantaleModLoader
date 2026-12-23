# Background work and waiting

MODs call only `jobs` (§5.5).
The loader runs `stalls` (§5.12) automatically.

## 5.5 A background worker (`instantale_modloader.jobs`)

Runs time-consuming processing, such as waiting for the LLM's response, in order on a single background thread.

```python
from instantale_modloader import jobs

worker = store["worker"] = jobs.rebind(
    store["worker"]
    or jobs.Worker(ctx, compile_area, name="area_chronicle",
                   label="area chronicle", key=job_key,
                   max_pending=MAX_PENDING, on_drop=note_dropped),
    ctx, compile_area, write, on_drop=note_dropped)

if worker.enqueue(job):
    write("Compilation reserved: ...")
```

`jobs.Worker(ctx, run, name=…, …)`

| Argument | Contents |
|---|---|
| `run` | The function that processes one job, `run(job)`. Called on the background thread |
| `name` / `label` | The thread's name (unique to the MOD) / the heading used when an exception is logged |
| `key` | A function that makes a key from a job. A job with the same key is not queued twice, either while waiting or while being processed |
| `max_pending` | The limit of the queue (default 8). When it is exceeded, the oldest jobs are discarded |
| `on_drop` / `on_done` | Functions that receive a discarded job / a finished job (including failed ones) |

| Function | What it does |
|---|---|
| `worker.enqueue(job)` | Adds a job to the queue. Returns `True` if added, `False` if there is a job with the same key |
| `jobs.rebind(worker, ctx, run, write, on_drop=…, on_done=…)` | Replaces the functions the worker uses with those of the current generation and returns the worker |

- If `run` raises an exception, it is logged and the worker goes on to the next job
- When there are no jobs for a certain time, the thread ends automatically
- Keep the worker in `store` (the return value of `state.process_store`. [§5.4](state.md)), not in a local variable of `apply()`. `apply()` is called many times ([§3.5](lifecycle.md#35-wrappers-are-not-duplicated-on-re-injection-generation-management)), so creating a worker on each call adds threads
- Replace the functions with `jobs.rebind` at every `apply()`, and pass `on_drop` / `on_done` too. Otherwise the previous generation's functions remain
- Use the function `jobs.rebind(...)`, not the method `worker.rebind(...)`. The method of a worker created by an earlier version of the loader does not accept `on_drop` / `on_done`, and the whole `apply()` fails with `TypeError`
- A job already running is processed to the end with the previous generation's `run`. The new `run` is used from the next job

## 5.12 Waiting when a worker thread has terminated abnormally (`instantale_modloader.stalls`)

When one of the game's worker threads terminates with an exception, the game only writes a crash record, and the screen stays at the `…` waiting display and does not accept input (GAME.md [§2.12](../game/llm.md)).
The loader hooks `__main__.report_crash`, shows the reason on the screen, and ends the wait.
There is no function for MODs to call.

| Thread that terminated | What is done |
|---|---|
| LLM sending (`send_request_on_id` / `send_request_with_no_structure_on_id`) | Shows "Could not get the AI's response (name of the request): error", and ends the wait by making the waiting `send_request` raise an exception |
| An action (`execute` / `generate_npc_detail_and_ready`), and consuming an item (`consume_item`, 1.25.0) | Shows "Processing stopped partway: exception (the MOD it went through)", and ends the wait with `scripts.functions.finish_button_load(app)`. If a failed send was the cause, shows "This action was interrupted" |
| The narration at the start of a quest (`start_narration`, started by `QuestStartManager`) | Same as an action, except that only choices calling `QuestStartManager` (`受ける`, Accept) are kept (1.25.0). The protagonist has already been moved to the quest site at this point, and pressing `やめとく` (Decline) leads to a screen with no choices |
| World creation (`generate_world` / `check_violation_thread`) | Shows the reason in the text field of the world creation screen, and makes Generate (`生成する`) pressable again |
| Character creation (`generate_random_character` / `generate_look_thread` / `check_content_violation_async`) | Shows the reason in the portrait panel and makes the screen operable again (1.25.0. "The character creation screen" below) |
| Anything else (image generation and so on) | Only shows "Background processing stopped: …". If a failed send was the cause, nothing is shown beyond the message for the send |

- Every line in the story text starts with `［MOD ローダ］` (`[MOD Loader]` in English)
- "The MOD it went through" is the innermost MOD in the traceback
- Game state changed by the action is not rolled back and remains partially changed. The exception is the price of training (next section)
- When no choices are left, instead of "The choices were restored" the message tells the player to type an action or reload the save
- When an action terminates in the middle of an epilogue, the game returns to the play screen. The only button on the epilogue screen is `終わる` (End), and it cannot be pressed until the text has finished

### Scenes that cannot continue if interrupted (`stall_answers`)

When the following requests fail, the game becomes inoperable, or the player loses something on every retry.
`stall_answers` hooks these functions of `llm_manager` and returns a response with fixed text instead of `LLMRequestFailed`, so the action runs to the end (1.25.0).
The reason for the failure is shown in the story text as described in the row for sending.

| Function | If interrupted | The substitute response |
|---|---|---|
| `narrator_initial` (the narration at the start of a life) | There are no choices and no save yet, so the character is lost | Empty text |
| `narrator` (the narration of a move) | The move is done, but the choices from before the move remain | Empty text |
| `quest_battle_log_summarizer` / `quest_boss_battle_log_summarizer` (after a battle in a quest) | The battle is over and there are no choices to restore | The summary is the last 1200 characters of the battle log (`BATTLE_LOG_LIMIT`). The choice is "Move on" |
| `quest_summarizer` / `quest_summarizer_story` / `quest_summarizer_story_final` (the return) | The reward has already been paid, and it is paid again on every retry | "(names of the party) completed the quest "(quest name)"." |
| `conversation_resolver` (the end of a conversation) | A conversation that fails every time (such as a content refusal) cannot be ended | Only after two failures in a row with the same person (`RESOLVER_TRIES`): "Talked with (protagonist)." |

- The response is built with `model_construct` of the return type the game specified (`LLMRequestFailed.structure`)
- A hook a MOD applied to the same function still receives `LLMRequestFailed`. The hook of `stall_answers` is outside it
- The start of training (`TrainingStartManager`) pays the price before sending the request. The LLM decides the contents, so there is no substitute response; when it is interrupted, the money is set back to the amount before the payment

### The character creation screen (`stall_charamake`)

The creation screen (GAME.md [§2.35](../game/world-generation.md#235-character-creation-and-the-image-prompt-prefix)) has no story text field.
The reason is shown in the portrait panel and removed when the next generation starts (1.25.0).

| Thread | What is restored |
|---|---|
| `generate_random_character` (random creation) | The fields showing `…` go back to their previous text, and random creation and the portrait panel become pressable |
| `generate_look_thread` (the portrait) | The same |
| `check_content_violation_async` (the check after `人生を始める`, Begin Life) | `人生を始める` becomes pressable. The check is not treated as passed |

The previous text of a field is recorded by a hook on `StoryApp._update_loading_animation`, before it is overwritten with `…`.

### Behavior seen from MODs

- For a request whose send failed, `stalls.LLMRequestFailed` is raised to the caller. `llm.ask` catches this exception and returns None ([§5.3](llm.md#53-the-shared-llm-module-llm))
- 4xx errors (except 408 / 409 / 429) are no longer retried after 3 failures (`CLIENT_ERROR_TRIES`). With the game's own settings they would be resent about 30 times. The number of retries for 5xx, timeouts, and connection errors is not changed from the game's settings

To turn it OFF, set `settings/loader.json` to `{"stall_guard": false}` ([§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode). From the next injection).
The verification is in VERIFICATION.md [§3.92](../../verification/3.92.md), and the tests are `test_stalls.py` and `test_stall_recovery.py`.

### How a waiting call is ended

1. From the traceback of the terminated thread, get the frame of the send body (`send_request_on_id_main_body`), and write an object indicating failure (`stalls.FailedResponse`) into the `response_from_llm` cell of its closure
2. The waiting call reads this object as the LLM's response and gets a `TypeError`. The wrapper of the send functions (`llm.MANAGER_SEND_TARGETS`) replaces the `TypeError` with `LLMRequestFailed` and raises it
3. The calling `execute` terminates with this exception, and the wait ends as in the table above

| Design | Reason |
|---|---|
| Written only when the cell is empty, the request was not abandoned, and a wrapped call is waiting | So as not to affect a call that has already received its response, or one whose exception cannot be replaced |
| `LLMRequestFailed` is not raised on the main thread | Raising it would crash the game process |
| Calls are matched by the name of the request, and if several with the same name are waiting, the failure is recorded for all of them | The caller cannot be identified from the send thread. Recording it for only one would leave a wait behind if it was the wrong call. The recorded failure is referred to only when the call exits with an exception |
| On the world creation screen, the screen's own `finish_button_load()` is called first and the text is written afterwards | `add_text` raises an exception on that screen, so the text is written to its text field. Text written first would be overwritten |
| The wait is ended only when `is_button_enabled` is falsy | If the buttons are enabled, nothing is waiting |
| The hook on `should_give_up` checks at every request whether it has been applied | The send module is not imported until the first request |

<!-- ja-source: 0=da39a3ee5e 1=9df6ae10a0 2:5.5=0860cb2cd0 3:5.12=c0359e4801 4=0e2d55e344 5=b5939c8aab 6=198d2bc447 7=ba08f3cefd -->
