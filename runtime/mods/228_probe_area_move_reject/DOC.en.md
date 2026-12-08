# `228_probe_area_move_reject`

Records what about a party member the area-move refusal (`area_move_rejector`) reads to decide. Only while `AreaMoveManager.execute` is running, it swaps the party member's `Character`, `relationship` and the roster for copies that record reads, and leaves them in `out\area_move_reject.log` in the order they were read (it puts them back when the run ends, and does not write to saves). Material for verifying `329_`, and settled (GAME.md §2.18 / VERIFICATION.md §3.56)

<!-- ja-source: 0=da39a3ee5e 1=0155a9e03a -->
