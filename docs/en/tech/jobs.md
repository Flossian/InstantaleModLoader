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
| An action (`execute` / `generate_npc_detail_and_ready`) | Shows "Processing stopped partway: exception (the MOD it went through)", and ends the wait with `scripts.functions.finish_button_load(app)`. If a failed send was the cause, shows "This action was interrupted" |
| The narration at the start of a quest (`start_narration`, started by `QuestStartManager`) | Same as an action, except that only choices calling `QuestStartManager` (`受ける`, Accept) are kept (1.25.0). The protagonist has already been moved to the quest site at this point, and pressing `やめとく` (Decline) leads to a screen with no choices |
| World creation (`generate_world` / `check_violation_thread`) | Shows the reason in the text field of the world creation screen, and makes Generate (`生成する`) pressable again |
| Anything else (image generation and so on) | Only shows "Background processing stopped: …". If a failed send was the cause, nothing is shown beyond the message for the send |

- Every line in the story text starts with `［MOD ローダ］` (`[MOD Loader]` in English)
- "The MOD it went through" is the innermost MOD in the traceback
- Game state changed by the action is not rolled back and remains partially changed

### Behavior seen from MODs

- For a request whose send failed, `stalls.LLMRequestFailed` is raised to the caller. `llm.ask` catches this exception and returns None ([§5.3](llm.md#53-the-shared-llm-module-llm))
- 4xx errors (except 408 / 409 / 429) are no longer retried after 3 failures (`CLIENT_ERROR_TRIES`). With the game's own settings they would be resent about 30 times. The number of retries for 5xx, timeouts, and connection errors is not changed from the game's settings

To turn it OFF, set `settings/loader.json` to `{"stall_guard": false}` ([§3.2.5](load-order.md#325-mods-that-are-normally-not-loaded-debug-mode). From the next injection).
The verification is in VERIFICATION.md [§3.92](../../verification/3.92.md), and the test is `test_stalls.py`.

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

<!-- ja-source: 0=da39a3ee5e 1=9df6ae10a0 2:5.5=0860cb2cd0 3:5.12=d144dd5341 4=0b5561fee6 5=ba08f3cefd -->
