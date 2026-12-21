# `343_stable_diffusion`: Override Stable Diffusion resolution, sampler, model and prompts

The game draws a portrait as a rough draft at 256x512 and then redraws it at 512x1024, draws backgrounds at 1024x512,
and draws enemies and monsters at 512x512 (enemies only in one stage).
The sampler is also fixed per stage, and neither can be changed from the settings screen.

This MOD rewrites those values at a single exit that every backend passes through.
The aspect ratio is kept, so images are not distorted.

You specify them separately by kind and by stage.

| How it is divided | What you can specify | Where it is known |
|---|---|---|
| Portrait / enemy and monster / background | The resolution for each | The entry function (enemies go through `generate_enemy_image`) |
| First stage / second stage / LCM stage | The sampler for each stage | The function in the layer above (first stage for `generate_image_anime`, LCM stage for `generate_image_real_lcm`) |

Portraits and enemies go through the same generation function, so a stage's sampler setting applies to both.
Only the resolution is known at the entry, so it can be specified separately.

| Setting | Default (as in the game) | Meaning |
|---|---|---|
| Portrait short-side target / long-side limit | 512 / 1024 | Enlarges while keeping the aspect ratio. If it hits the long-side limit before the short-side target, it stops there |
| Enemy and monster short-side target / long-side limit | 512 / 512 | Enemies are drawn as a square 512x512 in one stage (separate from portraits). Can be specified separately from portraits |
| Background short-side target / long-side limit | 512 / 1024 | The game draws backgrounds at 1024x512 |
| First stage method / steps / cfg / scheduler | euler_a / 20 / 8.0 / default | Portraits and enemies (the finishing pass at the `highres` quality, the rough draft at `highres_upscale`) |
| Second stage method / steps / cfg / scheduler | dpmpp2m / 15 / 7.0 / karras | The redraw of portraits and enemies. Only this stage has the karras scheduler |
| LCM stage method / steps / cfg / scheduler | lcm / 5 / 1.0 / default | The stage that backgrounds and enemies/monsters go through. The settings favor speed, so if you change the method, raise steps and cfg too |
| Folders for checkpoint / TAESD / VAE / LoRA | Empty (as in the game) | Point to them when moving to an SDXL model. Keep the families matched |
| Remove LoRA tags from the prompt | Off | Removes only the tags the game inserted. Tags swapped in by rules, or tags you added, remain. Turn ON when moving to SDXL |
| Build without passing a VAE | Off | A workaround for when the colors do not match after replacing TAESD |
| Fix to match the model family | `auto` | Tells SD1.5 / SDXL apart from the contents of the checkpoint, and fixes only combinations that would break (VERIFICATION.md §3.65) |
| Change sizes on the diffusers family too | Off | The way of converted models such as `diffusers_openvino`. If ON, rebuilding the model may use up RAM. If you use it, limit sizes to one (do not specify different sizes per kind) |
| Build without using TAESD | Off | Decodes with the VAE. Slower, but the image comes out |

All defaults are measured game values, and items left at their defaults write nothing to the game.
This is so that, when the game changes a value in an update, it is not overwritten with this MOD's old default.

Even if you raise the short-side target, if it hits the long-side limit first, it stops there.
For example, even if you set the portrait's short side to 832, nothing changes if the long-side limit stays at 1024.
To actually enlarge, raise the limit proportionally too (832 / 1664).
Sizes are rounded to multiples of 64 and stop at 2048 per side.

Only images made from now on are affected, and existing images can be remade by regenerating.
The rewritten values are written one per line to `out\stable_diffusion.log`.

Sizes, samplers, the safety valve, and rules are reread at every generation, so if you save on the tool screen, they apply from the next image.
You do not need to inject again (the same as the original MOD's hot reload).
Only the model folders take effect when you inject after restarting the game.
They can be written only at the moment the pipeline is built, and the game builds it only once per process.
Even if you return to the title and choose a world again, it is not rebuilt
(measured: when `txt2img_pipe` already exists on entering `set_ai_models`, `load_sd_pipeline` is not called. All 7 times).
When the override has not arrived, a warning is written to the log just once.

```text
sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image [portrait/stage1] width: 256->448 height: 512->832
```

## Next images (the band at the top of the tool screen)

Above the tabs of the tool screen, "Next images" is shown per kind.
Whichever tab you change a value on, this band changes before you save.

| Field | Contents |
| --- | --- |
| txt2img | The model drawn in normal generation and in `Regenerate Image (txt2img)` (`画像の再生成(txt2img)`), and where it was decided (game default, override, preset) |
| Size | The size passed to the exit with txt2img. For a quality where portraits are drawn in two stages, the second stage's size |
| Sampler | The sampler of the stage txt2img goes through. When drawing SDXL on the LCM stage as in the game, the value fixed by the safety valve |
| img2img | The model drawn with `Regenerate Image (img2img)`. If the setting it uses is OFF, "Off" |
| txt2img→img2img | The first and second models. If the setting it uses is OFF, "Off". Kinds where "Use for normal generation too" is ON get "(normal generation too)" added |

"Game default" is the model chosen in the game.
Its name is shown only once, below the table.
On the diffusers family, img2img and txt2img→img2img show "Unavailable".

Below the table, the following are also shown.
- The last images drawn (log): the last one per kind remaining in `out\stable_diffusion.log` (time, method, preset, size)
- Settings that are not in effect now, and the reason
Examples of settings not in effect:

- The values on the Resolution and Sampler tabs when every kind is drawn with a preset
- The sampler of a stage that the game's quality does not pass through (the first and second stages when portraits are also drawn on the LCM stage at that quality)
- Assignments left over while "Presets per image kind" is OFF
- Advanced settings, sizes, and sampler methods on the diffusers family
- Model overrides, which do not take effect until you restart the game

Which stage is passed through is decided by the method and quality in the game's `config.json`.
The qualities that have been measured are `highres_upscale` (portraits in two stages), `highres_faster` (the LCM stage once), and `highres` (portraits and enemies in the first stage once), and for other qualities the stage from the last run remaining in the log is used to fill in.
If there is no last run either, "Stage unknown" is shown.

## Why the MOD holds the model specification

The game also has a model selection, but you can choose only from inside the game folder.
What goes into `config.json` is a name like `model_name: "sotemix_v30"`, and
what is passed to the pipeline is `runtime/models/sd15/checkpoints/<名前>.safetensors` (measured).

| What you want to do | Is the in-game selection enough? |
| --- | --- |
| Switch between the bundled SD1.5 models | Enough |
| Use an SDXL model placed outside (several GB) | Not enough. A copy into the game folder is needed |
| Use TAESDXL | Not enough. The only way is to overwrite the bundled TAESD |
| Put LoRAs for SDXL in a separate folder | Not enough |

Not touching the game's files is the purpose of this MOD, so
specifying the folders for the checkpoint, TAESD, VAE, and LoRA is the central feature of this MOD.
The default is empty (as in the game), and it takes effect only when you point to something.

Whether the in-game selection reaches the pipeline has not been measured
(even in a case where it was said to be chosen, `config.json` stayed at the original name, and what was built was the original model).
Even if it does reach it, the three in the table above do not change.

## Model folders (`state\stable_diffusion\models\`)

To avoid touching the game's folder, the location for models placed outside is fixed.

```text
state\stable_diffusion\models\sd15\checkpoints\  taesd\  vae\  lora\
state\stable_diffusion\models\sdxl\checkpoints\  taesd\  vae\  lora\
```

The folders are divided by family first.
The breakage (the whole process crashes) happens from a mismatch of families, so
the contents of one folder are made to always be a matching set.
The names inside are the same as the game's `runtime\models\sd15\...`, to reduce what needs explaining.
They are gathered under the same `state\stable_diffusion\` as the lists of presets, rules, and tags.
They are not divided by the MOD's folder name (because they could no longer be found if the number changes when the MOD is promoted to official).

Up to v1.18.0 they were placed in `state\models\`.
When you open the game or the tool screen, they are moved to the new folder, and settings and presets that still point to the old folder are also read as the new folder.
A file whose same-named file already exists in the new folder is left without being moved.

If the checkpoint folder contains a file that cannot be read as that family (such as Stable Cascade), it is shown in the folder field of the tool screen.
The SDXL preset does not choose it.

From `Models` (`状態 / モデル`) on the tool screen, you can open the folder, count the contents, and
download the TAESD decoder.
The download sources are `madebyollin/taesdxl` on HuggingFace (for SDXL) and `madebyollin/taesd` (for SD1.5.
The same as the one bundled with the game), both MIT and about 9.8MB.
In environments where it cannot be fetched, the URL, folder, and name are shown on screen (you can put it in by hand).
A file being written is written to `.part` and then swapped in, so even if it fails, the folder is not left dirty.
The download runs on a separate thread, and the screen stays responsive meanwhile (only the download button cannot be pressed).

## Moving to an SDXL model

A combination that worked in the real game (2026-09-18). The top four are required (the size is up to you).

| Setting | Value | Why it is needed |
| --- | --- | --- |
| Override the checkpoint | An SDXL `.safetensors` | You can also choose it in the in-game model selection, but pointing to it here is more reliable |
| Override the TAESD decoder | A TAESDXL `.safetensors` | Cannot be decoded if the family differs. An absolute path outside the game folder is fine |
| Remove LoRA tags from the prompt | On | If the SD1.5 LCM LoRA that the game inserts is applied, the whole process crashes |
| LCM stage method / steps / cfg | `euler_a` / 24 / 5.0 | With the game's `lcm` / 5 / 1.0 as they are, the image collapses into magenta |
| Portrait short side / long side | 1024 / 2048 (as you like) | SDXL was trained at around 1 megapixel, so larger suits it. Not required (it comes out correctly even at 0.52 megapixels) |

The VAE can stay SD1.5 (decoding goes through TAESD).
None of the game's bundled files are rewritten.

> Applying an SDXL LoRA to an SD1.5 model also crashes the whole game. Keep the families matched.

## Custom presets

On `Models` of the tool screen there is `Custom presets` (`カスタムプリセット`).
You can save the current settings as a preset with a name, and load it later.
Use it to switch a set of checkpoint, TAESD, resolution, and sampler together, such as SD1.5 and SDXL.

| Operation | What it does |
| --- | --- |
| Save as preset | Saves the current settings under the "Preset name". If the preset name is empty, it overwrites the selected preset (it asks for confirmation before overwriting) |
| Load | Loads the selected preset's values into the fields. Just loading does not apply them. Check the contents and press "Save" |
| Delete | Deletes the selected preset (it asks for confirmation) |

What is saved is only the settings (the folders for checkpoint, TAESD, VAE, and LoRA, the resolution, the sampler, removal of LoRA tags, the safety valve, and so on).
Prompt rules are not included. Rules switch per model in the "Per model" rows.
If you load a preset whose files such as the checkpoint cannot be found, a message about that appears.
A change to the folders for checkpoint, TAESD, VAE, and LoRA takes effect when you restart the game after saving (the same as "Model folders" above).
The save location is `state\stable_diffusion\presets.json`.

### Presets per image kind (for advanced users)

Portraits, enemies, and backgrounds can each be drawn with a different custom preset.
Use it to draw them separately, such as an SDXL model for people and SD1.5 models for backgrounds and enemies.
Open "Presets per image kind (advanced)" in `Models`, turn ON "Use presets per image kind", and then choose a preset for each kind.
A kind set to "(No preset)" is drawn without a preset (the model override and the values on the other tabs).

A kind that has been assigned is drawn with that preset's checkpoint, TAESD, resolution, sampler, and removal of LoRA tags.
The "Per model" rules are also selected by the model that draws that kind.

It loads one more model besides the game's model. That uses more VRAM.
If VRAM is insufficient, image generation becomes very slow or the game crashes. Take particular care when a local LLM is running on the same GPU.
The assignment takes effect from the next image after you save (no game restart needed). The first image of each kind is a few seconds slower because the model is loaded.
A model that is no longer assigned is unloaded the next time another model is loaded.
If the assigned preset cannot be found, it draws without a preset.
If you turn "Use" OFF, every kind is drawn without a preset while the assignments are kept.

## Fixing prompts to suit the model

The game's image prompts are written for SD1.5 anime models.
SDXL models differ in which words work, depending on how the descriptions they were trained on are written.
Even among SDXL, Illustrious and NoobAI are trained on Danbooru tags, Pony on tags such as `score_9`, and plain SDXL on ordinary English sentences.

On the "Per model" tab of the tool screen, you can keep rules tied to a model.
If you write `sdxl` / `sd15` in the "Model" field, it is a family, and other words select by part of the checkpoint's file name (such as `novaAnimeXL`).
`/` means any one of them, and `!` excludes (`sdxl/!pony`).
Illustrious and Pony are both `sdxl`, so if you want to separate them, write by file name.
Rows on other tabs apply to every model.

The template buttons above the tab insert a bundle of rows with the current checkpoint's file name as the "Model".
Inserting the same template again replaces the previous rows.

| Template | Portrait | Background | Enemy |
| --- | --- | --- | --- |
| Illustrious / NoobAI family | Changes the quality tags to the Illustrious form, adds `1boy` / `1girl` and `simple background`, and removes `wallpaper` and `empty background`. The negative gets words for breakdown and `monochrome, greyscale` | Puts `no humans, scenery` at the head. `indoor` becomes `indoors` | Changes the quality tags and removes `creature`. Removes `anime` from the negative |
| Animagine XL 4.0 | Puts the quality tags `masterpiece, high score, great score, absurdres` at the end and `1boy` / `1girl` at the head. The negative gets `low score, bad score, average score`. Otherwise the same as above | Quality tags at the end | Quality tags at the end. Adds `simple background`, and removes `detailed background` from the negative for large enemies (leaving it makes the image break down) |
| Pony family | The quality tags are `score_9, score_8_up, score_7_up, source_anime`, and the negative gets `score_6, score_5, score_4`. Makes the game's negative `(nsfw, worst quality, low quality:1.4)` unweighted (the image breaks down on some models). Otherwise the same as above | The same | The same |
| Plain SDXL | Removes `wallpaper` and `empty background` and adds `plain black background` | As is | As is |

### Word replacement and matching against Danbooru tags

The elements of the game's images are written in English by the LLM, so many phrasings are not Danbooru tags.
A phrase in which a tag's word is mixed in is drawn with the tag's meaning (`battle-worn plate mail` drew a plate at the feet).
This is handled with the two tables below the "Per model" tab. Both apply only to the game's own text and do not look at words that the rules add (such as quality tags).

| Table | What it does |
| --- | --- |
| Word replacement | Replaces a phrase inside an element (`plate mail` → `plate armor`). If the replacement is empty, the phrase is removed |
| Matching against Danbooru tags | `alias` corrects a tag's alias to the proper tag (`outdoor` → `outdoors`, `watercolor` → `watercolor (medium)`). Elements that are not tags are not touched |

A feature to remove phrasings that are not tags will not be made.
Nearly 90% of the game's elements are phrasings that are not tags, and those also affect the image. When a removing type was tried, both people and places turned into something else, and a bandit enemy became an adults-only image (VERIFICATION.md §3.65).
What gets fixed is only the phrasings that are being misread (word replacement).

Matching and the messages below need the Danbooru tag list. Use "Get the Danbooru tag list" on the tab to put it in `state\stable_diffusion\danbooru.csv` (a1111-sd-webui-tagcomplete, MIT, 3.4MB).
Only general and meta tags are counted, not artist and character names.

What the Illustrious / Pony templates insert is only word replacement (`plate mail` → `plate armor`, `chain mail` → `chainmail`).
Matching (`alias`) is not put into the templates, because no difference in image quality was seen in the range tried (if you use it, add a row to the table).
When there is a row of word replacement or matching, if a tag's word is mixed into a phrasing that is not a tag, `danbooru: タグに無い言い方 '…'（中のタグの語: …）` (danbooru: a phrasing not in the tags '…' (tag words inside: …)) is written to `out\stable_diffusion.log` once each.
Use it as a clue when adding replacements.

If you write a rule that adds a LoRA for SD1.5, set that row's "Model" to `sd15`.
If a LoRA of a different family is applied, the whole game crashes (the safety valve removes only the tags the game inserted).

The prompts before and after the rewrite are written in full to `out\stable_diffusion.log`, only the first one per kind and stage (the `前:` (before) / `後:` (after) lines).
If you save the rules again, it appears once more.

## Suppressing decorations on portraits

The model for background cutout was moved to the settings of `131_sharp_portrait`. The isnet-anime you had set is taken over by `131_`.
Instead of not cutting into the person, isnet-anime leaves the decorations attached to the person (halos, swirls, crystals, and so on) as part of the person.
If you do not want the decorations, suppress them at the drawing stage.

An example of rules that suppress decorations on SD1.5 (SoteMix and others) portraits (in all of them the "Model" is `sd15` and the kind is portrait):

| Field | Contents |
|---|---|
| Remove | `wallpaper`, `empty background` |
| Add (prompt) | `(simple background:1.2)` |
| Add (negative) | `halo, wings, aura, magic, light rays, particles, sparkles, picture frame, ornate background, scenery` |

The background becomes a plain black to gray, and halos, wings, picture frames, and so on become less likely to be drawn.
For a person whose appearance includes crystals or magic flames, those remain as part of the person.

## Advanced settings (redraw from the current image, draw in sequence with two models, redraw only the face, expression variants)

On the "Advanced" tab of the tool screen, you can change the way of drawing itself.
All default to OFF (as in the game). Only expression variants have no ON / OFF, and are drawn when there is a MOD that shows expressions.
The models used are chosen from the custom presets saved on the "Models" tab.
They work only when the image generation method is the sdcpp family (cuda / vulkan / cpu), and on the diffusers family drawing is as usual.
The settings are reread at every drawing, so they apply from the next image after you save.

### The shape of the tab

The tab has three frames, "Use img2img", "Use txt2img→img2img", and "Redraw only the face of portraits", and a frame for "Portrait expression variants".
For the three frames, the check on the heading decides whether to use that way of drawing.
While OFF, the inside of the frame is collapsed and drawing is as in the game.
When you turn it ON, fields per kind (portrait, enemy, monster, background) appear.

"(Game default model)" in the preset field draws with the model chosen in the game.
Even when you use a model override or presets per image kind, it uses the model chosen in the game. Sizes and samplers are the values on the other tabs.
When you are using a model override, one more model, the one chosen in the game, is loaded, so that much VRAM is used.
If you choose a saved custom preset, it draws with that preset's checkpoint, size, and sampler.
If the chosen preset has been deleted, it draws with the game default model and shows a message below the tab.

### `Regenerate Image` on the game's settings screen

On the game's settings screen (the gear), `Regenerate Image` (`画像の再生成`) is split into buttons per drawing method.
Which image gets redrawn (the conversation partner, the background, the enemy in battle) is decided by the game.

| Button | Method | Shown when |
| --- | --- | --- |
| Regenerate Image (txt2img) | Redraw as in the game | Always |
| Regenerate Image (img2img) | Redraw using the current image as the rough draft | "Use img2img" is ON |
| Regenerate Image (txt2img→img2img) | Draw in sequence with two models | "Use txt2img→img2img" is ON |

When both are OFF, and when the image generation method is the diffusers family, the buttons are not split and stay as in the game.

The same list of methods also appears on the protagonist portrait redraw (the button of `335_player_portrait_regenerate`) (it uses the preset and strength in the portrait field).

### Redraw from the current image (img2img)

With "Regenerate Image (img2img)", it redraws using the current image as the rough draft.
Only the regenerate button uses it, and normal generation that draws new NPCs, places, and enemies does not use it (because there is no current image).
Clothing patterns and colors, pose, and held items tend to remain, and even with a different model it looks like the same person.
When there is no current image, it draws as usual.

| Field | Meaning |
| --- | --- |
| Preset | The model and settings used for the redraw |
| Strength | How far the rough draft is redrawn (0.05 to 1.0). The smaller, the more of the current image remains, and the larger, the more the model's own style shows. The default is 0.5 |

At strength 0.5, the layout and color scheme of a portrait remain almost as they are.
For a background, the shape of buildings may change even at 0.5. If you want to keep it, lower the strength.
What is used as the rough draft is the image with the background removed, so decorations that remained in the original image (such as a picture frame) may remain drawn as something else.

### Draw in sequence with two models (txt2img→img2img, for advanced users)

The image drawn with the first preset is used as the rough draft and redrawn with the second preset.
Use it when one model decides the composition and color scheme and the other finishes it.
When you turn it ON, a confirmation about VRAM and time appears.

| Field | Meaning |
| --- | --- |
| First (txt2img) | The model and settings that draw first |
| Second (img2img) | The model and settings that redraw |
| Strength | How far the second one redraws. The default is 0.6 |
| Use for normal generation too | Images drawn without going through the regenerate button (such as when a new NPC, place, or enemy appears) are also drawn in sequence with two models |

When redrawing with the regenerate button, it draws in the way of the button you pressed (it does not look at "Use for normal generation too").
The time per image roughly doubles.
If the second one could not draw, the first image is used as it is.

### Draw human enemies (arena opponents and so on) the portrait way

If you turn ON "Draw human enemies (arena opponents and so on) the portrait way" on the same tab, only enemies whose race is human are drawn with the portrait's row.
The default is OFF (as in the game).
What is used is the preset assigned to portraits, img2img, and txt2img→img2img ("Use for normal generation too" also looks at the portrait field).
It is drawn not as a square but as a tall image of the same height (the width is 2/3 of the height), and the left and right are filled with the color of the image's edge to return it to a square.
The filled part is removed by background removal, so it is not visible on the battle screen.
The rules and size targets stay those of enemies, and non-human enemies are drawn in the enemy row as before.

If you draw enemies with a model meant for monsters, even human opponents get skull or mask faces, and heads and feet are cut off by the square frame.
Use it when you want to avoid that.
While ON, "Human enemies use the portrait row's model" is added to the "Game default" row in the band above.

Regardless of the settings, for enemies whose race is human, `human` / `people` (and `girl` / `women` for a woman) that the game puts in the negative are removed when drawing.
This is because the text specifies a human while the negative avoids humans.

### Redraw only the face of portraits

If you turn ON "Redraw only the face of portraits" on the same tab, only the face of a finished portrait is redrawn.
The default is OFF (as in the game).
In the whole portrait the face is small, and the colors and shapes of the left and right eyes may be drawn off.
It crops around the face, redraws it larger, blurs the edge, and pastes it back onto the original image, so nothing outside the face changes.
It works for normal generation that draws a new NPC and also for the regenerate button.
When drawing with txt2img→img2img, it redraws the face of the image after the second one has finished.
The background-removed image and the in-conversation image that the game makes are made from the redrawn image.

| Field | Meaning |
| --- | --- |
| Preset | The model and settings that redraw the face. For "(Same preset as portraits)", it draws with the same model that drew that portrait |
| Strength | How far the face is redrawn (0.05 to 1.0). The smaller, the more of the original face remains. The default is 0.4 |
| Also apply to existing portraits | At the end of a bulk generation, also redraws the faces of already existing portraits. The default is OFF |

At strength 0.4, the eye distortion was fixed, and the expression and features stayed as they were.
At 0.5, expressions and eye shapes began to change.
Per image, the time grows by one pass of drawing around the face (about 7 seconds with SDXL).
If drawing with the same model as the portrait, VRAM does not increase.
An image where no face is found (facing away, a helmet covering the face, and so on) is used as the original image.
It does not apply to enemies, monsters, or backgrounds.

If you turn ON "Also apply to existing portraits" and run a bulk generation, after the game's work is finished, it redraws the faces of the portraits of NPCs whose faces have not been redrawn yet.
It is not applied to the protagonist's portrait.
It rewrites the portrait, the background-removed image, the in-conversation image, and the face icon, and nothing outside the face changes.
It uses the current image's background-removed shape, and dotting and color reduction go through the game's processing.
People who have been redrawn are remembered and excluded from the next bulk generation (people whose faces were not found are also excluded).
If that person's portrait is redrawn by the regenerate button or the like, they become a target again.
A portrait newly drawn while "Redraw only the face of portraits" is ON is remembered when drawn, so it does not become a target.
Because the original image changes, expression variants (below) are redrawn afterwards from the new face.
Per person, the time of one pass of drawing around the face is needed (about 7 seconds with SDXL. If variants are also redrawn, that is added).

### Portrait expression variants

Portrait expression variants are drawn only when a MOD that shows conversation expressions (such as `347_conversation_expressions`) is installed.
The expressions are the four basic ones, smile, angry, sad, and surprised, and extra expressions that you add yourself.
As a sample, a shy face (`shy`) is in the extra expressions from the start.
Around the face of a finished portrait, it adds the expression's tag, redraws at a weak strength, and places it through the same process as the portrait (reduction and color reduction. If `131_` is ON, it stays high quality).
They are placed in `expressions\` in the same folder as the portrait.
There is no ON / OFF here. If you remove the MOD that shows expressions, they are not drawn.
An expression for which you put your own picture in the same place is not drawn, and the picture is not deleted (see the description of `347_conversation_expressions` for how to place one).

- In a bulk generation, they are drawn right after the portrait
- In a bulk generation, after the game's work is finished, only variants are drawn for people who already have a portrait but no variants (the portrait is not redrawn). After the game's `一括生成が完了しました。` (Bulk generation complete.), the first time after startup, preparing image generation (loading the model) takes tens of seconds, during which `NPCの画像: 画像生成を用意しています（表情差分）` (NPC images: preparing image generation (expression variants)) is shown. Then `NPCの画像: 名前（表情差分）` (NPC images: name (expression variants)) and the count appear, and when drawing is finished it returns to the game's bulk generation end display. It stops with `中断する` (Abort) (the screen shows the abort display), and the next bulk generation draws from the remainder. The number of people drawn appears in `out\stable_diffusion.log`. Per person it takes one pass around the face for each expression (about 4.5 seconds per expression with SD1.5, about 7 seconds with SDXL. For the 5 expressions included from the start, about 32 seconds with SDXL)
- When you add an expression or change a tag, on people whose expressions are all drawn, the next bulk generation draws only the added expression and the expression whose tag was changed. Until redrawn, the picture from the previous tag keeps appearing
- Otherwise (in conversation, with the regenerate button, and so on), the portrait is shown first and then drawn in the background. When the game draws its next image, the game is made to draw first
- It is not drawn for the protagonist's portrait (because it does not appear for conversation partners)
- If the portrait is redrawn partway through drawing, it stops. The previous portrait's variants are not used for the redrawn portrait

The model that draws the face is decided by the first one that applies, from the top (for a portrait drawn in normal generation).
The expression variants frame of the "Advanced" tab shows, for each field, the current model, the row that applies now, and its strength.

1. If "Redraw only the face of portraits" is ON and a preset is chosen, that preset
2. If it is a portrait for which txt2img→img2img is used in normal generation too, its second one
3. The portrait of the presets per image kind
4. The game default model

A portrait drawn with img2img or txt2img→img2img of the regenerate button is drawn with the model of that button's method unless 1 applies.
A field whose preset cannot be found draws with the game default model.

| Field | Meaning |
| --- | --- |
| Redraw strength: SD1.5 models | How far the original face is redrawn when the model that draws the face is SD1.5 (0.05 to 1.0). The smaller, the more of the original face remains, and the larger, the clearer the expression, but the features and eye color also move away from the original portrait. The default is 0.5 |
| Redraw strength: SDXL and other models | The redraw strength when the model that draws the face is not SD1.5 (SDXL, or a model whose family cannot be read). The default is 0.35 |
| Redraw strength: per model | Write this when you want to change the redraw strength per model even within the same family. List `チェックポイントのファイル名の一部=強さ` (part of the checkpoint file name = strength) separated by `;` (for example `anime=0.3; real=0.45`), and the first row that matches from the front is used. If one applies, it takes priority over the two above. The way of writing is the same as the per-model rules: `/` means any one, and `!` excludes. Writing `sd15` / `sdxl` points to the family. The default is empty |
| Tags for the basic expressions (smile / angry / sad / surprised) | The English image-generation tags added for each expression. An expression you leave empty is not drawn and is not offered in conversation either. The names and meanings cannot be changed |
| Extra expressions | A table of expressions you add yourself. Add a row with "Add expression" and delete it with ×. At first one row of the sample `shy` (shy, embarrassed / `blush, embarrassed`) is in it |

The fields of an extra expression are the following three.

| Field | Meaning |
| --- | --- |
| Name | Lowercase letters, digits, and `_` starting with a lowercase letter (up to 32 characters). It becomes the value the conversation AI returns and the file name of the expression image. The basic expressions (`neutral` / `smile` / `angry` / `sad` / `surprised`) and the names of other rows cannot be used |
| Meaning | The description given to the conversation AI of when the expression is used (for example, shy, embarrassed). Required for rows that have a tag |
| Tags | The English image-generation tags added to the expression. A row left empty is not drawn and is not offered in conversation either |

Extra expressions are saved in `state\stable_diffusion\expressions.json`.
While this file does not exist, it draws as if the one row of the sample `shy` were there.
If you do not need the sample, delete the row and save (an empty list is saved and the sample does not come back).
When you save, without restarting the game, they enter the expression candidates from the next conversation, and are drawn from the next portrait drawn.

| What you changed | Expression pictures of people who have portraits |
| --- | --- |
| Added an expression | At the next bulk generation, only the added expression is drawn |
| Tags (for both basic and extra expressions) | At the next bulk generation, only that expression is redrawn. Until redrawn, the picture from the previous tag appears |
| The name of an extra expression | Not redrawn. At the next bulk generation only the file name changes (until then that expression does not appear) |
| The meaning of an extra expression | Nothing (it does not affect the picture) |
| Deleted an extra expression | At the next bulk generation, that expression's picture is deleted |
| Strength | Not redrawn (it applies from the expressions drawn next) |

Per expression, the time of one pass of drawing around the face is needed (about 4 seconds with SD1.5, about 7 seconds with SDXL).
Below the table, the current number of expressions and a guide to the time per new portrait are shown.
For the variants drawn, the `表情差分 [名前]` (expression variant [name]) line in `out\stable_diffusion.log` shows the seconds per expression, the strength used, and which field decided it.

### VRAM

If you choose a preset different from the game's model, one more model is loaded besides the game's model.
That uses more VRAM.
If VRAM is insufficient, image generation becomes very slow or the game crashes.
Take particular care when a local LLM is running on the same GPU.
The first image is a few seconds slower because the model is loaded.

Whether it was redrawn or drawn in sequence appears in the lines of `out\stable_diffusion.log` as `描き直し` (redraw) / `続けて描く 1/2` (draw in sequence 1/2) and `2/2`.
For an image whose face was redrawn, the `顔の描き直し` (face redraw) line shows the position of the face found and the seconds it took.

## Troubleshooting

| Symptom | What to do |
|---|---|
| The image does not change | Check whether a `wrapped` line appears in `out\stable_diffusion.log`. If you raise only the short-side target and the long-side limit stays as in the game, nothing changes by calculation |
| The image breaks down or crashes | Return the targets to the defaults. SD1.5 breaks down the further it moves from the sizes it was trained at, and applying a LoRA of a different family crashes the whole game |
| Parts of the body of a portrait or enemy vanish in the cutout | Use "Cutout model for the background" and "Match enemy background removal with two models" of `131_sharp_portrait` |
| The face does not appear (the reduced whole body becomes the face) | A time when the game could not find the face. It happens regardless of size (turning ON "Redo face detection" of `131_sharp_portrait` raises the rate at which it is caught) |
| Generation became slow | Raising size and steps also raises time (measured in VERIFICATION.md §3.65). If it became slower by an order of magnitude, VRAM is overflowing. It happens easily when you enlarge while the LLM is loaded. Lower the size, enable VAE tiling in the game's detailed settings, or unload the LLM |
| An arena opponent gets a skull or mask face, or the head or feet are cut off | Turn ON "Draw human enemies (arena opponents and so on) the portrait way" in the "Advanced" settings |
| With SDXL, a small creature appears next to a human enemy, a portrait becomes black and white, or a person appears in the background | Insert the template that suits the model from the "Per model" tab (§1) |
| You cannot tell whether a rule is applying in the intended form | The `前:` / `後:` lines in `out\stable_diffusion.log` show the full text before and after the rewrite |
| Some methods do not apply the method and scheduler | `diffusers_openvino` does not have the same API. A warning is written to the log just once |
| The redraw does not take effect | Press "Regenerate Image (img2img)" on the settings screen. It works only when there is a current image, and does not work on the diffusers family |
| The redraw turns the person into someone else | Lower the strength in the "Advanced" settings (default 0.5) |
| The left and right eye colors of a portrait differ, or the eyes or face break down | Turn ON "Redraw only the face of portraits" in the "Advanced" settings. For existing portraits, also turn ON "Also apply to existing portraits" and run a bulk generation to redraw only the face |
| Expression variants are not drawn | The WARN `表情差分を描かない` (not drawing expression variants) in `out\modloader.log`. They are not drawn when no MOD that shows expressions is installed, when the method is not the sdcpp family, or when no face was found (`表情差分 [名前]: 顔が見つからない` (expression variant [name]: no face found)). For a portrait whose face was not found, they are not drawn until the portrait is redrawn |
| In a bulk generation, only the variants are not drawn for a person who has a portrait | The reason appears in the WARN `表情差分だけ描けなかった` (could not draw only the variants) in `out\modloader.log`. Even without the record of how the portrait was called when drawn (`state\stable_diffusion\expression_template.json`), it is built from the game's quality setting and drawn. If `画質の設定（…）からも組めない` (cannot be built from the quality setting either) appears, draw one portrait somewhere (with the regenerate button, for example) and a record is made, and it is drawn from the next bulk generation |
| In a bulk generation, the drawing feel of the face drawn only as a variant differs from the portrait | Variants are drawn with the model of the current settings (in the order of the face-only redraw preset, the second of the sequence, and the presets per image kind). If the portrait was previously drawn with a different model, only around the face has the current model's drawing feel |
| The expression of an expression variant is too weak or too strong | In the expression variants frame of the "Advanced" settings, change the redraw strength of the field shown on the row that applies now (SD1.5 models / SDXL and other models). If you want to change only some models within the same family, add a row to "Per model". Unreadable separators are skipped and appear in `out\stable_diffusion.log` |
| An added expression, or an expression whose tag was changed, does not appear on people who existed before | Run a world bulk generation. The expressions drawn appear in the `表情差分 [名前]` lines of `out\stable_diffusion.log`. Rows whose name cannot be used or overlaps are skipped, and appear in the `追加の表情で名前が使えない・重なる行を飛ばした` (skipped rows of extra expressions whose names cannot be used or overlap) line |
| The face redraw changes the expression or features | Lower the strength of "Redraw only the face of portraits" (default 0.4) |
| The face redraw does not take effect | An image for which `顔が見つからないので描き直さない` (no face found, so not redrawing) appears in `out\stable_diffusion.log` is one where the face could not be found. It does not work on the diffusers family |
| Sizes do not change on the diffusers family | It is set that way by default (VERIFICATION.md §3.65). If ON, it may use up RAM |
| On the diffusers family, RAM increases and does not go back | The model is rebuilt for each size and stays resident until the game is closed (measured). Limit sizes to one. If you use two or more, a warning appears in `out\stable_diffusion.log` |

<!-- ja-source: 0=da39a3ee5e 1=c7385876ec 2=6a174be728 3=1b3e19582d 4=a8dbe23e76 5=448810ae0a 6=4001174e09 7=fcbcfd0bab 8=71f6359c6b 9=cf3e4965f0 10=eec06fa761 11=9539b303d4 12=0b6f4cdca3 13=6c062f05b7 14=214d007b6d 15=f5e9df960c 16=c75cb6817e 17=96004f37e4 18=ecc5ccc502 19=a7851c8a3a 20=1aebb9adeb -->
