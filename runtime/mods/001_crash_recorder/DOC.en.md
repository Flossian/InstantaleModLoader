# `001_crash_recorder`: Keep the full text of crashes

Records the traceback and frame variables of a crash in full, with nothing omitted, in `out\live_crashes.log`.
Look at this file when you report a bug.

## Split by the time in the heading when reading

Only the `THREAD CRASH:` heading line carries a time.
Neither the traceback nor the frame variables have one.
If you filter by the time on each line as you would in other logs, every line without a time gets caught
(compared as strings, lines that start with a letter sort after `[2026-...`),
and you misread an old crash as a current one.
To count when something happened, split at the headings.

```bash
awk '/^THREAD CRASH/{h=$0} /<search string>/{print h}' out/live_crashes.log | sort -u
```

The game's own crash record (`<game dir>\crash_log.txt`) is still written as before.

## Sending to the author's server is stopped

The game has a process that sends crash records to an external server, but it is stopped while the loader is injected.
A record made while playing with MODs contains loader and MOD frames,
so it would not be a record of what happened in the game without MODs.
One line in `out\modloader.log` records that it was stopped.

```text
[...] crash recorder: not sending the crash log to the server (1635 chars);
      mods are loaded, so it would not be a report about the plain game
```

To report a bug that happened without MODs to the author,
click `Remove MODs` (`MOD を外す`), or launch without MODs, and then reproduce it. The game's own sending then works.

<!-- ja-source: 0=da39a3ee5e 1=b4355fd404 2=06154de08b 3=d7fd1a33ac -->
