# `231_probe_training`

Records the calendar of training at facilities. Targets are the years offered and the price, when the price is collected, how many days advance in one year and at which step, the values passed from step to step, and the branches taken inside steps. Groundwork for putting the training calendar on the loader's `durations`. The main questions are settled (GAME.md §2.17, "Training flow"). What remains is whether the starting number of years changes with the facility or grade, and whether you can continue if you leave before graduating and come back. The output is `out\training.log` / `out\training.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=7a968f8a13 -->
