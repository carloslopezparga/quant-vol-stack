"""Virtual (fake-money) account for the simulator, persisted to disk between runs."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, fields
from pathlib import Path


@dataclass
class Account:
    start_balance: float = 1000.0
    cash: float = 1000.0
    created: float = field(default_factory=time.time)
    settled: list = field(default_factory=list)       # one dict per liquidated market
    equity_curve: list = field(default_factory=list)  # [ts, equity after each settlement]
    open: dict = field(default_factory=dict)          # slug -> what was bought there and is not settled yet
    path: str | None = None

    # ------------------------------------------------------------ persistence
    @classmethod
    def load_or_new(cls, path, start_balance: float = 1000.0, reset: bool = False) -> Account:
        p = Path(path)
        if p.exists() and not reset:
            d = json.loads(p.read_text())
            known = {f.name for f in fields(cls)} - {"path"}
            acc = cls(**{k: v for k, v in d.items() if k in known})
        else:
            acc = cls(start_balance=start_balance, cash=start_balance)
            acc.equity_curve = [[time.time(), start_balance]]
        acc.path = str(p)
        acc.save()
        return acc

    def save(self):
        if self.path:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            d = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "path"}
            tmp = Path(self.path).with_suffix(".tmp")
            tmp.write_text(json.dumps(d))
            tmp.replace(self.path)

    # ---------------------------------------------------------------- moves
    def buy(self, cost: float):
        self.cash -= cost

    def hold(self, slug: str, **position):
        """Write down an open position. Its money has already left `cash`: if the program closes
        before the market does, this is what lets the next run settle it instead of losing it."""
        self.open[slug] = position
        self.save()

    def settle(self, slug: str, spent: float, payout: float, up_won: bool, expected_edge: float,
               source: str, fills: int, equity: float | None = None, market: str | None = None):
        """`equity`: total equity after this settlement (cash + other open positions);
        defaults to cash, which is only right when nothing else is open."""
        self.cash += payout
        self.open.pop(slug, None)
        pnl = payout - spent
        self.settled.append({"slug": slug, "market": market or slug.split("-updown-")[0], "ts": time.time(),
                             "spent": round(spent, 4), "payout": round(payout, 4), "pnl": round(pnl, 4),
                             "up_won": up_won, "expected_edge": round(expected_edge, 4), "source": source,
                             "fills": fills})
        self.equity_curve.append([time.time(), round(self.cash if equity is None else equity, 4)])
        self.save()
        return pnl

    # ---------------------------------------------------------------- stats
    def stats(self, open_value: float = 0.0) -> dict:
        s = self.settled
        pnl = sum(x["pnl"] for x in s)
        spent = sum(x["spent"] for x in s)
        wins = sum(1 for x in s if x["pnl"] > 0)
        losses = sum(1 for x in s if x["pnl"] < 0)
        hours = max((time.time() - self.created) / 3600, 1e-9)
        equity = self.cash + open_value
        return {
            "start": self.start_balance, "cash": self.cash, "equity": equity,
            "pnl": equity - self.start_balance, "pnl_pct": (equity / self.start_balance - 1) if self.start_balance else 0,
            "realized_pnl": pnl, "markets": len(s), "wins": wins, "losses": losses,
            "win_rate": wins / len(s) if s else None, "roi": pnl / spent if spent else None,
            "expected_edge": sum(x["expected_edge"] for x in s),
            "fills": sum(x["fills"] for x in s), "markets_per_hour": len(s) / hours,
        }
