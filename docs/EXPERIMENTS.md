# Registro de experimentos

Una fila por cambio. Mismos días para todas las filas de una tabla; los días de prueba final
no se usan aquí. Cada tabla dice con qué se midió: `replay` (libros reales) o el proxy del estudio
de edge (mid de `prices-history` + 0,01, $100 por señal; optimista en libros finos).

## Calendario de datos

| Uso | Días (UTC) | Estado |
|---|---|---|
| Ajuste (estudio de edge) | 2026-11-13 14:30 → 2026-11-27 14:30 | usados para elegir reglas: no sirven para validar |
| Validación, 15m (velas de 5 min) | 2026-11-27 14:30 → 2026-12-14 14:30 | vistos una vez (`reports/holdout_15m.md`) |
| Validación principal (velas de 1 min) | 2026-12-14 14:30 → 2026-12-21 14:30 | vistos una vez (`reports/holdout.md`): ya no se ajusta con ellos |
| **Prueba final (no tocar)** | desde 2026-12-21 14:30, fecha de cierre por decidir | archivado sin mirarlo hasta el 2026-12-28 08:45: 649 bloques de 15 min en `data/archive/` (no se sube al repo: la copia la guarda Carlos). Polymarket borra el historial de 1 min a los 7 días: la siguiente tanda (`scripts/holdout.py archive`), antes del 2027-01-04 |

Replay (libros reales, dataset de Hugging Face, solo mercados de 5 min): días de ajuste por
decidir dentro de 2026-08-21 → 2026-11-27. Para BTC/ETH del 14 al 21 dic las etiquetas de Gamma
ya están en `replay_labels/`.

## Reglas congeladas sobre días nuevos (proxy del estudio, sin reajustar nada)

| Fecha | Regla | Días | Op. | P&L/$ | IC90 (por hora) | Edge esperado → real | Conclusión |
|---|---|---|---:|---:|---:|---|---|
| 2026-12-21 | D · corregido ×0,75, ask 0,30–0,85, edge ≥ 0,08 | 14–21 dic | 884 | −0,0 % | [−10, +8] | +26 % → −0 % | el +10 % del estudio no se repite |
| 2026-12-21 | P · defaults de `paper` (D + ventanas τ, sin BTC 15m) | 14–21 dic | 701 | +1,3 % | [−10, +12] | +26 % → +1 % | indistinguible de 0; sin el mejor día −6,5 % |
| 2026-12-21 | P en BTC 5m + ETH 5m | 14–21 dic | 118 | +19,3 % | [−2, +36] | +32 % → +19 % | única pista; el 90 % del P&L sale de un día |

## Replay (libros reales)

| Fecha | Cambio (uno solo) | Mercados | Gastado | P&L | ROI | Edge esperado → real | Conclusión |
|---|---|---:|---:|---:|---:|---|---|
| | base: `model.json` ×0,75, min_edge 0,08, ask 0,30–0,85, τ 60–240 s, latencia 1 s, con etiquetas | | | | | | |
