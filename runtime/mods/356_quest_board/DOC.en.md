# `356_quest_board`: Quest board overhaul

Opening the quest list at the guild shows the "Quest Board" screen instead of a list of choices.

| Panel | Content |
| --- | --- |
| Left | The posted quests: a picture of the destination, the title, the destination, the difficulty and the reward. Scrolls when there are more than four |
| Right | The details of the quest you selected, and "Take it" |

If `336_crime_overhaul` is installed, the board of underworld jobs at the underworld office uses the same screen.

## Posted quests

Press a posted quest to show it in the right panel.

Quests with something special about them have a tag.

| Tag | Meaning |
| --- | --- |
| Main Story | A story quest of the world |
| Side Story | A chapter of the side story you are following (`359_side_stories`) |
| Town incident | Completing it settles an incident that is happening in the town (`338_town_incidents`) |
| (name) is after this | A quest another adventurer is about to do |
| Commission: (kind) | A quest a faction asked you for by name (`339_town_factions`) |
| Smuggling and so on | The kind of underworld job |
| (n) days left | Days until an underworld job or a commission is withdrawn |

Press the dotted frame with "+" to look for a new quest, as in the game.
The frame appears only when the game's choices include looking for a quest.

The board stays open while the game looks for one, and the frame changes to "Generating quest...".
When the new quest is ready, it takes the frame's place and its details appear in the right panel.
You can read the other quests in the meantime, but you cannot press "Take it".
Pressing × or outside the screen closes only the screen, and it opens again when the quest is ready.

## Pictures of destinations

The posted quests and the right panel show a picture of the entrance of the destination.
Entrances without a picture yet are drawn one at a time while the board is open, starting with the quest you selected.
Until it is drawn, "Generating image..." is shown.
The picture is also used when you arrive at that place.

Each picture takes one request to the generative AI and one image generation.
When you leave the board or take a quest, the rest are not drawn.
While the game looks for a new quest, the next picture is not started.

"No image" means the picture could not be drawn, or that drawing is turned off in the settings.
If it could not be drawn, leaving the board and opening it again makes another attempt.

## The selected quest

| Item | Content |
| --- | --- |
| Destination | The place you head for |
| Town incident | The name and stage of the incident, and what happens if it is left alone |
| Request | An outline of the quest |
| Client | Who is asking, followed by their words in quotation marks |
| Difficulty | The difficulty, how tough it is, and the difference from your level |
| Reward | The amount you receive on completion. For underworld jobs, after the multiplier |
| Stamina | How much it goes down on completion. With `142_balance_quest_stamina`, wounds from battle add to it |
| Lawfulness | How much it goes down when you complete an underworld job |
| Client / Opponent | The faction that made the request, and the faction it is aimed at |
| A faction's view of you | How much it drops if word gets out even though you had the evidence covered up (`339_town_factions`). The chance of a rumor is 50% by default, or 25% with an underworld adventurer in your party. For a commission, how much it moves on completion |
| Cover up the evidence | For underworld jobs, press to turn it on or off. When on, it is paid out of the reward and your lawfulness does not go down (`336_crime_overhaul`) |

How tough a quest is comes from its difficulty minus your level, and is only a guide.

| Toughness | Difference |
| --- | --- |
| Easy | Below -10 |
| Even | -10 to +10 |
| Tough | +11 to +20 |
| Deadly | +21 or above |

Press "Take it" and you set out on the quest right away.
When your stamina is at half or below, the game's own rule keeps the guild's board closed.

Press × or outside the screen to leave the board.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Open the quest list as a board | ON | OFF keeps the game's list of choices |
| Draw destination pictures on the board | ON | OFF shows pictures only for destinations whose entrance already has one |

<!-- ja-source: 0=da39a3ee5e 1=48a9aa6ff0 2=ea789afacb 3=52c2886ff3 4=7f9e62067b 5=3f0073467b -->
