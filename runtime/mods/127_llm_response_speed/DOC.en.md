# `127_llm_response_speed`: Make local LLM responses faster

Speeds up responses when you play with a local LLM (llama.cpp).
The default settings are fine.

The game launches `llama-server` in a form where "4 slots share one KV".
In practice, though, it almost never runs in parallel (in measurements, 94% of requests are sequential).
This MOD relaunches it with a dedicated single slot.
The context length stays the same while the amount of KV allocated shrinks, and it becomes faster by that much.

How well it works depends on the model and the environment.

| Model | Plenty of VRAM | VRAM is tight |
| --- | --- | --- |
| gemma family (with SWA) | Generation +3 to 11% | Even larger (up to +40% in measurements) |
| Models without SWA | No change (and no harm) | KV shrinks, so headroom appears |

The longer the generation, and the longer a conversation goes on, the larger the gain.

It matters most in environments where VRAM is tight.
What overflows is pushed out to shared memory by Windows,
so there is no error, only an "abnormally slow" state.
If KV shrinks, it does not overflow in the first place.

It does nothing when you play with the cloud (API key).

The launch arguments llama-server accepts differ by version.
Even if the game's update replaces llama-server, only the ones that the server being launched accepts are passed.

## Use MTP (even faster)

MTP (multi-token prediction) is a mechanism that predicts the next several words at once to speed up text generation.
With a model that can use MTP, generation becomes considerably faster.
This MOD looks at the model and decides whether it can be used, so you do not need to do anything.
You can also turn it off with the `Use MTP automatically` setting (`MTP を自動で使う`).

Models with built-in MTP (such as Qwen3.8-27B) are used as they are.
With Qwen3.8-27B, generation became about 1.7 times faster and used about 1.1GB of extra VRAM (values measured outside the game, at the same temperature as the game).

A model without built-in MTP can use it if you place an MTP .gguf that matches the model.
MTP .gguf files are distributed as files separate from the model.
With the Gemma 4 26B A4B family (Gemma 4 itself and models tuned from it), battle text generation became about 1.5 times faster (measured the same way).

To use it, just put the MTP .gguf in the `mtp` folder inside the model folder.
You do not need to change the name (whether it matches is decided from the contents of the file).

```
runtime\models\llama_cpp\<model>.gguf
runtime\models\llama_cpp\mtp\mtp-gemma-4-26B-A4B-it.gguf
```

If there is an MTP .gguf that matches the model being launched, it is used automatically, and if none matches, it is not used.
MTP .gguf files for several models can be lined up in the same `mtp` folder.
If you put an MTP .gguf directly in `llama_cpp`, it is listed in the game's model list, so put it in `mtp`.
The MTP .gguf for Gemma 4 26B A4B is in unsloth's `gemma-4-26B-A4B-it-qat-GGUF`.
It uses about 300MB of extra VRAM.
With models that have built-in MTP, the files in the `mtp` folder are not used (adding the separately distributed MTP .gguf for Qwen3.8 made it slower instead).

If it could not launch because of a shortage, remove MTP and launch again.
Whether it was used can be seen from the `MTP` line in `out\llm_speed.log`.

When MTP is used, ngram-mod is used together with it.
It is a mechanism that predicts the continuation using phrases that appeared in the prompt and in the text written so far.
Battle text generation becomes about 5% faster still than with MTP alone.
VRAM does not increase.

> It takes effect from the next time the server starts.
> The arguments of a `llama-server` that is already running cannot be changed.
> Launch the game after injecting, or reopen the LLM in the game.
> Whether it worked can be seen from `[REWRITE]` appearing in `out\llm_speed.log`.

## When slots are shared, shrink the schema descriptions

The game also writes the description of the output shape (schema) in the text it sends to the LLM.
In a launch that shares slots (`Number of slots` is 0), when two requests run at the same time they split the context length, and it can run short.
Only then, this description is shrunk to a short notation so that it fits in the context length more easily.
With the default dedicated single slot, each request can use the whole context length, so it is sent as the game's own text without shrinking.
`105_fix_schema_compact` was merged into this MOD.

Whether it was shrunk can be seen from the `[COMPACT]` line in `out\llm_speed.log`.

## When you want to widen the context length (for advanced users)

If the prompt exceeds the context length (default 16384 tokens, roughly 30,000 characters in Japanese), the server rejects it, and the game stays stuck with `Retry Request` (`リクエストを再実行`) shown.
Retrying only resends the same text, so it stops at the same place.
Even in the records of a world played for a long time, the prompt was at most about 60% of the context length (the game summarizes character records starting with the oldest, so they do not grow without limit).
It cannot be changed from the game's settings screen (the game removes only `--ctx-size`).

Raising `Context window per request (tokens)` (`1リクエストが使えるトークン`) widens the context length.
Even so, we recommend leaving it at the default 0.
It uses extra VRAM in proportion to the context length,
and if it runs short you get the "abnormally slow" state described above.
The amount needed changes with the structure of the model, so do not raise it by guesswork.

To raise it, run `tools\llm_ctx_probe.bat`.
If you run it with the game closed,
it tries candidates in order and gives the largest value that is safe to use on that machine.
It takes a few minutes.

| Setting | Meaning |
| --- | --- |
| Number of slots | Default 1 (the core of this MOD). There is almost no reason to change it. With 0, it returns to the shared 4 slots, the same as the game without MODs. With 2 or more, it uses extra VRAM to keep the context length, and is heavier than the default |
| Context window per request (tokens) | Default 0 (the game's value is left untouched). When raising it, use the value `llm_ctx_probe.bat` gives |
| Use MTP automatically | Default ON. Does nothing when the model has no built-in MTP and no matching MTP .gguf is in the `mtp` folder |
| MTP draft tokens per step | Default 4 (the recommendation of the source of the MTP .gguf) |
| Stack ngram-mod on MTP | Default ON. Does nothing when MTP is not used |
| Observe only | Default OFF. If ON, it only records the actual launch arguments and changes nothing |

<!-- ja-source: 0=da39a3ee5e 1=f5378b616c 2=88c420fb90 3=5d342270a6 4=10646f91ff -->
