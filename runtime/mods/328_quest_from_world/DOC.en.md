# `328_quest_from_world`: Generate quests from the world overview

Each time you press `Find quests` (`クエストを探す`) on the board, the game hands the overview, structure, and surroundings description of the town you are in to the LLM to make a quest.
As long as you are in the same town, it reads the same description every time, so in a marsh town similar quests continue, with fog and beasts, and in a desert town with sandstorms and heat haze.

With this MOD installed, in a set share of quest generations (default 30%), the town's three fields are not handed over,
and instead the single sentence "this town's description is withheld, so make it from the world overview alone" is handed over.
The world overview, the town's name, and the difficulty are unchanged.
The form of the quest (title, client, synopsis, enemies, boss) and the difficulty are as in the game; what changes is only the source of the subject matter.

| Setting | Meaning |
| --- | --- |
| Chance of a world-only quest (%) | Default 30. With 0, nothing is done; with 100, every time |
| Text handed in place of the settlement descriptions | This sentence goes into all three fields: overview, structure, and surroundings |

## How it works

- Whether it hits is drawn once for each quest generation. When it hits, `world-only:` appears on one line in `out\quest_from_world.log`, and when it misses, `as-is:`
- It may also hit `Make a quest from this talk` (`この話から依頼を作る`) of `301_quest_from_conversation`, but the conversation transcript remains, so the origin does not disappear (the loader withholds the town's three fields and then adds the instruction, so the instruction remains at the end of the sentence after withholding)
- Even when it hits the quests made by `Take the dangerous road` (`危険な道を行く`) of `307_area_move_dungeon` and `Open it yourself` (`自ら切り拓く`) of `325_road_opening`, the instruction about the road remains (for the same reason as above)
- It does not touch the 3 initial quests when you first enter a town (`settlement_quest_generator`). Those are the introduction of the town itself, so the town's description is needed

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The quests stay similar however many times I draw | Check whether `world-only:` appears in `out\quest_from_world.log`. If not, it is the chance setting. If it appears and the quests are still similar, the LLM is ignoring the instruction (change the model, or strengthen "Text handed in place of the settlement descriptions") |
| The quest's setting has too little to do with the town | Lower the chance, or remove "the setting may be another place outside the town" from "Text handed in place of the settlement descriptions" |

<!-- ja-source: 0=da39a3ee5e 1=c30af4dd1e 2=8aba7c13bf 3=1c808a45f6 -->
