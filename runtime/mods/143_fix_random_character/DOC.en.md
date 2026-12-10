# `143_fix_random_character`: Make randomly created characters fit the world setting, and vary how they are built

As the game has it, the random creation on the character creation screen does not look at the world's setting.
What reaches the generating AI is only a fixed sentence, `大人向けの無骨で無慈悲なダークファンタジーRPG` (a rugged, merciless dark fantasy RPG for adults), and the talent points,
so the prompt is the same in every world.
Even in a world with no swords or magic, a scarred mercenary who wanders battlefields tends to come out.
The following prompt that makes the English elements for the portrait does not receive the world either, so the portrait's attire is decided regardless of the world.
For talent points, the accumulated points are passed as they are, and drawn by the prompt's guidelines (30 for a decent adventurer, 150 for a legend), it lands on about the same score and age every time.

This MOD does the following two things.

**Pass the world setting**.
To the random creation prompt and the portrait element prompt, it adds the name, overview and situation of the world being made now, and the following instructions.

- Give the world's data priority over the genre in the role description at the beginning (such as dark fantasy)
- Make names, origins, occupations, attire and belongings things that could exist in that world
- Make skill names, elements and effects from that world's technology, tools and culture. Do not lean the elements toward fire, water, poison and dark
- Make traits from life, occupations and experiences in that world
- Do not use anything that contradicts the world overview (technology or magic the overview denies, creatures, tools and occupations that do not fit the world's atmosphere). What the overview does not mention may be supplemented naturally from the atmosphere of the overview (so that, in a world with a short overview that merely does not mention swords or magic, those are not avoided too)

When the world's data cannot be read (such as a world whose name differs from the folder name under `worlds\`), the world is not added.
`144_fix_hardcoded_worldview` does not remove the genre from prompts that have no world either, so random creation in that case is made with the game's default (dark fantasy) as it is.
- Choose the origin from the various statuses and occupations of the people living in that world, and do not fix it on mercenary or soldier
- Also put words that show the attire, technology level and race of that world into the portrait's English elements

**Vary how they are built**.
Each time you press the random creation button, it draws the following guidelines and adds them to the prompt.

- Talent points to use: drawn from the lower limit to the upper limit (default 10 to 150). If the accumulated points are fewer than the upper limit, up to the accumulated points
- Age: drawn from 20 to 50 years old, favoring the young (the average is about 30, and 40 or older is in the low teens of percent). By the game's rules, the younger you make a character, the more talent points are needed, so in a run that draws a young age, the talent points to use are raised to the point where that age can be reached (for age 20, roughly 132 points or more). If the accumulated points are insufficient, it redraws from an age that can be reached
- Ability scores: two of the six are made high and one the lowest

The screen is what actually counts the talent points, and the generating AI distributes according to the guideline. It does not always come out at exactly the guideline's score.

When you generate from the skill or trait slots on the creation screen (the skill and trait generation prompts), the same world, and "make skill names, elements and effects from the world's technology, tools and culture (do not lean elements toward fire, water, poison and dark)" and "make traits from life, occupations and experiences in the world", are added.

Removing `ダークファンタジーRPG` at the beginning of the prompt and `medieval` and the like in the image prefix is done by `144_fix_hardcoded_worldview`.

If `132_npc_variety` is also installed, a randomly created protagonist also gets seeds for hair, eyes, skin, build, clothing and background (this stops the same mold from continuing in the same world).

When you redraw the protagonist's portrait from the character sheet (`335_player_portrait_regenerate`), the world being played is also attached to the portrait element prompt.

With the English display, the same world, instructions and guidelines are added in English to the English prompt.

| Setting | Meaning |
| --- | --- |
| Pass the world to the dice, portrait-tag, skill and trait requests | Default on. The overview and situation are passed in full |
| Also pass the world situation | Default on. The "what is happening in the world now" from when the world was made. If OFF, only the name and the overview |
| Roll talent spending, age and abilities | Default on. If OFF, the score and age are left to the generating AI |
| Minimum talent spent by the dice | Default 10 |
| Maximum talent spent by the dice | Default 150. If fewer points are accumulated, up to that |
| Log what was done | Default on. `out\random_character.log` |

| Symptom | What to do |
| --- | --- |
| It does not fit the world | Does `[WORLD] … character` appear in `out\random_character.log` at the time you pressed the random creation button? If `[SKIP]`, the world's data cannot be read (such as a world whose name differs from the folder name under `worlds\`) |
| The score or age is off from the guideline | Compare `[BUILD]` (the guideline drawn) and `[COST]` (the remainder and age the screen counted) in the same log |
| Nothing appears | Is the hook applied in `random character: armed on` of `out\modloader.log`? |

<!-- ja-source: 0=da39a3ee5e 1=68a0a3e87a -->
