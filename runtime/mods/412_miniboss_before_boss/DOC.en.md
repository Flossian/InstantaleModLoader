# `412_miniboss_before_boss`: Remaining minibosses are fought before the quest's final boss

In the unmodified game, a quest that has a miniboss can reach the final boss and end without the miniboss ever being fought.
The AI decides what happens next on every turn of a quest. The game tells it to "bring out remaining minibosses before the final boss", but nothing enforces that.
It tends to happen when you write an action that heads straight for the depths.

This MOD takes a turn where the AI heads for the final boss while a miniboss remains, and makes it a battle with one miniboss instead.

- On a turn that was changed, the text becomes the single line "Before you can go any further, another figure blocks the way!", and no party member speaks.
  The text and lines the AI wrote describe the final boss appearing, which would not match the enemy that shows up
- After you beat the miniboss, the final boss appears the next time the AI heads for it
- If several minibosses remain, they come out one per turn
- The game itself keeps track of which minibosses remain.
  If you close the game in the middle of a quest, the MOD works the same way when you continue
- Remaining battles with ordinary enemies and remaining field events are not added.
  Only minibosses are brought out
- After you flee from a miniboss, the same miniboss is not brought out a second time

There are no settings.

## Troubleshooting

- Whether it worked: `out\miniboss_before_boss.log` gets a line `encounter_final_boss -> battle with '<miniboss name>'`
- The final boss appeared without the miniboss being fought: a `passed:` line in the same log gives the reason.
  `no miniboss remains` means no miniboss was left, `already brought out once` means a miniboss that was already brought out still remains; anything else means the AI's answer could not be rewritten
- No line in the log: there has been no turn yet where the AI headed for the final boss

<!-- ja-source: 0=da39a3ee5e 1=2b895da8b4 2=aec56441a9 -->
