# Phase 5 submission plan

> **Superseded.** These are planning notes from before we had the exchange's
> recording and the Week 9 pack. The open questions below are answered in
> [POSTMORTEM.md](../../POSTMORTEM.md), [REPLAY.md](../REPLAY.md) and
> [ml/results.md](../ml/results.md), as far as our records allow.

The final submission is due Saturday, December 12, 2026 at 11:59 p.m. CT. This is the team’s first submission. Use the four official Part A check lines as evidence for the postmortem.

## First decisions for the team

1. Download the Session 9 exchange recording or open the instructor dashboard’s REPLAY tab. Also collect the official Part A pass/partial/fail lines, Week 9 starter and practice data, the official practice headline set, and season leaderboard snapshots. Save the timestamps and provenance. The current branch has seat logs but no Session 9 exchange JSONL.
2. Confirm the three presenters by full name and agree on actual ownership. Phase 0 lists Jacopo, Giandomenico, Saatvik and Yixiao, while the current assignment request says three presenters. Use the current team roster for submission and accurately credit earlier contributors where relevant.
3. The six existing commits from `origin/develop` through `1e0e5a9` are integrated into `phase5-finale`. They already provide a kill switch, regression tests, local demo, integrated risk run, evidence generator and Week 9 study. See [verification results](VERIFICATION.md) for the integrated code and local rehearsal. Preserve `a00dc63` as the repository reference for the December 3 bot and verify the exact live launch configuration with the operators.

## Part A · Session 9 live readiness, 7 points

The December 3 block has already happened. Use the original exchange recording and official check lines as the grading record.

| Check | Full credit target | What the saved seat logs support and what to verify |
|---|---|---|
| Connection and limits | At least 80% of 13:00–16:00 CT under the team ID, limits respected and no liquidation | Four named processes connected at 13:32:36 and logged the close at 16:00:26. Assuming continuity, they cover 147m24s of the scheduled 180 minutes, about 81.9%, with a 3m24s cushion. Check official connection intervals, rejects, limits and liquidation in the audit. The broker ID connected as a trader process. |
| ARENA-10 | Trade within margin without a margin call, or deliberately stay flat | The shipped strategy excludes the future from its equity universe, and an existing offline test exercises the exclusion. Verify opening and closing futures positions, orders and any margin calls in the audit. |
| Desk tells | At least 50 scored moments and at least 65% aligned with the hidden rule. Partial at at least 57% and statistically significant, or 10–49 moments at 80% or better | The active strategy uses signed book imbalance and microprice tilt. The saved Session 9 strategy logs contain no `FINALE TELL ORDER` or `FINALE BOOK ORDER` lines. Obtain the exchange-scored opportunities, actions and agreement. |
| News | Correct net order side after the headline and before the move for at least 65% of at least 20 directional headlines. Trade fewer than 40% of neutral headlines. Reaction time is reported. | Trader 1 logs 28 classification lines and zero `FINALE NEWS ORDER` lines. The develop branch’s retrospective hand labels classify 23 as directional, with four aligned lexicon calls and five neutral abstentions. Check audit orders by headline ID, symbol and move window to get the live grading result. Take reaction time from the first qualifying order and show missing reactions explicitly. |

All four logs say zero taker orders in the close summary. The first trader’s equity view already shows +$201.41 realized P&L at connect, so treat that as an opening balance. The differentiated news classification lines and the absence of logged strategy orders point to a gap between signal and execution. Inspect the live code and audit snapshots for inventory, book freshness, spread and halt checks. Prioritize a replay reproducer for the inherited-position interaction. The live logic blocks orders above a $12,000 gross cap when they fail to reduce the absolute position, and a reducing order must still satisfy the per-symbol cap of at most 12 shares. Trader 1 synced 13 holdings and $237,314 cash against $473,128.68 first marked equity. The logs do not isolate the rejection reason for each candidate.

## Part B · Engineering, analysis and presentation, 13 points

### Collect and reproduce the evidence

- Run `PYTHONPATH=engine:. python scripts/replay_session.py <session9.jsonl> --port 8765 --speed 1 --loop` and point a local viewer at the port, or use the dashboard’s REPLAY tab. Start playback with the viewer ready and preserve original event IDs, ticks and CT timestamps. The loader expects exchange `ts` and `msg` records. It skips audit-only records, so pair the replay with the official order and connection audit. The seat `.log` files are useful for cross-checks.
- Capture the Session 9 connection and portfolio sync, one headline classification with the resulting action or absence of it, one desk-tell window and one shock/halt. Include timestamped screenshots or excerpts and links to the corresponding artifact in the report. Track the relevant shock and both graded IPO windows across the season. The Phase 1 logs substantiate ORCA with a 200-share bid at $28 and 143 allocated shares per reported seat. Confirm the second graded IPO in Canvas/replay because scenario files contain several listings. Recover acceptance, allocation, marks and a genuine lesson for each. For opponent behavior, identify a concrete repeated pattern in the tape, state your prior expectation, and use attribution only where the recording supports it.
- For Week 9, reproduce `scripts/w9_model.py` from develop on the Week 2 train and Week 4 holdout recordings named in its results. Use strictly pre-decision depth imbalance, microprice tilt, relative spread and 1-, 5- and 20-tick returns. Document the sign of the 10-tick future mid move, treatment of ties, train-only scaling and split by session. Obtain `w9_starter.py` to verify the required baselines. Report hit rate, prediction count and coverage, plus same-row comparisons. Develop’s existing table shows 64.2% for logistic regression and majority on 455 holdout rows. On momentum’s 150 non-abstaining rows, momentum had 78.0% and logistic regression 67.3%. Its target is next mid-price direction over the stated horizon, so use official live tell labels for the live benchmark. The deployed finale rule blended book features with fixed weights. The study is a separate experiment.
- Score the shipped headline lexicon on the official practice set before any tuning. Report exact three-way accuracy, class counts, directional accuracy with abstentions in the denominator, and neutral trade or abstention rate as applicable. Show the 13:38:40 GOOGL earnings abstention and 14:10:16 GOOGL recall sell classification as live cases, then match both to audit outcomes. The hand-labelled live tape provides a separate diagnostic sample.
- Build a season participation table across all nine weeks. Each row should give the scoped session, launch or uptime evidence, active seats, shocks or IPOs, and links. Flag weeks where only partial evidence survives.

### Finalize the [2–3 page postmortem](POSTMORTEM.md) in the required order

1. **Strategy.** Explain the proprietary trading firm, the intended edge, how it changed through the season, and how the $1M split between one broker desk and three traders at $250k each worked out. Compare that original allocation with the live finale deployment, including the broker ID running the trader client and actual seat behavior.
2. **Result, risk-adjusted.** Use a compact season table with a comparable opening/closing mark convention, net P&L and return after fees where measurable, peak-to-trough drawdown, gross/net exposure and per-session dispersion. Define sample standard deviation across session returns and state the sample size and scope. Calculate team drawdown on synchronized total seat equity, with any missing seat called out. Distinguish inherited inventory, new trade P&L, and cash flows. Use consistent marks and sampling frequency. If reporting the exchange season score, use its official values or label any reproduction explicitly. The verified partial Session 9 observed windows below start at connect and end at tick 3170393. The broker console lacks a comparable equity series.
3. **What the leaderboard taught you.** Explain where the model or execution assumptions failed. Include the replay evidence, the specific opponents or behavior you underestimated, shocks, both IPOs, ML baselines and the official practice news evaluation. Keep comparison windows and evidence types clear.
4. **Another month.** Rank specific fixes by impact. Start with a reduce-only path for inherited inventory and clear per-guard decision telemetry. Next, test classifiers against unseen sessions and quote/fee-adjusted outcomes. Then strengthen preflight and replay acceptance with fresh books, sync, session coverage and reconnect behavior. Give each a measurable acceptance criterion.

| Seat | First observed equity | Last pre-close equity | Change | Return | Max observed drawdown |
|---|---:|---:|---:|---:|---:|
| Trader 1 | $473,128.68 | $488,092.13 | +$14,963.45 | +3.16% | 1.00% |
| Trader 2 | $473,002.03 | $488,080.85 | +$15,078.82 | +3.19% | 1.01% |
| Trader 3 | $473,186.79 | $488,241.09 | +$15,054.30 | +3.18% | 1.00% |

These changes are measured in the December 3 console logs. Develop also has a Week 7 trader 1 comparison and an equity figure. That comparison alone is sparse for season-wide dispersion. Keep local integrated-run statistics labelled as simulated.

### Validate, record and submit

- Verify the eventual season tag from a clean clone with no `.env`. Run `make install && make test && make sim` in the grading environment. The current install target uses pip and version ranges. Prepare a compatible offline wheel source or confirm the course-supplied environment, then rerun with networking disabled. Save command output and explain credential-dependent test skips. On the integrated branch, `make sim` completed and `PYTHONPATH=engine:. .venv/bin/python -m pytest tests/ -q` yielded 534 passed and 2 skipped. The full chain also passed from a clean Git archive without `.env` using a pre-staged Python 3.12 macOS wheelhouse. See [reproduction steps](VERIFICATION.md) and repeat on the final season tag.
- Audit reachable history and the tagged tree for tracked `.env` and credential values without printing secrets. The filename history check returned no tracked `.env` in fetched refs and Git ignores the local file. Keep the terminal and video clear of credentials.
- Use the rehearsal checks in [DEMO_TRANSCRIPT.md](DEMO_TRANSCRIPT.md). Record 8–10 minutes with all three presenters. Show the bot start and connect, explain actual decisions, show a guard fire and show a position/P&L view. Verify the instructor can open the final link.
- Put `POSTMORTEM.md` or a 2–3 page PDF, the video URL, the final repository URL at the published season tag, and one paragraph of named contributions into one team submission. Confirm the exact tag convention in the course materials. Verify all links and the Canvas submission receipt.

Contribution paragraph template — “[Full name] owned [verified area] and presented the startup and operations flow. [Full name] owned [verified area] and presented the signals and holdout evaluation. [Full name] owned [verified area] and presented risk, P&L and the postmortem. [Add shared work or earlier contributions where applicable.]”
