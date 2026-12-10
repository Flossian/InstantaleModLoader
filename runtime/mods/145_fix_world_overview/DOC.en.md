# `145_fix_world_overview`: Use the world overview you entered as it is

Fixes the overview you wrote when generating a world not becoming the world's setting as it is.

In the game without MODs, the overview you enter is passed only to the instruction text of the first request,
and what is saved is the text the LLM rewrote after reading it.
All later generation (the story, rumors, the 5 story quests, the facilities and NPCs of the 9 areas, and quests)
reads that rewrite, so the settings you wrote drop out and things you did not write get mixed in.
The quests and narration that appear while you play receive the same text, so the drift remains to the end.
For the path, see GAME.md §2.27.

This MOD returns the overview to the exact text you entered right after the first response comes back.
That is before the story is generated, so the story, the rumors and the story quests are all made from the world as you wrote it.

It returns only the one item, the overview; the geography description and the structure of the 3 layers and 9 areas
use what the LLM wrote (that part is built from the game's rule "early 3, middle 3, late 3", and
there is no substitute for the text you wrote).
If you generated with the overview left empty, it does nothing (there is nothing to return to).
It affects only worlds generated anew, and worlds already finished do not change.
It works the same way for worlds generated with the English display.

The world overview passed by `143_fix_random_character` (randomly created characters) and `144_fix_hardcoded_worldview` (adding the world overview to prompts) also becomes the text you wrote, if this MOD is installed.

The record is `out\world_overview.log`.
`world_data.json` is written out right after the replacement, so the result of reading it back and checking follows.

```
[...] overview replaced: generated 240 chars -> yours 168 chars
[...]     yours:     穏やかな海に浮かぶ小さな島々で、言葉を話す動物たちが…
[...]     generated: 霧に包まれた諸島で、人々は…
[...] OK the saved world_data['overview'] is what you wrote (168 chars)
```

The check runs only once right after generation, and not at saves during play.
For a world generated with the overview left empty, `nothing was replaced for this world` appears.

| Setting | Meaning |
|---|---|
| Keep the generated overview after your own text | Default OFF. If ON, the game's own text follows after the text you entered. Use this if you want a short overview to be fleshed out |

| Symptom | What to do |
|---|---|
| The overview is not as entered | Look at `out\world_overview.log`. If there is no `overview replaced:`, that world was generated with the overview left empty |
| `WARN the saved world_data['overview'] is not what was put in` | After the replacement, the game put in a different text. Please report with this line attached |
| Generation and quests became heavy | A long overview goes into every instruction text from then on (the game's rewrite is about 200 characters). Write a shorter overview, or reduce the load on the LLM side in other ways |
| You want to fix the overview of an existing world | This MOD works only at generation. For a finished world, edit `world_data.json` |

<!-- ja-source: 0=da39a3ee5e 1=6018cf6d08 -->
