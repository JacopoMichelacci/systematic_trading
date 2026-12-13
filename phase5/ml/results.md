# Week 9 model: what the desk's tells announce

200 simulated sessions, split by session: 140 train (101,205 tells), 60 test (42,983 tells). A large order follows 75% of test tells.

| Predictor, on test sessions | Hit rate | Std. error | Tells scored |
|---|---:|---:|---:|
| Lookup table: size and same or opposite side (in the bot) | 84.5% | 0.2% | 32,048 |
| Gradient boosting on all six features | 84.0% | 0.2% | 32,432 |
| Baseline: follow the tell's side | 49.8% | 0.3% | 32,432 |
| Baseline: 10-tick momentum | 50.1% | 0.3% | 32,428 |
| Our finale rule: order-book imbalance | 49.9% | 0.6% | 6,281 |

The table also says when nothing is coming. It was right on 96% of the 10,527 tells it calls empty.

## The rule

| Tell size | Same side as the previous tell | Opposite side |
|---|---|---|
| 1 | follow | go against |
| 2 | go against | follow |
| 3 | nothing coming | follow |
| 4 | go against | nothing coming |
| 5 | nothing coming | go against |
| 6 | follow | nothing coming |
| 7 | go against | follow |
| 8 | follow | go against |

## On the finale tape (Dec 3, 13:10 to 14:26 CT)

The table was learned from the simulated history only. The desk's child orders were often split or cut short live, so we score against three definitions of what followed.

| What followed the tell | Table | Follow the tell's side | Tells scored |
|---|---:|---:|---:|
| Large order, strict definition as above | 83.9% ± 3.4% | 47.5% | 118 |
| Desk's net trades 3 to 6 ticks later | 68.9% ± 2.4% | 51.7% | 379 |
| Price change over 6 ticks | 62.8% ± 1.9% | 47.4% | 648 |
