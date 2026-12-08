# `218_probe_vacation`

Records the unmeasured parts of inn stays: the timing of collecting the inn fee (whether money moves before and after `VacationStartManager.execute`), the actual value of a room's `quality`, and how `period_months` (the number of months in `宿泊する(3ヵ月)`) is decided. Also records re-collection on consecutive stays and the path that advances the days. For verifying the premises of the fee replacement in `315_`

<!-- ja-source: 0=da39a3ee5e 1=c7fa1ad7d2 -->
