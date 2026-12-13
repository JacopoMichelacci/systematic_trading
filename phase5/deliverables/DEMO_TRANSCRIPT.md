# Phase 5 demo script

Three recordings joined into one video of 8 to 10 minutes. Each person presents
what they built. Run every command from the repo root with the project's Python
environment active. Nothing here needs the network.

| Part | Who | Covers | Target |
|---|---|---|---|
| 1 | Giandomenico | Startup, a trade, the kill switch, the Dec 3 connection | 3:15 |
| 2 | Yixiao | Event strategies, the desk's tells, the Week 9 model | 3:00 |
| 3 | Jacopo | The finale strategy, why it sent no orders, result and lessons | 3:00 |

Before recording: close `.env` and anything that shows the team token. Make the
terminal text large. Say it in your own words, and be ready to explain any line
you show. Keep the demo run uncut: the spoken parts fill the waits, and the
video must not fall under 8 minutes.

## 1. Giandomenico

**Before pressing Enter**

> We're butter_chicken_pasta. We started with a million dollars, split evenly
> across three trader seats and one broker desk. I'm Giandomenico. I'll show one
> of our bots starting up, trading, and shutting itself down when it loses too much.

```sh
DEMO_PORT=8801 PYTHONPATH=engine:. python scripts/demo_local.py
```

**At `Connected` and `Portfolio synced` (about 10 s)**

> This runs the course exchange on my computer, with a test market maker and our
> trader. The bot has connected and synced its cash and positions.

**At the first `SEED BUY` and `Fill` (about 18 s)**

> Here the bot decides to buy one share, and the next line is the exchange
> confirming the fill. This is a demo mode that buys one share of each stock.

**While it keeps buying (about 28 s)**

> While it buys, every order passes a risk check first. We allow at most 250
> shares of one stock and 300,000 dollars in total. An order that reduces a
> position is always allowed, because a risk limit should never stop us from
> getting out.

**At `KILL SWITCH` (about 55 s)**

> We just injected a flash crash. I built this kill switch. It checks our loss
> before any trading logic runs. For the demo the limit is 150 dollars; normally
> it's 10,000. It sells everything, then blocks new orders for the rest of the session.

**While it sells and after (about 75 s)**

> You can see it sell one stock at a time. If a sale is rejected, it waits about
> five seconds and tries again, up to 25 times, so it never floods the exchange.
> Now watch the net worth line. Once everything is sold it stops moving, because
> we hold nothing.

**At the final summary (about 1:45)**, read the line out: fills, kill switch
fired, zero new trades after it. Then show the positions and P&L from that run:

```sh
python scripts/demo_positions.py
```

> At the start we hold 20 shares of each stock, which the exchange hands out.
> Then the purchases. At the end we are flat, and this is the loss we took.

**Show `RiskGuard.step` and `observe` in `team/risk_guard.py`**

> This is the code. Step runs first on every tick. It compares our equity with
> where the session started. If the loss passes the limit, it sets tripped to
> true, and nothing sets it back until a new session opens. A recovery doesn't
> release it, and neither does a reconnect. Our tests check both.

**The real session**

```sh
grep -hE '13:32:36.*Connected to|16:00:26.*Session closed' phase5/logs/butter_chicken_pasta_*.log
```

> These are our real December third logs. All four seats connected at 1:32 and
> logged the close at 4:00, about 82 percent of the session. They also show zero
> orders. Jacopo will explain why. First, Yixiao on our signals.

## 2. Yixiao

**Show `team/week08.py`, `LinkRouter`**

> I'm Yixiao. I built our week 3 and 4 strategies and this week 8 router. When
> one stock moves, linked stocks tend to follow a little later. The router looks
> for that and picks a venue for the order.

**Show the tells table in `phase5/ml/results.md`**

> In the finale, the house desk gave away its large orders with small trades a
> few seconds earlier. We had tried to find those tells in the order book. That
> rule was a coin flip: 49.9 percent on held-out sessions.
>
> After the finale we went back to the course's Week 9 history: 200 sessions,
> split by session, 140 to train and 60 to test. The label is the direction of
> the desk's next large order. Two features carry the signal: the size of the
> small trade, and whether it is on the same side as the one before. A simple
> table on those two gets 84.5 percent. Gradient boosting on six features gets
> 84.0. The starter's two baselines are both around 50.
>
> We did not use the price as the label, because the desk later trades back and
> moves it again. The table also knows when nothing is coming, and it is right
> about that 96 percent of the time.

**Show `TELL_TABLE` in `team/tells.py`**

> Here it is in code. Each row is a trade size. The first number applies when
> the desk repeats its last side, the second when it switches. Take size one: a
> buy after a buy means a large buy is coming. A buy after a sell means a large
> sell. Size three after the same side means nothing is coming.

**Show the replay table**

```sh
grep -A 9 '## Our bot on the recorded market' phase5/REPLAY.md
```

> We then replayed the venue's recording of the finale with our real bot. The
> first row is the bot as it ran: zero orders, the same as on the day. With this model and the risk fix, the bot trades 118 tells and gets 78
> right, 66 percent. The bar was 65 percent on 50 tells. That is a replay, and
> this model did not run live. Jacopo will show what did.

## 3. Jacopo

**Show `headline_side` in `team/finale.py`, then run**

```sh
grep 'FINALE NEWS GOOGL' phase5/logs/butter_chicken_pasta_trader_1.log
grep -c 'ORDER' phase5/logs/butter_chicken_pasta_trader_1.log
```

> I'm Jacopo. I wrote the finale strategy. It reads headlines with a list of
> phrases and stays out when it is unsure. At 13:38 Alphabet's earnings fell by
> half, and our phrases missed it. At 14:10 it read a product recall correctly as
> a sell. But the count of orders in the whole log is zero. By our own labels it
> called 4 of 23 directional headlines, none wrongly, and stayed out of all 5
> neutral ones.

**Show `_order` in `team/finale.py`, at the `MAX_GROSS` check**

> This is why. We capped our exposure at 12,000 dollars, and the cap counted
> stock we already held from earlier weeks. The seat joined with at least 235,000
> dollars of it, so every opening order was refused. Our tests started from an
> empty book, so they never caught it. The fix makes the cap count only what the
> session adds. It sits behind a flag that is off by default.

```sh
PYTHONPATH=engine:. python -m pytest -q tests/test_session_caps.py
```

**Show `phase5/finale_equity.png`**

> The seat still gained 3.2 percent, with a one percent drawdown. We take no
> credit for that. It was inherited stock in a rising market, and more than half
> came within two minutes of one economic release. In week 7 the same seat lost 3.4
> percent.

**Show "Who traded" in `phase5/REPLAY.md`**

> This is what we failed to see in our opponents. On the house venue takers paid
> four percent and makers paid one percent, but trades with the house desk were
> free. One team, mvk_trading, quoted to the desk for most of its volume. Our
> broker seat was bought for that job and sat idle. That was our worst decision
> of the season.
>
> The IPOs taught us about bidding. We asked for 200 shares of ORCA at 28
> dollars, and each trader got 143. It opened the week 7 session at 26.44 and
> stood at 30.74 in the finale, so holding through the first drop paid.

**Show "Another month" in `POSTMORTEM.md`**

> With another month: first, an alarm when a bot that should be trading goes
> silent. It would have rung at 1:42, with two hours left. Second, test from the
> positions we will really hold. Third, use the course's data before the session.
> Thank you.

## After recording

- Check the joined video is 8 to 10 minutes and that all three voices are clear.
- Upload it as unlisted, then open the link in a private window.
