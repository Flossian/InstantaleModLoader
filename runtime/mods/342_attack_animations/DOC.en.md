# `342_attack_animations`: Attack animations match the weapon and element

In the game without MODs, the battle referee LLM chooses the attack animation from 8 kinds (slash, fire, ice, lightning, earth, and the area versions of fire, ice, and lightning).
Whether you shoot a gun, fire a bow, or punch with a fist, almost every attack shows the same slash image.
With this MOD installed, the animations the referee can choose from increase, and an image and sound effect that suit the weapon or technique appear.

| Added animation | Attacks it suits | Image |
|---|---|---|
| Heavy blow, cross slash, thrust | Greatswords and axes, dual wielding and combos, spears and rapiers | Newly added |
| Blade of light | Beam sabers, magic swords | Newly added |
| Whip | Whips, chains, tentacles | Newly added |
| Strike | Fists, kicks, clubs, hammers | Built into the game |
| Claw, bite | Beast attacks | Newly added |
| Arrow, throw | Bows and crossbows, throwing knives, shuriken, stones | Newly added |
| Gunshot, rapid fire, scatter shot, sniping | Pistols and rifles, machine guns, shotguns, sniper rifles | Newly added |
| Beam | Lasers, beam guns, railguns | Newly added |
| Shockwave | Shockwaves, roars, sound waves, qigong | Newly added |
| Poison (single and all) | Poison, acid, poison mist | Newly added |
| Explosion | Bombs, grenades, rockets | Built into the game |
| Water | Water magic (single) | Built into the game |
| Wind, light, dark, mana | Each kind of magic (single and all) | Built into the game |
| Water and earth (all) | Water and earth magic that engulfs everyone | Built into the game |

- Which animation is shown is still chosen by the referee. It is chosen from the descriptions of the weapon you have equipped and the technique, so even the same weapon may give a different animation depending on the technique
- "Built into the game" means images that were in the game but were not used
- For the newly added ones, you can choose in the settings between "Subdued" (default; a size and brightness close to the game's slash) and "Bright" (a size larger and a stronger glow)
- The GUI's `Settings…` screen shows a sample with the 17 newly added kinds lined up in Subdued and Bright. They repeat at the same speed as in battle, and you can choose the background from black, dark gray, and light gray
- Sound effects change as follows: guns, beams, and mana use the lightning sound, explosions use the big fire sound, poison uses the sound of flames flying, and heavy blows, bites, shockwaves, and earth use the strike sound
- Animations appear, as before, only when the protagonist and companions attack an enemy

## Troubleshooting

| Symptom | What to do |
|---|---|
| The new animations never appear | Check whether `out\attack_animations.log` has a `widened vfx for` line. If not, the choices are not reaching the referee |
| It is chosen but the slash or fire image still appears | Check whether the line for that animation in the same log shows `no art` or `NOTE … no … effect call` |

<!-- ja-source: 0=da39a3ee5e 1=a84f00a338 2=e20baab961 -->
