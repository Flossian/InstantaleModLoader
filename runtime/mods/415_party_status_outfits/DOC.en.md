# `415_party_status_outfits`: Adds a companion status screen, lets you watch companions unnoticed and change your party's outfits

Clicking a companion's card at the bottom right opens a small menu instead of starting a conversation at once.
The menu shows the companion's portrait, HP, level, current status effects, relationship and affinity.

| Button | What it does |
|---|---|
| Talk | Starts a conversation as before |
| Watch | Lets you see what the companion is doing without being noticed |
| View status | Opens the screen with that companion's status |

Press the × at the top right or anywhere outside the menu to close it without doing anything.
It also works during a quest.
During a battle, in the middle of a conversation, while another window is open, and while text or a reply is on its way, the menu does not open and the game behaves as it did before.

## The status screen

Read a companion's status on one screen, without starting a conversation.
The only thing you can change here is the [outfit](#outfits), and nothing is written to the save.

Besides the menu on the card, you can open it from "Companion Status" in the list of the mod button at the bottom left.
Choose a companion in the list on the left, and the portrait in the center and the details on the right change to that companion.

| Item | What it shows |
|---|---|
| HP, Status | Current HP, injuries, and status effects |
| Level, Exp | Exp is shown as "current/needed for the next level", like your own Exp at the bottom left. Both come from the game's own calculation, and the level goes up a little before the bar is full. A companion who has just joined may not yet have the experience that matches their level, so the value can start below zero |
| Job | Adventurer, Innkeeper and so on. A job given by a mod or another tool is shown as it is |
| Age | Shown only once it has been decided. The game makes every generated character 20, so nothing is shown for a character who is still 20 |
| Relationship, Feelings | Their relationship with you, affinity, how many times you have talked, and how they feel about you |
| Abilities | The scores with bonuses added. If there is a bonus, it is shown in parentheses |
| Skills | Uses left, element, and description. "Normal Attack" (`通常攻撃`) and "Escape" (`逃げる`) are not listed |
| Equipment | Weapons, armor and accessories they are wearing |
| About, Personality | The texts that introduce the character and describe their personality |
| Attack, Magic, Defense | Shown below the abilities, only when "Show hidden information" is on. These are the values used in battle calculations. They come from ability scores and level, and do not include equipment. Point at one to see its formula |
| Appearance, Way of speaking | Shown only when "Show hidden information" is on |
| Past | What has happened to them so far, newest first. For a long entry only the beginning is shown, and clicking it opens that entry |

It does not open when you have no companions or during a battle.

## Outfits

You can dress your own character and your companions in portraits you prepare yourself.
For a companion who has outfits, an "Outfit" row appears below the portrait on the status screen.
For your own character, the row appears at the foot of the portrait on the character sheet.
Choose one with the arrows and they change on the spot. You can also go back to "Usual clothes".
Point at the name of the outfit to see its [description](#where-to-put-the-images).

After changing, the portrait in conversation, the face in the companion panel and the expressions all use the images of that outfit.
In conversation, a companion knows what they are wearing.
The people you talk to are not told what your own character is wearing.
The chosen outfit is remembered for each world and player character, separately from the save.

### Where to put the images

This mod does not draw images.
Make an `outfits` folder in the character's folder (`worlds\<world>\characters\<name>\`) and put portraits in it.
Each image is one outfit.

```text
worlds\<world>\characters\<name>\
  outfits\
    Dark green cloak.png        The portrait. The file name becomes the name of the outfit
    Dark green cloak.txt        A description of the outfit (optional)
    Dark green cloak\           A folder with the same name as the portrait (optional)
      face_image.png            The face in the companion panel. Without it, the usual face stays
      expressions\
        smile.png               An expression. Without it, the portrait of the outfit stays
```

- Portraits can be png, jpg, jpeg or webp.
  Match the size and proportions to `reduced_color_image.png` in the character's folder.
  A png with a transparent background looks the same as the game's own portraits
- Write a description in a `.txt` with the same name as the portrait.
  It can be any length. It is only shown on screen and is not used in conversation
- The name of a companion's outfit is told to the companion as it is.
  A name that describes the look, such as "Dark green cloak with a silver wolf clasp", comes up in conversation more readily than "Outfit 1"
- Faces and expressions are png.
  Name expression files after the expressions of `347_conversation_expressions`
- After adding images, open the status screen or the character sheet again and you can choose them
- If you delete that character's images in the game's settings, the `outfits` folder is deleted too.
  Keep the original files somewhere else

## Watching

- The companion does not speak to you. Two or three sentences describe their actions, gestures and expression, to suit the place, what has just happened, their personality and their condition
- When you choose "Talk" or speak to them from the text box, they notice you for the first time and it becomes a normal conversation. What you saw while watching is part of the conversation
- If you choose "Finish" without saying anything, it is not kept in their memory or in the number of times you have talked
- If you load a save made while you were watching, you carry on from there

## Together with other mods

| Mod | What it adds |
|---|---|
| Both `333_equipment_slots` and `402_party_inventory_transfer` | "Inventory" appears to the right of the Equipment heading. Press it to transfer items with that companion, and to change what they have equipped |
| `413_quest_outfit_portraits` | A companion with a battle outfit wears it during quests and battles, then goes back to the outfit you chose. You cannot choose an outfit while the battle outfit is worn |
| `335_player_portrait_regenerate` | While your own character wears an outfit, the button to redraw the portrait is not shown. It returns with "Usual clothes" |
| `347_conversation_expressions`, `404_party_talk` | The expression images of the outfit are used in conversation |
| `132_npc_variety` | Characters are given an age that suits them, and it appears in the Age row |
| `345_date_display` | Dates in the Past section become calendar dates. Without it, they are the number of days since the game began, such as `Days 414–472` |

## Settings

| Setting | Meaning |
| --- | --- |
| Open a menu when a companion's card is clicked | Off: a conversation starts at once, as in the original game, and "Watch" is not available. The status screen still opens from the button at the bottom left |
| Show the portrait in the menu | Off: a smaller menu without the portrait |
| Describe what they are doing | Off: only a line saying they have not noticed you appears, with no wait for the AI to write. "Keep watching" does not appear |
| Show the other buttons while watching | Normally only "Talk" and "Finish" appear. On: the buttons of a normal conversation, such as transferring items, and "Keep watching" appear too. "Keep watching" describes them again a little later, and you can choose it as many times as you like |
| Show personality and past | Off: the Personality and Past sections are hidden, if you would rather learn about them by talking |
| Show hidden information | Off by default. On: shows appearance, way of speaking, attack, magic and defense, which the game itself never displays |

## Troubleshooting

| Symptom | What to do |
|---|---|
| You chose to watch, but the companion spoke to you | The model did not follow the instruction. Choose "Finish" and start again from the card |
| The "Outfit" row does not appear | Check that the folder is named `outfits` and that the portrait is directly inside it |
| "You lost sight of them for a moment" appears | No reply came from the model. Choose "Keep watching" again |

<!-- ja-source: 0=da39a3ee5e 1=ca65eea99e 2=53f5c0a699 3=381c4fa704 4=9a8fb16631 5=8c076d923b 6=53c676aa21 7=762be0b3ef 8=26291e0180 -->
