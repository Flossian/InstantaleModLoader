# `242_probe_world_reads`

Records the places where the game pulled the raw world data during play (`app.world_dict`, the skeleton in `world_data.json`), by calling function and line, call chain, the scene and thread where it was first seen, and the count afterwards. It also counts the files read and written to disk through the encryption layer (such as `world_data.json.temp`), per name and chain. It only watches attribute reads by swapping the type of `app` for a derived class of the same name, and changes neither the dictionary nor any value. It cannot catch paths that carry the reference around without reading the attribute. This is groundwork for separating the reads that are needed (world and town generation) from the reads the save can cover (VERIFICATION.md §3.106). Output goes to `out\world_reads.log` / `out\world_reads.json` (every 30 seconds when the counts change, and when the game closes)

<!-- ja-source: 0=da39a3ee5e 1=25f5e02371 -->
