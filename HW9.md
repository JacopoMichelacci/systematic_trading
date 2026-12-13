# HW 9: CI/CD, testing and the finale bot

Team butter_chicken_pasta: Giandomenico Porfidia, Jacopo Michelacci, Yixiao Zhang.

| Part | Where |
|---|---|
| Test suite | `tests/test_risk_guard.py`, `test_failure_modes.py`, `test_signals_and_accounting.py`, `test_sim_integration.py`, `test_session_caps.py` |
| Kill switch | `team/risk_guard.py`, called first in `MyTrader.on_tick` |
| CI | `.github/workflows/checks.yml` |
| Integrated run | `scripts/integrated_run.py`, output in `artifacts/` |
| Run-book | `docs/RUNBOOK.md` |
| Test and simulator output | `artifacts/make_test.txt`, `artifacts/make_sim.txt` |

**Level claimed.** The finale bot claims **Level 4 (Survive)**: position limits, a cash check and a daily-loss halt, in `team/risk_guard.py` and `FinaleStrategy._order` in `team/finale.py`.

## 1. Tests

110 new tests, 567 in total. The suite needs no network. One smoke check asks Yahoo for a live price and skips itself when offline.

- **Async:** a headline travels through the real SDK handler, and only the one we take a side on produces an order.
- **Failure injection:** a market whose every query raises, and books that are empty, one-sided, crossed, zero, NaN or stale. `on_tick` returns None each time, and the bot trades again when the book recovers.
- **Simulator:** the bot's cash, positions and net worth reconcile with its fills.
- **Determinism:** two runs give the same equity curve. The test also requires that the bot traded and that another price path gives another curve. `SimSession(seed=...)` does not reach equity prices, which the engine draws from `FUNDAMENTAL_SEED`, so a test that only varied `seed` would pass without checking anything.

We also broke the code on purpose in nine ways, such as letting the stop release itself or netting shorts against longs. Eight made a test fail. The ninth removed a check that a second check repeats.

## 2. Kill switch

The limits are 250 shares per symbol, $300,000 gross and $10,000 of session loss. The loss stop closes every position, then `on_tick` returns None until the next session. The tests drive P&L through the limit, restore it and reconnect, and the bot stays stopped for 500 more ticks. Rejected closing orders are retried about every 5 seconds, at most 25 times.

The stop does not survive a restart of the process. The run-book covers that case.

## 3. CI

Every push installs, runs the suite with a 70% floor on `team/`, then runs the smoke session and our integrated run. Coverage is **78.58%**. The lowest file is `team/run_block.py` (20%), the process supervisor.

## 4. Integrated run

2,000 ticks, seed 7, AAPL, NVDA and TSLA. The simulator has no news and a symmetric book, so the finale signals never fire there. The run uses the bot's seed basket and heartbeat, which it keeps for venues with low taker fees.

| Measure | Value |
|---|---|
| Total return | -0.0092% ($-9.19 on $100,000) |
| Volatility of returns (per 60-tick snapshot) | 0.0097% |
| Sharpe-like ratio (mean / vol, per snapshot, not annualised) | -0.028 |
| Max drawdown | 0.0649% |
| Season score (`exchange.scoring.score_equity`) | -1.024 |
| Turnover (traded notional / starting equity) | 5.90% ($5,902, 27 fills) |
| Taker cost | $2.95 |
| Maker rebate earned | $0.00 (no passive fills; the simulator pays no rebate) |

The same run on 20 other price paths: mean P&L $-7.26, standard deviation $31.63, range $-62.05 to $+46.19, 9 of 20 positive, worst drawdown 0.116%.

The half-spread cost about $4 and fees $2.95, so costs explain most of the $9.19 loss. This strategy has no edge to show. The season score is poor mainly because cash earns interest and this return falls short of it.

## 5. Git flow

Our convention: `main` and `develop` change through a pull request approved by a teammate who did not write it. GitHub does not enforce it, and we did not always keep to it. Part of the first HW 9 work was pushed straight to `develop`, and the release and the hotfix were merged on the last evening before a teammate had reviewed them.

- Feature pull request: https://github.com/JacopoMichelacci/systematic_trading/pull/10. Its first commit holds only the tests and fails CI. The next adds the flag and passes. Jacopo reviewed it in a comment and merged it.
- Flag: `BCP_SESSION_CAPS`, off by default. `test_off_path_is_unchanged` passes on the code from before the flag.
- Release: `v1.1.0` on `main`, with its entry in `CHANGELOG.md`.
- Hotfix: `hotfix/repeated-headline`, branched off `main`, tagged `v1.1.1` and merged back into `develop`. The bot remembered headlines across sessions, so one left running would have ignored a headline that came back in a later session. `test_a_repeated_headline_counts_again_in_a_new_session` fails without the fix.
- The tag list and the commit graph are in `docs/GIT_FLOW.md` on `develop`, since they can only be recorded after the tags exist.
