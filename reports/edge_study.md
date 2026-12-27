# Estudio de edge: modelo HAR+t vs precio de Polymarket (Crypto Up or Down)

Generado por `scripts/edge_study.py`. Mercados que empiezan entre **2026-11-13 14:30** y **2026-11-27 14:30 UTC** (14 días). 1ª mitad = empiezan antes de 2026-11-20 14:30 UTC.

<!--CONCLUSIONES-->
## Conclusiones

> **Actualización 2026-12-21 — validación fuera de muestra.** Aplicadas congeladas a 7 días nuevos (14–21 dic,
> `reports/holdout.md`), las reglas de este estudio no repiten: D da **−0,0 % [−10, +8]** (aquí +10,2 %) y los
> defaults de `paper`, +1,3 % [−10, +12]. El peso óptimo del blend con el mercado cae a 0 (0,11 con el modelo
> corregido, sin mejora apreciable): el modelo no añade información al precio. Lo de abajo se queda como hipótesis de partida, no como resultado. Además, el endpoint de
> historial del CLOB que usa este estudio está retirado (HTTP 410); `scripts/edge_study.py` ya usa el nuevo.

**Muestra.** 14 días (13–27 nov 2026), 21 428 mercados con precio (BTC/ETH/SOL/XRP × 5m/15m), 113 220
observaciones mercado×minuto. Para afinar es poco: una sola semana fuera de muestra, un solo régimen (BTC
bajando de ~69k a ~61k), BTC pasó de fee 0.01 a 0.05 a mitad de muestra y se han probado muchas
configuraciones (la mejor está sesgada al alza).

**1. Dos errores de medida pesan más que el propio modelo**

- **El precio a batir no es un spot.** `priceToBeat` y `finalPrice` son una media de ~60 s (Chainlink va ~4 s
  por detrás de Binance). La media de Binance en [inicio−64 s, inicio−4 s) replica `priceToBeat` con σ 0.4–0.5 bp;
  el spot o el open de 1m, con 6.5–8.6 bp (~$30 en BTC). Con K spot, el signo de Binance coincide con el resultado
  oficial solo en el 89–90 % de los mercados; con medias de 60 s, en el 99 %. El bot toma K = Chainlink en el
  instante de inicio (o el open de Binance): hay que usar la media de 60 s antes del inicio (o `priceToBeat`).
  Es la mejora individual más grande (log loss 0.4864 → 0.4693 con la información igualada).
- **La marca de tiempo de `prices-history` llega ~10 s tarde.** Comparado con el libro que grabó el simulador,
  el valor sellado en t es el mid real de t−8 a t−10 s (error mediano 0; solo 7 mercados, 86 puntos). Usar
  Binance en t, como pedía el estudio, le regala al modelo ~10 s de futuro. Con S(t) el modelo tal cual
  «gana» +3.7 %/$ [+1, +6]. Con la información igualada (S−10s) pierde −5.1 %/$ [−8, −2]. **Todo lo de abajo
  usa S−10s.**

**2. ¿Fiarse del modelo, del mercado o del blend? Del mercado.**

- Log loss en la 2ª mitad (fuera de muestra, información igualada): mercado **0.4624**; modelo tal cual 0.4886;
  K-TWAP 0.4736; K-TWAP reescalado 0.4654; blend 0.4626–0.4631. El w óptimo es 0.12 con el modelo actual y
  **0.30** con K-TWAP. Ninguna variante mejora al mercado; el blend, como mucho, lo iguala.
- El mercado está calibrado en todas las cubetas: en el favorito a 0.8–0.9, el mercado da 0.849 y la
  frecuencia real es 0.845 (15m) / 0.861 (5m). El modelo actual le da 0.770 / 0.746: es el 0.77 frente a 0.82
  que se ve en vivo. Es menos optimista que el mercado con el lado ITM en el 65–85 % de las observaciones. Su
  escala es ~30 % demasiado ancha: **λ óptimo 0.67–0.83 (0.76 en conjunto)**, estable entre mitades. Con λ la
  calibración del favorito cuadra (0.843 / 0.856).
- Cuando discrepan, acierta el mercado. Ejemplo (15m): si modelo − mercado > +0.15, el mercado da 0.256, el
  modelo 0.463 y la frecuencia real es 0.267. En todas las cubetas la frecuencia real sigue al mercado.

**3. Por qué pierde la regla value actual**

- Modelo tal cual, hs 0.01, min_edge 0.03, ask 0.03–0.97: **−5.1 %/$** en los 14 días (−8.2 % en la 2ª mitad),
  con un acierto del 29 %. El agujero son los underdogs baratos. Con ask 0.03–0.15 pierde −13 % a −24 %/$
  (acierta el 7–8 % cuando esperaba ganar +94 % a +152 %). Con ask 0.15–0.30 en 5m pierde −6 % a −8 %. Es lo
  mismo que se ve en vivo: el modelo, demasiado ancho, ve valor en el lado OTM barato.
- Subir min_edge sin más no lo arregla (0.08: −0.1 %). Filtrar el precio sí:
  - ask 0.30–0.85 con edge ≥ 0.05, mismo modelo: **+2.8 %/$ [+1, +5]** en 14 días; 5m +4.4 % [+2, +7].
  - 15m con este filtro: ≈0.

**4. Dónde hay edge real tras fee y spread (tabla 3a)**

Hace falta el modelo corregido (K-TWAP, λ ≈ 0.75), comprar solo cuando discrepa mucho y nunca underdogs baratos:

| regla (hs 0.01) | 2ª mitad (fuera de muestra) | 14 días, cross-fit |
|---|---:|---:|
| A · actual, ask todo, edge ≥ 0.03 | −8.2 % [−12, −4] (33 107 op.) | −5.1 % [−8, −2] |
| B · actual, ask 0.30–0.85, edge ≥ 0.05 | +2.5 % [−1, +6] (10 100) | +2.8 % [+1, +5] |
| C · corregido, ask 0.30–0.85, edge ≥ 0.05 | +5.3 % [+3, +8] (4 055) | +8.5 % [+7, +10] |
| **D · corregido, ask 0.30–0.85, edge ≥ 0.08** | **+10.2 % [+6, +14] (1 588)** | **+13.7 % [+11, +16]** |
| E · C con τ ≤ 6 min | +7.1 % [+4, +10] (3 277) | +9.2 % [+7, +11] |

- **Por ventana y τ.** El edge en 5m es positivo en todos los τ (1–4 min) y en los 4 activos. En 15m aparece
  solo con τ ≤ 6 min (C con τ ≤ 6 min, 15m: +15.8 % [+7, +24] fuera de muestra); con τ de 6–14 min es ≈0 o
  negativo. BTC 15m es el peor grupo.
- **BTC 5m con la regla D:** +9.7 % [−1, +20] con 226 operaciones fuera de muestra (unas 32 al día). Es positivo
  pero el intervalo todavía toca el 0.
- **El modelo sigue sobrestimando su ventaja ~2.5×** incluso corregido: con D esperaba +24 % y fue +10 %. Por
  eso el min_edge tiene que ser alto.
- **Blend con w = 0.3 como señal (regla F):** casi nunca pasa el umbral (218 operaciones en 7 días entre los
  8 grupos). Esas pocas ganan mucho (+22 %/$ [+9, +35]), pero son demasiado pocas y seguramente coinciden con
  libros finos, justo donde ask = mid + 0.01 es más optimista. No es una estrategia, como mucho un filtro.

**5. Liquidez.** Volumen mediano por mercado:

| mercado | 5m | 15m |
|---|---:|---:|
| BTC | $41.7k | $24.3k |
| ETH | $2.6k | $4.4k |
| SOL | $0.5k | $1.0k |
| XRP | $0.1k | $0.6k |

Solo BTC, y algo ETH, aguantan $100 por minuto. Los números de SOL/XRP no escalan, y ahí es donde más miente
el supuesto ask = mid + half_spread.

**Parámetros recomendados.** Son una hipótesis para validar con libros reales (paper o `replay`), no una prueba
de rentabilidad.

| parámetro | valor |
|---|---|
| K | media de Chainlink en los 60 s antes del inicio (= `priceToBeat`), nunca el spot del inicio |
| escala de la t | × 0.75 (mejor: reajustar c/ν con datos Binance + liquidación TWAP de Chainlink) |
| probabilidad | modelo corregido para decidir; el mercado como ancla; blend w = 0.3 solo como control |
| min_edge | **0.08** sobre ask real + fee (0.05 si se quiere más volumen, con menos margen) |
| rango de ask | **0.30–0.85**; nunca por debajo de 0.25 |
| τ | 5m: 60–240 s; 15m: solo 60–360 s |
| mercados | BTC 5m primero (liquidez), luego ETH 5m; BTC 15m no |

**Limitaciones.**

- El ask es mid + half_spread: no hay bid/ask ni profundidad histórica, y los $100 por señal y minuto se suponen
  sin impacto.
- Solo hay una muestra de precio por minuto.
- S y K salen de Binance, no de Chainlink.
- El desfase de 10 s está medido con pocos mercados.
- λ y w se han ajustado sobre estos mismos días.
- Solo hay 7 días fuera de muestra.
- El modelo se ajustó en BTC/Bitstamp y aquí se aplica sin reajustar a ETH/SOL/XRP.
<!--/CONCLUSIONES-->

## 0. Datos y método

- **Mercados**: Gamma `GET /events?slug=…&slug=…` (80 slugs por llamada): `outcomePrices`, `clobTokenIds`, `feeSchedule.rate`, `volumeNum`, `eventMetadata.priceToBeat/finalPrice`. 21 504 mercados, todos resueltos.
- **Precio de mercado**: CLOB `POST /batch-prices-history` (máx. 20 tokens/llamada, `fidelity=1`) del token Up. Para mercados cerrados **sí devuelve historia** (también `GET /prices-history?market=…&startTs&endTs&fidelity=1`): ~1 muestra/min del *midpoint* (medios ticks: 0.515, 0.9995…), con marca de tiempo irregular (10–40 s pasado el minuto). No hay bid/ask histórico: el ask se aproxima como mid + half_spread.
- **Spot**: Binance REST klines. 1m (desde 2 días antes, por los lags HAR de hasta 1440 min) → features como `paper._features()` (última vela de 1m **completada** en el instante de la muestra). 1s → S en el segundo exacto de cada muestra de Polymarket.
- **Variantes del modelo** (mismo HAR + t de `models/model.json`):
  - *modelo* = K = open de la vela 1m de Binance al inicio y S = Binance en la marca t del mid (lo pedido).
  - *modelo S−10s* = igual pero S = Binance en t−10 s. **La marca de `prices-history` llega ~10 s tarde** (sección 2), así que esta es la comparación con la misma información que el mid; *modelo* va con ventaja ficticia.
  - *K-TWAP* = K = media de Binance 1 s en [inicio−64 s, inicio−4 s), que es como se forma `priceToBeat` (tabla de base). *K-TWAP S−10s* = K-TWAP + S de t−10 s.
  - *reesc. S−10s* = K-TWAP S−10s con la escala de la t × λ (λ≈0.75). *blend S−10s* = blend de K-TWAP S−10s con el mercado. *blend (modelo S−10s)* = blend del modelo tal cual (K open) con el mercado.
  - Muestras de P&L: *muestra completa*; *2ª mitad* (w/λ de la 1ª); *cross-fit* (cada mitad con w/λ de la otra: todo fuera de muestra).
- **Observación** = (mercado, minuto) con 60 s < τ ≤ ventana − 60 s (15m: τ≈1–14 min; 5m: τ≈1–4 min). Sin TWAP de liquidación en el último minuto (excluido). `models/model.json` (ajustado en BTC/Bitstamp) se aplica tal cual a ETH/SOL/XRP.
- **Blend**: logit(p) = w·logit(modelo) + (1−w)·logit(mercado), w∈[0,1] por grupo, ajustado (log loss) en la 1ª mitad y evaluado en la 2ª. En tablas por τ/precio se usa *cross-fitting* (w de la mitad contraria) para que todas las filas sean fuera de muestra. **Reesc.** = modelo con la escala de la t × λ (λ<1 = menos volatilidad), ajustado igual.
- Log loss con p recortada a [0.001, 0.999]. IC90 = bootstrap por mercado (1000 remuestreos).

**Cobertura**

| grupo | mercados | resueltos | con precio | obs | obs/mercado | % Up |
|---|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,344 | 1,344 | 1,344 | 16,748 | 12.5 | 47.2% |
| eth 15m | 1,344 | 1,344 | 1,344 | 16,751 | 12.5 | 49.3% |
| sol 15m | 1,344 | 1,344 | 1,344 | 16,744 | 12.5 | 48.7% |
| xrp 15m | 1,344 | 1,344 | 1,344 | 16,749 | 12.5 | 48.2% |
| btc 5m | 4,032 | 4,032 | 4,013 | 11,557 | 2.9 | 48.5% |
| eth 5m | 4,032 | 4,032 | 4,013 | 11,557 | 2.9 | 49.0% |
| sol 5m | 4,032 | 4,032 | 4,013 | 11,560 | 2.9 | 49.6% |
| xrp 5m | 4,032 | 4,032 | 4,013 | 11,554 | 2.9 | 49.3% |

**Fee rate (`feeSchedule.rate`) por periodo** — BTC pasó de 0.01 a 0.05 durante la muestra

| grupo | fee rate | mercados | desde | hasta |
|---|---:|---:|---:|---:|
| btc 15m | 0.010 | 679 | 11-13 14:30 | 11-20 16:00 |
| btc 15m | 0.050 | 665 | 11-20 16:15 | 11-27 14:15 |
| eth 15m | 0.010 | 1,344 | 11-13 14:30 | 11-27 14:15 |
| sol 15m | 0.010 | 1,344 | 11-13 14:30 | 11-27 14:15 |
| xrp 15m | 0.010 | 1,344 | 11-13 14:30 | 11-27 14:15 |
| btc 5m | 0.010 | 2,037 | 11-13 14:30 | 11-20 16:10 |
| btc 5m | 0.050 | 1,995 | 11-20 16:15 | 11-27 14:25 |
| eth 5m | 0.010 | 4,032 | 11-13 14:30 | 11-27 14:25 |
| sol 5m | 0.010 | 4,032 | 11-13 14:30 | 11-27 14:25 |
| xrp 5m | 0.010 | 4,032 | 11-13 14:30 | 11-27 14:25 |

**Base Binance − Chainlink y regla de liquidación**. *σ Δbase*: desviación del cambio de (K_x − priceToBeat) entre strikes consecutivos de 5 min, en bp (menor = K_x replica mejor el priceToBeat). *proxy=oficial*: % de mercados en que el signo de Binance (final vs inicio) coincide con el resultado oficial.

| activo | n | σ Δbase spot (bp) | σ Δbase open 1m (bp) | σ Δbase media [-60,0) (bp) | σ Δbase media [-64,-4) (bp) | base open−ptb mediana $ | p5 $ | p95 $ | base mediana bp | proxy=oficial (spot/open) | proxy=oficial (TWAP) | final≥ptb = oficial |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| btc | 5,376 | 6.52 | 6.52 | 0.77 | 0.39 | +73.61 | +20.75 | +131.6 | 11.81 | 89.4% | 99.1% | 100.0% |
| eth | 5,376 | 7.85 | 7.85 | 0.87 | 0.41 | +2.076 | +0.3422 | +3.793 | 11.83 | 88.9% | 99.2% | 100.0% |
| sol | 5,376 | 8.60 | 8.65 | 1.01 | 0.50 | +0.08503 | +0.008172 | +0.1632 | 11.83 | 89.6% | 99.0% | 100.0% |
| xrp | 5,376 | 7.86 | 7.91 | 0.84 | 0.52 | +0.001138 | +0.0001358 | +0.002068 | 11.93 | 90.5% | 99.1% | 100.0% |

## 1. Calibración: mercado vs modelo vs blend

**Muestra completa**

| grupo | n | mercados | LL mercado | LL modelo | LL modelo S−10s | LL modelo K-TWAP | LL K-TWAP S−10s | Brier mercado | Brier modelo | Brier modelo K-TWAP | Brier K-TWAP S−10s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 16,748 | 1,344 | 0.4729 | 0.4828 | 0.4885 | 0.4729 | 0.4786 | 0.1593 | 0.1619 | 0.1578 | 0.1602 |
| eth 15m | 16,751 | 1,344 | 0.4730 | 0.4877 | 0.4928 | 0.4759 | 0.4812 | 0.1585 | 0.1630 | 0.1582 | 0.1604 |
| sol 15m | 16,744 | 1,344 | 0.4657 | 0.4794 | 0.4847 | 0.4704 | 0.4758 | 0.1557 | 0.1596 | 0.1558 | 0.1580 |
| xrp 15m | 16,749 | 1,344 | 0.4632 | 0.4712 | 0.4782 | 0.4633 | 0.4705 | 0.1548 | 0.1565 | 0.1533 | 0.1562 |
| btc 5m | 11,557 | 4,013 | 0.4489 | 0.4683 | 0.4840 | 0.4396 | 0.4562 | 0.1483 | 0.1547 | 0.1431 | 0.1498 |
| eth 5m | 11,557 | 4,013 | 0.4534 | 0.4754 | 0.4927 | 0.4454 | 0.4635 | 0.1501 | 0.1570 | 0.1448 | 0.1522 |
| sol 5m | 11,560 | 4,013 | 0.4484 | 0.4717 | 0.4881 | 0.4425 | 0.4595 | 0.1479 | 0.1550 | 0.1431 | 0.1502 |
| xrp 5m | 11,554 | 4,013 | 0.4479 | 0.4688 | 0.4831 | 0.4414 | 0.4567 | 0.1480 | 0.1541 | 0.1434 | 0.1496 |
| TODOS | 113,220 | 21,428 | 0.4609 | 0.4765 | 0.4864 | 0.4590 | 0.4693 | 0.1536 | 0.1582 | 0.1511 | 0.1553 |

**2ª mitad, fuera de muestra** (w, λ ajustados en la 1ª mitad)

| grupo | n | LL mercado | LL modelo | LL blend | w | LL modelo K-TWAP | LL blend K-TWAP | w K-TWAP | LL reesc. K-TWAP | λ K-TWAP | Brier mercado | Brier blend | Brier blend K-TWAP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 8,429 | 0.4788 | 0.4890 | 0.4775 | 0.32 | 0.4811 | 0.4770 | 0.60 | 0.4773 | 0.81 | 0.1619 | 0.1611 | 0.1604 |
| eth 15m | 8,432 | 0.4746 | 0.4926 | 0.4748 | 0.32 | 0.4819 | 0.4743 | 0.56 | 0.4731 | 0.76 | 0.1593 | 0.1591 | 0.1585 |
| sol 15m | 8,431 | 0.4627 | 0.4813 | 0.4631 | 0.38 | 0.4723 | 0.4632 | 0.54 | 0.4604 | 0.74 | 0.1545 | 0.1542 | 0.1540 |
| xrp 15m | 8,433 | 0.4640 | 0.4758 | 0.4625 | 0.46 | 0.4660 | 0.4610 | 0.58 | 0.4569 | 0.75 | 0.1556 | 0.1544 | 0.1537 |
| btc 5m | 5,821 | 0.4548 | 0.4715 | 0.4477 | 0.34 | 0.4483 | 0.4447 | 0.72 | 0.4392 | 0.72 | 0.1508 | 0.1477 | 0.1457 |
| eth 5m | 5,822 | 0.4545 | 0.4771 | 0.4495 | 0.34 | 0.4489 | 0.4448 | 0.70 | 0.4349 | 0.68 | 0.1505 | 0.1479 | 0.1453 |
| sol 5m | 5,823 | 0.4462 | 0.4686 | 0.4410 | 0.32 | 0.4441 | 0.4386 | 0.68 | 0.4263 | 0.65 | 0.1467 | 0.1441 | 0.1424 |
| xrp 5m | 5,820 | 0.4494 | 0.4654 | 0.4423 | 0.30 | 0.4449 | 0.4404 | 0.66 | 0.4320 | 0.68 | 0.1489 | 0.1454 | 0.1440 |
| TODOS | 57,011 | 0.4624 | 0.4789 | 0.4595 | 0.34 | 0.4636 | 0.4580 | 0.64 | 0.4531 | 0.73 | 0.1543 | 0.1528 | 0.1516 |

**2ª mitad, variante conservadora S−10s** (K-TWAP y S de Binance 10 s antes de la marca del mid)

| grupo | n | LL mercado | LL modelo S−10s (K open) | LL blend (K open S−10s) | w (K open S−10s) | LL modelo S−10s | LL blend S−10s | w S−10s | LL reesc. S−10s | λ S−10s | Brier mercado | Brier blend S−10s | Brier reesc. S−10s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 8,429 | 0.4788 | 0.4946 | 0.4789 | 0.08 | 0.4867 | 0.4796 | 0.32 | 0.4838 | 0.83 | 0.1619 | 0.1619 | 0.1630 |
| eth 15m | 8,432 | 0.4746 | 0.4980 | 0.4757 | 0.16 | 0.4874 | 0.4766 | 0.38 | 0.4800 | 0.78 | 0.1593 | 0.1598 | 0.1610 |
| sol 15m | 8,431 | 0.4627 | 0.4854 | 0.4635 | 0.20 | 0.4764 | 0.4639 | 0.30 | 0.4657 | 0.76 | 0.1545 | 0.1547 | 0.1553 |
| xrp 15m | 8,433 | 0.4640 | 0.4826 | 0.4646 | 0.28 | 0.4726 | 0.4640 | 0.28 | 0.4652 | 0.78 | 0.1556 | 0.1554 | 0.1556 |
| btc 5m | 5,821 | 0.4548 | 0.4850 | 0.4542 | 0.08 | 0.4631 | 0.4546 | 0.28 | 0.4569 | 0.77 | 0.1508 | 0.1506 | 0.1511 |
| eth 5m | 5,822 | 0.4545 | 0.4951 | 0.4548 | 0.10 | 0.4675 | 0.4552 | 0.26 | 0.4582 | 0.74 | 0.1505 | 0.1505 | 0.1513 |
| sol 5m | 5,823 | 0.4462 | 0.4861 | 0.4462 | 0.08 | 0.4617 | 0.4475 | 0.30 | 0.4485 | 0.70 | 0.1467 | 0.1469 | 0.1474 |
| xrp 5m | 5,820 | 0.4494 | 0.4792 | 0.4490 | 0.04 | 0.4601 | 0.4496 | 0.28 | 0.4504 | 0.73 | 0.1489 | 0.1486 | 0.1490 |
| TODOS | 57,011 | 0.4624 | 0.4886 | 0.4626 | 0.12 | 0.4736 | 0.4631 | 0.30 | 0.4654 | 0.76 | 0.1543 | 0.1544 | 0.1550 |

**Por τ (minutos restantes), todos los activos** (blend/reesc. con cross-fitting)

| grupo | n | mercados | LL mercado | LL modelo | LL modelo S−10s | LL blend (modelo S−10s) | LL modelo K-TWAP S−10s | LL reesc. S−10s | LL blend S−10s | Brier mercado | Brier modelo | Brier blend S−10s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m 1-3 | 10,447 | 5,368 | 0.2391 | 0.2654 | 0.2728 | 0.2396 | 0.2532 | 0.2425 | 0.2402 | 0.0744 | 0.0810 | 0.0744 |
| 15m 3-6 | 15,608 | 5,372 | 0.3753 | 0.3937 | 0.3999 | 0.3757 | 0.3889 | 0.3775 | 0.3761 | 0.1203 | 0.1250 | 0.1204 |
| 15m 6-10 | 20,590 | 5,372 | 0.5080 | 0.5149 | 0.5216 | 0.5081 | 0.5144 | 0.5090 | 0.5082 | 0.1694 | 0.1714 | 0.1695 |
| 15m 10-14 | 20,347 | 5,368 | 0.6185 | 0.6221 | 0.6257 | 0.6186 | 0.6200 | 0.6209 | 0.6184 | 0.2153 | 0.2166 | 0.2153 |
| 5m 1-3 | 31,037 | 16,000 | 0.3972 | 0.4223 | 0.4393 | 0.3971 | 0.4083 | 0.3982 | 0.3974 | 0.1288 | 0.1362 | 0.1286 |
| 5m 3-6 | 15,191 | 15,191 | 0.5568 | 0.5705 | 0.5845 | 0.5569 | 0.5625 | 0.5559 | 0.5566 | 0.1891 | 0.1940 | 0.1890 |

**Por τ, solo BTC**

| grupo | n | mercados | LL mercado | LL modelo | LL modelo S−10s | LL blend (modelo S−10s) | LL modelo K-TWAP S−10s | LL reesc. S−10s | LL blend S−10s | Brier mercado | Brier modelo | Brier blend S−10s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m 1-3 | 2,612 | 1,342 | 0.2407 | 0.2685 | 0.2762 | 0.2410 | 0.2549 | 0.2491 | 0.2422 | 0.0760 | 0.0825 | 0.0760 |
| 15m 3-6 | 3,901 | 1,343 | 0.3778 | 0.3937 | 0.3989 | 0.3779 | 0.3878 | 0.3810 | 0.3787 | 0.1216 | 0.1255 | 0.1217 |
| 15m 6-10 | 5,146 | 1,343 | 0.5110 | 0.5145 | 0.5226 | 0.5109 | 0.5152 | 0.5120 | 0.5111 | 0.1713 | 0.1723 | 0.1714 |
| 15m 10-14 | 5,089 | 1,342 | 0.6264 | 0.6292 | 0.6316 | 0.6263 | 0.6259 | 0.6276 | 0.6260 | 0.2187 | 0.2200 | 0.2186 |
| 5m 1-3 | 7,759 | 4,000 | 0.3959 | 0.4176 | 0.4350 | 0.3954 | 0.4043 | 0.3972 | 0.3954 | 0.1283 | 0.1351 | 0.1279 |
| 5m 3-6 | 3,798 | 3,798 | 0.5571 | 0.5718 | 0.5840 | 0.5572 | 0.5623 | 0.5580 | 0.5565 | 0.1891 | 0.1949 | 0.1889 |

**Por precio de mercado (mid del token Up), todos los activos**

| grupo | n | mercados | LL mercado | LL modelo | LL modelo S−10s | LL blend (modelo S−10s) | LL modelo K-TWAP S−10s | LL reesc. S−10s | LL blend S−10s | Brier mercado | Brier modelo | Brier blend S−10s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m 0-0.15 | 12,206 | 2,552 | 0.2028 | 0.2259 | 0.2273 | 0.2033 | 0.2174 | 0.2061 | 0.2036 | 0.0536 | 0.0591 | 0.0537 |
| 15m 0.15-0.3 | 9,209 | 3,114 | 0.5313 | 0.5467 | 0.5525 | 0.5312 | 0.5383 | 0.5328 | 0.5312 | 0.1740 | 0.1807 | 0.1740 |
| 15m 0.3-0.7 | 26,032 | 4,875 | 0.6722 | 0.6735 | 0.6821 | 0.6721 | 0.6716 | 0.6722 | 0.6720 | 0.2397 | 0.2401 | 0.2396 |
| 15m 0.7-0.85 | 8,107 | 2,877 | 0.5483 | 0.5508 | 0.5586 | 0.5486 | 0.5536 | 0.5505 | 0.5490 | 0.1817 | 0.1830 | 0.1819 |
| 15m 0.85-1 | 11,438 | 2,371 | 0.1825 | 0.2086 | 0.2113 | 0.1833 | 0.2047 | 0.1883 | 0.1840 | 0.0485 | 0.0538 | 0.0487 |
| 5m 0-0.15 | 9,060 | 5,374 | 0.1948 | 0.2407 | 0.2447 | 0.1953 | 0.2154 | 0.1958 | 0.1961 | 0.0499 | 0.0630 | 0.0501 |
| 5m 0.15-0.3 | 6,717 | 5,220 | 0.5276 | 0.5484 | 0.5647 | 0.5272 | 0.5350 | 0.5310 | 0.5274 | 0.1724 | 0.1824 | 0.1724 |
| 5m 0.3-0.7 | 16,196 | 10,012 | 0.6693 | 0.6643 | 0.6913 | 0.6686 | 0.6672 | 0.6685 | 0.6683 | 0.2383 | 0.2353 | 0.2377 |
| 5m 0.7-0.85 | 5,967 | 4,753 | 0.5096 | 0.5392 | 0.5572 | 0.5103 | 0.5182 | 0.5069 | 0.5096 | 0.1646 | 0.1784 | 0.1646 |
| 5m 0.85-1 | 8,288 | 4,883 | 0.1926 | 0.2333 | 0.2390 | 0.1929 | 0.2140 | 0.1942 | 0.1940 | 0.0503 | 0.0607 | 0.0505 |

**Calibración del favorito del mercado** (lado con mid ≥ 0.5): probabilidad media asignada y frecuencia real con la que gana

| ventana | precio favorito | n | mercado | modelo | modelo S−10s | K-TWAP S−10s | reesc. S−10s | blend S−10s | realizado | ±1 SE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | 0.5-0.6 | 13,140 | 0.549 | 0.534 | 0.535 | 0.538 | 0.549 | 0.547 | 0.542 | 0.008 |
| 15m | 0.6-0.7 | 12,722 | 0.648 | 0.608 | 0.608 | 0.616 | 0.649 | 0.643 | 0.636 | 0.007 |
| 15m | 0.7-0.8 | 11,912 | 0.748 | 0.685 | 0.686 | 0.698 | 0.748 | 0.740 | 0.737 | 0.006 |
| 15m | 0.8-0.9 | 10,800 | 0.849 | 0.770 | 0.773 | 0.787 | 0.843 | 0.839 | 0.845 | 0.005 |
| 15m | 0.9-0.95 | 5,815 | 0.925 | 0.846 | 0.850 | 0.862 | 0.912 | 0.916 | 0.919 | 0.005 |
| 15m | 0.95-1 | 12,603 | 0.983 | 0.939 | 0.941 | 0.948 | 0.972 | 0.979 | 0.985 | 0.002 |
| 5m | 0.5-0.6 | 7,956 | 0.549 | 0.528 | 0.527 | 0.537 | 0.551 | 0.547 | 0.554 | 0.006 |
| 5m | 0.6-0.7 | 8,133 | 0.649 | 0.595 | 0.597 | 0.616 | 0.656 | 0.643 | 0.638 | 0.006 |
| 5m | 0.7-0.8 | 8,251 | 0.749 | 0.661 | 0.666 | 0.699 | 0.758 | 0.741 | 0.750 | 0.005 |
| 5m | 0.8-0.9 | 8,916 | 0.849 | 0.746 | 0.751 | 0.791 | 0.856 | 0.841 | 0.861 | 0.004 |
| 5m | 0.9-0.95 | 4,682 | 0.924 | 0.824 | 0.828 | 0.866 | 0.922 | 0.916 | 0.932 | 0.004 |
| 5m | 0.95-1 | 8,290 | 0.979 | 0.916 | 0.920 | 0.941 | 0.971 | 0.975 | 0.983 | 0.002 |

## 2. ¿Quién acierta cuando discrepan?

Cubetas de P_Up(modelo) − P_Up(mercado); *realizado* = frecuencia real de Up. **Modelo (K = open 1m)**:

| ventana | modelo − mercado | n | mercado | modelo | realizado | LL mercado | LL modelo |
|---|---:|---:|---:|---:|---:|---:|---:|
| 15m | <-0.15 | 2,802 | 0.737 | 0.526 | 0.647 | 0.600 | 0.619 |
| 15m | -0.15..-0.08 | 7,599 | 0.725 | 0.617 | 0.680 | 0.531 | 0.541 |
| 15m | -0.08..-0.04 | 9,116 | 0.705 | 0.646 | 0.692 | 0.462 | 0.475 |
| 15m | -0.04..-0.02 | 5,812 | 0.683 | 0.654 | 0.681 | 0.425 | 0.433 |
| 15m | -0.02..0.02 | 13,829 | 0.488 | 0.488 | 0.488 | 0.380 | 0.383 |
| 15m | 0.02..0.04 | 6,103 | 0.309 | 0.338 | 0.309 | 0.448 | 0.452 |
| 15m | 0.04..0.08 | 9,785 | 0.290 | 0.349 | 0.302 | 0.478 | 0.486 |
| 15m | 0.08..0.15 | 8,670 | 0.273 | 0.382 | 0.296 | 0.514 | 0.535 |
| 15m | >0.15 | 3,276 | 0.262 | 0.473 | 0.332 | 0.572 | 0.618 |
| 5m | <-0.15 | 5,493 | 0.709 | 0.465 | 0.622 | 0.587 | 0.629 |
| 5m | -0.15..-0.08 | 5,519 | 0.686 | 0.574 | 0.668 | 0.454 | 0.485 |
| 5m | -0.08..-0.04 | 4,992 | 0.674 | 0.615 | 0.664 | 0.415 | 0.429 |
| 5m | -0.04..-0.02 | 3,063 | 0.676 | 0.646 | 0.663 | 0.364 | 0.371 |
| 5m | -0.02..0.02 | 6,614 | 0.489 | 0.489 | 0.498 | 0.334 | 0.336 |
| 5m | 0.02..0.04 | 3,105 | 0.314 | 0.344 | 0.329 | 0.361 | 0.367 |
| 5m | 0.04..0.08 | 5,202 | 0.309 | 0.368 | 0.320 | 0.402 | 0.416 |
| 5m | 0.08..0.15 | 6,000 | 0.302 | 0.414 | 0.339 | 0.476 | 0.496 |
| 5m | >0.15 | 6,240 | 0.278 | 0.517 | 0.364 | 0.577 | 0.619 |

**Modelo S−10s (K open, S de 10 s antes: misma información que el mid)**:

| ventana | modelo − mercado | n | mercado | modelo | realizado | LL mercado | LL modelo |
|---|---:|---:|---:|---:|---:|---:|---:|
| 15m | <-0.15 | 1,844 | 0.754 | 0.549 | 0.734 | 0.536 | 0.634 |
| 15m | -0.15..-0.08 | 7,327 | 0.749 | 0.642 | 0.717 | 0.516 | 0.533 |
| 15m | -0.08..-0.04 | 9,547 | 0.726 | 0.667 | 0.724 | 0.469 | 0.484 |
| 15m | -0.04..-0.02 | 6,345 | 0.695 | 0.665 | 0.697 | 0.445 | 0.453 |
| 15m | -0.02..0.02 | 14,374 | 0.488 | 0.488 | 0.487 | 0.415 | 0.417 |
| 15m | 0.02..0.04 | 6,599 | 0.298 | 0.328 | 0.304 | 0.468 | 0.470 |
| 15m | 0.04..0.08 | 10,588 | 0.272 | 0.331 | 0.272 | 0.482 | 0.495 |
| 15m | 0.08..0.15 | 8,184 | 0.249 | 0.355 | 0.255 | 0.496 | 0.526 |
| 15m | >0.15 | 2,184 | 0.256 | 0.463 | 0.267 | 0.514 | 0.623 |
| 5m | <-0.15 | 4,389 | 0.724 | 0.496 | 0.702 | 0.532 | 0.644 |
| 5m | -0.15..-0.08 | 5,804 | 0.712 | 0.601 | 0.708 | 0.475 | 0.512 |
| 5m | -0.08..-0.04 | 5,338 | 0.705 | 0.646 | 0.719 | 0.417 | 0.440 |
| 5m | -0.04..-0.02 | 3,318 | 0.690 | 0.660 | 0.687 | 0.390 | 0.398 |
| 5m | -0.02..0.02 | 6,869 | 0.491 | 0.491 | 0.501 | 0.391 | 0.394 |
| 5m | 0.02..0.04 | 3,419 | 0.299 | 0.329 | 0.294 | 0.380 | 0.389 |
| 5m | 0.04..0.08 | 5,802 | 0.287 | 0.346 | 0.289 | 0.432 | 0.447 |
| 5m | 0.08..0.15 | 6,412 | 0.276 | 0.387 | 0.299 | 0.488 | 0.515 |
| 5m | >0.15 | 4,877 | 0.263 | 0.490 | 0.282 | 0.524 | 0.638 |

**Modelo K-TWAP S−10s** (comparación con la misma información que el mid):

| ventana | modelo − mercado | n | mercado | modelo | realizado | LL mercado | LL modelo |
|---|---:|---:|---:|---:|---:|---:|---:|
| 15m | <-0.15 | 143 | 0.752 | 0.570 | 0.755 | 0.493 | 0.575 |
| 15m | -0.15..-0.08 | 4,406 | 0.823 | 0.724 | 0.811 | 0.424 | 0.453 |
| 15m | -0.08..-0.04 | 11,326 | 0.781 | 0.723 | 0.759 | 0.472 | 0.479 |
| 15m | -0.04..-0.02 | 7,913 | 0.710 | 0.680 | 0.697 | 0.478 | 0.483 |
| 15m | -0.02..0.02 | 18,035 | 0.482 | 0.482 | 0.479 | 0.475 | 0.476 |
| 15m | 0.02..0.04 | 8,656 | 0.275 | 0.305 | 0.282 | 0.483 | 0.486 |
| 15m | 0.04..0.08 | 12,229 | 0.213 | 0.271 | 0.224 | 0.460 | 0.471 |
| 15m | 0.08..0.15 | 4,129 | 0.182 | 0.281 | 0.197 | 0.452 | 0.473 |
| 15m | >0.15 | 155 | 0.239 | 0.424 | 0.368 | 0.640 | 0.602 |
| 5m | <-0.15 | 422 | 0.705 | 0.512 | 0.597 | 0.663 | 0.640 |
| 5m | -0.15..-0.08 | 3,649 | 0.778 | 0.676 | 0.753 | 0.481 | 0.500 |
| 5m | -0.08..-0.04 | 7,895 | 0.768 | 0.710 | 0.767 | 0.431 | 0.446 |
| 5m | -0.04..-0.02 | 5,118 | 0.718 | 0.689 | 0.727 | 0.422 | 0.431 |
| 5m | -0.02..0.02 | 10,568 | 0.485 | 0.485 | 0.492 | 0.454 | 0.457 |
| 5m | 0.02..0.04 | 5,545 | 0.269 | 0.299 | 0.273 | 0.424 | 0.429 |
| 5m | 0.04..0.08 | 8,722 | 0.228 | 0.287 | 0.240 | 0.449 | 0.460 |
| 5m | 0.08..0.15 | 3,908 | 0.222 | 0.324 | 0.246 | 0.474 | 0.495 |
| 5m | >0.15 | 401 | 0.300 | 0.493 | 0.449 | 0.661 | 0.603 |

**Confianza en el lado ITM** (modelo − mercado para el lado en dinero; < 0 = el modelo es menos optimista que el mercado con el lado ITM)

| ventana | tau (min) | n | modelo−mercado lado ITM (mediana) | % modelo menos seguro | K-TWAP: mediana | K-TWAP: % menos seguro | sd modelo % (mediana) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 15m | 1-3 | 10,447 | -0.025 | 83.2% | -0.025 | 85.4% | 0.157 |
| 15m | 3-6 | 15,608 | -0.047 | 81.1% | -0.044 | 84.0% | 0.250 |
| 15m | 6-10 | 20,590 | -0.045 | 76.0% | -0.039 | 77.5% | 0.338 |
| 15m | 10-14 | 20,347 | -0.031 | 67.8% | -0.020 | 65.9% | 0.411 |
| 5m | 1-3 | 31,037 | -0.043 | 72.4% | -0.030 | 72.2% | 0.158 |
| 5m | 3-6 | 15,191 | -0.045 | 65.1% | -0.021 | 60.6% | 0.221 |

**Sensibilidad al instante de S** (S de Binance desplazado respecto a la marca de tiempo de Polymarket). La correlación modelo–mercado es máxima con S ~10 s *anterior*: el mid sellado en t refleja la información de ~t−10 s. Con S(t) el modelo juega con ~10 s de ventaja ficticia (por eso su LL mejora con S posterior).

| S en t_muestra + (s) | LL modelo | corr(logit modelo, logit mercado) | |modelo − mercado| medio |
|---|---:|---:|---:|
| -10 | 0.4864 | 0.9543 | 0.0758 |
| -5 | 0.4811 | 0.9473 | 0.0800 |
| +0 | 0.4765 | 0.9387 | 0.0849 |
| +5 | 0.4714 | 0.9307 | 0.0893 |

**Comprobación con el libro en vivo** (ticks del simulador, `runs/paper_*/ticks.csv`, mid = (ask_up + 1 − ask_dn)/2 cada 5 s; 7 mercados BTC 15m, 86 muestras de price-history). El valor que `prices-history` sella en t coincide con el libro real de t-8 s: **la marca de tiempo llega ~10 s tarde**. Comparar el mid de t con Binance de t da al modelo ~10 s de ventaja ficticia; por eso las variantes *S−10s* son la comparación honesta.

| d (s) | |ph(t) − mid_vivo(t+d)| medio | mediana | n |
|---|---:|---:|---:|
| -30 | 0.0336 | 0.0100 | 82 |
| -26 | 0.0277 | 0.0100 | 82 |
| -22 | 0.0262 | 0.0100 | 81 |
| -18 | 0.0212 | 0.0100 | 82 |
| -14 | 0.0129 | 0.0000 | 85 |
| -10 | 0.0125 | 0.0000 | 86 |
| -6 | 0.0153 | 0.0050 | 86 |
| -2 | 0.0225 | 0.0100 | 85 |
| +2 | 0.0288 | 0.0100 | 83 |
| +6 | 0.0359 | 0.0200 | 82 |
| +10 | 0.0392 | 0.0100 | 81 |

## 3. P&L simulado de la regla value

Compra el lado X si P(X) − (ask + rate·ask·(1−ask)) ≥ min_edge, ask = mid + half_spread (mid Down = 1 − mid Up), fee rate del propio mercado, $100 por señal y minuto, a vencimiento. Rango *todo* = ask en [0.03, 0.97] (límites del bot). Celdas: P&L por $ apostado (nº operaciones). Columnas hsX eY = half_spread X, min_edge Y.


### modelo (muestra completa)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +3.3% (10208) | +5.6% (8850) | +10.1% (6472) | +19.9% (3876) | +1.5% (9513) | +3.2% (8267) | +8.1% (5933) | +16.8% (3540) |
| eth 15m | +3.9% (11349) | +5.3% (10172) | +7.3% (7853) | +12.5% (4898) | +1.4% (10768) | +2.4% (9638) | +4.0% (7293) | +9.6% (4511) |
| sol 15m | +4.1% (11677) | +5.8% (10595) | +9.4% (8303) | +15.1% (5320) | +2.0% (11289) | +3.0% (10161) | +8.5% (7831) | +12.1% (4981) |
| xrp 15m | +7.9% (11529) | +9.9% (10363) | +13.5% (8095) | +20.2% (5089) | +4.5% (11128) | +6.5% (9954) | +10.5% (7703) | +18.3% (4703) |
| btc 5m | +5.1% (8386) | +6.3% (7751) | +9.4% (6538) | +16.1% (5019) | +3.4% (8081) | +4.2% (7452) | +7.3% (6254) | +14.8% (4772) |
| eth 5m | +4.3% (8806) | +5.3% (8184) | +8.8% (6924) | +15.4% (5292) | +1.9% (8503) | +3.4% (7847) | +6.9% (6640) | +13.1% (5057) |
| sol 5m | +2.4% (8717) | +3.2% (8150) | +6.5% (7018) | +14.5% (5388) | +1.3% (8503) | +2.8% (7928) | +6.0% (6783) | +13.1% (5178) |
| xrp 5m | +6.6% (8783) | +8.1% (8141) | +10.9% (6978) | +17.1% (5341) | +3.3% (8638) | +4.1% (8007) | +8.3% (6780) | +14.3% (5183) |
| TODOS | +4.7% (79455) | +6.3% (72206) | +9.5% (58181) | +16.2% (40223) | +2.4% (76423) | +3.7% (69254) | +7.5% (55217) | +13.9% (37925) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +3.8% (5798) | +4.6% (5020) | +7.7% (3682) | +13.1% (2213) | +3.3% (5343) | +3.1% (4652) | +7.7% (3360) | +13.0% (1988) |
| eth 15m | +6.3% (6129) | +8.2% (5422) | +11.0% (4065) | +14.0% (2468) | +6.2% (5745) | +7.6% (5076) | +8.9% (3763) | +12.2% (2268) |
| sol 15m | +8.3% (6105) | +9.9% (5396) | +12.9% (4059) | +15.3% (2477) | +7.6% (5809) | +8.9% (5131) | +12.1% (3805) | +14.1% (2329) |
| xrp 15m | +9.2% (5916) | +11.0% (5234) | +14.3% (3954) | +17.7% (2409) | +9.0% (5627) | +10.5% (4964) | +13.7% (3748) | +18.5% (2243) |
| btc 5m | +12.3% (4320) | +12.8% (4052) | +15.0% (3512) | +17.5% (2777) | +12.1% (4182) | +12.2% (3919) | +14.3% (3358) | +17.5% (2637) |
| eth 5m | +12.6% (4525) | +13.3% (4236) | +15.4% (3630) | +18.5% (2812) | +11.7% (4355) | +12.7% (4049) | +14.6% (3465) | +17.5% (2700) |
| sol 5m | +12.7% (4354) | +12.6% (4061) | +14.9% (3516) | +18.4% (2704) | +11.0% (4242) | +11.8% (3961) | +13.5% (3414) | +17.5% (2615) |
| xrp 5m | +13.4% (4328) | +13.6% (4033) | +15.0% (3509) | +18.2% (2730) | +12.4% (4199) | +12.1% (3943) | +13.8% (3391) | +18.2% (2648) |
| TODOS | +9.4% (41475) | +10.5% (37454) | +13.2% (29927) | +16.7% (20590) | +8.8% (39502) | +9.7% (35695) | +12.3% (28304) | +16.2% (19428) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +0.5% (2455) | +1.2% (2020) | +1.7% (1330) | +4.1% (721) | +0.3% (2226) | -0.7% (1851) | +1.6% (1199) | +3.8% (636) |
| eth 15m | +2.6% (2047) | +4.5% (1688) | +5.0% (1125) | +4.4% (594) | +2.9% (1860) | +3.6% (1544) | +4.7% (1013) | +2.7% (552) |
| sol 15m | +7.2% (1852) | +8.4% (1502) | +8.5% (973) | +13.8% (480) | +6.8% (1707) | +7.0% (1415) | +9.6% (890) | +13.9% (457) |
| xrp 15m | +9.6% (1918) | +11.3% (1562) | +13.9% (1029) | +10.8% (540) | +9.8% (1783) | +11.5% (1436) | +13.0% (965) | +12.9% (499) |
| btc 5m | +11.8% (2228) | +12.0% (2001) | +13.3% (1584) | +14.9% (1103) | +11.3% (2126) | +12.0% (1900) | +12.8% (1493) | +15.4% (1035) |
| eth 5m | +11.6% (2083) | +12.2% (1878) | +13.9% (1484) | +16.5% (1003) | +10.8% (1994) | +12.0% (1779) | +12.5% (1393) | +15.9% (946) |
| sol 5m | +13.9% (1989) | +14.0% (1782) | +16.8% (1416) | +19.3% (942) | +13.1% (1902) | +14.4% (1722) | +16.3% (1355) | +19.5% (897) |
| xrp 5m | +13.7% (2034) | +13.7% (1779) | +14.6% (1414) | +15.8% (953) | +13.6% (1937) | +13.2% (1717) | +13.7% (1346) | +17.7% (912) |
| TODOS | +8.7% (16606) | +9.6% (14212) | +11.3% (10355) | +13.3% (6336) | +8.5% (15535) | +9.2% (13364) | +10.8% (9654) | +13.7% (5934) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 8,267 | 1,320 | +26,680 | +3.2% | [-5, +11] | 35.2% | +45.0% | 0.305 |
| eth 15m | 9,638 | 1,341 | +23,233 | +2.4% | [-5, +11] | 32.0% | +54.8% | 0.275 |
| sol 15m | 10,161 | 1,335 | +29,986 | +3.0% | [-5, +12] | 30.7% | +59.9% | 0.260 |
| xrp 15m | 9,954 | 1,336 | +65,091 | +6.5% | [-2, +15] | 31.6% | +59.4% | 0.255 |
| btc 5m | 7,452 | 3,648 | +31,367 | +4.2% | [-1, +9] | 38.1% | +71.9% | 0.305 |
| eth 5m | 7,847 | 3,706 | +27,010 | +3.4% | [-1, +8] | 36.4% | +75.8% | 0.290 |
| sol 5m | 7,928 | 3,764 | +22,572 | +2.8% | [-2, +8] | 35.2% | +78.1% | 0.275 |
| xrp 5m | 8,007 | 3,732 | +32,955 | +4.1% | [-1, +9] | 34.8% | +82.6% | 0.270 |
| TODOS | 69,254 | 20,182 | +258,893 | +3.7% | [+1, +6] | 34.0% | +65.1% | 0.275 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 4,652 | 1,170 | +14,373 | +3.1% | [-3, +9] | 46.1% | +22.0% | 0.425 |
| eth 15m | 5,076 | 1,202 | +38,536 | +7.6% | [+2, +13] | 45.8% | +23.1% | 0.405 |
| sol 15m | 5,131 | 1,216 | +45,620 | +8.9% | [+3, +15] | 45.6% | +23.6% | 0.395 |
| xrp 15m | 4,964 | 1,192 | +52,124 | +10.5% | [+4, +17] | 46.6% | +23.7% | 0.395 |
| btc 5m | 3,919 | 2,468 | +47,835 | +12.2% | [+9, +16] | 52.1% | +33.7% | 0.435 |
| eth 5m | 4,049 | 2,530 | +51,571 | +12.7% | [+9, +16] | 51.5% | +33.5% | 0.435 |
| sol 5m | 3,961 | 2,538 | +46,743 | +11.8% | [+8, +16] | 50.9% | +33.4% | 0.435 |
| xrp 5m | 3,943 | 2,511 | +47,705 | +12.1% | [+8, +16] | 51.0% | +34.2% | 0.435 |
| TODOS | 35,695 | 14,827 | +344,508 | +9.7% | [+8, +11] | 48.4% | +27.8% | 0.415 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,851 | 793 | -1,249 | -0.7% | [-6, +4] | 64.4% | +12.5% | 0.615 |
| eth 15m | 1,544 | 734 | +5,555 | +3.6% | [-2, +9] | 64.4% | +12.9% | 0.595 |
| sol 15m | 1,415 | 702 | +9,947 | +7.0% | [+1, +13] | 66.1% | +12.5% | 0.595 |
| xrp 15m | 1,436 | 710 | +16,576 | +11.5% | [+6, +17] | 69.2% | +12.8% | 0.595 |
| btc 5m | 1,900 | 1,445 | +22,729 | +12.0% | [+9, +15] | 73.9% | +16.5% | 0.635 |
| eth 5m | 1,779 | 1,379 | +21,392 | +12.0% | [+9, +15] | 73.1% | +16.9% | 0.635 |
| sol 5m | 1,722 | 1,350 | +24,733 | +14.4% | [+11, +17] | 73.7% | +16.7% | 0.625 |
| xrp 5m | 1,717 | 1,354 | +22,661 | +13.2% | [+10, +17] | 73.2% | +16.8% | 0.635 |
| TODOS | 13,364 | 8,467 | +122,345 | +9.2% | [+8, +11] | 69.9% | +14.8% | 0.615 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.03-0.15 | 1,858 | -5,920 | -3.2% | [-27, +20] | 8.9% | +106.0% | +2.8% | -9.6% |
| 15m | BTC | 0.15-0.3 | 2,143 | +23,035 | +10.7% | [-1, +23] | 25.4% | +44.9% | +13.3% | +8.2% |
| 15m | BTC | 0.3-0.5 | 2,414 | +10,810 | +4.5% | [-3, +12] | 41.9% | +23.2% | +3.7% | +5.2% |
| 15m | BTC | 0.5-0.7 | 1,337 | -2,734 | -2.0% | [-9, +4] | 58.0% | +14.1% | -0.9% | -3.4% |
| 15m | BTC | 0.7-0.85 | 435 | +1,069 | +2.5% | [-4, +8] | 78.6% | +8.7% | +1.0% | +4.7% |
| 15m | BTC | 0.85-0.97 | 80 | +420 | +5.3% | [-0, +10] | 93.8% | +5.4% | +6.1% | +3.7% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 8,232 | -65,203 | -7.9% | [-20, +4] | 8.2% | +128.1% | +0.3% | -16.2% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 8,608 | +65,335 | +7.6% | [+2, +14] | 24.2% | +48.0% | +15.1% | -0.1% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 8,518 | +86,099 | +10.1% | [+6, +14] | 43.0% | +23.9% | +14.0% | +6.5% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 3,503 | +25,668 | +7.3% | [+4, +11] | 62.3% | +13.8% | +7.5% | +7.2% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 778 | +5,951 | +7.6% | [+4, +11] | 81.6% | +9.0% | +7.2% | +8.2% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 114 | +460 | +4.0% | [-3, +10] | 91.2% | +5.8% | +2.5% | +6.4% |
| 5m | BTC | 0.03-0.15 | 1,860 | -19,340 | -10.4% | [-24, +4] | 8.6% | +162.4% | -12.7% | -8.1% |
| 5m | BTC | 0.15-0.3 | 1,823 | +1,371 | +0.8% | [-8, +10] | 23.0% | +71.1% | -3.5% | +4.9% |
| 5m | BTC | 0.3-0.5 | 1,867 | +26,597 | +14.2% | [+9, +20] | 45.6% | +38.9% | +13.9% | +14.6% |
| 5m | BTC | 0.5-0.7 | 1,265 | +16,876 | +13.3% | [+9, +18] | 67.5% | +19.8% | +12.7% | +14.0% |
| 5m | BTC | 0.7-0.85 | 518 | +4,566 | +8.8% | [+5, +12] | 84.0% | +10.7% | +9.7% | +7.6% |
| 5m | BTC | 0.85-0.97 | 119 | +1,295 | +10.9% | [+8, +13] | 98.3% | +5.8% | +9.7% | +13.5% |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 6,515 | -109,617 | -16.8% | [-24, -10] | 7.5% | +171.7% | -11.5% | -22.5% |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 6,148 | +33,037 | +5.4% | [+0, +10] | 23.4% | +72.5% | +6.6% | +4.2% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 5,901 | +90,331 | +15.3% | [+12, +18] | 45.5% | +37.8% | +13.6% | +16.9% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 3,596 | +53,292 | +14.8% | [+12, +17] | 67.7% | +19.9% | +13.3% | +16.2% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 1,346 | +13,541 | +10.1% | [+8, +12] | 84.1% | +10.8% | +7.5% | +12.7% |
| 5m | ETH/SOL/XRP | 0.85-0.97 | 276 | +1,954 | +7.1% | [+4, +9] | 94.6% | +5.8% | +7.2% | +6.9% |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 958 | -5,429 | -5.7% | [-20, +12] | 31.5% | +87.3% | +4.1% | -14.9% |
| 15m | BTC | 3-6 | 2,000 | +80 | +0.0% | [-12, +13] | 30.2% | +60.3% | +0.4% | -0.4% |
| 15m | BTC | 6-10 | 2,797 | +18,737 | +6.7% | [-3, +18] | 34.8% | +39.1% | +7.8% | +5.5% |
| 15m | BTC | 10-14 | 2,512 | +13,292 | +5.3% | [-2, +13] | 41.2% | +23.3% | +5.7% | +4.8% |
| 15m | ETH/SOL/XRP | 1-3 | 3,255 | +9,850 | +3.0% | [-6, +13] | 28.2% | +112.9% | +17.1% | -9.4% |
| 15m | ETH/SOL/XRP | 3-6 | 7,128 | -4,906 | -0.7% | [-7, +6] | 25.6% | +80.4% | +4.8% | -5.9% |
| 15m | ETH/SOL/XRP | 6-10 | 10,134 | +57,699 | +5.7% | [+0, +12] | 30.1% | +51.4% | +10.2% | +1.2% |
| 15m | ETH/SOL/XRP | 10-14 | 9,236 | +55,666 | +6.0% | [+2, +10] | 38.5% | +28.8% | +9.7% | +2.1% |
| 5m | BTC | 1-3 | 4,698 | +26,234 | +5.6% | [-1, +11] | 36.8% | +85.9% | +4.9% | +6.3% |
| 5m | BTC | 3-6 | 2,754 | +5,133 | +1.9% | [-3, +7] | 40.2% | +48.0% | -1.1% | +5.1% |
| 5m | ETH/SOL/XRP | 1-3 | 15,268 | +52,603 | +3.4% | [-0, +7] | 33.7% | +93.4% | +5.9% | +1.0% |
| 5m | ETH/SOL/XRP | 3-6 | 8,514 | +29,934 | +3.5% | [+0, +7] | 38.6% | +52.7% | +1.3% | +5.7% |

### modelo S−10s (muestra completa)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -3.3% (9714) | -2.0% (8222) | -1.3% (5717) | +6.3% (3027) | -5.3% (8987) | -5.8% (7580) | -2.4% (5164) | +4.6% (2711) |
| eth 15m | -0.9% (11182) | -1.1% (9806) | -1.1% (7277) | -0.4% (4099) | -4.2% (10588) | -4.4% (9234) | -5.5% (6689) | -4.0% (3692) |
| sol 15m | -0.7% (11617) | -0.2% (10370) | +1.9% (7980) | +1.6% (4779) | -3.6% (11165) | -2.4% (9929) | -0.4% (7519) | -0.2% (4326) |
| xrp 15m | +1.4% (11404) | +1.6% (10152) | +6.0% (7740) | +11.3% (4481) | -2.3% (10994) | -1.7% (9722) | +3.6% (7247) | +8.8% (4069) |
| btc 5m | -4.3% (8202) | -3.4% (7500) | -2.6% (6197) | +3.3% (4520) | -7.0% (7868) | -5.7% (7174) | -4.4% (5895) | +1.6% (4269) |
| eth 5m | -5.8% (8678) | -4.7% (7954) | -1.8% (6607) | +0.1% (4865) | -8.0% (8329) | -7.4% (7620) | -4.5% (6306) | -2.7% (4603) |
| sol 5m | -7.4% (8676) | -7.1% (8032) | -4.6% (6791) | -3.0% (5014) | -8.7% (8433) | -8.0% (7790) | -6.9% (6510) | -5.6% (4785) |
| xrp 5m | -4.5% (8675) | -3.5% (7963) | -2.2% (6643) | +2.1% (4912) | -8.0% (8506) | -7.0% (7801) | -4.6% (6410) | -0.8% (4715) |
| TODOS | -2.9% (78148) | -2.3% (69999) | -0.5% (54952) | +2.4% (35697) | -5.6% (74870) | -5.1% (66850) | -3.0% (51740) | -0.1% (33170) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -3.7% (5327) | -3.0% (4452) | -0.6% (3099) | +5.9% (1622) | -4.6% (4863) | -3.7% (4079) | -1.0% (2773) | +4.5% (1441) |
| eth 15m | +2.0% (5856) | +1.2% (4979) | +1.5% (3521) | +3.0% (1871) | +0.3% (5428) | +0.2% (4611) | +0.5% (3196) | +0.1% (1661) |
| sol 15m | +4.1% (5887) | +3.3% (5073) | +4.0% (3651) | +5.0% (2043) | +2.5% (5567) | +2.4% (4784) | +3.5% (3409) | +2.5% (1869) |
| xrp 15m | +2.4% (5687) | +3.4% (4897) | +5.4% (3501) | +10.7% (1908) | +1.5% (5371) | +2.2% (4620) | +5.5% (3248) | +11.7% (1777) |
| btc 5m | +1.7% (4137) | +1.5% (3816) | +2.2% (3191) | +2.7% (2386) | +0.5% (3974) | +1.0% (3657) | +1.9% (3033) | +2.3% (2270) |
| eth 5m | +1.8% (4360) | +2.0% (3986) | +3.6% (3326) | +4.5% (2439) | +0.8% (4160) | +0.6% (3827) | +2.8% (3178) | +3.3% (2312) |
| sol 5m | +0.5% (4227) | +0.6% (3877) | +2.0% (3247) | +4.8% (2361) | -0.7% (4093) | -0.3% (3771) | +0.6% (3119) | +3.1% (2272) |
| xrp 5m | +2.6% (4177) | +2.5% (3813) | +4.2% (3161) | +5.5% (2347) | +1.3% (4023) | +1.3% (3698) | +2.9% (3048) | +4.2% (2259) |
| TODOS | +1.4% (39658) | +1.5% (34893) | +2.8% (26697) | +5.1% (16977) | +0.2% (37479) | +0.5% (33047) | +2.2% (25004) | +3.9% (15861) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -6.8% (1955) | -7.1% (1530) | -8.4% (931) | -5.6% (444) | -7.8% (1736) | -9.1% (1361) | -8.6% (814) | -8.2% (402) |
| eth 15m | -1.7% (1604) | -2.4% (1239) | -5.4% (776) | -7.1% (355) | -2.8% (1437) | -3.0% (1139) | -7.9% (686) | -9.8% (330) |
| sol 15m | +1.5% (1426) | +0.1% (1091) | -0.0% (646) | +1.6% (294) | +0.1% (1308) | -1.4% (1005) | -0.8% (589) | +3.4% (281) |
| xrp 15m | +0.1% (1506) | +1.1% (1177) | +0.1% (708) | -1.3% (306) | -0.4% (1377) | -1.1% (1085) | +0.3% (644) | -0.2% (284) |
| btc 5m | +2.5% (1870) | +2.6% (1629) | +1.7% (1239) | +1.8% (810) | +2.2% (1758) | +3.1% (1531) | +1.8% (1156) | +2.0% (756) |
| eth 5m | +0.5% (1733) | +0.2% (1493) | +1.2% (1115) | -0.5% (696) | -0.3% (1637) | -1.3% (1407) | +0.4% (1037) | -1.6% (651) |
| sol 5m | +3.7% (1623) | +4.8% (1422) | +5.0% (1055) | +5.6% (658) | +3.8% (1536) | +3.6% (1354) | +3.1% (990) | +4.1% (619) |
| xrp 5m | +4.8% (1647) | +5.7% (1420) | +8.4% (1070) | +8.9% (689) | +4.9% (1552) | +5.2% (1341) | +7.1% (1011) | +7.4% (648) |
| TODOS | +0.4% (13364) | +0.6% (11001) | +0.8% (7540) | +1.4% (4252) | -0.1% (12341) | -0.3% (10223) | +0.0% (6927) | +0.6% (3971) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 7,580 | 1,254 | -43,796 | -5.8% | [-16, +3] | 30.4% | +42.5% | 0.285 |
| eth 15m | 9,234 | 1,318 | -41,017 | -4.4% | [-13, +4] | 27.8% | +51.6% | 0.255 |
| sol 15m | 9,929 | 1,327 | -23,338 | -2.4% | [-12, +7] | 27.0% | +57.0% | 0.245 |
| xrp 15m | 9,722 | 1,327 | -16,098 | -1.7% | [-10, +7] | 27.3% | +56.1% | 0.240 |
| btc 5m | 7,174 | 3,463 | -40,752 | -5.7% | [-11, -0] | 32.4% | +66.1% | 0.280 |
| eth 5m | 7,620 | 3,594 | -56,087 | -7.4% | [-12, -2] | 30.3% | +70.9% | 0.265 |
| sol 5m | 7,790 | 3,658 | -62,516 | -8.0% | [-13, -3] | 29.2% | +72.9% | 0.255 |
| xrp 5m | 7,801 | 3,643 | -54,708 | -7.0% | [-13, -2] | 29.1% | +75.6% | 0.245 |
| TODOS | 66,850 | 19,584 | -338,311 | -5.1% | [-8, -2] | 29.0% | +61.1% | 0.255 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 4,079 | 1,047 | -15,008 | -3.7% | [-11, +3] | 41.6% | +20.4% | 0.405 |
| eth 15m | 4,611 | 1,126 | +776 | +0.2% | [-6, +7] | 41.1% | +21.2% | 0.385 |
| sol 15m | 4,784 | 1,182 | +11,461 | +2.4% | [-4, +9] | 41.0% | +22.2% | 0.375 |
| xrp 15m | 4,620 | 1,162 | +10,281 | +2.2% | [-4, +10] | 41.4% | +21.8% | 0.380 |
| btc 5m | 3,657 | 2,287 | +3,621 | +1.0% | [-3, +6] | 45.7% | +30.2% | 0.425 |
| eth 5m | 3,827 | 2,395 | +2,122 | +0.6% | [-4, +4] | 44.7% | +29.8% | 0.420 |
| sol 5m | 3,771 | 2,413 | -1,261 | -0.3% | [-4, +4] | 44.1% | +29.9% | 0.415 |
| xrp 5m | 3,698 | 2,353 | +4,680 | +1.3% | [-3, +6] | 44.8% | +30.6% | 0.415 |
| TODOS | 33,047 | 13,965 | +16,672 | +0.5% | [-2, +3] | 42.9% | +25.3% | 0.400 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,361 | 546 | -12,416 | -9.1% | [-16, -2] | 58.1% | +12.0% | 0.605 |
| eth 15m | 1,139 | 481 | -3,370 | -3.0% | [-11, +5] | 59.1% | +12.2% | 0.585 |
| sol 15m | 1,005 | 491 | -1,409 | -1.4% | [-8, +6] | 59.7% | +11.8% | 0.570 |
| xrp 15m | 1,085 | 496 | -1,154 | -1.1% | [-9, +6] | 60.5% | +11.6% | 0.585 |
| btc 5m | 1,531 | 1,100 | +4,677 | +3.1% | [-1, +7] | 67.1% | +15.4% | 0.625 |
| eth 5m | 1,407 | 1,036 | -1,867 | -1.3% | [-5, +3] | 63.0% | +15.4% | 0.615 |
| sol 5m | 1,354 | 1,008 | +4,936 | +3.6% | [-1, +8] | 65.3% | +15.2% | 0.610 |
| xrp 5m | 1,341 | 1,027 | +7,026 | +5.2% | [+1, +9] | 66.7% | +15.4% | 0.615 |
| TODOS | 10,223 | 6,185 | -3,577 | -0.3% | [-2, +2] | 62.7% | +13.8% | 0.605 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.03-0.15 | 1,859 | -29,552 | -15.9% | [-38, +7] | 8.1% | +94.1% | -9.4% | -22.9% |
| 15m | BTC | 0.15-0.3 | 2,155 | +5,630 | +2.6% | [-11, +14] | 23.7% | +39.5% | +7.2% | -2.4% |
| 15m | BTC | 0.3-0.5 | 2,205 | -7,459 | -3.4% | [-11, +5] | 38.6% | +20.6% | -5.8% | -0.7% |
| 15m | BTC | 0.5-0.7 | 1,049 | -11,153 | -10.6% | [-19, -3] | 52.9% | +13.2% | -10.8% | -10.4% |
| 15m | BTC | 0.7-0.85 | 264 | -1,301 | -4.9% | [-14, +4] | 73.1% | +8.4% | -4.0% | -6.5% |
| 15m | BTC | 0.85-0.97 | 48 | +39 | +0.8% | [-8, +8] | 89.6% | +4.9% | +2.9% | -4.8% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 8,459 | -111,506 | -13.2% | [-24, -1] | 7.8% | +116.8% | -4.2% | -22.2% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 8,993 | +15,212 | +1.7% | [-5, +9] | 22.9% | +43.0% | +9.3% | -6.2% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 8,203 | +21,770 | +2.7% | [-2, +7] | 39.8% | +21.4% | +8.0% | -2.4% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 2,682 | -5,382 | -2.0% | [-7, +2] | 56.4% | +12.5% | -0.6% | -3.4% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 494 | -126 | -0.3% | [-6, +5] | 75.5% | +8.9% | -1.0% | +0.6% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 54 | -420 | -7.8% | [-21, +5] | 81.5% | +5.8% | -13.6% | -0.5% |
| 5m | BTC | 0.03-0.15 | 1,901 | -34,650 | -18.2% | [-32, -4] | 7.9% | +142.6% | -21.3% | -15.2% |
| 5m | BTC | 0.15-0.3 | 1,899 | -15,140 | -8.0% | [-16, +0] | 20.9% | +61.9% | -11.7% | -4.4% |
| 5m | BTC | 0.3-0.5 | 1,843 | +4,361 | +2.4% | [-3, +8] | 40.6% | +33.6% | +0.4% | +4.4% |
| 5m | BTC | 0.5-0.7 | 1,070 | +4,134 | +3.9% | [-1, +9] | 61.6% | +18.1% | +0.0% | +8.2% |
| 5m | BTC | 0.7-0.85 | 385 | -222 | -0.6% | [-6, +5] | 76.6% | +10.1% | +1.3% | -3.2% |
| 5m | BTC | 0.85-0.97 | 76 | +764 | +10.1% | [+6, +13] | 97.4% | +5.5% | +12.6% | +6.3% |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 6,816 | -164,571 | -24.1% | [-32, -17] | 6.7% | +152.4% | -19.0% | -29.5% |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 6,398 | -40,618 | -6.3% | [-11, -2] | 20.7% | +63.2% | -4.4% | -8.3% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 5,895 | +21,783 | +3.7% | [+1, +7] | 40.8% | +32.4% | +1.5% | +5.9% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 3,046 | +8,802 | +2.9% | [-0, +6] | 60.2% | +17.4% | -0.3% | +6.0% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 908 | +1,008 | +1.1% | [-2, +4] | 77.0% | +10.2% | -1.0% | +3.3% |
| 5m | ETH/SOL/XRP | 0.85-0.97 | 148 | +285 | +1.9% | [-3, +6] | 89.9% | +5.4% | +2.9% | +1.0% |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 935 | -19,126 | -20.5% | [-34, -5] | 27.3% | +76.3% | -17.1% | -23.7% |
| 15m | BTC | 3-6 | 1,896 | -22,652 | -11.9% | [-25, +1] | 25.4% | +56.8% | -9.1% | -15.2% |
| 15m | BTC | 6-10 | 2,575 | -5,540 | -2.2% | [-13, +9] | 29.5% | +36.9% | +0.7% | -5.4% |
| 15m | BTC | 10-14 | 2,174 | +3,522 | +1.6% | [-8, +12] | 37.2% | +22.0% | +1.1% | +2.3% |
| 15m | ETH/SOL/XRP | 1-3 | 3,215 | -14,781 | -4.6% | [-14, +5] | 24.7% | +101.1% | +7.1% | -15.3% |
| 15m | ETH/SOL/XRP | 3-6 | 7,067 | -59,237 | -8.4% | [-15, -1] | 22.1% | +76.5% | -2.0% | -14.4% |
| 15m | ETH/SOL/XRP | 6-10 | 9,943 | -14,786 | -1.5% | [-8, +4] | 26.0% | +48.8% | +4.2% | -7.1% |
| 15m | ETH/SOL/XRP | 10-14 | 8,660 | +8,351 | +1.0% | [-4, +6] | 34.3% | +27.4% | +6.7% | -5.4% |
| 5m | BTC | 1-3 | 4,582 | -24,747 | -5.4% | [-11, +1] | 31.3% | +77.9% | -5.9% | -4.9% |
| 5m | BTC | 3-6 | 2,592 | -16,005 | -6.2% | [-12, -1] | 34.3% | +45.2% | -11.9% | +0.0% |
| 5m | ETH/SOL/XRP | 1-3 | 14,967 | -120,116 | -8.0% | [-12, -4] | 28.0% | +86.4% | -5.2% | -10.8% |
| 5m | ETH/SOL/XRP | 3-6 | 8,244 | -53,195 | -6.5% | [-9, -4] | 32.3% | +49.1% | -9.0% | -3.9% |

### blend (modelo S−10s) (muestra completa, cross-fit)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +43.3% (4) | -6.1% (2) | – (0) | – (0) | -7.0% (2) | +86.1% (1) | – (0) | – (0) |
| eth 15m | -49.7% (169) | -68.7% (50) | -70.4% (7) | – (0) | -45.9% (91) | -52.1% (25) | -100.0% (4) | – (0) |
| sol 15m | +6.7% (455) | -14.3% (131) | -45.5% (26) | -44.1% (4) | -12.9% (242) | -17.7% (83) | -48.5% (17) | +10.5% (2) |
| xrp 15m | +12.5% (1466) | +12.9% (538) | +21.6% (124) | +27.9% (22) | +10.8% (905) | +4.8% (330) | +37.4% (86) | +29.3% (19) |
| btc 5m | +4.2% (547) | +7.9% (212) | +47.9% (43) | +146.7% (4) | +1.4% (340) | +24.3% (152) | +39.8% (39) | +161.3% (2) |
| eth 5m | -0.1% (140) | -22.9% (39) | +26.6% (5) | – (0) | -16.7% (67) | -34.0% (25) | +45.0% (3) | – (0) |
| sol 5m | +6.8% (48) | +42.3% (10) | -100.0% (1) | – (0) | +26.5% (24) | +44.4% (8) | -100.0% (1) | – (0) |
| xrp 5m | -0.5% (621) | +4.5% (242) | +6.6% (50) | -100.0% (3) | +2.0% (374) | +6.9% (155) | +11.1% (34) | -100.0% (2) |
| TODOS | +4.5% (3450) | +3.2% (1224) | +13.4% (256) | +21.9% (33) | +1.6% (2045) | +4.1% (779) | +21.5% (184) | +28.0% (25) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +43.3% (4) | -6.1% (2) | – (0) | – (0) | -7.0% (2) | +86.1% (1) | – (0) | – (0) |
| eth 15m | -29.4% (114) | -55.3% (35) | -48.2% (4) | – (0) | -28.8% (63) | -29.5% (17) | -100.0% (2) | – (0) |
| sol 15m | +7.8% (272) | +2.8% (90) | -32.2% (19) | -25.5% (3) | +5.8% (161) | +1.3% (62) | -37.6% (12) | +10.5% (2) |
| xrp 15m | +16.9% (764) | +7.5% (306) | +14.6% (82) | +58.2% (17) | +12.2% (498) | +10.4% (207) | +23.0% (64) | +63.7% (15) |
| btc 5m | +6.0% (404) | +13.2% (169) | +56.4% (38) | +146.7% (4) | +6.9% (271) | +23.2% (130) | +48.4% (34) | +161.3% (2) |
| eth 5m | +4.4% (114) | -14.1% (35) | +58.3% (4) | – (0) | -2.1% (57) | -25.0% (22) | +117.5% (2) | – (0) |
| sol 5m | +14.7% (41) | +58.2% (9) | -100.0% (1) | – (0) | +32.0% (23) | +65.0% (7) | -100.0% (1) | – (0) |
| xrp 5m | +0.3% (416) | +8.8% (190) | -0.1% (39) | -100.0% (3) | +1.7% (283) | +7.1% (128) | -15.2% (28) | -100.0% (2) |
| TODOS | +7.3% (2129) | +5.4% (836) | +14.3% (187) | +44.4% (27) | +6.0% (1358) | +9.9% (574) | +15.2% (143) | +52.4% (21) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +10.2% (3) | -6.1% (2) | – (0) | – (0) | -7.0% (2) | +86.1% (1) | – (0) | – (0) |
| eth 15m | -19.3% (26) | -57.5% (8) | – (0) | – (0) | -14.2% (14) | -68.1% (6) | -100.0% (1) | – (0) |
| sol 15m | +16.6% (51) | +54.0% (26) | +70.4% (7) | – (0) | +33.9% (38) | +43.7% (19) | +63.8% (4) | – (0) |
| xrp 15m | -1.7% (133) | -9.6% (64) | -2.0% (26) | +12.9% (4) | -5.5% (90) | -6.2% (50) | +4.2% (22) | +62.4% (2) |
| btc 5m | +1.6% (117) | +4.7% (43) | +41.0% (12) | +91.5% (2) | +5.7% (65) | +5.6% (35) | +39.7% (12) | +86.1% (1) |
| eth 5m | +19.3% (46) | +24.1% (10) | +93.2% (1) | – (0) | +11.1% (19) | +13.4% (5) | – (0) | – (0) |
| sol 5m | +1.5% (12) | -36.2% (3) | -100.0% (1) | – (0) | -9.1% (8) | -5.2% (2) | -100.0% (1) | – (0) |
| xrp 5m | +3.6% (108) | +3.2% (53) | -17.2% (13) | – (0) | +6.3% (77) | +1.6% (32) | -3.0% (11) | – (0) |
| TODOS | +3.3% (496) | +3.9% (209) | +11.7% (60) | +39.1% (6) | +5.0% (313) | +3.3% (150) | +11.6% (51) | +70.3% (3) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1 | 1 | +86 | +86.1% | [+86, +86] | 100.0% | +5.7% | 0.525 |
| eth 15m | 25 | 14 | -1,302 | -52.1% | [-83, +4] | 20.0% | +14.0% | 0.395 |
| sol 15m | 83 | 48 | -1,470 | -17.7% | [-46, +13] | 36.1% | +14.2% | 0.330 |
| xrp 15m | 330 | 129 | +1,577 | +4.8% | [-23, +33] | 36.1% | +17.1% | 0.305 |
| btc 5m | 152 | 116 | +3,696 | +24.3% | [-1, +54] | 47.4% | +12.2% | 0.378 |
| eth 5m | 25 | 19 | -850 | -34.0% | [-71, +5] | 32.0% | +11.0% | 0.405 |
| sol 5m | 8 | 7 | +355 | +44.4% | [-39, +110] | 62.5% | +9.5% | 0.420 |
| xrp 5m | 155 | 114 | +1,065 | +6.9% | [-15, +29] | 40.6% | +13.2% | 0.345 |
| TODOS | 779 | 448 | +3,156 | +4.1% | [-9, +19] | 38.9% | +14.7% | 0.335 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1 | 1 | +86 | +86.1% | [+86, +86] | 100.0% | +5.7% | 0.525 |
| eth 15m | 17 | 11 | -502 | -29.5% | [-75, +48] | 29.4% | +9.1% | 0.455 |
| sol 15m | 62 | 43 | +79 | +1.3% | [-30, +33] | 45.2% | +11.1% | 0.393 |
| xrp 15m | 207 | 97 | +2,161 | +10.4% | [-19, +39] | 42.5% | +12.7% | 0.370 |
| btc 5m | 130 | 100 | +3,021 | +23.2% | [+1, +46] | 52.3% | +10.6% | 0.405 |
| eth 5m | 22 | 18 | -550 | -25.0% | [-65, +18] | 36.4% | +9.5% | 0.425 |
| sol 5m | 7 | 6 | +455 | +65.0% | [-20, +128] | 71.4% | +8.9% | 0.435 |
| xrp 5m | 128 | 101 | +915 | +7.1% | [-13, +28] | 44.5% | +11.0% | 0.388 |
| TODOS | 574 | 377 | +5,665 | +9.9% | [-4, +24] | 45.3% | +11.4% | 0.390 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1 | 1 | +86 | +86.1% | [+86, +86] | 100.0% | +5.7% | 0.525 |
| eth 15m | 6 | 4 | -409 | -68.1% | [-100, -4] | 16.7% | +7.3% | 0.522 |
| sol 15m | 19 | 14 | +831 | +43.7% | [+11, +66] | 84.2% | +7.1% | 0.570 |
| xrp 15m | 50 | 33 | -311 | -6.2% | [-35, +19] | 60.0% | +8.1% | 0.603 |
| btc 5m | 35 | 29 | +196 | +5.6% | [-23, +34] | 60.0% | +7.9% | 0.565 |
| eth 5m | 5 | 5 | +67 | +13.4% | [-62, +89] | 60.0% | +7.0% | 0.530 |
| sol 5m | 2 | 2 | -10 | -5.2% | [-100, +90] | 50.0% | +8.0% | 0.518 |
| xrp 5m | 32 | 29 | +50 | +1.6% | [-24, +28] | 59.4% | +7.7% | 0.545 |
| TODOS | 150 | 117 | +499 | +3.3% | [-10, +17] | 61.3% | +7.8% | 0.565 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.5-0.7 | 1 | +86 | +86.1% | [+86, +86] | 100.0% | +5.7% | – | +86.1% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 40 | -3,237 | -80.9% | [-100, -40] | 2.5% | +38.2% | – | -80.9% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 159 | +149 | +0.9% | [-32, +38] | 23.3% | +18.8% | – | +0.9% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 164 | +1,782 | +10.9% | [-12, +35] | 42.1% | +12.6% | – | +10.9% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 59 | +79 | +1.3% | [-23, +25] | 57.6% | +8.2% | – | +1.3% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 14 | +5 | +0.4% | [-41, +30] | 78.6% | +6.7% | – | +0.4% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 2 | +27 | +13.6% | [+10, +17] | 100.0% | +4.7% | – | +13.6% |
| 5m | BTC | 0.03-0.15 | 2 | +1,324 | +662.1% | [-100, +1424] | 50.0% | +36.2% | +662.1% | – |
| 5m | BTC | 0.15-0.3 | 41 | -1,702 | -41.5% | [-79, -4] | 14.6% | +17.1% | -40.0% | -100.0% |
| 5m | BTC | 0.3-0.5 | 74 | +3,878 | +52.4% | [+24, +82] | 59.5% | +10.9% | +52.4% | – |
| 5m | BTC | 0.5-0.7 | 33 | +396 | +12.0% | [-17, +38] | 63.6% | +8.1% | +12.0% | – |
| 5m | BTC | 0.7-0.85 | 2 | -200 | -100.0% | [-100, -100] | 0.0% | +4.6% | -100.0% | – |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 6 | -600 | -100.0% | [-100, -100] | 0.0% | +34.2% | -100.0% | – |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 51 | -418 | -8.2% | [-46, +38] | 21.6% | +17.1% | +11.5% | -100.0% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 92 | +1,481 | +16.1% | [-7, +42] | 45.7% | +11.0% | +15.1% | +20.5% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 34 | +65 | +1.9% | [-25, +30] | 55.9% | +7.9% | +0.3% | +8.1% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 5 | +41 | +8.2% | [-47, +37] | 80.0% | +5.8% | +8.2% | – |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 1 | +86 | +86.1% | [+86, +86] | 100.0% | +5.7% | – | +86.1% |
| 15m | ETH/SOL/XRP | 1-3 | 182 | -2,119 | -11.6% | [-29, +8] | 36.3% | +19.0% | – | -11.6% |
| 15m | ETH/SOL/XRP | 3-6 | 144 | -1,010 | -7.0% | [-34, +23] | 31.9% | +15.6% | – | -7.0% |
| 15m | ETH/SOL/XRP | 6-10 | 76 | +2,203 | +29.0% | [-17, +73] | 39.5% | +13.9% | – | +29.0% |
| 15m | ETH/SOL/XRP | 10-14 | 36 | -268 | -7.5% | [-58, +50] | 33.3% | +11.3% | – | -7.5% |
| 5m | BTC | 1-3 | 133 | +3,137 | +23.6% | [-1, +54] | 47.4% | +12.5% | +24.5% | -100.0% |
| 5m | BTC | 3-6 | 19 | +558 | +29.4% | [-30, +85] | 47.4% | +10.3% | +29.4% | – |
| 5m | ETH/SOL/XRP | 1-3 | 158 | +495 | +3.1% | [-17, +23] | 40.5% | +13.1% | +5.4% | -6.5% |
| 5m | ETH/SOL/XRP | 3-6 | 30 | +75 | +2.5% | [-37, +41] | 40.0% | +10.5% | +13.9% | -100.0% |

### modelo K-TWAP S−10s (muestra completa)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -0.2% (7360) | +1.7% (5518) | +0.5% (2798) | -4.9% (788) | -3.1% (6431) | -1.5% (4741) | -4.9% (2292) | -12.9% (608) |
| eth 15m | +0.1% (10153) | +0.0% (8443) | -2.9% (5180) | -6.1% (1760) | -3.2% (9359) | -3.9% (7674) | -6.2% (4476) | -9.8% (1406) |
| sol 15m | -1.3% (10911) | +0.2% (9338) | -2.1% (6111) | -1.6% (2179) | -4.1% (10287) | -3.1% (8706) | -4.6% (5395) | +0.3% (1722) |
| xrp 15m | +2.3% (10489) | +4.0% (8890) | +7.8% (5586) | +9.6% (1794) | -1.2% (9907) | -0.2% (8214) | +3.0% (4824) | +4.4% (1418) |
| btc 5m | -2.5% (6565) | -2.4% (5420) | +6.2% (3288) | +15.5% (1306) | -5.8% (6001) | -3.9% (4823) | +4.9% (2831) | +9.8% (1107) |
| eth 5m | -7.0% (7509) | -6.7% (6376) | -2.8% (4141) | +8.7% (1657) | -9.7% (6964) | -8.6% (5790) | -5.1% (3637) | +9.1% (1394) |
| sol 5m | -7.0% (7773) | -6.0% (6709) | -3.4% (4594) | +10.1% (1891) | -8.9% (7307) | -8.1% (6246) | -4.2% (4119) | +6.7% (1600) |
| xrp 5m | -1.7% (7671) | -0.0% (6533) | +3.2% (4281) | +6.4% (1693) | -5.2% (7241) | -3.7% (6068) | +3.6% (3810) | +7.7% (1449) |
| TODOS | -1.8% (68431) | -0.9% (57227) | +0.7% (35979) | +4.9% (13068) | -4.9% (63497) | -4.0% (52262) | -1.8% (31384) | +2.8% (10704) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +4.1% (3180) | +8.2% (2113) | +10.4% (929) | +9.6% (247) | +4.9% (2611) | +6.2% (1724) | +11.9% (727) | +10.1% (196) |
| eth 15m | +3.7% (4631) | +1.2% (3470) | +5.4% (1699) | -0.3% (407) | +0.7% (4062) | +0.3% (3027) | +3.1% (1390) | +0.7% (317) |
| sol 15m | +4.3% (4867) | +6.1% (3707) | +8.3% (1869) | +16.4% (453) | +3.3% (4369) | +4.7% (3315) | +6.4% (1579) | +11.6% (366) |
| xrp 15m | +5.2% (4509) | +6.5% (3432) | +12.1% (1680) | +14.8% (397) | +4.9% (4028) | +7.1% (3014) | +9.8% (1397) | +13.4% (340) |
| btc 5m | +5.0% (2829) | +7.1% (2227) | +11.2% (1304) | +17.9% (596) | +4.7% (2541) | +7.0% (1949) | +8.8% (1119) | +15.8% (518) |
| eth 5m | +2.4% (3261) | +3.3% (2624) | +6.3% (1537) | +20.8% (587) | +1.6% (2953) | +2.7% (2343) | +6.9% (1326) | +22.0% (499) |
| sol 5m | +3.6% (3342) | +6.3% (2705) | +10.4% (1651) | +18.7% (644) | +2.4% (3050) | +5.0% (2457) | +6.6% (1491) | +11.1% (568) |
| xrp 5m | +5.4% (3286) | +5.4% (2655) | +6.9% (1622) | +7.5% (636) | +3.5% (2991) | +4.7% (2427) | +7.4% (1443) | +4.9% (564) |
| TODOS | +4.2% (29905) | +5.4% (22933) | +8.7% (12291) | +13.9% (3967) | +3.2% (26605) | +4.6% (20256) | +7.3% (10472) | +11.7% (3368) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +2.7% (706) | +2.1% (420) | +1.0% (159) | +7.6% (51) | +1.8% (549) | +1.6% (328) | +4.8% (121) | -0.5% (39) |
| eth 15m | +2.5% (463) | +1.5% (281) | +12.7% (97) | -1.2% (29) | -1.3% (366) | -2.0% (219) | +14.1% (74) | -6.8% (25) |
| sol 15m | +8.1% (395) | +10.2% (227) | +22.7% (81) | +36.5% (22) | +11.9% (302) | +14.6% (190) | +23.8% (70) | +35.6% (22) |
| xrp 15m | +8.0% (441) | +8.9% (279) | +8.7% (112) | +5.3% (33) | +6.8% (355) | +7.0% (235) | +12.3% (93) | +12.0% (31) |
| btc 5m | +6.0% (868) | +4.4% (649) | +6.8% (376) | +7.2% (182) | +3.0% (740) | +4.7% (564) | +9.2% (321) | +6.3% (160) |
| eth 5m | +5.3% (715) | +7.5% (487) | +11.0% (241) | +21.0% (99) | +7.2% (598) | +9.5% (416) | +12.1% (213) | +18.0% (89) |
| sol 5m | +8.9% (667) | +12.2% (461) | +12.5% (250) | +26.1% (90) | +8.5% (559) | +14.8% (414) | +11.9% (229) | +30.8% (81) |
| xrp 5m | +14.2% (775) | +12.2% (558) | +12.9% (287) | +17.0% (100) | +12.0% (679) | +10.9% (493) | +14.3% (249) | +17.1% (95) |
| TODOS | +7.1% (5030) | +7.4% (3362) | +10.1% (1603) | +14.5% (606) | +6.3% (4148) | +7.9% (2859) | +11.8% (1370) | +14.2% (542) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 4,741 | 1,177 | -6,926 | -1.5% | [-13, +9] | 24.6% | +39.1% | 0.205 |
| eth 15m | 7,674 | 1,306 | -30,175 | -3.9% | [-13, +5] | 22.3% | +44.9% | 0.205 |
| sol 15m | 8,706 | 1,326 | -26,678 | -3.1% | [-12, +7] | 22.0% | +48.3% | 0.205 |
| xrp 15m | 8,214 | 1,321 | -1,516 | -0.2% | [-10, +10] | 22.5% | +46.3% | 0.195 |
| btc 5m | 4,823 | 2,959 | -18,695 | -3.9% | [-10, +3] | 26.9% | +42.0% | 0.215 |
| eth 5m | 5,790 | 3,278 | -49,628 | -8.6% | [-14, -2] | 24.3% | +45.9% | 0.215 |
| sol 5m | 6,246 | 3,465 | -50,829 | -8.1% | [-14, -3] | 23.7% | +48.2% | 0.205 |
| xrp 5m | 6,068 | 3,393 | -22,216 | -3.7% | [-10, +3] | 24.9% | +46.4% | 0.205 |
| TODOS | 52,262 | 18,225 | -206,662 | -4.0% | [-7, -1] | 23.6% | +45.6% | 0.205 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,724 | 800 | +10,698 | +6.2% | [-2, +14] | 40.4% | +15.4% | 0.340 |
| eth 15m | 3,027 | 1,056 | +851 | +0.3% | [-6, +7] | 35.7% | +16.2% | 0.335 |
| sol 15m | 3,315 | 1,117 | +15,608 | +4.7% | [-1, +11] | 37.0% | +16.6% | 0.335 |
| xrp 15m | 3,014 | 1,057 | +21,546 | +7.1% | [+1, +13] | 38.0% | +16.4% | 0.330 |
| btc 5m | 1,949 | 1,526 | +13,615 | +7.0% | [+2, +12] | 44.2% | +18.7% | 0.375 |
| eth 5m | 2,343 | 1,803 | +6,220 | +2.7% | [-2, +7] | 40.7% | +17.7% | 0.355 |
| sol 5m | 2,457 | 1,854 | +12,401 | +5.0% | [+0, +10] | 41.1% | +18.3% | 0.355 |
| xrp 5m | 2,427 | 1,807 | +11,515 | +4.7% | [-0, +9] | 41.7% | +18.2% | 0.360 |
| TODOS | 20,256 | 11,020 | +92,455 | +4.6% | [+2, +7] | 39.4% | +17.1% | 0.345 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 328 | 242 | +517 | +1.6% | [-7, +9] | 67.7% | +8.6% | 0.645 |
| eth 15m | 219 | 186 | -437 | -2.0% | [-12, +9] | 58.9% | +9.1% | 0.565 |
| sol 15m | 190 | 162 | +2,767 | +14.6% | [+4, +25] | 65.3% | +9.3% | 0.550 |
| xrp 15m | 235 | 198 | +1,637 | +7.0% | [-3, +16] | 63.0% | +9.1% | 0.565 |
| btc 5m | 564 | 519 | +2,665 | +4.7% | [-1, +10] | 67.7% | +11.3% | 0.625 |
| eth 5m | 416 | 396 | +3,948 | +9.5% | [+3, +16] | 68.3% | +10.2% | 0.597 |
| sol 5m | 414 | 389 | +6,134 | +14.8% | [+8, +21] | 68.8% | +10.9% | 0.568 |
| xrp 5m | 493 | 459 | +5,392 | +10.9% | [+5, +17] | 67.5% | +10.4% | 0.585 |
| TODOS | 2,859 | 2,551 | +22,623 | +7.9% | [+5, +11] | 66.7% | +10.1% | 0.585 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.03-0.15 | 1,702 | -18,704 | -11.0% | [-32, +11] | 8.7% | +72.1% | -1.5% | -21.2% |
| 15m | BTC | 0.15-0.3 | 1,771 | +5,866 | +3.3% | [-8, +16] | 23.6% | +26.2% | +9.0% | -3.5% |
| 15m | BTC | 0.3-0.5 | 940 | +5,395 | +5.7% | [-3, +15] | 40.3% | +14.4% | +10.7% | -1.8% |
| 15m | BTC | 0.5-0.7 | 211 | +591 | +2.8% | [-7, +13] | 61.1% | +9.9% | +12.6% | -10.3% |
| 15m | BTC | 0.7-0.85 | 90 | -79 | -0.9% | [-14, +12] | 76.7% | +6.9% | -5.9% | +10.3% |
| 15m | BTC | 0.85-0.97 | 27 | +5 | +0.2% | [-12, +9] | 88.9% | +4.5% | -0.6% | +1.4% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 8,815 | -96,530 | -11.0% | [-22, -0] | 8.1% | +87.9% | -7.4% | -14.5% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 9,380 | +6,763 | +0.7% | [-5, +7] | 22.6% | +30.0% | +6.4% | -5.0% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 5,755 | +27,431 | +4.8% | [+1, +9] | 38.9% | +14.4% | +12.2% | -2.8% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 560 | +3,966 | +7.1% | [+1, +14] | 60.2% | +9.5% | +15.1% | -1.5% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 78 | -67 | -0.9% | [-13, +10] | 74.4% | +6.9% | -2.6% | +1.4% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 6 | +68 | +11.3% | [+10, +14] | 100.0% | +6.4% | +17.5% | +10.1% |
| 5m | BTC | 0.03-0.15 | 1,639 | -26,214 | -16.0% | [-30, -0] | 8.1% | +77.0% | -12.9% | -18.9% |
| 5m | BTC | 0.15-0.3 | 1,592 | -4,329 | -2.7% | [-11, +6] | 22.0% | +31.7% | -5.9% | +0.4% |
| 5m | BTC | 0.3-0.5 | 1,028 | +9,184 | +8.9% | [+2, +16] | 42.2% | +19.1% | +12.7% | +3.7% |
| 5m | BTC | 0.5-0.7 | 388 | +2,882 | +7.4% | [+1, +15] | 63.1% | +12.8% | +7.4% | +7.5% |
| 5m | BTC | 0.7-0.85 | 148 | -352 | -2.4% | [-10, +6] | 75.0% | +8.4% | +1.1% | -10.4% |
| 5m | BTC | 0.85-0.97 | 28 | +134 | +4.8% | [-6, +13] | 92.9% | +5.3% | +7.4% | -0.7% |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 6,380 | -152,368 | -23.9% | [-32, -16] | 6.9% | +87.5% | -17.3% | -30.4% |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 6,184 | -15,379 | -2.5% | [-7, +2] | 21.6% | +32.9% | +0.2% | -5.1% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 4,217 | +29,600 | +7.0% | [+3, +11] | 40.9% | +17.2% | +10.1% | +3.9% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 1,088 | +13,408 | +12.3% | [+8, +16] | 64.7% | +11.2% | +15.9% | +8.9% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 204 | +2,215 | +10.9% | [+5, +17] | 84.3% | +7.5% | +13.0% | +8.4% |
| 5m | ETH/SOL/XRP | 0.85-0.97 | 31 | -150 | -4.8% | [-19, +7] | 83.9% | +5.0% | +0.3% | -10.3% |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 755 | -14,616 | -19.4% | [-34, -5] | 22.5% | +56.4% | -10.9% | -28.0% |
| 15m | BTC | 3-6 | 1,490 | -5,409 | -3.6% | [-19, +11] | 20.3% | +48.3% | +4.8% | -13.0% |
| 15m | BTC | 6-10 | 1,637 | +4,807 | +2.9% | [-12, +18] | 24.2% | +33.4% | +11.2% | -7.7% |
| 15m | BTC | 10-14 | 859 | +8,293 | +9.7% | [-3, +25] | 34.8% | +18.9% | +8.8% | +10.9% |
| 15m | ETH/SOL/XRP | 1-3 | 3,112 | -23,001 | -7.4% | [-16, +3] | 18.3% | +72.7% | +3.7% | -17.4% |
| 15m | ETH/SOL/XRP | 3-6 | 6,896 | -51,526 | -7.5% | [-15, -0] | 17.8% | +62.0% | -2.1% | -12.5% |
| 15m | ETH/SOL/XRP | 6-10 | 8,792 | -1,146 | -0.1% | [-7, +7] | 21.9% | +41.0% | +4.1% | -4.4% |
| 15m | ETH/SOL/XRP | 10-14 | 5,794 | +17,304 | +3.0% | [-3, +10] | 30.1% | +22.5% | +6.6% | -1.2% |
| 5m | BTC | 1-3 | 3,288 | -13,823 | -4.2% | [-12, +3] | 24.5% | +48.3% | +0.1% | -8.7% |
| 5m | BTC | 3-6 | 1,535 | -4,872 | -3.2% | [-11, +4] | 32.1% | +28.5% | -6.3% | +0.7% |
| 5m | ETH/SOL/XRP | 1-3 | 12,300 | -97,205 | -7.9% | [-12, -4] | 22.0% | +54.6% | -1.7% | -13.9% |
| 5m | ETH/SOL/XRP | 3-6 | 5,804 | -25,468 | -4.4% | [-8, -1] | 29.2% | +30.5% | -4.4% | -4.4% |

### reesc. S−10s (muestra completa, cross-fit)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -1.2% (5146) | -2.8% (3388) | -0.3% (1382) | +19.3% (363) | -3.3% (4204) | -3.0% (2712) | -0.4% (1086) | +15.9% (303) |
| eth 15m | -0.5% (6123) | -1.7% (4087) | +5.5% (1669) | +23.0% (421) | -2.4% (4999) | -2.2% (3256) | +4.0% (1300) | +25.1% (359) |
| sol 15m | -0.5% (5953) | +3.2% (3919) | +7.3% (1600) | +12.5% (453) | +0.8% (4861) | +1.9% (3144) | +6.5% (1287) | +11.9% (367) |
| xrp 15m | +5.3% (5821) | +9.9% (3700) | +9.1% (1500) | +9.9% (439) | +4.4% (4675) | +8.0% (2972) | +11.4% (1206) | +6.8% (352) |
| btc 5m | +6.0% (4775) | +6.2% (3589) | +10.9% (2081) | +20.8% (974) | +4.3% (4137) | +6.7% (3110) | +11.5% (1831) | +17.2% (886) |
| eth 5m | +2.3% (5249) | +3.0% (3944) | +9.9% (2148) | +20.0% (879) | +0.7% (4543) | +2.8% (3393) | +11.4% (1849) | +22.0% (762) |
| sol 5m | +6.9% (5411) | +8.9% (4129) | +15.0% (2359) | +17.4% (1003) | +6.0% (4751) | +7.2% (3612) | +13.3% (2046) | +18.3% (872) |
| xrp 5m | +5.3% (5258) | +7.5% (3979) | +10.5% (2222) | +18.5% (983) | +4.3% (4553) | +6.7% (3454) | +8.7% (1922) | +18.2% (854) |
| TODOS | +2.9% (43736) | +4.3% (30735) | +9.1% (14961) | +18.2% (5515) | +1.8% (36723) | +3.7% (25653) | +9.0% (12527) | +17.7% (4755) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +5.2% (2771) | +6.9% (1856) | +6.0% (807) | +13.9% (249) | +4.8% (2213) | +6.1% (1463) | +8.0% (634) | +19.0% (213) |
| eth 15m | +1.8% (3546) | +1.0% (2418) | +5.1% (1031) | +17.6% (297) | +1.1% (2867) | +2.5% (1925) | +6.4% (818) | +20.7% (252) |
| sol 15m | +2.9% (3472) | +5.3% (2386) | +10.3% (1088) | +17.6% (340) | +2.9% (2874) | +6.1% (1946) | +10.0% (892) | +14.7% (278) |
| xrp 15m | +5.9% (3371) | +8.5% (2220) | +12.2% (986) | +10.3% (333) | +6.5% (2734) | +8.2% (1810) | +14.2% (821) | +8.4% (270) |
| btc 5m | +6.4% (2689) | +5.2% (2141) | +6.8% (1372) | +13.8% (743) | +4.7% (2358) | +6.8% (1888) | +8.6% (1221) | +11.5% (662) |
| eth 5m | +4.3% (3078) | +5.3% (2447) | +10.7% (1469) | +17.8% (705) | +4.5% (2689) | +5.4% (2116) | +11.0% (1271) | +18.5% (612) |
| sol 5m | +7.7% (3181) | +6.5% (2571) | +9.4% (1640) | +11.4% (791) | +5.9% (2837) | +4.8% (2302) | +7.9% (1436) | +13.9% (702) |
| xrp 5m | +4.7% (3121) | +5.2% (2542) | +7.5% (1586) | +16.2% (781) | +3.7% (2775) | +3.7% (2241) | +6.9% (1386) | +15.9% (687) |
| TODOS | +4.8% (25229) | +5.4% (18581) | +8.6% (9979) | +14.8% (4239) | +4.2% (21347) | +5.4% (15691) | +9.0% (8479) | +15.0% (3676) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +2.3% (2389) | +2.2% (1610) | +2.3% (654) | +1.8% (157) | +1.8% (1955) | +1.9% (1297) | +1.7% (514) | +3.9% (128) |
| eth 15m | -0.5% (2710) | +0.8% (1817) | +1.9% (732) | +12.4% (175) | -0.5% (2202) | +2.1% (1450) | +1.3% (563) | +14.5% (153) |
| sol 15m | +0.9% (2796) | +2.4% (1845) | +3.9% (768) | +14.3% (215) | +1.6% (2302) | +3.3% (1504) | +3.9% (637) | +11.6% (186) |
| xrp 15m | +2.0% (2390) | +2.3% (1492) | +5.2% (610) | +6.1% (191) | +1.6% (1913) | +3.0% (1209) | +5.1% (508) | +2.4% (155) |
| btc 5m | +3.3% (2699) | +3.4% (2080) | +3.1% (1209) | +6.8% (528) | +2.7% (2373) | +3.6% (1821) | +3.8% (1067) | +3.8% (473) |
| eth 5m | +1.2% (2902) | +1.5% (2207) | +2.6% (1256) | +8.4% (479) | +0.9% (2526) | +1.3% (1926) | +3.0% (1092) | +7.4% (410) |
| sol 5m | +5.0% (3390) | +5.1% (2621) | +7.0% (1483) | +7.5% (603) | +4.2% (2998) | +4.2% (2311) | +5.7% (1305) | +8.7% (523) |
| xrp 5m | +3.9% (3007) | +4.7% (2311) | +8.4% (1301) | +10.7% (553) | +3.7% (2624) | +4.8% (2034) | +7.2% (1127) | +11.7% (479) |
| TODOS | +2.4% (22283) | +3.0% (15983) | +4.7% (8013) | +8.5% (2901) | +2.1% (18893) | +3.1% (13552) | +4.3% (6813) | +8.1% (2507) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 2,712 | 1,026 | -8,066 | -3.0% | [-10, +5] | 47.9% | +21.0% | 0.475 |
| eth 15m | 3,256 | 1,117 | -7,061 | -2.2% | [-9, +5] | 46.0% | +20.3% | 0.455 |
| sol 15m | 3,144 | 1,133 | +5,973 | +1.9% | [-5, +10] | 48.8% | +19.1% | 0.480 |
| xrp 15m | 2,972 | 1,087 | +23,804 | +8.0% | [-0, +16] | 45.5% | +20.8% | 0.425 |
| btc 5m | 3,110 | 2,233 | +20,746 | +6.7% | [+2, +11] | 56.6% | +20.4% | 0.565 |
| eth 5m | 3,393 | 2,385 | +9,376 | +2.8% | [-1, +6] | 54.3% | +18.6% | 0.555 |
| sol 5m | 3,612 | 2,503 | +25,914 | +7.2% | [+3, +11] | 59.3% | +16.2% | 0.595 |
| xrp 5m | 3,454 | 2,463 | +23,193 | +6.7% | [+3, +11] | 56.5% | +17.8% | 0.560 |
| TODOS | 25,653 | 13,947 | +93,880 | +3.7% | [+1, +6] | 52.1% | +19.2% | 0.520 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,463 | 759 | +8,917 | +6.1% | [+0, +12] | 55.0% | +12.3% | 0.535 |
| eth 15m | 1,925 | 883 | +4,811 | +2.5% | [-3, +8] | 52.2% | +12.1% | 0.505 |
| sol 15m | 1,946 | 913 | +11,877 | +6.1% | [+0, +11] | 53.8% | +12.2% | 0.515 |
| xrp 15m | 1,810 | 881 | +14,920 | +8.2% | [+3, +14] | 53.4% | +12.6% | 0.495 |
| btc 5m | 1,888 | 1,491 | +12,878 | +6.8% | [+2, +11] | 56.5% | +17.1% | 0.545 |
| eth 5m | 2,116 | 1,655 | +11,473 | +5.4% | [+1, +9] | 55.0% | +14.7% | 0.538 |
| sol 5m | 2,302 | 1,753 | +11,074 | +4.8% | [+1, +8] | 56.4% | +14.8% | 0.545 |
| xrp 5m | 2,241 | 1,742 | +8,274 | +3.7% | [+0, +8] | 55.0% | +15.4% | 0.535 |
| TODOS | 15,691 | 10,077 | +84,224 | +5.4% | [+4, +7] | 54.7% | +14.0% | 0.525 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 1,297 | 625 | +2,473 | +1.9% | [-3, +7] | 72.5% | +7.7% | 0.705 |
| eth 15m | 1,450 | 716 | +3,038 | +2.1% | [-2, +6] | 70.2% | +7.9% | 0.685 |
| sol 15m | 1,504 | 755 | +4,971 | +3.3% | [-1, +7] | 71.1% | +8.1% | 0.690 |
| xrp 15m | 1,209 | 672 | +3,671 | +3.0% | [-1, +8] | 69.3% | +8.3% | 0.665 |
| btc 5m | 1,821 | 1,447 | +6,491 | +3.6% | [+1, +6] | 73.8% | +10.1% | 0.715 |
| eth 5m | 1,926 | 1,506 | +2,506 | +1.3% | [-2, +4] | 71.1% | +9.4% | 0.700 |
| sol 5m | 2,311 | 1,788 | +9,775 | +4.2% | [+2, +7] | 73.6% | +9.6% | 0.710 |
| xrp 5m | 2,034 | 1,622 | +9,696 | +4.8% | [+2, +7] | 73.1% | +9.8% | 0.700 |
| TODOS | 13,552 | 9,131 | +42,620 | +3.1% | [+2, +4] | 72.1% | +9.0% | 0.695 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.03-0.15 | 435 | -14,967 | -34.4% | [-63, -4] | 6.4% | +62.4% | -15.0% | -54.8% |
| 15m | BTC | 0.15-0.3 | 484 | -936 | -1.9% | [-20, +17] | 22.5% | +25.3% | +12.8% | -21.3% |
| 15m | BTC | 0.3-0.5 | 495 | +5,465 | +11.0% | [+0, +22] | 44.8% | +15.3% | +16.6% | +2.3% |
| 15m | BTC | 0.5-0.7 | 622 | +1,473 | +2.4% | [-4, +8] | 63.0% | +9.1% | +6.1% | -3.1% |
| 15m | BTC | 0.7-0.85 | 521 | +973 | +1.9% | [-4, +8] | 78.9% | +6.8% | +0.6% | +3.7% |
| 15m | BTC | 0.85-0.97 | 155 | -73 | -0.5% | [-7, +5] | 88.4% | +5.0% | +3.0% | -4.3% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 1,330 | -5,581 | -4.2% | [-23, +18] | 8.8% | +60.1% | +31.2% | -17.8% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 1,699 | -6,002 | -3.5% | [-13, +7] | 21.8% | +25.2% | +9.2% | -10.1% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 2,180 | +22,619 | +10.4% | [+5, +15] | 44.4% | +14.4% | +22.8% | +0.2% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 2,276 | +10,585 | +4.7% | [+1, +8] | 62.8% | +9.5% | +5.8% | +3.1% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 1,553 | +1,072 | +0.7% | [-3, +4] | 77.4% | +6.7% | +0.3% | +1.5% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 334 | +23 | +0.1% | [-4, +4] | 88.0% | +4.8% | -1.6% | +4.5% |
| 5m | BTC | 0.03-0.15 | 253 | +7,963 | +31.5% | [-5, +74] | 13.4% | +64.2% | +62.6% | +5.6% |
| 5m | BTC | 0.15-0.3 | 399 | -1,013 | -2.5% | [-18, +15] | 22.8% | +35.3% | +6.1% | -11.9% |
| 5m | BTC | 0.3-0.5 | 636 | +7,300 | +11.5% | [+3, +20] | 45.6% | +23.2% | +14.3% | +6.8% |
| 5m | BTC | 0.5-0.7 | 845 | +5,177 | +6.1% | [+1, +11] | 64.4% | +13.1% | +5.9% | +6.4% |
| 5m | BTC | 0.7-0.85 | 719 | +233 | +0.3% | [-3, +4] | 78.0% | +8.4% | +1.4% | -1.4% |
| 5m | BTC | 0.85-0.97 | 258 | +1,085 | +4.2% | [+1, +7] | 92.6% | +5.3% | +5.8% | +1.4% |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 685 | +894 | +1.3% | [-20, +25] | 9.5% | +63.4% | +52.6% | -37.0% |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 1,221 | +17,668 | +14.5% | [+5, +25] | 25.7% | +29.4% | +22.8% | +7.5% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 2,282 | +17,944 | +7.9% | [+3, +12] | 43.9% | +19.0% | +13.6% | +2.4% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 3,058 | +13,931 | +4.6% | [+2, +7] | 62.9% | +12.2% | +4.6% | +4.5% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 2,461 | +7,068 | +2.9% | [+1, +5] | 79.7% | +7.8% | +3.6% | +2.0% |
| 5m | ETH/SOL/XRP | 0.85-0.97 | 752 | +978 | +1.3% | [-1, +3] | 89.4% | +5.2% | -0.3% | +3.7% |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 462 | -2,989 | -6.5% | [-20, +9] | 39.2% | +34.4% | -1.0% | -12.3% |
| 15m | BTC | 3-6 | 699 | +3,135 | +4.5% | [-11, +21] | 40.6% | +28.3% | +12.7% | -6.6% |
| 15m | BTC | 6-10 | 859 | -8,226 | -9.6% | [-18, -1] | 47.4% | +17.2% | +1.5% | -24.5% |
| 15m | BTC | 10-14 | 692 | +14 | +0.0% | [-6, +7] | 61.7% | +9.4% | +5.3% | -8.5% |
| 15m | ETH/SOL/XRP | 1-3 | 1,390 | +4,234 | +3.0% | [-8, +14] | 39.3% | +32.6% | +19.4% | -9.3% |
| 15m | ETH/SOL/XRP | 3-6 | 2,299 | +4,880 | +2.1% | [-6, +11] | 36.5% | +27.8% | +12.7% | -5.4% |
| 15m | ETH/SOL/XRP | 6-10 | 2,916 | +10,546 | +3.6% | [-2, +10] | 47.4% | +17.3% | +8.1% | -0.5% |
| 15m | ETH/SOL/XRP | 10-14 | 2,767 | +3,057 | +1.1% | [-3, +5] | 58.4% | +10.2% | +7.3% | -7.4% |
| 5m | BTC | 1-3 | 1,976 | +16,158 | +8.2% | [+2, +15] | 55.0% | +22.8% | +13.9% | +0.5% |
| 5m | BTC | 3-6 | 1,134 | +4,588 | +4.0% | [-1, +10] | 59.3% | +16.3% | +4.3% | +3.7% |
| 5m | ETH/SOL/XRP | 1-3 | 6,565 | +39,055 | +5.9% | [+3, +9] | 55.4% | +19.8% | +11.7% | +0.3% |
| 5m | ETH/SOL/XRP | 3-6 | 3,894 | +19,428 | +5.0% | [+2, +8] | 59.0% | +13.7% | +8.2% | +1.4% |

### blend S−10s (muestra completa, cross-fit)


**P&L/$ (n) — ask todo**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -24.4% (105) | +5.2% (28) | -0.7% (5) | +65.5% (3) | -15.3% (48) | +14.9% (19) | +23.1% (4) | +64.2% (3) |
| eth 15m | -11.3% (1258) | -10.0% (298) | +61.0% (18) | +71.2% (2) | -17.0% (623) | +0.6% (132) | +67.5% (12) | -100.0% (1) |
| sol 15m | -2.9% (471) | -21.7% (57) | -55.9% (4) | – (0) | -25.6% (165) | -10.1% (28) | +74.7% (1) | – (0) |
| xrp 15m | +11.0% (272) | +3.2% (31) | +128.6% (1) | – (0) | -9.4% (86) | +61.2% (11) | – (0) | – (0) |
| btc 5m | +37.3% (284) | +43.8% (117) | +51.7% (28) | +62.5% (3) | +43.4% (164) | +60.8% (83) | +51.7% (24) | +29.1% (2) |
| eth 5m | +14.6% (253) | +32.2% (57) | +36.6% (11) | – (0) | +34.8% (106) | +15.8% (37) | -4.1% (7) | – (0) |
| sol 5m | +7.1% (576) | +17.6% (133) | +21.0% (16) | +65.1% (4) | +11.5% (273) | +0.9% (68) | +37.5% (12) | +50.0% (3) |
| xrp 5m | +8.4% (417) | +8.9% (110) | +75.9% (23) | +79.4% (1) | +12.0% (209) | +12.4% (67) | +28.2% (13) | +77.8% (1) |
| TODOS | +1.8% (3636) | +7.6% (831) | +46.5% (106) | +66.6% (13) | +0.1% (1674) | +16.4% (445) | +41.2% (73) | +37.8% (10) |

**P&L/$ (n) — ask 0.25-0.75**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | +3.3% (47) | +22.6% (22) | -0.7% (5) | +65.5% (3) | +15.2% (32) | +20.8% (17) | +23.1% (4) | +64.2% (3) |
| eth 15m | -10.1% (398) | -2.0% (108) | +31.8% (14) | +71.2% (2) | -12.0% (197) | +7.0% (56) | +56.8% (10) | -100.0% (1) |
| sol 15m | +1.8% (134) | -14.0% (30) | -11.9% (2) | – (0) | +0.2% (65) | +7.5% (18) | +74.7% (1) | – (0) |
| xrp 15m | +29.0% (107) | +10.9% (17) | +128.6% (1) | – (0) | +1.9% (51) | -17.6% (6) | – (0) | – (0) |
| btc 5m | +14.8% (194) | +26.3% (95) | +57.3% (27) | +62.5% (3) | +26.2% (123) | +40.5% (72) | +58.3% (23) | +29.1% (2) |
| eth 5m | +14.3% (127) | +30.4% (44) | +50.2% (10) | – (0) | +32.6% (69) | +18.2% (29) | +11.8% (6) | – (0) |
| sol 5m | +12.5% (257) | +15.8% (79) | +29.1% (15) | +65.1% (4) | +17.5% (146) | +5.4% (50) | +50.0% (11) | +50.0% (3) |
| xrp 5m | +13.1% (244) | +22.4% (80) | +89.2% (19) | +79.4% (1) | +16.0% (139) | +16.2% (61) | +51.5% (11) | +77.8% (1) |
| TODOS | +7.0% (1508) | +14.6% (475) | +50.8% (93) | +66.6% (13) | +10.3% (822) | +17.7% (309) | +49.5% (66) | +37.8% (10) |

**P&L/$ (n) — ask 0.5-0.95**

| grupo | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | -13.6% (17) | -8.5% (13) | -0.7% (5) | +65.5% (3) | -14.3% (17) | -16.7% (11) | +23.1% (4) | +64.2% (3) |
| eth 15m | +11.4% (24) | +3.8% (11) | – (0) | – (0) | +7.7% (14) | -4.2% (5) | – (0) | – (0) |
| sol 15m | +8.6% (11) | +11.4% (6) | +76.2% (1) | – (0) | +16.8% (9) | -11.1% (4) | +74.7% (1) | – (0) |
| xrp 15m | +13.9% (20) | +11.0% (1) | – (0) | – (0) | -14.6% (10) | +10.4% (1) | – (0) | – (0) |
| btc 5m | +5.5% (75) | +6.3% (33) | +16.1% (8) | – (0) | +14.6% (45) | +9.8% (26) | +31.6% (7) | – (0) |
| eth 5m | +31.0% (34) | +23.8% (14) | +44.1% (4) | – (0) | +37.9% (20) | +38.6% (11) | +91.5% (2) | – (0) |
| sol 5m | +20.5% (40) | +47.8% (15) | +46.4% (4) | +97.0% (1) | +33.5% (24) | +43.5% (10) | +45.0% (4) | +95.1% (1) |
| xrp 5m | +11.6% (53) | +13.7% (21) | +72.0% (9) | +79.4% (1) | +13.9% (33) | +29.4% (17) | +67.7% (8) | +77.8% (1) |
| TODOS | +12.1% (274) | +13.6% (114) | +39.1% (31) | +74.6% (5) | +14.8% (172) | +16.2% (85) | +49.7% (26) | +73.1% (5) |

**Detalle hs 0.01, min_edge 0.03, ask todo**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 19 | 17 | +282 | +14.9% | [-28, +60] | 57.9% | +9.4% | 0.535 |
| eth 15m | 132 | 91 | +85 | +0.6% | [-35, +41] | 28.0% | +16.8% | 0.235 |
| sol 15m | 28 | 28 | -282 | -10.1% | [-56, +41] | 28.6% | +15.4% | 0.270 |
| xrp 15m | 11 | 11 | +673 | +61.2% | [-35, +184] | 45.5% | +12.0% | 0.340 |
| btc 5m | 83 | 68 | +5,047 | +60.8% | [+29, +93] | 62.7% | +11.5% | 0.390 |
| eth 5m | 37 | 36 | +584 | +15.8% | [-23, +58] | 48.6% | +13.6% | 0.395 |
| sol 5m | 68 | 67 | +59 | +0.9% | [-26, +31] | 38.2% | +14.2% | 0.315 |
| xrp 5m | 67 | 67 | +828 | +12.4% | [-13, +39] | 47.8% | +11.7% | 0.385 |
| TODOS | 445 | 385 | +7,276 | +16.4% | [+2, +32] | 42.5% | +13.9% | 0.320 |

**Detalle hs 0.01, min_edge 0.03, ask 0.25-0.75**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 17 | 16 | +354 | +20.8% | [-25, +66] | 58.8% | +9.4% | 0.535 |
| eth 15m | 56 | 49 | +391 | +7.0% | [-24, +41] | 39.3% | +12.1% | 0.330 |
| sol 15m | 18 | 18 | +134 | +7.5% | [-46, +63] | 38.9% | +11.0% | 0.333 |
| xrp 15m | 6 | 6 | -105 | -17.6% | [-100, +65] | 33.3% | +10.0% | 0.362 |
| btc 5m | 72 | 59 | +2,915 | +40.5% | [+14, +69] | 61.1% | +10.7% | 0.425 |
| eth 5m | 29 | 28 | +527 | +18.2% | [-20, +57] | 51.7% | +10.6% | 0.425 |
| sol 5m | 50 | 49 | +268 | +5.4% | [-22, +31] | 46.0% | +12.0% | 0.362 |
| xrp 5m | 61 | 61 | +987 | +16.2% | [-10, +42] | 50.8% | +10.6% | 0.390 |
| TODOS | 309 | 286 | +5,470 | +17.7% | [+5, +31] | 49.8% | +11.1% | 0.385 |

**Detalle hs 0.01, min_edge 0.03, ask 0.5-0.95**

| grupo | n | mercados | P&L $ | P&L/$ | IC90 P&L/$ (%) | acierto | P&L/$ esperado | ask mediana |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| btc 15m | 11 | 10 | -183 | -16.7% | [-56, +30] | 54.5% | +9.3% | 0.655 |
| eth 15m | 5 | 5 | -21 | -4.2% | [-62, +58] | 60.0% | +6.4% | 0.625 |
| sol 15m | 4 | 4 | -44 | -11.1% | [-100, +76] | 50.0% | +7.8% | 0.555 |
| xrp 15m | 1 | 1 | +10 | +10.4% | [+10, +10] | 100.0% | +4.8% | 0.905 |
| btc 5m | 26 | 24 | +256 | +9.8% | [-16, +37] | 69.2% | +7.0% | 0.613 |
| eth 5m | 11 | 11 | +424 | +38.6% | [+2, +69] | 81.8% | +7.3% | 0.570 |
| sol 5m | 10 | 10 | +435 | +43.5% | [+4, +79] | 80.0% | +9.0% | 0.542 |
| xrp 5m | 17 | 17 | +499 | +29.4% | [-1, +57] | 76.5% | +8.2% | 0.585 |
| TODOS | 85 | 82 | +1,377 | +16.2% | [+1, +30] | 70.6% | +7.8% | 0.585 |

**¿Dónde gana o pierde? hs 0.01, min_edge 0.03, ask todo — por ask del lado comprado**

| ventana | activo | ask | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 0.15-0.3 | 1 | -100 | -100.0% | [-100, -100] | 0.0% | +14.2% | – | -100.0% |
| 15m | BTC | 0.3-0.5 | 7 | +566 | +80.8% | [+6, +154] | 71.4% | +8.8% | – | +80.8% |
| 15m | BTC | 0.5-0.7 | 9 | -112 | -12.4% | [-56, +38] | 55.6% | +10.1% | – | -12.4% |
| 15m | BTC | 0.7-0.85 | 2 | -72 | -35.8% | [-100, +28] | 50.0% | +5.7% | – | -35.8% |
| 15m | ETH/SOL/XRP | 0.03-0.15 | 18 | -1,800 | -100.0% | [-100, -100] | 0.0% | +30.5% | – | -100.0% |
| 15m | ETH/SOL/XRP | 0.15-0.3 | 99 | +1,642 | +16.6% | [-29, +62] | 24.2% | +17.2% | – | +16.6% |
| 15m | ETH/SOL/XRP | 0.3-0.5 | 44 | +688 | +15.6% | [-17, +51] | 45.5% | +10.4% | – | +15.6% |
| 15m | ETH/SOL/XRP | 0.5-0.7 | 8 | -97 | -12.2% | [-59, +35] | 50.0% | +7.2% | – | -12.2% |
| 15m | ETH/SOL/XRP | 0.7-0.85 | 1 | +32 | +32.1% | [+32, +32] | 100.0% | +5.3% | – | +32.1% |
| 15m | ETH/SOL/XRP | 0.85-0.97 | 1 | +10 | +10.4% | [+10, +10] | 100.0% | +4.8% | – | +10.4% |
| 5m | BTC | 0.15-0.3 | 18 | +2,240 | +124.5% | [+41, +225] | 50.0% | +16.6% | +63.6% | +220.0% |
| 5m | BTC | 0.3-0.5 | 39 | +2,551 | +65.4% | [+31, +99] | 64.1% | +12.2% | +67.4% | +63.1% |
| 5m | BTC | 0.5-0.7 | 20 | +183 | +9.2% | [-22, +41] | 65.0% | +7.0% | -3.8% | +28.6% |
| 5m | BTC | 0.7-0.85 | 6 | +72 | +12.1% | [-31, +37] | 83.3% | +6.9% | +27.9% | +8.9% |
| 5m | ETH/SOL/XRP | 0.03-0.15 | 6 | -600 | -100.0% | [-100, -100] | 0.0% | +41.8% | – | -100.0% |
| 5m | ETH/SOL/XRP | 0.15-0.3 | 49 | -411 | -8.4% | [-52, +38] | 20.4% | +16.0% | – | -8.4% |
| 5m | ETH/SOL/XRP | 0.3-0.5 | 79 | +1,123 | +14.2% | [-8, +37] | 45.6% | +11.5% | – | +14.2% |
| 5m | ETH/SOL/XRP | 0.5-0.7 | 32 | +1,287 | +40.2% | [+17, +62] | 78.1% | +8.7% | +82.7% | +38.9% |
| 5m | ETH/SOL/XRP | 0.7-0.85 | 6 | +72 | +12.0% | [-31, +37] | 83.3% | +5.5% | – | +12.0% |

**Ídem por τ**

| ventana | activo | tau (min) | n | P&L $ | P&L/$ | IC90 (%) | acierto | esperado | P&L/$ 1ª mitad | P&L/$ 2ª mitad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | BTC | 1-3 | 11 | -183 | -16.7% | [-55, +27] | 54.5% | +9.9% | – | -16.7% |
| 15m | BTC | 3-6 | 4 | +439 | +109.7% | [+15, +196] | 75.0% | +8.3% | – | +109.7% |
| 15m | BTC | 6-10 | 3 | +127 | +42.2% | [-32, +117] | 66.7% | +9.9% | – | +42.2% |
| 15m | BTC | 10-14 | 1 | -100 | -100.0% | [-100, -100] | 0.0% | +6.3% | – | -100.0% |
| 15m | ETH/SOL/XRP | 1-3 | 64 | -50 | -0.8% | [-34, +31] | 35.9% | +16.3% | – | -0.8% |
| 15m | ETH/SOL/XRP | 3-6 | 63 | -946 | -15.0% | [-51, +23] | 20.6% | +16.2% | – | -15.0% |
| 15m | ETH/SOL/XRP | 6-10 | 37 | +1,771 | +47.9% | [-24, +121] | 32.4% | +17.1% | – | +47.9% |
| 15m | ETH/SOL/XRP | 10-14 | 7 | -299 | -42.8% | [-100, +15] | 28.6% | +11.4% | – | -42.8% |
| 5m | BTC | 1-3 | 61 | +4,084 | +66.9% | [+35, +100] | 65.6% | +11.6% | +53.1% | +84.3% |
| 5m | BTC | 3-6 | 22 | +963 | +43.8% | [-9, +97] | 54.5% | +11.4% | +26.5% | +61.1% |
| 5m | ETH/SOL/XRP | 1-3 | 136 | -504 | -3.7% | [-22, +16] | 39.7% | +13.5% | +82.7% | -4.3% |
| 5m | ETH/SOL/XRP | 3-6 | 36 | +1,974 | +54.8% | [+15, +96] | 61.1% | +11.5% | – | +54.8% |

### 3a. Reglas candidatas (hs 0.01; S−10s = información igualada con el mid)

Celdas: P&L/$ (n operaciones) [IC90 %] y P&L/$ esperado por el modelo. *2ª mitad* = fuera de muestra estricto (λ, w de la 1ª mitad); *completa/cross-fit* = 14 días, cada mitad con parámetros de la otra.

| regla | muestra | 5m | 15m | BTC 5m | todos |
|---|---:|---:|---:|---:|---:|
| A  modelo actual S−10s, ask todo, edge≥0.03 | 2ª mitad | -7.1% (n 15135) [-11, -3] esp +69% | -9.2% (n 17972) [-15, -3] esp +52% | -3.1% (n 3521) [-11, +5] esp +64% | -8.2% (n 33107) [-12, -4] esp +60% |
| A  modelo actual S−10s, ask todo, edge≥0.03 | completa/cross-fit | -7.0% (n 30385) [-10, -4] esp +71% | -3.4% (n 36465) [-8, +1] esp +52% | -5.7% (n 7174) [-11, -0] esp +66% | -5.1% (n 66850) [-8, -2] esp +61% |
| B  modelo actual S−10s, ask 0.30–0.85, edge≥0.05 | 2ª mitad | +7.0% (n 5237) [+4, +10] esp +29% | -2.4% (n 4863) [-8, +4] esp +23% | +4.6% (n 1253) [-2, +11] esp +28% | +2.5% (n 10100) [-1, +6] esp +26% |
| B  modelo actual S−10s, ask 0.30–0.85, edge≥0.05 | completa/cross-fit | +4.4% (n 10690) [+2, +7] esp +30% | +1.2% (n 10053) [-3, +5] esp +23% | +2.3% (n 2688) [-2, +7] esp +30% | +2.8% (n 20743) [+1, +5] esp +26% |
| C  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.05 | 2ª mitad | +5.3% (n 2712) [+2, +8] esp +17% | +5.4% (n 1343) [+0, +11] esp +15% | +4.5% (n 508) [-2, +11] esp +17% | +5.3% (n 4055) [+3, +8] esp +16% |
| C  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.05 | completa/cross-fit | +7.9% (n 6092) [+6, +10] esp +17% | +9.7% (n 3314) [+6, +13] esp +15% | +6.2% (n 1412) [+2, +10] esp +19% | +8.5% (n 9406) [+7, +10] esp +16% |
| D  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.08 | 2ª mitad | +9.7% (n 1191) [+5, +14] esp +24% | +11.8% (n 397) [+2, +21] esp +23% | +9.7% (n 226) [-1, +20] esp +25% | +10.2% (n 1588) [+6, +14] esp +24% |
| D  reesc. K-TWAP S−10s, ask 0.30–0.85, edge≥0.08 | completa/cross-fit | +13.8% (n 2841) [+11, +17] esp +24% | +13.3% (n 1028) [+7, +18] esp +22% | +9.9% (n 720) [+4, +16] esp +26% | +13.7% (n 3869) [+11, +16] esp +24% |
| E  = C con τ ≤ 6 min | 2ª mitad | +5.3% (n 2712) [+2, +8] esp +17% | +15.8% (n 565) [+7, +24] esp +18% | +4.5% (n 508) [-2, +11] esp +17% | +7.1% (n 3277) [+4, +10] esp +17% |
| E  = C con τ ≤ 6 min | completa/cross-fit | +7.9% (n 6092) [+6, +10] esp +17% | +15.5% (n 1220) [+10, +21] esp +17% | +6.2% (n 1412) [+2, +10] esp +19% | +9.2% (n 7312) [+7, +11] esp +17% |
| F  blend S−10s (w≈0.3), ask 0.30–0.85, edge≥0.03 | 2ª mitad | +25.9% (n 147) [+12, +42] esp +10% | +14.2% (n 71) [-10, +39] esp +10% | +45.4% (n 31) [+17, +76] esp +9% | +22.1% (n 218) [+9, +35] esp +10% |
| F  blend S−10s (w≈0.3), ask 0.30–0.85, edge≥0.03 | completa/cross-fit | +29.1% (n 182) [+15, +44] esp +10% | +14.2% (n 71) [-10, +39] esp +10% | +43.2% (n 65) [+18, +70] esp +10% | +24.9% (n 253) [+12, +39] esp +10% |

### 3b. Modelo vs blend vs reescalado — solo 2ª mitad (fuera de muestra)

hs 0.01, min_edge 0.03. Celdas: P&L/$ (n) [IC90 %].


**ask todo**

| grupo | modelo | modelo S−10s | blend (modelo S−10s) | modelo K-TWAP S−10s | blend S−10s | reesc. S−10s |
|---|---:|---:|---:|---:|---:|---:|
| btc 15m | +1.3% (3934) [-10, +11] | -8.2% (3526) [-19, +4] | +86.1% (1) [+86, +86] | -10.1% (2129) [-25, +6] | +14.9% (19) [-28, +60] | -13.8% (1153) [-23, -3] |
| eth 15m | -2.7% (4826) [-13, +8] | -11.4% (4568) [-22, -0] | -52.1% (25) [-83, +4] | -12.3% (3805) [-25, +1] | +0.6% (132) [-35, +41] | -15.4% (1700) [-27, -3] |
| sol 15m | -3.7% (5120) [-15, +8] | -9.0% (5025) [-20, +4] | -17.7% (83) [-46, +13] | -9.2% (4359) [-22, +5] | -10.1% (28) [-56, +41] | -2.0% (1542) [-15, +13] |
| xrp 15m | +2.1% (4994) [-8, +15] | -7.9% (4853) [-19, +5] | +4.8% (330) [-23, +33] | -2.1% (4097) [-16, +13] | +61.2% (11) [-35, +184] | +3.3% (1574) [-9, +17] |
| btc 5m | +5.9% (3652) [-1, +13] | -3.1% (3521) [-11, +5] | -100.0% (1) [-100, -100] | -5.9% (2285) [-16, +4] | +77.6% (38) [+39, +116] | +1.6% (1279) [-6, +9] |
| eth 5m | +1.1% (3936) [-6, +7] | -10.3% (3802) [-18, -3] | -34.0% (25) [-71, +5] | -13.5% (2910) [-21, -5] | +15.8% (37) [-23, +58] | -2.0% (1673) [-7, +3] |
| sol 5m | +2.8% (3965) [-5, +10] | -9.8% (3910) [-18, -2] | +44.4% (8) [-39, +110] | -11.8% (3165) [-21, -3] | +0.9% (68) [-26, +31] | +1.3% (1741) [-4, +7] |
| xrp 5m | +4.2% (4010) [-3, +12] | -5.0% (3902) [-13, +3] | – (0) | -7.5% (3065) [-16, +1] | +11.3% (66) [-14, +38] | +2.6% (1721) [-3, +8] |
| TODOS | +1.1% (34437) [-3, +5] | -8.2% (33107) [-12, -4] | -3.6% (473) [-24, +16] | -8.9% (25815) [-13, -4] | +12.8% (399) [-3, +28] | -2.8% (12383) [-6, +0] |

**ask 0.25-0.75**

| grupo | modelo | modelo S−10s | blend (modelo S−10s) | modelo K-TWAP S−10s | blend S−10s | reesc. S−10s |
|---|---:|---:|---:|---:|---:|---:|
| btc 15m | +3.9% (2200) [-4, +12] | -1.4% (1880) [-12, +9] | +86.1% (1) [+86, +86] | -0.2% (699) [-12, +12] | +20.8% (17) [-25, +66] | -0.9% (586) [-10, +9] |
| eth 15m | +6.0% (2597) [-2, +14] | -4.2% (2307) [-14, +5] | -29.5% (17) [-75, +48] | -9.1% (1483) [-18, -0] | +7.0% (56) [-24, +41] | -9.2% (968) [-18, -1] |
| sol 15m | +4.8% (2613) [-3, +14] | -1.7% (2455) [-11, +8] | +1.3% (62) [-30, +33] | -2.5% (1668) [-11, +7] | +7.5% (18) [-46, +63] | +3.3% (888) [-5, +12] |
| xrp 15m | +8.2% (2539) [+0, +16] | -1.4% (2331) [-11, +8] | +10.4% (207) [-19, +39] | +8.1% (1497) [-0, +17] | -17.6% (6) [-100, +65] | +9.1% (896) [+1, +18] |
| btc 5m | +12.8% (1924) [+7, +18] | +3.1% (1777) [-4, +9] | – (0) | +3.4% (818) [-5, +12] | +52.7% (31) [+20, +85] | +3.7% (738) [-2, +10] |
| eth 5m | +12.0% (2074) [+6, +17] | +0.7% (1938) [-5, +7] | -25.0% (22) [-65, +18] | -1.8% (1165) [-9, +5] | +18.2% (29) [-20, +57] | +2.5% (1027) [-3, +8] |
| sol 5m | +12.2% (2008) [+7, +18] | -0.6% (1908) [-6, +6] | +65.0% (7) [-20, +128] | +1.2% (1222) [-5, +8] | +5.4% (50) [-22, +31] | +1.1% (1132) [-4, +6] |
| xrp 5m | +16.2% (2018) [+11, +21] | +6.0% (1887) [+0, +12] | – (0) | +3.3% (1247) [-3, +10] | +15.1% (60) [-11, +41] | +2.7% (1150) [-2, +8] |
| TODOS | +9.1% (17973) [+7, +12] | -0.2% (16483) [-3, +3] | +5.5% (316) [-14, +26] | +0.1% (9799) [-3, +3] | +15.4% (267) [+4, +28] | +1.5% (7385) [-1, +4] |

**ask 0.5-0.95**

| grupo | modelo | modelo S−10s | blend (modelo S−10s) | modelo K-TWAP S−10s | blend S−10s | reesc. S−10s |
|---|---:|---:|---:|---:|---:|---:|
| btc 15m | -1.4% (793) [-9, +6] | -9.6% (564) [-20, +1] | +86.1% (1) [+86, +86] | -4.8% (129) [-18, +8] | -16.7% (11) [-56, +30] | -0.4% (538) [-7, +7] |
| eth 15m | +4.5% (760) [-3, +12] | -4.1% (543) [-14, +6] | -68.1% (6) [-100, -4] | -10.7% (108) [-25, +3] | -4.2% (5) [-62, +58] | -1.6% (605) [-8, +5] |
| sol 15m | +8.0% (696) [+0, +16] | -1.0% (494) [-11, +9] | +43.7% (19) [+11, +66] | +1.3% (95) [-14, +18] | -11.1% (4) [-100, +76] | +7.4% (458) [+1, +14] |
| xrp 15m | +9.6% (736) [+2, +17] | -3.1% (538) [-14, +8] | -6.2% (50) [-35, +19] | +6.8% (105) [-7, +20] | +10.4% (1) [+10, +10] | +3.4% (473) [-4, +10] |
| btc 5m | +12.3% (887) [+8, +16] | +5.5% (691) [-0, +11] | – (0) | +3.1% (202) [-6, +13] | +21.0% (13) [-12, +50] | +2.8% (713) [-1, +7] |
| eth 5m | +13.1% (908) [+9, +18] | +1.0% (713) [-5, +7] | +13.4% (5) [-62, +89] | +12.2% (210) [+3, +21] | +38.6% (11) [+2, +69] | +1.3% (901) [-3, +5] |
| sol 5m | +15.1% (877) [+11, +20] | +4.5% (676) [-1, +11] | -5.2% (2) [-100, +90] | +6.5% (204) [-3, +17] | +43.5% (10) [+4, +79] | +3.1% (1040) [-1, +7] |
| xrp 5m | +16.4% (881) [+12, +21] | +10.3% (680) [+5, +16] | – (0) | +6.6% (246) [-3, +16] | +26.0% (16) [-5, +54] | +5.9% (964) [+2, +10] |
| TODOS | +10.0% (6538) [+8, +12] | +1.0% (4899) [-2, +4] | +3.1% (83) [-18, +22] | +4.0% (1299) [+0, +8] | +18.5% (71) [+3, +33] | +2.8% (5692) [+1, +4] |

**Rejilla completa, 2ª mitad, todos los grupos juntos**

| prob | rango ask | hs0.005 e0.02 | hs0.005 e0.03 | hs0.005 e0.05 | hs0.005 e0.08 | hs0.01 e0.02 | hs0.01 e0.03 | hs0.01 e0.05 | hs0.01 e0.08 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| modelo | todo | +2.2% (39682) | +3.4% (35958) | +5.6% (28829) | +12.3% (19756) | +0.1% (38150) | +1.1% (34437) | +4.0% (27337) | +10.2% (18604) |
| modelo | 0.25-0.75 | +8.8% (21030) | +9.9% (18897) | +12.7% (14899) | +17.4% (10079) | +8.2% (19990) | +9.1% (17973) | +12.3% (14067) | +16.7% (9510) |
| modelo | 0.5-0.95 | +9.5% (8204) | +10.4% (6970) | +11.9% (5008) | +14.9% (3020) | +9.2% (7660) | +10.0% (6538) | +11.9% (4670) | +15.2% (2825) |
| modelo S−10s | todo | -5.4% (38964) | -5.3% (34737) | -4.9% (27000) | -3.0% (17524) | -8.1% (37307) | -8.2% (33107) | -7.2% (25415) | -4.5% (16285) |
| modelo S−10s | 0.25-0.75 | +1.3% (19993) | +1.1% (17453) | +1.9% (13126) | +4.7% (8220) | -0.2% (18886) | -0.2% (16483) | +1.3% (12259) | +3.6% (7712) |
| modelo S−10s | 0.5-0.95 | +2.0% (6532) | +2.2% (5283) | +1.6% (3539) | +2.6% (1973) | +1.3% (6007) | +1.0% (4899) | +0.5% (3248) | +1.5% (1840) |
| blend (modelo S−10s) | todo | +5.6% (2294) | +1.5% (770) | +6.3% (163) | +16.8% (26) | +1.5% (1337) | -3.6% (473) | +18.3% (111) | +27.5% (21) |
| blend (modelo S−10s) | 0.25-0.75 | +9.6% (1314) | +1.5% (476) | +4.8% (110) | +45.6% (20) | +7.3% (806) | +5.5% (316) | +11.8% (81) | +57.5% (17) |
| blend (modelo S−10s) | 0.5-0.95 | +2.6% (271) | +4.0% (113) | +12.4% (35) | +12.9% (4) | +4.4% (171) | +3.1% (83) | +5.3% (28) | +62.4% (2) |
| modelo K-TWAP S−10s | todo | -5.9% (33765) | -5.6% (28237) | -5.5% (17761) | -5.3% (6446) | -9.0% (31367) | -8.9% (25815) | -7.9% (15487) | -9.7% (5267) |
| modelo K-TWAP S−10s | 0.25-0.75 | +1.6% (14683) | +1.8% (11150) | +4.1% (5868) | +8.4% (1818) | -0.1% (13024) | +0.1% (9799) | +2.1% (5005) | +7.2% (1534) |
| modelo K-TWAP S−10s | 0.5-0.95 | +5.4% (2323) | +5.4% (1527) | +5.1% (732) | +14.2% (265) | +4.0% (1913) | +4.0% (1299) | +8.1% (621) | +14.4% (236) |
| blend S−10s | todo | +0.5% (3492) | +4.7% (768) | +48.2% (90) | +52.6% (11) | -2.8% (1589) | +12.8% (399) | +40.1% (60) | +24.5% (9) |
| blend S−10s | 0.25-0.75 | +6.0% (1386) | +13.1% (421) | +51.8% (78) | +52.6% (11) | +8.2% (748) | +15.4% (267) | +47.5% (54) | +24.5% (9) |
| blend S−10s | 0.5-0.95 | +12.9% (229) | +14.9% (97) | +47.3% (27) | +74.6% (5) | +12.9% (147) | +18.5% (71) | +54.9% (23) | +73.1% (5) |
| reesc. S−10s | todo | -1.4% (21443) | -1.4% (14950) | +2.2% (7004) | +10.1% (2387) | -3.2% (17918) | -2.8% (12383) | +2.1% (5795) | +9.8% (2031) |
| reesc. S−10s | 0.25-0.75 | +1.8% (12144) | +2.2% (8797) | +4.5% (4478) | +10.3% (1825) | +1.1% (10225) | +1.5% (7385) | +4.2% (3805) | +10.2% (1562) |
| reesc. S−10s | 0.5-0.95 | +2.1% (9466) | +2.5% (6717) | +3.8% (3290) | +6.1% (1157) | +1.8% (7952) | +2.8% (5692) | +2.4% (2797) | +5.2% (993) |

## 4. Liquidez (volumeNum por mercado, USDC)

| grupo | mercados | volumen mediano $ | p25 $ | p75 $ | media $ |
|---|---:|---:|---:|---:|---:|
| btc 15m | 1,344 | 24,340 | 18,379 | 32,532 | 28,003 |
| eth 15m | 1,344 | 4,381 | 2,998 | 6,250 | 4,960 |
| sol 15m | 1,344 | 966 | 609 | 1,481 | 1,233 |
| xrp 15m | 1,344 | 644 | 369 | 1,068 | 908 |
| btc 5m | 4,032 | 41,725 | 32,172 | 53,857 | 43,884 |
| eth 5m | 4,032 | 2,579 | 1,063 | 3,933 | 2,817 |
| sol 5m | 4,032 | 462 | 0 | 882 | 615 |
| xrp 5m | 4,032 | 112 | 0 | 475 | 300 |

CSV en `reports/edge_study/` (`pnl_grid.csv` = rejilla completa prob × muestra × half_spread × min_edge × rango × grupo).

