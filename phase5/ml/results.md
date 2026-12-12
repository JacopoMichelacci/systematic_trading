# Week 9 model: results

Trained on `session_week02_20261009_204000.jsonl.gz` (1104 rows; the mid rose in 50.7%). Rows with no move are dropped.

## Test: `session_week04_20261023_204025_market.jsonl.gz`

455 rows; the mid rose in 64.2%. Median absolute 10-tick move 3.0 bp, median quoted spread 4.2 bp.

| Predictor | Train hit rate | Test hit rate | Std. error | Test rows | Hit rate on momentum's rows |
|---|---:|---:|---:|---:|---:|
| Logistic regression | 66.4% | 64.2% | 2.2% | 455 | 67.3% |
| Baseline: majority class of the training session | 50.7% | 64.2% | 2.2% | 455 | 64.0% |
| Baseline: momentum (sign of the 5-tick return) | 71.6% | 78.0% | 3.4% | 150 | 78.0% |
| Baseline: depth imbalance sign (the finale rule) | 51.2% | 49.6% | 2.4% | 452 | 48.0% |

## Test: `session_week10_20261203_191018_market.jsonl.gz`

803 rows; the mid rose in 50.2%. Median absolute 10-tick move 12.0 bp, median quoted spread 71.2 bp.

| Predictor | Train hit rate | Test hit rate | Std. error | Test rows | Hit rate on momentum's rows |
|---|---:|---:|---:|---:|---:|
| Logistic regression | 66.4% | 50.9% | 1.8% | 803 | 52.0% |
| Baseline: majority class of the training session | 50.7% | 50.2% | 1.8% | 803 | 48.9% |
| Baseline: momentum (sign of the 5-tick return) | 71.6% | 55.9% | 2.3% | 479 | 55.9% |
| Baseline: depth imbalance sign (the finale rule) | 51.2% | 50.7% | 1.8% | 795 | 50.0% |

## Weights

| Feature (standardised) | Weight |
|---|---:|
| depth imbalance | -0.153 |
| microprice tilt | +0.559 |
| relative spread | -0.088 |
| 1-tick return | +0.242 |
| 5-tick return | +0.642 |
| 20-tick return | +0.503 |
