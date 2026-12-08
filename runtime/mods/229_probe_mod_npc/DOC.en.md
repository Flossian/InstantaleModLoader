# `229_probe_mod_npc`

Runs the loader's `modnpc` (NPCs held only by a MOD, and overlays on regular NPCs) through the real game. If you turn the `Keep a visitor present` setting (`来訪者を居させる`) ON, it builds one visitor with a string id, takes them around to the facility the player is in, and puts an overlay on the owner of the same facility (default OFF, and while OFF neither the visitor nor the overlay appears). It records, per `at` in `out\mod_npc.jsonl`, the placement into the facility, the common save hook, leaks into written saves (`leaked`), conversation, how it is put into the prompt, detail generation and portraits. What it wants to measure is that the visitor does not remain in the save and returns with its memory when reloaded. It does not touch battles and party joining (entering battle with skills and portrait empty crashes the game. VERIFICATION_LOG.md §2.40 / §2.42). The results are in VERIFICATION.md §3.59 and GAME.md §2.23

<!-- ja-source: 0=da39a3ee5e 1=1c7cb527a4 -->
