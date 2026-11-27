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

**Windows:** doble clic en `simulador.bat`. La primera vez crea el entorno e instala lo
necesario (hace falta Python 3.11 o superior). Después abre el panel en el navegador.

**Con Claude Code:** abre esta carpeta y dile «arranca el simulador». Las instrucciones para
él están en `CLAUDE.md`.

**A mano:**
```bash
python -m volstack paper --open                    # 15 min, 1.000 $ ficticios, panel en http://127.0.0.1:8765
python -m volstack paper --window 5m --open        # mercados de 5 minutos
python -m volstack paper --reset-balance --balance 500   # empezar de cero con 500 $
python -m volstack paper --min-edge 0.05 --max-trade 25  # más exigente y más pequeño
python -m volstack paper --record                  # además graba libros + precio cada segundo
```

Mientras esté abierta la ventana, simula. Al cerrarla se para; el saldo queda guardado en
`runs/account.json` y sigue donde lo dejaste la próxima vez.

### El panel

- **Saldo estimado:** caja + valor de las posiciones abiertas.
- **Edge esperado → real:** lo que el modelo esperaba ganar con las compras ya liquidadas
  frente a lo que se ha ganado de verdad. Si el real se queda muy por debajo del esperado
  durante cientos de mercados, el modelo se cree más listo de lo que es.
- **Mapa del edge:** la barra de 0 a 100 c. El triángulo blanco es el valor del modelo; la
  marca verde, lo que cuesta comprar UP con comisión; la roja, 1 − lo que cuesta DOWN. Si la
  verde cae en la zona verde o la roja en la zona roja, hay compra.
- **Pares UP+DOWN:** acciones de los dos lados emparejadas. Cada par cobra 1 $ pase lo que pase.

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

Ver `reports/backtest_report.html` y el README. Resumen: HAR + Student-t mejora un 6–7 % el
log loss frente a una volatilidad fija, y casi toda la mejora viene de las colas gordas.
Eso dice que las probabilidades son buenas, no que se gane dinero en Polymarket.

## Limitaciones

- Se entrena con Bitstamp; el mercado liquida con Chainlink.
- El simulador compra contra el libro que acaba de leer, sin latencia ni cola: es optimista.
- Solo compra como taker. Los makers no pagan comisión y cobran rebates.
- El feed de Chainlink sin autenticación está en migración; si deja de responder, el bot usa
  Binance y marca K como aproximado.

No es asesoramiento financiero.
