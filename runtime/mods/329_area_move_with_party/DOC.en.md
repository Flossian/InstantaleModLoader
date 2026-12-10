# `329_area_move_with_party`: Hired companions no longer refuse to travel between areas

Without MODs, if you take a hired NPC along and choose `Travel Elsewhere` (`他の土地へ行く`), the NPC refuses to go with you.
Only a one-line refusal (written by the AI) appears, and neither the travel, the days, nor the fare moves.
Only someone who became family through `Let's be family` (`家族になろう`) can travel with you.
With this MOD, you can travel with anyone in your party.
The refusal line does not appear.
It does not change how people become family or the hiring price.

There are no settings.
The game's branch looks only at the relationship array (`同行中` (traveling with you) or `家族` (family)).
So if you wanted to loosen the condition (for example, travel with anyone whose friendship is at or above some value), the MOD would have to keep its own condition.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Still refused | Look for a `WARN rejected:` line in `out\area_move_party.log`. If it appears, the game's branch is checking something in the array other than `家族` (VERIFICATION.md §3.56, #1). If it does not appear, the MOD is not taking effect (check `applied` in `out\modloader.log`) |
| The relationship changed after traveling | Look for a `WARN restore` line in the same log. It appears only when the game rewrote the relationship array during the travel |

<!-- ja-source: 0=da39a3ee5e 1=f72817fd98 2=2ac53ca569 -->
