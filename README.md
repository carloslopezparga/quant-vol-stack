<a href="https://motionforge-gamma.vercel.app/workshop/quant-vol-stack">
<picture>
  <source media="(prefers-color-scheme: dark) and (prefers-reduced-motion: reduce)" srcset="docs/readme/banner-dark.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/banner-light.webp">
  <source type="image/avif" media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.avif">
  <source type="image/avif" srcset="docs/readme/banner-light.avif">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.webp">
  <img src="docs/readme/banner-light.webp" width="100%" alt="Twelve translucent sheets in a row, each one the fitted Student-t density for one horizon: tall and narrow at 3 minutes, low and wide at 14, split at the price to beat into a cyan half (Up) and an orange half (Down).">
</picture>
</a>

# Quant Vol Stack

**HAR volatility and a Student-t to price Polymarket's 5- and 15-minute Up/Down markets, with a paper-trading simulator to test it honestly.**

<sub>The picture is the model: one sheet per horizon, from 3 to 14 minutes before the close, with the tails and scales of <a href="models/model.json"><code>models/model.json</code></a>. The price to beat splits each sheet into Up (cyan) and Down (orange).</sub>

[En español](README.es.md) &nbsp;·&nbsp; [Open it in 3D](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack): turn it, stop it and look into [the present](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#1), [one sheet per minute](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#2), [the fat tails](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#3), [the price to beat](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#4) and [whether it makes money](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#5). Or [price one yourself](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#precio), with the tails of the model.

| Question | Answer so far |
|---|---|
| Are the probabilities good? | Yes: log loss **6–7 % better** than the naive model over 1.51 M out-of-sample decisions |
| Do they beat the market price? | **No.** With the rules frozen, on 7 new days (10,752 markets) the edge found earlier vanished: −0.0 % per dollar, 90 % interval [−10, +8]. [The story](docs/CASE_STUDY.md) |
| Does it trade real money? | No. It only reads public data and simulates |

> [!WARNING]
> **Simulation only.** Paper trading with a fake-money account: the code reads public market data and
> never signs or sends orders, holds keys or touches a wallet. Nothing here is financial advice.

## What it is

A HAR model on 1-minute realized variance forecasts how far a crypto price can move before a 5- or 15-minute window closes.
A Student-t turns that forecast into P(Up), which is compared with Polymarket's live order book after the taker fee.
A paper-trading simulator acts on that comparison with fake money and shows it on a live dashboard; a backtest and an order-book replay evaluate it.

## See it

**[Open the dashboard in your browser](https://motionforge-gamma.vercel.app/demo/quant/panel.html?lang=en)**: the real one, with nothing to install, playing three minutes of made-up data.
That copy is an older one: it is in Spanish, and still names the source of the price there was until November. The one you run speaks both languages.

<p>
<a href="https://motionforge-gamma.vercel.app/demo/quant/panel.html?lang=en">
<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px)" srcset="docs/assets/dashboard-tall.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/dashboard-wide.webp">
  <source type="image/avif" media="(max-width: 600px)" srcset="docs/assets/dashboard-tall.avif">
  <source type="image/avif" srcset="docs/assets/dashboard-wide.avif">
  <source media="(max-width: 600px)" srcset="docs/assets/dashboard-tall.webp">
  <img src="docs/assets/dashboard-wide.webp" width="100%" alt="The core of the dashboard: on the left, what goes into the model; in the middle, a torus of threads with a dot per market; on the right, the formula with the values of now, and what it decides.">
</picture>
</a>
</p>

## Run it

Python 3.11+. On Windows, the second line is `.venv\Scripts\activate`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

```bash
# made-up data, no network
python -m volstack demo \
  --speed 10 --open

# real market data, fake money
python -m volstack paper --open
```

The dashboard opens at `http://127.0.0.1:8766` (demo) or `:8765` (paper), in English or Spanish:
it follows your browser, and a button in its header changes it.

On Windows, `scripts\simulador.bat` creates the environment, installs the requirements and starts `paper` with a double click.
`paper` only simulates while it is open. The fake balance lives in `runs/account.json`, and so does whatever was bought before closing it:
the next time it opens, that is settled with Polymarket's own result.

- `python -m volstack paper --markets btc-15m,btc-5m,eth-15m`<br>Several markets on one fake-money account (`--reset-balance` starts over).
- `python -m volstack fit`<br>Fit HAR + Student-t on Bitstamp 1-min BTC bars (downloaded from GitHub) → `models/model.json`.
- `python -m volstack backtest`<br>Walk-forward calibration backtest → `reports/backtest_report.html`.
- `python -m volstack replay --hf-root <path>`<br>The strategy against recorded order books, with `--latency`.
- `python -m volstack price --S … --K … --tau …`<br>Price one contract by hand (`--tau` in seconds).

`paper` needs Polymarket's public endpoints. Polymarket is not available everywhere; where it is not,
use `replay` with the recorded books ([polydata5/polymarket-updown-5m-ws](https://huggingface.co/datasets/polydata5/polymarket-updown-5m-ws), CC-BY-4.0).

## Architecture

- **Features** (`volstack/features.py`). Per-minute variance (Garman–Klass), realized variance over 1, 5, 15 min and longer lags.
- **Volatility** (`volstack/har.py`). One HAR regression per horizon (1–14 min) on log variance, Duan smearing; default lags 1, 5, 15, 60, 240, 1440 min + hour-of-day.
- **Pricing** (`volstack/pricing.py`, `model.py`). Student-t with tail ν and scale c fitted per horizon; settlement is a 60 s TWAP → `prob_up`.
- **Fees and entry** (`volstack/fees.py`, `strategy.py`). Taker fee `rate·p·(1−p)` from the market's `feeSchedule`; value and pair-lock rules; fractional Kelly with per-trade and per-market caps.
- **Market data (read-only)** (`volstack/feeds.py`, `polymarket.py`). Binance's trades and book, Polymarket's markets, books by websocket and results. The live price of Chainlink, which settles, asks for an account since 30 November 2026, so it is worked out from Binance: its [typical error](reports/gap_study.md) is 0.5 basis points.
- **Simulator** (`volstack/paper.py`, `account.py`, `dashboard.html`). All markets at 4 Hz, fills against the book, one fake-money account, dashboard over websocket.
- **Evaluation** (`volstack/backtest.py`, `report.py`, `replay.py`). Walk-forward backtest with HTML report; replay against recorded order books.
  [A test](tests/test_backtest.py) rewrites every price after a given minute and checks that no decision before it moves.

<details>
<summary>The two equations</summary>

**HAR** ([Corsi, 2009](https://doi.org/10.1093/jjfinec/nbp001)), one OLS fit per horizon τ:

$$\ln\frac{RV_{\text{fwd}}(\tau)}{\tau} = \beta_0 + \sum_k \beta_k \ln\frac{RV_k}{k}$$

plus a term for the hour of the day and another one for the weekend.

**Student-t valuation**

$$p_{\text{Up}} = 1 - T_\nu\left(\frac{\ln(K/S) - \mu_\tau}{s_\tau}\right)$$

$$s_\tau = c \sqrt{v_\tau \cdot \frac{\nu-2}{\nu}}$$

Entry rules: **value** buys when model value − (ask + fee) clears a threshold; **pair lock** buys the other
side when the average cost of a matched Up + Down pair, fees included, stays below $1 minus a margin.

</details>

## Results

Walk-forward calibration backtest on Bitstamp BTC/USD 1-minute bars, 1 Apr 2025 → 27 Nov 2026, refitted
monthly on data strictly before each test month: **1.51 M** out-of-sample decisions (813,414 at 15 minutes and 697,220 at 5). Lower log loss means
better probabilities.

**15-minute markets**

| Model | Log loss | Brier |
|---|---:|---:|
| naive (30-day vol, normal) | 0.4772 | 0.1545 |
| EWMA vol + normal | 0.4717<br>−1.15&nbsp;% | 0.1518 |
| extended HAR + normal | 0.4627<br>−3.04&nbsp;% | 0.1507 |
| HAR(1,5,15) + Student-t | 0.4489<br>−5.93&nbsp;% | 0.1496 |
| **extended HAR + Student-t** | **0.4480**<br>**−6.13&nbsp;%** | **0.1494** |

**5-minute markets**

| Model | Log loss | Brier |
|---|---:|---:|
| naive (30-day vol, normal) | 0.4629 | 0.1487 |
| EWMA vol + normal | 0.4504<br>−2.70&nbsp;% | 0.1440 |
| extended HAR + normal | 0.4444<br>−4.01&nbsp;% | 0.1432 |
| HAR(1,5,15) + Student-t | 0.4312<br>−6.86&nbsp;% | 0.1426 |
| **extended HAR + Student-t** | **0.4304**<br>**−7.02&nbsp;%** | **0.1424** |

The percentage under each log loss compares it with the naive model.

Last fit, per horizon: tail index ν from 3.04 (1 min) to 4.24 (14 min); HAR R² from 0.553 to 0.764.
Fat tails do more than extra HAR lags: with a normal distribution, the extended HAR gets about half of the gain.

The best model beats both the naive one and EWMA in **each of the 20 months**, at 15 and at 5 minutes: see it [month by month](reports/backtest.md#month-by-month).

Source: [`reports/backtest.md`](reports/backtest.md), from `python -m volstack backtest`. Charts: `scripts/readme_charts.py`.
Data: Bitstamp BTC/USD 1-min bars via [ff137/bitstamp-btcusd-minute-data](https://github.com/ff137/bitstamp-btcusd-minute-data).

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/backtest-tall-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/backtest-tall-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/backtest-wide-dark.svg">
  <img src="docs/assets/backtest-wide-light.svg" width="100%" alt="Two charts. Log loss against the naive model by minutes left: both Student-t models improve from 1.8% at fourteen minutes to more than 10% at one minute, while the ones with a normal stay under 4.2%. Calibration: the Student-t model is within about 1 point of what happens at every probability, and the naive model is off by up to 5.">
</picture>

### Out-of-sample check of the trading rules

An [edge study](reports/edge_study.md) on two weeks of November picked the entry rules, and its best one showed +10.2 % per dollar.
Applied without changes to 7 later days (14–21 Dec 2026), it gave −0.0 %, and the simulator's default rules +1.3 % with a 90 % interval of [−10, +12].
On those days the market price had a better log loss than the model, so a large gap between the two was usually the model's mistake.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/holdout-tall-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/holdout-tall-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/holdout-wide-dark.svg">
  <img src="docs/assets/holdout-wide-light.svg" width="100%" alt="Return per dollar of five entry rules. In the November study, rules C, D and E gave 5.3, 10.2 and 7.1%; in 7 new days of December they gave minus 0.9, minus 0.0 and 0.3%, with 90% intervals that include zero. The simulator defaults gave 1.3%, between minus 10 and 12. The uncorrected rule A lost 8.2% in the study and 9.6% in the new days.">
</picture>

[An edge of +10 % that was not there](docs/CASE_STUDY.md) tells it from the beginning. The full report, with the robustness checks and what stays reserved for a final test, is [`reports/holdout.md`](reports/holdout.md) (Spanish).

**What the backtest does not show:** profit on Polymarket. Calibration is not edge against the book. The simulator
fills at the book it just read, with no latency or queue, so it is optimistic; it trades as a taker only; and
the model is trained on Bitstamp while the markets settle on Chainlink, which matters when S is close to K.
The entry filters of `paper` come from the edge study, and the check above gives them no support.

## Disclaimer

This is a research and simulation project. Every balance, fill and P&L it shows is simulated with fake
money; the code only reads public market data and never places orders. Backtest and simulator figures are
not a forecast of real returns, and nothing in this repository is financial, investment or trading advice.
Prediction markets are restricted in some jurisdictions; check the rules where you live.

## License

[MIT](LICENSE) © 2026 Carlos López Parga.

<sub>Design tokens of the dashboard: [`.design/DESIGN.md`](.design/DESIGN.md).</sub>

---

<sub>By <a href="https://github.com/carloslopezparga">Carlos López Parga</a> · <a href="https://www.linkedin.com/in/carloslopezparga">LinkedIn</a> · the picture is a <a href="https://github.com/carloslopezparga/carloslopezparga/tree/main/scripts/blender">Blender scene written in Python</a></sub>
