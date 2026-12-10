# `137_fix_npc_skill_uses`: Companions and enemies stop using spent skills and active buffs and debuffs, and resting at an inn restores their uses

Skills have a limited number of uses, and the game reduces the remainder each time one is used.
The player can no longer select a skill when its remainder reaches 0, but there is no such stop for companions and enemies.
The moves of companions and enemies are chosen by the AI referee from the skill list. The list includes skills with a negative remainder as they are, and the referee keeps choosing them.
In practice there were battles where a companion repeated a self-buff with no visible effect every turn and never attacked, and battles where a boss kept using an all-target debuff beyond its uses (the remainders had dropped to −23 and −2).
The same happens while uses remain: a companion stacked a buff every turn until it was used up, and was no help in the fight meanwhile.

With this MOD installed:

- Skills with a remainder of 0 or less are not shown to the referee. Companions and enemies fight with the normal attack or other skills once a skill is used up.
  The normal attack and skills with no limit on uses (such as fleeing) always remain
- Skills that only buff or debuff (raising your own agility, lowering an enemy's wits, and so on) are not shown to the referee for the number of turns the effect lasts after one use (the skill's duration; 3 turns if none is written).
  The character moves on to attacking without stacking, and can use it again once the effect has worn off. The count is in that character's own turns, and is recounted when the battle changes
- A companion's uses are restored to the maximum when you take a rest at an inn. They are not restored at the end of a quest or by training.
  The game does not restore a companion's uses, so this MOD does
- The player's uses are as the game has them (the game restores them somewhere between the end of a quest and a rest at an inn. Which of the two has not been measured)
- Enemies are made anew for each battle, so there is no need to restore them

A companion's skills whose remainder had gone negative in a battle before installing are not used until the next rest at an inn.

In the game without MODs, a skill's buff or debuff is only text and no numbers move.
If you install `319_battle_tactics` together, buffs and debuffs are applied as status conditions and affect the damage dealt and taken during their duration.

Skills are hidden from the referee only while the referee is being called, and the skills themselves are not deleted.
Even if a save runs in the meantime, the save contains every skill. If you remove the MOD, it goes back to the original.

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| A companion uses a skill beyond its uses | Does a `hid from the referee: spent=[…]` line appear in `out\npc_skill_uses.log`? If not, that move goes through a different referee path = report it with the log |
| A companion keeps using a buff | Do `used … (buff/debuff); resting it for N turn(s)` and `resting=[…]` on the next move appear in the same log? A skill that also has an attack effect is not hidden |
| A companion's skills are not restored after resting | Does a `rest:` line appear in the same log? It is restored with `Rest` (`休養をとる`) at an inn. It is not restored by training or socializing |

<!-- ja-source: 0=da39a3ee5e 1=be4b007fed 2=eb8a94fd29 -->
