[← README](../README.md) &nbsp;·&nbsp; [En español](CASE_STUDY.es.md)

# An edge of +10 % that was not there

The model gives good probabilities. A rule built on it made **+10.2 % per dollar** in a two-week study. With nothing changed, it made **−0.0 %** in seven later days it had never seen.

This is the short version of two reports in Spanish: the [study](../reports/edge_study.md) and the [check](../reports/holdout.md).

| When (2026) | What | Result |
|---|---|---|
| 13–27 Nov | **Study.** 21,428 markets, used to choose the rules | best rule: +10.2 % |
| 14–21 Dec | **Check.** 10,752 new markets, rules frozen | **−0.0 %**, 90 % interval [−10, +8] |
| From 21 Dec | **Final test.** Days kept apart | not to be looked at yet |

Everything here is simulated: no real money was used at any point.

## 1. The model does its own job well

It beats two simpler models in [each of 20 months](../reports/backtest.md). That answers one question: are the probabilities good? It does not say whether they are better than the price on the screen, which is also a probability, set by people with money on it.

## 2. Two mistakes that looked like profit

Before any rule, the study found two measuring mistakes. Each one mattered more than the model.

- **The price to beat is not the price at the start.** It is an average of about 60 seconds. With the wrong one, the direction agreed with the official result in 89–90 % of the markets; with the right one, in 99 %.
- **The market price comes with a stamp ten seconds late.** Matching it with the asset price of that same stamp gives the model ten seconds of future. With that gift, the original rule "won" 3.7 % per dollar. On the same clock, it lost 5.1 %.

## 3. What was left

A corrected model, a quarter narrower than the original. It only bought when it disagreed a lot with the market, and never the cheap long shots. In the second week of the study that rule made +10.2 % per dollar.

The study had tried many settings to get there, and it said so: the best of many always looks better than it is.

## 4. The check

Same thresholds, same scale, nothing fitted again. Seven new days, run once.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/holdout-tall-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/holdout-tall-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/holdout-wide-dark.svg">
  <img src="assets/holdout-wide-light.svg" width="100%" alt="Return per dollar of five entry rules, in the study and in the seven new days. The three that won in November, with 5.3, 10.2 and 7.1 %, give minus 0.9, minus 0.0 and plus 0.3 % in December, and all their intervals include zero.">
</picture>

- **None of the three winners can be told from zero.** The original rule, the one the study had ruled out, kept losing: −9.6 %.
- **The model expected +26 % from its best rule.** It got nothing.
- **The market was better at the model's own game.** Its price had a log loss of 0.4716; the best version of the model, 0.4757. A big gap between the two was usually the model's mistake.
- **One corner looked good:** 5-minute BTC and ETH, +19.3 % in 118 trades. Nine tenths of that came from a single day. It is a hint for the next test, not a result.

A side check on the days in between, with coarser data and only for 15-minute markets, [came out mixed](../reports/holdout_15m.md): +24.8 %, and +5.1 % without its best day.

## 5. What changed because of it

- The README answers "do they beat the market price?" with a no.
- The entry rules of the simulator have no support, and it says so.
- Those seven days are spent: nothing can be tuned on them any more.
- The next test that makes sense is the same rule against recorded order books, in the two most liquid markets.

## What it takes to trust a number

1. **A calendar.** Which days are for tuning, for checking and for the final test. It is in [`EXPERIMENTS.md`](EXPERIMENTS.md).
2. **One clock.** Every figure used at the moment it could be known.
3. **Frozen rules,** and one single look.
4. **Honest intervals.** Four assets that move together are not four trades: they are grouped by the hour.
5. **The best day, out.** If the gain goes with it, it was that day.
6. **The right rival.** Beating a simple model is easy; the price is the one to beat.
