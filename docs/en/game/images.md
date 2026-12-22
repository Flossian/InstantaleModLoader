# Images

The API for generating images from a MOD is in TECH.md [§5.11](../tech/images.md#511-image-generation-imagegen).

## 2.30 The image generation process

### Key points

- Generated images are converted into pixel art by downscaling and color reduction. Fine detail is lost in this process
- NPCs and enemies are processed by the same functions, so they cannot be distinguished inside those functions. To distinguish them, hook the functions that are called first
- `画像の再生成` (Regenerate Image, `InstantaleApp.regenerate_current_image`) on the settings screen can regenerate the conversation partner, the background, and the first enemy in battle

### Portraits

`image_generation.sdcppcuda.image_generation_creature` generates them and saves 5 files in `characters\<name>\`, in the order of the process.

| File | Size | Process |
| --- | --- | --- |
| `generated_image.png` | 512x1024 | The generated image. Face detection runs on this image |
| `no_bg_image.png` | 512x1024 | The image with the background removed (`remove_background`) |
| `pixelated_image_original.png` | 165x330 | The second element of the return value `(input image, downscaled image)` of `pixel_art_process(image)` |
| `reduced_color_image.png` | 330x660 | Enlarged 2x and reduced to 64 colors with `reduce_image_colors`. The portrait displayed during conversation |
| `face_image.png` | 165x165 | The face cropped from the portrait |

The 2x enlargement is inside a compiled function and cannot be hooked.

### Enemies

`generate_enemy_image` generates them and saves them in `monsters\<name>\`.
For a `size` of `small` / `medium` / `large`, the side after downscaling is 96 / 128 / 200 pixels.

| Order | Process | Size for `medium` |
| --- | --- | --- |
| 1 | `generate_image_real_lcm` | The generated image (a square of 512 to 1024). The image before background removal is saved as `base_image.png` |
| 2 | `remove_background` | Same |
| 3 | `pixel_art_process(image, 128, 128, num_colors='16')` | 128x128 |
| 4 | `add_border_to_image` | 128x128. Adds a white border of a fixed number of pixels |
| 5 | `apply_dark_fantasy_tone` | 128x128. The defaults are `color=0.3`, `contrast=1.5`, `brightness=0.8`, `randomize=35` (noise) |
| 6 | `reduce_image_colors(image, 64)` | 128x128 |
| 7 | Enlarge 2x and save (cannot be hooked) | `pixelated_image_resized.png`, 256x256. The battle screen loads it |

- The return value is `(path of base_image.png, path of pixelated_image_resized.png, positive prompt, negative prompt)`
- Step 7 doubles the actual size of the input image. If you pass 1024x1024, it becomes 2048x2048
- A quest's enemies reuse an image of the same name if there is one
- If the background is bright, background removal also erases the enemy itself, and only the outline remains (VERIFICATION.md [§3.65](../../verification/3.65.md))

The prompts have the following form.
`human` and so on are in the negative prompt even when the race is human.

```text
positive  masterpiece,high quality,full body,creature,(<race>:1.1), <appearance>,(plain background,black background:1.1), <lora:LCM_LoRA_Weights_SD15:1>
negative  nsfw,human,girl,women,people,(worst quality, low quality:1.4), multiple characters, (sketch, comic, anime)
```

Arena opponents are human: the race is `human man` / `human woman`, and `size` is `medium`.

### An NPC's image for battle

`generate_enemy_image_from_character(world_name, name, fullbody_path, size)` generates `characters\<name>\opponent_image.png` from the full-body image and returns the path.

- `size` is a dict `{"width": …, "height": …}`
- The border, the tone change and the color reduction are not applied
- It raises `FileNotFoundError` if the `<name>` folder does not exist

### Backgrounds

The order is `generate_image_real_lcm` → `pixel_art_process(image, 512, 256)` → `apply_dark_fantasy_tone` → `reduce_image_colors(image, 16)`.
Background removal is not run, and `image.png` and `prompts.json` are saved in `backgrounds\<place name>\`.
No image is generated for the inn's doghouse room; the game's default background is shown.

### Hooking the process

| Goal | Method |
| --- | --- |
| Distinguish portraits from enemies | Hook the functions called first, `generate_enemy_image(world_name, race, name, appearance, size, positive_prompt=None)` and `generate_enemy_image_from_character`, and set a flag for the running thread (`131_`) |
| Apply only to portraits and enemies, or only to backgrounds | The processing functions are imported from `scripts.image_processing` with `from … import`. Hook the name in `image_generation_creature` or `image_generation_background` with `alias_scan=False` |
| Change the tone and color reduction of backgrounds | Only the background processing calls the functions through the attributes of the `scripts.image_processing` module, so hook those module attributes |
| Remove the noise | Set `randomize` of `apply_dark_fantasy_tone` to 1. With 0, `ValueError` is raised and the image generation thread terminates |

Quality settings such as `highres` do not change the size passed to the portrait processing (512x1024).

### Background removal

`scripts.image_processing.request_remove_background:remove_background(image, use_rembg_alpha_matting=True)` calls `POST /remove` of `bin\rembg_sidecar\rembg.exe`.
The port changes at each launch, and the model is fixed to u2net.
For enemies it is called on the same thread as `generate_enemy_image`.

`runtime\models\u2net\` holds other models too, and they differ in what they tend to erase by mistake (VERIFICATION.md [§3.43](../../verification/3.43.md)).

| Model | Tends to remain | Tends to be erased |
| --- | --- | --- |
| `u2net.onnx` | Creatures, machines | Humanoids with many decorations |
| `isnet-anime.onnx` | Humanoids, decorations | Creatures, machines |
| `u2net_human_seg.onnx` | Parts of humanoids | Non-humanoid enemies. Humanoids also lose a lot |

`u2netp.onnx` is there as well.

### Faces

- `detect_face_coordinates(image, cascade_path, padding=0.25, crop_size=256)` returns a rectangle 256 on a side, `(left, top, right, bottom)`. `None` if no face is detected. Its top left is the face's center minus 128, and it does not extend beyond the edge of the image
- It is called twice per character, in the order `lbpcascade_animeface.xml` → `haarcascade_frontalface_alt.xml`
- Pass `cascade_path` in the form `runtime/models/face_recognition/<name>`. With only the file name, the file cannot be loaded and `None` is returned
- `extract_and_save_face(pixelated_image, coordinates, output_path)` scales the rectangle by the constant 330/512 and crops it from the portrait. If the portrait's size is changed, the cropped position no longer matches the face
- For a character whose face was not detected, the full-body image downscaled to 32x64 becomes `face_image.png`. Of the 364 characters measured this was 16%, and 2 to 35% depending on the world (art style) (VERIFICATION.md [§3.43](../../verification/3.43.md))

### The battle screen's widget

The widget that displays an enemy's image is the `scripts.hud.new_hud:NearestNeighborImage` in `hud.enemy_images[enemy name]`.
`on_texture` sets `mag_filter` and `min_filter` to `nearest`.
The widget stays 240x240 even if the image's actual size changes (`fit_mode` is `contain`).
Whether its size changes with the window size and the number of enemies is unconfirmed.

### The settings screen and the regenerate button

`画像の再生成` (Regenerate Image) regenerates, on a worker thread, the one image that corresponds to the current screen.
The mapping in the table below is inferred from the function names; the inside of the functions is unconfirmed.
It overwrites the file of the same name after generation finishes, so the current image remains during generation.
Pressing the button closes the settings screen.

| Current screen | Function called |
| --- | --- |
| Conversation | `_regenerate_conversation_character_image` (regenerates from `generate_character_image`) |
| Battle | `_regenerate_first_enemy_image` |
| Other | `_regenerate_background_image` |

Widgets of the settings screen:

| Widget | Implementation |
| --- | --- |
| The frame `setting_window_layout` | A FloatLayout. `center_x` 0.5, `center_y` 0.68. 500x525 when open, 0x0 with opacity 0 when closed. Determine whether it is open from its size |
| 3 buttons (`setting_window_shutdown_button` / `_return_to_title_button` / `_regenerate_image_button`) | Standard `Button`s (375x100, MisakiGothic 25). In this order from the top, with 62.5 margins top and bottom and 50 between. Added to the frame each time it opens and removed when it closes. The background and border are drawn the same way as the loader's `ui.popup_button` |

- To open it from a script, call `InstantaleApp.toggle_setting_window`. The contents are built on the next frame. Calling the HUD's `toggle_setting_window_visibility` directly raises `AttributeError`
- Pressing the book icon at the lower left also opens this screen
- The protagonist's character sheet (the portrait is `character_image_right`) is opened and closed with `InstantaleApp.toggle_character_sheet_window(0)`. The face frame in the right-hand column does not respond to presses

## 2.31 Where images and saves are stored

```text
%LOCALAPPDATA%\Darmabeko\Instantale\
├─ saves\<world name>\savedata.json                   save data of the world being played (`app.save_data_dict`)
└─ worlds\<world name>\
    ├─ world_data.json                                the world data (`app.world_dict` at runtime)
    ├─ characters\<name>\                             portraits
    ├─ monsters\<name>\                               enemies
    ├─ backgrounds\<facility name>\image.png          backgrounds
    └─ backgrounds\<facility name> - room(<grade>)\image.png  inn rooms (the grade is `luxury_suite` and so on)
```

They are not saved in the game's install folder.

### Switching the background

`change_background_image_to_inn_room(quality)` sets the room's image in `game_variables["location_image"]`.
Loading a save displays the image of this value ([§2.3](ui.md#23-steps-for-changing-choices)).

Calling `change_background_image_from_location_id` always raises `AttributeError`.
This is because the function refers to `self.app`, which `InstantaleApp` does not have.
In the game without MODs, this function is called only when socializing with a partner who is in a different facility.
If a MOD adds places to stay, this function is called, so hook it and catch only the `AttributeError`.
If it is caught, only the background image stays unchanged; the description and the affinity changes still run.

### Portrait paths (`image_src`)

They hold absolute paths on the PC that saved the images.
In a world made on another PC, they still point to that PC's user folder, and the images are not found.

- When a conversation with the character starts, the game corrects the path to one on the current PC and saves it. There is no processing that corrects them all at once when the world is loaded
- Companions join inside a conversation, so without MODs they are corrected before joining
- If a MOD adds a character to `world.characters` or the party without a conversation, the path is not corrected, and the face in the party panel becomes a white frame (VERIFICATION_LOG.md [§2.90](../../verification/2.90.md))
- To correct it, join the part from `worlds` onward to the path of the data folder on the current PC (for an implementation example, see `323_`)

### Statistics of generated data

Results of counting the data of worlds that were actually played (VERIFICATION.md [§3.174](../../verification/3.174.md)).

- An area has 0 facilities until it is first visited. Every generated area (except dungeons) had both a guild and an inn
- The `equipments` of NPCs are all empty. 7.6% of NPCs have items in `inventory`
- The size of `face_image.png` is not uniform. 70% are 165x165, and 20% are 32x64, where no face was detected

### The world list screen

`開始する` (Start) on the title screen (`InstantaleApp.show_world_choice`) creates a new instance of `scripts.hud.hud_world_choice:WorldChoiceScreen` every time it is pressed.
`__init__` processes in this order.

1. It copies the bundled starter worlds missing from `worlds\` out of `presets\worlds\` (`ensure_preset_worlds_installed`)
2. It loads `world_data.json` for each folder in `worlds\`. Folders without this file are skipped
3. For a world whose `language` differs from the display language, processing ends here, and the world does not appear in the list
4. For a world that matches the display language, it gets `name` from `world_data`. If `savedata.json` exists, it loads it and gets `name` from `player_data`

If even one file cannot be loaded, the game's process terminates.
The loading function (`scripts.save_codec:read_json_with_obfuscation_fallback`) raises `ValueError`, and `__init__` does not catch it.
Worlds in languages that do not appear in the list are also loaded in step 2, so the file of a world you never played can also cause the termination.
`152_` returns, for a world that cannot be loaded, a dict whose `language` matches no display language, so that step 3 skips it (VERIFICATION.md [§3.154](../../verification/3.154.md)).

## 2.33 Image generation backends

### Key points

- Only the modules of the selected backend are imported. The backend is determined by `ai_setting.local_model_setting.sd_backend.name` in `config.json` ([§2.12.1](llm.md#2121---ctx-size-in-the-settings-field-is-not-reflected-in-the-launch-arguments))
- Every image is generated by the exit function, one per backend (the call into the image generation library)
- The pipeline is built once per process. Changing the model requires restarting the game

### Upper layers and exits

| `sd_backend.name` | Upper layer (the kind of image can be identified) | Exit (runs the image generation) |
| --- | --- | --- |
| `sdcpp_cuda` | `image_generation.sdcppcuda.stable_diffusion_manager` | `sdcpp_cuda.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_vulkan` | `image_generation.sdcppvulkan.stable_diffusion_manager` | `sdcpp_vulkan.stable_diffusion:StableDiffusion.generate_image` |
| `sdcpp_cpu` | `image_generation.sdcppcpu.stable_diffusion_manager` | `sdcpp_cpu.stable_diffusion:StableDiffusion.generate_image` |
| `diffusers_openvino` | `image_generation.diffusers_openvino.stable_diffusion_manager` | `optimum.intel.openvino.modeling_diffusion:OVStableDiffusionPipeline.__call__` |

The module names cannot be derived from the backend names by a rule.
The method common to all four backends is to get the exit's class from the type of the built `txt2img_pipe`.

### Arguments of the exit

| | sdcpp family | `diffusers_openvino` |
| --- | --- | --- |
| Size | `width` / `height` | `width` / `height` |
| Sampler | `sample_method` / `sample_steps` / `cfg_scale` / `scheduler` | `num_inference_steps` / `guidance_scale` |
| Seed | `seed` (`-1` is passed) | Not passed |
| img2img | `image_to_image_anime` calls the same exit with `init_image` specified. The default `strength` is 0.75 | The function does not exist |
| LoRA | `<lora:...>` is added to the prompt between the upper layer and the exit. Processing that replaces the LoRA takes effect only when the exit is hooked | None |

- Make the size of the `init_image` you pass to the sdcpp family the same as `width` / `height`. Otherwise `OSError` (access violation) is raised (VERIFICATION.md [§3.174](../../verification/3.174.md))
- The model of `diffusers_openvino` is converted with a fixed input shape, so changing the size rebuilds the model, and the increased RAM usage does not go down until the game is closed. Backgrounds at 1536x768 used up the RAM (VERIFICATION.md [§3.65](../../verification/3.65.md))

### Values the game passes (`sdcpp_cuda`)

| Kind | Size | Sampler / steps / cfg | Upper function |
| --- | --- | --- | --- |
| Background | 1024x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| Portrait `highres_upscale`, stage 1 | 256x512 | `euler_a` / 20 / 8 | `generate_image_anime` |
| Portrait `highres_upscale`, stage 2 (img2img) | 512x1024 | `dpmpp2m` / 15 / 7 (`karras`) | `image_to_image_anime` |
| Portrait `highres` | 512x1024 | `euler_a` / 20 / 8 (`default`) | `generate_image_anime` |
| Portrait `highres_faster` | 512x1024 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| Enemy | 512x512 | `lcm` / 5 / 1 | `generate_image_real_lcm` |
| Enemy `highres` | 512x512 | `euler_a` / 20 / 8 (`default`) | `generate_image_anime` |

The quality settings are `character_generation_quality` for portraits and `monster_generation_quality` for enemies.
When the LCM function generates an image, the prompt contains `<lora:LCM_LoRA_Weights_SD15:1>`.

Switching the backend does not change the quality settings.
If the quality is left at `highres_upscale` with `diffusers_openvino`, the stage-2 function does not exist, and generating a portrait raises `UnboundLocalError` (the bundled initial template pairs it with `lowres_faster`).

### Building the pipeline

```text
InstantaleApp.show_world_choice / AIManager.__init__
  → AIManager.set_ai_models       the backend is imported here for the first time
      → load_sd_pipeline()        not called if txt2img_pipe already exists
```

- It is built not at process start or at import, but when a world is first selected. Returning to the title and selecting a world again does not rebuild it
- From the import to the start of the build is 0.27 to 0.62 seconds (VERIFICATION_LOG.md [§2.86](../../verification/2.86.md)). The build takes about 1.3 seconds for the sdcpp family and about 7 seconds for `diffusers_openvino`
- The module variables of the upper layer are passed as arguments of the build. Rewriting the module variables before the build replaces the checkpoint, the LoRA folder, TAESD and the VAE

| Module variable | Argument of the build |
| --- | --- |
| `model_path_anime` | `model_path` |
| `lora_dir` | `lora_model_dir` |
| `taesd_path` / `vae_path` | The same names |

`wtype='default'` / `rng_type='cuda'` are also passed (`cuda` even for the CPU backend).

### Access violations from the progress callback

`generate_image` returns with the progress callback it created inside the function still registered in the DLL.
In these two cases the DLL calls the callback, which has already been freed, causing an access violation.

- Building another pipeline in the same process after generating even one image (VERIFICATION.md [§3.65](../../verification/3.65.md))
- Calling `generate_image` without `progress_callback` (VERIFICATION.md [§3.132](../../verification/3.132.md))

Both work correctly if you first unregister it with `sd_cpp.sd_set_progress_callback(None, None)` (`sd_cpp` is an attribute of the module that defines the exit's class).
Repeating the build after an access violation also makes the game itself unable to generate images.

### The separately distributed image-quality MOD

If a MOD that replaces `stable-diffusion.dll` is installed, the size and the sampler are rewritten again inside the DLL, after the exit function.
Whether it is installed can be determined by whether the hashes of `stable-diffusion.dll` and `-real.dll` differ.
It cannot be determined from the presence of `-real.dll`.

<!-- ja-source: 0=da39a3ee5e 1=27f5daa818 2:2.30=77dcb8f27c 3=5aa155cece 4=8cbebf6ec3 5=7956a79ae1 6=f460ea131a 7=42de9c7f92 8=bbaca9cccb 9=f48f54d452 10=dd57b89fd5 11=01a3e9a256 12=746c8512eb 13:2.31=62995610a3 14=0c29d8ae0e 15=d4b2fa8501 16=96c3b2e231 17=4b0d360580 18:2.33=5fe66a56ca 19=2135697335 20=811d8a0dfe 21=b1659d0035 22=c3b4d655f2 23=9252f9f08c 24=fb2643ca6b 25=6e09bf44ab -->
