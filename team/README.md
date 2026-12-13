# butter_chicken_pasta

Budget invested: $1,000,000

- 🏦 `butter_chicken_pasta_broker` ($250,000):

      TEAM_ID=butter_chicken_pasta_broker python -m team.broker

- 🤖 `butter_chicken_pasta_trader_1` ($250,000):

      TEAM_ID=butter_chicken_pasta_trader_1 python -m team.trader

- 🤖 `butter_chicken_pasta_trader_2` ($250,000):

      TEAM_ID=butter_chicken_pasta_trader_2 python -m team.trader

- 🤖 `butter_chicken_pasta_trader_3` ($250,000):

      TEAM_ID=butter_chicken_pasta_trader_3 python -m team.trader

## Where to write code

- `trader.py` → `MyTrader.on_tick()` — your edge
- `broker.py` → `MyBroker.spread()/skew()` — quoting and inventory
- `config.py` → your tunables

Each class derives an `arena` base that handles all plumbing —
see `from arena import Trader, Broker, Exchange`.

## Running a live block

One machine only (two processes with the same bot id fight over the
connection). From the repo root, with the virtualenv active:

    python -m team.run_block                                  # 4 seats x 5 venues
    python -m team.run_block --start-at 15:15 --stop-at 16:35  # unattended
    python -m team.run_block --house-only                      # house venue only
    python -m team.run_block --venues 8770,8773                # house + these
    python -m team.run_block --no-broker                       # trader seats only

Venues: the house venue (the address in `.env`) plus the four team venues at
`wss://feed-<port>.algoarena-st.duckdns.org` (8767, 8769, 8770, 8773). Each
seat runs once per venue because flashes are drawn, and graded, per venue.
Every copy only answers flashes; liquidity-taking is off unless `BCP_TAKING=1`.
Team-venue logs are `logs/<bot id>@<port>.log`.

Start it before the block (connect before the 15:40 open) and leave it until
the block has ended; Ctrl-C stops every seat. It restarts a seat whose process
dies, keeps the Mac awake (lid open, charger in), and prints a status line per
seat every 30 seconds: connected / orders / flashes answered / rejections.

- `trader.py` — the seat bot, run by all four seats (the broker seat too).
  - Answers every `FLASH` with one passive 1-share limit order on that symbol,
    sent from the event handler (week 7).
  - Takes liquidity (seed basket, earnings buys, heartbeat) only on a venue
    whose taker fee is at most 50 bp; on the house venue at 200 bp it does not.
  - Hard position caps at seat and team scope, halt handling, IPO bid, nothing
    in either auction, never a cancel (cancellation-fee bill: $0).
- `broker.py` — the quoting market maker (not run in graded blocks yet).
- `passive_broker.py` — connect-only broker seat (superseded by `trader.py`).
- Logs: `logs/<bot id>.log`; console output in `logs/console_<bot id>.log`.

Quick health check while it runs:

    grep -c "Exchange error" logs/butter_chicken_pasta_*.log     # want 0
    grep -c "FLASH ORDER" logs/butter_chicken_pasta_*.log        # one per flash

Engine updates from the course: `git fetch template && git checkout
template/main -- engine season scripts Makefile README.md tests/conftest.py
tests/test_risk_controls.py`, then run the tests.

## December 3 finale

From the repo root on the registered machine, start the supervisor before the
1:00 p.m. CT opening. It connects at 12:55 p.m. CT and stops at 4:05 p.m. CT.
Starting after 12:55 p.m. connects immediately.

```sh
TZ=America/Chicago uv run --no-sync python -m team.run_block --finale --start-at 12:55 --stop-at 16:05
```

The launcher uses the registered `.env` or the shell's arena URL and token.
Use one machine for all seats. On a Mac, keep the lid open and the charger in.
All seats connect to the house venue. Trader 1 submits equity orders and the
other seats stay connected on standby. The bot stays out of ARENA-10. It uses
one-share IOC orders, a local exposure cap and cash reserve, and sits out
halts, stale books, and auctions.

In another terminal, watch the active seat:

```sh
tail -F logs/butter_chicken_pasta_trader_1.log
```

Look for `Connected to`, then `FINALE NEWS`, `FINALE TELL ORDER`, and
`FINALE BOOK ORDER`. The news classifier uses a local financial phrase
lexicon and abstains on neutral or mixed headlines. The desk baseline uses
signed depth imbalance and microprice. Its live hit rate depends on the
hidden rule. Save the logs and session recording for the postmortem.

Run `touch logs/FINALE.STOP` to pause new orders while keeping connections
open. Ctrl-C in the launcher terminal stops all seats. Both actions leave
filled positions in the venue. For a manual restart, stop the old launcher,
confirm the old seats exited, then rerun the same command. The stop file
persists across restarts. Remove it when you mean to resume order entry.

## Kill switch

`team/risk_guard.py` runs first in `on_tick`, on every seat and in every mode.
It refuses orders that would push a symbol past the position cap or the book
past the gross cap, and it never refuses an order that reduces a position. When
the session loss reaches the limit it closes every position and sends nothing
more until the next `SESSION_PREOPEN`.

| Variable | Default | Meaning |
|---|---:|---|
| `BCP_MAX_POSITION` | 250 | shares per symbol, long or short: a quarter of the venue limit, since four seats share it |
| `BCP_MAX_GROSS` | 300000 | dollars, summed over all positions |
| `BCP_MAX_DAILY_LOSS` | 10000 | dollars below the session's first equity |

`BCP_SESSION_CAPS=1` (off by default) makes the finale strategy's 12-share and
$12,000 caps count only what this session added. Without it they count inherited
stock too, which kept the bot from trading on Dec 3.

`BCP_TELL_MODEL=1` (off by default) trades the house desk's tells with the table
in `team/tells.py` in place of the depth-imbalance rule. `scripts/w9_tells.py`
learns and scores that table.

Failures and what to do about them: `docs/RUNBOOK.md`. To watch the kill switch
fire against a local exchange: `PYTHONPATH=engine:. python scripts/demo_local.py`.

## Branches

`main` is what we run live and `develop` is the next release. By
convention both change through a pull request approved by a teammate who did not
write it. GitHub does not enforce this. Hotfixes
branch off `main` and are merged back into `develop`.
