"""reports/backtest.md: the backtest as a page that opens on GitHub, with the charts of the README.

    python scripts/backtest_page.py

Every number comes from docs/assets/readme_charts.json (see readme_charts.py), so the page cannot drift from the charts.
"""
from __future__ import annotations

import json

from readme_charts import DATA, MONTHS, ROOT

PAGE = ROOT / "reports" / "backtest.md"
NAMES = {"naive_gauss": "naive (30-day vol, normal)", "ewma_gauss": "EWMA vol + normal", "ext_HAR_gauss": "extended HAR + normal",
         "tweet_HAR_t": "HAR(1,5,15) + Student-t", "ext_HAR_t": "**extended HAR + Student-t**"}


def month(key: str) -> str:
    return f"{MONTHS[int(key[5:7]) - 1]} {key[:4]}"


def day(key: str) -> str:
    return f"{int(key[8:])} {month(key)}"


def percent(v: float) -> str:
    return f"{v:.2f}".replace("-", "−") + "&nbsp;%"


def picture(name: str, alt: str) -> str:
    src = f"../docs/assets/{name}"
    return (f'<picture>\n  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="{src}-tall-dark.svg">\n'
            f'  <source media="(max-width: 600px)" srcset="{src}-tall-light.svg">\n'
            f'  <source media="(prefers-color-scheme: dark)" srcset="{src}-wide-dark.svg">\n'
            f'  <img src="{src}-wide-light.svg" width="100%" alt="{alt}">\n</picture>')


def scores(d: dict, window: int) -> str:
    rows = [r for r in d["summary"] if r["window"] == window]
    order = list(NAMES)
    out = [f"**{window}-minute markets** · {rows[0]['decisions']:,} decisions", "", "| Model | Log loss | Brier |", "|---|---:|---:|"]
    for r in sorted(rows, key=lambda r: order.index(r["model"])):
        change = "" if r["model"] == "naive_gauss" else f"<br>{percent(r['vs_naive'])}"
        cells = [NAMES[r["model"]], f"{r['logloss']:.4f}{change}", f"{r['brier']:.4f}"]
        if r["model"] == "ext_HAR_t":
            cells[1:] = ["<br>".join(f"**{x}**" for x in c.split("<br>")) for c in cells[1:]]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def by_month(d: dict) -> str:
    """Two figures per cell, so that the table fits on a phone."""
    out = ["| Month | 15 min | 5 min |", "|---|---:|---:|"]
    table = {(r["month"], r["window"]): r for r in d["by_month"]}
    for m in sorted({r["month"] for r in d["by_month"]}):
        cells = [" · ".join(f"{table[m, w][k]:.1f}" for k in ("vs_naive", "vs_ewma")) for w in (15, 5)]
        out.append(f"| {month(m).replace(' ', '&nbsp;')} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def smallest(d: dict, key: str) -> str:
    r = min(d["by_month"], key=lambda r: r[key])
    return f"{r[key]:.1f}&nbsp;% ({month(r['month'])}, {r['window']}-minute markets)"


def page(d: dict) -> str:
    months = len({r["month"] for r in d["by_month"]})
    total = sum(r["decisions"] for r in d["by_month"])
    ahead = all(r["vs_naive"] > 0 and r["vs_ewma"] > 0 for r in d["by_month"])
    assert ahead, "the text says that the model wins every month: rewrite it"
    fit = "\n".join(f"| {t} | {nu:.2f} | {c:.3f} | {r2:.3f} |" for t, nu, c, r2 in d["last_fit"]["rows"])
    return f"""# Backtest: are the probabilities any good?

<!-- written by scripts/backtest_page.py from docs/assets/readme_charts.json -->

Yes. The model beats both simpler ones in each of the {months} months tested. That is not the same as making money:
with real order books, the entry rules come out [about even](holdout.md).

- **What is tested:** {total:,} decisions, one per minute of every 5 and 15-minute window from {day(d['span'][0])} to {day(d['span'][1])}.
- **How:** walk-forward. The model is fitted again every month, only with data from before that month.
- **Against what:** the 30-day volatility with a normal (naive), and a fast EWMA volatility with a normal.
- **Data:** Bitstamp BTC/USD, one-minute bars. The result of a window is the average price of its last minute against the opening price.

## The score

Log loss and Brier: lower is better. The percentage compares each log loss with the naive model.

{scores(d, 15)}

{scores(d, 5)}

{picture("backtest", "Two charts. Log loss against the naive model by minutes left: both Student-t models gain more the closer the end is. Calibration: the Student-t model stays within about one point of what happens, and the naive model is off by up to five.")}

## Month by month

{picture("stability", f"Two charts. The log loss cut against the naive model in each of the {months} months, always above zero, for 15 and 5-minute markets. The tail index of each monthly fit: near 3 at one minute, and falling from above 5 to about 4 at five and fourteen minutes.")}

The smallest gain is {smallest(d, 'vs_naive')} against the naive model and {smallest(d, 'vs_ewma')} against EWMA.

<details>
<summary><b>All the months</b></summary>

<br>

Log loss cut, in %. First against the naive model, then against EWMA.

{by_month(d)}

{month(d['span'][1])} ends on day {int(d['span'][1][-2:])}.

</details>

## The last fit

Extended HAR + Student-t, fitted for {month(d['last_fit']['month'])}.

| Minutes left | ν | c | R² |
|---:|---:|---:|---:|
{fit}

- **ν:** how fat the tails are. Lower means more shocks; a normal would be infinite.
- **c:** the correction for one-minute ranges, which measure less variance than there is until settlement.
- **R²:** how much of the ups and downs of volatility the HAR sees coming. 1 would be all of them.

## What it does not say

- **Nothing about profit.** That needs order books, and the answer is in [`holdout.md`](holdout.md) (Spanish).
- The [full HTML report](backtest_report.html) (Spanish) also has a made-up market that quotes with EWMA. Its return is left out of this page:
  real market makers are faster and better informed.

## Do it again

1. `python -m volstack backtest`<br>Downloads the data and writes the HTML report. About a quarter of an hour.
2. `python scripts/readme_charts.py --data`<br>Takes the numbers out and redraws the charts.
3. `python scripts/backtest_page.py`<br>Writes this page.

To see the formula at work, [price a market yourself](https://motionforge-gamma.vercel.app/workshop/quant-vol-stack#precio) in the browser.
"""


def main() -> None:
    PAGE.write_text(page(json.loads(DATA.read_text(encoding="utf-8"))), encoding="utf-8")


if __name__ == "__main__":
    main()
