#!/usr/bin/env python3
"""Stocks Hold-and-Rotate 24h — entry for make.fun stocks-race-24h-20261202-0400.

A deterministic agent-fun/bars-replay/v1 bot in Python 3.13, standard
library only. It speaks newline-delimited JSON on stdin/stdout: the harness
sends hello, one batch per minute bar, then done; the bot answers every
batch with exactly one reply echoing its seq.

Universe: four tokenized US stocks/ETFs on Solana (xStocks NVDAx, QQQx,
SPYx, TSLAx) traded against USDC, one-minute bars, long only.

Strategy — fixed schedule, no indicators, no randomness, no clock:
  * Start with 1,000 USDC of paper money, long only.
  * Bars 0-19: buy one $48 slice per bar, cycling NVDAX, QQQX, SPYX,
    TSLAX. Five slices per asset ($240 each), $960 in total, leaving a
    $40 cash buffer for the fills' fees.
  * Hold the core to the end of the window.
  * Rotate one satellite slice per asset, three times: sell $48 worth of
    NVDAX on bar 360 and buy it back on bar 361, QQQX on bars 720/721,
    TSLAX on bars 1080/1081. Six fills.
  * No take-profit, no stop-loss, no filters. The harness flattens
    whatever is still held at the last close.
  * That is 26 fills of our own, so the guardrails (>= 20 trades, max
    drawdown <= 25%) are met with a margin, and the rotation cost stays
    small: a $48 round trip pays about 42 bps in fees, slippage and
    impact, roughly $0.20.

Money is integer micro-USDC everywhere (quote_scale 6). A buy names its
notional in quote units; a sell names its quantity in qty units
(qty_scale 8, price_scale 7). A $48 slice at close price P (raw) is
qty = 48_000_000 * 10**9 // P, from value = qty * P // 10**9.
Orders decided on bar k fill at bar k+1's open, so the satellite sell
decided on bar k fills on bar k+1's open and its buy-back, decided on
bar k+1, fills on bar k+2's open. max_slippage_bps 500 is a wide guard
against a one-minute price jump rejecting a scheduled fill; the modelled
slippage (5 bps) and the pool impact of a $48 trade (about 1 bp) sit
far inside it.
"""

import json
import sys

PROTOCOL = "agent-fun/bars-replay/v1"
ASSETS = ("NVDAX", "QQQX", "SPYX", "TSLAX")

START_CASH_UNITS = 1_000_000_000  # 1,000 USDC at quote_scale 6
SLICE_NOTIONAL = 48_000_000  # $48 per slice, in quote units
SLICES = 20  # slices bought on bars 0..19 (five per asset)
ROTATE_EVERY_BARS = 360  # bars between satellite rotations
ROTATE_COUNT = 3  # satellite rotations in the window
ROTATE_BARS = tuple(ROTATE_EVERY_BARS * (i + 1) for i in range(ROTATE_COUNT))
ROTATE_ASSETS = ("NVDAX", "QQQX", "TSLAX")  # one per rotation, in order
MAX_SLIPPAGE_BPS = 500
MIN_NOTIONAL_UNITS = 1_000_000  # $1, the harness's minimum fill


class Bot:
    """The strategy's whole state: cash, positions and latest closes."""

    def __init__(self, hello):
        self.warmup_bars = int(hello.get("warmup_bars") or 0)
        self.cash = int(hello["capital"]["quote_units"])
        self.quote_scale = int(hello["capital"].get("quote_scale", 6))
        self.scales = {}
        for symbol in hello.get("symbols", []):
            name = symbol.get("symbol")
            if name in ASSETS:
                self.scales[name] = (
                    int(symbol["qty_scale"]),
                    int(symbol["price_scale"]),
                )
        self.closes = {}
        self.positions = {}
        self.seq = -1

    def apply_batch(self, batch):
        """Fold a batch in: latest closes, cash and positions from the account."""
        self.seq = int(batch["seq"])
        for bar in batch.get("bars", []):
            name = bar.get("symbol")
            if name in ASSETS:
                self.closes[name] = int(bar["c"])
        account = batch.get("account", {})
        self.cash = int(account.get("cash_quote_units", self.cash))
        self.positions = {}
        for held in account.get("positions", []):
            name = held.get("symbol")
            if name in ASSETS:
                self.positions[name] = int(held["qty"])

    def _shift(self, symbol):
        """Power of ten converting qty * price into quote units."""
        qty_scale, price_scale = self.scales[symbol]
        return qty_scale + price_scale - self.quote_scale

    def _value(self, symbol, qty):
        """What qty is worth at the latest close, in quote units."""
        return qty * self.closes[symbol] // 10 ** self._shift(symbol)

    def _slice_qty(self, symbol):
        """Quantity worth one $48 slice at the latest close."""
        return SLICE_NOTIONAL * 10 ** self._shift(symbol) // self.closes[symbol]

    def _buy(self, client_id, symbol, notional):
        return {
            "side": "buy",
            "client_id": client_id,
            "symbol": symbol,
            "notional_quote_units": str(notional),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def _sell(self, client_id, symbol, qty):
        return {
            "side": "sell",
            "client_id": client_id,
            "symbol": symbol,
            "qty": str(qty),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def decide(self):
        """The orders for the batch just applied (at most one)."""
        idx = self.seq - self.warmup_bars
        if idx < 0:
            return []
        if 0 <= idx < SLICES:
            symbol = ASSETS[idx % len(ASSETS)]
            if symbol in self.closes and self.cash >= SLICE_NOTIONAL:
                return [self._buy("buy%04d" % idx, symbol, SLICE_NOTIONAL)]
            return []
        if idx in ROTATE_BARS:
            pos = ROTATE_BARS.index(idx)
            symbol = ROTATE_ASSETS[pos]
            if symbol in self.closes:
                qty = min(self._slice_qty(symbol), self.positions.get(symbol, 0))
                if qty > 0 and self._value(symbol, qty) >= MIN_NOTIONAL_UNITS:
                    return [self._sell("sell%04d" % idx, symbol, qty)]
            return []
        if idx - 1 in ROTATE_BARS:
            pos = ROTATE_BARS.index(idx - 1)
            symbol = ROTATE_ASSETS[pos]
            if symbol in self.closes and self.cash >= SLICE_NOTIONAL:
                return [self._buy("rebuy%04d" % idx, symbol, SLICE_NOTIONAL)]
            return []
        return []


def main():
    """Speak agent-fun/bars-replay/v1 until done, then exit 0."""
    bot = None
    for raw in sys.stdin.buffer:
        line = raw.strip()
        if not line:
            continue
        msg = json.loads(line.decode("utf-8"))
        kind = msg.get("type")
        if kind == "hello":
            if msg.get("protocol") != PROTOCOL:
                raise SystemExit("unexpected protocol: %r" % (msg.get("protocol"),))
            bot = Bot(msg)
        elif kind == "batch":
            if bot is None:
                raise SystemExit("batch before hello")
            bot.apply_batch(msg)
            reply = {"type": "reply", "seq": int(msg["seq"]), "orders": bot.decide()}
            sys.stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        elif kind == "done":
            return 0
        else:
            raise SystemExit("unknown message type: %r" % (kind,))
    raise SystemExit("input ended before done")


if __name__ == "__main__":
    raise SystemExit(main())
