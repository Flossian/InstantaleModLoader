# `335_player_portrait_regenerate`: Redraw the protagonist's portrait from the character sheet

In the game without MODs, the only images you can redraw are those of conversation partners, backgrounds, and the first enemy, and the protagonist's portrait cannot be redrawn after it is made.
This MOD adds a redraw button (a picture of a person's bust and a redo arrow) to the upper left of the protagonist's portrait shown when you open the character sheet.
Pressing it redraws the protagonist's portrait.
If you press it while holding Shift, it also rebuilds the appearance tags before drawing.

This is based on a proposal by MoririnJP.
The idea of redrawing the protagonist from the character sheet and the skeleton of the processing come from the protagonist's regenerate button in `408_visual_changes_based_on_equipment`, which they provided.

## Behavior

- The button follows the position and size of the portrait, and is visible and pressable only while the protagonist's portrait is shown.
  When the top edge of the portrait sticks out above the window, it is placed measuring from the top edge of the window
- The button is hidden while drawing, and returns when drawing finishes
- If another portrait (such as an NPC's when a conversation starts) is being drawn, it waits up to 30 seconds for that to finish before drawing. If it cannot wait that long, it cancels that attempt
- The AI's reply that turns the appearance into English is waited for to the end, however slow (a log line is written after 120 seconds)
- The button is added when the character sheet is opened and closed, so if you injected while the character sheet was open, it appears after you close it once

## Choosing how to draw

If "Use img2img" or "Use txt2img→img2img" is ON in the "Advanced" settings (`高度設定`) of `343_stable_diffusion`, a list of drawing methods appears when you press the button.

| List | Method | Shown when |
| --- | --- | --- |
| txt2img | Redraw as before | Always |
| img2img | Redraw using the current portrait as the rough draft (clothing patterns and colors, pose, and held items tend to remain) | 343's "Use img2img" is ON |
| txt2img→img2img | Draw in sequence with two models | 343's "Use txt2img→img2img" is ON |

- The list appears to the right of the button. When you choose, it closes and drawing starts. Pressing the button again, or opening and closing the character sheet, closes it
- When the only choice is txt2img (343 is not installed, or both are OFF), it draws immediately without showing the list
- If you press the button or the list while holding Shift, it also rebuilds the appearance tags
- The preset and strength use the values in the portrait section of 343's "Advanced" settings

## English appearance

The protagonist does not have an English appearance prompt in the save (it has only the Japanese `look_description`).
The Japanese is not passed straight to image generation (Stable Diffusion).
The Japanese appearance text is given to an LLM, which turns it into a short sequence of English tags.

- Everything visible is written as tags of 1 to 3 words (down to the color inside the hair, the eyes, expression, build, upper garment, armor, belt, lower garment, footwear, accessories, weapon). Up to 16
- It is limited to 16 so that, together with the prefix, it fits in the 75 tokens image generation can read at once
- Only elements of at most 4 words made of lowercase English letters, digits, spaces, hyphens, and apostrophes are used
- The elements it made are recorded per appearance text (up to 8). It does not request again as long as the appearance text does not change. If you rewrite the appearance text and then restore it, it returns to the earlier elements
- If you press the button while holding Shift, it requests again without using the record, and replaces the record with the new elements. If the request fails, it draws with the elements in the record
- When the tag request fails, it makes them with `create_look`, which the game uses when creating the protagonist (the gender comes from `gender`, or if absent, ♀ or ♂ from `category`)
- If no English element could be obtained either way, it does not redraw

The game's `create_look` requests "8 elements or fewer", so the LLM packs details into long phrases, and breastplates, trousers, boots, and so on that exceed 4 words are dropped here.
For that reason, from version 4 it uses its own prompt.
The contents of the request and the reply remain in `mod_335_player_look` in `output_data`.

The elements are passed as an array. The game joins the array with ", " and puts it between the prefix (`full-body, masterpiece, …` and `category`) and the suffix (`empty background, …`).

## Combination with other MODs

| MOD | When combined |
|---|---|
| `138_fix_character_image_refresh` | The redrawn portrait and face appear on screen on the spot. Without it, the old image stays until you reload the game |
| `408_visual_changes_based_on_equipment` | The look of equipment is added to the drawing in short English words |
| `121_ui_character_sheet` | A MOD that widens the character sheet. The button appears without it |
| `343_stable_diffusion` | The list of drawing methods (img2img, txt2img→img2img) appears (see "Choosing how to draw" above). Which methods can be offered and the chosen method are exchanged through the loader's integration API |

MODs do not call each other. Both pass through the same image generation function, so each works there.

## Records

One file per playthrough (world × protagonist) is placed in `state\player_portrait\`.
`looks` holds the elements per hash of the appearance text, and `look` is the last one used.

```json
{
  "looks": {
    "主人公の外見文のハッシュ": ["young woman", "messy dark hair", "short bob cut"]
  },
  "look": {
    "source": "主人公の外見文のハッシュ",
    "prompts": ["young woman", "messy dark hair", "short bob cut"]
  }
}
```

## Troubleshooting

| Symptom | Where to look |
|---|---|
| The button does not appear | Close the character sheet once and open it again. `out\player_portrait.log` |
| Pressing it does not redraw | The one-line notice on the screen ("The portrait could not be redrawn: ...") gives the reason. For details, see the `skipped:` line in `out\player_portrait.log` (no appearance text, `create_look` unavailable, no English obtained, or another portrait was still being drawn) |
| It was redrawn but the image did not change | Whether `138_fix_character_image_refresh` is installed |
| Even after redrawing, the same element is missing or the same extra thing is added | Press it while holding Shift to rebuild the tags. `rebuilding look on request` appears in `out\player_portrait.log` |

## Tests

`python tools\tests\test_player_portrait_regenerate.py`.

## Not yet verified

- The game's background image generation does not pass through the person image function, so the waiting can overlap with it.

<!-- ja-source: 0=da39a3ee5e 1=ff8644075f 2=537cd7ae2c 3=e23421e442 4=c2962625fb 5=882688c91b 6=0f73bb0d1e 7=b345d20cd4 8=bbbaf4958f 9=891b2e399e -->
