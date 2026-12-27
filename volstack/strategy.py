"""Entry logic shared by paper trading and order-book replay.

Two signals:

1. Value (the tweet): buy the side whose model value beats ask + taker fee by
   at least `min_edge` per share. Walks the book level by level and stops when
   the marginal level no longer clears the threshold. Sized by fractional Kelly
   and hard USD caps.

2. Pair lock (what the antsaslyku dashboard actually shows: "flip to opposite
   side", "matched pays $1 / pair", "cheap set $0.8792"): once holding UP at
   average all-in cost a, buy DOWN whenever its all-in cost b satisfies
   a + b <= 1 - pair_margin. Every matched UP+DOWN pair pays exactly $1 at
   settlement, so that profit is locked whatever BTC does. Symmetric for DOWN.

Everything is held to settlement. Orders are limit/IOC style: `decide` returns
the limit price and size; `execute` fills against whatever book exists when
the order arrives (which may be later than the book used to decide).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .fees import taker_fee_per_share

UP, DOWN = "UP", "DOWN"


@dataclass
class Book:
    asks: list  # [(price, size)] ascending
    bids: list = field(default_factory=list)  # [(price, size)] descending
    ts: float = 0.0

    @classmethod
    def from_levels(cls, asks, bids=(), ts: float = 0.0) -> "Book":
        a = sorted(((float(p), float(s)) for p, s in asks if float(s) > 0), key=lambda x: x[0])
        b = sorted(((float(p), float(s)) for p, s in bids if float(s) > 0), key=lambda x: -x[0])
        return cls(asks=a, bids=b, ts=ts)

    @property
    def best_ask(self):
        return self.asks[0][0] if self.asks else None

    @property
    def best_bid(self):
        return self.bids[0][0] if self.bids else None


@dataclass
class StrategyConfig:
    min_edge: float = 0.03          # model value - (ask + fee), per share
    min_tau_s: float = 20.0         # do not enter in the last seconds
    max_tau_s: float = 14 * 60.0    # nor right after the open (book still forming)
    bankroll: float = 1000.0
    kelly_fraction: float = 0.10    # fraction of full Kelly
    max_trade_usd: float = 50.0
    max_market_usd: float = 250.0   # gross spend per market (both sides)
    min_price: float = 0.03
    max_price: float = 0.97
    min_shares: float = 5.0
    pair_lock: bool = True
    pair_margin: float = 0.01       # locked profit per pair must be >= this
    value_trades: bool = True
    fee_rate: float = 0.07
    fee_exponent: float = 1.0
    cooldown_s: float = 2.0         # min seconds between value entries in one market


@dataclass
class Position:
    up: float = 0.0
    up_cost: float = 0.0  # USDC incl. fees
    dn: float = 0.0
    dn_cost: float = 0.0
    last_value_ts: float = -1e18

    @property
    def spent(self) -> float:
        return self.up_cost + self.dn_cost

    @property
    def matched(self) -> float:
        return min(self.up, self.dn)

    def avg(self, side: str) -> float | None:
        q, c = (self.up, self.up_cost) if side == UP else (self.dn, self.dn_cost)
        return c / q if q > 0 else None

    def apply(self, fill: "Fill"):
        if fill.side == UP:
            self.up += fill.shares
            self.up_cost += fill.cost
        else:
            self.dn += fill.shares
            self.dn_cost += fill.cost

    def pnl(self, up_won: bool) -> float:
        payout = self.up if up_won else self.dn
        return payout - self.spent


@dataclass
class Order:
    side: str
    limit: float       # max price per share (before fee)
    max_shares: float
    max_usd: float     # all-in budget
    reason: str
    model_value: float
    edge_at_decision: float


@dataclass
class Fill:
    side: str
    shares: float
    avg_price: float
    fee: float
    cost: float
    reason: str
    model_value: float
    edge: float  # model_value - all-in avg cost (per share)


def _value_limit(fair: float, cfg: StrategyConfig) -> float:
    """Highest price p with fair - p - fee(p) >= min_edge (fee is increasing below 0.5)."""
    lo, hi = 0.0, min(cfg.max_price, 0.999)
    for _ in range(40):
        mid = (lo + hi) / 2
        if fair - mid - taker_fee_per_share(mid, cfg.fee_rate, cfg.fee_exponent) >= cfg.min_edge:
            lo = mid
        else:
            hi = mid
    return lo


def _lock_limit(avg_other: float, cfg: StrategyConfig) -> float:
    """Highest price p with avg_other + p + fee(p) <= 1 - pair_margin."""
    lo, hi = 0.0, 0.999
    target = 1.0 - cfg.pair_margin - avg_other
    if target <= 0:
        return 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if mid + taker_fee_per_share(mid, cfg.fee_rate, cfg.fee_exponent) <= target:
            lo = mid
        else:
            hi = mid
    return lo


def decide(p_up: float, book_up: Book, book_dn: Book, pos: Position, tau_s: float,
           now: float, cfg: StrategyConfig, cash: float = float("inf")) -> list[Order]:
    """`cash`: money available in the (virtual) account; nothing is bought beyond it."""
    orders: list[Order] = []
    if not (cfg.min_tau_s <= tau_s <= cfg.max_tau_s) or cash <= 0:
        return orders
    books = {UP: book_up, DOWN: book_dn}

    # 1) pair lock on the light side. It only reduces risk, so it is not capped by
    #    max_market_usd; its size is bounded by the unmatched shares.
    if cfg.pair_lock and abs(pos.up - pos.dn) >= cfg.min_shares:
        heavy = UP if pos.up > pos.dn else DOWN
        light = DOWN if heavy == UP else UP
        need = abs(pos.up - pos.dn)
        lim = _lock_limit(pos.avg(heavy), cfg)
        ba = books[light].best_ask
        if ba is not None and ba <= lim and lim >= cfg.min_price:
            fair_light = p_up if light == UP else 1 - p_up
            orders.append(Order(light, lim, need, min(need * 1.0, cash), "pair_lock", fair_light,
                                fair_light - ba - taker_fee_per_share(ba, cfg.fee_rate, cfg.fee_exponent)))
            return orders

    # 2) value entry on the side with the larger edge
    room = min(cfg.max_market_usd - pos.spent, cash)
    if room <= 0 or not cfg.value_trades or now - pos.last_value_ts < cfg.cooldown_s:
        return orders
    best = None
    for side, fair in ((UP, p_up), (DOWN, 1.0 - p_up)):
        ba = books[side].best_ask
        if ba is None or not (cfg.min_price <= ba <= cfg.max_price):
            continue
        cost = ba + taker_fee_per_share(ba, cfg.fee_rate, cfg.fee_exponent)
        edge = fair - cost
        if edge >= cfg.min_edge and (best is None or edge > best[2]):
            best = (side, fair, edge, cost)
    if best is None:
        return orders
    side, fair, edge, cost = best
    kelly = max((fair - cost) / (1.0 - cost), 0.0)
    # Kelly sets the *total* stake on this side of this market, not each order:
    # re-entering every few seconds on the same signal must not pile up past it.
    held = pos.up_cost if side == UP else pos.dn_cost
    target = cfg.kelly_fraction * kelly * cfg.bankroll
    budget = min(target - held, cfg.max_trade_usd, room)
    if budget < cfg.min_shares * cost:
        return orders
    orders.append(Order(side, _value_limit(fair, cfg), budget / cost * 2, budget, "value", fair, edge))
    return orders


def execute(order: Order, book: Book, cfg: StrategyConfig, consumed: dict | None = None) -> Fill | None:
    """Walk the asks up to the order's limit, budget and share cap (taker, IOC).

    `consumed` (price -> shares already taken by us) stops replay from hitting
    the same resting liquidity twice.
    """
    shares = cost = notional = fee = 0.0
    takes = []
    for price, size in book.asks:
        if price > order.limit + 1e-12:
            break
        avail = size - (consumed.get(price, 0.0) if consumed is not None else 0.0)
        if avail <= 0:
            continue
        unit = price + taker_fee_per_share(price, cfg.fee_rate, cfg.fee_exponent)
        take = min(avail, order.max_shares - shares, (order.max_usd - cost) / unit)
        if take <= 1e-9:
            break
        takes.append((price, take))
        shares += take
        notional += take * price
        f = take * taker_fee_per_share(price, cfg.fee_rate, cfg.fee_exponent)
        fee += f
        cost += take * price + f
    if shares < cfg.min_shares:
        return None  # too small to send; nothing consumed
    if consumed is not None:
        for price, take in takes:
            consumed[price] = consumed.get(price, 0.0) + take
    avg = notional / shares
    return Fill(order.side, shares, avg, fee, cost, order.reason, order.model_value,
                order.model_value - cost / shares)


class LiquidityLedger:
    """Our paper fills never touch the real book. Shares we took at a price stay
    unavailable and come back with a half-life (makers requoting); a level that
    disappears from the book takes our consumption with it."""

    def __init__(self, half_life_s: float = 20.0):
        self.h = half_life_s
        self.taken: dict[str, dict[float, list]] = {}

    def effective(self, token: str, book, now: float) -> dict:
        lv = self.taken.get(token, {})
        prices = {p for p, _ in book.asks}
        out = {}
        for p in list(lv):
            s, t = lv[p]
            rem = s * 0.5 ** ((now - t) / self.h)
            if p not in prices or rem < 0.01:
                lv.pop(p)
                continue
            out[p] = rem
        return out

    def record(self, token: str, before: dict, after: dict, now: float):
        lv = self.taken.setdefault(token, {})
        for p, v in after.items():
            if v - before.get(p, 0.0) > 1e-9:
                lv[p] = [v, now]
