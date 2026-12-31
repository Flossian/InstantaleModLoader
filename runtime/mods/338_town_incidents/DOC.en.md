# `338_town_incidents`: Troubles such as bandits and plagues, and good events such as festivals and bountiful harvests, occur in towns and change day by day

In the game without MODs, a town does not change at all unless the player does something.
With this MOD installed, incidents occur in towns around the world as days advance.
Troubles such as bandits, plagues, and monster attacks progress, if left alone, from Signs → Worsening → Severe, and finally settle on their own.
They can be resolved by a quest that appears on that town's guild board.
Good events such as festivals and bountiful harvests produce no quest, and settle after going through the stages of each incident, such as Signs → Thriving → Waning.
In a town where an incident is occurring, the situation shows up in prices, conversations, and scene descriptions.
You can add incidents with files, and rewrite or stop the bundled ones (see "Adding incidents").

```text
[Stay at an inn / move to another town]
[You arrive at Ash City]
People coughing are a common sight all over town.
If you go to the Ash City Adventurers' Guild, there may be a quest asking for help with this matter.
[You enter a shop]
With the disease going around, medicine is flying off the shelves and prices are up.
[You open the board at the guild]
A new quest about the outbreak of the infectious disease has been posted on the board.
                ↓ If left alone: Signs → Worsening → Severe → settles on its own
[You resolve the quest]
The outbreak of the infectious disease in Ash City will now subside.
```

The names and scene text are written just once by the LLM, in that world's own words, when the incident occurs (the example above is the text used when the LLM is not used).
In a Western world it is written as "a band of outlaws", and in a cyberpunk world as "a gang war", so the substance of the incident is written to fit the world.

## Rules

- When days advance (stays, moving between towns, free actions. They do not advance during a quest), a single draw is made for the whole world every 15 to 45 days in total (the 30-day base shifted by up to 15 days either way; decided anew at each draw), and with a 25% chance an incident occurs
- Incidents occur only in towns you have visited that have a guild (village, town, or city). They can occur in the town you are in
- Only one incident occurs in a town. At most 3 at the same time in the whole world. A town where one has ended is not hit for 180 days
- No matter how many days advance at once, at most one occurs (3 do not occur during a 90-day trip on foot)
- If left alone, it moves to the next stage every 60 days, and settles on its own 90 days after reaching the last stage. A trouble has three stages, Signs → Worsening → Severe, and a good event has stages per incident
- At most one stage advances at a time. Even if many days pass at once, such as a trip on foot, it does not jump from Signs to Severe
- From occurrence to settling on its own, a trouble takes, by default, 3 stays at an inn (when one stay is 3 months), or 3 trips on foot
- The quest to resolve a trouble is created when you open the board at that town's guild, or when you accept a request from a townsperson (the incident's description is passed to the game's own quest generation). Difficulty and reward stay as the game decided
- On the board, `(town incident)` (`（街の出来事）`) is attached after the title of a quest that resolves an incident. Even if there are other quests with similar titles, resolving the one with this mark ends the incident. The quest's title also appears on the incident list card
- The incident continues even if you fail the quest or abandon it
- When it settles on its own, a quest left unresolved is cleared from the world (if you are in the middle of taking it, after you return)
- When it settles on its own, you are told by a sentence ending in "it seems". If you are in that town, on the spot; if you are in another town, once, the next time you arrive in that town
- A quest the player resolved remains like a normal quest and counts as an achievement for that town (picked up by the reputation of `317_reputation` and the guide text of `321_area_chronicle`)
- A good event creates no quest and adds no guidance to the guild. It is half as likely as a trouble

## Requests from townspeople

When a trouble worsens, people in the town come to you for help.
As you enter a facility in that town, its owner speaks to you.

```text
[You enter the clinic in the Ashen Capital]
(The owner of the clinic speaks to you)
"Ah, you came at a good time. The sick keep coming and I am out of beds. Could you track down the source?"
  > Accept the request
  > Turn down the request
  > End conversation
[Accept the request]
You accepted (the clinic owner)'s request.
The terms of "The Bottom of the Black Well" are settled. You can take the quest from the board at the Ashen Capital guild.
```

| Stage | Who asks |
| --- | --- |
| Signs | Nobody |
| Worsening | The owner of a facility hit by the incident (the table below) |
| Severe | The owner of a facility hit by the incident, and also the owners of the inn, the guild, and the town office |

| Facility hit | Incident |
| --- | --- |
| General store (specialty shop if there is none) | Outlaws, shaken currency, hoarding, flood of black-market goods |
| General store | Unrest, supply cutoff |
| Clinic | Epidemic, disaster aftermath (blacksmith if there is none) |
| Blacksmith | Invading threat (town office if there is none), tightened crackdown (specialty shop, then general store, if there is none) |
| Inn | Inexplicable happenings, disappearances, influx of people |
| Town office | Power vacuum |

In a town with none of these facilities, the innkeeper asks.
For hoarding it is the blacksmith if there is no specialty shop either, and for an influx of people it is the clinic if there is no inn.
In a tightened crackdown, the town office does not ask even at the severe stage.

- Someone speaks to you only once per stage. If the conditions are met, it always happens
- You can type and ask about the situation before you answer. Ending the conversation without an answer is not a refusal, and the choices appear again when you talk to that person until the stage changes
- If you accept, a quest appears on the guild's board. If it is already there, you have accepted that quest (no new one is made)
- Take the quest from the guild's board. The person who asked only passes the matter on and does not become the client
- The quest's content is made from the incident and is not affected by what you said in the conversation
- After you accept and resolve it, the person who asked thanks you the next time you talk
- Other adventurers (the rivals of `354_rival_adventurer`) do not resolve a quest you accepted this way before you
- Turning a request down does not lower affinity. Nobody asks again at that stage, and at the severe stage another person asks once
- If you accept and leave it alone, the incident goes on, and the quest disappears if the incident settles on its own. The next time you talk to the person who asked, they know you were not in time. Affinity does not go down
- Nobody asks when the owner is absent, dead, resting, traveling, or in your party. In a town where you are wanted, the owner of the town office does not ask
- Nobody speaks to you during a battle, a conversation, or a quest, or in jail. If an assassin or a rival speaks to you at the same moment, the request waits until the next time you enter a facility

## Incidents that can occur

Prices are raised or lowered per stage. The buy price is for the shop's goods, and the sell price is the amount for selling what you hold.

### Troubles (Signs / Worsening / Severe)

| Incident | Examples per world | Effect on prices |
|---|---|---|
| Outlaws on the Prowl | A bandit gang / a band of outlaws / a gang / raiders | Buy price of all goods +10 / 20 / 35% |
| Epidemic | A plague / cholera / a bioengineered virus / a mutant sickness | Buy price of medicines +25 / 50 / 100%, foods +10 / 20 / 30% |
| Invading Threat | A horde of monsters / a pack of wolves or coyotes / rogue combat drones / a pack of mutant creatures | Buy and sell prices of weapons and armor +15 / 30 / 50% |
| Unrest | A peasant uprising / a miners' strike / a riot / a fight over rations | Sell price of all goods -10 / 20 / 35%, buy price +5 / 10 / 15% |
| Supply Cutoff | A crop failure / a drought / a factory shutdown or logistics breakdown / a polluted water source | Buy price of foods +20 / 40 / 80%, inn fee +20 / 40 / 80% |
| Disaster Aftermath | A great fire / a tornado / a large blackout or a collapse of equipment / a sandstorm or earthquake | Buy and sell prices of materials and tools +15 / 30 / 50% |
| Shaken Trust in Money | Counterfeit coins / counterfeit notes / tampered payments or forged credit / forged ration tokens | Sell price of all goods -10 / 20 / 35% |
| Hoarding | A merchants' collusion / a railway company's monopoly / a corporate monopoly / a faction that holds the water | Chooses one type of goods, and only its buy price +30 / 60 / 120% |
| Inexplicable Happenings | A strange phenomenon / a ghost story / a mysterious signal or a ghost in the net / a spreading anomalous zone | Buy price of tools +15 / 30 / 50%, inn fee +10 / 25 / 50% |
| Disappearances | Kidnappers / people hunters / organ hunters / slave hunters | Inn fee +20 / 40 / 80% |
| Flood of Black-Market Goods | Smuggled goods / bootleg liquor / illegal modified parts / looted goods being resold | Buy and sell prices of all goods -10 / 15 / 25% |
| Tightened Crackdown | Guard checkpoints / the sheriff's tightening / corporate security martial law / a warlord's control | Buy price of weapons and armor +20 / 40 / 60%, sell price of all goods -5 / 10 / 15% |
| Power Vacuum | A lord's sudden death / the sheriff's murder / the assassination of a corporate executive / the death of a boss | Buy price of all goods +5 / 10 / 20%, sell price -5 / 10 / 20% |
| Influx of People | Refugees / settlers / immigrants / evacuees | Buy price of foods +10 / 25 / 50%, inn fee +25 / 50 / 100% |

### Good events (no quest)

| Incident | Stages | Examples per world | Effect on prices |
|---|---|---|---|
| Festival | Signs / Thriving / Waning | A harvest festival / a founding anniversary celebration / the celebration of a new railway opening / a corporate anniversary ceremony | Sell price of all goods +5 / 15 / 5%, buy price of foods +5 / 15 / 5%, inn fee +10 / 30 / 10% |
| Bountiful Harvest | Signs / Thriving / Waning | A bumper crop / a bumper catch / a banner year for the culture vats / a recovered polluted water source | Buy price of foods -10 / 25 / 10% |
| Trade Boom | Signs / Thriving / Waning | A caravan's visit / a busy port / the opening of a new sea route / the arrival of a supply ship | Buy price of all goods -5 / 12 / 5% |
| Sudden Boom | Omen / Heated / Collapse / Waning | A new vein / a gold rush / a craze for a technology / the discovery of relics | Buy price of all goods +5 / 15 / -10 / -5%, sell price +10 / 30 / -25 / -10% |

- A sudden boom bursts after overheating. You can earn by selling while it is heated, but at the collapse stage the sell price drops sharply
- Foods include the foods and drinks that the game classifies as healing items (preserved food, liquor, and so on). Medicines are the other healing items
- With an invading threat the sell price goes up, and with a flood of black-market goods the buy price goes down. You can also earn without resolving them
- The size of the town changes how likely incidents are. Villages are prone to invading threats, supply cutoffs, disappearances, and bountiful harvests. Towns are prone to outlaws, hoarding, influx of people, sudden booms, festivals, bountiful harvests, and trade. Cities are prone to epidemics, unrest, money, black-market goods, crackdowns, power vacuums, festivals, and trade. Disaster aftermath and inexplicable happenings are about equally likely anywhere
- An incident the LLM answers "does not suit this world" with is redrawn as a different type (up to 2 times). This is to avoid bloody incidents in a peaceful world setting. In most cases, though, the LLM rewrites it into a form that could exist in that world (on animal islands with neither conflict nor money, an invading threat became "a herd of unidentified beasts", and counterfeit money became "fake shell notes"). If you do not want a particular type to occur, turn it OFF in the setting "Incident types"
- Prices change only while you are in a town where an incident is occurring (they are removed when saving, so nothing remains in the save)

## Viewing the situation in each land

One MOD button (a gear) is added to the right of the icons at the lower left of the screen (Inventory, Settings, Character info, Crafting).
The game's four shift slightly to the left. The features of other MODs also gather in this button, so the button stays one even as MODs increase.
When you press it, the list of MOD features opens, and when you choose `Town Incidents` (`各地の出来事`), a window opens.
When a new incident occurs and when a stage advances, a red dot is attached to the upper right of the button and to the `Town Incidents` row (it disappears when you select the row).

Below the window's heading, the town you are in and the incidents in progress in that town appear.
On the left are the cards of incidents in progress, with the more severe stages on top. On the right is "Ended in the past year". Both can be scrolled.

- The top row of a card shows the town's name, the incident's name, and the stage. For troubles, Signs, Worsening, and Severe are shown in yellow, orange, and red; for good events, Signs and Thriving are green and Waning is gray (the collapse of a sudden boom is red)
- A gauge with as many marks as there are stages (filled from the first to the current stage), and "75 days since it began. About 45 days until it worsens." (for a good event, per-incident phrasing such as "until it gets lively" or "until it bursts")
- A summary. It shows the current stage's situation in one sentence. When the incident occurs, the LLM writes, together with the name, a sentence per stage in that world's own words (the LLM writes up to the 4th stage. From the 5th stage on, the first stage's sentence is used). When the LLM could not be used, the description per incident type appears (such as "A disease is spreading in town, and people are collapsing")
- Effects ("Buy price of medicines +50%, buy price of foods +20%"). The numbers are green if they are favorable to the protagonist (the buy price drops, the sell price rises), red if unfavorable (the buy price rises, the sell price drops, the inn fee rises), and orange if buying and selling move in the same direction
- Quest (troubles only). "Posted on the board." or "Not posted yet (it appears when you open the board at (the town's guild name))." and, if another adventurer is aiming at that quest, "The adventurer (name) has started moving toward a resolution."
- For ended ones, the date, the town and name, and how it ended (resolved = green, resolved by the adventurer (name) = orange, settled on its own, calmed down, or waned = gray)

You can choose in the settings, for the date, "Days" ("75 days since it began. About 45 days until it worsens.") or "Vague" ("It has been going on for a long time. It may worsen before long."),
and for the effect on prices, "Numbers" ("Buy price of medicines +50%"), "Words" ("Medicines are getting more expensive"), or "Do not show".

The icon of the `Town Incidents` row in the list is a caution sign (an exclamation mark in a yellow triangle).

## Adding incidents

The table of incidents is in the MOD folder's `incidents.default.json` (the 18 bundled kinds).
To add one, create a `kinds` folder in the MOD folder and write one incident in one `.json` file (the file name is free).
If you write it with the same `key` as a bundled incident, it replaces that incident, and if you write only `{"key": "…", "enabled": false}`, it stops that incident.
To rewrite the whole table, copy `incidents.default.json` under the name `incidents.json` and edit it (if it exists, that one is read. It is not overwritten by updates).
The text shown in English worlds is in `incidents.default.en.json`.
To edit it, copy it under the name `incidents.en.json` and edit it (if it exists, that one is read. It is not overwritten by updates).
The English text applies only to incidents of the bundled table (when there is no `incidents.json`).

It is reread when you restart the game.
A wrongly written incident is skipped, and the others occur as usual.
The reason for skipping is shown on the `WARN kinds:` line of `out\town_incidents.log` and under the "Incident types" tab of the settings screen.
While there are typos or unreadable files, an incident that is occurring now but cannot be looked up in the table is kept without being ended (if you fix it, it continues from where it was).
Do not delete the `key` of an incident that is occurring (the record looks up the table by `key`).

### Incident fields

| Field | Required | Contents |
|---|---|---|
| `key` | Required | A name of letters, digits, and `_`. It is written in the record, so do not change it once you have played |
| `name` | Required | The name. Used when the LLM could not write one, and the default on the list |
| `what` | Required | A description of what is happening. It is passed to the LLM, and when the LLM could not write one, it becomes the list's summary |
| `examples` | Optional | Examples per world, separated by `／`. Passed to the LLM |
| `size` | Optional | The town sizes where it is likely to occur. A list of `village`, `town`, and `city`. If omitted, it is about equally likely anywhere (`"any"`) |
| `weight` | Optional | A multiplier for how likely it is. Default 1. Bundled good events are 0.5 |
| `quest` | Optional | The content of the quest to resolve it (the text used when the LLM could not write one). If omitted or `null`, it becomes a good event with no quest |
| `stages` | Required | The list of stages (the table below). Any number |
| `end` | Optional | The wording from the last stage until it settles (the "ends" in "about 90 days until it ends"). Default "settles" |
| `ended` | Optional | The wording in the ended column when it settled on its own. Default "Settled on its own" |
| `shop` | Optional | One line when you enter a shop (when the LLM could not write one) |
| `shop_turn` | Optional | For an incident whose price direction changes midway (such as prices rising and then collapsing), the shop line after the change. If omitted, `shop` |
| `settled` | Optional | The message when it settled on its own. `{town}` becomes the town's name |
| `rumor` | Optional | A rumor among residents of other towns. `{town}` becomes the town's name |
| `askers` | Optional | The facilities whose owner asks for help, in order. The owner of the first facility in the list that has one asks. `inn`, `guild`, `administrative_office` (town office), `medical_facility` (clinic), `general_store`, `specialty_shop`, `blacksmith`. In a town with none of them, or if omitted, the inn |
| `office_asks` | Optional | Whether the town office also asks at the last stage. Default `true`. Use `false` for an incident caused by the office's side |
| `enabled` | Optional | `false` stops it |

Townspeople ask from the 2nd stage on, at stages whose `tone` is `bad`. The inn, the guild, and the town office join at the last stage.
`{goods}` inside `shop`, `shop_turn`, `settled`, `rumor`, and a stage's `arrive` becomes the name of the type of goods chosen by `random`.
The shop line appears only when prices are moving at that stage (it does not appear when you set "Size of the effect on prices" to 0% either).

### Stage fields

| Field | Required | Contents |
|---|---|---|
| `name` | Required | The stage's name. Shown on the list's gauge and heading |
| `tone` | Required | `bad` (the color for troubles), `good` (the color for good events), or `calm` (gray). If `bad` continues, yellow, orange, red; if just one, red |
| `into` | Required from the 2nd stage | The wording when moving into this stage (the "worsens" in "about 45 days until it worsens") |
| `arrive` | Required | One line when you arrive in the town (when the LLM could not write one. The LLM writes up to the 4th stage) |
| `prices` | Optional | A list of effects on prices. `goods` is `"all"` (all goods), `"random"` (one type chosen when it occurs), or a list of goods types, and `buy` and `sell` are in % |
| `inn` | Optional | The inn fee in % |

The goods types are `weapon` (weapons), `wearable` (armor), `medicine` (medicines), `food` (foods), `utility` (tools), and `material` (materials).

### Examples

Stop the bundled outlaws (`kinds\no_outlaws.json`).
You can also stop it with the check in the settings screen. If you stop it with a file, it stays stopped even if you delete the setting.
Whichever way you stop it, it only no longer occurs anew, and the ones occurring now go on to the end.
If you delete the file of an incident you added, the incident's contents disappear, so the ones occurring now end at the next day advance as if settled on their own (the board's quests are also cleared).

```json
{"key": "outlaws", "enabled": false}
```

Replace the bundled bountiful harvest with a 2-stage one with a larger price drop (`kinds\harvest.json`).

```json
{
  "key": "harvest",
  "name": "Bountiful Harvest",
  "what": "crops and game are plentiful, and the town is overflowing with food",
  "size": ["village"],
  "weight": 0.5,
  "end": "ends",
  "ended": "settled down",
  "stages": [
    {"name": "Signs", "tone": "good",
     "prices": [{"goods": ["food"], "buy": -20}],
     "arrive": "Everywhere you hear talk that the fields and nets are doing well."},
    {"name": "Thriving", "tone": "good", "into": "gets lively",
     "prices": [{"goods": ["food"], "buy": -40}],
     "arrive": "Food is piled high at the street stalls and sold cheap."}
  ]
}
```

Add a new trouble (`kinds\water_feud.json`).
Because `quest` is written, a quest to resolve it appears on the board.

```json
{
  "key": "water_feud",
  "name": "Water Feud",
  "what": "residents are fighting over how the water is divided",
  "examples": "a fight over a well / a dammed irrigation channel / an occupied water tower / a conflict over a water source",
  "size": ["village", "town"],
  "quest": "a quest to mediate between residents fighting over water and end the dispute",
  "askers": ["inn", "general_store"],
  "stages": [
    {"name": "Signs", "tone": "bad", "inn": 10,
     "arrive": "Arguing voices can be heard in the line to draw water."},
    {"name": "Worsening", "tone": "bad", "into": "worsens", "inn": 20,
     "prices": [{"goods": ["food"], "buy": 20}],
     "arrive": "Guards stand at the water point, glaring at outsiders."},
    {"name": "Severe", "tone": "bad", "into": "worsens", "inn": 40,
     "prices": [{"goods": ["food"], "buy": 40}, {"goods": "all", "sell": -10}],
     "arrive": "The whole town is on edge, with word that people were hurt in the fight over water."}
  ],
  "shop": "Water is hard to get, and food prices are up.",
  "settled": "It seems the water feud in {town} has somehow calmed down.",
  "rumor": "They say there is a dispute over water in {town}."
}
```

## Overlap with other MODs

| MOD | What happens |
| --- | --- |
| `300_event_facility_arrival` | If both would speak to you as you enter a facility, the request comes first |
| `301_quest_from_conversation` | "Make a quest from this talk" does not appear in a conversation with a person who is asking you, or whose request you accepted (so that two quests about the same matter are not made) |
| `315_vacation_custom` | The raising and lowering of the inn fee is applied on top of the inn fee decided by 315 |
| `405_regional_economy` / `336_crime_overhaul` | The raising and lowering of prices overlap by multiplication |
| `317_reputation` / `321_area_chronicle` | A quest for an incident that the player resolved is written by the game as an achievement, so it is picked up by reputation and the guide text. This MOD does not rewrite the guide text |
| `318_area_difficulty_growth` | A quest for an incident is also a normal quest, so resolving it grows the land. This MOD does not touch the difficulty |
| `328_quest_from_world` | Even when 328 did not pass the town's description, the incident's description remains in the quest |
| `339_town_factions` | When the protagonist resolves an incident, how factions see them rises or falls depending on what the quest did. When deciding the trends among factions, it uses the incidents of each land, good events included, as material. This MOD does not know about factions, so it works on its own too |

## Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
There are seven tabs: six are settings (Occurrence, Progress, Prices and text, Requests, List, and Incident types), and the Log tab is where you read the incident records.
Each item appears with its default and a description.
In the Requests tab you choose whether the owners of affected facilities ask for help, and whether the inn, the guild, and the town office ask too once it is severe (both are ON by default).
The List tab shows a sample of the list drawn in the chosen style.
The Incident types tab lists the incidents read from the table by name, English name, and the sequence of stages (for a good event, "no quest"), and an incident whose check you remove no longer occurs.
The Log tab lets you choose a record (one per world and protagonist pair), lines up the same rows as the list by days and numbers, and also shows towns resting until the next one occurs.
Use `Delete Record` (`記録を消す`) after closing the game (if you delete while it is running, it is written back at the next save).

A setting that was OFF per incident in version 1 appears with the check removed in the version 2 "Incident types" tab (it moves to the new setting when you save).

The record is `state\town_incidents\<世界×主人公>.json`, and it is not carried over when you recreate a protagonist in the same world.
If you replace the save file with an earlier one and load it, incidents and requests later than the date of that save are treated as never having happened.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there.
If you have acted even once on the earlier save, restore the `state\` folder from your own copy together with the original save.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| No incident occurs | The `roll:` line in `out\town_incidents.log`. If there is no line, the draw day has not been reached, or it was a miss. It does not occur if there is no candidate town (a town you have visited that has a guild) |
| It occurred but nothing changed | The `start:` line in the same log. If there is only `roll:` and no `start:`, it is waiting for the LLM's answer (the `mod_town_incidents_text` line). If no answer returns, it starts with the table's text |
| No quest appears on the board | The `quest:` line in the same log. If it is `no quest was generated`, the game's quest generation failed (it is made again the next time you open the board). No quest appears for a good event |
| Nobody comes to ask | The `plea:` lines in the same log. If there is no line, the stage is still Signs, the facility is not one that asks, someone has already spoken to you at this stage, or you have already accepted. `but …` is the reason it was blocked, and the person speaks to you the next time you enter |
| An incident you added does not occur | The `WARN kinds:` line in the same log, and under the "Incident types" tab of the settings screen. Incidents with a stated reason are skipped |
| The MOD button at the lower left does not appear | The `hud icons:` line in `out\modloader.log`. If it is `icon row was not found`, the game's icon row could not be found |

<!-- ja-source: 0=da39a3ee5e 1=a69c798499 2=22ddf8e3a2 3=0ae7129814 4=bfe13eda4a 5=868439d372 6=17612e3b49 7=170c8d0a31 8=a40b6b4d22 9=32724a23c6 10=6a0f882334 11=e32e12fe1d 12=47ee65b996 13=37947bbd02 14=03c9204783 -->
