# Week 8 lead–lag analysis

Part 1 contains 250 simulated sessions. Sessions divisible by 5 were held out
before ranking candidates. The other 200 were used for ranking and threshold
calibration.

| Leader | Follower | Direction | Lag | Training / validation correlation | Training / validation slope | Trigger (abs. log return) | Validation direction hits |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| AMD | GOOGL | Same | 6 | +0.6154 / +0.6093 | +0.3651 / +0.3652 | 0.001380 | 974 / 975 (99.9%) |
| NFLX | AMZN | Opposite | 8 | −0.3337 / −0.3278 | −0.2956 / −0.3037 | 0.000338 | 784 / 850 (92.2%) |
| MSFT | TSLA | Opposite | 4 | −0.1661 / −0.1645 | −0.3505 / −0.3495 | 0.000243 | 736 / 985 (74.7%) |

Direction hits count cases where the follower's one-tick log return at the
specified lag agrees with the predicted sign. The trigger is the leader's
99th percentile absolute log return from the training sessions. These
statistics measure historical prediction accuracy. Order acceptance, fills,
and live scoring require separate checks.

## Method and timing

DuckDB reads only tick, symbol and mark from the Parquet books, one session
at a time. NumPy places the marks on the exchange tick grid and computes
one-tick log returns. We exclude initial ticks, invalid returns and
observations within 60 ticks of a scheduled event at either end of the pair.
We scan all 720 ordered pair and lag combinations (lags 1–10), then pick
the strongest peak for each of the top three distinct pairs within the
published 3–8 tick range. Secondary peaks include the opposite sign at lag 7
for AMD → GOOGL and at lag 9 for NFLX → AMZN.

The run took **2.36 seconds** on this machine, including Parquet reads and
validation statistics, with the archive already extracted. Matrix products
accumulate correlations for every pair together. The pipeline keeps compact
return arrays for threshold validation and reads the wider order-book rows
only through Parquet column projection.

```sh
unzip -n week08_history_part1_sessions_0000-0249.zip -d /tmp/bcp-w8
.venv/bin/python scripts/week08_links.py /tmp/bcp-w8/week08_history
```

## Bot validation

An offline replay fed held-out session 0000's marks and top-of-book prices
into the team strategy through five venue views with rotating test fees. The
router produced 50 one-share orders across all five views. The follower moved
in the predicted direction at the specified lag for 41 orders (82%). This
replay measured generated orders against the historical marks and used
simulated fees. A separate protocol test verified that the LUNA bookbuild
event produces an IPO subscription for 100 shares at $52.

For the live block, the existing launcher starts each venue connection and
enables the shared Week 8 router on the first trader seat.

```sh
.venv/bin/python -m team.run_block
```

The launcher uses the existing configured house address and four venue
ports. Review `LINK ORDER`, the SDK's `Ack:` lines, and
`IPO SUBSCRIPTION ACCEPTED` in the per-venue logs. Recordings are required
to verify live acceptance, engine tick timing and block uptime.
