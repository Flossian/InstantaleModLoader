# `308_battle_damage_display`: Battle damage display

After the battle narration, the HP that actually changed in that one action is shown.
The damage you or your allies dealt to enemies and the damage enemies dealt to you or your allies are shown the same way, as numbers.

```text
Test Player swung the sword through and tore open the scout's side.
23 damage to Goblin Scout (HP 11/34)
Test Player took 8 damage (HP 52/60)
```

For increases and decreases caused by poison or status ailments (those that `319_battle_tactics` applies),
the cause of the damage is attached. Even when a number appears with no connection to the narration, you can tell why.
It hooks outside `319_battle_tactics` (version 4) and counts from the value after 319 has raised the enemy's HP at the start of the battle.
If it hooked inside, the raised amount would show up as "healing" in the first report.

```text
<name> took 29 damage from <status ailment> (HP 1498/1560)
```

It also shows when a buff or debuff (status ailment) is applied or wears off.
The parentheses after the name hold the effect, and it appears in the same form whether the referee or `319_battle_tactics` applied it.

```text
Goblin Scout gained Weakened Strength (reduces damage dealt)
Goblin Scout's Weakened Strength wore off
```

When several enemies share a name, each line uses the numbered name shown in the enemy panel (such as `Rat-Dog2`).

For the finishing blow, "defeated" is shown instead of the remaining HP.

```text
11 damage to Goblin Scout (defeated)
```

If you want a symbol at the start of each line, you can choose one in the settings (by default none is added).

```text
● 23 damage to Goblin Scout (HP 11/34)
```

Damage over time such as poison and healing are shown by the same mechanism (it measures how much HP moved,
so the reason it moved does not matter).
It changes nothing on the game's side.
It reads only HP and status ailments, and the only thing it writes is these few lines on the screen.

| Setting | Meaning |
| --- | --- |
| Prefix for each line | Default "none". Choose from `- * > ・ → ※ ● ◆ ■ ★` (the symbol and a half-width space are added at the start of each line). Platform-dependent characters are not among the candidates, so none of them garbles |
| Show damage dealt to enemies | Default ON |
| Show damage taken by you and your party | Default ON |
| Show healing too | Default ON. One line is also shown when HP increases |
| Append the remaining HP | Default ON. The ` (HP 11/34)` part |
| Show body damage as well | Default OFF. It is a number separate from HP and tends to get in the way normally |
| Show status effects gained and lost | Default ON. Shown in the form "name (effect)" |
| Hide changes smaller than this | Default 1. With 0, fractional changes below 1 are shown too (no line is shown for someone with no change) |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| No numbers appear in battle | Look at `out\battle_damage.log`. If there is not even a `battle start:` line, the entry point of battle is different in your version of the game. If the line is there but no numbers appear, the way HP is held is different, so please report it with this log attached |
| The remaining HP shows as "11" instead of "11/34" | In your version of the game, the name of max HP is different. The damage numbers themselves are correct |
| The numbers appear before the narration | The position where they are shown does not match your version of the game. Please report it with the log attached in the same way |

<!-- ja-source: 0=da39a3ee5e 1=1330985465 2=4a6cb88bfb -->
