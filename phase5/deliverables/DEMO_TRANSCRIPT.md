# Phase 5 demo script

Four clips joined into one video of 8 to 10 minutes. Commands run from the repo
root with the project's Python environment active, and need no network.

| Clip | Who | Covers |
|---|---|---|
| 1 | Giandomenico | The bot starts and trades, the kill switch code, why we sent no orders on Dec 3 |
| 2 | Yixiao | The order-book signal, two headlines from the finale, the earlier price study |
| 3 | Jacopo | The crash and the sales, the finale result, the first thing to fix |
| 4 | Giandomenico | The finale replayed with the fix, the model of the desk's tells |

## Clip 1: Giandomenico

### 1. Introduction

```sh
DEMO_PORT=8801 PYTHONPATH=engine:. python scripts/demo_local.py
```

> We're butter_chicken_pasta. We started with a million dollars, split evenly across three trader seats and one broker desk. I'm Giandomenico. I'll show our bot starting up and trading, the code that protects it, and what happened when it connected to the finale.

**Press Enter.**

### 2. The bot starts and trades

**At `Connected` and `Portfolio synced` (about 10 seconds)**

> This runs the course exchange on my computer, with a test market maker and our trader. The bot has connected and synced its cash and positions.

**At the first `SEED BUY` and the `Fill` below it (about 18 seconds)**

> Here the bot decides to buy one share, and the next line is the exchange confirming the fill. This is a demo mode that buys one share of each stock.

**While it keeps buying (about 28 seconds)**

> While it buys, every order passes a risk check first. We allow at most 250 shares of one stock and 300,000 dollars in total.

**When `KILL SWITCH` appears (about 55 seconds)**

> That was a simulated crash, and this line is our kill switch firing. Jacopo will walk through the sales. I'll show you the code behind it.

### 3. The code

**Open `team/risk_guard.py`. Show `observe`, then `step`.** The demo finishes in the background.

> I built this part. Step runs on every tick, before any trading logic. Observe compares our equity with where the session started. If the loss passes the limit, it sets tripped to true. The limit is 150 dollars in the demo, and 10,000 normally. Only a new session sets it back. A recovery doesn't, and neither does a reconnect. Our tests check both. We added this after the finale.

### 4. The real session, December 3

**Back in the terminal. If the demo is still running, wait for it to end.**

```sh
clear; grep -hE '13:32:36.*Connected to|16:00:26.*Session closed' phase5/logs/butter_chicken_pasta_*.log
```

> These are our real logs from December third. All four seats connected at 1:32 and logged the close at 4:00, about 82 percent of the session. But look at the orders: zero. Our strategy had its own limit of 12,000 dollars, and it counted stock we already held from earlier weeks. We joined with at least 235,000 dollars of it in this account, so every new position was refused. Yixiao will show what our signals were saying in the meantime.

**Stop recording.**


## Clip 2: Yixiao

- `desk_pressure` in `team/finale.py`: 70% depth imbalance, 30% microprice tilt.
- The headlines of 13:38:40 (abstained) and 14:10:16 (read as a sell, no order) in
  `phase5/logs/butter_chicken_pasta_trader_1.log`. Over the block: 4 of 23
  directional headlines called, all 5 neutral ones left alone.
- The earlier study in `phase5/ml/earlier_study.md`: the model ties its baseline
  at 64.2%, and momentum beats it on the rows where momentum takes a side.

## Clip 3: Jacopo

- The demo run's kill switch lines and fills, then the positions: 210 shares to none.
- `phase5/finale_equity.png`: up a little over 3%, with a drawdown of about 1%,
  from stock the seat already held.
- The first fix: let the bot sell its way down, and log why an order is refused.

## Clip 4: Giandomenico

**Show the table "Our bot on the recorded market" in `phase5/REPLAY.md`. Start recording.**

> After the finale we tested part of that fix. We replayed the exchange's own recording with our real bot. The first row is the bot as it ran: zero orders, the same as on the day.

**Point at the last row**

> In the last row, the limit counts only what the session adds. We also changed how we read the house desk. It makes small trades just before its large ones, and their size and side tell you the direction. We learned that rule from 140 of the course's practice sessions. On 60 others it was right 84 percent of the time.
>
> In the replay, the bot traded 118 of those signals and got 78 right, or 66 percent. The target was 65. This is a replay, not our live result. Our lesson is to test from the positions we really hold, and to use the data before the session, not after. Thank you.

**Stop recording.**
