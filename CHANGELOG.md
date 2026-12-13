# Changelog

Versions follow MAJOR.MINOR.PATCH. The bot that ran on Dec 3, 2026 is 1.0.0.

## Unreleased

- Kill switch at the top of `on_tick`: position cap, gross cap, and a daily-loss
  stop that flattens and stays fired until the next session (`team/risk_guard.py`).
- CI runs the suite with a 70% coverage floor on `team/`, the offline smoke
  session and our integrated run.

## 1.0.0 (2026-12-03)

- The finale bot: news lexicon and depth-imbalance signals on the house venue.
