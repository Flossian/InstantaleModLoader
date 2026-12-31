# `339_town_factions`: How the protagonist is regarded changes per faction, and shows in that faction's NPCs' attitudes

For each faction written in the world setting (a nation, a cult, an organization, and so on), it keeps how the protagonist is regarded.
NPCs in a town of that faction treat you with an attitude that matches how you are regarded.
Even the same protagonist may be welcomed in the towns of one faction and treated warily in the towns of another.

## Rules

- It is enabled per world (the "Per World" tab of the settings). In a world where it is not enabled, it does nothing
- If you leave "Give new worlds organizations" ON, 2 to 4 organizations that fit the world setting are created when the world is created, and written into the geography description and the town guide text. In that world, factions are enabled from the start. If you want to decide the organizations yourself, write them in the overview when creating the world (if `145_fix_world_overview` is installed, it stays as you wrote it)
- When a world with it enabled is loaded, factions are read from the world setting and the town guide text. Only the first time it takes a little while (two requests are made to the LLM in the background)
- In a world where the setting does not describe two or more factions (a world ruled by a single nation, or a world with no talk of factions), no factions are created
- Factions and relations that are not written in the setting are not created
- People who correspond to adventurers (whatever the setting calls them), names of occupations or social statuses, and a single person or a post are not made into factions
- Going along with someone in conversation with words alone does not raise how you are regarded
- How you are regarded is -100 to 100 per faction, and the tiers are Hostile (-61 or below), Tense (-21 or below), Neutral, Friendly (20 or above), and Ally (60 or above). They use the same words as the relations between factions, except that the top one is "Ally" rather than "Allied"
- The initial regard is decided just once after reading. For a newly started protagonist, it is decided only from their origin (background).
  For a protagonist partway through play, a base is decided from the number of achievements in that faction's towns, the days stayed, and the bounty, and it moves up or down by up to one tier depending on the content of the achievements and the background.
  For a faction that has you wanted, even with achievements it does not go above Tense, and at a lawfulness of -40 or below it is Hostile
- If you turn ON "Give this world organizations" in the per-world settings, organizations are also created in a world where the setting does not describe factions (they do not appear in the town guide text, and appear in quests only through the commissions described below).
  Even if you turn it ON after enabling factions, they are created the next time the world is loaded. If the LLM did not answer, it tries again the next time it is loaded
- NPCs in a faction's towns talk with an attitude according to their relationship with that faction (their stance) and the tier of how you are regarded. The stance is decided by the LLM in the background, once per town, from the person's profile (as many as the residents that have increased)
  - A member of the faction: treats you with an attitude according to the tier. If Neutral, nothing changes. Depending on the tier, they also know what you are called among that faction's people
  - A resident who is not a member but follows it: knows how the faction regards the protagonist, and cares about the faction's eyes
  - A resident who outwardly follows but inwardly resents: does not use the faction's glare as a reason to dislike the protagonist. Does not show their true feelings where others can see
  - A resident with no interest in the faction: nothing is added (they talk in their own personality)
  - A resident who openly lives in the town as a member of another faction (such as someone placed there by another faction): treats you as a member of that faction, by how that faction regards you
  - A resident who is secretly in touch with another faction: treats you by how that faction regards you, but does not show it
- Residents whose stance has not been decided yet, and people whose residence is unknown, are treated as "residents who follow"
- NPCs who are your companions know the protagonist as an individual, so their attitude does not change
- Each time you close a conversation, it judges how the protagonist's words and actions in that conversation looked to the other person's faction, and how you are regarded moves. Only conversations with a member of a faction are judged (for a resident on another faction's side, that faction). It rises at most once a day from the same faction, and the decrease takes effect every time
- If a faction likes you, factions opposed to it dislike you a little
- When the protagonist resolves a town incident of `338_town_incidents`, the LLM judges once in the background, from what the quest did, whether each faction's regard rises or falls. It rises with a faction whose trouble was solved, and falls with the faction behind the incident or one whose people you defeated, even if that faction rules the town. Only the town's faction and factions named in the incident or the quest are moved. This judgment alone never takes it to -81 or below. If the LLM does not answer, nothing moves and it is judged again the next time days pass
- An ordinary quest, from the board or elsewhere, is judged the same way when you complete it, if a faction's name appears in its title, content, client, or enemies. The regard rises if you helped that faction's people, and falls if you defeated its people or ruined its schemes. It does not move merely because you took the quest in that faction's town, or because the name appears as a place or a rumor. For a quest that names no faction, the LLM is not asked. Story quests, the underworld jobs of `336_crime_overhaul`, and commissions from factions (the section below) are not covered
- If you finish an underworld job of `336_crime_overhaul` with the evidence covered up, you are not wanted, but rumors may spread, and if they do, how that town's faction regards you falls. It falls by half of the lawfulness you avoided losing, 5 to 15 depending on the job. Rumors alone never take it to -81 or below
- While you are wanted in that faction's towns, how you are regarded does not rise above Tense through conversations, incidents, or quests. At a lawfulness of -40 or below, it does not rise above Hostile
- A faction whose regard of you once fell to -81 or below stays Hostile no matter how much it rises through conversations, incidents, or quests.
  However, if in a conversation with one of that faction's people you give a reason enough to change their hostility (solid proof, atonement, a well-reasoned persuasion, and so on) and convince them, this restriction is lifted. An apology or words alone do not lift it
- As days advance through stays and travel, the relations between factions also move from time to time. What happened is known to NPCs as rumors
- Relations between factions that were originally written in the world setting do not move easily
- In a peaceful world setting, relations between factions never worsen as far as Hostile

## Commissions from factions

A faction that regards you as Friendly or better posts a quest on the guild board that asks for the protagonist by name.

```text
A quest from 〈faction〉 asking for 〈protagonist〉 by name has been posted on the board.
```

- It is posted in the towns under that faction's influence and in towns no faction governs. A faction that governs no town also posts in the towns of factions it is not at odds with
- Only one commission is posted in a town at a time. While another faction's is posted there, the next one waits until it is settled
- When you arrive in the town (or when days pass, if the next one comes while you are there), you are told once that they have something to ask. When you open the board at that town's guild, the quest is posted after a waiting indicator
- If another faction is Tense or Hostile with that faction, the quest targets that rival 70% of the time (you can change it in the settings)

  | Quest against a rival | What it is |
  |---|---|
  | Raid on a stronghold | Only when Hostile. Attack a stronghold and strike down whoever is in charge |
  | Hunt for the enemy | Track a band that killed people of the faction, and strike down its leader |
  | Sabotage | Sneak into a place with vital equipment or stores and leave it unusable |
  | Seizing cargo | Ambush cargo in transit and seize it |
  | Foiling a plot | Crush a plot against the faction before it is carried out |
  | Freeing a captive | Bring back someone who was captured |

- Otherwise, and when there is no such rival, it is trouble within or around the faction itself (hunting a traitor, clearing out a gang that raids its territory, recovering stolen goods, escorting an envoy, a quiet cleanup, removing a menace)
- The same faction never asks for the same type twice in a row
- When you complete it, how the faction that asked regards you rises (default 10), and how the target regards you falls by the same amount (never to -81 or below). Other factions at odds with it also think a little less of you, as usual. If you keep going, the target becomes Hostile and sends assassins after you in its towns
- Completing a quest against another faction can also be a trigger the next time the affairs between factions move
- It is withdrawn after the length of one stay at an inn plus a third of it (7 to 30 days; 120 days when a stay is 3 months, 14 days when it is 1 week), when that faction's regard of you drops below Friendly, or when you become wanted in that faction's towns. It is not withdrawn while you are on it. How you are regarded does not fall if you ignore it or if it is withdrawn
- The next one comes 30 days after the previous one was settled (you can change it in the settings; 0 turns commissions off). The first comes right away
- None come while you are wanted in that faction's towns
- The difficulty and reward follow the same rules as the game's ordinary quests
- The rival of `354_rival_adventurer` does not finish it before you

The quest is created as the game's own quest, so if you remove the MOD, a posted quest remains as an ordinary quest.

## Faction assassins

If you walk through a town governed by a faction that is Hostile toward you, that faction's assassin blocks your way and challenges you.

- They appear when you move within that faction's town (arriving in town, entering a facility, leaving a facility). The probability is decided in the settings (default 10%). With a setting, they can also appear in a town of a Tense faction
- The assassin is newly created as a person with a post that suits the faction's kind and description (an inquisitor for a cult, for example). A waiting indicator is shown while it is created
- The assassin's strength is your level plus 1 for every 10 the lawfulness of that town drops (at a lawfulness of -40, the protagonist +4). It is never weaker than the strength decided by the land, and never exceeds the protagonist's level + 15. The part beyond the game's level cap (100) is made up for by raising ability scores, HP, and attack to the same strength
- If you have companions, the assassin's HP increases only during that battle (75% per companion. 2.5 times with 2). The weight of a single blow does not change
- If `319_battle_tactics` is installed, the assassin uses HP 125% and blow 20% in place of 319's "enemy HP" (default 250%) and "enemy blow strength" (default 12%) (they can be changed in the settings). 319's defaults are values matched to consecutive fights within a quest, and are too long and too light for a one-off duel. After the battle, the extended HP returns to normal
- The conversation's only choice becomes `Accept the challenge` (`受けて立つ`). You can talk, but the only way to end the conversation is to fight
- If you win, the assassin dies and is gone from the world. How that faction regards you drops (default 10), and the lawfulness in that town also drops (default 10. What the game lowered is not stacked on top)
- If you flee, the assassin survives. After that, like a new assassin, they appear with a probability after some days have passed. At that time no new one is created, and the same assassin who got away comes again. Fleeing does not change how you are regarded or the lawfulness
- If you lose, it is game over (as in the game)
- From when an assassin appears until the next one can appear, there is by default a gap of 60 to 120 days (the 90-day base shifted by up to 30 days either way, with a gap of at least 60 days). The days are decided anew each time an assassin appears
- They do not appear when a guard spots you at your destination, or during another conversation. Days that did not produce an appearance are not counted, and it is checked again at the next movement

Assassins are not written into the save or the world data. They are recorded in `state\modnpc\<world name>×<protagonist>.json`.
If you remove the MOD, an assassin you fled from is gone too, and comes back when you put the MOD back.
If you save in the middle of a conversation with an assassin and remove the MOD, you continue from the screen before the conversation.
Assassins who appeared up to version 11 remain in the save as the game's own people, and do not disappear even if you remove the MOD.

### Adventurers as assassins

When an assassin appears, there is a 50% chance that an adventurer living in the world is sent instead of a newly created person (you can change it in the settings).

```text
〈Name〉, a former companion, steps into your path. They say 〈faction〉 hired them.
                ↓ A conversation with 〈Name〉
Accept the challenge / Talk them out of it / Pay more than their fee (9,436G)
```

- Those chosen are adventurers within 10 levels of the protagonist, and former companions (of any level). Besides members of that faction, adventurers who merely obey it or do not care about it also come as hired hands. If no one fits, a new assassin is created as usual
- Adventurers who secretly resent that faction, members of other factions, companions with you now, your family, and the rival of `354_rival_adventurer` do not come
- They appear with the same strength as the protagonist (or their own, if they were already stronger). HP and blow follow the same settings as the usual assassins
- `Talk them out of it` and `Pay more than their fee` appear only for a former companion. The chance of talking them out of it depends on that person's affinity and how you parted (5 to 80%), and you can try it only once
- Someone who left with a grievance under `336_crime_overhaul` is not moved by money
- They do not die when you win. They are not seen for 90 days, and then return to their former life. How that faction regards you drops by the same amount as when you defeat the usual assassin. The lawfulness does not change
- If you lose, it is game over. However, each former companion leaves once without finishing you off

With `336_crime_overhaul` installed, a companion who belongs to a Hostile faction confides that they are torn between the two.
If they still resent it after you talk it over, they may leave or take the assassin's side when that faction's assassin comes.

## Viewing factions and affairs

When you press the MOD button (a gear) to the right of the icons at the lower left of the screen (Inventory, Settings, Character info, Crafting), the list of MOD features opens.
In a world with factions enabled, a `Factions & Affairs` (`勢力と情勢`) row appears, and when you choose it, a window opens.
The stance of each resident is not shown (you infer it from their attitude in conversation).

- On the left are cards per faction. They show the attitude toward the protagonist (Hostile, Tense, Neutral, Friendly, Ally) with a color and a five-step gauge, and also the name used within the faction, the description, the towns under its influence, and its relations with other factions
- When the attitude cannot rise because of a bounty, or because it once fell to -81 or below, the card says so
- The card of a faction with something to ask of you says in which towns' guild boards you can take it (for a faction that governs no town, towns no faction governs). Once the quest is posted, it shows the title, the town, and the days until it is withdrawn
- The upper right is recent rumors (the past year). Below each rumor, how the relations between factions changed because of it is attached
- The lower right is the history of the attitude toward the protagonist (the past year). It lists the times the attitude moved because of a conversation, a town incident, a quest, rumors of a crime, or the effect on a rival faction. For a time when the tier changed, the tiers before and after appear, like "Tense to Hostile", and for a time when it did not change, the current tier appears. For conversations, town incidents, and quests, the reason also appears
- The card area, the rumors, and the history can each be scrolled

When a new rumor appears and when the tier of an attitude changes, a red dot is attached to the upper right of the button and to the `Factions & Affairs` row (it disappears when you select the row).

## Overlap with other MODs

| MOD | What happens |
|---|---|
| `338_town_incidents` | When the protagonist resolves a town incident, how factions regard you rises or falls depending on what the quest did. An incident can also be a trigger for the situation between factions. 338 does not know about factions, so 338 works on its own too |
| `336_crime_overhaul` | If an underworld job finished with the evidence covered up becomes a rumor, how that town's faction regards you falls. If you are wanted instead, it does not fall, and only the cap on how far it can rise applies. A companion who belongs to a Hostile faction confides that they are torn between the two |
| `337_conversation_affinity` | The two judgments are carried together in the same conversation summary. The number of LLM calls does not increase |
| `321_area_chronicle` | Factions are read from the original guide text in the save, not from the guide text 321 rewrote |
| `145_fix_world_overview` | If installed, factions can be read from the world overview exactly as you entered it. If not installed, they are read from the overview the game rewrote (factions written in detail may be missing) |

## Settings

The settings are changed on the bundled screen opened from `Settings…` on the loader's settings screen.
There are tabs for settings common to all worlds and for per-world settings, and each item appears with its default and a description.

- "Use factions" and "Give this world organizations" are turned ON in the per-world tab (default OFF)
- "Give new worlds organizations" is a setting common to all worlds and has no effect in the per-world tab (default OFF)
- You can change the amount gained and lost through conversation, the amount moved when you resolve a town incident, the amount moved when you complete a quest, the interval between commissions, the share of them aimed at a rival, and the amount moved when you complete one, the share lost to rumors of a crime, the interval at which affairs move and its spread, and the number of days rumors can be heard
- You can change the probability that an assassin appears (Hostile and Tense), the share of assassins chosen from adventurers living in the world, the days until the next assassin (base, spread, and the days that must be left open), the assassin's strength (the level difference from the protagonist, the part from the lawfulness, the level cap, the HP added by the number of companions, and HP and blow when 319 is installed), and the regard and lawfulness that drop when you defeat an assassin
- The interval at which affairs move is the set number of days (default 30) randomly shifted by up to the spread in days (default 15) either way (15 to 45 days by default). The shift is decided anew each time affairs move

## When you go back to an earlier save

If you replace the save file with an earlier one and load it, changes in regard, relations, and rumors later than the date of that save are treated as never having happened.
The record file changes only when the game next saves, so if you return to the original save without doing anything, the records are still there.
If you have acted even once on the earlier save, restore the `state\` folder from your own copy together with the original save.
If you load a save from before the faction records were made, the factions are read again.

## Editing factions by hand

In a world where factions could not be read well from the setting, you can edit the faction record file by hand to add or replace factions.
The record file is `state\town_factions_ledger\<世界×主人公>.json` (UTF-8 JSON).
Edit it after closing the game (if you edit it while the game is running, the game overwrites it).

- Write the factions in `factions` (`id`, `name`, `kind`, `note`), the owners of towns in `towns` (`"town id": {"faction": "faction id"}`), the relations between factions in `relations` (`"f1|f2": {"stage": -2 to 2}`), and how the protagonist is regarded in `standing` (`{"score": -100 to 100}`)
- If you add a faction or change a town's owner, set `people` to `{}`. At the next load, the residents' stances are decided again
- Relations between factions and regard that you left unwritten are added as neutral when loading. Towns, relations, and residents' stances that point to an unknown faction are removed. What was fixed appears on the `repair:` line of the log
- A town's id is listed in the prompt at `output_data\<世界>\<主人公>\mod_town_factions_extract\` in the form `town_id 3: 街の名前`

## Troubleshooting

| Symptom | Where to look |
|---|---|
| The attitude does not change | `out\town_factions.log`. The `build: … ready:` line shows the factions, towns, and regard that were read. If it is `no factions`, two or more factions could not be read from that world's setting |
| The reading of factions is odd | The prompt and the reply remain as they are in `output_data\<世界>\<主人公>\mod_town_factions_extract\`. Items whose source text could not be found in the setting appear on the `build: dropped` line |
| How the regard moved | The `judge:` (conversation), `incident:` (town incident), `quest:` (quest), `commission:` (commission), `rumor:` (rumors of a crime), and `trend:` (affairs) lines in the same log |
| You resolved a town incident but the regard did not move | The `incident:` lines in the same log. `no move` means no faction was judged to be involved. `no readable answer` means the LLM did not answer, and it is judged again the next time days pass. If an answer comes but cannot be read three times in a row, `given up` appears and the regard does not move. The prompt and the reply stay in `output_data\<世界>\<主人公>\mod_town_factions_incident\` |
| You completed a quest but the regard did not move | The `quest:` lines in the same log. `names no faction` means no faction's name appears in the quest. `no move` means no faction was judged to be involved. `no readable answer` is the same as for town incidents. The prompt and the reply stay in `output_data\<世界>\<主人公>\mod_town_factions_quest\` |
| No commission comes, or its content does not fit the type | The `commission:` lines in the same log. The `asks for` line shows the faction, the type, and the target. `made` appears when the quest was created and recorded, and `withdrawn` when it was withdrawn. The records are `commissions` in the same record file. The generation prompt and the reply stay in `output_data\unknown\unknown\random_quest_generator\` |
| A resident's attitude does not match their stance | The `people:` line in the same log shows the number of stances per town, and the `stance:` line shows the start of the sentence added in conversation and the stance. The stance and reason that were decided are in `people` in `state\town_factions_ledger\<世界×主人公>.json` |
| The assassin does not appear, or appeared but did not stop you | The `hunter:` line in the same log. It shows the draw result (`roll`), the assassin that was created, and the reason it did not stop you (`not launched (…)`). The assassin's record is `hunters` in the same record file |
| You want to redo it | If you delete `state\town_factions_ledger\<世界×主人公>.json`, it is rebuilt the next time you load |

<!-- ja-source: 0=da39a3ee5e 1=09e8ab3236 2=4aa63bb1e1 3=1353ec8892 4=3797261938 5=884bd6e1ad 6=14159f33dd 7=9fe1f606f4 8=78715488e0 9=30efd4be53 10=9736014bc7 11=5bf6f2f030 -->
