# butter_chicken_pasta · Season postmortem

## Strategy

We entered as a proprietary trading firm with $1 million split equally among a broker desk and three trader seats. We passed on the $300,000 exchange license. Three funded seats gave us room to try different strategies without spreading capital thin, and one broker desk limited the inventory risk we took on while learning to make markets. In the finale, all four recorded processes used the trader client, including the broker ID. The original split gave us balance-sheet capacity, but by December 3 our most important problem was managing the inventory already on those balance sheets.

The finale’s intended edge was to react to directional headlines and order-book pressure before the price moved. The news classifier used fixed bullish, bearish and neutral phrase rules, with abstention on mixed or unrecognized language. Our desk rule blended signed depth imbalance with microprice tilt when available and lowered its decision threshold during an explicit tell. It used fresh quotes, position and cash checks, and one-share orders. ARENA-10 was outside the strategy’s equity universe, consistent with a deliberate choice to stay flat in futures. Opening and closing futures positions and the exchange margin outcome remain unverified.

## Result, risk-adjusted

All four seat logs show connection at 13:32:36 CT and the close event at 16:00:26. Assuming uninterrupted connections, that is 81.9% of the scheduled window through 16:00. The close summaries report zero taker orders and zero of four flashes answered per seat. Trader 1 had 13 holdings at sync. First observed equity was $473,128.68 against $237,314 in reported cash, a roughly $235,815 equity-minus-cash gap. We carried material inherited exposure even with little recorded activity. The surviving seat records do not establish official uptime, the limit and liquidation result, or gross and net marked exposure.

| Observed window | Opening mark | Ending mark | Change | Return | Max drawdown |
|---|---:|---:|---:|---:|---:|
| Session 9 trader 1 | $473,129 | $488,092 | +$14,963 | +3.16% | 1.00% |
| Session 9 trader 2 | $473,002 | $488,081 | +$15,079 | +3.19% | 1.01% |
| Session 9 trader 3 | $473,187 | $488,241 | +$15,054 | +3.18% | 1.00% |
| Session 9 three traders combined | $1,419,130 | $1,464,414 | +$45,284 | +3.19% | 1.00% |
| Week 7 trader 1 | $408,358 | $394,302 | −$14,056 | −3.44% | 3.58% |

Finale marks run from the first common equity snapshot at tick 3165787 through pre-close tick 3170393. We summed seat equity at shared ticks and measured drawdown as the largest percentage drop from a running high. The broker has no comparable console equity series, and the marks omit the first 32 minutes. The Week 7 row uses the pre-open through 16:30 window from our evidence study, excluding the share grant. For trader 1, the sample standard deviation of the two observed returns was **4.67 percentage points**. With two windows of different lengths, that measures observed dispersion only. We could establish only these two windows from the available marks. We did not verify an official season score. [Session 9 marks](../logs/console_butter_chicken_pasta_trader_1.log) · [Week 7 evidence study](../EVIDENCE.md)

## What the leaderboard taught us

**Inventory explained more of the result than the signals did.** The live rule blocked new exposure above $12,000 gross, and even a reducing order still faced a 12-share symbol cap. A restart with inherited holdings could leave the bot unable to add or chip away at a position. The saved logs show zero finale strategy order lines, though they do not show the reason each candidate was blocked. The marked gain therefore provides no execution evidence for the proposed edge. During the market-wide economic print around tick 3167191, trader 1’s mark rose about $8,770 over 60 ticks. The local guard logged a five-minute AMD halt at 14:17:49 after a 5.2% one-minute move. The halt stopped new exposure in AMD while the inherited positions remained exposed to market moves. The original exchange replay and audit were unavailable for this report. The local evidence cannot identify a specific opponent or verify the official tell and news scores. [Session 9 guard and event log](../logs/butter_chicken_pasta_trader_1.log)

**Held-out predictability depended on the comparison.** Our Week 9 logistic regression used depth imbalance, microprice tilt, relative spread, and 1-, 5- and 20-tick returns. It predicted the sign of the 10-tick future mid-price move. We removed unchanged outcomes, scaled on Week 2 only, and held out Week 4 by session. Logistic regression and the train-majority baseline both hit 64.2% on 455 rows. On momentum’s 150 non-abstaining rows, momentum hit 78.0% and logistic regression hit 67.3%. Depth imbalance hit 49.6% on 452 rows. The median absolute 10-tick move was 3.0 bp against a 4.2 bp median quoted spread. The fixed book rule on December 3 had zero logged strategy orders, so there is no live action hit rate in our seat logs. These baselines are from our research script. The course starter and official live tell results were unavailable for comparison. [Week 9 results](../ml/results.md)

**Our news rules abstained too often.** On our post-session hand labels, the shipped lexicon correctly called 4 of 23 directional headlines and abstained on all five neutral headlines. At 13:38:40 it abstained on a GOOGL earnings decline. At 14:10:16 it classified the GOOGL recall as a sell, with no corresponding strategy order in the saved log. We need separate measures for label agreement and actual orders inside the exchange’s reaction window. The first headline is N01188 at tick 3165979, and the recall is N02205 at tick 3166996. Official practice-set accuracy and exchange-scored reactions remain unverified. [Session 9 news log](../logs/butter_chicken_pasta_trader_1.log)

**Allocation and aftermarket risk need separate decisions.** For ORCA, the logs show a 200-share bid at $28 and a 143-share allocation per reported trader. An accepted bid therefore left less inventory than the requested size. We should size for uncertain allocation and plan the opening exposure from the confirmed fill. We could verify ORCA’s allocation from our seat logs. We could not verify the order, allocation or aftermarket result for the other graded IPO from the available records. [ORCA session evidence](../../phase1/session_w4_logs/README.md)

## Another month

1. **Make recovery reduce risk.** Permit one-share reductions from above the normal symbol limit while blocking additions. Test with the December 3 starting inventory and log the exact guard outcome for every qualifying candidate.
2. **Test signals at the price we can trade.** Evaluate on multiple untouched sessions and the official practice headline set. Report matched-row accuracy, opportunity coverage and returns after spread and fees before changing the live rule.
3. **Make readiness observable.** Run a preflight before the scheduled open that confirms per-seat authentication, portfolio sync, fresh quotes and the kill switch. Rehearse a disconnect and verify that order flow stays blocked until the seat reconciles.
