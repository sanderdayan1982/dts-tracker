# ACTA — Renovación de `valid_until_utc` del DTS · 22-dic-2026

**Hecho.** `data/dts_nowcast.json` quedó caducado la noche del 21 al 22-dic-2026 aunque el dato oficial ya era el último (asof 2026-12-18, TGA 901.730 M USD).

**Evidencia.** El commit `be1b624` (21-dic 21:43:43Z) publicó `generated_at=2026-12-21T21:43:31Z` y `valid_until_utc=2026-12-21T21:45:00Z`, porque la generación cayó antes de las 16:45 ET. A las 21:50Z esa validez ya había vencido. `plan()` daba el hito DTS por entered (`asof >= 2026-12-18`) y solo vigilaba el `valid_until_utc` del radar. El radar seguía vigente hasta `2026-12-22T23:43:31Z`, así que no hubo pasada. El relanzamiento manual `568e0a2` (22-dic 04:13Z) renovó la validez a `2026-12-22T21:45:00Z`. Entre ambos commits el nowcast solo cambió `expected_asof`, `valid_until_utc` y `generated_at`.

**Causa.** `scripts/refresh_schedule.py` no pedía pasada cuando caducaba la validez del DTS si el asof ya había entrado. `substantive_change` trata `valid_until_utc` como volátil, así que una renovación solo de fechas no contaba como publicación.

**Arreglo.** `plan()` pide una sola pasada por cada `dts.valid_until_utc` vencido. `register()` guarda esa marca en state para que `mark_pass(state, now, radar)` la cierre sin recibir el DTS. `should_publish` publica si cambian las fechas de validez del DTS aunque el resto del contenido no cambie. No se tocó `expected_latest_bd_and_validity`.

**Tests.** Caso real 21:43Z / plan 21:50Z; no repetición tras `mark_pass` de tres argumentos; publicación si solo cambian fechas; DTS que entra a +15 min; Thanksgiving 2026 y Christmas 2026. Suite: 91 unittest + 21 node, en verde.
