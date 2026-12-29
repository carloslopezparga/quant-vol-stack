"""Command line: python -m volstack <command> ...

  fit       fit HAR + Student-t on 1-min BTC bars and save models/model.json
  backtest  walk-forward calibration backtest + HTML report
  price     price one contract by hand (S, K, seconds left, recent vol)
  paper     live paper trading on Polymarket books (read-only, no orders)
  replay    replay real order books from the Hugging Face capture
  demo      the dashboard with made-up data, no network (for working on the panel)
"""
from __future__ import annotations

import argparse
import pickle
import sys
from pathlib import Path



def _load_bars(args):
    from .data import BITSTAMP_LATEST_URL, load_binance_kline_files, load_bitstamp_csv

    if getattr(args, "binance", None):
        return load_binance_kline_files(sorted(Path(args.binance).glob("*.zip")) + sorted(Path(args.binance).glob("*.csv")))
    return load_bitstamp_csv(args.bitstamp or BITSTAMP_LATEST_URL)


def cmd_fit(args):
    from .backtest import SPECS
    from .model import fit_model

    df = _load_bars(args)
    model = fit_model(df, SPECS[args.spec])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    model.save(args.out)
    print(f"saved {args.out}  ({SPECS[args.spec].name}, data {df.index[0]} -> {df.index[-1]})")
    for tau in (1, 5, 10, 14):
        print(f"  tau={tau:2d}m  R2={model.har.r2[tau]:.3f}  nu={model.tcal.nu[tau]:.2f}  c={model.tcal.c[tau]:.3f}")


def cmd_backtest(args):
    from . import backtest as bt
    from .report import build_report

    saved = Path(args.cached) if args.cached else None
    if saved is not None and saved.exists():
        print(f"saved result of {saved}: delete it (or pass --cached \"\") to compute it again")
        res = pickle.loads(saved.read_bytes())
    else:
        df = _load_bars(args)
        res = bt.run(df, first_test=args.first_test)
        if saved is not None:
            saved.write_bytes(pickle.dumps(res))
    print(bt.summary(res.rows).round(5).to_string(index=False))
    out = build_report(res, args.report)
    print(f"report -> {out}")


def cmd_price(args):
    from .fees import taker_fee_per_share
    from .pricing import p_up, twap_effective_variance

    rate_s = (args.vol_annual ** 2) / (365 * 24 * 3600)
    v = twap_effective_variance(rate_s, args.tau, 60.0)
    p = float(p_up(args.S, args.K, v, args.nu))
    print(f"p_Up = {p:.4f}   p_Down = {1 - p:.4f}")
    if args.ask_up is not None:
        c = args.ask_up + float(taker_fee_per_share(args.ask_up))
        print(f"UP  : ask {args.ask_up:.3f} + fee = {c:.4f}  -> edge {p - c:+.4f} per share")
    if args.ask_down is not None:
        c = args.ask_down + float(taker_fee_per_share(args.ask_down))
        print(f"DOWN: ask {args.ask_down:.3f} + fee = {c:.4f}  -> edge {1 - p - c:+.4f} per share")


def _cfg(args):
    from .strategy import StrategyConfig

    return StrategyConfig(min_edge=args.min_edge, bankroll=args.bankroll, kelly_fraction=args.kelly,
                          max_trade_usd=args.max_trade, max_market_usd=args.max_market,
                          pair_lock=not args.no_pair_lock, pair_margin=args.pair_margin,
                          max_tau_s=args.max_tau, min_tau_s=args.min_tau,
                          min_price=args.min_price, max_price=args.max_price)


def cmd_paper(args):
    from .paper import DEFAULT_MARKETS, DEFAULT_TAU, parse_markets, run_paper

    if args.markets:
        markets = parse_markets(args.markets)
    elif args.asset or args.window:
        markets = parse_markets(None, args.asset or "btc", args.window or "15m")
    else:
        markets = parse_markets(DEFAULT_MARKETS)
    tau = {w: DEFAULT_TAU[w] for w in DEFAULT_TAU}
    for w, spec in (("5m", args.tau_5m), ("15m", args.tau_15m)):
        if spec:
            lo, hi = (float(x) for x in spec.split(","))
            tau[w] = (lo, hi)
    pct = (args.max_trade_pct, args.max_market_pct)
    run_paper(args.model, _cfg(args), markets=markets, scale=args.scale, tau_ranges=tau,
              per_asset_models=args.per_asset_models,
              out_dir=args.out, record=args.record, use_official=not args.no_official,
              duration_s=args.duration, start_balance=args.balance, reset_balance=args.reset_balance,
              port=None if args.no_dashboard else args.port, open_browser=args.open,
              use_ws_books=not args.no_ws_books, strict_k=not args.allow_approx_k,
              size_pct=pct if any(pct) else None)


def cmd_demo(args):
    from .demo import run_demo
    from .paper import parse_markets

    run_demo(parse_markets(args.markets), speed=args.speed, port=args.port, open_browser=args.open,
             duration_s=args.duration)


def cmd_replay(args):
    from .model import VolStackModel
    from .replay import replay_dir

    from .replay import load_labels

    bars = _load_bars(args)
    model = VolStackModel.load(args.model)
    labels = load_labels(args.labels) if args.labels else None
    fills, settles = replay_dir(args.hf_root, bars, model, _cfg(args), coin=args.coin.upper(), days=args.days,
                                window_s=300, latency_steps=args.latency, labels=labels, scale=args.scale,
                                max_gap_s=args.max_gap, fee_rate=args.fee_rate)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    fills.to_csv(Path(args.out) / "replay_fills.csv", index=False)
    settles.to_csv(Path(args.out) / "replay_settlements.csv", index=False)
    if len(settles):
        ok = settles[settles.pnl.notna()]
        print(f"markets {len(settles)} (unsettled {len(settles) - len(ok)})  spent ${ok.spent.sum():,.2f}  "
              f"pnl ${ok.pnl.sum():+,.2f}  ROI {ok.pnl.sum() / max(ok.spent.sum(), 1e-9):+.2%}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="volstack")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def data_args(p):
        p.add_argument("--bitstamp", help="path/URL of the ff137 Bitstamp 1-min CSV (default: GitHub)")
        p.add_argument("--binance", help="folder with Binance 1m kline zips/csvs (data.binance.vision)")

    def strat_args(p):
        p.add_argument("--min-edge", type=float, default=0.03)
        p.add_argument("--bankroll", type=float, default=1000.0)
        p.add_argument("--kelly", type=float, default=0.10)
        p.add_argument("--max-trade", type=float, default=50.0)
        p.add_argument("--max-market", type=float, default=250.0)
        p.add_argument("--pair-margin", type=float, default=0.01)
        p.add_argument("--no-pair-lock", action="store_true")
        p.add_argument("--min-tau", type=float, default=20.0)
        p.add_argument("--max-tau", type=float, default=840.0)
        p.add_argument("--min-price", type=float, default=0.03, help="no value entries below this ask")
        p.add_argument("--max-price", type=float, default=0.97, help="no value entries above this ask")

    p = sub.add_parser("fit"); data_args(p)
    p.add_argument("--spec", default="ext_HAR_t", choices=["tweet_HAR_t", "ext_HAR_t"])
    p.add_argument("--out", default="models/model.json"); p.set_defaults(fn=cmd_fit)

    p = sub.add_parser("backtest"); data_args(p)
    p.add_argument("--first-test", default="2025-04-01")
    p.add_argument("--cached", default="reports/backtest.pkl")
    p.add_argument("--report", default="reports/backtest_report.html"); p.set_defaults(fn=cmd_backtest)

    p = sub.add_parser("price")
    p.add_argument("--S", type=float, required=True); p.add_argument("--K", type=float, required=True)
    p.add_argument("--tau", type=float, required=True, help="seconds to close")
    p.add_argument("--vol-annual", type=float, default=0.45, help="annualised vol, e.g. 0.45")
    p.add_argument("--nu", type=float, default=4.0)
    p.add_argument("--ask-up", type=float); p.add_argument("--ask-down", type=float)
    p.set_defaults(fn=cmd_price)

    p = sub.add_parser("paper"); strat_args(p)
    p.add_argument("--model", default="models/model.json")
    p.add_argument("--asset"); p.add_argument("--window", choices=["5m", "15m"])
    p.add_argument("--markets", help="varios a la vez, p. ej. btc-5m,eth-5m (por defecto: los 5m de BTC/ETH/SOL/XRP "
                                     "y los 15m de ETH/SOL/XRP)")
    p.add_argument("--scale", type=float, default=0.75,
                   help="multiplica la escala de la t (estudio: el modelo sale ~25-30 %% demasiado ancho)")
    p.add_argument("--tau-5m", help="segundos restantes en los que entra en 5m, p. ej. 60,240 (defecto)")
    p.add_argument("--tau-15m", help="idem en 15m, p. ej. 60,360 (defecto)")
    p.add_argument("--per-asset-models", action="store_true",
                   help="usar models/model_<activo>.json (sin validar) en vez del de BTC escalado")
    p.add_argument("--max-trade-pct", type=float, help="tope por orden en %% del saldo (sustituye a --max-trade)")
    p.add_argument("--max-market-pct", type=float, help="tope por mercado en %% del saldo (sustituye a --max-market)")
    p.add_argument("--allow-approx-k", action="store_true",
                   help="operar aunque el precio a batir sea aproximado (entrada a mitad de ventana)")
    p.add_argument("--no-ws-books", action="store_true", help="leer los books por REST (1/s) en vez de websocket")
    p.add_argument("--out", default="runs"); p.add_argument("--record", action="store_true")
    p.add_argument("--no-official", "--no-chainlink", action="store_true",
                   help="sin el precio oficial de Polymarket: solo mira, no opera (salvo con --allow-approx-k)")
    p.add_argument("--balance", type=float, default=1000.0, help="saldo ficticio inicial (solo al crear la cuenta)")
    p.add_argument("--reset-balance", action="store_true", help="borra la cuenta ficticia y empieza de cero")
    p.add_argument("--port", type=int, default=8765, help="puerto del panel (http://127.0.0.1:PUERTO)")
    p.add_argument("--open", action="store_true", help="abre el panel en el navegador")
    p.add_argument("--no-dashboard", action="store_true")
    p.add_argument("--duration", type=float, help="stop after N seconds")
    # entry filters from the edge study (reports/edge_study.md): ask 0.30-0.85, edge >= 8c
    p.set_defaults(fn=cmd_paper, min_edge=0.08, min_price=0.30, max_price=0.85)

    p = sub.add_parser("demo", help="panel con datos inventados, sin red (para trabajar la estética)")
    p.add_argument("--markets", default="btc-15m,btc-5m,eth-15m,sol-15m,xrp-15m")
    p.add_argument("--speed", type=float, default=1.0, help="acelera las ventanas (10 = una de 15 min dura 90 s)")
    p.add_argument("--port", type=int, default=8766, help="8766 para no chocar con el simulador real (8765)")
    p.add_argument("--open", action="store_true")
    p.add_argument("--duration", type=float); p.set_defaults(fn=cmd_demo)

    p = sub.add_parser("replay"); data_args(p); strat_args(p)
    p.add_argument("--hf-root", required=True, help="local clone of polydata5/polymarket-updown-5m-ws")
    p.add_argument("--model", default="models/model.json")
    p.add_argument("--days", nargs="*"); p.add_argument("--latency", type=int, default=1)
    p.add_argument("--coin", default="BTC", help="BTC, ETH, SOL, XRP… (files <COIN>_clob / <COIN>_rtds)")
    p.add_argument("--scale", type=float, default=0.75, help="igual que en paper")
    p.add_argument("--labels", help="etiquetas de Gamma (scripts/gamma_labels.py): K, inicio, tokens, comisión, resultado")
    p.add_argument("--max-gap", type=float, default=3.0,
                   help="sin decisiones ni fills si el stream del CLOB lleva más de N s callado (libro viejo)")
    p.add_argument("--fee-rate", type=float, help="comisión para todos los mercados (defecto: etiquetas o calendario)")
    p.add_argument("--out", default="reports")
    # same entry rules as `paper` in 5-minute markets: edge >= 8c, ask 0.30-0.85, 60-240 s left
    p.set_defaults(fn=cmd_replay, min_edge=0.08, min_price=0.30, max_price=0.85, min_tau=60.0, max_tau=240.0)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
