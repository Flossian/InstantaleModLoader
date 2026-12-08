# `232_probe_facility_choices`

Measures why `Leave` (`出る`) comes first only at inns. Each time you enter a facility, it leaves the type and order of `choices`, the order of the finished `app.buttons` and the hash setting in `out\facility_choices.log`. Settled (two launches). `choices` is a dict, and the cause was that the inn's `Stay` (`宿泊する`) is added after it from outside `choices`; the hash was unrelated (GAME.md §2.2. The fix is `135_fix_inn_button_order`)

<!-- ja-source: 0=da39a3ee5e 1=b33b4c8603 -->
