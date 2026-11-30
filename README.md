<p align="center">
  <img src="docs/assets/banner.svg" alt="quant-vol-stack — HAR volatility × Student-t pricing for Polymarket BTC Up/Down markets" width="100%">
</p>

<p align="center">
<img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3FB950?style=flat-square&logo=python&logoColor=white&labelColor=0B0F14">
<img alt="tests: 24 passing" src="https://img.shields.io/badge/tests-24%20passing-3FB950?style=flat-square&labelColor=0B0F14">
<img alt="mode: paper trading, fake money" src="https://img.shields.io/badge/mode-paper%20%C2%B7%20fake%20money-E3B341?style=flat-square&labelColor=0B0F14">
<img alt="live orders: none" src="https://img.shields.io/badge/live%20orders-none-F85149?style=flat-square&labelColor=0B0F14">
<img alt="venue: Polymarket BTC Up/Down" src="https://img.shields.io/badge/venue-Polymarket%20BTC%20Up%2FDown-58A6FF?style=flat-square&labelColor=0B0F14">
</p>

<p align="center">
<a href="#simulator"><kbd>F1</kbd> Simulator</a> &nbsp;·&nbsp;
<a href="#how-it-works"><kbd>F2</kbd> Model</a> &nbsp;·&nbsp;
<a href="#results"><kbd>F3</kbd> Results</a> &nbsp;·&nbsp;
<a href="#quick-start"><kbd>F4</kbd> Run it</a> &nbsp;·&nbsp;
<a href="#known-limitations"><kbd>F5</kbd> Limits</a>
</p>

A pricing model and simulator for Polymarket's short-dated **"Bitcoin Up or Down"** markets
(5- and 15-minute windows). A HAR model forecasts how much BTC can move before the window
closes; a Student-t turns that forecast into a probability of *Up*; the strategy compares it
with the live order book after taker fees and only enters when the edge clears a threshold.

> [!WARNING]
> **No live trading.** The code never signs or sends orders, holds keys or touches a wallet.
> Everything runs on real market data with a fake-money account.

<p align="center">
<img src="docs/assets/kpis.svg" alt="Backtest summary: 1.51M out-of-sample decisions · log loss 0.4489 on 15-min markets (−5.9% vs constant vol) · 0.4312 on 5-min (−6.9%) · tail index ν 3–4 · ~10% gain one minute before the close" width="100%">
</p>

---

## Simulator

<p align="center">
  <img src="docs/assets/dashboard.webp" alt="Live simulator dashboard, a glass trading terminal: fake-money account, model vs. order book, ask curve, phase portrait, model inputs flowing into the fair-probability torus and the live pricing formula, ranked entries, simulated fills, quant metrics and edge significance tests" width="100%">
  <br><sub>Live dashboard at <code>http://127.0.0.1:8765</code> · shown here with synthetic demo data (<code>python -m volstack demo</code>), not results</sub>
</p>

Four times a second, for every market it follows (e.g. `btc-15m,btc-5m,eth-15m`), the simulator
reads the Chainlink price Polymarket settles on, the live order books (CLOB websocket), prices the
contract, decides, and fills against the book. Liquidity it takes stays gone and comes back with a
half-life, so a large fake balance cannot reuse the same resting size. It only trades once the
price to beat is confirmed (Chainlink at the window start, or Polymarket's own value). At the close
it settles against Polymarket's resolution and updates one shared fake-money balance; the dashboard
is pushed over a websocket.

## How it works

<p align="center">
<img src="docs/assets/architecture.svg" alt="Pipeline: BTC 1-minute bars give Garman–Klass realized variance over 1, 5 and 15 minutes; one HAR fit per horizon forecasts variance to the close; a Student-t turns it into P(Up); value and pair-lock rules compare it with the order book after the taker fee; fractional Kelly sizes the order; a paper fill settles on the 60-second TWAP." width="100%">
</p>

**1 · HAR volatility** ([Corsi, 2009](https://doi.org/10.1093/jjfinec/nbp001)), one regression per horizon τ = 1…14 min:

$$\ln\frac{RV_{\text{fwd}}(\tau)}{\tau} = \beta_0 + \beta_1 \ln RV_1 + \beta_5 \ln\frac{RV_5}{5} + \beta_{15}\ln\frac{RV_{15}}{15}$$

Per-minute variance from Garman–Klass ranges; Duan smearing to undo the log bias.

**2 · Student-t valuation**

$$p_{\text{Up}} = 1 - T_\nu\left(\frac{\ln(K/S) - \mu_\tau}{s_\tau}\right) \qquad s_\tau = c \sqrt{v_\tau \cdot \frac{\nu-2}{\nu}}$$

ν (tails) and c (scale) are fitted out of sample per horizon. Settlement is the Chainlink
**60-second TWAP**, not a last print, so the variance of the final minute is reduced accordingly.

**3 · Fees and entry.** Taker fee per share = 0.07 · p · (1 − p) (1.75¢ at 50¢). Two entry rules:

| Rule | Enters when | Why |
|---|---|---|
| **Value** | model value − (ask + fee) ≥ threshold | the model disagrees with the book |
| **Pair lock** | avg cost of one side + ask of the other + fee ≤ 1 − margin | a matched Up+Down pair pays exactly $1, so the profit is locked |

Sizing: fractional Kelly with hard per-trade and per-market caps.

## Results

Walk-forward on real BTC/USD 1-minute data (Apr 2025 → Nov 2026), refitted monthly on data
strictly before each test month. **1.51 M** out-of-sample decisions. Lower log loss = better probabilities.

<p align="center">
<img src="docs/assets/results.svg" alt="Results board. Log loss, out of sample: 15-minute markets (813,414 decisions) extended HAR + Student-t 0.4480 (−6.13%), HAR(1,5,15) + Student-t 0.4489 (−5.93%), extended HAR + normal 0.4627 (−3.04%), EWMA + normal 0.4717 (−1.15%), constant-vol normal 0.4772; 5-minute markets (697,220 decisions) 0.4304 (−7.02%), 0.4312 (−6.86%), 0.4444 (−4.01%), 0.4504 (−2.70%), 0.4629. Fitted per horizon: tail index ν from 3.04 at 1 minute to 4.24 at 14; HAR R² from 0.553 to 0.764. Taker fee 0.07·p·(1−p), 1.75¢ at 50¢." width="100%">
</p>

<details>
<summary>Full table (log loss and Brier, both markets)</summary>

| Market | Model | Decisions | Log loss | Brier | vs. constant vol |
|---|---|---:|---:|---:|---:|
| 15 min | constant-vol normal | 813,414 | 0.4772 | 0.1545 | — |
| 15 min | EWMA vol + normal | 813,414 | 0.4717 | 0.1518 | −1.15 % |
| 15 min | extended HAR + normal | 813,414 | 0.4627 | 0.1507 | −3.04 % |
| 15 min | **HAR(1,5,15) + Student-t** | 813,414 | **0.4489** | 0.1496 | **−5.93 %** |
| 15 min | extended HAR + Student-t | 813,414 | 0.4480 | 0.1494 | −6.13 % |
| 5 min | constant-vol normal | 697,220 | 0.4629 | 0.1487 | — |
| 5 min | EWMA vol + normal | 697,220 | 0.4504 | 0.1440 | −2.70 % |
| 5 min | extended HAR + normal | 697,220 | 0.4444 | 0.1432 | −4.01 % |
| 5 min | **HAR(1,5,15) + Student-t** | 697,220 | **0.4312** | 0.1426 | **−6.86 %** |
| 5 min | extended HAR + Student-t | 697,220 | 0.4304 | 0.1424 | −7.02 % |

Source: `reports/backtest_report.html`.

</details>

<p align="center">
  <img src="docs/assets/logloss_by_tau.png" alt="Log-loss improvement by minutes left: HAR + Student-t improves about 10% one minute before the close and 2% at fourteen minutes" width="64%">
  <img src="docs/assets/calibration.png" alt="Calibration curve: HAR + Student-t sits on the diagonal" width="34%">
</p>

- The fat tails matter more than extra HAR lags: ν ≈ 3–4, and a HAR with a normal distribution captures only half of the gain.
- The gain grows as the close approaches (~10 % with one minute left, ~2 % with fourteen).
- HAR coefficients are stable month to month.

**What this does not show:** profitability on Polymarket. That needs the order books that were
actually there; `replay` runs the strategy against a public capture of them
([polydata5/polymarket-updown-5m-ws](https://huggingface.co/datasets/polydata5/polymarket-updown-5m-ws), CC-BY-4.0).

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q

python -m volstack paper --open                         # simulator + dashboard
```

On Windows, `simulador.bat` does all of the above with a double click.

| Command | What it does |
|---|---|
| `python -m volstack fit` | fit HAR + Student-t on all BTC data → `models/model.json` |
| `python -m volstack backtest` | walk-forward backtest + HTML report |
| `python -m volstack paper` | live simulator with fake money and dashboard |
| `python -m volstack paper --markets btc-15m,btc-5m,eth-15m` | several markets on one fake account |
| `python -m volstack demo --speed 10 --open` | the same dashboard on made-up data, no network (port 8766) |
| `python -m volstack replay --hf-root …` | strategy against recorded order books, with latency |
| `python -m volstack price --S … --K … --tau …` | price one contract by hand |

## Project layout

```
volstack/
  features.py · har.py · pricing.py · model.py   the valuation stack
  fees.py · strategy.py                          entry rules and execution against the book
  backtest.py · report.py                        walk-forward backtest and report
  paper.py · account.py · dashboard.html         simulator, fake-money account, live dashboard
  demo.py · dashboard_glass.html                 dashboard on synthetic data; previous dashboard (served at /glass)
  polymarket.py · feeds.py · replay.py           read-only market data and order-book replay
models/    fitted models (JSON)
reports/   backtest_report.html
docs/      GUIA.md (Spanish operating guide), EXPERIMENTS.md, assets
tests/     24 tests: core maths, strategy, synthetic replay, engine, offline simulator
```

## Known limitations

- Trained on Bitstamp; markets settle on Chainlink (an exchange aggregate). The gap matters when S is very close to K.
- The simulator fills at the book it just read, with no latency or queue, so it is optimistic. `replay --latency` stresses that.
- Taker only. Makers pay no fee and earn rebates; that is where most of the edge in these markets usually is.

---

<sub>Data: Bitstamp BTC/USD 1-min bars via <a href="https://github.com/ff137/bitstamp-btcusd-minute-data">ff137/bitstamp-btcusd-minute-data</a>.
Not financial advice.</sub>
