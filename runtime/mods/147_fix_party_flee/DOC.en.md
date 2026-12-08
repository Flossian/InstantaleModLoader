# `147_fix_party_flee`: When the protagonist flees, the party flees the battle too

In the game without MODs, if you flee a battle with companions, only the protagonist leaves the battle.
The companions stay and keep fighting, and the protagonist's turn buttons (Attack, Skill, Guard, Speak, Escape) stay lined up on the screen.

With this MOD installed, on the move where the protagonist's `Escape` (`逃げる`) goes through, the companions leave the battle too.
The battle ends in an escape, the same as when the protagonist flees alone, and everyone returns to the original place together.
In the story text, the following line appears after the referee's text.

```text
〈仲間の名前〉も後に続いて戦いを離れた。
```

- On a move where the escape fails, nothing changes
- When the escape move also defeats all the enemies, the game ends the battle as a win. The companions return to the list in that case too
- There are no settings

## When something goes wrong

| Symptom | Where to look |
| --- | --- |
| You fled but the companions stay and fight | Is there a `the player fled; … followed` line in `out\party_flee.log`? If not, this MOD did not see the move on which the protagonist fled |
| After fleeing, the companions disappeared from the list | A `put back by hand` or `WARN` line in the same log |

<!-- ja-source: 0=da39a3ee5e 1=7d723effca 2=b95c8134c5 -->
