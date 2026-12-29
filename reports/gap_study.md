# Cuánto se acerca Binance al precio con el que liquida Polymarket

Generado por `scripts/gap_study.py`. 2026-11-13 14:30 → 2026-11-27 14:30 UTC, BTC, ETH, SOL, XRP: 16.132 precios oficiales, uno cada 5 minutos por moneda. El precio oficial es la media de 60 s de Chainlink; el nuestro, la media de 60 s de Binance menos lo que Binance se separaba en los límites anteriores.

## Cuántos segundos va Chainlink por detrás

Error típico en puntos básicos (0,01 %), primera mitad de los días, contando cada límite nuevo por la mitad.

| Retraso (s) | BTC | ETH | SOL | XRP |
|---:|---:|---:|---:|---:|
| -2 | 0,89 | 1,08 | 1,22 | 1,06 |
| -1 | 0,76 | 0,91 | 1,04 | 0,89 |
| 0 | 0,64 | 0,75 | 0,86 | 0,73 |
| 1 | 0,53 | 0,59 | 0,69 | 0,58 |
| 2 | 0,42 | 0,44 | 0,53 | 0,47 |
| **3** | 0,36 | 0,35 | 0,43 | 0,42 |
| 4 | 0,34 | 0,35 | 0,42 | 0,45 |
| 5 | 0,38 | 0,44 | 0,51 | 0,56 |
| 6 | 0,47 | 0,59 | 0,66 | 0,71 |
| 7 | 0,59 | 0,77 | 0,83 | 0,87 |
| 8 | 0,72 | 0,95 | 1,02 | 1,05 |

## Cuánto cuenta cada límite nuevo

Con 3 s de retraso, primera mitad de los días.

| Peso | BTC | ETH | SOL | XRP |
|---:|---:|---:|---:|---:|
| 1,00 | 0,37 | 0,36 | 0,48 | 0,45 |
| 0,70 | 0,35 | 0,34 | 0,44 | 0,42 |
| **0,50** | 0,36 | 0,35 | 0,43 | 0,42 |
| 0,35 | 0,38 | 0,37 | 0,44 | 0,43 |
| 0,25 | 0,41 | 0,40 | 0,47 | 0,45 |
| 0,15 | 0,48 | 0,47 | 0,52 | 0,51 |

## Con lo que usa el simulador: 3 s y 0,50

Segunda mitad de los días (2026-11-20 14:30 → 2026-11-27 14:30), que no ha servido para elegir nada.

| Moneda | Límites | Binance por encima (pb) | Error típico (pb) | El 95 % por debajo de | El mayor | Error / movimiento típico en 5 min | Mismo resultado que Polymarket |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTC | 2.017 | 9,4 a 24,3 | **0,47** | 0,99 | 2,64 | 2,0 % | 99,1 % |
| ETH | 2.017 | 9,6 a 24,7 | **0,46** | 0,89 | 3,68 | 1,7 % | 99,1 % |
| SOL | 2.017 | 8,7 a 24,8 | **0,53** | 1,06 | 2,76 | 2,0 % | 99,1 % |
| XRP | 2.017 | 8,4 a 24,3 | **0,50** | 1,05 | 2,76 | 2,0 % | 99,3 % |

El mejor par en la primera mitad: 3 s y 0,50 (error medio 0,39 pb); con un segundo más, 0,39.

Un punto básico de BTC a 60.000 $ son 6 $. Esto mide el precio, no si se gana dinero: con el mismo precio, las reglas de entrada siguen sin un respaldo fuera de muestra ([validación](holdout.md)).
