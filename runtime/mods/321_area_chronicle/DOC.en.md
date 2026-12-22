# `321_area_chronicle`: Update the area's situation (the guide text changes when a quest is cleared)

When you clear a quest, that land's guide text changes.
If you clear a quest that lifts the fog from a marsh, the description of the fog disappears from the guide text from then on,
and conversations and quest generation read the "actually changed land".

The game without this MOD also has a recording mechanism.
Each time a quest is cleared, a 1 to 2 sentence summary goes into `achievements` of `area_history`,
and even changes in the land's state are written at the granularity of "the marsh fog has cleared".
The full text is also included in the conversation prompt every time.
Even so, the number of times an NPC mentioned it on their own was 0/775 (`GAME.md` §2.24).
So this MOD rewrites the original text of the land's description (`Area.descriptions`)
that readers read every time.

```text
Quest cleared -> new deeds + current guide text -> the LLM rewrites it (separate thread)
              "Weave in the change. Do not change the land's identity. Keep the length"
           -> replace the running Area.descriptions
           -> state\area_chronicle\<world name x protagonist name>.json (reapplied at load)
```

There are two `descriptions`, and replacing them reaches all readers at once.

| What | Where it is rendered |
| --- | --- |
| `overview` (1 sentence) | Included character-for-character every time in the `【土地情報】` (land info) of conversations |
| `facilities` (several sentences) | Included in the four managers for quest generation and summarization |

## The compilation input is "only new deeds"

Only the deeds that increased after the record (`done`) are passed.
Old deeds have already been woven into the text by earlier compilations,
so passing everything every time would apply the same change many times.
When many have increased at once, it is narrowed to the most recent count (a setting), and the narrowing is written to the log.

Even if you exit the game without compilation running, nothing rolls back.
`done` has not advanced, so it recovers at the next check on arrival, day passing, or clear.

There are conditions for accepting a rewrite. An empty field and a text longer than twice the original length
(with a minimum of 100 characters for the overview and 300 characters for the facilities as the lower bound) are discarded,
and the previous text is kept. The full guide text is included in the prompt every time,
so if the text grew at every compilation, the prompt would bloat.

## Nothing is written to the save or to world_data.json

The game rewrites `world_data.json` at every save during play.
Guide text that gets into it carries over to the next protagonist started in the same world, so this MOD does not write to it.
The runtime dict may be shared with the side that is written out to `world_data.json`,
so rather than rewriting its contents, it makes a new dict and replaces the whole attribute.

The replacement does not remain in the save, so when you load, the guide text returns to the original.
The part that returned is reapplied from `state\` at load,
so from the player's side it looks continuous. The advantages are the same two as `318_`.

- If you remove the MOD, the world stays as it was. You need not do anything to remove it
- If something goes wrong, delete `state\area_chronicle\<world name x protagonist name>.json`, and
  that protagonist's guide text returns to the original (the record of deeds belongs to the game, so it is not deleted)

The record is kept per protagonist. If you recreate the protagonist in the same world, the guide text starts from the original text, and
only that protagonist's deeds are woven in.
A record made by an earlier version with only the world name (`<world name>.json`) is moved, when found, as belonging to the protagonist currently playing, and the original file is deleted.
If that world has a record of another protagonist's playthrough, it might have been that protagonist's record, so it is not moved (`TECH.md` §5.4).

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Deeds handed to one compilation | 5 | The cap when many not-yet-woven deeds are found at once |
| Allow mentions in the opening line | OFF | A supporting measure that adds one line to the copy's profile only for the first line of a conversation. It is added only in lands that have a chronicle |
| The line added to the opening | The disclaimer text above | If emptied, nothing is added |
| Log the runtime shape | ON | Writes the keys and lengths of `Area.descriptions` to the log only once per launch |

The first-line addition is OFF by default so that the default is the behavior without this MOD, and
so as to first measure whether mentions increase with only the guide text replacement (the baseline before intervention is 0/775).

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| The guide text does not change | `out\area_chronicle.log`. After a clear, `編纂を予約:` (compilation reserved) and `編纂できた:` (compilation done) appear as a pair. If `新しい功績が現れなかった` (no new deed appeared), it was not in time for the game's summary wait (it recovers at the next arrival or day passing) |
| The changed text returned at load | `load: 周回 … を当て直した` (load: reapplied playthrough ...) in the same log. If it does not appear, there is no record in `state\area_chronicle\` |
| The rewrite is poor | The prompt and the response remain as they are in `output_data\<world>\<PC>\mod_area_chronicle\`. Look here to see whether it is just rearranging the events |
| The replacement itself has no effect | The `descriptions:` line in the log. If a non-dict form appears, the replacement is not possible in this version of the game |

<!-- ja-source: 0=da39a3ee5e 1=8b91e17384 2=1fbe1758c0 3=9154eea356 4=a0372eba9c 5=76242d5707 -->
