# Validación fuera de muestra de las reglas del estudio de edge

Generado por `scripts/holdout.py`. Mercados que empiezan entre **2026-12-14 14:30** y **2026-12-21 14:30 UTC** (7 días, 10,752 mercados resueltos, 58,598 observaciones mercado×minuto). El estudio eligió sus reglas con 2026-11-13 14:30 → 2026-11-27 14:30 UTC; aquí se aplican **congeladas**: λ = 0.75, w = 0.3, mismos umbrales, nada reajustado. Los días entre medias (27 nov → 14 dic) también son nuevos, pero Polymarket ya solo guarda velas de 5 min de ellos (el historial de 1 min dura ~7 días): no sirven para mercados de 5 min. Desde 2026-12-21 14:30 UTC queda **reservado como prueba final**, que hay que ir archivando antes de que caduque.

<!--CONCLUSIONES-->
## Conclusiones

**Veredicto: el edge del estudio no se repite fuera de muestra.** Con las reglas congeladas, 7 días nuevos (14–21
dic, 10 752 mercados, 58 598 observaciones) dan un resultado compatible con cero en todas las reglas candidatas.
Esto es el proxy del estudio (mid + 0,01, sin profundidad ni latencia), no libros reales: con libros reales lo
normal es que empeore.

| regla | el estudio decía (2ª mitad) | aquí | IC90 por hora | el modelo esperaba |
|---|---:|---:|---:|---:|
| A · actual, ask todo | −8,2 % | **−9,6 %** | [−15, −4] | +66 % |
| C · corregido, edge ≥ 0,05 | +5,3 % | −0,9 % | [−5, +3] | +16 % |
| **D · corregido, edge ≥ 0,08** | **+10,2 %** | **−0,0 %** | [−10, +8] | +26 % |
| E · C con τ ≤ 6 min | +7,1 % | +0,3 % | [−5, +6] | +17 % |
| **P · defaults de `paper`** | no evaluada | **+1,3 %** | [−10, +12] | +26 % |

1. **El modelo no añade información al precio.** El mercado tiene mejor log loss (0,4716) que cualquier variante
   (corregido ×0,75: 0,4757). El peso óptimo del blend con el modelo K-TWAP es **0,00** en 5m y en 15m (en el
   estudio, 0,12–0,30); con el modelo corregido sale 0,11, pero mejora el log loss en solo 0,00006 y, ajustado en
   los días 1–4 y probado en los 5–7, queda peor que el mercado. Lo único que se confirma es la dirección del
   arreglo de escala: λ óptimo 0,68–0,71, el modelo sigue saliendo demasiado ancho.
2. **La ventaja esperada no se materializa.** D esperaba +26 %/$ y sacó 0. En el estudio el real era ~0,4 del
   esperado; aquí, ~0. Con un modelo sin información extra, un edge «grande» sobre el mid casi siempre es un error
   del modelo, no del mercado.
3. **Los defaults de `paper` (P) no tienen respaldo.** +1,3 % con IC de −10 a +12; quitando el mejor día, −6,5 %.
   Pierden fuerte en SOL 15m (−51 %) y XRP 15m (−21 %); la finura del libro no lo explica por sí sola: SOL y
   XRP 5m, igual de finos (volumen mediano $1–1,3k), dan +3 %.
   Con una sola compra por mercado en vez de una por minuto, P pasa a −2,8 %.
4. **La única pista: BTC 5m y ETH 5m** («P-líq», fijada en el código antes de la primera ejecución, siguiendo
   la recomendación del estudio; git no lo prueba porque entró en un solo commit): +19,3 % con 118 operaciones,
   IC90 por hora [−2, +36] y por día [−3, +41]. Es débil: el 90 % del P&L sale de un solo día (15 dic), sin él
   queda en +2,5 %, y con λ entre 0,70 y 0,80 va de +11 % a +27 %.
   Coincide con el BTC 5m del estudio (+9,7 % [−1, +20]). No basta para operar; sí para probarlo con libros reales.
5. **Medida.** El historial nuevo (`v2/prices-history`) sella cada vela al inicio y su información es de ese
   instante (correlación máxima con S en la marca, 0,9455); se mantiene el retraso de 10 s del estudio. El
   signo de la media de 60 s de Binance coincide con el resultado oficial en el 98,6–99,6 % de los mercados.

**Robustez (comprobada aparte).** Con el λ por grupo del estudio (0,70–0,83) en vez de 0,75 para todo, D da
+0,4 % y P +1,4 %; con λ entre 0,70 y 0,80, D queda entre +0,9 % y +1,7 %. Una revisión independiente recalculó
las cifras de esta sección desde los datos, con código propio, y coinciden.

**Qué no hay que hacer:** reajustar reglas con estos días. Ya se han mirado; cualquier cambio nuevo se prueba en
días archivados a partir del 21 dic (prueba final) o en `replay`.

**Siguiente prueba con sentido:** `replay` con libros reales en BTC 5m y ETH 5m del 14 al 20 dic (mismos días,
etiquetas de Gamma ya en `replay_labels/`), con la regla P sin tocar. Si con libros reales no sale positivo,
la línea de «comprar cuando el modelo discrepa del mid» está agotada con este modelo.

**Limitaciones.** 7 días y un solo régimen (BTC bajista, ~47,6k → ~45k). Ask = mid + 0,01, sin profundidad. La
documentación no dice si el `price` de v2 es el mid o el último precio. S y K salen de Binance, no de Chainlink.
<!--/CONCLUSIONES-->

## Método

Igual que `scripts/edge_study.py` (mismas funciones), con una diferencia obligada: el endpoint de historial del CLOB que usó el estudio está retirado (HTTP 410) y aquí el mid sale de `data-api.polymarket.com/v2/prices-history`, velas de 1 min selladas al inicio de la vela. Su instante de información se mide (sección 5: máxima correlación con S en la marca +0 s) y se aplica la convención del estudio: la muestra se ve 10 s después de su información (marca +10 s), S = Binance en ese instante de información y τ contado desde que se ve. K = media de Binance 1 s en [inicio−64 s, inicio−4 s), ask = mid + 0.01, comisión del propio mercado, $100 por señal y minuto, a vencimiento. *IC90 mercado* = bootstrap por mercado (como el estudio); *IC90 hora* = bootstrap por hora de inicio, que agrupa los mercados de los 4 activos que se mueven juntos y es el intervalo honesto. *P(ROI≤0) hora* = fracción de remuestreos por hora con ROI ≤ 0. *real/esperado* = P&L/$ realizado entre el que esperaba el modelo.

**Cobertura**

| grupo | mercados | resueltos | con precio | obs | % Up | fee rate | volumen mediano $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 672 | 672 | 672 | 8,601 | 47.0% | 0.050 | 26,312 |
| eth 15m | 672 | 672 | 672 | 8,630 | 50.6% | 0.010 | 4,148 |
| sol 15m | 672 | 672 | 672 | 8,665 | 49.4% | 0.010 | 1,618 |
| xrp 15m | 672 | 672 | 672 | 8,691 | 49.3% | 0.010 | 921 |
| btc 5m | 2,016 | 2,016 | 2,015 | 6,003 | 48.7% | 0.050 | 47,640 |
| eth 5m | 2,016 | 2,016 | 2,016 | 5,972 | 50.2% | 0.010 | 4,022 |
| sol 5m | 2,016 | 2,016 | 2,016 | 6,021 | 49.7% | 0.010 | 1,332 |
| xrp 5m | 2,016 | 2,016 | 2,016 | 6,015 | 49.6% | 0.010 | 965 |

**¿El signo de Binance reproduce el resultado oficial?**

| activo | n | proxy=oficial (spot/open) | proxy=oficial (TWAP) |
|---|---:|---:|---:|
| btc | 2,688 | 88.6% | 99.6% |
| eth | 2,688 | 89.4% | 99.3% |
| sol | 2,688 | 88.1% | 98.9% |
| xrp | 2,688 | 89.0% | 98.6% |

## 1. Reglas congeladas (todos los grupos de cada regla juntos)

| regla | estudio 2ª mitad | estudio cross-fit | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · actual S−10s, ask todo, edge≥0.03 | −8.2 % [−12, −4] | −5.1 % [−8, −2] | 35,357 | 10,041 | -340,646 | -9.6% | [-13, -6] | [-15, -4] | 0.998 | 27.5% | +66.0% | -0.15 |
| B · actual S−10s, ask 0.30–0.85, edge≥0.05 | +2.5 % [−1, +6] | +2.8 % [+1, +5] | 11,056 | 5,225 | -17,803 | -1.6% | [-5, +2] | [-6, +3] | 0.728 | 45.4% | +25.9% | -0.06 |
| C · corregido, ask 0.30–0.85, edge≥0.05 | +5.3 % [+3, +8] | +8.5 % [+7, +10] | 2,936 | 2,036 | -2,637 | -0.9% | [-4, +3] | [-5, +3] | 0.646 | 57.3% | +15.8% | -0.06 |
| D · corregido, ask 0.30–0.85, edge≥0.08 | +10.2 % [+6, +14] | +13.7 % [+11, +16] | 884 | 675 | -29 | -0.0% | [-7, +7] | [-10, +8] | 0.531 | 55.1% | +26.2% | -0.00 |
| E · C con τ ≤ 6 min | +7.1 % [+4, +10] | +9.2 % [+7, +11] | 2,141 | 1,706 | +616 | +0.3% | [-4, +4] | [-5, +6] | 0.498 | 55.1% | +17.0% | 0.02 |
| F · blend w=0.3, ask 0.30–0.85, edge≥0.03 | +22 % [+9, +35] (pocas) | – | 164 | 96 | +3,076 | +18.8% | [-0, +38] | [-17, +29] | 0.150 | 61.0% | +13.6% | 1.38 |
| P · defaults de `paper`: D + τ 5m 60–240 s / 15m 60–360 s, sin BTC 15m | no evaluada | no evaluada | 701 | 590 | +933 | +1.3% | [-5, +8] | [-10, +12] | 0.461 | 54.5% | +26.3% | 0.05 |
| P-líq · P solo en BTC 5m y ETH 5m (liquidez) | no evaluada | no evaluada | 118 | 95 | +2,280 | +19.3% | [+4, +35] | [-2, +36] | 0.075 | 67.8% | +31.6% | 0.61 |

**Por grupo**

| regla | grupo | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | btc 15m | 4,049 | 627 | -26,814 | -6.6% | [-20, +8] | [-19, +8] | 0.771 | 26.9% | +49.3% | -0.13 |
| A | eth 15m | 4,960 | 663 | -1,914 | -0.4% | [-12, +13] | [-13, +13] | 0.523 | 28.8% | +59.5% | -0.01 |
| A | sol 15m | 4,942 | 667 | -15,860 | -3.2% | [-16, +11] | [-17, +11] | 0.652 | 28.0% | +54.2% | -0.06 |
| A | xrp 15m | 4,854 | 665 | -50,172 | -10.3% | [-22, +3] | [-23, +2] | 0.898 | 27.2% | +56.1% | -0.18 |
| A | btc 5m | 3,845 | 1,769 | -69,379 | -18.0% | [-25, -11] | [-25, -12] | 1.000 | 26.7% | +73.1% | -0.25 |
| A | eth 5m | 4,211 | 1,881 | -46,000 | -10.9% | [-18, -4] | [-18, -4] | 0.996 | 27.5% | +83.5% | -0.13 |
| A | sol 5m | 4,335 | 1,909 | -61,652 | -14.2% | [-21, -7] | [-21, -8] | 1.000 | 26.4% | +81.8% | -0.17 |
| A | xrp 5m | 4,161 | 1,860 | -68,855 | -16.5% | [-23, -10] | [-22, -10] | 1.000 | 28.2% | +74.8% | -0.22 |
| B | btc 15m | 1,083 | 328 | -3,812 | -3.5% | [-17, +10] | [-17, +9] | 0.690 | 44.6% | +21.9% | -0.16 |
| B | eth 15m | 1,375 | 396 | +14,187 | +10.3% | [-1, +22] | [-3, +22] | 0.091 | 48.2% | +22.3% | 0.46 |
| B | sol 15m | 1,479 | 422 | -1,791 | -1.2% | [-12, +10] | [-12, +10] | 0.572 | 44.1% | +22.2% | -0.05 |
| B | xrp 15m | 1,411 | 421 | -2,828 | -2.0% | [-13, +9] | [-14, +11] | 0.596 | 44.4% | +23.0% | -0.09 |
| B | btc 5m | 1,330 | 848 | -10,298 | -7.7% | [-14, -1] | [-15, -1] | 0.965 | 44.2% | +28.6% | -0.27 |
| B | eth 5m | 1,397 | 915 | -80 | -0.1% | [-7, +7] | [-7, +6] | 0.518 | 46.8% | +28.9% | -0.00 |
| B | sol 5m | 1,466 | 935 | -6,516 | -4.4% | [-11, +2] | [-11, +2] | 0.866 | 44.5% | +29.9% | -0.15 |
| B | xrp 5m | 1,515 | 960 | -6,665 | -4.4% | [-11, +2] | [-10, +1] | 0.888 | 45.9% | +29.6% | -0.15 |
| C | btc 15m | 227 | 113 | +1,024 | +4.5% | [-7, +15] | [-8, +16] | 0.275 | 70.5% | +14.5% | 0.31 |
| C | eth 15m | 191 | 108 | +1,831 | +9.6% | [-7, +26] | [-9, +27] | 0.198 | 60.2% | +15.9% | 0.60 |
| C | sol 15m | 364 | 212 | -7,847 | -21.6% | [-31, -12] | [-32, -11] | 1.000 | 48.6% | +14.3% | -1.51 |
| C | xrp 15m | 480 | 228 | -1,066 | -2.2% | [-12, +8] | [-13, +9] | 0.614 | 61.5% | +13.6% | -0.16 |
| C | btc 5m | 194 | 157 | -408 | -2.1% | [-13, +9] | [-14, +10] | 0.612 | 59.8% | +16.8% | -0.13 |
| C | eth 5m | 218 | 187 | +947 | +4.3% | [-8, +16] | [-9, +17] | 0.307 | 56.4% | +17.3% | 0.25 |
| C | sol 5m | 564 | 473 | -123 | -0.2% | [-8, +8] | [-9, +8] | 0.539 | 50.5% | +17.7% | -0.01 |
| C | xrp 5m | 698 | 558 | +3,004 | +4.3% | [-2, +10] | [-3, +11] | 0.166 | 58.7% | +16.2% | 0.27 |
| D | btc 15m | 57 | 29 | +1,364 | +23.9% | [-3, +43] | [-11, +40] | 0.114 | 71.9% | +31.3% | 0.76 |
| D | eth 15m | 46 | 24 | +887 | +19.3% | [-11, +46] | [-11, +45] | 0.136 | 63.0% | +31.3% | 0.62 |
| D | sol 15m | 81 | 50 | -4,168 | -51.5% | [-67, -30] | [-66, -26] | 0.999 | 29.6% | +26.3% | -1.96 |
| D | xrp 15m | 123 | 77 | -1,951 | -15.9% | [-34, +2] | [-37, +7] | 0.875 | 51.2% | +22.0% | -0.72 |
| D | btc 5m | 64 | 52 | +1,268 | +19.8% | [-1, +40] | [-3, +38] | 0.079 | 68.8% | +31.1% | 0.64 |
| D | eth 5m | 54 | 43 | +1,013 | +18.8% | [-4, +41] | [-11, +39] | 0.152 | 66.7% | +32.2% | 0.58 |
| D | sol 5m | 201 | 176 | +656 | +3.3% | [-10, +16] | [-13, +20] | 0.390 | 51.2% | +26.2% | 0.12 |
| D | xrp 5m | 258 | 224 | +904 | +3.5% | [-7, +14] | [-9, +17] | 0.355 | 57.0% | +23.5% | 0.15 |
| E | btc 15m | 94 | 64 | +1,260 | +13.4% | [-5, +30] | [-6, +31] | 0.141 | 72.3% | +17.6% | 0.76 |
| E | eth 15m | 73 | 51 | +1,616 | +22.1% | [-3, +45] | [-8, +48] | 0.104 | 61.6% | +18.9% | 1.17 |
| E | sol 15m | 131 | 101 | -4,178 | -31.9% | [-47, -16] | [-48, -15] | 0.999 | 35.9% | +18.1% | -1.76 |
| E | xrp 15m | 169 | 115 | -1,502 | -8.9% | [-24, +5] | [-23, +6] | 0.839 | 50.9% | +16.2% | -0.55 |
| E | btc 5m | 194 | 157 | -408 | -2.1% | [-13, +9] | [-14, +10] | 0.612 | 59.8% | +16.8% | -0.13 |
| E | eth 5m | 218 | 187 | +947 | +4.3% | [-8, +16] | [-9, +17] | 0.307 | 56.4% | +17.3% | 0.25 |
| E | sol 5m | 564 | 473 | -123 | -0.2% | [-8, +8] | [-9, +8] | 0.539 | 50.5% | +17.7% | -0.01 |
| E | xrp 5m | 698 | 558 | +3,004 | +4.3% | [-2, +10] | [-3, +11] | 0.166 | 58.7% | +16.2% | 0.27 |
| F | btc 15m | 18 | 7 | +1,424 | +79.1% | [+45, +91] | [+21, +91] | 0.021 | 94.4% | +12.5% | 6.30 |
| F | eth 15m | 17 | 5 | +500 | +29.4% | [-44, +81] | [-2, +103] | 0.052 | 64.7% | +13.0% | 2.25 |
| F | sol 15m | 21 | 10 | -1,573 | -74.9% | [-93, -46] | [-91, -33] | 0.995 | 14.3% | +10.3% | -7.27 |
| F | xrp 15m | 16 | 6 | -1,405 | -87.8% | [-100, -78] | [-100, -84] | 1.000 | 6.2% | +10.6% | -8.25 |
| F | btc 5m | 17 | 12 | +1,079 | +63.4% | [+28, +90] | [+57, +94] | 0.000 | 88.2% | +17.5% | 3.63 |
| F | eth 5m | 16 | 10 | +918 | +57.4% | [+12, +94] | [-22, +75] | 0.057 | 81.2% | +19.3% | 2.97 |
| F | sol 5m | 32 | 25 | +519 | +16.2% | [-17, +46] | [-52, +52] | 0.341 | 59.4% | +11.9% | 1.37 |
| F | xrp 5m | 27 | 21 | +1,615 | +59.8% | [+26, +88] | [+22, +78] | 0.009 | 77.8% | +15.5% | 3.87 |
| P | eth 15m | 19 | 13 | +698 | +36.7% | [-18, +77] | [-30, +79] | 0.172 | 68.4% | +37.7% | 0.97 |
| P | sol 15m | 46 | 37 | -2,360 | -51.3% | [-70, -29] | [-69, -29] | 1.000 | 28.3% | +27.7% | -1.85 |
| P | xrp 15m | 59 | 45 | -1,245 | -21.1% | [-44, +4] | [-46, +6] | 0.899 | 44.1% | +23.5% | -0.90 |
| P | btc 5m | 64 | 52 | +1,268 | +19.8% | [-1, +40] | [-3, +38] | 0.079 | 68.8% | +31.1% | 0.64 |
| P | eth 5m | 54 | 43 | +1,013 | +18.8% | [-4, +41] | [-11, +39] | 0.152 | 66.7% | +32.2% | 0.58 |
| P | sol 5m | 201 | 176 | +656 | +3.3% | [-10, +16] | [-13, +20] | 0.390 | 51.2% | +26.2% | 0.12 |
| P | xrp 5m | 258 | 224 | +904 | +3.5% | [-7, +14] | [-9, +17] | 0.355 | 57.0% | +23.5% | 0.15 |
| P-líq | btc 5m | 64 | 52 | +1,268 | +19.8% | [-1, +40] | [-3, +38] | 0.079 | 68.8% | +31.1% | 0.64 |
| P-líq | eth 5m | 54 | 43 | +1,013 | +18.8% | [-4, +41] | [-11, +39] | 0.152 | 66.7% | +32.2% | 0.58 |

## 2. Dónde gana o pierde la regla D

| corte | ventana | tramo | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ask | 15m | 0.30-0.45 | 41 | 41 | -2,232 | -54.5% | [-80, -27] | [-78, -27] | 0.999 | 17.1% | +29.5% | -1.84 |
| ask | 15m | 0.45-0.60 | 152 | 70 | -599 | -3.9% | [-24, +18] | [-15, +20] | 0.638 | 50.7% | +34.3% | -0.11 |
| ask | 15m | 0.60-0.75 | 86 | 69 | -815 | -9.5% | [-26, +7] | [-29, +8] | 0.797 | 61.6% | +15.0% | -0.63 |
| ask | 15m | 0.75-0.85 | 28 | 26 | -223 | -8.0% | [-29, +11] | [-30, +11] | 0.742 | 71.4% | +12.5% | -0.64 |
| ask | 5m | 0.30-0.45 | 158 | 154 | -747 | -4.7% | [-21, +13] | [-21, +12] | 0.696 | 36.7% | +28.6% | -0.17 |
| ask | 5m | 0.45-0.60 | 245 | 197 | +4,299 | +17.5% | [+6, +29] | [-11, +38] | 0.215 | 60.8% | +32.1% | 0.55 |
| ask | 5m | 0.60-0.75 | 139 | 135 | +102 | +0.7% | [-9, +11] | [-9, +10] | 0.440 | 67.6% | +16.0% | 0.05 |
| ask | 5m | 0.75-0.85 | 35 | 35 | +186 | +5.3% | [-8, +18] | [-8, +18] | 0.248 | 82.9% | +12.7% | 0.42 |
| τ (min) | 15m | 1-3 | 102 | 90 | -1,500 | -14.7% | [-31, +2] | [-34, +3] | 0.920 | 47.1% | +28.8% | -0.51 |
| τ (min) | 15m | 3-6 | 53 | 39 | -544 | -10.3% | [-37, +18] | [-36, +7] | 0.828 | 50.9% | +27.9% | -0.37 |
| τ (min) | 15m | 6-10 | 56 | 36 | +34 | +0.6% | [-26, +27] | [-17, +24] | 0.469 | 57.1% | +28.9% | 0.02 |
| τ (min) | 15m | 10-14 | 96 | 54 | -1,858 | -19.4% | [-39, +1] | [-46, +14] | 0.816 | 52.1% | +21.1% | -0.92 |
| τ (min) | 5m | 1-3 | 439 | 400 | +2,267 | +5.2% | [-3, +13] | [-8, +18] | 0.308 | 56.5% | +27.5% | 0.19 |
| τ (min) | 5m | 3-6 | 138 | 138 | +1,573 | +11.4% | [-2, +25] | [-8, +30] | 0.172 | 59.4% | +21.7% | 0.53 |
| edge esperado | 15m | 0.08-0.12 | 193 | 152 | -2,879 | -14.9% | [-27, -3] | [-28, -2] | 0.971 | 52.3% | +16.9% | -0.88 |
| edge esperado | 15m | 0.12-0.20 | 54 | 36 | -366 | -6.8% | [-29, +16] | [-26, +17] | 0.707 | 51.9% | +28.5% | -0.24 |
| edge esperado | 15m | ≥0.20 | 60 | 20 | -624 | -10.4% | [-50, +31] | [-41, +14] | 0.872 | 46.7% | +54.3% | -0.19 |
| edge esperado | 5m | 0.08-0.12 | 408 | 392 | -1,785 | -4.4% | [-12, +4] | [-13, +4] | 0.809 | 52.2% | +18.7% | -0.23 |
| edge esperado | 5m | 0.12-0.20 | 104 | 97 | +1,577 | +15.2% | [-2, +32] | [-9, +38] | 0.172 | 60.6% | +29.7% | 0.51 |
| edge esperado | 5m | ≥0.20 | 65 | 45 | +4,049 | +62.3% | [+43, +78] | [+18, +74] | 0.022 | 83.1% | +66.9% | 0.93 |

## 3. Riesgo con $100 por señal

| regla | días | op/día | $ apostado/día | P&L/$ | P&L/$ sin el mejor día | P&L/día medio $ | peor día $ | mejor día $ | % días > 0 | racha días < 0 | máx. drawdown $ | drawdown / P&L total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | 7 | 126 | 12,629 | -0.0% | -6.8% | -4 | -2,764 | +4,430 | 42.9% | 2 | 4,516 | – |
| P | 7 | 100 | 10,014 | +1.3% | -6.5% | +133 | -2,001 | +4,502 | 42.9% | 2 | 3,728 | 4.00 |
| P-líq | 7 | 17 | 1,686 | +19.3% | +2.5% | +326 | -193 | +2,067 | 57.1% | 1 | 638 | 0.28 |

**Por día**

| regla | día (desde 14:30 UTC) | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | 2026-12-14 | 70 | 56 | -1,397 | -20.0% | [-42, +3] | [-46, +9] | 0.864 | 47.1% | +20.0% | -1.00 |
| D | 2026-12-15 | 227 | 106 | +4,430 | +19.5% | [+2, +37] | [-5, +27] | 0.083 | 63.4% | +40.3% | 0.48 |
| D | 2026-12-16 | 57 | 54 | +526 | +9.2% | [-14, +33] | [-15, +33] | 0.271 | 56.1% | +22.9% | 0.40 |
| D | 2026-12-17 | 78 | 73 | -247 | -3.2% | [-20, +13] | [-24, +19] | 0.599 | 59.0% | +19.9% | -0.16 |
| D | 2026-12-18 | 84 | 77 | +343 | +4.1% | [-16, +24] | [-15, +25] | 0.346 | 52.4% | +24.5% | 0.17 |
| D | 2026-12-19 | 258 | 208 | -2,764 | -10.7% | [-22, -1] | [-23, +1] | 0.933 | 51.2% | +20.9% | -0.51 |
| D | 2026-12-20 | 110 | 101 | -920 | -8.4% | [-25, +8] | [-28, +8] | 0.784 | 50.9% | +20.6% | -0.41 |
| P | 2026-12-14 | 48 | 43 | -1,126 | -23.5% | [-47, +2] | [-50, +9] | 0.878 | 41.7% | +21.9% | -1.07 |
| P | 2026-12-15 | 152 | 94 | +4,502 | +29.6% | [+13, +46] | [-10, +44] | 0.128 | 68.4% | +41.7% | 0.71 |
| P | 2026-12-16 | 55 | 52 | +421 | +7.7% | [-16, +32] | [-17, +32] | 0.303 | 54.5% | +22.5% | 0.34 |
| P | 2026-12-17 | 70 | 66 | -471 | -6.7% | [-25, +12] | [-30, +17] | 0.672 | 55.7% | +20.6% | -0.33 |
| P | 2026-12-18 | 75 | 68 | +325 | +4.3% | [-18, +26] | [-18, +30] | 0.376 | 50.7% | +24.6% | 0.18 |
| P | 2026-12-19 | 200 | 172 | -2,001 | -10.0% | [-22, +2] | [-21, +1] | 0.933 | 49.5% | +22.2% | -0.45 |
| P | 2026-12-20 | 101 | 95 | -716 | -7.1% | [-23, +9] | [-26, +9] | 0.751 | 51.5% | +20.6% | -0.34 |
| P-líq | 2026-12-15 | 33 | 17 | +2,067 | +62.6% | [+34, +87] | [+57, +87] | 0.000 | 84.8% | +60.0% | 1.04 |
| P-líq | 2026-12-16 | 8 | 8 | +2 | +0.3% | [-43, +44] | [-43, +44] | 0.474 | 62.5% | +21.6% | 0.01 |
| P-líq | 2026-12-17 | 13 | 11 | +271 | +20.9% | [-18, +52] | [-28, +53] | 0.226 | 76.9% | +18.9% | 1.11 |
| P-líq | 2026-12-18 | 11 | 10 | -141 | -12.8% | [-60, +47] | [-61, +42] | 0.642 | 45.5% | +24.9% | -0.51 |
| P-líq | 2026-12-19 | 44 | 40 | +274 | +6.2% | [-19, +30] | [-11, +27] | 0.295 | 61.4% | +21.1% | 0.29 |
| P-líq | 2026-12-20 | 9 | 9 | -193 | -21.4% | [-66, +14] | [-57, +12] | 0.812 | 55.6% | +14.3% | -1.50 |

## 4. Pruebas de estrés (mismas reglas)

El ask real en libros finos suele estar más lejos que mid + 0.01; *1 compra por mercado* quita el apilado de señales del mismo mercado (con $100 por minuto, un mercado con 4 señales lleva $400).

| regla | prueba | n | mercados | P&L $ | P&L/$ | IC90 mercado | IC90 hora | P(ROI≤0) hora | acierto | esperado | real/esperado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | ask = mid + 0.005 | 1,042 | 791 | +680 | +0.7% | [-6, +7] | [-8, +8] | 0.454 | 55.9% | +25.2% | 0.03 |
| D | ask = mid + 0.01 | 884 | 675 | -29 | -0.0% | [-7, +7] | [-10, +8] | 0.531 | 55.1% | +26.2% | -0.00 |
| D | ask = mid + 0.02 | 628 | 463 | +1,990 | +3.2% | [-5, +12] | [-9, +12] | 0.346 | 56.5% | +28.2% | 0.11 |
| D | ask = mid + 0.03 | 468 | 333 | +2,115 | +4.5% | [-5, +14] | [-10, +14] | 0.318 | 57.3% | +30.3% | 0.15 |
| D | 1 compra por mercado (la 1ª señal) | 675 | 675 | -1,871 | -2.8% | [-9, +3] | [-10, +4] | 0.752 | 53.6% | +22.3% | -0.12 |
| D | comisión × 2 (mismas entradas) | 884 | 675 | -668 | -0.8% | [-7, +6] | [-10, +7] | 0.586 | 55.1% | +26.2% | -0.03 |
| P | ask = mid + 0.005 | 818 | 683 | +1,433 | +1.8% | [-5, +8] | [-9, +12] | 0.431 | 54.8% | +25.6% | 0.07 |
| P | ask = mid + 0.01 | 701 | 590 | +933 | +1.3% | [-5, +8] | [-10, +12] | 0.461 | 54.5% | +26.3% | 0.05 |
| P | ask = mid + 0.02 | 499 | 408 | +2,764 | +5.5% | [-3, +14] | [-9, +18] | 0.297 | 56.5% | +28.1% | 0.20 |
| P | ask = mid + 0.03 | 366 | 296 | +2,455 | +6.7% | [-3, +16] | [-12, +23] | 0.323 | 57.4% | +30.3% | 0.22 |
| P | 1 compra por mercado (la 1ª señal) | 590 | 590 | -1,642 | -2.8% | [-10, +4] | [-11, +6] | 0.701 | 52.4% | +22.9% | -0.12 |
| P | comisión × 2 (mismas entradas) | 701 | 590 | +478 | +0.7% | [-6, +7] | [-11, +12] | 0.491 | 54.5% | +26.3% | 0.03 |
| P-líq | ask = mid + 0.005 | 138 | 112 | +2,354 | +17.1% | [+3, +31] | [-5, +34] | 0.101 | 66.7% | +30.1% | 0.57 |
| P-líq | ask = mid + 0.01 | 118 | 95 | +2,280 | +19.3% | [+4, +35] | [-2, +36] | 0.075 | 67.8% | +31.6% | 0.61 |
| P-líq | ask = mid + 0.02 | 83 | 63 | +2,002 | +24.1% | [+5, +42] | [-2, +40] | 0.073 | 71.1% | +36.3% | 0.66 |
| P-líq | ask = mid + 0.03 | 65 | 46 | +1,678 | +25.8% | [+2, +46] | [-12, +45] | 0.145 | 70.8% | +42.5% | 0.61 |
| P-líq | 1 compra por mercado (la 1ª señal) | 95 | 95 | +1,108 | +11.7% | [-3, +27] | [-4, +26] | 0.117 | 65.3% | +24.8% | 0.47 |
| P-líq | comisión × 2 (mismas entradas) | 118 | 95 | +2,092 | +17.7% | [+3, +33] | [-4, +34] | 0.095 | 67.8% | +31.6% | 0.56 |

## 5. Calibración (diagnóstico)

λ y w se reajustan aquí **solo para ver si los valores congelados siguen valiendo**; las reglas de arriba no los usan.

| ventana | n | LL mercado | LL modelo S−10s | LL K-TWAP S−10s | LL corregido (λ 0.75) | LL blend w 0.3 | λ óptimo aquí | w óptimo aquí |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 5m | 24,011 | 0.4662 | 0.5201 | 0.4823 | 0.4712 | 0.4677 | 0.68 | 0.00 |
| 15m | 34,587 | 0.4754 | 0.4946 | 0.4877 | 0.4789 | 0.4765 | 0.71 | 0.00 |
| TODOS | 58,598 | 0.4716 | 0.5050 | 0.4855 | 0.4757 | 0.4729 | 0.70 | 0.00 |

**Alineación temporal del precio v2** (marcas sin desplazar): correlación del logit del modelo con S en marca + d frente al logit del mercado. El máximo es el instante del que es la información del precio.

| S en t + d (s) | corr(logit modelo, logit mercado) |
|---|---:|
| -30.0000 | 0.8987 |
| -20.0000 | 0.9145 |
| -10.0000 | 0.9308 |
| 0.0000 | 0.9455 |
| 10.0000 | 0.9285 |
| 20.0000 | 0.9110 |
| 30.0000 | 0.8933 |
| 40.0000 | 0.8766 |
| 50.0000 | 0.8634 |
| 60.0000 | 0.8512 |
| 70.0000 | 0.8368 |

CSV en `reports/holdout/` (`daily_D.csv`, `daily_P.csv` = P&L por día).

