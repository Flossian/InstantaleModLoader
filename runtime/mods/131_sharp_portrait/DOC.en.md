# `131_sharp_portrait`: Skip the downscaling and color reduction of portraits, enemies and backgrounds, and make background removal and face detection more reliable

The game deliberately roughens images drawn with Stable Diffusion before saving them.
A portrait drawn at 512x1024 is shrunk to 165x330, stretched back to twice that, and reduced to 16 colors. The face image is cropped from that.
An enemy is shrunk to 96 to 200 on a side, has noise added, is reduced to 64 colors and is stretched to twice the size.
A background is shrunk by half and returned to twice, has noise added and is reduced to 16 colors (for the path, see GAME.md §2.30).

Background removal makes the subject itself thin for some enemies, and even with the game's model it can be see-through before the roughening.

This MOD hooks the stage of whichever image generation method is selected (sdcpp's cuda, vulkan and cpu, and diffusers_openvino) (GAME.md §2.33).

1. It skips the downscaling and color reduction (when you turn each of portraits, enemies and backgrounds ON in the settings). The fine detail of the drawn image remains.
   For a portrait, the 512x1024 image with the background removed becomes the portrait as it is, and the face is also cropped again from it at 256x256
2. You can choose the background removal model. For enemies, combining two models makes the subject less likely to vanish or turn see-through.
   It works regardless of the roughening settings
3. It first looks for the face with YuNet (OpenCV's deep-learning face detector).
   In the game without MODs, 16% of NPCs have no face found, and a small shrunken full-body image (32x64) is used in place of the face.
   Sometimes clothing or armor is cropped as a face while the game thinks it found one.
   Among the 695 characters on hand, running YuNet first reduced the NPCs with no face found from 45 to 7, and cases of cropping clothing or armor almost disappeared.
   When YuNet misses, it leaves it to the game's detection, and if that misses too, it retries detection on a preprocessed image

It affects only images made from now on. Existing images stay rough.
Enemies reuse the image of the same name, so enemies you have already met do not change until they are redrawn.
If you press `Regenerate Image` (`画像の再生成`) on the settings screen during a battle, you can redraw the first enemy.
You can redraw a background too by pressing the same button in that place.

| Setting | Meaning |
| --- | --- |
| Keep the standing portrait sharp | Default OFF (as the game has it; close to 330x660 pixel art). If ON, the 512x1024 image becomes the portrait as it is. You cannot choose only one of downscaling and color reduction. Skipping only the color reduction of the shrunken image does not bring back the detail, and skipping only the downscaling gives 1024x2048 with 16 colors |
| Keep enemy pictures sharp | Default OFF (as the game has it). If ON, it skips the downscaling and color reduction and also removes the noise. The dark tone remains. It includes guards and NPC battle images. The size of enemies on the battle screen does not change |
| Keep the border on enemy pictures | Default OFF. It works only when "Keep enemy pictures sharp" is ON, and adds the game's white border. It makes the outline of a dark enemy easier to see against a dark background, but the line is thin and broken, and it also encloses things such as the shadow at the feet. It is decided when the image is drawn, so enemies already drawn do not change |
| Keep backgrounds sharp | Default OFF (as the game has it). If ON, it skips the downscaling and color reduction and also removes the noise. The dark tone remains |
| Background removal model | Default game (as the game has it; the general-purpose u2net). isnet-anime cuts out with the model for anime-style pictures that is in the game's folder, and is less likely to cut into the figure. Creature and machine enemies can become thin, so use the setting below for enemies |
| Combine two models for enemy background removal | Default OFF. For enemies only, it combines the results of u2net and isnet-anime and thickens the thin parts. The subject is less likely to vanish or turn see-through, but a black ground may remain inside wings and similar places |
| How much larger human enemies (arena opponents and so on) look in battle | Default 1.0 (as the game has it). Only for enemies whose race is human, it enlarges the parts of the battle screen image by this factor. The height of the feet and the left-right center do not change. The parts are square, so a standing person looks smaller because of being taller than wide. At 1.5, the figures hardly overlapped even with three side by side (the transparent margins of the parts do overlap) |
| Skip the dark tone on human enemies (arena opponents and so on) | Default OFF. Only for enemies whose race is human, it skips the dark tone the game applies to enemy images (it drops the colors to 30%, raises the contrast and darkens slightly). A human in black clothes turns gray down to the skin and looks black and white if the tone is applied. Non-human enemies keep the tone. It works regardless of the roughening settings |
| Find faces with YuNet first | Default ON. It looks for the face with YuNet before the game's detection. If OFF, only the game's detection is used. Detection runs on the image before downscaling, so it works regardless of the portrait setting |
| Retry face detection | Default ON. It runs only in cases where neither YuNet nor the game found a face |

By default only face detection takes effect, and the art style of portraits, enemies and backgrounds stays as the game has it.
The pixel-art look was made by the downscaling and color reduction, and if they are skipped, the images become smooth.
Turn ON the setting for what you want to be smooth.

The two background removal settings run on the CPU and do not use VRAM. The time per image is 0.4 to 0.8 seconds for isnet-anime and 0.5 to 1.2 seconds for the two models.
The cut-out model that was chosen in `343_stable_diffusion` has been moved to this setting. A chosen isnet-anime is carried over the first time this version starts.
After changing a setting, restart the game for it to take effect.

A face that YuNet missed and the retry picked up sometimes crops something that is not a face (hair, dark armor, shoulder boards and the like).
These are cases that were a full-body shrink in the game without MODs, so it is never worse than without the MOD.
For individual characters you are curious about, the coordinates of `箱` (box) in `out\sharp_portrait.log` tell you.

The YuNet model (`models\face_detection_yunet_2023mar.onnx`, 232KB) is bundled with this MOD.
The source is opencv_zoo (https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), and the license is MIT (`models\LICENSE.yunet.txt`, NOTICE).
Face detection uses the `cv2` / `numpy` / `PIL` that the game bundles.
If the game stops bundling them, only the face detection fix stops working, and the result is that of the game without MODs.

It does not conflict with external tools that replace portraits afterward.
Those only overwrite the portrait after the game has finished writing it, and are too late for cropping the face,
so this MOD handles the face.

## Re-crop the faces of NPCs that already exist (from the settings screen)

The MOD itself affects only images made from now on.
To fix the faces of NPCs that already exist, select this MOD on the loader's settings screen and press `Settings…` (`設定…`).
The MOD's settings (the ten above) are also changed on that screen.

| What you can do | Details |
| --- | --- |
| Count | Counts the NPCs of all worlds on hand by whether the face is cropped, still a full-body shrink, or has no face image |
| Re-detect | For characters with no face found (default) or for everyone, it tries YuNet first, then if that misses the same detection as the game on the image without preprocessing, and if that misses too, picks it up again with preprocessing. If you choose everyone, characters whose clothing or armor had been cropped as the face are fixed too |
| Crop source | The portrait (matching how it looks now), or the original image with the background removed (only the face in high quality even if the portrait is rough) |
| Detect only | Without writing, only see on how many characters a face is visible |
| Restore | Leaves `face_image.orig.png` before writing. You can restore one at a time, or everyone who has a backup. You can view the previous and current faces side by side |

`cv2` is needed in your own Python (the game's bundle is a different Python, so it cannot be borrowed).
If it is missing, a `Install cv2` button (`cv2 を入れる`) appears on the screen. Pressing it installs with `pip install "opencv-python-headless<5"`,
and the screen reopens once installed (it uses the network. Until then, only the settings part can be used).
What it writes is only `worlds\<world>\characters\<name>\face_image.png` and its backup, and it does not touch saves.

The record goes to `out\sharp_portrait.log`, 4 to 5 lines per character (written only when an NPC is generated).

```text
縮小: 512x1024 をそのまま通す
減色: 1024x2048 を控えの 512x1024 に戻す
顔: YuNet が見つけた (146, 33, 402, 289)（箱 (226, 113, 96, 96)、確かさ 0.89）
顔: (94, 21, 259, 186) を (146, 33, 402, 289) に戻して切り直した
```

## When something goes wrong

| Symptom | What to do |
| --- | --- |
| NPC generation does not progress | Look in `out\live_crashes.log` for a crash of `Thread-N (generate_images)`. If there is one, the shape of the return value of the downscaling stage has changed with a game update. Disable this MOD to confirm |
| The image stays pixelated | Look for a line `減色: ... を控えの 512x1024 に戻す` (color reduction: ... returned to the backup 512x1024) in `out\sharp_portrait.log`. If there is none, the path was not passed. If the line is there but the image is rough, that NPC's image already existed before |
| The portrait is 1024x2048 and 5MB | `減色: ... 控えが無いのでそのまま通す` (color reduction: no backup, so passed as is) appears. It is a case where only the color reduction came without passing through the downscaling wrapper. See whether there is a preceding `縮小:` (downscaling) line in the same thread |
| The face shifts to the upper left (165x165) | The re-crop is not working. The log has no `顔: (...) を (...) に戻して切り直した`. If `はみ出すので切り直さない` (it protrudes, so it is not re-cropped) appears, the box is outside the portrait |
| The face is a small full-body image (32x64) | A case where neither YuNet nor the game nor the retry found one. The log shows `顔: YuNet は見つけられず` (YuNet did not find one), `顔: 見つからず（4 通り試した）` (no face found, 4 ways tried) and `顔の代わりを作る回なのでゲームに任せる` (this is a case making a stand-in for the face, so it is left to the game) |
| The log has `顔: YuNet のモデルが読めない` (the YuNet model cannot be read) or `検出器が作れない` (the detector cannot be made) | YuNet cannot be used, and only the game's detection is searching. Check whether the model is in `models\`. Reinstalling the MOD fixes it |
| Armor or clothing is cropped at the face position | A false detection by the game's detection or the retry after YuNet missed. The coordinates of `箱` in the log's `顔: ゲームは見つけられず、... で拾った` (the game did not find one; picked up by ...) tell you. Narrow the position limits (`FACE_TOP` / `FACE_WIDTH`) |
| `顔: 見つからず（... こちらは見えたがゲームの関数は None ...）` (no face found: we could see it but the game's function returned None) | Our detection saw a box but the game's function refused it. The way the cascade is passed disagrees with the game's way of calling (the `顔: ゲームの呼び方` (the game's way of calling) line) |
| An enemy is see-through or the subject vanishes | Turn "Combine two models for enemy background removal" ON, and redraw with `Regenerate Image` during a battle. A `背景抜き: 2つのモデル` (background removal: two models) line appears in `out\sharp_portrait.log` |
| An arena opponent looks small | Set "How much larger human enemies (arena opponents and so on) look in battle" to about 1.5. It takes effect from the next time the enemy panel is rebuilt |
| An arena opponent looks black and white | Turn "Skip the dark tone on human enemies (arena opponents and so on)" ON, and redraw with `Regenerate Image` during a battle. A `敵: 人間の敵なので色調を当てない` (enemy: a human enemy, so no tone is applied) line appears in `out\sharp_portrait.log` |
| A black ground remains around an enemy | This happens when two models are combined. What remains is the drawn background, which is not removed so as not to cut into the subject. Redraw the enemy you are bothered by |
| `背景抜き: … が無いのでゲームの切り抜きで抜く` (background removal: no ..., so removing with the game's cut-out) or `抜けなかったので` (because it could not be removed) | The model cannot be used and that time it has gone back to the game's way of removal. Check whether the file is in `runtime\models\u2net\` in the game's folder |
| Enemy images stay rough | They may be enemies already drawn. Redraw with `Regenerate Image` during a battle. If there is no `敵: 縮小` (enemy: downscaling) line in `out\sharp_portrait.log`, nothing new has been drawn |
| Enemy images stay large, such as 2048x2048 | The log shows `敵: 2倍の絵を戻せず` (enemy: could not return the doubled picture) or `戻り値に戦闘画面の絵が無い` (the return value has no battle screen picture). The displayed size does not change, so it does not trouble play |
| The background stays rough | It may be a background that already exists. Press `Regenerate Image` in that place. If there is no `背景: 縮小` (background: downscaling) line in the log, it could not hook the stage that fits the method |
| Only the next NPC's portrait is rough | A flag remains from the previous generation. If `縮小: ... ゲームに任せる` (downscaling: ... left to the game) appears at the start of a generation rather than right after the color reduction, that is it |
| `safe hook failed on image_generation...` in `modloader.log` | Our stage broke, and that time the result is that of the game without MODs. Generation does not stop. `safe hook on image_generation...: the original raised` is a line showing that a failure on the game's side was passed through as it is, and is not a defect of this MOD |

<!-- ja-source: 0=da39a3ee5e 1=c955c596b1 2=64ec076aed 3=d3e8803f0c -->
