# `224_probe_npc_carryover`

Measures from which point of loading NPCs can be put into the world. It looks at 4 points: before and after `load_game_new` / `start_game`, the first choices after loading, and injection time. It counts whether what is needed to make an NPC is in place (the world key, the `npcs` dict of the raw data, the numbering registry `index['npc']`, `generate_character`, `move_npc_to_facility`, and a guild or inn that is not a dungeon), and leaves `READY` / `NOT READY` for each point. It also records mismatches between the registry and the ids that actually exist on the same line

<!-- ja-source: 0=da39a3ee5e 1=79e866cb27 -->
