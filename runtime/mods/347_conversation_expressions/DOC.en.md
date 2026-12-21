# `347_conversation_expressions`: The conversation partner's expression changes with what they say

Every time a reply appears in a conversation, the expression on the partner's portrait changes to match what they say.
There are 5 expressions: neutral, smiling, angry, sad and surprised, plus any expressions you add on the settings screen of 343.
After the AI writes the reply, the MOD chooses the expression that fits that line.

- The first line of a conversation always shows the neutral face
- The expression portraits are drawn by `343_stable_diffusion`. 343 draws them only when this MOD is installed
- For characters who already exist, running the world's bulk generation draws only the expressions, leaving the portrait as it is. Redrawing with "Regenerate Image" (`画像の再生成`) on the settings screen also draws the expressions
- In bulk generation, the expressions are drawn right after the portrait. When a portrait is drawn during a conversation or the like, the portrait is shown first and the expressions are drawn in the background. Until they finish drawing, the game's own portrait stays
- For each character, as many expressions are drawn as there are expressions other than the neutral face (4 if there are only the basic expressions). Each one takes the time to draw the area around the face once (about 7 seconds with SDXL)
- Even when the expression changes, the eye color may shift slightly
- Even on a reply that is handled as a free action and has no line, the face changes to the expression the AI chose
- In the party talk of `404_party_talk` as well, the expression changes for each companion who speaks
- The strength of the expressions and the tags added for each expression can be changed under "Advanced settings" (`高度設定`) on the settings screen of 343
- You can add expressions under "Extra expressions" (`追加の表情`) in "Advanced settings" on the settings screen of 343 (name, meaning and tags). An embarrassed face (`shy`) is included from the start as an example, and you can delete it too. The meaning becomes the explanation passed to the AI. Once you save, it is chosen from the next conversation without restarting the game
- An expression whose tags are left empty is neither drawn nor chosen
- For characters who already exist, expressions you added and expressions whose tags you changed are drawn at the next bulk generation

The expression portraits are placed in the same folder as the game's portraits (`worlds\<世界>\characters\<名前>\expressions\`, that is, `worlds\<world>\characters\<name>\expressions\`).
When you redraw a portrait, the previous expressions are no longer used.

## Using pictures you prepared yourself

The expression portraits can also be pictures you prepared with an outside image generator or drew by hand.
Put a png named after the expression in the same folder.

```text
worlds\<世界>\characters\<名前>\expressions\
  smile.png  angry.png  sad.png  surprised.png
```

- A picture you placed is shown as it is when that expression is chosen.
  Match its size to the game's portrait (`reduced_color_image.png`)
- 343 does not draw an expression that has a placed picture, and does not delete the picture.
  It draws only the expressions you did not place
- They are shown even without 343.
  What can be chosen is the four basic expressions without 343, and with 343 the expressions that have tags in its settings
- After you redraw the portrait, the pictures you placed are still shown.
  Replace them yourself when they no longer match
- To have 343 draw an expression again, delete the picture you placed
- If you overwrote an expression 343 drew earlier with your own picture, that picture may also be deleted when the portrait is redrawn, when that expression's tags are changed, or when that expression is taken off the list.
  If you place it again after the redraw, it stays

## Troubleshooting

| Symptom | What to do |
|---|---|
| The expression does not change | Look at the `表情差分 [名前]` (expression variants [name]) lines in `out\stable_diffusion.log`. If there are none, that character's expressions have not been drawn yet (for a character who already exists, run the world's bulk generation or redraw with "Regenerate Image"). They are not drawn unless the image generation is the sdcpp type |
| The expressions were drawn but the face does not change | The `widened` lines in `out\conversation_expressions.log` and the `smile (id): …` line for each reply. If there is a `WARN` line, the shape of the reply changed in a game update |
| The expression is too strong or too weak | "Redraw strength" (`描き直しの強さ`) under the expression variants in "Advanced settings" on the settings screen of 343. The larger it is, the clearer the expression, but the further it moves from the original face (the default is 0.35 for SDXL and other models, and 0.5 for SD1.5 models) |

<!-- ja-source: 0=da39a3ee5e 1=df4b407845 2=38e2dc531d 3=d4463a5276 -->
