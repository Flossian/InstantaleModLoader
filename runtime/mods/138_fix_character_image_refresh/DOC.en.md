# `138_fix_character_image_refresh`: Regenerated portraits and faces show up immediately

The game overwrites a character's images to fixed files under `characters\<name>\` (`reduced_color_image.png` for the portrait, `face_image.png` for the face, and so on).
The images on screen keep pointing at the same file, so the old image in the cache keeps showing.
When you regenerate an NPC, the game redraws the portrait, but the face in the party panel stays old until the game is reloaded.

With this MOD installed:

- When a character's image has been drawn, it reloads every on-screen image that points at that character's folder.
  This covers the portrait on the character sheet, the portrait in conversation and the face in the party panel (including the slots added by `116_ui_party_expand`)
- It reloads only the images of the character that was drawn. It does not touch other characters' images
- It does not depend on the image generation method (`sdcpp_cuda` / `sdcpp_vulkan` / `sdcpp_cpu` / `diffusers_openvino`).
  It hooks only the method selected in the game's `config.json` (the four are mutually exclusive, and the game loads only the one selected)
- Images drawn with the protagonist's regenerate button in `408_visual_changes_based_on_equipment` also pass through the same function, so they are reloaded too

It rewrites neither files nor saves. It only reloads what is shown on screen.

## When something goes wrong

| Symptom | Where to look |
|---|---|
| The face stays old after regenerating | Does `reloaded N image(s) of <name>` appear in `out\character_image_refresh.log`? If not, that image does not point at that character's folder |

<!-- ja-source: 0=da39a3ee5e 1=83342384d6 2=b2c6b65646 -->
