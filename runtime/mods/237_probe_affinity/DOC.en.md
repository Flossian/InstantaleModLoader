# `237_probe_affinity`

Records when and by how much an NPC's affinity toward the player (`relationship.player.affinity`) changes. It compares affinity before and after a quest is cleared, a quest is abandoned, days advance, and a conversation ends (for quests and conversation ends it checks once more 15 seconds later), and keeps who changed and who was in the party (`kind: change` / `still` / `late`). It also records the arguments, return value, and callers of `document_emotion_scores_new`, which rebuilds the emotion text (`kind: emotion`). This is groundwork for deciding whether to build a MOD where affinity moves through conversation. Output goes to `out\affinity.log` / `out\affinity.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=68592b1ffb -->
