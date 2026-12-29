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
| **Prueba final (no tocar)** | desde 2026-12-21 14:30, fecha de cierre por decidir | archivado sin mirarlo. Polymarket borra el historial de 1 min a los 7 días, así que `.github/workflows/archive.yml` lo guarda solo, los lunes y los jueves. Los primeros días, hasta el 2026-12-28 08:45 (649 bloques de 15 min), los guarda Carlos |

Los precios archivados van a un borrador de release, «Polymarket, 1-minute prices», que solo ve
quien puede escribir en el repositorio. El día que toque usarlos, se descomprimen todos los
`polymarket-*.tar.gz` en `data/`: cada bloque de 15 minutos es un archivo, y las tandas encajan.
GitHub apaga los flujos programados tras 60 días sin cambios en el repositorio, y avisa por correo.

Replay (libros reales, dataset de Hugging Face, solo mercados de 5 min): días de ajuste por
decidir dentro de 2026-08-21 → 2026-11-27. Para BTC/ETH del 14 al 21 dic las etiquetas de Gamma
ya están en `replay_labels/`.

## Reglas congeladas sobre días nuevos (proxy del estudio, sin reajustar nada)

| Fecha | Regla | Días | Op. | P&L/$ | IC90 (por hora) | Edge esperado → real | Conclusión |
|---|---|---|---:|---:|---:|---|---|
| 2026-12-21 | D · corregido ×0,75, ask 0,30–0,85, edge ≥ 0,08 | 14–21 dic | 884 | −0,0 % | [−10, +8] | +26 % → −0 % | el +10 % del estudio no se repite |
| 2026-12-21 | P · defaults de `paper` (D + ventanas τ, sin BTC 15m) | 14–21 dic | 701 | +1,3 % | [−10, +12] | +26 % → +1 % | indistinguible de 0; sin el mejor día −6,5 % |
| 2026-12-21 | P en BTC 5m + ETH 5m | 14–21 dic | 118 | +19,3 % | [−2, +36] | +32 % → +19 % | única pista; el 90 % del P&L sale de un día |

## Precio en vivo (no toca las reglas de entrada)

| Fecha | Cambio | Medido con | Resultado |
|---|---|---|---|
| 2026-12-29 | El precio en vivo de Chainlink cerró el 30/11 y `paper` ya no operaba. S = centro del libro de Binance − lo que se separa del precio oficial (últimos límites de 5 min, 3 s de retraso, peso 0,5) | días de ajuste: elegido con 13–20 nov, comprobado con 20–27 nov ([`reports/gap_study.md`](../reports/gap_study.md)) | error típico de 0,46–0,53 pb, el 2 % de lo que se mueve en 5 min; mismo resultado que Polymarket en el 99,1–99,3 % |
| 2026-12-29 | K y el resultado se piden a Gamma en una dirección distinta cada vez: guarda cada respuesta 5 min | en vivo, el 29 dic | K oficial a los ~23 s de empezar; resultado a los ~33 s de acabar (con la misma dirección, hasta 5 min después) |
| 2026-12-29 | Ninguno: cuatro horas seguidas encendido con siete mercados y dinero ficticio, para ver que compra, confirma K y liquida sin errores | en vivo, 04:59–08:59 UTC del 29 dic | 119 mercados liquidados con el resultado oficial; 20 cortes de conexión y sigue solo; la posición que quedó a medias al parar se liquidó al abrirlo otra vez. Son días de prueba final: su P&L no se apunta ni se usa para nada |

## Replay (libros reales)

| Fecha | Cambio (uno solo) | Mercados | Gastado | P&L | ROI | Edge esperado → real | Conclusión |
|---|---|---:|---:|---:|---:|---|---|
| | base: `model.json` ×0,75, min_edge 0,08, ask 0,30–0,85, τ 60–240 s, latencia 1 s, con etiquetas | | | | | | |
