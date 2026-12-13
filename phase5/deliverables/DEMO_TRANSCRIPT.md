# Phase 5 demo transcript

Target runtime is **9:15**. Giando, Xyiao, and Jacopo each lead one segment of approximately three minutes. The local demo from `origin/develop` is integrated and rehearsed on this branch. See the [rehearsal results and position-view command](VERIFICATION.md). Fill bracketed cues from the evidence before recording. The terminal and replay should occupy most of the screen.

## Giando · Strategy, startup and operations · 0:00–3:00

**0:00–0:40 · Show the tagged checkout and the team entry point.**

“We’re butter_chicken_pasta. We started with one broker desk and three trading seats, each funded with $250,000. That gave us room to test different approaches and carry inventory with a cushion. By the finale our equity strategy was looking for directional book pressure and reacting to company news, subject to position and market checks. I’m Giando, and I’m covering our demo setup and bot operations.”

**0:40–1:45 · Start the real bot and exchange on localhost.**

Run `PYTHONPATH=engine:. python scripts/demo_local.py` from a prepared environment. Enlarge the terminal and keep the commands, startup, socket connection and sync sequence visible. The harness runs roughly 100 seconds and injects the shock about 53 seconds after launch. Keep the capture running to the final status so Jacopo can use the guard sequence from the same run. Prepare a separate view of numeric position quantities beforehand. The demo terminal filters output, so verify where the position view will come from during rehearsal.

“This starts the course exchange engine, our test market maker and our actual trader client. The WebSocket address is local. Here the seat connects and syncs its cash and holdings. The bot needs a portfolio snapshot before it can evaluate orders. That’s important on a restart because the exchange may still hold positions from the previous process.”

Point to a real seed decision and its fill. “This seed order [read symbol, quantity and price from the log] goes through the local exchange. Here is the fill and here is the resulting position. We’ll come back to this run when the shock hits. The local exercise uses our seed-order mode with a lower loss threshold so the guard can be exercised on camera.”

**1:45–3:00 · Switch to the December 3 replay and corroborating logs.**

“Here is the original December 3 session. Our saved logs show the four processes connected at 13:32:36 Central. If the sockets stayed up until the scheduled close, that covers about 81.9% of the block. [Give official uptime and limits result once verified.] The broker seat ID used the trader client for this run. Our finale strategy excluded ARENA-10 from its trading universe. [Show exchange evidence of the team’s futures position and margin outcome.]”

Handoff. “Next, Xyiao will trace what the bot did when a signal arrived.”

## Xyiao · Signals, news and Week 9 evaluation · 3:00–6:10

**3:00–4:00 · Show the original bot code and a replay book/tell window.**

“I’m Xyiao, and I’m covering our desk signals, news, and model evaluation. Our live desk signal used signed order-book depth imbalance and microprice tilt. When a tell arrived, it gave us a short window with a lower threshold. A candidate still needed a fresh, tight quote and a permitted position. Here’s the [symbol and tick] replay window. [Point at the book inputs, and show what the audit records for the team.] The saved strategy logs have zero desk or book order lines. [Give the course-scored count and alignment when available.]”

**4:00–5:05 · Follow two headlines from feed to audit.**

“At 13:38:40, ticker GOOGL, the headline says earnings fell by half. Our phrase rules abstained. At 14:10:16, also GOOGL, the word ‘recalls’ matched our negative lexicon and produced a sell classification. This line records the classifier decision. [Show the corresponding replay and order audit window.] Across the saved tape we found 28 classifications and zero logged finale news orders. On our retrospective hand labels, four of 23 directional items were called correctly and all five neutral items were left alone. On the separate course practice set, we measured [accuracy, count and neutral abstention].”

**5:05–6:10 · Show the reproducible model results and switch to the risk view.**

“For the Week 9 study we used depth imbalance, microprice tilt, relative spread, and returns over one, five and twenty ticks. We predicted the sign of the mid-price move ten ticks ahead. We trained on Week 2, held out Week 4, and fit feature scaling on the training session. In the existing results, logistic regression and the training-majority rule both got 64.2% on 455 holdout rows. Momentum only called 150 rows. On those same rows it got 78.0% and logistic regression got 67.3%. [Show any additional required starter baselines.] The weighted book rule ran in the finale. [Show the observed live tell outcome and explain the label difference.]”

Handoff. “Now Jacopo will show what happened to the portfolio and how the guard behaves.”

## Jacopo · Risk, results and postmortem · 6:10–9:15

**6:10–7:20 · Continue Giando’s localhost capture through the shock and guard.**

“I’m Jacopo, and I’m covering risk controls and performance. This is the same local run you saw start. At the shock, watch the portfolio mark and this guard log. We lowered the demo loss threshold to $150. The bot reports [actual trigger and loss], then [what the fills, positions and order log show]. Here is the position and P&L view immediately before and after.”

Show the guard log, order/fill evidence and marked positions. Describe any residual holdings if a close failed. Then show the December 3 replay at 14:17:49 and the corresponding seat log. “In the live block the venue halted AMD for five minutes after a velocity move. This line shows our live halt guard recording the restriction. [Show the replay halt and in-window order evidence.]”

**7:20–8:25 · Show the December 3 marked equity path and season comparison.**

“Our first trader’s equity moved from about $473,129 when it joined to $488,092 at the last pre-close tick in our window. That’s a gain of 3.16% with a 1.00% peak-to-trough drawdown in the observed marks. The seat synced 13 holdings at connect and logged zero finale strategy orders, so the move mostly reflects marked inventory it already held. [Show official audit and explain gaps for the broker or before join.] Across [number] comparable sessions, return dispersion was [metric]. During [shock], [what happened to exposure or marks]. In the ORCA IPO we bid for 200 shares and the seat logs record 143 allocated. The other graded IPO, [name], showed us [specific comparison]. The opponent behavior we underweighted was [evidence-backed example].”

**8:25–9:15 · Show test output and close on the postmortem.**

“Our first change would be to let risk-reducing orders work safely when a seat inherits a large position and to log the exact reason a signal fails a guard. Then we would validate the news and desk signals across unseen sessions with coverage and costs reported. The third change is a preflight check for portfolio sync and uptime before the open. Here is the final clean-clone test output and the tag for the version we recorded. The postmortem links the supporting replay and explains what each of us owned.”

## Recording checklist

- Rehearse local startup, a real order and fill, a legible guard event and numeric position and P&L views. The integrated rehearsal verified the guard and empty final positions. Capture both again in the recording. Use the deployed commit and original source labels when showing December 3.
- Open the live replay, the relevant audit excerpts, the headline practice results, the Week 9 holdout table, and the season risk evidence before recording. Replace brackets with verified findings or state a specific evidence gap out loud.
- Check your time, audio, terminal readability and speaker handoffs. Hide tokens and local credentials. Open the uploaded link using instructor-equivalent access before submitting.
