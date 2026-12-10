# `140_fix_busy_dots_speed`: Run the waiting dots at their normal speed

> Disabled because `152_fix_small_bugs` has merged it.
> It is loaded only in debug mode (see "Debug mode" in `README.md`).
> 152 makes the same fix (see the DOC.md of 152).

The "…" that appears in the choice frame while waiting sometimes runs at more than twice the speed.
The game starts one dot animation each time it begins a wait process, so in waits where processing continues, such as the start of a conversation or a battle, several dot animations run at once.
This MOD keeps the dot animation to one and runs it at the normal speed (one frame per about 0.3 seconds).

It stops only the extra dot animations, and the length of the wait and the contents of the choices do not change.
The record is `out\busy_dots_speed.log` (one line when an extra dot animation is stopped; up to 300 lines).

## When something goes wrong

| Symptom | What to do |
|---|---|
| The dots still run fast | Look for a `stopped an extra run` line in `out\busy_dots_speed.log`. If there is none, the MOD is not applied (look at `modloader.log`) |
| The dots stay still during a wait | Turn this MOD OFF and try the same scene. If it moves with it OFF, report with `out\busy_dots_speed.log` and `modloader.log` attached |

<!-- ja-source: 0=da39a3ee5e 1=dc782ccd9d 2=83a6337b48 -->
