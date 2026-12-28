# CLAUDE.md

Proyecto de Carlos: simulador (paper trading) de los mercados «Bitcoin Up or Down» de 5/15 min
de Polymarket, con modelo HAR + Student-t. Habla con él en español, informal y directo.

## Cómo trabajar

- Instalar, ejecutar y depurar te toca a **ti**: enseña el resultado, no los comandos.
- Respuestas densas, sin relleno.

## Reglas del proyecto (no negociables)

- **Nada de dinero real.** No añadas firma de órdenes, wallets, claves privadas, `py-clob-client`
  con credenciales ni nada que envíe órdenes. Polymarket está bloqueado en España (DGOJ,
  mayo 2026) y sus términos prohíben entrar desde allí.
- Si los dominios de Polymarket no resuelven desde su conexión, **no** propongas VPN, cambiar
  DNS ni otras formas de saltarse el bloqueo. La alternativa es `replay` con los books grabados.
- Pasa `pytest -q` antes de cada commit. Commits pequeños y con mensaje claro.

## Arrancar

Windows (lo normal):
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m volstack paper --open
```
o `scripts\simulador.bat`. Panel en http://127.0.0.1:8765 (websocket, 4 Hz). El saldo ficticio vive en
`runs/account.json` (`--reset-balance` lo reinicia). El proceso tiene que seguir abierto para que simule.
Varios mercados a la vez con una sola cuenta: `--markets btc-15m,btc-5m,eth-15m`. Tamaño en % del
saldo: `--max-trade-pct`, `--max-market-pct`.

Precios (aprendido a las malas, nov 2026):
- Polymarket liquida con **Chainlink** (socket RTDS). Suscribirse **sin filtro**: con filtro de símbolo
  solo manda una foto de ~60 s y se calla.
- Binance (USDT) va $13–$174 por encima de Chainlink BTC/USD y la diferencia se mueve en segundos.
  Nunca mezclar Binance y Chainlink en el mismo S − K.
- Si el simulador entra a mitad de ventana no sabe el precio a batir: no opera hasta tenerlo de
  Chainlink o de Polymarket (`eventMetadata.priceToBeat`). `--allow-approx-k` lo desactiva.
- Comisión taker por mercado (`feeSchedule.rate`): BTC 5 %, ETH/SOL/XRP/DOGE/BNB/HYPE 1 %.

Primera vez: comprueba si llega a `https://gamma-api.polymarket.com/markets?limit=1` y a
`https://clob.polymarket.com/ok`. Si no llega, díselo y pasa a `replay`.

## Mapa del código

| Archivo | Qué hace |
|---|---|
| `volstack/features.py`, `har.py` | varianza por minuto (Garman-Klass), RV1/5/15, HAR por horizonte |
| `volstack/pricing.py`, `model.py` | Student-t, ajuste de ν y c, TWAP de liquidación, `prob_up` |
| `volstack/fees.py` | comisión taker `0,07·p·(1−p)` (el bot lee `feeSchedule` del mercado) |
| `volstack/strategy.py` | reglas de entrada (value y pair lock) y ejecución contra el libro |
| `volstack/paper.py`, `account.py`, `dashboard.html` | simulador multi-mercado (4 Hz), cuenta ficticia, panel por websocket (un solo HTML, sin build). En español y en inglés: cada texto pasa por ``_`…` `` y su inglés va en el bloque `en` del mismo archivo; una prueba avisa de lo que falte |
| `volstack/demo.py`, `dashboard_glass.html` | el panel con datos inventados (`python -m volstack demo --speed 10`, puerto 8766); el panel anterior, servido en `/glass` |
| `scripts/record_demo.py` | graba el modo demo para poner el panel en una web sin servidor (`panel.html` + `frames.json.gz`); el panel la reproduce si lleva `data-replay` |
| `volstack/feeds.py` | Binance (velas para el HAR) y `ChainlinkHub` (S, K y liquidación) |
| `volstack/polymarket.py` | mercados (Gamma), `BookStream` (books por websocket), resolución y precio a batir oficial |
| `volstack/replay.py` | estrategia contra los order books grabados (dataset de Hugging Face); mismas reglas que `paper` |
| `scripts/edge_study.py`, `scripts/holdout.py` | estudio de edge (días de ajuste) y validación con las reglas congeladas sobre días nuevos |
| `scripts/gamma_labels.py`, `replay_labels/` | etiquetas de Gamma para `replay`: inicio, tokens Up/Down, comisión, precio a batir, resultado |
| `volstack/backtest.py`, `report.py` | backtest walk-forward de calibración + informe HTML |
| `scripts/make_readme_assets.py` | regenera las imágenes del README |
| `scripts/readme_charts.py` | gráficos de resultados del README (SVG claro/oscuro, ordenador/móvil) desde `docs/assets/readme_charts.json`; `--data` lo refresca de `reports/backtest.pkl` |
| `scripts/backtest_page.py` | `reports/backtest.md`: el backtest en una página de GitHub, escrita entera con los números de ese JSON (no se edita a mano) |
| `scripts/web_backtest.py` | el backtest en 360 sumas (`docs/assets/backtest_cells.json`) para la página que lo suma en el navegador; una prueba comprueba que dan las cifras del README |

## Afinar

- Cada cambio se evalúa con `replay` sobre los mismos días de ajuste y se apunta en
  `docs/EXPERIMENTS.md`, que tiene el calendario (ajuste / validación / prueba final). Los días de
  prueba final no se miran ni para ajustar ni «para ver cómo va».
- El historial de precios del CLOB (`/prices-history`, `/batch-prices-history`) está retirado
  (410, dic 2026). El nuevo (`data-api.polymarket.com/v2/prices-history`) solo guarda velas de 1 min
  ~7 días: `python scripts/holdout.py archive` guarda la última semana sin analizarla.
- `replay` con `--labels` (de `scripts/gamma_labels.py`) usa el precio a batir, el inicio, los tokens,
  la comisión y el resultado oficiales; sin etiquetas los infiere y avisa en el docstring de qué puede fallar.
- Mira siempre «edge esperado → real»: si el real va muy por debajo, el modelo sobrestima su ventaja.
- Datos: Bitstamp 1 min se descarga solo de GitHub. El dataset de Hugging Face es «gated»:
  Carlos tiene que aceptar las condiciones y crear su propio token; no lo pidas por chat.
