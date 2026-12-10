# `128_item_image_variety`: Spread item image choices across similar candidates, add pictures for weapons, armor, clothing and consumables the stock art lacks, and show stock pictures as redrawn versions

An item's image is chosen as the single picture most similar to the appearance text (one English sentence) generated with the item.
There is no randomness, so for item kinds whose appearance text is formulaic, the choice concentrates on the same image (in measurements, 35 of 52 potions had the same single image. For the figures from the investigation, see
VERIFICATION.md §3.26).

This MOD keeps the "appearance text -> image" mapping table per world in
`state\item_image\<world>.json` (version 6).

- Getting the same item again gives the same image. The same drop from the same enemy comes to selection with the same appearance text
  saved when the quest was generated, so the table returns the same image.
  When images are added or redrawn and the table's image drops out of the candidates for that appearance text, it is chosen again from the next item you obtain (version 12. The images of items you already have do not change)
- For an appearance text seen for the first time, it assigns an image not yet used
  from among similar candidates (at least a set fraction of the top 1 similarity, up to the maximum count). "A different name but the same image" disappears here
- The table is kept in a file, so it works across restarts and sessions. There is no randomness,
  and the same history and the same steps give the same images

It also bundles an extra dictionary that attaches descriptions to 305 images not in the embedded dictionary,
and adds them to the choices.
The breakdown is document 105 / creature_part 171 / mushroom 28 / accessory 1.
These 305 images are never chosen in the game without MODs.

It also adds images of weapons, armor, clothing, accessories, consumables, parts and materials that the game's own art lacks.
In the game without MODs, if you obtain a rifle you get the image of a spear or a sword, if you wear a uniform you get the image of armor, and a bandage gets one of the four medicine images.
Weapons are 1.5 times the game's weapon sizes (small 48x48, medium 48x96, large 48x144, polearm 48x192, throwing 48x48), armor and accessories are 64x64, and consumables and parts are 48x48, 1.5 times the game's materials.
The number of cells occupied is decided by the item kind, so every one is drawn in the same cells as the stock art.
For body items, I looked at the images and sorted them: items that protect the body, such as armor and bulletproof vests, go to body armor, and shirts, jackets, cloaks and robes go to clothing.
The images were made from single pictures created with an image-generation AI.

The added images are divided into 58 categories grouped by item kind and genre (guns: cyberpunk, weapons: medieval, armor: school and school uniforms, and so on). For each category you choose one of three ways of using it.

| Usage | How it is chosen |
| --- | --- |
| Do not use | Images of that category are never chosen |
| Mix with stock images | They go into the same candidates as the game's art. The variety of sword and armor images increases |
| Use only when similar | Only when the image most similar to the appearance text is in that category and is clearly more similar than the game's original images, it is chosen from within that category. This prevents things such as a uniform image attached to a "linen tunic" in a dark fantasy world |

| Kind | Genre | Count | Default usage |
| --- | --- | --- | --- |
| Guns | Cyberpunk | 88 | Only when similar |
| Guns | Corporate | 122 | Only when similar |
| Guns | Fantasy | 52 | Only when similar |
| Guns | Futuristic | 48 | Only when similar |
| Guns | Modern | 52 | Only when similar |
| Guns | Muzzle-loading | 42 | Only when similar |
| Guns | Shotgun | 50 | Only when similar |
| Guns | Sniper rifle | 38 | Only when similar |
| Guns | Explosives | 36 | Only when similar |
| Weapons | Medieval | 272 | Mix |
| Weapons | Magic | 178 | Mix |
| Weapons | Magic and other genres | 72 | Only when similar |
| Weapons | SF | 300 | Only when similar |
| Weapons | Japanese-style | 105 | Only when similar |
| Weapons | Modern and SF | 39 | Only when similar |
| Weapons | Post-apocalyptic | 40 | Only when similar |
| Weapons | High fantasy | 10 | Mix |
| Weapons | Dark fantasy | 10 | Mix |
| Armor | Medieval | 290 | Mix |
| Armor | Fantasy | 150 | Mix |
| Armor | High fantasy | 146 | Mix |
| Armor | Dark fantasy | 233 | Mix |
| Armor | Magic and SF | 24 | Only when similar |
| Armor | Early modern | 237 | Mix |
| Armor | Accessories | 182 | Mix |
| Armor | School and school uniforms | 245 | Only when similar |
| Armor | Modern | 323 | Only when similar |
| Armor | Cyberpunk | 311 | Only when similar |
| Armor | SF | 193 | Only when similar |
| Armor | Steampunk | 125 | Only when similar |
| Armor | Post-apocalyptic | 145 | Only when similar |
| Armor | Western | 118 | Only when similar |
| Armor | Japanese-style | 188 | Only when similar |
| Armor | Military and ceremonial uniforms | 122 | Only when similar |
| Machine parts | SF | 172 | Only when similar |
| Machine parts | Steampunk | 75 | Only when similar |
| Machine parts | Magitech | 144 | Mix |
| Food | Rations | 113 | Only when similar |
| Food | Ingredients and travel food | 294 | Mix |
| Food | Cooked dishes | 482 | Only when similar |
| Food | Early modern | 34 | Only when similar |
| Medical supplies | Fantasy | 186 | Mix |
| Medical supplies | Modern and SF | 252 | Only when similar |
| Medical supplies | Early modern | 10 | Only when similar |
| Materials | Magic | 200 | Mix |
| Materials | Monsters | 237 | Mix |
| Materials | Modern and SF | 133 | Only when similar |
| Tools | Travel tools and curiosities | 217 | Mix |
| Tools | Genre tools | 114 | Only when similar |
| Tools | Japanese-style | 134 | Only when similar |
| Treasures | Fantasy | 185 | Mix |
| Treasures | Modern and SF | 99 | Only when similar |
| Treasures | High fantasy | 10 | Mix |
| Treasures | Dark fantasy | 10 | Mix |
| Treasures | Early modern | 10 | Only when similar |
| Documents | Modern and SF | 81 | Only when similar |
| Documents | Medieval and fantasy | 50 | Mix |
| Documents | Early modern | 10 | Only when similar |

Tested on 331 appearance texts of swords and spears, a gun image was attached in only one case: an SF greatsword with an embedded glowing core.

An image is chosen by the one-sentence English appearance text (the appearance text) that the LLM writes when it makes the item.
For items obtained through game events (picking up a keepsake, examining an altar and so on), the game does not specify in its prompt how to write the appearance text, so it comes back in Japanese and an image unrelated to the item is attached.
This MOD adds one sentence, "write the appearance text in English", to the event-judgment prompt.

The item kind (tool, medicine, material and so on) is decided by the game together with the appearance text, so a bandage may come as a tool and dynamite as a potion bottle.
When nothing in that kind's images fits, it also searches the images of other kinds of the same size (one cell) (`Search other item kinds` (`部位をまたいで探す`). Default ON).
It crosses over only when the most similar image of that kind clearly does not fit and an image of another kind clearly does.
Only the image changes; the item kind and the slot it can be equipped in do not change. Weapons and armor do not cross over (the image size differs by kind).
A copy of the image used is placed in `state\item_image_cross`.

Similarity between the appearance text and an image is compared over the whole sentence, so if the color or material is the same, things can be judged close even when the objects differ (a leather pouch for a leather belt, a longsword for a short spear).
If you turn `Ask the AI to check the kind of object` (`物の種類を AI に確かめる`) ON, the descriptions of the top 10 closest images are shown to an AI, which is asked for the images of the same kind of object as the appearance text and, among them, the single best match (default OFF).
If the closest image is that one, only images of different kinds are removed from the candidates (spreading to similar images is the same as when OFF).
If it is a different image, the single image the AI answered is attached.
Querying the AI adds one short request for each item that appears for the first time (with a cloud AI, that costs money).
When there is no image of the same kind in the top 10, the order of closeness is recomputed using only the object's name the AI wrote in the same answer (such as `散弾銃` (shotgun), without colors and decoration), and that image is attached.
For an item where words of decoration pushed the matching image out of the top ranks (a shotgun wrapped in frost and light getting a sword image, for example), this gives a matching image.
When there is no close image even by the object's name, or when the AI does not answer, the image is the same as when OFF.
Images attached before turning it ON stay as they are.

The game's original images are not matched in style with the added images.
So this MOD bundles images in which the original pictures are redrawn in the style of the added images, with the same object in the same orientation, and shows them in place of the originals (`Show stock images as redrawn versions` (`素の絵を描き直しで見せる`). Default OFF).
The redraws were also made with an image-generation AI.
Images with no redraw appear as the original.
What changes is the images shown on the inventory, equipment, trade and crafting screens, and the images of items you already have change too.
The save keeps the path of the original image, so if you turn the setting OFF or remove the MOD, the original images return.
When choosing too, redrawn images are compared by the description of the redrawn image.
Even for images whose original description pointed to a different object than the image (a pile-of-plates image described as a snake, for example), the image shown on screen is chosen to match the appearance text.

There are two settings to reduce images that do not match the appearance.

- `Max similarity gap from top1` (`候補にする類似度の差の上限`) (default 0.05). Images farther than this gap from the most similar image are not made candidates.
  To avoid getting the same image as another item, the choice is spread among the candidates, so if the range of candidates is wide, an image that clearly fits worse than the most similar one gets attached
- `Penalty for a different color or material` (`色・材質が違う絵を下げる量`) (default 0.05). When the color words (red, blue, gold and so on) or material words (iron, wood, glass, leather and so on) differ between the appearance text and the image description, that image is treated as less similar by that amount.
  This reduces cases such as an orange vial getting attached to a "pale blue vial".
  Only images whose description is known (added images, images in the extra dictionary, redrawn images) are compared, and if no image of the matching color exists, an image of a different color is also chosen.
  It works only when `Show stock images as redrawn versions` is ON (when OFF, the color of the original images is not known, so only the added images are lowered)

The images of items you already have are not changed.
It affects only what is newly generated after installing the MOD.

You change the settings on the MOD's settings screen (`Image categories and list` (`絵の分類と一覧`)).

- You decide how each category is used. The All Worlds settings work in every world, and the Per World settings override the All Worlds settings in that world only.
  For example, you can set guns to unused for all worlds and use guns only in a modern world
- If you put a genre weight (0 to 1) per world, images of categories that fit that genre are more likely to be chosen.
  For an SF world you put "SF 1, Cyberpunk 0.5", and for a Japanese-style world "Japanese-style 1".
  Medieval is for medieval items without magic, and Fantasy is for items with magic elements. For a sword-and-sorcery world add "Medieval 1, Fantasy 1", and for a dark world "Dark fantasy 1". All defaults are 0 (the selection works as before)
- On the `Genre fit` (`ジャンル内の重み`) tab you can change how well each category fits each genre (defaults are bundled; `Reset to Defaults` brings them back).
  The selection adds "the world's genre weight × the category's genre-fit weight × the similarity added at weight 1 (default 0.15)" to the image similarity
- On the `Gallery` (`画像一覧`) tab, choose a category, a source sheet (the original single picture grouped into the category; `All` can also be chosen) and a type to view those images side by side. Hovering the mouse over an image shows the one English sentence compared when choosing. `Background` switches the ground behind the images among light gray, black and the game's dark green
- Images of unused categories are no longer attached to newly obtained items. Items that already have such an image keep showing it
- Per World settings take effect from the next time an item is made, even with the game open

| Symptom | What to do |
| --- | --- |
| Nothing changes | Check whether `chose` lines appear in `out\item_image.log`. If not, the hook is not working |
| Images appear that do not match the appearance and the description | Lower `Max similarity gap from top1` (the closer to 0, the more only images close to the most similar one remain). If the color or material is different, raise `Penalty for a different color or material`. If `for '…'` in `out\item_image.log` is in Japanese, the appearance text came back in Japanese (another MOD's prompt that makes the LLM create items does not tell it to write the appearance text in English) |
| The same images still keep appearing | The stock of that item kind may be small in itself (medicine has only four). Look at the `qualified` count in the log |
| An item with an added image now has an empty image | Images removed because they were redrawn in a version update are automatically replaced with the most similar current image of the same kind when loaded, or when the item is shown on the inventory, equipment or trade screens (a `retired:` line appears in the log). Otherwise, if you remove this MOD or delete that category's folder (`images\<category>`), items with images from it end up with no image (the images are in the MOD's folder). Put it back and the images come back too |
| You do not need any of the images of a category | Set that category to "Do not use" on the settings screen. If you also want to reduce the size, you may delete `images\<category>` and `data\<category>` (the MOD still works after deleting them) |
| You want to reset the history and start over | Delete that world's `state\item_image\<world>.json`. You may also delete the file if it remains after you deleted a world |
| The game's original images are not redrawn | Turn the `Show stock images as redrawn versions` setting ON (default OFF). Images that do not change even with it ON have no redraw yet. An image shown as a redraw gets a `redraw: shown` line in `out\item_image.log` |
| An image of a different kind from the item got attached (an image of a creature material on a medicine vial, for example) | It is an image attached by `Search other item kinds`. The `chose` line in the log carries `from <kind>`. If you do not want it, turn it OFF in the settings (images already attached stay as they are) |
| The color and material match but the object is different (a pouch for a belt, for example) | Turn the `Ask the AI to check the kind of object` setting ON. Replaced images are recorded in the `kind: top1 …` line of the log, and items for which no image of the same kind existed in the `kind: no picture of the same kind` line |

<!-- ja-source: 0=da39a3ee5e 1=38c5f5f149 -->
