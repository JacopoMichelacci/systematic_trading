# Run-book

Two failures most likely to hit the bot live. Logs are in `logs/<bot id>.log`.

## 1. My bot disconnected

**Symptom.** The supervisor's status line shows a seat as not connected, or the
seat's log ends with `Exchange closed the connection`, `Exchange connection
closed` or `Could not reach exchange`.

**Diagnosis.** Run `tail -20 logs/<bot id>.log`.

| What you see | Cause |
|---|---|
| `reconnecting in 3s`, then `Connected to` | A dropped socket. Already fixed |
| `Could not reach exchange`, repeating | The venue or your network is down |
| `Connected to` every few seconds | Two machines are running the same bot id |
| No new lines at all | The process died, or the laptop slept |

**Action.**

1. Dropped socket: do nothing. The bot reconnects every 3 seconds. It sends no
   orders until `Portfolio synced from the leaderboard` appears, because until
   then it does not know what it holds.
2. Two machines: stop the launcher on one of them.
3. Dead process: the supervisor restarts it in 2 seconds. If the supervisor died
   too, run the launch command in `team/README.md` again.
4. Check the log for `KILL SWITCH`. A fired kill switch survives a reconnect but
   **not** a process restart, which starts a new loss baseline. If it had fired,
   run `touch logs/FINALE.STOP` before restarting.

**Regression test.**
`tests/test_failure_modes.py::test_runbook_disconnect_reconnects_and_waits_for_positions`
drops the socket mid-session. It checks that the bot reconnects, sends nothing
until its positions arrive, and keeps a fired kill switch fired.

## 2. The book disappeared, or the price went stale

**Symptom.** The seat is connected and events still arrive, but orders stop, on
one symbol or on all of them.

**Diagnosis.** Run `grep -E "HALT|RESUMED|PRECLOSE|KILL SWITCH|RISK GUARD" logs/<bot id>.log | tail`.

| What you see | Cause |
|---|---|
| `HALT: <symbol>` with no `RESUMED` | A trading halt, five minutes by default |
| `Closing auction` | The block is ending |
| `KILL SWITCH` | Our own stop, not the market |
| `RISK GUARD blocked` | A position or gross cap |
| None of these | Empty, one-sided, crossed or NaN quotes, or no snapshot for 3 seconds |

**Action.**

1. Do not restart. The bot skips a symbol without a fresh two-sided quote and
   trades it again on the first good snapshot.
2. If every symbol is silent for over a minute, check the class dashboard. If
   the dashboard is live and our feed is not, restart the seat.
3. Never widen the 3-second limit or the 2% spread limit live. Without a real
   quote, a limit price is a guess.
4. If the kill switch fires while a book is empty, it waits for a bid or an ask
   and retries about every 5 seconds, up to 25 times. After that, close the
   position by hand.

**Regression test.**
`tests/test_failure_modes.py::test_runbook_book_goes_stale_then_comes_back`
makes a traded book stale, then empty, then NaN. It checks that the bot returns
None each time and trades again when quotes return.
`test_a_broken_book_gives_no_order` covers eight ways a book can break.
