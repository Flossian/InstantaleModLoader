# `219_probe_crash_log`

Monitors for regressions that break the game's own crash record. Previously, injection overwrote the game's `__main__.datetime`, and `make_crash_log` crashed with `AttributeError: module 'datetime' has no attribute 'now'`, so neither `crash_log.txt` nor sending ran (the cause was on our side, and it has been fixed). For each call that builds a record, it records the calling thread, the `title`, the length of the exception chain, `__main__.datetime` at that time, the caller's path, and whether a MOD is at the origin of the call (a wrapper that only calls `orig` is not counted), and also whether the later writing and sending ran. When it crashes, it also records the result of swapping `datetime` and having the original function build it again. The result of the retry is discarded and the original exception is raised again, so the game's behavior does not change

<!-- ja-source: 0=da39a3ee5e 1=21ac82a7e4 -->
