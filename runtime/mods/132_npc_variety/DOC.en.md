# `132_npc_variety`: NPC variety

NPCs made by the LLM are written with no hair, eyes or skin, and the stereotype of each occupation (an innkeeper has wrinkles and a gray robe, a blacksmith is muscular with an apron, a clerk has glasses and ink stains) repeats across towns,
and the same content goes into the image prompt too, so even the portraits get the same face.
The cause is that the prompt has nothing to tell people apart.
`没個性を避けよ` (avoid being generic) (the default rule of `111_`) does not work.
Even if you add element names such as `髪色を必ず書け` (always write the hair color), the values come out the same (the innkeeper's eyes were "sharp gray" all 10 times. VERIFICATION_LOG.md §2.82).

This MOD draws values from a table for each person and passes them.

- 9 axes of looks (hair color, hair length, hairstyle, eyes, skin, build, apparent age, distinctive feature, clothing),
  6 axes of personality (talkativeness, distance from people, what they value, weakness, habit, mood tendency),
  and 9 axes of background (origin, a past incident, why they are here, a secret, family, former occupation, current worry, debts of gratitude and grudges, reputation in town)
- The order of the axes is shuffled, and 3 each are passed for personality and background (if all are passed, the opening comes to lean toward the words in the table)
- The distinctive feature (a scar across the face, an eyepatch, a tattoo, a missing arm) is given to only 25% of people. Details such as a chipped front tooth or short fingers cannot be drawn differently by the LLM or the image generation, so they are not in the table
- It is passed as sentences joined with full stops, with a note that says not to write headings or `=` (if passed in key=value form, `髪=…` (hair=...) appears in the text as it is)
- Town generation names and passes the 5 owners of the required facilities, the owners of other facilities (blacksmith, specialty shop, underworld office, free facility and so on) and 3 adventurers by number.
  For the owners of other facilities, that is 2 in a village, 3 in a town and 4 in a city (version 7).
  Any surplus is discarded.
  The "residents" the AI writes (people who are neither facility owners nor adventurers) are not named, because the game never adds them to the world (version 8)

```text
【この人物について決まっていること】
赤茶の髪を短く刈っている。鳶色の瞳。そばかすだらけ。小柄で丸い。左耳が欠けている。苔色の服。無口。金より義理。掘り出す仕事で成り立つ町の生まれ。火事で店を失った。
これらを description・personality・look_description の文章に溶かして書くこと。見出しや「=」の形は書かない。
```

The effect was measured with a local LLM (Gemma4 26B) (`tools\npc_variety_probe.py`. VERIFICATION_LOG.md §2.82, VERIFICATION.md §3.47).
The specifications appear in the text 94 to 99% of the time, the rate of mentioning hair color, eyes, skin and build rose from 18% / 3% / 3% / 9% to 97% / 96% / 96% / 97%, words of the occupation's stereotype fell from 59% to 15%, and "sharp gaze" from 17% to 3%.
In this MOD's form too, words of the occupation's stereotype are 10% and "sharp gaze" 5%, the cases where the format came out as it is are 0, and the elderly and children have the same spread as without the MOD (25 of 108 people had a distinctive feature).

## Another side

Some characters get another side on top of their traits (version 8).
The description only hints at it, and the truth they hide is written into the personality, so it comes out in conversation and in what they do.

| Another side | Who gets it |
| --- | --- |
| Fanaticism (pushes on others what they believe without question) or danger (behavior that makes them unsafe to be around) | 60% of underworld office owners. Among other residents, 20% in total, and 20% of adventurers |
| A cold use of their position (taking all they can get, inventing crimes for people they dislike and so on) | One in four people in power and criminals (explained below) |
| Something to hide (hunted, living under a dead companion's name and so on) | One in three adventurers |
| A lie and the truth (the past they tell people is false) | 20% of those without fanaticism, danger or something to hide |
| Fighting habit | 70% of adventurers |
| Attitude to the strong | One in four of those without fanaticism, danger, something to hide or a cold use of their position (never guild heads or those with the mood of the town) |
| Mood of the town (an unspoken rule everyone in that town knows) | One kind per town. Three people have it, each taking it differently |
| Ties (a debt, a grudge, a secret love and so on) | Up to two pairs per town. Each has the other's name in their personality |
| Habit of speech | One in three characters you talk to for the first time. Added to their manner of speaking |

Characters with another side or a lie do not get traits that cancel it out, such as "too trusting" or "cannot refuse a request".
The same phrase never appears twice in one town.

## Ways of treating people

Characters who got none of another side, a cold use of their position or an attitude to the strong get a phrase in their personality about how they treat people and their job (version 8).
Caring, indifferent, strict, cheerful, timid, greedy and others are mixed, so people in the same job differ from town to town.

| Role | Kinds | Examples |
| --- | --- | --- |
| Inn owners | 32 | Asks about every preference and writes it down, does not look up once the key and the money have changed hands |
| Shop owners | 32 | Recommends the cheaper one if it will do, is bad at selling and reveals the flaws |
| Officials | 32 | Fills in the paperwork for others, decides nothing and puts it off, has a weakness for gifts |
| Medical workers | 32 | Starts treating before any talk of price, loses interest once a wound heals |
| Guild heads | 32 | Stays up until a late adventurer returns, does not care who never comes back |
| The underworld | 32 | Takes in and feeds people who have nothing, talks about petty misdeeds as great jobs |
| Adventurers | 20 | Lets the inexperienced take the credit, works exactly as much as they are paid for |
| Everyone else | 24 | Asks first whether you are hungry, forgets you once the business is done |

In a town the role comes from the type of facility, and for characters generated one at a time from the words in their name and overview.
Owners of facilities other than the required ones, such as blacksmiths and specialty shops, draw from "Everyone else".
Characters whose name or overview already states a personality or a young age do not get one.

One in four officials and criminals get a cold use of their position instead.
This covers the head of a town's administrative office, and characters whose name or overview contains a word such as official, guard, tax collector, moneylender or bandit.
Those who get one are not given warm traits such as "loyalty over money" or "always repays a kindness" either.

Randomly created protagonists do not get another side.

If the model leaves something out, the MOD adds it after the answer arrives.

## An untroubled past

Seven in ten characters with no other side, no lie and no cold use of their position have an untroubled past (version 8).
The owner of the underworld office, underworld characters such as bandits, and extreme villains are left out.

| | Characters with an untroubled past | Everyone else |
| --- | --- | --- |
| Dark phrases: past, worries, secrets, grudges and so on | Never drawn | Drawn |
| Gentle phrases (went on one long journey and was satisfied, cannot settle on a new dish to make, secretly practices making sweets, and so on) | Drawn | Never drawn |
| Phrases that are neither (born in this land, once a cook, and so on) | Drawn | Drawn |
| Ties to another resident | None | Possible |

About four in ten facility owners in a town and one in four adventurers have an untroubled past.
So do seven in ten randomly created protagonists.
Characters whose name or overview states an unhappy or shady past (revenge, an orphan, on the run and so on) do not get one.
In a world whose overview is dark, such as one where assassins move in the shadows, that darkness still shows in the descriptions of characters with an untroubled past.

## Extreme characters

Now and then a character appears who anyone can see is extreme (version 8).
One in three towns has one, and never more than one.
Among characters generated one at a time elsewhere, it is 3%.

| Side | How often | Examples (64 kinds in total) |
| --- | --- | --- |
| Villains (19 kinds) | 40% | Rampager, duel maniac, crooked merchant, corrupt official, mad researcher, self-styled savior, grudge keeper |
| Eccentrics (30 kinds) | 35% | Braggart, self-proclaimed genius, miser, prisoner of superstition, gossip in chief, dedicated idler, celebrates everything |
| Good to a fault (15 kinds) | 25% | Bottomless good heart, shield of the party, incorruptible official, too honest to sell, healer of all |

Adventurers, shop owners, and the heads of administrative offices, medical facilities and guilds tend to get a kind that suits their role.
The manner of speaking is decided along with it, so they talk like that character in conversation too.
Other personality traits, another side and habits of speech are not added on top, so that they stay extreme (ties can still be added).
Only the personality and the manner of speaking change. Shop prices and the quests you can take stay the same.
The owner of an underworld office, and characters whose name or overview already states a personality or a young age, never become one.

## Fitting the world

Once per world, the MOD gives the world overview to the AI and has it make the following two things (version 8. They are kept in `state\npc_variety` and reused from then on).

- The kinds of residents and their shares. In a world where beastfolk or clockwork dolls live, the residents of a town are assigned those kinds in that proportion
- The phrases for backgrounds and for another side. Jobs, things, places and organizations are replaced with those of the world

This takes about 19 requests in total.
The kinds of residents are asked for once before the first town is made, so generating that town takes a little longer (if there is no answer in 45 seconds, the town is made without assigning kinds).
The phrases are made one group at a time in the background, and the bundled ones are used until they are ready.
With a local LLM, other generation may have to wait while the phrases are being made.
If you rewrite the world overview, they are made again.
If the overview has a dividing line such as "everything below is a secret, do not reveal it", nothing below that line is used as material for the phrases.

There is no content restriction, so in worlds with sexual themes the phrases follow those themes.
However, residents of a kind the overview defines as adults are always written as adults, and characters in worlds with sexual themes do not get traits that make them look like children or teenagers (this cannot be changed in the settings).

## Rewriting townspeople one by one

All the residents of a town, facility owners included, are written in a single request.
There is little room for each of them, so their profiles and personalities tend to come out stiff, as a list of the phrases they were given.
This feature hands the characters to the AI one at a time and has it rewrite the profile and personality as natural text (version 8).

| Setting | When it rewrites |
| --- | --- |
| Never | Does not rewrite |
| Bulk generation only (default) | During the world's bulk generation ("World" → "Bulk generation" on the title screen), right before the details of that character are made |
| Always | In addition to bulk generation, when you talk to that character for the first time while playing |

- Only the profile and personality are rewritten. Names and looks do not change, so portraits still match
- The other side, the truth a character hides, ties between residents and the way extreme characters talk are kept
- It adds one request to the AI per character. With a local LLM this takes about 2 seconds each. With "Always", the first conversation takes that much longer to start
- A character that could not be rewritten keeps the original text
- Characters born one at a time already get a text of their own from the start, so they are not rewritten
- Residents of towns made before this version, and characters you have already talked to, do not change
- Residents of towns made while this is set to "Never" are not rewritten even if you change the setting later

The phrases used for rewriting are kept in `state\npc_variety\<world name>.people.json`, and each character's entry is removed once it has been used.

## Matching age to the character

The game makes every NPC it generates 20 years old.
With this MOD, the AI that writes the profile and appearance also writes the age, so a character has a fitting age from birth (version 9).

How old someone looks (mid-teens, their forties and so on) is drawn to suit their role.
Heads of guilds and administrative offices are mostly middle-aged or older, and adventurers are mostly young. A young guild head or an elderly adventurer still turns up now and then.

For characters whose age the AI did not write, and characters born before this version, the age comes from the appearance data (`young woman`, `old man` and so on).

| Appearance | Age |
| --- | --- |
| Child | 10 to 14 |
| Teenager | 15 to 19 |
| Young | 21 to 34 |
| Middle-aged | 36 to 58 |
| Old | 60 to 76 |
| Only known to be an adult | 25 to 45 |

- If the appearance text names a decade, such as "their forties", the age falls in that decade
- Characters already in the world get their age the next time you load the save. Those you have not talked to yet get it after your first conversation
- Once set, an age does not change
- Characters whose age is anything other than 20, and those whose age cannot be told from their appearance (dolls, full armor and so on), are left alone
- The age is not passed to the conversation AI, and characters do not grow older
- The game lowers maximum HP and attack power from age 50, but this MOD keeps that from applying to NPCs, so old companions do not become weak. The main character still follows the game

## What it applies to

It applies to single generation (`master_ai_npc_generater`) and town generation (`create_settlement_detail`).
Guards and colosseum enemies are not touched even though they have the same `【生成するNPC】` (NPC to generate) form (they are told apart by the one that lacks `- 名前:` (name) and `- 概要:` (overview) and has the words `衛兵NPC` (guard NPC) and `闘技場で戦う` (fights in the colosseum)).
The recruiting of `320_` uses its own prompt, so it is out of scope.
It affects only newly born NPCs (age alone is also set for characters already in the world).

Even for single generation, if the name or the overview refers to a being that is not a person (a doll, golem, machine, monster, beast, dragon, slime, spirit, demon, ghost, skeleton, undead and so on), no seed is attached (version 2).
The seeds in the table are human hair, skin and backgrounds, so attaching them would turn a doll into a person.
The game's category has only 10 human kinds, so the portrait is also drawn in human form, and enemies that cannot be told apart from companions appear.
It is judged by words, so people such as a `人形師` (puppeteer) or a `竜騎士` (dragon knight) may get none (that character is the same as in the game without MODs).
Cases where none was attached leave `[SKIP]` in `out\npc_variety.log`.

The protagonist created randomly on the character creation screen also gets seeds from the same table (version 3).
Looks, personality and background are accompanied by a note to blend them into the backstory and the appearance text.
The apparent age, and "why they are here", "current worry" and "reputation in town" meant for people living in a place are not attached (age is decided by talent points, and the protagonist does not live in any place yet).
It is `143_fix_random_character` that passes the world setting, and this MOD only adds the seeds.
In version 3, things of the setting (creatures, terrain, weather, kinds of buildings and facilities, job titles, social ranks and systems, technology) were removed from the phrases in the bundled table.
The phrases keep only relationships between people, events and differences in rank, and what to write them with is left to the generating AI to choose from the world (`領主に一族を潰された` (the lord destroyed their family) becomes "the one who governs the land destroyed their family", and `元は写字生` (formerly a scribe) becomes "formerly a job copying records").
If you pass a phrase that contains a thing of the setting (such as `牧場で羊を追って育った` (grew up herding sheep on a ranch)) in a near-future world, even when the note stops it, once in three the sheep remain, with a reconciliation such as "a ranch that sank from sea-level rise".
The rewritten table was tried in SF, post-apocalyptic and near-future worlds, and nothing that does not exist in the world came out.
Adventurers, guilds and mercenaries are kept because they are assumed to exist in every world.
Both the protagonist and NPCs get this note: `句のうち、この世界の概要と雰囲気から自然に連想できない生き物・職業・場所・道具は、連想できるものに置き換えて書く。こじつけて残さない。置き換えられない句は使わない。句の言い回しはそのまま写さず、この世界で使われる具体的な呼び名・物・場所に直して書く` (replace any creature, occupation, place or tool in a phrase that cannot be naturally associated with this world's overview and atmosphere with one that can; do not force it to stay; do not use a phrase that cannot be replaced; do not copy the phrasing of a phrase as it is, but rewrite it into the concrete names, things and places used in this world).
Without the last sentence, even in a fantasy world `雇われの戦い手` (hired fighter) and `信仰の組織` (an organization of faith) appear in the text as they are. After it is added, they are written with that world's names, such as "a mercenary company" and "a temple's touring priest".
For the protagonist, `スキルと特質も、置き換えた後の内容に合わせる` (match the skills and traits to the content after replacement) is also added.

## Changing the tables

The table is `runtime\mods\132_npc_variety\seeds.default.json`.
To replace it, copy it to `seeds.json` in the same folder and edit that (it takes priority and is not lost when the MOD is updated. If you edited the default file, an update through the GUI renames it to `seeds.json` and keeps it. It takes effect from the next generation).
The format is `{"look": {"axis": ["phrase", ...]}, "personality": {...}, "description": {...}}`. Axis names are free.

- `{"chance": 25, "rows": ["phrase", ...]}`: that axis is attached to only 25% of people (the bundled "distinctive feature")
- `{"rows": [...], "drops": {"phrase": ["axis name"]}}`: if that phrase is drawn, the axes after it are omitted. It can cross sections
  (the bundled table omits "hairstyle" for `髪は短く刈っている` (hair cropped short), and "family", "former occupation" and "current worry" of the background for `まだ子どもと言ってよい年頃` (an age you could still call a child))
- `{"rows": [...], "not_for": {"owner": ["phrase"]}}`: that role is not given that phrase.
  The roles are `owner` (owner of a facility) / `adventurer` / `single` (single generation) / `player` (a randomly created protagonist). `true` in place of a list of phrases leaves the whole axis off
  (the bundled table does not show children's ages for facility owners, and does not attach the age axis to single generation, because it would conflict with an overview such as "middle-aged man").
  If you have copied a table from version 2 or earlier into `seeds.json` and are editing it, it has no `player` line, so the protagonist also gets age and reputation in town
- `{"rows": [...], "weights": {"guild": {"phrase": 8}}}`: how likely each phrase is for that role. A phrase you leave out counts as 1, and 0 means it is never drawn (the bundled axis for how old someone looks).
  The roles are those of `not_for`, or a type of town facility (`inn` / `guild` / `administrative_office` / `medical_facility` / `general_store` / `underworld`). The facility type is looked up first.
  A table that has no `weights` anywhere uses those of the bundled table for axes of the same name
- `{"rows": [...], "dark": ["phrase"], "calm": ["phrase"]}`: `dark` lists the phrases in `rows` that characters with an untroubled past never draw, and `calm` the phrases only they draw (do not put these in `rows`).
  A table that has neither `dark` nor `calm` anywhere uses those of the bundled table for axes of the same name

Phrases appear in the world as they are, so make them sentences that can stand as reading material.
If you make a table to use in every world, do not write things of the setting (the way the bundled table is written). If you play only in a medieval world, writing it as `元は羊飼い` (formerly a shepherd) makes the background more concrete.
Gender is not decided at the point of drawing seeds, so do not put in words that decide gender, such as wife, husband and daughter (the bundled table uses `連れ合い` (spouse) and `遠くに嫁いだ妹` (a younger sister married far away)).
The seeds attached are recorded in `out\npc_variety.log` and can be compared with the save's look_description.

With the English display, it adds English headings and notes to the English prompt, together with seeds from the English table `seeds.default.en.json`.
To replace the English table, copy it to `seeds.en.json` in the same folder and edit that (with the English display this takes top priority. If there is no English table, the Japanese table is used).
The English table is written with the same axes and the same rules as the Japanese table, and axes whose names contain `hair` are placed next to each other.

The table for another side is `twists.default.json` (`twists.default.en.json` for English).
Copy it in the same way to `twists.json` (`twists.en.json` for English) and edit the copy.
The chances can also be changed in `rates` in this table.
The format is explained in `_note` at the top of the table.
Extreme characters are in `wild`, each with a name, a side, roles, a personality and a manner of speaking.
The ratio of the three sides and the chances are `wild_sides`, `wild_town` and `wild_single` in `rates`.
The ways of treating people are in `work`, separated by role.
Extreme characters, the ways of treating people and phrases you write yourself are not rewritten to fit the world and are used exactly as written.

## Settings

| Setting | Meaning |
| --- | --- |
| Chance of seeding a character (%) | Default 100. Drawn per person. With 0, same as the game without MODs |
| Number of look axes | Default 9 (all). The distinctive feature is 25% on the table side |
| Number of personality axes | Default 3. 6 is all |
| Number of background seeds | Default 3. 9 is all |
| Owners of other facilities seeded per town | Default 4. Up to 2 in a village, 3 in a town and 4 in a city, never more than this number. 0 attaches none |
| Adventurers seeded per town | Default 3 (the number the game without MODs makes) |
| How many characters have another side (%) | Default 100 (the proportions in the table above). 200 doubles it, 0 turns it off |
| Chance of a way of treating people (%) | Default 100. For characters without another side and the like. 0 adds none. It works on its own even when "How many characters have another side" is 0 |
| Chance of a cold nature for officials and criminals (%) | Default 25. 0 turns it off. It works on its own even when "How many characters have another side" is 0 |
| How often extreme characters appear (%) | Default 100 (one in three towns, and 3% of characters born elsewhere). 300 triples it, 0 turns it off. It works separately from "How many characters have another side" |
| Chance of an untroubled past (%) | Default 70. For characters without another side and the like, and for randomly created protagonists. 0 makes no distinction (most backgrounds turn out dark) |
| Ties between residents per town | Default 2. At most one pair per four facility owners and adventurers. 0 makes none |
| Chance of a habit in the way they talk (%) | Default 33. 0 adds none. Characters whose first person or manner of speaking is already fixed are left alone |
| Fit the table to the world | Default ON. When OFF, no requests are made and the bundled phrases are used as they are |
| Rewrite townspeople one by one | Default "Bulk generation only". "Always" also rewrites right before your first conversation while playing. "Never" does not rewrite |
| Match age to the character | Default ON. Turning it off does not return ages already set to 20 |
| Log the seeds | Default ON. `[SEED]`, `[TWIST]`, `[TIE]` and `[TALK]` in `out\npc_variety.log` |

## When something goes wrong

| Symptom | What to do |
| --- | --- |
| Nothing changes | Does `[SEED]` appear in `out\npc_variety.log`? If not, check in the `[TABLE]` line whether the table can be read, and in `armed on` in `modloader.log` whether the hook is applied |
| A format such as `髪=` (hair=) appears in the text as it is | Check that no `=` or heading words are in the table's phrases. It does not happen with the bundled table |
| Only old people or children come out | Lower the `weights` of the "apparent age" axis in `seeds.json` |
| A child official appears | It does not with the bundled table (`not_for`). A teenage shopkeeper does. If you do not want it for adventurers either, add that role to `not_for` |
| Too many or too few people with scars or eyepatches | Change the `chance` of "distinctive feature" (default 25) |
| A doll or monster comes out in human form | If `[SKIP]` did not appear, the name and the overview had no word for a non-person. In version 1, seeds were attached to non-human beings too |
| Officials and criminals are too cold or too kind | Change "Chance of a cold nature for officials and criminals" |
| Too many or too few characters with a dark past | Change "Chance of an untroubled past". To reduce adventurers with something to hide as well, lower "How many characters have another side" |
| Too many or too few extreme characters | Change "How often extreme characters appear". To reduce only the villains, edit `wild_sides` in `twists.en.json` |
| Too many or too few dangerous characters | Change "How many characters have another side". To change each kind, edit `rates` in `twists.en.json` |
| Phrases or kinds that do not fit the world appear | Check in the `[WORLD]` lines of `out\npc_variety.log` whether they were rewritten. To make them again, close the game and delete that world's file in `state\npc_variety` |
| Characters already in the world do not change | It only affects newly born characters. In a world whose residents are already made, only characters added from now on change |
| The profile or personality of a town resident is stiff, just a list of phrases | Set "Rewrite townspeople one by one" to "Always", or use the world's bulk generation. Rewritten characters appear as `[PERSON]` in `out\npc_variety.log` |
| Words appear in the text as they are and are hard to read | Rewrite the table's phrases into a form closer to sentences. The model uses the prompt's words as they are |

<!-- ja-source: 0=da39a3ee5e 1=b8a48aa1c8 2=057e837bee 3=db8ebf2820 4=1ab6e79b9c 5=edea9d08c8 6=aa093ab61f 7=c7254698e2 8=ead5e54da7 9=fdb9b5b260 10=7a72ef7e55 11=13e78c3869 12=50299f574f -->
