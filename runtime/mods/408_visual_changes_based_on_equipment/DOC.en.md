# `408_visual_changes_based_on_equipment`: Redrawing a portrait adds the look of the equipment

A MOD that, when a portrait is regenerated, turns the look of the equipped weapon and armor into short English words and adds them to the image prompt of that time.

## Behavior

- The targets are the regeneration of NPC images and the drawing of the protagonist's portrait (the redraw by `335_player_portrait_regenerate`, and protagonist creation). It does not intervene in an NPC's first portrait generation (such as when a conversation begins).
- Nothing is added for a person with no equipment (the protagonist usually has no equipment at creation).
- The LLM is asked only when the equipment's name, description or kind, or the number of elements in the settings, changed compared with last time. If nothing changed, the saved words are added.
- Changes in enhancement value, price, rarity, attack power, defense, internal attributes and internal ID are not compared.
- What is added is only the argument passed to the image generation function for that one time. The game's character information, the original image prompt and the save data are not changed.

For getting equipment it uses the shared module `equipment.gear()`. Only when 333 is absent does it fall back to `weapon` and `wearable` in the game's `equipments`. 333's part information is used only for getting, and is not sent to the LLM.

The game passes `prompt` as an array, joins it with ", ", and places it between a prefix (`full-body, masterpiece, …` and `category`) and a suffix (`empty background, …`).
The equipment words are added after that array, so they go right after the appearance words and before the suffix.

## What is passed to SD1.5

What is passed to image generation (Stable Diffusion 1.5) is limited to elements of 4 words or fewer, made only of lowercase English letters, digits, spaces, hyphens and apostrophes.
Non-ASCII such as Japanese, phrases that are too long, and parentheses that would become SD's emphasis syntax are removed from both the LLM's reply and the saved words.
Even just before the image generation function, if non-ASCII is mixed in the part to add, it is not added and the original prompt is used to generate.

The added part is joined with ", " and is up to 60 characters.
The original portrait prompt (after the game adds its prefix) is already 161 to 303 characters, and uses most of the 75 tokens that SD1.5's text encoder reads at one time.
The part beyond that has a weaker effect, or, depending on the method, is cut off.
If the original prompt has the same element, it is not added.

The LLM is requested with structured output (a string array `prompts`). In an environment that cannot build structured output, it is picked from a free-text reply.

## Settings

`EQUIPMENT_PROMPT_COUNT` decides the maximum number of elements made when the equipment has changed.
The default is 1, the upper limit is 3, and at 0 nothing is added.
The upper limit is 3 to fit within the room in the character count above.

## Combination with other MODs

| MOD | When combined |
|---|---|
| `335_player_portrait_regenerate` | You can redraw the protagonist's portrait with the button on the character sheet. The equipment words are added then too |
| `138_fix_character_image_refresh` | The redrawn portrait and face appear on the screen on the spot. This MOD does not reload the screen |
| `333_equipment_slots` | The equipment slots MOD. If installed, equipment is read from there |

MODs do not call each other. All of them pass through the same image generation function, so each works there.

## Saved file

One file per playthrough (world x protagonist) is placed in `state/equipment_visuals/`. The form is as follows.

```json
{
  "characters": {
    "(character name)": {
      "fingerprint": "a hash made from the equipment's look and the number of elements",
      "prompts": ["black leather armor"]
    }
  }
}
```

Because `fingerprint` is saved, even after you quit the game, if the equipment has not changed, the LLM is not asked again.
The entry of a person who took off their equipment is deleted the next time that person is regenerated.
The protagonist's appearance (`player_look`) that an earlier version placed in the same file is deleted the next time it writes (335 keeps it in its own saved file).

## Dependencies

There is no direct import between MODs.
333 uses the `equipment` integration API, the LLM uses `ask` and `create_structure` of `instantale_modloader.llm`, the settings use the manifest, and saving uses `state.WorldStore`.
The equipment array sent to the LLM does not include `slot`.

For the image generation function, it hooks the one of the method chosen in the game's `config.json` (`sdcpp_cuda` / `sdcpp_vulkan` / `sdcpp_cpu` / `diffusers_openvino`).
If it cannot be read, it hooks all four (the methods that are not installed are not hooked and only wait).

## Tests

`python tools\tests\test_visual_changes_based_on_equipment.py`.
With a fake app, LLM and image generation function, it runs through the narrowing of words passed to SD1.5, how they are added, saving, the NPC regeneration path and the protagonist image path.

<!-- ja-source: 0=da39a3ee5e 1=40a763827b 2=286c2a592b 3=851f5459c1 4=c9f91edb09 5=379e0ec154 6=d07ffeb9af 7=cf74b0fe34 8=1688f6452c -->
