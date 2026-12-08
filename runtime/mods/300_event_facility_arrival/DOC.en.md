# `300_event_facility_arrival`: NPCs start conversations at facilities

When you enter an inn or a shop, an NPC there may start a conversation with you.
It is a regular game conversation, so the portrait and the history are attached as usual.

| Setting | Meaning |
| --- | --- |
| Event style | A conversation starts (default) / one line is added to the scene description |
| Force one chance everywhere | If empty, the per-facility default is used. Set to `1.0` to always trigger (for checking that it works; the thinning by "Visits before the same facility may fire again" is applied first) |
| Visits before the same facility may fire again | After one trigger, how many more entries into that facility it stays quiet (default 2 = at most once in 3 visits). `0` rolls every time |
| Phrase it as the NPC approaching you | Default ON. When OFF, the first line is the same as when you start the conversation yourself |
| Ignored times before an NPC stops approaching | How many times you ended a conversation they started without saying a word (default 2). An NPC who reaches this number never speaks to you again in that world. `0` never stops them |
| Per-facility chance | Inn 0.50 / Guild 0.30 / General store 0.25 / Specialty shop 0.25 / Blacksmith 0.15 / Clinic 0.20 / Administrative office 0.25 / Underworld office 0.20. Setting `0` stops it from triggering at that type of facility |

> The chance is per entry into the facility.
> If you stop by the same inn many times, it rolls each time.
> It does not trigger on screens that are not the first screen of a facility, such as when a guard finds you on arrival.
> If you feel the same person talks to you too often, increase "Visits before the same facility may fire again".
> What is counted is visits to that facility, so stopping at another place in between does not advance the count.
> A visit is not counted when the event is called off before the NPC speaks, for example because you left the facility or opened the trade screen, so it rolls again the next time you enter.

> To silence an NPC, end the conversation with `Finish Conversation` (`会話を終了する`) without replying.
> A conversation closed by a MOD choice, such as a quest talk, counts as replied.
> By default, an NPC stops approaching you after 2 such times.
> Conversations you start yourself are unchanged; only events where the NPC starts the conversation are stopped.
> The counts are kept per world in `state/arrival_event/`, so they persist after you close the game.
> If you start a new protagonist in the same world, the previous protagonist's data moves to `state\_retired\` and the new protagonist starts from zero.
> To start over, delete that file.

> If another MOD that starts a conversation right after you arrive at a facility is installed, this MOD yields to it on the same arrival
> (the loader's integration API `arrivals`; `TECH.md` §3.3.7).
> A yielded visit is not counted in "Visits before the same facility may fire again", so it rolls again the next time you enter.
> It yields only when the style is "A conversation starts".
> The "one line is added to the scene description" style does not yield, because the line appears first together with the travel description.
> So on the same arrival, this line and a conversation started by another MOD (one where someone speaks to you as you arrive at a facility) may overlap.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| An NPC's portrait does not disappear and follows you when you move | Talk to that NPC again and end the conversation normally with `Finish Conversation` |
| After one battle, NPCs no longer talk to you | Install `107_fix_battle_flag_stuck` and inject again |

<!-- ja-source: 0=da39a3ee5e 1=f72b9ae577 2=737da52dcd -->
