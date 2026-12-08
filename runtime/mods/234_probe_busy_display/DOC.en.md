# `234_probe_busy_display`

Records the waiting display (the "…" in the choice frame). It lines up the game's standard "…" and the loader's `ui.Screen.busy_on` "…" on the same yardstick and looks for the source of the difference in appearance. Every 0.2 seconds it reads the frame's text and flags and writes only the items that changed when they changed (the first line of each injection has all items), and records drawing, rebuilding and background swaps with their callers. The dot animation is combined into one line per run. An interval shown by a MOD is matched by time against that MOD's `busy on` / `busy off` in its log. The output is `out\busy_display.log` / `out\busy_display.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=4dd958342a -->
