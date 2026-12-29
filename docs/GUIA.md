# Guía de uso (español)

## Qué es

Un simulador de los mercados «Bitcoin Up or Down» de 5 y 15 minutos de Polymarket, con
dinero ficticio y datos reales. El modelo estima la probabilidad de que BTC cierre la ventana
por encima del precio de apertura (volatilidad HAR + distribución Student-t), la compara con
el order book después de comisiones y simula la compra si hay ventaja suficiente.

**No envía órdenes.** No hay código para firmar transacciones ni conectar wallets. Polymarket
está bloqueado en España desde el 26-may-2026 (la DGOJ abrió expediente sancionador y ordenó
el bloqueo cautelar hasta la resolución definitiva), y sus términos prohíben entrar desde
países restringidos.

## Arrancar el simulador

**Windows:** doble clic en `scripts\simulador.bat`. La primera vez crea el entorno e instala lo
necesario (hace falta Python 3.11 o superior). Después abre el panel en el navegador.

**Con Claude Code:** abre esta carpeta y dile «arranca el simulador». Las instrucciones para
él están en `.claude/CLAUDE.md`.

**A mano:**
```bash
python -m volstack paper --open                    # 15 min, 1.000 $ ficticios, panel en http://127.0.0.1:8765
python -m volstack paper --window 5m --open        # mercados de 5 minutos
python -m volstack paper --reset-balance --balance 500   # empezar de cero con 500 $
python -m volstack paper --min-edge 0.05 --max-trade 25  # más exigente y más pequeño
python -m volstack paper --record                  # además graba libros + precio cada segundo
```

Mientras esté abierta la ventana, simula. Al cerrarla se para; el saldo queda guardado en
`runs/account.json` y sigue donde lo dejaste la próxima vez. Lo que estuviera comprado también:
al volver a abrirlo se liquida con el resultado oficial de Polymarket, o sigue su curso si esa
ventana aún no ha terminado.

Si el ordenador se duerme o se corta la conexión, vuelve a conectarse solo, pide las velas que
faltan y no compra nada hasta tenerlas. Si dice que el reloj va desplazado, ponlo en hora: las
ventanas empiezan y acaban en un segundo exacto.

### El panel

Es un terminal de cristal: todo lo que enseña sale del simulador (lo único decorativo es la
malla tenue que dibuja la superficie del toro y las líneas de flujo del núcleo). Arriba eliges
mercado con un clic o con ← →, y los paneles de detalle cambian con él. Tiene dos temas de
color, ámbar (por defecto) y azul: se cambia con el botón ◐ de la cabecera. Sale en el idioma
del navegador, español o inglés; el botón EN / ES de la cabecera lo cambia y se acuerda.

- **Cabecera y cinta roja:** precio (el de Binance menos lo que se separa del oficial), valor del modelo (FAIR UP),
  precio del mercado y edge neto del mercado elegido; luces de las fuentes de datos. La cinta
  «LIVE FEED» repite las últimas decisiones.
- **Cuenta:** P&L total con dinero ficticio, compra media y mediana, mercados por hora,
  % ganados y dinero en juego. «Lado menor / mayor» es cuánta posición abierta está emparejada
  (UP frente a DOWN). **Edge esperado → real** es lo que el modelo esperaba ganar con las compras
  ya liquidadas frente a lo ganado de verdad: si el real se queda muy por debajo durante cientos
  de mercados, el modelo se cree más listo de lo que es. Abajo, el reparto de las últimas
  compras entre UP y DOWN.
- **Payoff:** qué cobra la posición del mercado elegido si gana UP o si gana DOWN, sobre la
  curva de dónde espera el modelo que cierre el precio (S = precio ahora, K = precio a batir).
- **Modelo vs libro:** la línea es modelo − mercado. En la zona verde compensa comprar UP
  (el modelo vale más que el ask con comisión y umbral); en la roja, DOWN. Los tramos verdes o
  rojos de la línea son los momentos en que había compra.
- **Curva de asks:** la profundidad real del libro del lado con más edge: cuánto dinero cabe a
  cada precio, hasta dónde llega el límite de compra y dónde caería una orden del tope.
- **Retrato de fase:** todos los mercados a la vez. Horizontal, el tiempo de ventana; vertical,
  la distancia al precio a batir medida en volatilidades. El abanico es el cono del modelo
  (50 / 80 / 95 %): cuanto más fuera y más cerca del cierre, más decidido está el mercado.
- **Núcleo (entradas → modelo → veredicto):** el recorrido completo en el mercado elegido.
  - *Izquierda, lo que entra al modelo:* distancia al precio a batir, reloj, volatilidad
    realizada de cada tramo (RV 1, 5, 15 min…), la σ que el modelo prevé hasta el cierre y el
    precio del libro. La que más se ha movido en los últimos segundos se marca en amarillo.
  - *Centro, el toro:* la probabilidad de cada mercado enrollada. Una vuelta al toro es la
    ventana más larga que sigas (15 min) y la vuelta al tubo es P(UP): por fuera el 50 %, hacia
    el agujero el 0 y el 100 %. Blanco el modelo y azul el mercado, en media por tramos; los
    pinchos son operaciones del mercado (blancos) y compras propias (color). Las ventanas ya
    cerradas quedan más tenues.
  - *Derecha, la cuenta que hace:* la fórmula con los números de ahora (z, p UP y p DOWN), el
    edge = fair − (ask + comisión) frente al umbral y el veredicto (entra o espera); los pesos
    con los que HAR mezcla las volatilidades; y la **escalera de edge**, el histograma de todas
    las lecturas de edge de la ventana con la raya del umbral: lo que queda a su derecha son los
    momentos en que había compra.
- **Ranking de entradas:** todos los mercados ordenados por edge neto, con el lado, el ask, el
  valor del modelo y la orden que cabría en el libro. El de arriba es el que se llevaría el
  dinero si supera el umbral.
- **Operaciones:** cada compra simulada (entrada, añade o cierre de par) y cada liquidación con
  su P&L. Cada par UP+DOWN cobra 1 $ pase lo que pase.
- **Métricas quant:** velas del precio con EMA 9/21, Bollinger, K y el cono hasta el cierre;
  P&L de los últimos 10 mercados frente a su edge esperado; modelo − mercado de cada mercado
  con las compras marcadas.
- **Significancia del edge:** ¿lo ganado es suerte? P&L medio por mercado frente a «sin edge»
  (P(μ>0) e IC del 95 %), acumulado real frente al esperado con su banda, un CUSUM que salta si
  el real se queda sistemáticamente por debajo del esperado y el Sharpe por mercado con
  bootstrap. Con menos de 8 mercados dice «muestra insuficiente»; con menos de un par de
  cientos, no saques conclusiones.
- **Traza y llegada de compras:** el registro de decisiones y un mapa de calor (gris, actividad
  del mercado; amarillo, compras propias).

Para ver el panel sin datos reales: `python -m volstack demo --speed 10 --open` lo abre en
http://127.0.0.1:8766 con datos inventados (lo avisa en rojo). El panel anterior sigue en
`/glass`.

### Archivos que deja cada sesión (`runs/paper_<fecha>/`)

| Archivo | Contenido |
|---|---|
| `ticks.csv` | cada 5 s: precio, K, probabilidad del modelo, asks, edge |
| `fills.csv` | cada compra simulada con su motivo |
| `settlements.csv` | resultado y P&L de cada mercado |
| `books.jsonl.gz` | con `--record`: libros y precio cada segundo, para backtests propios |

## Si no llega a Polymarket

El panel lo dice en rojo. Con el bloqueo, tu operador puede no resolver los dominios de
Polymarket aunque solo sea para leer datos. En ese caso la vía es `replay`: la estrategia
contra los order books grabados de agosto a noviembre de 2026
([dataset en Hugging Face](https://huggingface.co/datasets/polydata5/polymarket-updown-5m-ws),
hay que aceptar sus condiciones con una cuenta). Para afinar es mejor que el simulador en
vivo: tres meses de mercados se repasan en horas, y cada cambio se prueba sobre los mismos días.

```bash
python -m volstack replay --hf-root ruta/al/dataset --days 2026-11-10 2026-11-11 --latency 1
```

## Cómo afinarlo sin engañarte

1. Cambia una sola cosa cada vez (umbral, tamaño, horizonte, modelo).
2. Pruébala con `replay` sobre los mismos días y apúntalo en `docs/EXPERIMENTS.md`.
3. Reserva unos días que no uses nunca para ajustar; la versión final se juzga solo ahí.
4. Con márgenes de céntimos, pocos días no significan nada: hacen falta cientos de mercados.

## Resultados del backtest

Ver `reports/backtest.md` (se abre en GitHub), `reports/backtest_report.html` y el README. Resumen: HAR + Student-t mejora un 6–7 % el
log loss frente a una volatilidad fija, y casi toda la mejora viene de las colas gordas.
Eso dice que las probabilidades son buenas, no que se gane dinero en Polymarket.

## Limitaciones

- Se entrena con Bitstamp; el mercado liquida con Chainlink.
- El simulador compra contra el libro que acaba de leer, sin latencia ni cola: es optimista.
- Solo compra como taker. Los makers no pagan comisión y cobran rebates.
- El precio en vivo de Chainlink pide cuenta desde el 30/11/2026. El simulador lo calcula con el de Binance y
  el precio oficial de cada límite de 5 minutos, que sí es público: [cuánto se acerca](../reports/gap_study.md).

No es asesoramiento financiero.
