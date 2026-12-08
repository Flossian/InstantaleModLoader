# `240_probe_stamina`

Every time the stamina (`physical_integrity` / `max_physical_integrity`) or the fatigue flag (`exhausted`) of the protagonist or a party member changes, it records the caller chain and whether a quest or battle is in progress. Before and after a quest is taken, cleared, or abandoned, it lays out the quest difficulty and type, level, stamina, HP, per-part injuries, and the HP lost and recovered during the quest. This is groundwork for a MOD that varies the stamina lost on clearing by difficulty and hits taken. Output goes to `out\stamina.log` / `out\stamina.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=dca05b9d19 -->
