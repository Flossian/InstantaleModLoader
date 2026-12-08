# `246_probe_charamake_traits`

Records where the character creation screen keeps traits and what the trait window is made of. It keeps the trait field of `StoryApp.character_vm` before and after a trait is created or deleted, random creation, and a preset load, the name, description, and cost text that `TraitPopup` receives together with its widget tree, the index of `TraitButton`, `TraitVM.to_dict`, and the arguments and return of `create_trait`. This is groundwork for showing the effects of `346_player_trait_effects` in the trait window on the creation screen. Output goes to `out\charamake_traits.log`

<!-- ja-source: 0=da39a3ee5e 1=044ecd78de -->
