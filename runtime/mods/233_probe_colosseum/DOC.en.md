# `233_probe_colosseum`

Records colosseum matches. Groundwork for a MOD (`334_colosseum_custom`) that decides, by settings, the growth of opponent strength and the rewards. Treating one match as one interval, it leaves the money and date before and after, the reward text, how the opponent's rank and difficulty are passed, the facility's `config` and the path of how it ended. The rank formula is settled (`rank(n) = round(D * (9 + 4n) / 18)`. GAME.md §2.11). No randomness goes into the reward, but it is not decided by rank alone. What remains is the reward formula. The output is `out\colosseum.log` / `out\colosseum.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=3a3a87925a -->
