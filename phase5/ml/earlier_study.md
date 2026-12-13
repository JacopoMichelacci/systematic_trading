# Earlier study: predicting the price from the order book

Train: `session_week02_20261009_204000.jsonl.gz` (1104 rows). Test: `session_week04_20261023_204025_market.jsonl.gz` (455 rows).

| Predictor | Train hit rate | Test hit rate | Std. error | Test rows | Hit rate on momentum's rows |
|---|---:|---:|---:|---:|---:|
| Logistic regression | 66.4% | 64.2% | 2.2% | 455 | 67.3% |
| Baseline: majority class of the training session | 50.7% | 64.2% | 2.2% | 455 | 64.0% |
| Baseline: momentum (sign of the 5-tick return) | 71.6% | 78.0% | 3.4% | 150 | 78.0% |
| Baseline: depth imbalance sign (the finale rule) | 51.2% | 49.6% | 2.4% | 452 | 48.0% |

The mid rose in 50.7% of training rows and 64.2% of test rows; rows with no move are dropped.

| Feature (standardised) | Weight |
|---|---:|
| depth imbalance | -0.153 |
| microprice tilt | +0.559 |
| relative spread | -0.088 |
| 1-tick return | +0.242 |
| 5-tick return | +0.642 |
| 20-tick return | +0.503 |

Median absolute 10-tick move in the test session: 3.0 bp. Median quoted spread: 4.2 bp.
