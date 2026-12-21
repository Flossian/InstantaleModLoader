# `413_quest_outfit_portraits`: Characters wear the battle outfit pictures you prepared during quests and battles

Only while you are out on a quest or in a battle, a character's pictures are replaced with the battle outfit pictures you prepared.
Back in town the usual pictures return.
You prepare the pictures.
This mod draws nothing.

## Where to put the pictures

Make a `battlecostume` folder under the character's folder (`worlds\<world>\characters\<name>\`) and put the pictures there.

```text
worlds\<world>\characters\<name>\
  battlecostume\
    reduced_color_image.png     portrait
    face_image.png              face
    expressions\
      smile.png                 expressions
      angry.png
      sad.png
      surprised.png
```

| File | Where it shows | When it is missing |
| --- | --- | --- |
| `reduced_color_image.png` | The portrait in a conversation with a party member, and on the character sheet | Portrait and expressions stay the usual pictures |
| `face_image.png` | The face in the party list at the bottom right | The face stays the usual picture |
| `expressions\<expression>.png` | Expressions during a conversation (with `347_conversation_expressions` or `404_party_talk`) | The battle outfit portrait is shown for that expression |

- Only characters with pictures are changed.
  A character without a `battlecostume` folder keeps the usual pictures
- Match the size of the file with the same name the game made (directly under the character's folder)
- Name expression files after the expression names of `347_conversation_expressions` (lower case).
  If you added expressions in `343_stable_diffusion`, those names work too.
  You can also move expression pictures drawn by `343_` here
- When the battle outfit has no picture for an expression, the usual clothes' expression is not mixed in
- `343_stable_diffusion` does not draw battle outfit pictures.
  Redrawing the usual portrait does not change the pictures in `battlecostume`
- Deleting the character's images from the game's settings screen deletes the `battlecostume` folder too.
  Keep the original files somewhere else

## When the pictures change

- From setting out on a quest until the quest ends or is abandoned
- Outside quests too, from the start of a battle until it ends
- Right after you put or replace a picture, it takes effect the next time that picture is shown again (starting a conversation, opening the character sheet, or a quest or battle starting)

There are no settings.

## Troubleshooting

- Nothing changes: check that the folder is named `battlecostume` and the files are named as in the table above.
  If `out\quest_outfit_portraits.log` has a line `<name>: outfit battlecostume`, that character's pictures are being replaced
- Expressions do not change: check that `347_conversation_expressions` is enabled and that `battlecostume\expressions\` has a png with the same name
- Still in the battle outfit in town: look for a line `<name>: usual clothes` in the same log.
  If there is none, start the conversation again or reopen the character sheet
- An expression you put does not show: if `quest_costume_portraits`, the mod this one grew out of, is installed alongside, expressions are picked by its rules again.
  The same log has a `WARN` line. Remove the `quest_costume_portraits` folder

<!-- ja-source: 0=da39a3ee5e 1=b8664d9141 2=82d2455989 3=83d78da427 4=13f0ad4e85 -->
