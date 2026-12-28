[← README](../README.es.md) &nbsp;·&nbsp; [In English](CASE_STUDY.md)

# Una ventaja del +10 % que no existía

El modelo da buenas probabilidades. Una regla montada sobre él sacó un **+10,2 % por dólar** en un estudio de dos semanas. Sin cambiar nada, sacó un **−0,0 %** en siete días posteriores que no había visto nunca.

Esta es la versión corta de dos informes: el [estudio](../reports/edge_study.md) y la [comprobación](../reports/holdout.md).

| Cuándo (2026) | Qué | Resultado |
|---|---|---|
| 13–27 nov | **Estudio.** 21.428 mercados, para elegir las reglas | la mejor: +10,2 % |
| 14–21 dic | **Comprobación.** 10.752 mercados nuevos, con las reglas congeladas | **−0,0 %**, intervalo del 90 % [−10, +8] |
| Desde el 21 dic | **Prueba final.** Días apartados | todavía no se miran |

Todo es simulado: no se ha usado dinero real en ningún momento.

## 1. El modelo hace bien lo suyo

Gana a dos modelos más sencillos en [cada uno de los 20 meses](../reports/backtest.md). Eso contesta a una pregunta: ¿son buenas las probabilidades? No dice si son mejores que el precio de la pantalla, que también es una probabilidad, puesta por gente que se juega dinero.

## 2. Dos errores que parecían beneficio

Antes de probar ninguna regla, el estudio encontró dos errores de medida. Cada uno importaba más que el modelo.

- **El precio a batir no es el precio del principio.** Es una media de unos 60 segundos. Con el equivocado, la dirección coincidía con el resultado oficial en el 89–90 % de los mercados; con el bueno, en el 99 %.
- **El precio del mercado llega con un sello de diez segundos tarde.** Emparejarlo con el precio del activo de ese mismo sello le regala al modelo diez segundos de futuro. Con ese regalo, la regla original «ganaba» un 3,7 % por dólar. Con el mismo reloj para los dos, perdía un 5,1 %.

## 3. Lo que quedó

Un modelo corregido, una cuarta parte más estrecho que el original. Solo compraba cuando discrepaba mucho del mercado, y nunca las opciones baratas y casi imposibles. En la segunda semana del estudio, esa regla sacó un +10,2 % por dólar.

El estudio había probado muchos ajustes para llegar ahí, y lo decía: el mejor de muchos siempre parece mejor de lo que es.

## 4. La comprobación

Los mismos umbrales, la misma escala y nada vuelto a ajustar. Siete días nuevos, una sola vez.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/holdout-tall-es-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/holdout-tall-es-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/holdout-wide-es-dark.svg">
  <img src="assets/holdout-wide-es-light.svg" width="100%" alt="Rendimiento por dólar de cinco reglas de entrada, en el estudio y en los siete días nuevos. Las tres que ganaban en noviembre, con un 5,3, un 10,2 y un 7,1 %, dan un −0,9, un −0,0 y un +0,3 % en diciembre, y todos sus intervalos incluyen el cero.">
</picture>

- **Ninguna de las tres ganadoras se distingue de cero.** La regla original, la que el estudio había descartado, siguió perdiendo: −9,6 %.
- **El modelo esperaba un +26 % de su mejor regla.** No sacó nada.
- **El mercado fue mejor en el terreno del propio modelo.** Su precio tuvo una pérdida logarítmica de 0,4716; la mejor versión del modelo, de 0,4757. Cuando los dos se separaban mucho, el error solía ser del modelo.
- **Un rincón tenía buena pinta:** BTC y ETH a 5 minutos, +19,3 % en 118 operaciones. Nueve décimas partes de eso salieron de un solo día. Es una pista para la próxima prueba, no un resultado.

Una comprobación aparte con los días de en medio, con datos menos finos y solo para mercados de 15 minutos, [no lo dejó claro](../reports/holdout_15m.md): +24,8 %, y +5,1 % sin su mejor día.

## 5. Lo que cambió por esto

- El README contesta con un no a «¿ganan al precio del mercado?».
- Las reglas de entrada del simulador no tienen respaldo, y el simulador lo dice.
- Esos siete días están gastados: ya no se puede ajustar nada con ellos.
- La próxima prueba con sentido es la misma regla contra libros de órdenes grabados, en los dos mercados con más liquidez.

## Qué hace falta para fiarse de una cifra

1. **Un calendario.** Qué días son para ajustar, cuáles para comprobar y cuáles para la prueba final. Está en [`EXPERIMENTS.md`](EXPERIMENTS.md).
2. **Un solo reloj.** Cada cifra, usada en el momento en que se podía saber.
3. **Reglas congeladas,** y una sola mirada.
4. **Intervalos honestos.** Cuatro activos que se mueven juntos no son cuatro operaciones: se agrupan por horas.
5. **El mejor día, fuera.** Si la ganancia se va con él, era ese día.
6. **El rival que toca.** Ganar a un modelo sencillo es fácil; el que hay que batir es el precio.
