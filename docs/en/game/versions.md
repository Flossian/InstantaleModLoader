# Update history, and differences by launch timing and LLM backend

## 1.5 Game update history

Only Epic's `AppVersion` changes with each update; `game_version` has stayed at `014` since main_023.
`python310.dll` has not changed, so the injection mechanism is unaffected.

| Version | Changes that matter to MOD authors | MODs affected |
| --- | --- | --- |
| main_023 | Freely generated facilities ([§2.21](facility.md)), `scripts.save_codec`, Steam authentication and equipment upgrade were added. `crash_log.txt` was deleted | None |
| main_024 | Two gambling games (High-Low / Russian roulette) were added, and startup time became shorter | The game incorporated the same fixes as MODs (§1.6) |
| main_025 | The initial level of a new character was corrected from 60 to 1 (`InstantaleApp.start_game`) | `123_` is no longer needed (VERIFICATION_LOG.md [§2.36](../../verification/2.36.md)) |
| main_026 (2026-10-14) | See the table below | `127_` was fixed (VERIFICATION.md [§3.100](../../verification/3.100.md)) |

Changes in main_026:

| Change | Details |
| --- | --- |
| Hire negotiation | Moved to `ConversationPhaseManager.resolve_employment`. Only `__init__` is left in `ConversationEmployManager` / `EmployEndManager` |
| Send functions | Now a separate function per LLM module (`llm_manager` and others), recreated each time the player presses Start ([§2.12](llm.md)). `model=None` was added before the argument `max_tokens` |
| Optional arguments added | `area_difficulty=` in the `master_ai_facilitator` family, `reply_only=` in `conversation_facilitator` and others. Wrappers should take `*args` / `**kwargs` |
| Additions | Companion growth (`award_companion_growth`), world bulk generation (`scripts.llm.batch_worker`), Russian (`scripts.llm.output_language`), the LLM provider Jev (`scripts.jev`) |
| Bundled llama-server | Updated from b7054 to b10642. `--checkpoint-every-n-tokens` was removed, and llama-server does not start if it is specified |

Compare added and removed functions with the lists in `recon_history/` ([§1.1](recon.md#11-the-recon-lists-outrecon)).
Unless both lists were taken after a similar amount of play, functions not yet imported look as if they had been removed.

## 1.6 Overlap between official fixes and MODs

A MOD whose fix the game has incorporated is disabled with `superseded` in `mod.json`.
The MOD is not deleted, so that a regression in the game can be detected (TECH.md [§3.2](../tech/load-order.md#32-application-order)).

| MOD | What it fixed | Version that incorporated it |
| --- | --- | --- |
| `102_` | Duplicated prompts | main_023 |
| `101_` | `KeyError` when calculating the hire price of an NPC above difficulty 76 | main_024 |
| `103_` | Entries of `quest_event_log` increasing without limit | main_024 |
| `106_` | The original song not resuming after battle | main_024 |
| `110_` | Character names that cannot be used in a path ([§2.15](world-save.md#215-a-character-name-is-used-unchanged-in-a-file-path)) | main_024 |
| `123_` | New characters starting at level 60 | main_025 |

`108_` was disabled with no way to check whether its fix was incorporated (VERIFICATION.md [§3.8.1](../../verification/3.8.md)).
The only grounds for disabling `106_` are that the symptom does not appear and that the MOD's fix is not executed.
For `107_`, only the fix for `in_battle` became unnecessary in main_024; the fix for fleeing the colosseum is still needed ([§2.10](battle.md)).

### Checking whether a fix was incorporated

The absence of the symptom alone does not tell you whether the game or the MOD fixed it.

- Check that MOD's log. Perform the operation that caused the symptom; if there are 0 records of a fix and no symptom, the game has fixed it
- Zero records prove nothing if you did not perform the operation. Some symptoms, like that of `103_`, appear only after advancing quests several times
- For a bug you cannot reproduce on purpose, call the original function by brute force (with each argument value in turn) and record the results ([§3](recon.md#3-investigation-methods))
- Always disable a MOD that rewrites values stored in the save once the game is fixed. One that only clamps or only detects does no harm if kept

## 1.7 How application progresses when injecting right after launch

If you inject before the game has finished importing its modules, the loader defers the targets it cannot resolve and reapplies the MODs each time targets appear.
A small `patches:` count partway through does not necessarily mean that a game update broke compatibility.

| Time since injection | State (VERIFICATION.md [§3.170](../../verification/3.170.md)) |
| --- | --- |
| 0 seconds | `__main__` is still being initialized. Several hundred targets are deferred |
| About 8 seconds | Only a few are deferred, waiting for the image generation modules to be imported |
| About 20 seconds | Everything is applied |

- `boot complete: N/N mod(s) applied` counts the MODs whose `apply()` raised no exception. For the number actually hooked, see `patches: N applied on M target(s)` on the next line
- Re-injection does not apply the wrappers twice (the log shows `replacing a previous patch layer`)
- A function in `__main__` may not be defined yet at the first `apply()`. A MOD that refers to one directly waits until it is defined (for an example implementation, see `001_`)

## 1.8 Hooks that are not applied with a cloud LLM

Requests to a cloud LLM go through `request_llm_inference_*` and not through `LlamaCppClient` ([§2.12](llm.md)).
A prompt rewrite that hooks only `LlamaCppClient` is not applied with a cloud LLM.

- For rewrites, use the loader's `prompts` or `llm.wrap_outgoing`. Both are applied to local and cloud LLMs (TECH.md [§5.18](../tech/prompts.md) / TECH.md [§5.3](../tech/llm.md#53-the-shared-llm-module-llm))
- With a cloud LLM, only the `messages` passed to the send function can be accessed. The schema text and the output-language instruction added inside the send function cannot be accessed
- Paths added by game updates that have not been checked are listed in VERIFICATION.md [§3.74](../../verification/3.74.md)

<!-- ja-source: 0=da39a3ee5e 1=55b91bd7f0 2:1.5=a3039f0b0c 3:1.6=3397dd6170 4=50d859ae72 5:1.7=8548546195 6:1.8=e76fb3186d -->
