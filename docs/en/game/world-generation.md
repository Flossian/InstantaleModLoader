# World and character generation

## 2.27 World generation

### Key points

- The overview you enter is used only in the first prompt. What is saved is the text the LLM rewrote, and the prompts for later generation and quests refer to the saved text
- Even if you hook `generate_new_world`, the wrapper may not be called, because the screen received and stored the function object before the hook was installed
- "Bulk generation" generates every part of the world that has not been generated yet, all together, before play. It goes through the same send functions as during play

### Processing flow

```text
scripts.hud.hud_world_generate:WorldGenerateScreen
  world_name_input.text / world_overview_input.text
    ├ if the overview is not empty: llm_manager_world_generate:check_world_content_violation(name, overview)
    └ save_world_json:generate_new_world(world_name, world_overview, free_facility_enabled)
         ├ with an overview → llm_manager_world_generate:create_world_overview_from_plot(world_name, world_overview)
         ├ without one      → llm_manager_world_generate:create_world_overview()
         │              both return World(world_name, overview, structure_description, structure)
         ├ create_story(world_base, area_name_list)              the story, rumors and 5 story quests
         ├ create_settlement_detail(world_overview=..., ...)     facilities and NPCs for 9 areas
         └ write world_data.json
```

The call order of the functions was read from the constants in the exe.
The branch condition (whether the overview is empty) is an inference.

The fields of `World` that the LLM returns:

| Field | Contents |
| --- | --- |
| `world_name` | The world name the LLM wrote. Whether `world_data["name"]` is this or the name you entered is unconfirmed |
| `overview` | The world setting the LLM rewrote. It becomes `world_data["overview"]` |
| `structure_description` | An explanation of the geography and place names (about 500 characters) |
| `structure` | A nesting of 3 layers and 9 areas (`StartingArea` → `connected_settlement_1..3` → `MidArea` → `LateArea`) |

The number and scale of the areas are fixed by the prompt, and they spread outward from the center.

| Layer | Areas |
| --- | --- |
| Early | Town 1, Village 2 (one of them is the starting point) |
| Middle | Town 2, City 1 |
| Late | One each of Village, Town and City |

The keys of `world_data` are saved in this order (the reason the order affects the display is in [§2.23](npc.md#223-creating-an-npc)).

```text
name / overview / structure_description / story / days_elapsed
story = {world_situation, story_flow, current_rumor, current_story_phase}
```

`145_` is the MOD that uses the text you entered as the world's overview unchanged (VERIFICATION.md [§3.96](../../verification/3.96.md)).

### Which function to hook

The screen receives `generate_new_world` as an argument (`generate_new_world_callback`) and stores that function object.
The screen is built before the title is displayed, so a wrapper applied after waiting for a lazy import may be too late.
Hook a function that its caller looks up as a module attribute on every call.
To hook saving, use `save_world_json:write_obfuscated_json_file` (VERIFICATION.md [§3.4](../../verification/3.4.md)).

### Bulk generation (`一括生成`)

On the title screen, "World" (`世界`) → "Bulk Generate" (`一括生成`).
It generates whatever has not been generated yet among settlement details, settlement quests, character details, shop goods and images, and writes it into the world data.

```text
InstantaleApp.show_world_bulk_screen
InstantaleApp.run_world_bulk_generation(world_path, stop_event, progress)
  scripts.world_bulk_generation:BulkGenerator.run → _run
    plan_tasks(world, root)                       the list of tasks
    GameGenerationBackend.generate(task, world)   one task (scripts.world_bulk_backend)
    atomic_world_write(path, world)               saves the world data after every task
  scripts.hud.hud_world_bulk:WorldBulkScreen.update_progress(state)   the screen's "done / remaining / failed"
scripts.llm.batch_worker (RequestWorker / batch_requests)   raises send failures to the caller
```

- To hook the start and end, use `run_world_bulk_generation`. `scripts.world_bulk_*` is imported after "Start/Resume" (`開始／再開`), and by the time the loader reapplies the MODs, `BulkGenerator.run` is already running
- At the start, `set_ai_models` is called and the send functions are recreated ([§2.12](llm.md)). It is not called when there are no tasks (VERIFICATION.md [§3.132](../../verification/3.132.md))
- "Stop" (`中断する`) sets `stop_event`. The next run resumes from the remaining tasks
- Tasks are executed one at a time, in order. Depending on what is generated, the number of remaining tasks increases
- Residents are written into the raw data by `save_area_json:write_area_data_to_world_dict`. Creation of the character objects (`World.generate_character`) is not called
- The first town, made during world generation, does not go through `write_area_data_to_world_dict` (`save_world_json:generate_new_world` writes it directly. VERIFICATION.md [§3.178](../../verification/3.178.md))
- Prompt rewrites by MODs are applied (VERIFICATION.md [§3.100](../../verification/3.100.md))

`progress(state)` may be called from any thread.
The keys of `state` are `status`, `completed`, `remaining`, `failed`, `kind` and `label`.
If `kind` is `portrait` and `label` is a name, the screen shows `NPCの画像: 名前` (NPC image: name).

| Task | What one task generates | Time per task (local LLM and image generation) |
| --- | --- | --- |
| `area` | Settlement details and quests. About 60 tasks are added | 44 s |
| `story` | The fixed quests. Tasks for 5 backgrounds and 4 to 6 monsters are added | 15 s |
| `npc` | A character's details | 1.5 s |
| `shop` | A shop's goods. One shop is split into 3 tasks. `ids` is `(area, node, facility, stage)`. The requests are the same as for trading, `shop_item_generator_ordinary` / `shop_additional_item_generator_ordinary` | 3.1 s |
| `portrait` | A portrait (2 images) | 12.0 s |
| `background` | A background (1 image) | 7.2 s |
| `monster` | 1 monster image | 14.3 s |

Running all the remaining tasks of one world took 89 minutes for 632 tasks, and image generation was 73% of the task execution time (VERIFICATION.md [§3.173](../../verification/3.173.md)).
Monster tasks stay in the return value of `plan_tasks` even after their images are generated.
Do not use the length of the return value as the number of remaining tasks.

## 2.35 Character creation, and the image prompt prefix

### Key points

- The prompts of random creation and the portrait contain no world information. Left as they are, they tend to produce similar mercenaries in any world
- The game always adds fixed words, including `medieval`, to the image prompts of characters and backgrounds
- No process that reads a trait's `severity` after creation has been found

### The creation screen

The screen is `scripts.create_world:StoryApp(screen_manager, start_game_callback, world_name, generate_character_image_callback)`.

| What to check | Where to look |
| --- | --- |
| The world the character being created belongs to | `StoryApp.world_name`. `app.world_dict` can hold the data of another world. Read `worlds\<world name>\world_data.json` (the XOR of [§2.16](world-save.md#216-saves)) |
| Whether the creation screen is displayed | `root.current` of the game's app is `'character_create'`. After "Back" (`戻る`) it is `'world_choice'`. "Back" does not go through `InstantaleApp.return_to_title` |
| The character being created | `StoryApp.character_vm` (`CharacterVM`). Its fields are Kivy properties, so they do not appear in `vars()`. Get them with `properties()` |
| The remaining talent points | There is no attribute. They exist only in the string `残り才能: 2497(-61)` (talent left) on the screen. The part in parentheses is the points this character uses |

The fields of `CharacterVM`:

- `name` / `gender` / `age` / `backstory` / `look_description` / `category` / `gold` / `point_use`
- `attribute_*` (the six ability scores) / `skill_1` / `skill_2` / `trait_1`

The state during generation:

| Value | Meaning |
| --- | --- |
| `StoryApp.loading_fields` | Field name → whether it is being generated. `_update_loading_animation` overwrites the text of the true ones with `…` |
| `StoryApp.dice_disabled` | While true, random creation is disabled. It stays true until the portrait created afterwards is finished |
| `is_image_generating` of the screen | While true, pressing the portrait panel does not start a regeneration |
| `image_load_text` of the screen | The text in the portrait panel. While it holds text, generation is considered in progress and `人生を始める` (Begin Life) is disabled |

Generating skills and traits (`run_with_loading_cleanup`) restores these values even when it terminates with an exception.
Random creation, the portrait, and the check after `人生を始める` do not, so the loader's `stalls` restores them (TECH.md [§5.12](../tech/jobs.md#512-waiting-when-a-worker-thread-has-terminated-abnormally-instantale_modloaderstalls)).

Selecting the card of a world that has a protagonist loads the existing save.
The creation screen opens from the card of a world with no protagonist.

### Requests to the LLM

All the functions are in `scripts.llm.llm_manager_character_create`.

| Function | When it is called | What is passed |
| --- | --- | --- |
| `create_character(talent_point_left)` | Random creation (`on_dice_press` → `generate_random_character`) | Only the talent points |
| `create_look(name, gender, profile, look)` | 1 to 2 seconds after the response of random creation | Name, gender, origin, and the appearance in Japanese |
| `create_skill(character_data, skill_request)` | "Generate" (`生成`) in a skill frame | The character's data and the request |
| `create_trait(character_data, trait_request)` | "Generate" in the trait frame | The same |

- None of the requests contains the world's name, overview or situation. Requests that generate NPCs (`create_settlement_detail` and others) contain the world overview and the map structure
- The records are saved under `output_data\unknown\unknown\`. The folder names for the world name and the protagonist name become `unknown`
- What is used for the protagonist's portrait is the English elements (8 or fewer) that `create_look` returns. The `image_generation_prompt` in the response of random creation is not used
- The portrait is saved in `characters\<name>` in the world's folder
- The skill and trait prompts assume a world with magic, both in the example attributes (fire, water, poison, darkness and so on) and in `【その他】` (other)

`143_` is the MOD that adds the world information (VERIFICATION.md [§3.93](../../verification/3.93.md)).
The text to add is taken from `overview` and `story.world_situation` (the situation) of `world_dict["world_data"]`.

### Talent points

What is passed to random creation is exactly the accumulated talent points (`talent_point` in `common_savedata.json`).
Starting the story does not reduce them.

| Guideline the prompt gives | Contents |
| --- | --- |
| Strength | 10 is feeble, 30 is a competent adventurer, 60 is a renowned master, 150 is a legend |
| Allocation | Roughly 1/3 each to skills, abilities and age |
| Age | 44 is 0. 40 is 1, 33 is 4, 30 is 7, 25 is 23, 20 is 66. From 45 up, 1 point returns per year |

Even with a guideline added, the LLM uses only about 10 to 30 points on ability scores, skills and traits (VERIFICATION.md [§3.93](../../verification/3.93.md)).
The formula with which the screen calculates the points used (`StoryApp.set_point_use`) cannot be read because it is compiled.
The benefit of spending points on a younger age is a shorter period for rest at an inn and the like ([§2.17](growth.md#217-experience-level-and-training)).

### Traits

- There is only one trait field, `trait_1`. Even if the response of random creation has two, only one is stored, and the field can also be empty
- The fields of `TraitVM` are `name` / `description` / `severity`. The return value of `to_dict()` has the same format as one entry of the save's `player_data.traits`
- `severity` (-10 to +10) is the talent-point cost or gain that `create_trait` returns, and no process that reads it after creation has been found
- The description is included in more than 30 kinds of requests for conversation, battle and quests, but is not used in numeric calculations. `346_` is the MOD that reflects it in the calculations (VERIFICATION.md [§3.130](../../verification/3.130.md))
- No process adds or removes traits during play

Pressing the frame (`scripts.hud.hud_charamake:TraitButton`) opens `TraitPopup` (a `ModalView`, 625×500).

| Widget | Name |
| --- | --- |
| The `TextInput` for the name and the description (editable) | `trait_popup_name` / `trait_popup_description` |
| The `Label` for `消費ポイント: n` (points consumed: n) | `trait_popup_point_label` |

The string in the description field contains line breaks for display (`insert_newlines`), and `trait_1.description` does not.
Pressing "Generate" regenerates `trait_1`, using the name and description in the fields as the request. The popup stays open and its fields are updated.
Firing the press events from a script (`click`, `on_press` / `on_release`) does not send the request.

### The image prompt prefix

`image_generation.<method>.image_generation_creature` and `image_generation_background` add fixed words before and after the elements the LLM returned.

| Image | Before | After |
| --- | --- | --- |
| A character (`generate_character_image(world_name, name, category, prompt)`) | `full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, watercolor, standing,shabby, ` + category | `empty background,black background,wallpaper` |
| A background (`generate_background_image(world_name, location, prompt)`) | `masterpiece, best quality, watercolor, fantasy setting, medieval, highly detailed, ` | None (the negative prompt has `photoreal, modern, urban, ...`) |

- The list that the prompt describes as "added automatically" (`[medieval, masterpiece, high quality, full body, standing, black background]`) differs from the actual prefix
- For a character, the text including the prefix is written into `prompts.json`, and then passed as the first argument of the drawing function for each method (`generate_image_anime` / `generate_upscaled_image_anime` / `generate_image_real_lcm` and so on)
- For a background, `generate_and_save_background(world_name, location, positive_prompt, negative_prompt)` writes `prompts.json` and draws
- No `prompts.json` is created for enemy and monster images. Their prefix is unconfirmed

### The background of a quest's destination

It is drawn when the protagonist arrives, in this order.

1. `scripts.llm.llm_manager.background_image_creator_new_2(area name, None, "<area name> - 入口", "")` returns a pydantic object that has the list of words in `prompt`
2. The words are joined with `, ` and passed to `generate_background_image(world_name, "<area name> - 入口", prompt)`. If the list is passed without joining, the string `['…', '…']` goes into `prompts.json`
3. The path of `worlds\<world name>\backgrounds\<place name>\image.png` is returned. If the file already exists, it is not drawn

`入口` (entrance) changes with the display language (`- Entrance` in English, `- Вход` in Russian, `- 入口` in Traditional Chinese).
Both functions can be called from a background thread.
From a MOD, use the loader's `imagegen.draw_background` (TECH.md [§5.11](../tech/images.md#511-image-generation-imagegen)).

## 2.36 The world setting hard-coded in prompts

There are 5 kinds of text that are included unchanged in prompts regardless of the world's settings and that determine the genre or the way of life in the world.
`144_` is the MOD that removes them (VERIFICATION.md [§3.95](../../verification/3.95.md)).

| Kind | Requests that contain it | Contents |
| --- | --- | --- |
| The role sentence | About half of the game's requests (29 of 58 kinds) | "You are a dark fantasy TRPG's ..." and the like (the table below) |
| The tone of conversation | The 4 kinds of conversation (`conversation_facilitator` and so on) | "This world is a dark fantasy with no salvation, and ...". It is not the game's text; the bundled rule of `111_` adds it |
| The reason for permission | Conversation, `master_ai_facilitator`, `check_world_content_violation`, `check_illegal_content` | "Because it is a dark fantasy, criminal acts such as ... are permitted." |
| `【共通世界観】` (common world setting) | `create_world_overview`, `create_story`, `create_settlement_detail` | Adventurers belong to guilds, have a low social standing, and many die or retire with lasting aftereffects |
| The image prompt prefix | Images of characters and backgrounds | The table in §2.35 |

The openings of the role sentence:

| Opening | Requests |
| --- | --- |
| `あなたはダークファンタジーTRPGの〜` (You are a dark fantasy TRPG's ...) | Narration (`quest_starter` / `quest_summarizer` / `quest_referee_event_resolve` / `field_event_evaluator` and so on), vacation, training, `life_detail_setter` |
| `あなたはダークファンタジーRPGの〜` (You are a dark fantasy RPG's ...) | NPC generation (`master_ai_npc_generater` / `npc_detail_generater` / `guard_npc_generator` / `colosseum_enemy_generator`), `narrator` / `narrator_initial`, and world and town generation |
| `あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』の〜` (You are the adult-oriented, rugged and merciless dark fantasy RPG "Instantale"'s ...) | `create_character` (`create_skill` and `create_trait` do not have "Instantale" in the sentence) |
| `あなたはいわゆる大人向けのダークファンタジーRPGの〜` (You are a so-called adult-oriented dark fantasy RPG's ...) | `create_look` / `check_illegal_content` |
| `あなたは中世ファンタジーRPGビジュアルノベルの〜` (You are a medieval fantasy RPG visual novel's ...) | `background_image_creator` |
| `あなたはダークファンタジーTRPGシステムのベースモデルとして` (You, as the base model of a dark fantasy TRPG system) | `quest_referee_with_free_action` |

- Of the 29 kinds, 20 have no world information anywhere in the request, so the only world setting the LLM receives is the role sentence. These are narration, quest progression and summaries, vacation, training, NPC details, backgrounds and character screening
- An `- エリア:` (area) item follows `【共通世界観】` only in `create_settlement_detail`. In the other two, `【予め指定済みの設定】` (preset settings) and `【手順】` (procedure) come right after. In `create_story` there are also line breaks inside the item
- The area item (one base per area) is an explanation of the game's mechanics, not of the world setting

<!-- ja-source: 0=da39a3ee5e 1=fd2ed84d61 2:2.27=56d4569612 3=c6776fceb4 4=df9801faba 5=8467fc27a5 6=fa3a7464f8 7:2.35=ef9da0a0a5 8=f06ed8fde5 9=95e79b91b5 10=85bb8f65cb 11=ab17c5b5f9 12=b2f81a1c4a 13=5950f25707 14=c0a8644738 15:2.36=05848eb769 -->
