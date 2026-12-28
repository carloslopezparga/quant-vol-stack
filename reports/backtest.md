# Backtest: are the probabilities any good?

<!-- written by scripts/backtest_page.py from docs/assets/readme_charts.json -->

Yes. The model beats both simpler ones in each of the 20 months tested. That is not the same as making money:
with real order books, the entry rules come out [about even](holdout.md).

- **What is tested:** 1,510,634 decisions, one per minute of every 5 and 15-minute window from 1 Apr 2025 to 27 Nov 2026.
- **How:** walk-forward. The model is fitted again every month, only with data from before that month.
- **Against what:** the 30-day volatility with a normal (naive), and a fast EWMA volatility with a normal.
- **Data:** Bitstamp BTC/USD, one-minute bars. The result of a window is the average price of its last minute against the opening price.

## The score

Log loss and Brier: lower is better. The percentage compares each log loss with the naive model.

**15-minute markets** · 813,414 decisions

| Model | Log loss | Brier |
|---|---:|---:|
| naive (30-day vol, normal) | 0.4772 | 0.1545 |
| EWMA vol + normal | 0.4717<br>−1.15&nbsp;% | 0.1518 |
| extended HAR + normal | 0.4627<br>−3.04&nbsp;% | 0.1507 |
| HAR(1,5,15) + Student-t | 0.4489<br>−5.93&nbsp;% | 0.1496 |
| **extended HAR + Student-t** | **0.4480**<br>**−6.13&nbsp;%** | **0.1494** |

**5-minute markets** · 697,220 decisions

| Model | Log loss | Brier |
|---|---:|---:|
| naive (30-day vol, normal) | 0.4629 | 0.1487 |
| EWMA vol + normal | 0.4504<br>−2.70&nbsp;% | 0.1440 |
| extended HAR + normal | 0.4444<br>−4.01&nbsp;% | 0.1432 |
| HAR(1,5,15) + Student-t | 0.4312<br>−6.86&nbsp;% | 0.1426 |
| **extended HAR + Student-t** | **0.4304**<br>**−7.02&nbsp;%** | **0.1424** |

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="../docs/assets/backtest-tall-dark.svg">
  <source media="(max-width: 600px)" srcset="../docs/assets/backtest-tall-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/backtest-wide-dark.svg">
  <img src="../docs/assets/backtest-wide-light.svg" width="100%" alt="Two charts. Log loss against the naive model by minutes left: both Student-t models gain more the closer the end is. Calibration: the Student-t model stays within about one point of what happens, and the naive model is off by up to five.">
</picture>

## Month by month

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="../docs/assets/stability-tall-dark.svg">
  <source media="(max-width: 600px)" srcset="../docs/assets/stability-tall-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/stability-wide-dark.svg">
  <img src="../docs/assets/stability-wide-light.svg" width="100%" alt="Two charts. The log loss cut against the naive model in each of the 20 months, always above zero, for 15 and 5-minute markets. The tail index of each monthly fit: near 3 at one minute, and falling from above 5 to about 4 at five and fourteen minutes.">
</picture>

The smallest gain is 2.89&nbsp;% (Mar 2026, 15-minute markets) against the naive model and 0.31&nbsp;% (Jun 2026, 15-minute markets) against EWMA.

<details>
<summary><b>All the months</b>: log loss cut against each model, in %</summary>

<br>

| | 15 min<br>naive&nbsp;·&nbsp;EWMA | 5 min<br>naive&nbsp;·&nbsp;EWMA |
|---|---:|---:|
| Apr&nbsp;2025 | 4.68&nbsp;·&nbsp;4.93 | 6.40&nbsp;·&nbsp;6.90 |
| May&nbsp;2025 | 5.79&nbsp;·&nbsp;4.98 | 7.08&nbsp;·&nbsp;5.92 |
| Jun&nbsp;2025 | 6.73&nbsp;·&nbsp;4.82 | 6.94&nbsp;·&nbsp;5.11 |
| Jul&nbsp;2025 | 5.57&nbsp;·&nbsp;7.47 | 7.23&nbsp;·&nbsp;6.19 |
| Aug&nbsp;2025 | 6.48&nbsp;·&nbsp;6.70 | 7.15&nbsp;·&nbsp;5.90 |
| Sep&nbsp;2025 | 5.05&nbsp;·&nbsp;6.50 | 6.06&nbsp;·&nbsp;6.62 |
| Oct&nbsp;2025 | 8.68&nbsp;·&nbsp;2.80 | 6.28&nbsp;·&nbsp;2.99 |
| Nov&nbsp;2025 | 6.46&nbsp;·&nbsp;4.41 | 4.80&nbsp;·&nbsp;1.84 |
| Dec&nbsp;2025 | 6.01&nbsp;·&nbsp;3.10 | 6.82&nbsp;·&nbsp;5.29 |
| Jan&nbsp;2026 | 7.73&nbsp;·&nbsp;7.31 | 9.07&nbsp;·&nbsp;6.07 |
| Feb&nbsp;2026 | 9.10&nbsp;·&nbsp;3.72 | 8.02&nbsp;·&nbsp;1.35 |
| Mar&nbsp;2026 | 2.89&nbsp;·&nbsp;2.31 | 3.64&nbsp;·&nbsp;3.13 |
| Apr&nbsp;2026 | 3.00&nbsp;·&nbsp;3.51 | 5.88&nbsp;·&nbsp;4.09 |
| May&nbsp;2026 | 5.30&nbsp;·&nbsp;5.34 | 5.47&nbsp;·&nbsp;3.68 |
| Jun&nbsp;2026 | 7.22&nbsp;·&nbsp;0.31 | 10.52&nbsp;·&nbsp;0.72 |
| Jul&nbsp;2026 | 4.91&nbsp;·&nbsp;4.56 | 6.35&nbsp;·&nbsp;4.11 |
| Aug&nbsp;2026 | 8.97&nbsp;·&nbsp;7.51 | 9.89&nbsp;·&nbsp;5.02 |
| Sep&nbsp;2026 | 3.77&nbsp;·&nbsp;6.52 | 5.89&nbsp;·&nbsp;5.64 |
| Oct&nbsp;2026 | 4.92&nbsp;·&nbsp;8.77 | 8.15&nbsp;·&nbsp;4.86 |
| Nov&nbsp;2026 | 9.05&nbsp;·&nbsp;3.42 | 8.53&nbsp;·&nbsp;1.79 |

Nov 2026 ends on day 27.

</details>

## The last fit

Extended HAR + Student-t, fitted for Nov 2026.

| Minutes left | ν (tails) | c (scale) | R² of the HAR |
|---:|---:|---:|---:|
| 1 | 3.04 | 1.698 | 0.553 |
| 3 | 3.84 | 1.627 | 0.676 |
| 5 | 4.01 | 1.605 | 0.717 |
| 10 | 4.22 | 1.569 | 0.753 |
| 14 | 4.24 | 1.554 | 0.764 |

- **ν:** how fat the tails are. Lower means more shocks; a normal would be infinite.
- **c:** the correction for one-minute ranges, which measure less variance than there is until settlement.

## What it does not say

- **Nothing about profit.** That needs order books, and the answer is in [`holdout.md`](holdout.md) (Spanish).
- The [full HTML report](backtest_report.html) (Spanish) also has a made-up market that quotes with EWMA. Its return is left out of this page:
  real market makers are faster and better informed.

## Do it again

1. `python -m volstack backtest`<br>Downloads the data and writes the HTML report. About a quarter of an hour.
2. `python scripts/readme_charts.py --data`<br>Takes the numbers out and redraws the charts.
3. `python scripts/backtest_page.py`<br>Writes this page.

To see the formula at work, [price a market yourself](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#precio) in the browser.
