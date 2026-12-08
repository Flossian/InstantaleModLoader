# `241_probe_world_bulk`

During bulk world generation (main_026, World -> Bulk generation), records the number of remaining jobs per job type and the time of each job, split into time spent drawing images (GPU), CPU, and waiting (mainly the LLM). It also counts whether jobs flow one at a time and the time spent reordering and saving between jobs. When a run finishes (including an interruption), it prints a table per job type and an estimate of the time needed to run all the remaining jobs. This is groundwork for ways to speed up bulk generation. Output goes to `out\world_bulk.log` / `out\world_bulk.jsonl`

<!-- ja-source: 0=da39a3ee5e 1=901f6a9313 -->
