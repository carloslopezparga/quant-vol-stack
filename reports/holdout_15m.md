# Validación fuera de muestra de las reglas del estudio de edge — solo mercados de 15 min, velas de 5 min

Generado por `scripts/holdout.py`. Mercados que empiezan entre **2026-11-27 14:30** y **2026-12-14 14:30 UTC** (17 días, 6,528 mercados resueltos, 13,054 observaciones mercado×minuto). El estudio eligió sus reglas con 2026-11-13 14:30 → 2026-11-27 14:30 UTC; aquí se aplican **congeladas**: λ = 0.75, w = 0.3, mismos umbrales, nada reajustado. Los días entre medias (27 nov → 14 dic) también son nuevos, pero Polymarket ya solo guarda velas de 5 min de ellos (el historial de 1 min dura ~7 días): no sirven para mercados de 5 min. Desde 2026-12-21 14:30 UTC queda **reservado como prueba final**, que hay que ir archivando antes de que caduque.

> **Comprobación secundaria**: los 17 días entre el estudio y la validación principal, de los que Polymarket solo guarda velas de 5 min. Da 2 muestras por mercado de 15 min (τ ≈ 10 y 5 min) y ninguna útil en los de 5 min. Sirve para decidir sobre los 15m; la validación principal es `reports/holdout.md`.

<!--CONCLUSIONES-->
## Conclusiones

**Evidencia mixta en 15m: no permite decidir.** Aquí, con 2 muestras por mercado (τ ≈ 10 y 5 min) durante 17
días, D sale **+24,8 %** (171 operaciones, IC90 por hora [+3, +41]) y los 15m de `paper` (P), +30,2 % (66). En la
validación principal, con datos de 1 min, D en 15m daba −12,6 % (307 operaciones). Juntas: +0,8 %.

- **Lo positivo depende de un día.** Sin su mejor día, D cae de +24,8 % a +5,1 % y P de +30,2 % a +12,5 %.
- **Lo mueve una cola.** Las 39 operaciones con edge esperado ≥ 0,20 ganan +82 %; con edge de 0,08–0,12 (105
  operaciones), +3,7 %. Es el patrón del 15 dic en la validación principal.
- **Comparaciones múltiples.** Se han mirado 8 reglas en dos ventanas, así que un IC que no toca el 0 en una de
  ellas es lo esperable por azar.
- **La calibración sí cuadra con la principal.** El mercado sigue ganando en log loss (0,4785 frente a 0,4817 el
  corregido), con λ óptimo 0,74 y w 0,10.

**Para los defaults de `paper`:** ninguno de los dos periodos justifica mantener ni quitar los 15m con
confianza. Lo prudente es dejarlos fuera hasta que una prueba con libros reales diga otra cosa: ETH/SOL/XRP 15m tienen
libros finos (volumen mediano de $1k a $4,4k), donde mid + 0,01 es más optimista, y el dataset de libros reales
solo cubre mercados de 5 min, así que no hay forma rápida de comprobarlos.
<!--/CONCLUSIONES-->

## Método

Igual que `scripts/edge_study.py` (mismas funciones), con una diferencia obligada: el endpoint de historial del CLOB que usó el estudio está retirado (HTTP 410) y aquí el mid sale de `data-api.polymarket.com/v2/prices-history`, velas de 5 min selladas al inicio de la vela. Su instante de información se mide (sección 5: máxima correlación con S en la marca +0 s) y se aplica la convención del estudio: la muestra se ve 10 s después de su información (marca +10 s), S = Binance en ese instante de información y τ contado desde que se ve. K = media de Binance 1 s en [inicio−64 s, inicio−4 s), ask = mid + 0.01, comisión del propio mercado, $100 por señal y minuto, a vencimiento. *IC90 mercado* = bootstrap por mercado (como el estudio); *IC90 hora* = bootstrap por hora de inicio, que agrupa los mercados de los 4 activos que se mueven juntos y es el intervalo honesto. *P(ROI≤0) hora* = fracción de remuestreos por hora con ROI ≤ 0. *real/esperado* = P&L/$ realizado entre el que esperaba el modelo.

**Cobertura**

| grupo | mercados | resueltos | con precio | obs | % Up | fee rate | volumen mediano $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,632 | 1,632 | 1,632 | 3,264 | 49.1% | 0.050 | 23,859 |
| eth 15m | 1,632 | 1,632 | 1,632 | 3,264 | 48.3% | 0.010 | 4,426 |
| sol 15m | 1,632 | 1,632 | 1,632 | 3,263 | 47.9% | 0.010 | 1,403 |
| xrp 15m | 1,632 | 1,632 | 1,632 | 3,263 | 47.5% | 0.010 | 972 |

**¿El signo de Binance reproduce el resultado oficial?**

| activo | n | proxy=oficial (spot/open) | proxy=oficial (TWAP) |
|---|---:|---:|---:|
| btc | 1,632 | 93.8% | 99.4% |
| eth | 1,632 | 94.1% | 99.8% |
| sol | 1,632 | 93.9% | 99.4% |
| xrp | 1,632 | 94.7% | 99.4% |

## 1. Reglas congeladas (todos los grupos de cada regla juntos)

| regla | estudio 2ª mitad | estudio cross-fit | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · actual S−10s, ask todo, edge≥0.03 | −8.2 % [−12, −4] | −5.1 % [−8, −2] | 7,486 | 5,069 | -43,184 | -5.8% | [-10, -1] | [-11, +1] | 0.930 | 27.6% | +52.4% | -0.11 |
| B · actual S−10s, ask 0.30–0.85, edge≥0.05 | +2.5 % [−1, +6] | +2.8 % [+1, +5] | 1,858 | 1,558 | +9,197 | +4.9% | [+0, +10] | [-1, +11] | 0.100 | 47.5% | +22.4% | 0.22 |
| C · corregido, ask 0.30–0.85, edge≥0.05 | +5.3 % [+3, +8] | +8.5 % [+7, +10] | 564 | 506 | +1,200 | +2.1% | [-4, +8] | [-8, +12] | 0.380 | 63.1% | +16.2% | 0.13 |
| D · corregido, ask 0.30–0.85, edge≥0.08 | +10.2 % [+6, +14] | +13.7 % [+11, +16] | 171 | 146 | +4,234 | +24.8% | [+14, +36] | [+3, +41] | 0.029 | 72.5% | +29.5% | 0.84 |
| E · C con τ ≤ 6 min | +7.1 % [+4, +10] | +9.2 % [+7, +11] | 258 | 258 | -320 | -1.2% | [-10, +8] | [-14, +10] | 0.593 | 57.8% | +19.1% | -0.06 |
| F · blend w=0.3, ask 0.30–0.85, edge≥0.03 | +22 % [+9, +35] (pocas) | – | 43 | 29 | +3,556 | +82.7% | [+68, +95] | [+59, +100] | 0.009 | 93.0% | +21.9% | 3.78 |
| P · defaults de `paper`: D + τ 5m 60–240 s / 15m 60–360 s, sin BTC 15m | no evaluada | no evaluada | 66 | 66 | +1,992 | +30.2% | [+11, +48] | [+2, +52] | 0.044 | 69.7% | +34.0% | 0.89 |
| P-líq · P solo en BTC 5m y ETH 5m (liquidez) | no evaluada | no evaluada | 0 | 0 | +0 | – | – | – | – | – | – | – |

**Por grupo**

| regla | grupo | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | btc 15m | 1,572 | 1,103 | -7,148 | -4.5% | [-13, +5] | [-13, +5] | 0.787 | 30.6% | +45.1% | -0.10 |
| A | eth 15m | 1,982 | 1,326 | -30,162 | -15.2% | [-23, -7] | [-23, -8] | 1.000 | 25.2% | +54.7% | -0.28 |
| A | sol 15m | 2,003 | 1,343 | -5,371 | -2.7% | [-12, +7] | [-11, +7] | 0.677 | 26.8% | +56.3% | -0.05 |
| A | xrp 15m | 1,929 | 1,297 | -504 | -0.3% | [-9, +10] | [-10, +10] | 0.524 | 28.6% | +52.0% | -0.01 |
| B | btc 15m | 407 | 343 | +2,012 | +4.9% | [-5, +15] | [-5, +14] | 0.197 | 52.1% | +20.1% | 0.25 |
| B | eth 15m | 467 | 392 | +197 | +0.4% | [-10, +11] | [-10, +10] | 0.478 | 44.3% | +22.9% | 0.02 |
| B | sol 15m | 495 | 422 | +2,627 | +5.3% | [-5, +15] | [-5, +15] | 0.183 | 45.5% | +23.4% | 0.23 |
| B | xrp 15m | 489 | 401 | +4,361 | +8.9% | [-1, +19] | [-1, +19] | 0.064 | 48.9% | +23.0% | 0.39 |
| C | btc 15m | 184 | 162 | +667 | +3.6% | [-6, +12] | [-6, +13] | 0.270 | 72.3% | +14.2% | 0.26 |
| C | eth 15m | 104 | 95 | +2,019 | +19.4% | [+5, +33] | [+4, +34] | 0.018 | 71.2% | +18.6% | 1.04 |
| C | sol 15m | 117 | 107 | -711 | -6.1% | [-21, +9] | [-23, +10] | 0.719 | 53.0% | +18.1% | -0.34 |
| C | xrp 15m | 159 | 142 | -775 | -4.9% | [-17, +8] | [-18, +9] | 0.707 | 54.7% | +15.5% | -0.31 |
| D | btc 15m | 65 | 56 | +668 | +10.3% | [-6, +26] | [-8, +28] | 0.191 | 72.3% | +24.5% | 0.42 |
| D | eth 15m | 37 | 32 | +1,524 | +41.2% | [+18, +61] | [+18, +59] | 0.003 | 81.1% | +33.2% | 1.24 |
| D | sol 15m | 33 | 28 | +1,347 | +40.8% | [+14, +65] | [+10, +63] | 0.019 | 72.7% | +34.0% | 1.20 |
| D | xrp 15m | 36 | 30 | +696 | +19.3% | [-11, +46] | [-26, +51] | 0.238 | 63.9% | +30.8% | 0.63 |
| E | btc 15m | 69 | 69 | -351 | -5.1% | [-19, +9] | [-20, +8] | 0.737 | 65.2% | +16.9% | -0.30 |
| E | eth 15m | 45 | 45 | +1,322 | +29.4% | [+7, +51] | [+7, +52] | 0.021 | 71.1% | +24.8% | 1.18 |
| E | sol 15m | 64 | 64 | -645 | -10.1% | [-29, +11] | [-32, +12] | 0.771 | 48.4% | +19.2% | -0.52 |
| E | xrp 15m | 80 | 80 | -646 | -8.1% | [-25, +10] | [-25, +10] | 0.773 | 51.2% | +17.8% | -0.45 |
| F | btc 15m | 11 | 7 | +623 | +56.6% | [+6, +91] | [+9, +79] | 0.034 | 81.8% | +22.8% | 2.48 |
| F | eth 15m | 13 | 9 | +1,042 | +80.2% | [+49, +100] | [+58, +103] | 0.000 | 92.3% | +22.0% | 3.65 |
| F | sol 15m | 11 | 7 | +1,041 | +94.6% | [+93, +96] | [+95, +95] | 0.000 | 100.0% | +18.5% | 5.12 |
| F | xrp 15m | 8 | 6 | +850 | +106.3% | [+94, +129] | [+94, +132] | 0.000 | 100.0% | +25.2% | 4.22 |
| P | eth 15m | 23 | 23 | +752 | +32.7% | [+2, +60] | [+2, +58] | 0.041 | 73.9% | +36.8% | 0.89 |
| P | sol 15m | 21 | 21 | +1,023 | +48.7% | [+16, +79] | [+10, +78] | 0.021 | 76.2% | +33.1% | 1.47 |
| P | xrp 15m | 22 | 22 | +217 | +9.9% | [-23, +43] | [-34, +46] | 0.355 | 59.1% | +31.8% | 0.31 |

## 2. Dónde gana o pierde la regla D

| corte | ventana | tramo | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ask | 15m | 0.30-0.45 | 14 | 14 | +365 | +26.1% | [-29, +81] | [-42, +90] | 0.257 | 50.0% | +33.2% | 0.78 |
| ask | 15m | 0.45-0.60 | 80 | 60 | +3,769 | +47.1% | [+29, +62] | [+1, +64] | 0.045 | 77.5% | +43.1% | 1.09 |
| ask | 15m | 0.60-0.75 | 54 | 52 | -5 | -0.1% | [-16, +15] | [-19, +17] | 0.507 | 66.7% | +15.7% | -0.01 |
| ask | 15m | 0.75-0.85 | 23 | 23 | +106 | +4.6% | [-12, +21] | [-13, +20] | 0.322 | 82.6% | +12.7% | 0.36 |
| τ (min) | 15m | 3-6 | 93 | 93 | +1,774 | +19.1% | [+4, +35] | [-5, +38] | 0.101 | 66.7% | +32.6% | 0.59 |
| τ (min) | 15m | 6-10 | 78 | 78 | +2,460 | +31.5% | [+19, +45] | [+6, +49] | 0.022 | 79.5% | +25.9% | 1.22 |
| edge esperado | 15m | 0.08-0.12 | 105 | 102 | +393 | +3.7% | [-9, +16] | [-11, +18] | 0.335 | 64.8% | +15.5% | 0.24 |
| edge esperado | 15m | 0.12-0.20 | 27 | 25 | +638 | +23.6% | [+1, +47] | [-8, +47] | 0.102 | 74.1% | +24.7% | 0.96 |
| edge esperado | 15m | ≥0.20 | 39 | 27 | +3,203 | +82.1% | [+65, +95] | [+60, +101] | 0.006 | 92.3% | +70.6% | 1.16 |

## 3. Riesgo con $100 por señal

| regla | días | op/día | $ apostado/día | P&L/$ | P&L/$ sin el mejor día | P&L/día medio $ | peor día $ | mejor día $ | % días > 0 | racha días < 0 | máx. drawdown $ | drawdown / P&L total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | 17 | 10 | 1,006 | +24.8% | +5.1% | +249 | -390 | +3,636 | 52.9% | 2.0000 | 1,126 | 0.27 |
| P | 17 | 4 | 388 | +30.2% | +12.5% | +117 | -244 | +1,406 | 47.1% | 2.0000 | 706 | 0.35 |
| P-líq | 17 | – | – | – | – | – | – | – | – | – | – | – |

**Por día**

| regla | día (desde 14:30 UTC) | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | 2026-11-27 | 18 | 17 | +57 | +3.2% | [-34, +40] | [-37, +42] | 0.441 | 61.1% | +23.4% | 0.14 |
| D | 2026-11-28 | 23 | 23 | +39 | +1.7% | [-23, +25] | [-32, +31] | 0.449 | 69.6% | +16.5% | 0.10 |
| D | 2026-11-29 | 5 | 5 | +342 | +68.4% | [+49, +86] | [+65, +77] | 0.000 | 100.0% | +17.3% | 3.96 |
| D | 2026-11-30 | 2 | 2 | +132 | +66.0% | [+56, +76] | [+56, +76] | 0.000 | 100.0% | +15.3% | 4.31 |
| D | 2026-12-01 | 8 | 8 | -170 | -21.3% | [-64, +24] | [-57, +26] | 0.800 | 50.0% | +17.8% | -1.19 |
| D | 2026-12-02 | 11 | 9 | -390 | -35.5% | [-76, +6] | [-100, +1] | 0.919 | 45.5% | +20.1% | -1.76 |
| D | 2026-12-03 | 1 | 1 | +65 | +64.6% | [+65, +65] | [+65, +65] | 0.000 | 100.0% | +16.4% | 3.94 |
| D | 2026-12-04 | 1 | 1 | +114 | +113.9% | [+114, +114] | [+114, +114] | 0.000 | 100.0% | +25.9% | 4.40 |
| D | 2026-12-05 | 1 | 1 | -100 | -100.0% | [-100, -100] | [-100, -100] | 1.000 | 0.0% | +33.1% | -3.02 |
| D | 2026-12-07 | 4 | 4 | -252 | -63.0% | [-100, -24] | [-100, -1] | 0.968 | 25.0% | +14.2% | -4.44 |
| D | 2026-12-08 | 4 | 3 | -69 | -17.4% | [-63, +28] | [-63, +28] | 0.727 | 50.0% | +14.3% | -1.22 |
| D | 2026-12-10 | 1 | 1 | +65 | +64.6% | [+65, +65] | [+65, +65] | 0.000 | 100.0% | +15.8% | 4.08 |
| D | 2026-12-11 | 16 | 16 | -138 | -8.6% | [-38, +20] | [-39, +25] | 0.666 | 62.5% | +15.6% | -0.55 |
| D | 2026-12-12 | 23 | 21 | +904 | +39.3% | [+6, +72] | [+10, +72] | 0.009 | 78.3% | +17.0% | 2.31 |
| D | 2026-12-13 | 53 | 34 | +3,636 | +68.6% | [+53, +82] | [+3, +75] | 0.044 | 88.7% | +55.1% | 1.24 |
| P | 2026-11-27 | 9 | 9 | +274 | +30.5% | [-24, +88] | [-32, +68] | 0.182 | 66.7% | +33.1% | 0.92 |
| P | 2026-11-28 | 6 | 6 | +2 | +0.4% | [-50, +49] | [-50, +49] | 0.464 | 66.7% | +17.4% | 0.02 |
| P | 2026-11-29 | 1 | 1 | +73 | +73.2% | [+73, +73] | [+73, +73] | 0.000 | 100.0% | +14.0% | 5.24 |
| P | 2026-11-30 | 2 | 2 | +132 | +66.0% | [+56, +76] | [+56, +76] | 0.000 | 100.0% | +15.3% | 4.31 |
| P | 2026-12-01 | 4 | 4 | -244 | -61.1% | [-100, +17] | [-100, +4] | 0.855 | 25.0% | +22.0% | -2.77 |
| P | 2026-12-04 | 1 | 1 | +114 | +113.9% | [+114, +114] | [+114, +114] | 0.000 | 100.0% | +25.9% | 4.40 |
| P | 2026-12-05 | 1 | 1 | -100 | -100.0% | [-100, -100] | [-100, -100] | 1.000 | 0.0% | +33.1% | -3.02 |
| P | 2026-12-07 | 1 | 1 | -100 | -100.0% | [-100, -100] | [-100, -100] | 1.000 | 0.0% | +13.8% | -7.23 |
| P | 2026-12-08 | 1 | 1 | -100 | -100.0% | [-100, -100] | [-100, -100] | 1.000 | 0.0% | +14.3% | -7.00 |
| P | 2026-12-10 | 1 | 1 | +65 | +64.6% | [+65, +65] | [+65, +65] | 0.000 | 100.0% | +15.8% | 4.08 |
| P | 2026-12-11 | 7 | 7 | -222 | -31.8% | [-78, +15] | [-78, +25] | 0.831 | 42.9% | +16.2% | -1.96 |
| P | 2026-12-12 | 13 | 13 | +692 | +53.2% | [+8, +95] | [+9, +95] | 0.028 | 76.9% | +18.3% | 2.91 |
| P | 2026-12-13 | 19 | 19 | +1,406 | +74.0% | [+52, +95] | [+41, +87] | 0.035 | 89.5% | +65.9% | 1.12 |

## 4. Pruebas de estrés (mismas reglas)

El ask real en libros finos suele estar más lejos que mid + 0.01; *1 compra por mercado* quita el apilado de señales del mismo mercado (con $100 por minuto, un mercado con 4 señales lleva $400).

| regla | prueba | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | ask = mid + 0.005 | 205 | 178 | +5,038 | +24.6% | [+14, +35] | [+4, +39] | 0.018 | 73.2% | +27.8% | 0.88 |
| D | ask = mid + 0.01 | 171 | 146 | +4,234 | +24.8% | [+14, +36] | [+3, +41] | 0.029 | 72.5% | +29.5% | 0.84 |
| D | ask = mid + 0.02 | 127 | 106 | +3,383 | +26.6% | [+13, +40] | [-3, +45] | 0.072 | 73.2% | +33.8% | 0.79 |
| D | ask = mid + 0.03 | 102 | 82 | +3,276 | +32.1% | [+18, +46] | [-5, +52] | 0.073 | 75.5% | +37.7% | 0.85 |
| D | 1 compra por mercado (la 1ª señal) | 146 | 146 | +2,832 | +19.4% | [+8, +31] | [+3, +34] | 0.030 | 70.5% | +25.0% | 0.78 |
| D | comisión × 2 (mismas entradas) | 171 | 146 | +4,047 | +23.7% | [+13, +35] | [+2, +40] | 0.035 | 72.5% | +29.5% | 0.80 |
| P | ask = mid + 0.005 | 82 | 82 | +2,408 | +29.4% | [+13, +46] | [+7, +49] | 0.018 | 69.5% | +31.3% | 0.94 |
| P | ask = mid + 0.01 | 66 | 66 | +1,992 | +30.2% | [+11, +48] | [+2, +52] | 0.044 | 69.7% | +34.0% | 0.89 |
| P | ask = mid + 0.02 | 45 | 45 | +1,532 | +34.1% | [+14, +55] | [-6, +58] | 0.074 | 73.3% | +40.3% | 0.84 |
| P | ask = mid + 0.03 | 35 | 35 | +1,778 | +50.8% | [+28, +73] | [+8, +76] | 0.029 | 80.0% | +48.9% | 1.04 |
| P | 1 compra por mercado (la 1ª señal) | 66 | 66 | +1,992 | +30.2% | [+11, +48] | [+2, +52] | 0.044 | 69.7% | +34.0% | 0.89 |
| P | comisión × 2 (mismas entradas) | 66 | 66 | +1,952 | +29.6% | [+11, +47] | [+1, +51] | 0.046 | 69.7% | +34.0% | 0.87 |
| P-líq | ask = mid + 0.005 | 0 | 0 | +0 | – | – | – | – | – | – | – |
| P-líq | ask = mid + 0.01 | 0 | 0 | +0 | – | – | – | – | – | – | – |
| P-líq | ask = mid + 0.02 | 0 | 0 | +0 | – | – | – | – | – | – | – |
| P-líq | ask = mid + 0.03 | 0 | 0 | +0 | – | – | – | – | – | – | – |

## 5. Calibración (diagnóstico)

λ y w se reajustan aquí **solo para ver si los valores congelados siguen valiendo**; las reglas de arriba no los usan.

| ventana | n | LL mercado | LL modelo S−10s | LL K-TWAP S−10s | LL corregido (λ 0.75) | LL blend w 0.3 | λ óptimo aquí | w óptimo aquí |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | 13,054 | 0.4785 | 0.4945 | 0.4895 | 0.4817 | 0.4789 | 0.74 | 0.10 |
| TODOS | 13,054 | 0.4785 | 0.4945 | 0.4895 | 0.4817 | 0.4789 | 0.74 | 0.10 |

**Alineación temporal del precio v2** (marcas sin desplazar): correlación del logit del modelo con S en marca + d frente al logit del mercado. El máximo es el instante del que es la información del precio.

| S en t + d (s) | corr(logit modelo, logit mercado) |
|---|---:|
| -30.0000 | 0.9414 |
| -20.0000 | 0.9499 |
| -10.0000 | 0.9584 |
| 0.0000 | 0.9654 |
| 10.0000 | 0.9506 |
| 20.0000 | 0.9377 |
| 30.0000 | 0.9252 |
| 40.0000 | 0.9168 |
| 50.0000 | 0.9073 |
| 60.0000 | 0.8962 |
| 70.0000 | 0.8844 |

CSV en `reports/holdout/` (`daily_D.csv`, `daily_P.csv` = P&L por día).

