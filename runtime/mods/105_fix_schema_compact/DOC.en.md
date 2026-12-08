# `105_fix_schema_compact`: Compress the schema descriptions sent to the LLM

> Disabled because `127_llm_response_speed` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> 127 applies the same compression only for launches that share the context length (127's DOC.md).

Replaces the schema descriptions embedded in prompts with a compact skeleton notation.
When the game sends a `json_schema` (grammar), it also embeds the same schema in the prompt body as the repr of a dict.
The grammar enforces the structure, so boilerplate such as the `title` attached to every field can be dropped.
Types and values are kept in a form close to the JSON that is output.
Numeric ranges, item counts and descriptions are kept too.

    Before: {'$defs': {'Location': {'properties': {'name': {'title': 'Name', ...
    After:  Location = {"name": string, "kind": "shop"|"inn"}
            Area = {"name": string, "locations": Location[], "atomosphere": "tense"|"normal", "note"?: string|null}
            Trait = {"name": string, "severity": integer(-10..10)}
            StartBattle = {"type": "start_battle", "enemies": ("wolf"|"bandit")[1..3]}
            Skill = {"element": string /* e.g. "fire" */, ...}

It makes the same decision as COMPACT in the external proxy (InstantaleLLMProxy), but inside the process.
In version 2 the output format moved away from the proxy's list notation, so the same schema no longer produces the same text.
Even if both run at once, whichever compresses first removes the marker (`{'$defs':` and so on), so the other does nothing.

## Do not trim types and values (version 2)

If you remove types and null, the range the grammar allows stays the same, but for some fields the model chooses differently within that range.
When the player says "I'd like to hire you" in a conversation, there are more turns in which the other party agrees in words but the reply is not treated as a hiring reply, and `Hire (40G)` (`雇う（40G）`) does not appear.
For that reason values and types are written in JSON form.

Numeric ranges (`minimum` / `maximum`), item counts (`minItems` / `maxItems`), `description` and `example` are kept too.
The grammar constrains ranges and counts, but if the text does not show them, the model's choices may change in the same way.
`description` is where MODs add guidance (such as how `342_` chooses an effect), and with a local LLM this text is the only way the guidance arrives.

## Do not touch short schemas (version 2)

Schemas shorter than 2,000 characters are sent as originally written.
The conversation-flow schema (650 to 1,134 characters) falls in this group, so the hiring reply is requested with the same text as when nothing is compressed.

Even with the skeleton, the hiring reply was accepted less often in scenes where the player persuades a reluctant party.
It dropped the same way when only the notation was changed without removing anything, so the cause is the difference in notation.
In scenes where the player simply says "I'd like to hire you", there is no difference.
Shrinking short schemas gains little (6% of the total reduction), and many of the requests are ones whose answers drive the game, such as conversations and summaries.
The reduction went from 73% to 62% (VERIFICATION_LOG.md §2.3).

## Where it hooks

A single point: `LlamaCppClient.chat(model, messages, format=...)`.
It compresses messages only when `format` is a dict.
A generic specification such as `"json"` does not enforce anything per field, so removing the descriptions would remove the clues.

It does not hook `_post_with_model_loading_retry` (the point where the payload has both `prompt` and `json_schema`), which is the same position the proxy uses.
`chat` is upstream and compresses first, so no marker is left; across 2,803 requests in the real game, the payload-side hook fired 0 times (VERIFICATION_LOG.md §2.3).
Whether `chat` could be hooked is shown by `schema compact: armed on chat` in `bootstrap.log`.

## Trade-offs

- Only the first schema found is compressed.
  There are 0 messages containing a second one in the real data
- Definitions inside `$defs` that state no type at all (such as ones with only a `title`) produce no line.
  A definition without `properties`, such as a bare Enum class, becomes one line with each selectable value, in the form `Kind = "shop"|"inn"`
- `default` is not kept.
  In the real data every such value is `None`, and the optional mark `?` with `|null` is enough
- Nothing is done when the replacement would be longer, or when the schema is shorter than 2,000 characters

## Does not work with the cloud (API key)

It is not put on `llm.wrap_outgoing` (the provider-independent API).
Whether compression is allowed is decided by the presence of `format`, which exists only on the llama.cpp path.
With the cloud, the schema text is not embedded in the prompt, so there is nothing to compress.
Gemini adds it inside `send_request`, which is outside the boundary, and OpenAI / Claude leave it to the API side, so nothing is embedded at all (GAME.md §2.12).

## Verification

Version 1 was verified both offline on 12,067 real requests and in the real game.
There were 0 false hits and 0 omissions, and the reduction was 72 to 73% (VERIFICATION_LOG.md §2.3).
For version 2, of 3,918 real requests, 2,160 of 2,000 characters or more were compressed, with 0 parse failures and 0 double compressions.
In 13 recorded hiring conversations, the text sent is identical to the uncompressed case.
`tools/tests/test_schema_compact.py` tests the skeleton form, idempotence, the unprocessed case and the length floor against the same samples.

<!-- ja-source: 0=da39a3ee5e 1=b50775abc8 2=007e8279b5 3=3119e6a126 4=d2fc7e4056 5=9e00498a59 6=affba975b4 7=1c0e076f90 -->
