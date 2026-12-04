# Phase 4 operations · butter_chicken_pasta

## Decision latency and observability

I profiled the house process's routing step, which runs inside `on_tick`. The original router reread every venue's quote file on quiet ticks and rewrote pending orders until they expired. The updated router reads peer quotes when a leader move needs routing and writes order batches only when they change. Peer processes still publish their latest quotes on every step and discard expired orders.

| House router workload | Before (µs/tick) | After (µs/tick) | Speedup |
| --- | ---: | ---: | ---: |
| Idle, five venues | 219.20 | 118.57 | 1.85× |
| Leader trigger on 5% of ticks, five venues | 399.14 | 162.18 | 2.46× |

Each measurement is the median of five 3,000-tick batches after warmup, timed with `perf_counter_ns` on macOS arm64 with Python 3.15.2. The [script](../scripts/profile_phase4.py) loads baseline commit `8ab39c8`, alternates measurement order and asserts the two versions return identical orders. The benchmark includes local file I/O. It measures the routing step, separate from network latency and logging.

The live launcher prints per-seat connection, restart, order and rejection counts. Bot processes now also write one JSON line per decision, order attempt or fill to `logs/<seat>.jsonl`. Each record has a timestamp, local tick, last observed exchange tick, portfolio snapshot and risk flags. Order attempts and fills are separate from decisions because they arrive at different times. The [four-line sample](offline_decision_sample.jsonl) came from the Week 7 simulator running the real exchange and bot adapter. It shows a flash decision, an attempted order, a fill and a subsequent idle tick. The timestamp is the test run's wall clock.

## Upgrade and IPO

We built fee-aware venue selection. A buy minimizes ask × (1 + taker fee), and a sell maximizes bid × (1 − taker fee), using only fresh executable touches that pass the bot's local risk checks. With no eligible quote, the router skips the order. The [Week 8 evaluation](week08_report.md) reports 41 of 50 routed orders (82%) matching the follower direction at the specified lag in one held-out offline replay. That measures directional accuracy. It gives no live fill or net-return estimate. We bought nothing in purchase window 2.

In the first IPO, our ORCA bid of 200 shares at $28 drew 143 shares per trader at pricing. That is why we treated the bid quantity as maximum exposure and sized the second deal smaller. The LUNA hook bids at the top of the range to stay eligible and caps the quantity by the deal size and a $10,000 notional ceiling. In the tested $45–$52 book, it sends 100 shares at $52, for $5,200 maximum per seat. We have the [ORCA live evidence](../phase1/session_w4_logs/README.md) and [LUNA protocol test](../tests/test_week08_routing.py). LUNA's live acknowledgement, allocation and listing outcome require the Session 8 recording.

## Evidence

The [Session 7 seat logs](session_w7_logs/README.md) show 304 accepted flash responses across 76 venue-level flashes, zero exchange errors, and zero cancels or cancellation fees. [Replay evidence and reproduction commands](EVIDENCE.md) identify what can be verified from the available files.
