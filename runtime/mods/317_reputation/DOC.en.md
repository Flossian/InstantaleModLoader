# `317_reputation`: Reputation and epithets

It builds a per-land reputation from the player's deeds and passes it to the NPCs who talk with them.
People meeting you for the first time start from "I've heard about you".
When your name rises in one land, you get a local name there, and when reputations form in several lands, you come to be called by a single epithet for the whole world.

```text
[Reputation of <player name> at Sunlit Fort]
Well known as the one who drove off the bandit gang.
In this land, they call you "<local name>".
Regardless of land, you are known by the epithet "<epithet>".
This is a rumor spread in this land, and you have heard it too.
Whether you like or dislike <player name> is decided by your own personality.
```

The material is what the game itself already writes (the deeds in `area_history`, the lawfulness,
completed quests, story quests, arena record, and days stayed).
The only thing this MOD newly records is the running total of notoriety (see "Fame and notoriety" below).
At every load, move, and day advance, it checks all lands where a reputation forms, and only for lands whose material changed, it runs the LLM once each in a separate thread to compile the reputation text.
It does not wait for you to arrive in that land, so the reputation and local name of each land are ready when the save is loaded (the first time a well-played world is loaded, the LLM is called as many times as there are lands where a reputation forms).
Inside the conversation hook it only injects the already compiled string, so conversations do not slow down.
Nothing is written to the save, and the compiled text is placed in `state\reputation\`.

## Reputation is per land, the epithet is one per world

- A reputation forms only in a land where "deeds + completed quests + fulfilled story quests + arena wins total at least 2 (default)" or where you are "wanted".
  In a land where you have done nothing, nothing is injected (the same behavior as the game without this MOD)
- What is injected is only information the NPC "knows", and likes and dislikes are not written
  (the direction of goodwill or hostility is decided by the NPC's personality. This avoids repeating the bug `125_` fixed)
- The local name is made together with the reputation once the land's fame plus notoriety reaches 300 (default). It is passed only to conversations in that land
- The epithet is given once fame plus notoriety reaches 500 (default) and reputations have formed in 2 or more lands.
  Until then, only the land's reputation is passed
- For both the local name and the epithet, the current name is passed in the prompt, so the same name continues unless there is material to overturn it
- The epithet is made from the reputation texts of the lands, and is remade only on a qualitative change (lands with a reputation increasing or decreasing, the wanted status flipping,
  or the deeds doubling)
- The epithet appears on the character sheet of `121_ui_character_sheet` (continuing the level line).
  You can redraw it with the redraw button on the right (it is remade excluding the current name)

## Fame and notoriety

Having a name spread across lands after just clearing a few vermin-extermination quests in the starting village would be too quick.
So the local name and the epithet are given only after fame and notoriety, counted by the weight of deeds rather than their number, have been reached.

| What adds | How it is counted |
| --- | --- |
| Cleared quests | Per quest, difficulty squared / 25. 25 for a difficulty-25 quest, 100 for 50, and a starting-village quest (difficulty 1 to 5) is less than 1 each |
| Deeds without a quest | Roads opened, town incidents, and so on. Counted the same way, using the median difficulty of that land's quests |
| Fulfilled story quests | Twice the same count |
| Arena wins | 1/4 of the same count, based on the rank of the defeated opponent. The rank is capped at 70 (the arena's rank is on the same scale as quest difficulty) |
| Notoriety | The running total of how much the bounty got heavier, plus rumors of your crimes. Counted separately from fame |

- Because it is squared, stacking many light quests barely adds anything, and heavier quests count much more
- The default 500 for the epithet is reached around the middle of the main story. The default 300 for the local name corresponds to 12 quests in a mid-game town, or 2 quests in a late-game town (difficulty 60), and is not reached by quests in an early-game town
- The arena is a one-fight battle, so one win counts as 1/4 of a quest of the same rank. The opponents' rank keeps rising with each win, but anything above rank 70 (a mighty figure who leaves a name in history) is counted as 70, so the fame from one win stops at 49
- Notoriety is added by the amount each time the wanted weight (the part where the lawfulness falls below 0) increases.
  It does not decrease even if the bounty gets lighter through the statute of limitations, fines, or amnesty. If it gets heavier again, that is added again
- If you finish an underworld job of `336_crime_overhaul` with the evidence covered up, you are not wanted, but it may become a rumor. If it does, half of the lawfulness you avoided losing becomes notoriety (5 for smuggling, 15 for assassination). It also becomes material for that land's reputation, as a rumor without proof
- Fame is recounted from the game's records every time. Only notoriety leaves no history in the game, so this MOD looks at it at each check and accumulates it.
  Crimes from before installing it, and crimes during the time this MOD was OFF, are counted from the wanted weight at the time it was turned on
- The deed of a cleared quest is the same event as the quest, so it is not counted twice
- Epithets that were given before the threshold was reached (up to version 5) are not shown. When it is reached, a new one is given without inheriting the previous name

## The Reputation screen

Opening `Reputation` (`評判`) from the list of MOD buttons at the lower left of the screen shows the following.

- Top frame: the epithet (or the conditions to get one if you have none yet), the fame + notoriety gauge, and the number of lands where a reputation forms
- The lower "Reputation by land" frame: a card per land (in descending order of fame + notoriety). The land's name and local name, fame, notoriety, lawfulness, and that land's reputation text
- To the right of the epithet and the cards of lands with a local name, a regenerate button (the same dice icon as the character sheet's redraw).
  It excludes the current name and gives a new one; when finished, the screen reopens and shows the new name. While it is being redone, the dice icon is dimmed and cannot be pressed.
  Regenerating a land's local name redoes only the local name and does not change the reputation text (only for a land whose deeds increased after the previous compilation, the reputation text is also remade)

Fame and notoriety are recounted the moment it opens, so the numbers shown are the values at that time.
When a compilation finishes while it is open, the screen also reopens and shows the new reputation.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Affect conversations | ON | In the five conversation functions, adds the reputation to the profile of the copy of the conversation partner |
| Affect narration | OFF | Adds the reputation to the player_profile passed to the narrator |
| Use epithets | ON | When OFF, no epithet is given. Compilation of epithets also stops |
| Fame + notoriety needed for an epithet | 500 | If the total of fame and notoriety is below this, no epithet is given |
| Lands needed for an epithet | 2 | If fewer lands have a reputation than this, none is given even if fame is sufficient |
| Use local names | ON | When OFF, no local name is given |
| Fame + notoriety in one land for a local name | 300 | A local name is given when the sum of that land's fame and notoriety is at least this |
| Epithet length cap (characters) | 8 | Also used for local names. A name that exceeds it is discarded, not truncated, and the previous name is kept |
| Randomize epithet length | ON | At each compilation, a target length drawn from 3 to the cap is put in the prompt |
| Deeds needed before a reputation forms | 2 | Nothing is injected in a land that falls short. A land where you are wanted counts regardless of the number |
| Length of the injection | Brief | Brief = 1 sentence, 120 characters / Detailed = 3 sentences, 300 characters. Only the text put into conversations is cut by character count; the Reputation screen shows the full text. The prompt carries the full text every time, so the shorter is safer |
| Log the shape of the material | ON | Once per launch, the shape of the material is output to `out\reputation.log` |

## When the epithet is remade

The epithet is a rumor that has become attached to a person, so it would be a problem if it changed every time a deed was added.
After fame is reached, only these three qualitative changes cause a remake, and each is counted from material that already exists.

| Trigger | Meaning |
| --- | --- |
| Lands with a reputation increased or decreased | The range the rumor reaches changed. It also picks up lands dropped by clearing a bounty at the office |
| The wanted status flipped (`lawfulness` crosses 0) | A reversal between good and evil. The foremost thing that overturns the image of a person |
| The total of the deeds across all lands doubled from the last compilation | The time when "Novice so-and-so" gets stale. Since it doubles each time, it moves less the later in the game |

In addition, the prompt is given the current name and bound with "if you are not clearly overturning it, return the same name".
It is a two-step arrangement that limits the count by trigger and the result by instruction,
so even when a milestone comes, the name is kept if the image of the person has not changed.
The local name is requested together each time that land's reputation is remade, and the current name is passed likewise, with keeping it as the default.

## Overlap between the material and the prompt

The game itself passes `area_achievements` (deeds done in that land) into conversations
(`GAME.md` §2.24). If the material were summarized again as is, the same facts would appear twice in different wording,
so the compilation prompt is bound with "do not rearrange the events", and the injection is limited to 1 sentence of 120 characters by default.
The prompt is sent in full every time (measured at 2,206 characters at the start of a conversation when `311_` is used together),
so the longer it is, the more it pushes out other content.

## Shape of the saved file (shared with `121_`)

The compiled text goes into `state\reputation\<world name>x<protagonist name>.json` (version 4).
Both the reputation and the epithet are built from the protagonist's deeds, so if you recreate the protagonist in the same world, the new protagonist starts with no reputation.
They are not carried over even when you recreate one with the same name (the previous protagonist's data moves to `state\_retired\`).
A `<world name>.json` up to version 3 is moved as belonging to the protagonist who next plays that world.
If the world has also been played with a different protagonist, whose it is cannot be told, so it is not moved.
`121_ui_character_sheet`, which shows the epithet on the character sheet, reads this file
(MODs are not supposed to import each other, so only the file connects them. `TECH.md` §3.2.3).
The keys and order are an agreement across MODs, so they are fixed on the assumption that a reader exists.

```json
{"areas": {"7": {"area": "7", "name": "<area name>", "day": 120,
                 "updated": "<time written. YYYY-MM-DD HH:MM:SS>",
                 "reputation": "<compiled reputation text>",
                 "nickname": "<local name>",
                 "fingerprint": "<fingerprint of the material. 16 hex digits>"}},
 "epithet": {"epithet": "<epithet>",
             "description": "<the event the name came from>",
             "day": 120, "updated": "<time written>",
             "mark": {"qualifying": ["3", "7"], "wanted": [], "deeds": 6, "fame": 560}},
 "fame": {"total": 530, "notoriety": 30, "threshold": 500, "lands": 2, "min_lands": 2,
          "eligible": true, "land_threshold": 300,
          "areas": {"3": {"fame": 440, "notoriety": 30, "standing": true},
                    "7": {"fame": 90, "notoriety": 0, "standing": true}}},
 "notoriety": {"3": {"total": 30, "last": 10}}}
```

- `description` is the text of the event the epithet came from. It appears under the epithet on the Reputation screen.
  It is made together with the epithet, and the same text remains until the name changes or is regenerated
- `nickname` exists only for lands that crossed the local-name threshold. An empty string means "requested but no name was given"
- `fingerprint` / `mark` are values used to decide whether to compile again. If you delete them by hand, they are remade at the next check.
  `mark.fame` is fame + notoriety
- `fame` is a copy of the fame and notoriety recounted at each check (version 6). `areas` holds lands where fame or notoriety is not 0 and lands where a reputation forms (`standing`).
  The character sheet does not show the epithet while `eligible` is false.
  A file without `fame` (up to version 5) gets it added by the check right after it is read
- `notoriety` holds the accumulated notoriety (`total`) and the wanted weight seen at the previous check (`last`). A land where rumors of a crime have spread also has the count per deed (`rumors`).
  This field alone cannot be rebuilt from the game's records. If you delete it, notoriety is recounted from the current wanted weight
- The redraw button on the character sheet writes `<world name>x<protagonist name>.reroll.json`, and this MOD deletes it at the next check
  (it only looks at whether it exists and does not read the contents)
- If you turn this MOD OFF, the epithet on the character sheet also disappears (`121_` adds nothing if the file does not exist)

## Troubleshooting

| Symptom | Where to look |
| --- | --- |
| No reputation appears | `out\reputation.log`. If it says `素材が薄いので評判を立てない` (the material is thin, so no reputation is formed), the number of deeds is below the default (it forms if you just keep playing). If it says `評判はまだ無い` (no reputation yet), compilation has not run yet (compilation runs on load, move, and day advance) |
| No epithet or local name is given | First look at fame, notoriety, and the number of lands with a reputation on the Reputation screen. If the threshold has not been reached, this is by design (it is given if you just keep playing). If it has been reached, look at the `二つ名:` (epithet) and `呼び名:` (local name) lines in the same log. If `読めなかった` (could not read) continues, the LLM is not returning JSON. If the material is complete, it is redrawn at the next check |
| The epithet or local name does not change | By design (it is remade only on a qualitative change, and kept if there is no material to overturn it). To change it, use the regenerate button on the Reputation screen (for the epithet, the redraw button on the character sheet works too) |
| It becomes the same name even after redrawing | The same reputation tends to produce the same associations. Press again, or change the cap or "Randomize epithet length" and it will scatter |
| Conversations feel heavier | This MOD does not call the LLM during conversations. Compilation runs in a separate thread, and the prompt and response remain in `mod_reputation_compile` / `mod_reputation_epithet` under `output_data\` |

<!-- ja-source: 0=da39a3ee5e 1=ee3dace6c0 2=f143493d39 3=e7e8dbb80c 4=1344c46a43 5=4e19961814 6=ba548d441f 7=0b31cb36c9 8=83b5e4d88f 9=0c659f8482 -->
