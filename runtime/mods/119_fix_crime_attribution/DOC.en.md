# `119_fix_crime_attribution`: Fix other people's crimes being attributed to the protagonist

Prevents the game from treating a crime committed by an NPC or a third party as the protagonist's crime.
The record is `out\crime_attribution_fix.log`.
It is built to prefer leaving a misjudgment in the log over mistaking a decision and erasing a real crime,
so it does nothing in scenes where it cannot be sure (so it can look as if it is not working).

It works both with a local LLM (llama.cpp) and when you connect to an external service with an API key.
The place it hooks is shared with `111_llm_prompt_replace`.
It rewrites the arrest description whether it has the wording from before or after the game's update.
When you play with the English display, it rewrites the game's English description.
In a turn where the marker for telling cases apart is not found in the LLM's reply, it does nothing and `marker_missing` is left in the log.
When it meets an arrest description whose marker does not match, it records `anchor_drift` once per sending path.

<!-- ja-source: 0=da39a3ee5e 1=eb9cf45d1b -->
