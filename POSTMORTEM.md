# Season postmortem: butter_chicken_pasta

**In the three-hour finale our bot sent no orders.** It stayed connected, read every headline, and refused every trade because of a position cap we set ourselves. Our seats gained 3.2% anyway, because they held stock from earlier weeks and the market rose. We take no credit for that gain. This document covers why the bot was silent, what it would have taken to trade well, and what we would change.

Our results come from our own seat logs ([phase5/EVIDENCE.md](phase5/EVIDENCE.md)). The replay comes from the venue's recording ([phase5/REPLAY.md](phase5/REPLAY.md)), which we have from 13:00 to 14:26 of the three hours.

## Strategy

We put $250,000 into each of three trader seats and one broker desk, and bought no exchange licence. The plan was three different strategies side by side, plus market making once the broker had inventory control.

- **The traders never diversified.** They ended up running the same code. In the finale only `trader_1` was allowed to trade, and the three equity paths were almost identical (returns of 3.16%, 3.19% and 3.18%; +$45,284 on $1,419,130 together). We had one bet in three accounts.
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

**Our risk limit was wrong, not strict.** The finale code capped gross exposure at $12,000 and counted everything the seat held. With $235,815 already in the book, every opening order was over the cap before its signal was considered. Orders that reduced a position hit a second cap, 12 shares, which also counted inherited stock. Every test that expected an order started from a flat book, where the bot traded normally.

**The replay confirms it, and shows that the fix alone was not enough.** We ran the real bot over the venue's recording from the second we joined. A tell counts as right if our orders went the way the desk traded next:

| Starting book | Bot | Orders | Tells traded the right way | Headlines traded |
|---|---|---:|---:|---:|
| Carried, as on Dec 3 | As run | 0 | no cases | 0 |
| Flat, as in our tests | As run | 97 | 12 of 18 | 0 |
| Carried | Caps on new trades only | 88 | 12 of 16 | 0 |
| Carried | Same, plus the tell model below | 215 | 78 of 118 (66%) | 0 |

With only the cap fixed, the bot trades but reaches 16 tells, far short of 50. It still misses the one headline it understood in that window. By 14:10 the order-book signal had used up its short limit in Alphabet, so the sell had no room: a signal with no edge had crowded out one that had some. With the tell model the bot would have cleared the bar of 65% on 50 tells, though only just.

| Time (CT) | Event | What the bot did |
|---|---|---|
| 13:29:58 | AAPL earnings, +8.2% | Not connected. We joined at 13:32:36 and covered 81.9% of the block |
| 14:10:16 | "Alphabet recalls streaming tier over safety concerns" | Called it a sell. No order |
| 14:16:36 | Economic print, +3.3% market-wide | No order. Equity +$8,770 in 60 ticks |
| 14:17:49 | AMD, then INTC halted for five minutes | Marked both as halted, then resumed |
| 14:57:12 | TSLA halted 13 seconds after +8.4% earnings | Marked it as halted through three halts, to 15:12:18 |
| 15:01, 15:16, 15:32 | Netflix miss, Apple breach, NVIDIA surge | Called all three correctly. No orders |
| 16:00:26 | Close | 0 orders, 0 fills, 4 flashes unanswered |

**The desk's tells were in plain sight.** The desk traded under its own name, `house_desk`, 2,880 times in 86 minutes. Its small prints announce its large orders. We looked for tells in the order book and never read the trade feed. The course's Week 9 pack, dated Nov 7, held 200 sessions of training history, and nothing in our repo used it.

**The news model was careful but nearly blind.** Of the 28 headlines we saw live, we labelled 23 as directional by hand. The lexicon called 4 correctly (17%), none wrongly, and abstained on 19. It abstained on all 5 neutral ones. It knew "misses" but not "earnings fall by half". We had time to do better: 10 ticks after a headline the price had often barely moved, and by 60 ticks it agreed with our label in 6 of 8 cases. The repo has no recorded score on the practice headline set.

**Opponents and costs.** Takers paid 400 basis points and makers paid 100. Trades with the house desk were free on both sides, so quoting to the desk was the only free trading in the market. Team mvk_trading did that for about $570,000 of volume. Our broker seat, bought for exactly this job, was idle. At the other extreme, team smo's four bots took liquidity in 90% of their 2,124 trades and paid about $20,800 in 86 minutes.

**The IPOs rewarded the bid.** We asked for 200 shares of ORCA at $28 and each trader got 143. ORCA crossed at $26.44 in week 7 and stood at $30.74 on Dec 3. For LUNA we cut the request to 100 shares at $52. It stood at $62.81 on Dec 3, but we have no log of our allocation.

### Machine learning

No trained model ran on Dec 3. We built two afterwards. The first predicts the price from the order book. The second predicts the desk's orders from its tells, and is the one in the bot.

**First study** ([results](phase5/ml/earlier_study.md)). A logistic regression on depth imbalance, microprice tilt, spread and recent returns predicts the mid price 10 ticks ahead. We trained on week 2 and tested on week 4. It got 64.2% of 455 rows, the same as always guessing "up". On the 150 rows where momentum takes a side, momentum got 78.0% and the model 67.3%. The typical move (3.0 bp) was smaller than the spread (4.2 bp), so we did not trade any of them.

**Second study: the desk's tells** ([results](phase5/ml/results.md)), from the Week 9 history.

- **Label:** the direction of the desk's large order three ticks after a small print, or none. We did not use the price, because the desk later trades back to flat and moves it again.
- **Features:** the print's size, whether it repeats the side of the desk's previous small print in that stock, the gap since the last print, the desk's position, 10-tick momentum and book imbalance.
- **Split by session:** 140 train, 60 test. The finale tape is a second test.

| Predictor | 60 test sessions | Finale: desk's next trades |
|---|---:|---:|
| Lookup table on size and repeated side | 84.5% ± 0.2 | 68.9% ± 2.4 |
| Gradient boosting on all six features | 84.0% ± 0.2 | not run |
| Follow the tell's side (`w9_starter.py` baseline) | 49.8% | 51.7% |
| 10-tick momentum (`w9_starter.py` baseline) | 50.1% | not run |
| Book imbalance, the rule we traded | 49.9% | not run |

Two features carry the whole signal, so the bot uses the table. A buy of 1 share after another buy means the desk will buy. After a sell, it means the desk will sell. The live score is lower partly because the desk's orders were split: on the 118 finale tells followed by a clean large order, the table is right 83.9% of the time.

## Another month, in order

1. **Never block the way out, and log every refusal.** The 12-share cap could refuse a sale from 20 shares to 19. An order that reduces a position must always pass, and each refused order must say which limit refused it. That log line would have shown the bug within minutes.
2. **Alert on silence.** Page someone when a bot that should be trading has sent nothing for ten minutes. On Dec 3 that alarm would have rung at 1:42 pm, with over two hours left to fix the cap.
3. **Test from the book we will actually hold.** Start every rehearsal from the seat's real positions. The bug is invisible from a flat book.
4. **Use the course's data before the block.** The rule was learnable from the Week 9 pack, and the table takes seconds to train. This was the cheapest edge of the season.
5. **Give each signal its own risk budget,** and only after it has an out-of-sample hit rate on file. The weaker signal must not be able to block the better one.
6. **Replace the lexicon with a trained classifier.** It covered 17% of directional headlines against a bar of 65%.
7. **Quote to the desk with the broker seat, and size the inherited exposure.** Half of our equity followed the market by accident.

**Already done:** a flag that makes the caps count only what the session adds ([pull request 10](https://github.com/JacopoMichelacci/systematic_trading/pull/10)), the tell model behind its own flag (`team/tells.py`), and a tested kill switch that never refuses a risk-reducing order (`team/risk_guard.py`).

## Who did what

From the git history. Yixiao Zhang wrote the week 3 and 4 strategies and the week 8 lead-lag router. Giandomenico Porfidia wrote the week 4 IPO bidding, the risk-first trader, the block supervisor, the week 7 flash response, and the kill switch, tests and this analysis. Jacopo Michelacci set up the environment, wrote the first market-making bot, the finale strategy and the Phase 4 operations report, committed the finale logs and packaged the first Phase 5 release. Saatvik Rao, who has since left the team, set up the repo, wrote the Level 1 bot and the UML, and assembled Phase 0. We used GenAI as a pair programmer, including for the final tests and this analysis.
