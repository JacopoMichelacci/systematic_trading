# Season postmortem: butter_chicken_pasta

**In the three-hour finale our bot sent no orders.** It stayed connected, read every headline, and a position cap we set ourselves refused every trade. Our seats gained 3.2% anyway, because they held stock from earlier weeks and the market rose. We take no credit for that gain. This document covers why the bot was silent, what trading would have shown, and what we fixed.

Every finale number below comes from our own seat logs through `scripts/finale_evidence.py`. The tables are in [phase5/EVIDENCE.md](phase5/EVIDENCE.md). The venue's session recording is not in the repo, so we cannot describe what other teams did.

## Strategy

We put $250,000 into each of three trader seats and one broker desk, and bought no exchange licence. The plan was three different strategies side by side, plus market making once the broker had inventory control.

- **The traders never diversified.** They ended up running the same code. In the finale only `trader_1` was allowed to trade, and the three equity paths were almost identical (returns of 3.16%, 3.19% and 3.18%). We had one bet in three accounts.
- **The broker never made a market in a block we have logs for.** We held it back until it could manage inventory, and `team/broker.py` never got past a first inventory skew. The broker seat ran the trader code instead. A quarter of our capital sat in a role we did not play. This was the worst decision of Phase 0.
- **Our best work was reacting to events.** In week 7 the four seats answered all 304 flashes across five venues with no rejected order. In week 8 we routed orders on lead-lag links between stocks.

For the finale we ran two signals on the house venue with one-share orders: a phrase lexicon for the news tape, and the sign of order-book depth imbalance for the desk's tells. We stayed out of ARENA-10, so there was no margin call.

## Result, risk-adjusted

| `trader_1` | Return | Volatility per snapshot | Mean / volatility | Max drawdown | Season score |
|---|---:|---:|---:|---:|---:|
| Week 7 block (Nov 13) | −3.44% | 0.287% | −0.444 | 3.58% | −0.520 |
| Finale (Dec 3) | +3.16% | 0.247% | +0.159 | 1.00% | +0.109 |

A snapshot is 60 exchange ticks. The score is the season's own formula applied to our path. We have full equity paths only for these two sessions, so this is thin evidence on dispersion. Even so, two blocks with almost no trading landed 6.6 points apart.

![trader_1 net worth in the finale](phase5/finale_equity.png)

The finale gain was market exposure. `trader_1` joined with $473,129, of which at least $235,815 was stock. It made $14,963, and $8,770 of that came in the 60 ticks after the +3.3% economic print. We did not choose that exposure or size it, and a −3.3% print would have cost about the same.

## What the leaderboard taught us

**Our risk limit was wrong, not strict.** The finale code capped gross exposure at $12,000 and counted everything the seat held. With $235,815 already in the book, every opening order was over the cap before its signal was considered. Orders that reduced a position hit a second cap, 12 shares, which also counted inherited stock. Every test that expected an order started from a flat book, where the bot traded normally. The logs show no change to the bot during the block, although the missing `ORDER` lines were there to see from the first minutes.

**The replay, from our logs (CT):**

| Time | Event | What the bot did |
|---|---|---|
| 13:32:36 | All four seats connect | 32 minutes late: 81.9% of the block, against a bar of 80% |
| 14:10:16 | "Alphabet recalls streaming tier over safety concerns" | Called it a sell. No order |
| 14:16:36 | Economic print, +3.3% market-wide | No order. Equity +$8,770 in 60 ticks |
| 14:17:49 | AMD, then INTC halted for five minutes | Marked both as halted, then resumed |
| 14:57:12 | TSLA halted after +8.4% earnings, three halts in a row | Marked it as halted until 15:12:18 |
| 15:01, 15:16, 15:32 | Netflix miss, Apple breach, NVIDIA surge | Called all three correctly. No orders |
| 16:00:26 | Close | 0 orders, 0 fills, 0 rejections, 4 flashes unanswered |

**The news model would have failed too.** We labelled the 28 headlines by hand after the block: 23 had a direction. The lexicon called 4 of them correctly (17%), got none wrong, and abstained on 19. It abstained on all 5 neutral ones. It knew "misses" but not "earnings fall by half" or "margins shrink". With no cap at all we would have traded 4 headlines, and the bar was 65% of at least 20. The repo has no recorded score on the practice headline set. A score would probably have exposed this before Dec 3.

**The desk signal had no evidence behind it.** The machine learning study below puts depth imbalance at 49.6% out of sample, a coin flip. The repo has no test of its accuracy from before Dec 3. No event named as a desk tell appears in our logs, so we cannot say what the hidden rule was.

**Costs changed the game.** The house taker fee was 400 basis points in the finale, up from 200 in week 7. A round trip cost 8%, more than the economic print moved. At that price, trading to follow the news buys the grade and loses money, so one-share orders were the right size.

**The IPOs rewarded the bid.** We asked for 200 shares of ORCA at $28 and each trader got 143. ORCA crossed at $26.44 in week 7 and stood at $30.74 on Dec 3. For LUNA we cut the request to 100 shares at $52. LUNA was at $62.81 on Dec 3, but we have no log of our allocation. The shocks taught the opposite lesson: the +8.4% TSLA print halted the stock within 13 seconds, so reacting to the announcement was already too late.

### Machine learning

No trained model ran on Dec 3. We built this one afterwards to test the rule we had traded.

- **Label:** the sign of the mid-price move over the next 10 ticks, with no overlapping rows.
- **Features:** depth imbalance, microprice tilt, relative spread, and 1, 5 and 20-tick returns.
- **Split by session:** trained on week 2 (Oct 9, 1,104 rows), tested once on week 4 (Oct 23, 455 rows).

| Predictor | Test hit rate | On the 150 rows where momentum takes a side |
|---|---:|---:|
| Logistic regression | 64.2% ± 2.2 | 67.3% |
| Majority class of the training session | 64.2% ± 2.2 | 64.0% |
| Momentum, sign of the 5-tick return | n/a | 78.0% ± 3.4 |
| Depth imbalance, our finale rule | 49.6% ± 2.4 | 48.0% |

The regression ties a baseline that always says "up", because prices rose in 64% of the test rows. One line of momentum beats both. None of it is tradable: the median move was 3 basis points and the median spread was 4. We chose these baselines ourselves, since `w9_starter.py` is not in the repo.

## Another month, in order

1. **Alert on silence.** Page someone when a bot that should be trading has sent nothing for ten minutes. On Dec 3 that alarm would have rung at 1:42 pm, with over two hours left to fix the cap. Nothing else on this list matters if the bot does not trade.
2. **Test from the book we will actually hold.** Start every pre-block rehearsal from the seat's real positions. The bug takes one line to reproduce with a carried book and is invisible without one.
3. **Score every signal before it trades.** Both finale signals fail the offline checks we ran afterwards. The rule: no out-of-sample hit rate on file, no live orders.
4. **Replace the lexicon with a trained classifier.** Coverage is the problem, 17% against a bar of 65%. Precision was fine.
5. **Run the broker, or return the capital.** With taker fees at 400 basis points, quoting was the side of the market being paid.
6. **Choose the inherited exposure.** Half of our equity followed the market by accident. Hedge it or size it.

**Already done:** a flag that makes the caps count only what the session adds ([pull request 10](https://github.com/JacopoMichelacci/systematic_trading/pull/10)), and a tested kill switch that never refuses a risk-reducing order (`team/risk_guard.py`).

## Who did what

From the git history. Saatvik Rao set up the repo, wrote the Level 1 bot and the UML, and assembled Phase 0. Yixiao Zhang wrote the week 3 and 4 strategies and the week 8 lead-lag router. Giandomenico Porfidia wrote the week 4 IPO bidding, the risk-first trader, the block supervisor, the week 7 flash response, and the kill switch, tests and this analysis. Jacopo Michelacci set up the environment, wrote the first market-making bot, the finale strategy and the Phase 4 operations report, and committed the finale logs. We used GenAI as a pair programmer, including for the final tests and this analysis.
