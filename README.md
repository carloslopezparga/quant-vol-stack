<p align="center">
  <img src="docs/hero.svg" alt="quant-vol-stack: HAR volatility + Student-t pricing. Paper-trading simulator for Polymarket's 5- and 15-minute crypto Up/Down markets. Simulation only: fake money, no real orders." width="100%">
</p>

> [!WARNING]
> **Simulation only.** Paper trading with a fake-money account: the code reads public market data and
> never signs or sends orders, holds keys or touches a wallet. Nothing here is financial advice.

## What it is

A HAR model on 1-minute realized variance forecasts how far a crypto price can move before a 5- or 15-minute window closes.
A Student-t turns that forecast into P(Up), which is compared with Polymarket's live order book after the taker fee.
A paper-trading simulator acts on that comparison with fake money and shows it on a live dashboard; a backtest and an order-book replay evaluate it.

## Run it

Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q
```

```bash
python -m volstack demo --speed 10 --open     # dashboard on made-up data, no network: http://127.0.0.1:8766
python -m volstack paper --open               # live simulator, real market data, fake money: http://127.0.0.1:8765
```

On Windows, `scripts\simulador.bat` creates the environment, installs the requirements and starts `paper` with a double click.
`paper` has to stay running to simulate; the fake balance lives in `runs/account.json`.

| Command | What it does |
|---|---|
| `python -m volstack paper --markets btc-15m,btc-5m,eth-15m` | several markets on one fake-money account (`--reset-balance` starts over) |
| `python -m volstack fit` | fit HAR + Student-t on Bitstamp 1-min BTC bars (downloaded from GitHub) → `models/model.json` |
| `python -m volstack backtest` | walk-forward calibration backtest → `reports/backtest_report.html` |
| `python -m volstack replay --hf-root <path>` | the strategy against recorded order books, with `--latency` |
| `python -m volstack price --S … --K … --tau …` | price one contract by hand (`--tau` in seconds) |

`paper` needs Polymarket's public endpoints. Polymarket is not available everywhere; where it is not,
use `replay` with the recorded books ([polydata5/polymarket-updown-5m-ws](https://huggingface.co/datasets/polydata5/polymarket-updown-5m-ws), CC-BY-4.0).

<p align="center">
  <img src="docs/assets/dashboard.webp" alt="Simulator dashboard: fake-money account, model versus order book, ask curve, phase portrait, model inputs, ranked entries, simulated fills and edge tests" width="100%">
  <br><sub>Dashboard with synthetic demo data (<code>python -m volstack demo</code>), not results. Screenshot from the previous colour theme.</sub>
</p>

## Architecture

| Stage | Files | What it does |
|---|---|---|
| Features | `volstack/features.py` | per-minute variance (Garman–Klass), realized variance over 1, 5, 15 min and longer lags |
| Volatility | `volstack/har.py` | one HAR regression per horizon (1–14 min) on log variance, Duan smearing; default lags 1, 5, 15, 60, 240, 1440 min + hour-of-day |
| Pricing | `volstack/pricing.py`, `model.py` | Student-t with tail ν and scale c fitted per horizon; settlement is a 60 s TWAP → `prob_up` |
| Fees and entry | `volstack/fees.py`, `strategy.py` | taker fee `rate·p·(1−p)` from the market's `feeSchedule`; value and pair-lock rules; fractional Kelly with per-trade and per-market caps |
| Market data (read-only) | `volstack/feeds.py`, `polymarket.py` | Chainlink (the price Polymarket settles on), Binance bars, Polymarket markets, books by websocket, resolution |
| Simulator | `volstack/paper.py`, `account.py`, `dashboard.html` | all markets at 4 Hz, fills against the book, one fake-money account, dashboard over websocket |
| Evaluation | `volstack/backtest.py`, `report.py`, `replay.py` | walk-forward backtest with HTML report; replay against recorded order books |

<details>
<summary>The two equations</summary>

**HAR** ([Corsi, 2009](https://doi.org/10.1093/jjfinec/nbp001)), one OLS fit per horizon τ:

$$\ln\frac{RV_{\text{fwd}}(\tau)}{\tau} = \beta_0 + \sum_k \beta_k \ln\frac{RV_k}{k} \quad (+\ \text{hour-of-day, weekend})$$

**Student-t valuation**

$$p_{\text{Up}} = 1 - T_\nu\left(\frac{\ln(K/S) - \mu_\tau}{s_\tau}\right) \qquad s_\tau = c \sqrt{v_\tau \cdot \frac{\nu-2}{\nu}}$$

Entry rules: **value** buys when model value − (ask + fee) clears a threshold; **pair lock** buys the other
side when the average cost of a matched Up + Down pair, fees included, stays below $1 minus a margin.

</details>

## Results

Walk-forward calibration backtest on Bitstamp BTC/USD 1-minute bars, 1 Apr 2025 → 27 Nov 2026, refitted
monthly on data strictly before each test month: **1.51 M** out-of-sample decisions. Lower log loss means
better probabilities.

| Market | Model | Decisions | Log loss | Brier | vs. naive |
|---|---|---:|---:|---:|---:|
| 15 min | naive (30-day vol, normal) | 813,414 | 0.4772 | 0.1545 | — |
| 15 min | EWMA vol + normal | 813,414 | 0.4717 | 0.1518 | −1.15 % |
| 15 min | extended HAR + normal | 813,414 | 0.4627 | 0.1507 | −3.04 % |
| 15 min | HAR(1,5,15) + Student-t | 813,414 | 0.4489 | 0.1496 | −5.93 % |
| 15 min | **extended HAR + Student-t** | 813,414 | **0.4480** | **0.1494** | **−6.13 %** |
| 5 min | naive (30-day vol, normal) | 697,220 | 0.4629 | 0.1487 | — |
| 5 min | EWMA vol + normal | 697,220 | 0.4504 | 0.1440 | −2.70 % |
| 5 min | extended HAR + normal | 697,220 | 0.4444 | 0.1432 | −4.01 % |
| 5 min | HAR(1,5,15) + Student-t | 697,220 | 0.4312 | 0.1426 | −6.86 % |
| 5 min | **extended HAR + Student-t** | 697,220 | **0.4304** | **0.1424** | **−7.02 %** |

Last fit, per horizon: tail index ν from 3.04 (1 min) to 4.24 (14 min); HAR R² from 0.553 to 0.764.
Fat tails do more than extra HAR lags: with a normal distribution, the extended HAR gets about half of the gain.

Source: [`reports/backtest_report.html`](reports/backtest_report.html) (`python -m volstack backtest`).
Charts below: the same backtest, drawn by `scripts/make_readme_assets.py`.
Data: Bitstamp BTC/USD 1-min bars via [ff137/bitstamp-btcusd-minute-data](https://github.com/ff137/bitstamp-btcusd-minute-data).

<p align="center">
  <img src="docs/assets/logloss_by_tau.png" alt="Log-loss improvement by minutes left: HAR + Student-t improves about 10% one minute before the close and 2% at fourteen minutes" width="64%">
  <img src="docs/assets/calibration.png" alt="Calibration curve: HAR + Student-t sits on the diagonal" width="34%">
</p>

**What this does not show:** profit on Polymarket. Calibration is not edge against the book. The simulator
fills at the book it just read, with no latency or queue, so it is optimistic; it trades as a taker only; and
the model is trained on Bitstamp while the markets settle on Chainlink, which matters when S is close to K.
The entry filters of `paper` come from [`reports/edge_study.md`](reports/edge_study.md).

## Disclaimer

This is a research and simulation project. Every balance, fill and P&L it shows is simulated with fake
money; the code only reads public market data and never places orders. Backtest and simulator figures are
not a forecast of real returns, and nothing in this repository is financial, investment or trading advice.
Prediction markets are restricted in some jurisdictions; check the rules where you live.

## License

[MIT](LICENSE) © 2026 Carlos López Parga.

<sub>Design tokens for the hero and the dashboard: [`.design/DESIGN.md`](.design/DESIGN.md).</sub>
