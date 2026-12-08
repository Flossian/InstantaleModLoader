# `353_unarmed_combat`: Fight bare-handed with damage that matches your strength

In the unmodded game, when the protagonist attacks without a weapon, almost no damage comes out regardless of attack power.
With this MOD installed, a bare-handed attack becomes as strong as the attack power suggests, and grows with unarmed mastery, which rises the more you punch, and with the gauntlets you wear.
Attacks while holding a weapon do not change.

## Bare-handed strength

A bare-handed attack uses the attack power plus the following two in place of the weapon's attack power.

| What is added | Amount |
| --- | --- |
| Unarmed mastery | 2 STR for each ★ |
| Gauntlets | 50% of the defense of the gauntlets you wear (can be changed in the settings) |

Bare-handed with neither mastery nor gauntlets, for a protagonist with STR around 16, is about 90% as strong as an ordinary weapon of the same difficulty.
The more you have trained STR, the stronger the fists, and if STR is far above the rest, they are stronger than an ordinary weapon.
The gauntlets' defense counts as it is for defense when you fight bare-handed too.

For magic used without a weapon, strength is decided by magic power.
Mastery and gauntlets are not added to magic.

## Unarmed mastery

It counts once for each hand that attacks bare-handed, and ★ rises with the count.
After the hand on which ★ went up, "Your unarmed mastery rose to ★2." (`格闘の熟練が★2になった。`) appears.

| ★ | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| Bare-handed attacks | 20 | 60 | 120 | 200 | 300 |

Mastery is recorded for each pair of world and protagonist.
If you remake the protagonist in the same world, mastery is counted again from 0.

## Screen

When bare-handed, the part in the parentheses of `Atk:420(+0)` in the ability panel becomes the bare-handed value (with Lv 70, ★2 and no gauntlets, `Atk:420(+480)`).
When you hold a weapon, the part in the parentheses returns to the weapon's attack power.

When bare-handed, a line `Unarmed ★1(21/60)` (`格闘 ★1(21/60)`) appears in the skill box of the character sheet (the current ★, the number of bare-handed attacks, and the number needed for the next ★).
When you hover over the box, the amounts that mastery and gauntlets add to the bare-handed attack and the number of attacks to the next ★ appear.
It does not appear while you hold a weapon.
The line on the character sheet appears when you have `121_ui_character_sheet` installed.

The referee is told that the protagonist is fighting bare-handed and the ★ of mastery, and attacks struck with a weapon are described as punches and kicks. Other actions such as magic are described as entered.

## Settings

| Setting | Meaning |
| --- | --- |
| Share of the gauntlets' defense added to bare-handed attacks (`籠手の防御力を素手の攻撃に足す割合`) | Default 50%. At 0, gauntlets do not affect the attack |
| Tell the referee you fight bare-handed (`審判に素手で戦っていることを伝える`) | Default on. When turned off, the extra line to the referee is not added |

## Troubleshooting

| Symptom | What to do |
|---|---|
| The damage of a bare-handed attack does not change | See whether a `bare hand:` line appears in `out\unarmed_combat.log`. If it does not, a weapon remains among the items you are wearing |
| Mastery does not go up | See the count in the `blow:` lines of `out\unarmed_combat.log`. If there is a `the world is unknown` line, the world name could not be read and counting is not done |

<!-- ja-source: 0=da39a3ee5e 1=7a9e4e0f9a 2=1da72a41f8 3=f88480dbb9 4=0921dae0cb 5=71e2bfd9bd 6=2daa9b304e -->
