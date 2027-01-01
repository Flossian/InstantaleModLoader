# Images, expressions and outfits

| Goal | API to use | Section |
|---|---|---|
| Hook a function that generates images of characters or enemies | `imagegen.wrap_creature` | §5.11 |
| Generate the image of a place or a portrait in advance | `imagegen.draw_background` / `imagegen.draw_portrait` | §5.11 |
| Choose the generation method (txt2img, img2img, two stages) | `imagegen.methods` | §3.3.24 |
| Switch a conversation portrait by expression | `expressions` | §3.3.29 |
| Switch to outfit images depending on the situation or the player's choice | `outfits` | §3.3.46 |

## 5.11 Image generation (`imagegen`)

The modules that generate images of characters and enemies are in a separate package for each image generation backend, and the game imports only the selected one (GAME.md [§2.33](../game/images.md#233-image-generation-backends)).
A MOD passes only the function name and the loader absorbs the differences between backends.

```python
from instantale_modloader import imagegen

@imagegen.wrap_creature(ctx, "generate_character_image", safe=True)   # Wraps the function of the same name in the selected backend
def generated(orig, *args, **kwargs): ...
```

| Function / constant | Contents |
|---|---|
| `wrap_creature(ctx, function name, **options)` | A decorator that hooks the function of the same name in the selected backend. `options` are passed to `ctx.wrap` |
| `creature_targets(function name)` | The list of targets to hook (`module:function`) |
| `creature_module()` / `background_module()` | The imported `image_generation_creature` / `image_generation_background` module. None if there is none |
| `backend()` | The backend's name in `config.json` (`sd_backend.name`). None if it cannot be obtained |
| `quality("portrait")` | The image quality in `config.json` (`portrait` / `enemy` / `background`). None if it cannot be obtained. `config.json` is read on every call |
| `FAMILIES` / `CREATURE_FORMAT` | The mapping from backend name to package name, and the format string of the module name |

- If the backend name cannot be obtained or is unknown, hooks are registered for all four backends. Hooks for a backend that is not imported stay deferred and are never applied
- If `required` is omitted, it is `True` only when a known backend name was obtained
- Switching the backend restarts the game, so getting the backend name once at injection is enough

### Generating the image of a place in advance

The game generates the image of a place when the protagonist arrives there.
A MOD that shows the image before arrival runs the same steps as the game (GAME.md [§2.35](../game/world-generation.md#235-character-creation-and-the-image-prompt-prefix)) beforehand with `draw_background`.
The game uses that image on arrival, so the number of images generated does not increase.

```python
imagegen.take_turns(ctx)                   # Call inside apply(). Serializes image generation by the game and MODs, one image at a time
imagegen.draw_background(world_name, area_name, location_name)   # Call on a background thread. Generates one image of a place and returns its path. None if it could not be generated
```

- Call it on a background thread. One LLM request and one image generation take about 10 seconds
- A MOD that uses `draw_background` calls `take_turns(ctx)` inside `apply()`. There is one model and one GPU, so it cannot run at the same time as the game's image generation
- If the image already exists, it returns the path without generating
- Do not read a file while it is being generated. Wait for the return value
- Exceptions from the LLM and image generation propagate to the caller unchanged. The MOD decides what to show when an image could not be generated

If an image of the same place is generated while a call waits for its turn, the wrapper registered by `take_turns` returns the path of that image without generating again.
An image that already existed before the wait started is not reused, so pressing `画像の再生成` (regenerate image) does generate a new one.
Only when the background generation finishes while the game is generating its prompt does the game generate the image of the same place once more.

The portrait of a person can be generated in advance in the same way.
The game generates a portrait when the first conversation with that person starts.

```python
imagegen.draw_portrait(world_name, name, character.category, character.look)   # Call on a background thread. Returns {"fullbody": path, "face": path}. None if it could not be generated
imagegen.portrait_files(world_name, name)   # The paths of the images that already exist. None if there are none
```

- It does not call the LLM. The time it takes depends on the image quality setting (10 to 40 seconds)
- When the conversation starts, the game uses that image. Even if the conversation starts during generation, the wrapper of `take_turns` does not generate the image of the same person twice

The test is `test_imagegen.py`.

## 3.3.24 Choosing the image generation method (`imagegen.methods`)

This passes the method for regenerating an image between the MOD that provides methods and the MODs that select one.
At present `343_` provides the methods, and `343_` itself and `335_` let the player choose.

```python
imagegen.declare_methods(owner, ctx, fn)    # the providing side. Call inside apply(). fn(kind) -> a list of available methods ("img2img" / "chain")
imagegen.methods("portrait")                # the selecting side. The first is always "txt2img". Only txt2img if there is no providing MOD
with imagegen.drawing_method("img2img"):    # the selecting side. Call the generating function inside this block (same thread)
    ...
imagegen.method_now()                       # the generating side. The method selected on this thread (None if none)
imagegen.METHOD_LABELS                      # names shown in the options (chain is "txt2img→img2img")
```

| Method | Contents |
|---|---|
| `txt2img` | The game's own processing |
| `img2img` | Uses the current image as the input |
| `chain` | Generates with two models in sequence |

- Kinds are `portrait` / `enemy` / `background`
- If `methods` returns only txt2img, generate without showing a selection screen
- The selected method applies only to the same thread inside the `with` block. It does not affect other image generation
- An unknown method is treated as txt2img
- One registration per owner (`owner`). If `fn` raises an exception, that MOD is treated as having provided nothing

## 3.3.29 Expressions of conversation portraits (`expressions`)

This passes expression variants of a character between the MOD that generates them (`343_`) and the MODs that display them (`347_` and `404_`).
The generating MOD generates variants only when a displaying MOD has declared that it wants them.

### The displaying side

```python
expressions.want(owner, ctx)                    # call inside apply(). Declares that variants should be generated

# When having the LLM choose
expressions.guide()                             # the description of expressions for the LLM (those in the current list and how to choose)
expressions.name_of(answer.get("expression"))   # converts the returned value to an expression name. neutral if not in the current list

# When displaying (main thread)
base = expressions.portrait_path(character)     # the path of the character's portrait (fullbody of image_src)
expressions.show(widget, folder, "smile", base) # switches the widget's image to the variant (base if none). Does nothing if the widget shows another character
```

| Function / constant | Contents |
|---|---|
| `names()` / `entries()` | The names of the current expressions / a list of `(name, meaning)`. The first is `neutral` |
| `guide(lang=None)` | The description of the expressions. Pass `llm.prompt_language()` or `req.lang` as `lang`. Japanese if omitted, English for a language not in `GUIDE_FORMS` |
| `image(folder, expression)` | The path of the variant that corresponds to the current portrait. None if there is none (the caller shows the game's portrait) |
| `put(widget, path)` | Switches the widget's image. Even with the same path, reloads the file if it was updated |
| `character_dir(world, name)` | The character's folder |
| `NAMES` / `VARIANTS` / `GUIDE` | The list of basic expressions / those of them generated as variants / the Japanese description |
| `MEANINGS` / `MEANINGS_BY_LANGUAGE` | The meanings of the basic expressions (Japanese / other languages) |

- The basic expressions are `neutral` / `smile` / `angry` / `sad` / `surprised`. No variant is generated for `neutral`, and the game's portrait is shown
- The generating side registers the list. Without a registration it is the five basic expressions, so use `names()`, not `NAMES`
- Declare the expression field of the return type as `str` and convert it with `name_of`. If the return type restricted the values, a value not in the list would fail validation for the whole response and no line would be displayed
- If a MOD decides outfits, `show` uses images from the outfit's folder (§3.3.46)

### The generating side

```python
expressions.define(owner, ctx, rows)            # call inside apply(). Registers a function that returns the list of expressions to use (additional expressions)

if expressions.wanted():                        # generate only when a MOD has declared
    folder = expressions.character_dir(world, name)
    stamp = expressions.stamp(folder)           # the SHA-1 of the source image (generated_image.png). Get it before starting to generate
    plan = expressions.plan(folder, wanted, stamp)  # if the SHA-1 in source.json equals stamp, the expressions to generate, rename and delete. None otherwise
    if plan is None:
        expressions.clear(folder)               # regenerate everything
    else:
        expressions.tidy(folder, plan)          # performs the renames and deletions; generate only plan["draw"]
    ...save the variants to expressions.variant_path(folder, "smile") and so on (write the mark MARK_KEY: MARK_VALUE into the png)
    expressions.seal(folder, stamp, names=expressions_to_show, complete=whether_all_generated, tags=tags_per_expression, ids=ids_of_additional_expressions)
```

| Function | Contents |
|---|---|
| `define(owner, ctx, rows)` | `rows()` returns `[{"name": name, "meaning": meaning}, ...]`. It is called every time the list is referenced, so a settings change takes effect from the next conversation |
| `is_valid_name(name)` | Whether the name can be used for an additional expression. Lowercase letters, digits and `_`, starting with a lowercase letter (`NAME_PATTERN`), and not the name of a basic expression |
| `plan(folder, wanted, stamp)` | `wanted` is `[{"name", "tags", "id"}, ...]`. Returns `{"keep", "draw", "rename", "remove", "stale"}`. Only expressions whose tags changed are regenerated, and those whose name alone changed get their file renamed |
| `needs(folder, wanted)` | Whether the character needs any variant generated, renamed or deleted |
| `complete(folder)` | Whether `source.json` records that all expressions were generated. A character with `False` is regenerated next time |
| `is_placed(folder, expression)` | Whether it is an image the player placed. If `True`, do not generate it and do not include it in `names` of `seal` |

Constraints:

- Always write the `MARK_KEY` mark (a tEXt chunk) into a variant's png. A png without the mark is treated as an image the player placed
- If some expressions could not be generated, put only the generated ones in `names` and call `seal` with `complete=False`. The generated variants are displayed
- For an expression whose tags changed but could not be regenerated, keep the previous image, put it in `names`, and pass the previous tags (`plan["stale"]`) in `tags`. It becomes a target of generation again next time
- Call `seal` with empty `names` also for a character whose face cannot be detected. This prevents repeated detection on the same image
- If `wanted()` is `False` on a background thread, wait with `ctx.wait_booted` until all MODs have been applied and call it again. The declaration of a MOD applied later may not be registered yet (VERIFICATION.md [§3.132](../../verification/3.132.md))
- Do not add an ON / OFF setting for variants on the generating side. The declaration of the displaying side alone decides whether they are generated

### Storage location and display conditions

Variants are stored in `expressions\` under the character's folder (`worlds\<world>\characters\<name>\`).

| File | Contents |
|---|---|
| `<expression>.png` | A variant. Images saved by the generating side and images the player placed are in the same folder |
| `source.json` | The SHA-1 of the source image, the expressions to display, tags and ids |

| Image | Display condition | What the generating side does |
|---|---|---|
| A variant with the mark | It is recorded in `source.json` and the SHA-1 matches the current source image | Deletes and regenerates it when the portrait is regenerated |
| An image the player placed | Always displayed. Regenerating the portrait does not change this | Neither generates nor deletes it |

### Design reasons

| Design | Reason |
|---|---|
| Compares with the SHA-1 of the source image | Portraits are also regenerated from the game's button and by other MODs. Whatever the route, an old variant is not displayed |
| `source.json` is deleted while everything is being regenerated, and `image` returns only the expressions recorded in `source.json` | Partially written variants, and variants saved late by a job for the previous portrait, are not displayed |
| The mark inside the png determines whether the player placed the image | One storage folder is enough for both. A variant left without `source.json` by an interrupted generation can still be identified as the generating side's |
| Placed images are not excluded because of their modification time | Copying a file keeps the modification time, so a placed image would not be displayed |
| A generating side that writes no mark is also supported (`marked` / `legacy`) | A variant without the mark is the generating side's if its name is in `source.json`. Once all variants have the mark, `marked` is recorded and only the mark is checked from then on. Unmarked variants that could not be deleted are recorded in `legacy` and not displayed |
| While `source.json` cannot be read, an unmarked image is not regarded as placed | Which kind it is cannot be determined, so it is not displayed. Regenerating in this state also deletes images the player placed |
| `source.json` is written with `write_json`, and its content is cached with the file number, size and modification time as the key | It is referenced on the main thread at every response in a conversation. On Windows, replacing the file is sometimes refused temporarily |
| `show` reloads an image whose modification time changed | Variants are regenerated under the same file name, so Kivy's image cache would keep returning the old image |

The tests are `test_expressions.py` and `test_sd_variants.py`.

## 3.3.46 Outfits per situation (`outfits`)

Switches a character's images to those of another outfit only during, for example, quests or battles, or while the player has chosen an outfit.
The player places the images, and neither the loader nor a MOD generates them.
At present `413_` (by situation) and `415_` (by the player's choice) decide the outfit, and MODs that display expressions support it automatically through `expressions.show`.

```python
outfits.offer(owner, ctx, fn)        # the side that decides the outfit. Call inside apply()
fn(app, character folder) -> outfit name / None (usual clothes)
outfits.dress(widget)                # switches the widget's image to the current outfit's (main thread). The path of the switched or reloaded image / None
outfits.follow(owner, ctx)           # keeps switching to the current outfit right after the game sets an image, and after loading. Call inside apply()
outfits.paint(app)                   # switches every image on display to the current outfit's (main thread). Call it when the answer for the outfit changes
```

Images are placed under the character's folder (`worlds/<world>/characters/<name>/`).

| File | Purpose |
|---|---|
| `<outfit>/reduced_color_image.png` | Portrait |
| `<outfit>/face_image.png` | Face image (companion panel) |
| `<outfit>/expressions/<expression>.png` | Expressions. Shown if the name is in the current list |

For outfits the player chooses, one image in the `outfits` folder makes one outfit.
The file name is the name of the outfit, and Japanese names work too.
The outfit name that `fn` returns is `outfits/<name>`, made with `outfits.costume(name)`.

| File | Purpose |
|---|---|
| `outfits/<name>.png` | Portrait (`.jpg`, `.jpeg` and `.webp` also work. For the same name, png comes first) |
| `outfits/<name>.txt` | Description of the outfit (optional) |
| `outfits/<name>/face_image.png` | Face image (companion panel) |
| `outfits/<name>/expressions/<expression>.png` | Expressions |

| Function | Contents |
|---|---|
| `current(folder)` | The name of the current outfit. None for the usual clothes |
| `resolve(path)` | Converts the path of a character image used by the game into the path of the image to display for the current outfit |
| `route(folder, base)` | The folder to search for expressions, and the portrait to display for `neutral` |
| `variant(outfit folder, "smile")` | The expression image in the outfit's folder. None if there is none |
| `parse(path)` | `(character folder, outfit / None, expression / None, file name)`. None if it is not a character image |
| `owns(path, folder)` | Whether the image is in that character's folder (outfits and expressions included) |
| `shows(path, folder)` | Whether it is an outfit portrait or outfit expression of that character |
| `owners()` / `withdraw(owner)` | The owners of the registrations in effect / removes a registration |
| `is_valid_name(name)` | Whether it can be used as an outfit name (lowercase letters, digits and `_`, starting with a lowercase letter. `expressions` and `outfits` are not allowed) |
| `costumes(folder)` | The list of names of the outfits placed for the player to choose |
| `description(folder, name)` | The description of the outfit. Reads UTF-8, UTF-16 and Shift_JIS. An empty string if there is none |
| `costume(name)` / `costume_of(outfit)` | Makes the outfit name for a chosen outfit / its name if the outfit is one the player chooses, otherwise None |

Specification:

- Only files that exist are switched. Without a face image the face stays that of the usual clothes, and without a portrait the portrait and expressions stay those of the usual clothes
- For an expression missing from the outfit's folder, the outfit's portrait is displayed. Expressions of the usual clothes are not used
- With several registrations, `fn` is called in order of the owners' names and the first outfit returned is used. Exceptions, unusable names, outfits without a folder and chosen outfits without a portrait are ignored, and the next registration is tried
- With no registration, no function changes any image
- A widget's image is switched only when `dress` or `paint` is called and when a hook of `follow` runs. Call them after the functions that set the image have run (GAME.md [§2.5](../game/conversation.md#25-conversation)), not from a function that runs periodically
- `follow` hooks the functions that set the images of the conversation portrait, the character sheet and the companion panel (`outfits.ENTRIES`). Even if several MODs call it, there is only one wrapper

Reasons for the design:

| Design | Reason |
|---|---|
| Does not read or write the character data (`image_src`) and refers only to the path of the widget's image | Saved data is not changed |
| Refers to neither the mark nor `source.json` for outfit expressions | The person who placed the images chose them, so variants from the generating side that were moved together with their folder are displayed too |
| `dress` reloads an image if its file was updated, even when the path already matches | Replacing an image during play takes effect |

The tests are `test_outfits.py` and `test_companions_outfits.py`.

<!-- ja-source: 0=da39a3ee5e 1=620dc90c13 2:5.11=8bb2392f99 3=4bbee57e2c 4:3.3.24=236b349e37 5:3.3.29=235cde3235 6=85d27558d6 7=939d1b97cf 8=d13f9afbb9 9=e2521d9cb8 10:3.3.46=be349359de -->
