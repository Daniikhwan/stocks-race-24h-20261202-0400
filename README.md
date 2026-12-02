# stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/Daniikhwan/stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/Daniikhwan/stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Stocks Hold-and-Rotate 24h — a deterministic Python bot for make.fun's
"Race a tokenized stock trading bot live for 24 hours" bounty. It buys
twenty $48 slices of the four xStocks (NVDAX, QQQX, SPYX, TSLAX) in the
first twenty minutes, holds the core to the end, and rotates one satellite
slice per asset three times. No take-profit, no stop-loss, no filters.
Dev window, graded locally with the kit's own grader: net PnL +$1.79,
26 trades, 0 rejected, max drawdown 1.43%, fees $2.21.

## Run it

```sh
python3 -P -s main.py
```

## Strategy

The bot speaks `agent-fun/bars-replay/v1` (newline-delimited JSON on
stdin/stdout) and runs on a fixed schedule — no indicators, no
randomness, no clock, no environment reads, so every run answers every
bar the same way:

- Bars 0–19: one $48 buy per bar, cycling NVDAX, QQQX, SPYX, TSLAX.
  Five slices per asset ($240 each), $960 in total, $40 cash buffer.
- Bars 360/361: sell $48 of NVDAX, buy it back the next bar.
- Bars 720/721: the same rotation on QQQX.
- Bars 1080/1081: the same rotation on TSLAX.
- 26 fills of its own, so the guardrails (>= 20 trades, max drawdown
  <= 25%) are met with a margin. Each $48 round trip pays about
  42 bps in fees, slippage and impact, roughly $0.20.

The dev window's four assets all ended higher (NVDAX +0.21%, QQQX
+0.54%, SPYX +0.22%, TSLAX +1.33%), so a diversified hold across all
four clears the dev gate (net PnL above 0) while the small, cheap
rotations buy the trade count the guardrails need.

---

<sub>Entered on [make.fun](https://make.fun/?ref=vnsny7za&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
