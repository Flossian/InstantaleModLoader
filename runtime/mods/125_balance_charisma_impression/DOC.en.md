# `125_balance_charisma_impression`: First impression balance

The feelings an NPC holds toward the player are kept in two sentences: the first is affinity,
and the second is how attractive the player looks.
This second one is decided by the player's charm alone,
and neither who the other party is nor how close they have become enters into it.
As a result, a character who put points into charm
is seen from the very first meeting by everyone in the world at the top rung, `耐え難いほど魅力的に見えている` (looks irresistibly attractive).

This sentence is included in the prompt passed to the LLM at every conversation.
As a result, whoever you ask for anything, an unconditionally friendly reply comes back.
Negotiation and persuasion succeed on their own, and the difficulty drops.

The wording of each rung is the game's, and only which rung applies is decided anew from two factors.

- Each party's taste: even with the same charm, it looks different to different people.
  It is fixed per party, so the same person always sees you the same way (it does not waver from one conversation to the next).
  In scenes where the party is not determined, such as clearing a quest, training and socializing on vacation,
  the way of seeing decided earlier is kept
- How close they have become: while affinity is shallow, it does not reach the upper rungs.
  The top rung appears only for those at `多少の好意がある` (feels some affection) or higher

It does not put low-charm characters at a disadvantage.
Taste and closeness never drop a character to `ひどく醜く思っている` (finds you extremely ugly),
and it never lowers the rung of a character who is at the bottom rung without the MOD.
What it lowers because the two have not become close is only down to the rungs with no sentence attached (the band where charm is average).
Seeing you as lower than that happens only with parties whose taste does not match.
The affinity rungs themselves are not touched either.

The order and thresholds of the rungs are read from the game itself at every launch,
so it follows even when the game is updated and rungs are added or removed, and it works in languages other than Japanese.
The order it read is shown at the top of
`out\charisma_impression.log` (this is where to check whether it is working).

| Setting | Meaning |
| --- | --- |
| How far each NPC's taste can shift the rung | Default 1. With 0, everyone sees the same rung (only closeness has an effect). With 2 or more, the spread is larger |
| Affection rungs needed before charm counts in full | Default 4 (= `多少の好意がある`). The top rung also appears only after reaching this. With 0, charm counts in full from the first meeting |
| Keep the top rung ("irresistibly attractive") (`耐え難いほど魅力的に見えている`) | Default ON. Appears only for parties who have become close. If OFF, the ceiling becomes `強い魅力を感じている` (feels a strong attraction) |

| Symptom | What to do |
| --- | --- |
| Nothing changes | Look at the top of `out\charisma_impression.log`. If the order of rungs is not shown, the game's structure has changed (the reason is shown on the same line) |
| No difference between parties | If `相手が拾えない` (cannot pick up the party) appears in the same log, the party being talked to cannot be identified (only closeness is in effect). Below it, the contents of the caller at that time are copied. Please report that too (once we know where the party is, it can be picked up) |
| Everyone sees you coldly | Lower "How far each NPC's taste can shift the rung", or make "Affection rungs needed before charm counts in full" smaller |
| You want to go back to the original uniform behavior | Disable the MOD. Sentences already saved are rewritten the next time you converse with that party |

<!-- ja-source: 0=da39a3ee5e 1=cff200b26e -->
